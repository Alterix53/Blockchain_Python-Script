"""Automated unit tests for Member 1's Core, Helpers, API Client, and CLI.

Run with:
    .venv\\Scripts\\python.exe -m pytest -v
"""

from __future__ import annotations

import hashlib
import os
from unittest.mock import MagicMock, patch

import pytest
import requests

from config import get_network_config, init_bitcoin_network
from main import main as cli_main
from testnet_api import (
    BroadcastError,
    TestnetAPIClient,
    TestnetAPIError,
    UTXO,
    serialize_tx_to_hex,
)
from tx_helpers import (
    DUST_THRESHOLD_SATS,
    build_outputs_with_change,
    calculate_fee,
    create_txin,
    create_txout,
    estimate_tx_vbytes,
    tx_to_hex,
)
from wallet_utils import (
    btc_to_sats,
    is_valid_testnet_address,
    list_saved_wallets,
    load_wallet_data,
    sats_to_btc,
    save_wallet_data,
)

# Ensure OpenSSL & Testnet params are bootstrapped before importing bitcoin classes
init_bitcoin_network("testnet4")

from bitcoin.core import CMutableTransaction, b2lx
from bitcoin.core.script import CScript, OP_2, OP_CHECKMULTISIG
from bitcoin.wallet import CBitcoinSecret, P2PKHBitcoinAddress, P2SHBitcoinAddress


def _make_mock_response(status_code: int = 200, text: str = "", json_data=None) -> MagicMock:
    resp = MagicMock()
    resp.status_code = status_code
    resp.text = text
    if json_data is not None:
        resp.json.return_value = json_data
    return resp


# ---------------------------------------------------------------------------
# 1. OpenSSL Bootstrap & python-bitcoinlib Smoke Tests
# ---------------------------------------------------------------------------


def test_python_bitcoinlib_key_signing_and_addresses():
    """Verify Windows OpenSSL bootstrap allows full ECDSA keygen, signing, and address derivation."""
    priv1 = CBitcoinSecret.from_secret_bytes(os.urandom(32))
    priv2 = CBitcoinSecret.from_secret_bytes(os.urandom(32))

    # P2PKH Testnet address starts with 'm' or 'n'
    p2pkh_addr = str(P2PKHBitcoinAddress.from_pubkey(priv1.pub))
    assert p2pkh_addr[0] in ("m", "n")
    assert is_valid_testnet_address(p2pkh_addr)

    # 2-of-2 P2SH Multisig Testnet address starts with '2'
    redeem_script = CScript([OP_2, priv1.pub, priv2.pub, OP_2, OP_CHECKMULTISIG])
    p2sh_addr = str(P2SHBitcoinAddress.from_redeemScript(redeem_script))
    assert p2sh_addr.startswith("2")
    assert is_valid_testnet_address(p2sh_addr)

    # ECDSA sign & verify using OpenSSL backend
    digest = hashlib.sha256(b"blockchain-lab2-verify").digest()
    signature = priv1.sign(digest)
    assert isinstance(signature, bytes) and len(signature) > 60
    assert priv1.pub.verify(digest, signature) is True
    assert priv2.pub.verify(digest, signature) is False


# ---------------------------------------------------------------------------
# 2. Config Tests
# ---------------------------------------------------------------------------


def test_network_configs():
    cfg4 = get_network_config("testnet4")
    assert cfg4.name == "testnet4"
    assert "mempool.space/testnet4/api" in cfg4.api_base_urls[0]
    assert cfg4.tx_explorer_url("abc") == "https://mempool.space/testnet4/tx/abc"
    assert cfg4.address_explorer_url("m123") == "https://mempool.space/testnet4/address/m123"

    cfg3 = get_network_config("testnet3")
    assert cfg3.name == "testnet3"
    assert len(cfg3.api_base_urls) >= 2

    # 'testnet' alias maps to testnet3
    assert get_network_config("testnet").name == "testnet3"

    with pytest.raises(ValueError, match="Unsupported network"):
        get_network_config("mainnet")


