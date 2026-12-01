"""Offline signing, UTXO validation, broadcast, and CLI tests for Task 2 Part B."""

from __future__ import annotations

import json
from unittest.mock import Mock

import pytest

import task2_multisig as multisig
from main import main
from testnet_api import BroadcastError, TestnetAPIError, UTXO
from tx_helpers import DUST_THRESHOLD_SATS, calculate_fee

from bitcoin.base58 import CBase58Data
from bitcoin.core import CTransaction, ValidationError, b2lx
from bitcoin.core.script import CScript, OP_0, SIGHASH_ALL
from bitcoin.core.scripteval import (
    SCRIPT_VERIFY_CLEANSTACK,
    SCRIPT_VERIFY_NULLDUMMY,
    SCRIPT_VERIFY_P2SH,
    VerifyScript,
)
from bitcoin.wallet import CBitcoinSecret, P2PKHBitcoinAddress, P2SHBitcoinAddress

TXID = "ab" * 32
VALUE = 50_000
AMOUNT = 10_000
BROADCAST_TXID = "cd" * 32


@pytest.fixture
def wallet():
    return multisig.generate_multisig_2of2_wallet(save_name=None)


@pytest.fixture
def spend_args(wallet):
    recipient = CBitcoinSecret.from_secret_bytes(bytes([42]) * 32)
    return {
        "private_key1_wif": wallet["private_key1_wif"],
        "private_key2_wif": wallet["private_key2_wif"],
        "redeem_script_hex": wallet["redeem_script_hex"],
        "txid": TXID,
        "output_index": 0,
        "utxo_value": VALUE,
        "destination_address": str(P2PKHBitcoinAddress.from_pubkey(recipient.pub)),
        "amount_to_send": AMOUNT,
    }


@pytest.fixture
def source_script(wallet):
    return P2SHBitcoinAddress(wallet["address"]).to_scriptPubKey()


def verify(tx, source_script):
    VerifyScript(
        tx.vin[0].scriptSig, source_script, tx, 0,
        flags=(SCRIPT_VERIFY_P2SH, SCRIPT_VERIFY_NULLDUMMY, SCRIPT_VERIFY_CLEANSTACK),
    )


def test_signs_both_keys_and_serializes(spend_args, source_script, wallet):
    tx = multisig.create_signed_multisig_tx(**spend_args)
    dummy, sig1, sig2, redeem = list(tx.vin[0].scriptSig)
    assert dummy == OP_0
    assert sig1[-1] == sig2[-1] == SIGHASH_ALL
    assert redeem.hex() == wallet["redeem_script_hex"]
    assert b2lx(tx.vin[0].prevout.hash) == TXID
    assert tx.vin[0].prevout.n == 0
    verify(tx, source_script)
    decoded = CTransaction.deserialize(tx.serialize())
    assert decoded.serialize() == tx.serialize()
    verify(decoded, source_script)


@pytest.mark.parametrize("mutation", [
    "missing_signature", "invalid_signature", "reversed", "changed_redeem",
    "missing_dummy", "nonempty_dummy", "changed_output",
])
def test_verify_rejects_tampering(spend_args, source_script, mutation):
    tx = multisig.create_signed_multisig_tx(**spend_args)
    dummy, sig1, sig2, redeem = list(tx.vin[0].scriptSig)
    if mutation == "changed_output":
        tx.vout[0].nValue -= 1
    else:
        mutated = {
            "missing_signature": [dummy, sig1, redeem],
            "invalid_signature": [dummy, sig1, sig2[:-2] + bytes([sig2[-2] ^ 1, sig2[-1]]), redeem],
            "reversed": [dummy, sig2, sig1, redeem],
            "changed_redeem": [dummy, sig1, sig2, redeem + b"\x00"],
            "missing_dummy": [sig1, sig2, redeem],
            "nonempty_dummy": [b"\x01", sig1, sig2, redeem],
        }
        tx.vin[0].scriptSig = CScript(mutated[mutation])
    with pytest.raises(ValidationError):
        verify(tx, source_script)


def test_key_order_and_distinct_keys(spend_args):
    key1 = spend_args["private_key1_wif"]
    key2 = spend_args["private_key2_wif"]
    with pytest.raises(ValueError, match="different"):
        multisig.create_signed_multisig_tx(**{**spend_args, "private_key2_wif": key1})
    with pytest.raises(ValueError, match="match both keys in order"):
        multisig.create_signed_multisig_tx(**{
            **spend_args, "private_key1_wif": key2, "private_key2_wif": key1,
        })
    other_key = CBitcoinSecret.from_secret_bytes(bytes([24]) * 32)
    with pytest.raises(ValueError, match="match both keys in order"):
        multisig.create_signed_multisig_tx(**{**spend_args, "private_key2_wif": str(other_key)})