# ---------------------------------------------------------------------------
# 3. Wallet Utils Tests
# ---------------------------------------------------------------------------


def test_unit_conversions():
    assert sats_to_btc(0) == "0.00000000"
    assert sats_to_btc(10_000) == "0.00010000"
    assert sats_to_btc(100_000_000) == "1.00000000"

    assert btc_to_sats("0.0001") == 10_000
    assert btc_to_sats(0.00025) == 25_000
    assert btc_to_sats(1) == 100_000_000

    with pytest.raises(ValueError):
        btc_to_sats(-0.1)
    with pytest.raises(ValueError):
        btc_to_sats("not-a-number")


def test_address_validation_rejects_mainnet_and_garbage():
    # Mainnet addresses must be rejected
    assert is_valid_testnet_address("1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa") is False
    assert is_valid_testnet_address("3J98t1WpEZ73CNmQviecrnyiWrnqRhWNLy") is False
    assert is_valid_testnet_address("") is False
    assert is_valid_testnet_address("not_an_address") is False


def test_wallet_json_persistence(tmp_path):
    data = {"address": "mipcBbFg9gMiCh81Kj8tqqdgoZub1ZJRfn", "type": "p2pkh"}
    saved_path = save_wallet_data("demo_wallet", data, wallet_dir=tmp_path)
    assert saved_path.exists()

    loaded = load_wallet_data("demo_wallet", wallet_dir=tmp_path)
    assert loaded["address"] == data["address"]
    assert "saved_at" in loaded
    assert list_saved_wallets(wallet_dir=tmp_path) == ["demo_wallet"]

    # Reject path traversal names
    with pytest.raises(ValueError):
        save_wallet_data("../escape", data, wallet_dir=tmp_path)

    with pytest.raises(FileNotFoundError):
        load_wallet_data("does_not_exist", wallet_dir=tmp_path)


# ---------------------------------------------------------------------------
# 4. Transaction Helpers Tests
# ---------------------------------------------------------------------------


def test_create_txin_reverses_txid_endianness():
    txid = "01" + "ab" * 30 + "ff"
    txin = create_txin(txid, 1)
    assert txin.prevout.n == 1
    assert b2lx(txin.prevout.hash) == txid
    assert txin.prevout.hash.hex().startswith("ff")  # little-endian internal hash

    with pytest.raises(ValueError):
        create_txin("too-short", 0)
    with pytest.raises(ValueError):
        create_txin(txid, -1)


def test_create_txout_and_change_outputs():
    priv1 = CBitcoinSecret.from_secret_bytes(b"\x11" * 32)
    priv2 = CBitcoinSecret.from_secret_bytes(b"\x22" * 32)
    dest_addr = str(P2PKHBitcoinAddress.from_pubkey(priv1.pub))
    change_addr = str(P2PKHBitcoinAddress.from_pubkey(priv2.pub))

    txout = create_txout(5_000, dest_addr)
    assert txout.nValue == 5_000
    assert len(txout.scriptPubKey) == 25  # standard P2PKH scriptPubKey

    # Case A: Change >= dust -> 2 outputs
    outs = build_outputs_with_change(
        utxo_value=10_000,
        amount_to_send=5_000,
        destination_address=dest_addr,
        change_address=change_addr,
        fee_sats=500,
    )
    assert len(outs) == 2
    assert outs[0].nValue == 5_000
    assert outs[1].nValue == 4_500

    # Case B: Change < dust -> absorbed into fee -> 1 output
    outs_no_dust = build_outputs_with_change(
        utxo_value=5_700,
        amount_to_send=5_000,
        destination_address=dest_addr,
        change_address=change_addr,
        fee_sats=500,
    )
    assert len(outs_no_dust) == 1
    assert outs_no_dust[0].nValue == 5_000

    # Case C: Insufficient funds -> ValueError
    with pytest.raises(ValueError, match="Insufficient UTXO value"):
        build_outputs_with_change(
            utxo_value=5_000,
            amount_to_send=5_000,
            destination_address=dest_addr,
            change_address=change_addr,
            fee_sats=500,
        )

    # Case D: Amount below dust -> ValueError
    with pytest.raises(ValueError, match="dust"):
        build_outputs_with_change(
            utxo_value=10_000,
            amount_to_send=DUST_THRESHOLD_SATS - 1,
            destination_address=dest_addr,
            change_address=change_addr,
            fee_sats=500,
        )