@pytest.mark.parametrize("field,value,error", [
    ("private_key1_wif", "malformed-WIF", "Private key 1"),
    ("private_key2_wif", str(CBase58Data.from_bytes(b"\0" * 32 + b"\x01", 239)), "Private key 2"),
    ("private_key2_wif", str(CBase58Data.from_bytes(b"\x01" * 33, 128)), "Private key 2"),
    ("private_key2_wif", str(CBase58Data.from_bytes(b"\x01" * 34, 239)), "Private key 2"),
    ("redeem_script_hex", "not hex", "hexadecimal"),
    ("redeem_script_hex", "52ae", "canonical 2-of-2"),
    ("txid", "ab" * 31, "txid"),
    ("txid", "gh" * 32, "txid"),
    ("output_index", -1, "output_index"),
    ("output_index", True, "output_index"),
    ("output_index", 2**32, "output_index"),
    ("destination_address", "invalid", "destination address"),
    ("change_address", "", "change address"),
    ("amount_to_send", 0, "amount_to_send"),
    ("amount_to_send", True, "amount_to_send"),
    ("amount_to_send", 545, "dust"),
    ("amount_to_send", VALUE, "Insufficient"),
    ("utxo_value", "50000", "utxo_value"),
    ("utxo_value", 21_000_001 * 10**8, "utxo_value"),
    ("fee_sats", 0, "fee_sats"),
    ("fee_sats", -1, "fee_sats"),
    ("fee_sats", True, "fee_sats"),
])
def test_invalid_signing_inputs(spend_args, field, value, error):
    with pytest.raises(ValueError, match=error):
        multisig.create_signed_multisig_tx(**{**spend_args, field: value})


def test_default_fee_and_change_returns_to_multisig(spend_args, source_script):
    tx = multisig.create_signed_multisig_tx(**spend_args)
    assert tx.vout[0].nValue == AMOUNT
    assert tx.vout[0].scriptPubKey == P2PKHBitcoinAddress(
        spend_args["destination_address"]
    ).to_scriptPubKey()
    assert tx.vout[1].scriptPubKey == source_script
    assert tx.vout[1].nValue == VALUE - AMOUNT - calculate_fee(num_outputs=2, is_p2sh_2of2=True)


@pytest.mark.parametrize("change", [0, DUST_THRESHOLD_SATS - 1, DUST_THRESHOLD_SATS])
def test_explicit_fee_and_dust_boundary(spend_args, change):
    fee = 700
    destination = spend_args["destination_address"]
    tx = multisig.create_signed_multisig_tx(**{
        **spend_args, "utxo_value": AMOUNT + fee + change,
        "fee_sats": fee, "change_address": destination,
    })
    if change < DUST_THRESHOLD_SATS:
        assert [output.nValue for output in tx.vout] == [AMOUNT]
    else:
        assert [output.nValue for output in tx.vout] == [AMOUNT, change]
        assert tx.vout[0].scriptPubKey == tx.vout[1].scriptPubKey


@pytest.mark.parametrize("with_change", [False, True])
def test_automatic_fee_boundary(spend_args, with_change):
    fee = calculate_fee(num_outputs=2, is_p2sh_2of2=True)
    remaining = fee + DUST_THRESHOLD_SATS - int(not with_change)
    tx = multisig.create_signed_multisig_tx(**{**spend_args, "utxo_value": AMOUNT + remaining})
    assert [output.nValue for output in tx.vout] == (
        [AMOUNT, DUST_THRESHOLD_SATS] if with_change else [AMOUNT]
    )


@pytest.fixture
def api(monkeypatch, source_script):
    client = Mock(spec=multisig.TestnetAPIClient)
    client.get_tx.return_value = {"vout": [{"value": VALUE, "scriptpubkey": source_script.hex()}]}
    client.get_utxos.return_value = [UTXO(TXID, 0, VALUE, confirmed=True)]
    client.broadcast_tx.return_value = BROADCAST_TXID
    client.get_tx_explorer_url.return_value = f"https://mempool.space/testnet/tx/{BROADCAST_TXID}"
    factory = Mock(return_value=client)
    monkeypatch.setattr(multisig, "TestnetAPIClient", factory)
    return client, factory