def test_fee_estimation():
    p2pkh_vb = estimate_tx_vbytes(1, 2, is_p2sh_2of2=False)
    p2sh_vb = estimate_tx_vbytes(1, 2, is_p2sh_2of2=True)
    assert p2sh_vb > p2pkh_vb
    assert calculate_fee(1, 2, fee_rate_sat_vb=2, is_p2sh_2of2=False) == p2pkh_vb * 2


# ---------------------------------------------------------------------------
# 5. Testnet API Client Tests (Mocked HTTP)
# ---------------------------------------------------------------------------


def test_serialize_tx_to_hex_variants():
    tx = CMutableTransaction([], [])
    hex_from_tx = serialize_tx_to_hex(tx)
    assert hex_from_tx == tx_to_hex(tx)
    assert serialize_tx_to_hex(bytes.fromhex(hex_from_tx)) == hex_from_tx
    assert serialize_tx_to_hex(hex_from_tx.upper()) == hex_from_tx

    with pytest.raises(ValueError):
        serialize_tx_to_hex("zzzz")
    with pytest.raises(ValueError):
        serialize_tx_to_hex("")


def test_api_client_queries_and_broadcast():
    session = MagicMock(spec=requests.Session)
    client = TestnetAPIClient(network="testnet4", session=session)

    # get_tip_height
    session.request.return_value = _make_mock_response(200, text="163767")
    assert client.get_tip_height() == 163767

    # get_utxos (confirmed & unconfirmed filtering)
    session.request.return_value = _make_mock_response(
        200,
        json_data=[
            {
                "txid": "a" * 64,
                "vout": 0,
                "value": 15_000,
                "status": {"confirmed": True, "block_height": 163700},
            },
            {
                "txid": "b" * 64,
                "vout": 1,
                "value": 5_000,
                "status": {"confirmed": False},
            },
        ],
    )
    all_utxos = client.get_utxos("m_addr")
    assert len(all_utxos) == 2
    assert isinstance(all_utxos[0], UTXO)
    confirmed_only = client.get_utxos("m_addr", confirmed_only=True)
    assert len(confirmed_only) == 1
    assert confirmed_only[0].txid == "a" * 64

    # get_balance
    session.request.return_value = _make_mock_response(
        200,
        json_data={
            "chain_stats": {"funded_txo_sum": 20_000, "spent_txo_sum": 5_000},
            "mempool_stats": {"funded_txo_sum": 3_000, "spent_txo_sum": 0},
        },
    )
    bal = client.get_balance("m_addr")
    assert bal == {"confirmed": 15_000, "unconfirmed": 3_000, "total": 18_000}

    # broadcast_tx success
    expected_txid = "c" * 64
    session.request.return_value = _make_mock_response(200, text=expected_txid)
    assert client.broadcast_tx("01000000000000000000") == expected_txid

    # broadcast_tx consensus rejection (HTTP 400) -> BroadcastError immediately
    session.request.return_value = _make_mock_response(
        400, text="sendrawtransaction RPC error: non-mandatory-script-verify-flag"
    )
    with pytest.raises(BroadcastError, match="non-mandatory-script-verify-flag"):
        client.broadcast_tx("01000000000000000000")


def test_api_client_fallback_on_503():
    session = MagicMock(spec=requests.Session)
    session.request.side_effect = [
        _make_mock_response(503, text="Service Unavailable"),
        _make_mock_response(200, text="5374032"),
    ]
    client = TestnetAPIClient(network="testnet3", session=session)
    assert client.get_tip_height() == 5374032
    assert session.request.call_count == 2


def test_api_client_all_endpoints_fail():
    session = MagicMock(spec=requests.Session)
    session.request.side_effect = requests.ConnectionError("network down")
    client = TestnetAPIClient(network="testnet4", session=session)
    with pytest.raises(TestnetAPIError, match="All API endpoints failed"):
        client.get_tip_height()


# ---------------------------------------------------------------------------
# 6. CLI Tests
# ---------------------------------------------------------------------------


def test_cli_status_and_stub_handling(capsys):
    with patch("main.TestnetAPIClient") as mock_cls:
        instance = mock_cls.return_value
        instance.get_tip_height.return_value = 163767
        instance.get_recommended_fees.return_value = {
            "fastestFee": 2,
            "halfHourFee": 1,
            "hourFee": 1,
            "economyFee": 1,
            "minimumFee": 1,
        }
        code = cli_main(["--network", "testnet4", "status"])
        assert code == 0
        out = capsys.readouterr().out
        assert "163,767" in out
        assert "testnet4" in out

    # Invalid address on utxos subcommand returns exit code 1
    assert cli_main(["utxos", "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa"]) == 1

    # Task 1 CLI is implemented (mock wallet generation to avoid writing to wallets/)
    with patch(
        "task1_p2pkh.generate_p2pkh_wallet",
        return_value={"address": "mipcBbFg9gMiCh81Kj8tqqdgoZub1ZJRfn", "wallet_file": None},
    ):
        assert cli_main(["task1", "generate"]) == 0

    # Task 2 CLI is implemented (mock wallet generation to avoid writing to wallets/)
    with patch(
        "task2_multisig.generate_multisig_2of2_wallet",
        return_value={"address": "2N_demo", "wallet_file": None},
    ):
        assert cli_main(["task2", "generate"]) == 0


def test_cli_tx_inspection(capsys):
    sample_txid = "d" * 64
    sample_tx = {
        "txid": sample_txid,
        "size": 226,
        "weight": 904,
        "fee": 452,
        "status": {"confirmed": True, "block_height": 5394381},
        "vin": [
            {
                "txid": "e" * 64,
                "vout": 0,
                "prevout": {
                    "value": 60_000,
                    "scriptpubkey_address": "mxKGjuhnUeZ7rWkYPZFtpmXxzc2cKySB9G",
                },
                "scriptsig": "47304402...",
                "scriptsig_asm": "OP_PUSHBYTES_71 304402... OP_PUSHBYTES_33 025a61...",
                "inner_redeemscript_asm": "OP_PUSHNUM_2 032f... 0241... OP_PUSHNUM_2 OP_CHECKMULTISIG",
            }
        ],
        "vout": [
            {
                "value": 50_000,
                "scriptpubkey": "a914...87",
                "scriptpubkey_asm": "OP_HASH160 OP_PUSHBYTES_20 ... OP_EQUAL",
                "scriptpubkey_type": "p2sh",
                "scriptpubkey_address": "2MyKgaeZAkt8Me3gpZNPuD23THWUkD2FS1q",
            }
        ],
    }

    with patch("main.TestnetAPIClient") as mock_cls:
        instance = mock_cls.return_value
        instance.get_tx.return_value = sample_tx
        instance.get_tx_explorer_url.return_value = f"https://mempool.space/testnet/tx/{sample_txid}"

        code = cli_main(["--network", "testnet3", "tx", sample_txid.upper()])
        assert code == 0
        out = capsys.readouterr().out
        assert sample_txid in out
        assert "confirmed @ block 5,394,381" in out
        assert "452 sats" in out
        assert "scriptSig ASM" in out
        assert "redeemScript" in out
        assert "scriptPubKey ASM" in out
        assert "2MyKgaeZAkt8Me3gpZNPuD23THWUkD2FS1q" in out

    # Invalid TXID is rejected before calling API
    assert cli_main(["tx", "not-a-txid"]) == 1
    assert "Invalid TXID" in capsys.readouterr().err

    # API error returns exit code 1 cleanly
    with patch("main.TestnetAPIClient") as mock_cls:
        mock_cls.return_value.get_tx.side_effect = TestnetAPIError("not found")
        assert cli_main(["tx", sample_txid]) == 1
        assert "API error" in capsys.readouterr().err