def test_broadcast_serialized_transaction(spend_args, source_script, wallet, api):
    client, factory = api
    result = multisig.spend_multisig_funds(**{**spend_args, "txid": TXID.upper()}, network="testnet3")
    factory.assert_called_once_with(network="testnet3")
    client.get_tx.assert_called_once_with(TXID)
    client.get_utxos.assert_called_once_with(wallet["address"])
    client.broadcast_tx.assert_called_once_with(result["raw_tx_hex"])
    client.get_tx_explorer_url.assert_called_once_with(BROADCAST_TXID)
    assert result == {
        "txid": BROADCAST_TXID,
        "raw_tx_hex": result["raw_tx_hex"],
        "explorer_url": f"https://mempool.space/testnet/tx/{BROADCAST_TXID}",
    }
    verify(CTransaction.deserialize(bytes.fromhex(result["raw_tx_hex"])), source_script)


@pytest.mark.parametrize("case,error", [
    ("missing_vout", "does not exist"),
    ("spent", "already spent"),
    ("output_value", "previous output value"),
    ("unspent_value", "unspent output value"),
    ("script", "locking script"),
])
def test_rejects_wrong_utxo_before_broadcast(spend_args, api, case, error):
    client, _ = api
    outputs = client.get_tx.return_value["vout"]
    if case == "missing_vout":
        outputs.clear()
    elif case == "spent":
        client.get_utxos.return_value = [UTXO(TXID, 1, VALUE, confirmed=True)]
    elif case == "output_value":
        outputs[0]["value"] = VALUE - 1
    elif case == "unspent_value":
        client.get_utxos.return_value = [UTXO(TXID, 0, VALUE - 1, confirmed=True)]
    else:
        outputs[0]["scriptpubkey"] = "51"
    with pytest.raises(ValueError, match=error):
        multisig.spend_multisig_funds(**spend_args)
    client.broadcast_tx.assert_not_called()


def test_missing_previous_transaction_never_broadcasts(spend_args, api):
    client, _ = api
    client.get_tx.side_effect = TestnetAPIError("HTTP 404")
    with pytest.raises(TestnetAPIError, match="404"):
        multisig.spend_multisig_funds(**spend_args)
    client.broadcast_tx.assert_not_called()


def test_propagates_broadcast_error(spend_args, api):
    client, _ = api
    client.broadcast_tx.side_effect = BroadcastError("Transaction rejected")
    with pytest.raises(BroadcastError, match="Transaction rejected"):
        multisig.spend_multisig_funds(**spend_args)
    client.get_tx_explorer_url.assert_not_called()


@pytest.fixture
def cli_args(spend_args):
    return [
        "--network", "testnet3", "task2", "spend", "--txid", TXID, "--vout", "0",
        "--utxo-value", str(VALUE), "--to", spend_args["destination_address"], "--amount", str(AMOUNT),
    ]


def test_cli_spend_reads_wallet_without_printing_keys(cli_args, wallet, api, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("wallet_utils.DEFAULT_WALLET_DIR", tmp_path)
    wallet_file = tmp_path / "demo.json"
    original = json.dumps(wallet)
    wallet_file.write_text(original, encoding="utf-8")
    assert main([*cli_args, "--wallet", "demo"]) == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out)["txid"] == BROADCAST_TXID
    assert captured.err == ""
    for field in ("private_key1_wif", "private_key2_wif"):
        assert wallet[field] not in captured.out
    assert wallet_file.read_text(encoding="utf-8") == original


def test_cli_spend_with_explicit_credentials(cli_args, wallet, api, capsys):
    assert main([
        *cli_args, "--private-key1", wallet["private_key1_wif"],
        "--private-key2", wallet["private_key2_wif"], "--redeem-script", wallet["redeem_script_hex"],
    ]) == 0
    assert json.loads(capsys.readouterr().out)["txid"] == BROADCAST_TXID


@pytest.mark.parametrize("extra,error", [
    ([], "Provide --wallet"),
    (["--private-key1", "incomplete"], "Provide --wallet"),
    (["--wallet", "demo", "--redeem-script", "52ae"], "Use --wallet or"),
])
def test_cli_rejects_missing_or_mixed_credentials(cli_args, api, capsys, extra, error):
    assert main([*cli_args, *extra]) == 1
    captured = capsys.readouterr()
    assert error in captured.err
    assert captured.out == ""
    api[1].assert_not_called()


def test_cli_rejects_inconsistent_wallet(cli_args, wallet, api, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("wallet_utils.DEFAULT_WALLET_DIR", tmp_path)
    (tmp_path / "demo.json").write_text(
        json.dumps({**wallet, "address": "invalid"}), encoding="utf-8",
    )
    assert main([*cli_args, "--wallet", "demo"]) == 1
    assert "address is not the Testnet P2SH address" in capsys.readouterr().err
    api[1].assert_not_called()
