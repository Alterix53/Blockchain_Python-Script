"""Part A tests - key pairs, redeem script, P2SH address, UTXO lookup and handover."""

from __future__ import annotations

import json
from unittest.mock import patch

import pytest

import task2_multisig as t2
import wallet_utils
from main import main as cli_main
from testnet_api import UTXO
from tx_helpers import build_outputs_with_change, calculate_fee, estimate_tx_vbytes

from bitcoin.wallet import CBitcoinAddress

# Public keys of the demo secrets 0x11 * 32 and 0x22 * 32. NEVER fund these.
PK1 = "034f355bdcb7cc0af728ef3cceb9615d90684bb5b2ca5f859ab0f0b704075871aa"
PK2 = "02466d7fcae563e5cb09a0d1870bb580344804617879a14949cf22285f1bae3f27"
DEMO_MULTISIG = "2N2KSvuje46PJoqCTimu8FeNZb8QqSUre2d"
DEMO_P2PKH = "mipcBbFg9gMiCh81Kj8tqqdgoZub1ZJRfn"


@pytest.fixture()
def tmp_wallets(tmp_path, monkeypatch):
    """Redirect wallets/ to a temp folder so tests never touch real keys."""
    monkeypatch.setattr(wallet_utils, "DEFAULT_WALLET_DIR", tmp_path)
    return tmp_path


def test_redeem_script_bytes_are_exactly_op2_pk1_pk2_op2_checkmultisig():
    script = t2.build_redeem_script(PK1, PK2)
    assert script.hex() == "52" + "21" + PK1 + "21" + PK2 + "52" + "ae"
    assert len(script) == 71


def test_key_order_changes_script_and_address():
    a = t2.build_redeem_script(PK1, PK2)
    b = t2.build_redeem_script(PK2, PK1)
    assert a != b
    assert t2.redeem_script_to_address(a) != t2.redeem_script_to_address(b)


@pytest.mark.parametrize("bad", ["", "zz", "02" * 10, "02" + "ff" * 32, None])
def test_bad_public_keys_are_rejected(bad):
    with pytest.raises(ValueError, match="Public key 1 "):
        t2.build_redeem_script(bad, PK2)
    with pytest.raises(ValueError, match="Public key 2 "):
        t2.build_redeem_script(PK1, bad)


def test_identical_public_keys_are_rejected():
    with pytest.raises(ValueError, match="different"):
        t2.build_redeem_script(PK1, PK1)


def test_generate_saves_complete_consistent_wallet(tmp_wallets):
    wallet = t2.generate_multisig_2of2_wallet(save_name="unit_test")
    assert set(wallet) == {
        "private_key1_wif", "private_key2_wif", "public_key1_hex", "public_key2_hex",
        "redeem_script_hex", "address", "wallet_file",
    }
    assert wallet["address"].startswith("2")
    saved = json.loads((tmp_wallets / "unit_test.json").read_text(encoding="utf-8"))
    t2.validate_multisig_wallet(saved)


def test_generate_refuses_to_overwrite_existing_wallet(tmp_wallets):
    first = t2.generate_multisig_2of2_wallet(save_name="keep_me")
    with pytest.raises(ValueError, match="already exists"):
        t2.generate_multisig_2of2_wallet(save_name="keep_me")
    saved = json.loads((tmp_wallets / "keep_me.json").read_text(encoding="utf-8"))
    assert saved["private_key1_wif"] == first["private_key1_wif"]


def test_generate_without_saving_writes_nothing(tmp_wallets):
    assert t2.generate_multisig_2of2_wallet(save_name=None)["wallet_file"] is None
    assert list(tmp_wallets.iterdir()) == []


def test_generate_default_name_and_wallet_type(tmp_wallets):
    wallet = t2.generate_multisig_2of2_wallet()
    assert wallet["wallet_file"] == str(tmp_wallets / "task2_multisig.json")
    saved = json.loads((tmp_wallets / "task2_multisig.json").read_text(encoding="utf-8"))
    assert saved["type"] == "p2sh_multisig_2of2"


def test_generate_saves_nothing_when_self_check_fails(tmp_wallets):
    with patch("task2_multisig.validate_multisig_wallet", side_effect=ValueError("broken")):
        with pytest.raises(ValueError, match="broken"):
            t2.generate_multisig_2of2_wallet(save_name="never_saved")
    assert list(tmp_wallets.iterdir()) == []


@pytest.mark.parametrize(
    "field",
    ["private_key1_wif", "private_key2_wif", "public_key1_hex", "redeem_script_hex", "address"],
)
def test_validate_detects_mixed_up_setups(field):
    mine = t2.generate_multisig_2of2_wallet(save_name=None)
    other = t2.generate_multisig_2of2_wallet(save_name=None)
    mine[field] = other[field]
    with pytest.raises(ValueError):
        t2.validate_multisig_wallet(mine)


@pytest.mark.parametrize("n", ["1", "2"])
def test_validate_names_the_private_key_that_does_not_match(n):
    mine = t2.generate_multisig_2of2_wallet(save_name=None)
    other = t2.generate_multisig_2of2_wallet(save_name=None)
    mine[f"private_key{n}_wif"] = other[f"private_key{n}_wif"]
    message = f"private_key{n}_wif does not match public_key{n}_hex"
    with pytest.raises(ValueError, match=message):
        t2.validate_multisig_wallet(mine)


def test_validate_reports_damaged_wif_and_missing_fields():
    wallet = t2.generate_multisig_2of2_wallet(save_name=None)
    for bad in ("", "abc", "0OIl", wallet["private_key1_wif"][:-1], 5):
        with pytest.raises(ValueError, match="not a valid Testnet WIF"):
            t2.validate_multisig_wallet({**wallet, "private_key1_wif": bad})
    for field in t2.HANDOVER_PUBLIC_FIELDS:
        broken = {k: v for k, v in wallet.items() if k != field}
        with pytest.raises(ValueError, match=f"missing: {field}"):
            t2.validate_multisig_wallet(broken)


def _utxo(value: int, confirmed: bool = True) -> UTXO:
    return UTXO(txid="ab" * 32, vout=1, value=value, confirmed=confirmed, block_height=1)


def test_find_utxo_returns_largest_and_errors_when_empty():
    with patch("task2_multisig.TestnetAPIClient") as client:
        client.return_value.get_utxos.return_value = [_utxo(1_000), _utxo(9_000)]
        assert t2.find_multisig_utxo("2N_demo", network="testnet4").value == 9_000
        client.assert_called_with(network="testnet4")
        client.return_value.get_utxos.assert_called_with("2N_demo", confirmed_only=True)
        client.return_value.get_utxos.return_value = []
        with pytest.raises(ValueError, match="No spendable UTXO"):
            t2.find_multisig_utxo("2N_demo")


def test_handover_never_contains_private_keys():
    wallet = t2.generate_multisig_2of2_wallet(save_name=None)
    text = json.dumps(t2.build_handover(wallet, _utxo(8_000), "testnet3"))
    assert wallet["private_key1_wif"] not in text
    assert wallet["private_key2_wif"] not in text
    assert "private" not in text
    t2.validate_multisig_wallet(json.loads(text))


def test_handover_contains_exactly_the_public_data():
    wallet = t2.generate_multisig_2of2_wallet(save_name=None)
    expected = {field: wallet[field] for field in
                ("address", "redeem_script_hex", "public_key1_hex", "public_key2_hex")}
    expected["network"] = "testnet3"
    expected["utxo"] = {
        "txid": "ab" * 32, "vout": 1, "value_sats": 8_000, "confirmed": True, "block_height": 1,
    }
    assert t2.build_handover(wallet, _utxo(8_000), "testnet3") == expected


def test_handover_refuses_inconsistent_wallet():
    wallet = t2.generate_multisig_2of2_wallet(save_name=None)
    wallet["address"] = DEMO_MULTISIG
    with pytest.raises(ValueError, match="address"):
        t2.build_handover(wallet, _utxo(8_000), "testnet3")


def test_cli_generate_never_prints_private_keys(tmp_wallets, capsys):
    assert cli_main(["task2", "generate", "--name", "cli_demo"]) == 0
    out = capsys.readouterr().out
    saved = json.loads((tmp_wallets / "cli_demo.json").read_text(encoding="utf-8"))
    assert saved["address"] in out
    assert saved["private_key1_wif"] not in out and saved["private_key2_wif"] not in out


def test_cli_generate_twice_fails_cleanly_and_keeps_the_first_wallet(tmp_wallets, capsys):
    assert cli_main(["task2", "generate", "--name", "once"]) == 0
    before = (tmp_wallets / "once.json").read_bytes()
    capsys.readouterr()
    assert cli_main(["task2", "generate", "--name", "once"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("[ERROR] Wallet 'once' already exists")
    assert (tmp_wallets / "once.json").read_bytes() == before


def test_cli_spend_never_creates_a_wallet(tmp_wallets, capsys):
    # Holds before and after Part B: spending with an unknown wallet must fail and write nothing.
    code = cli_main([
        "task2", "spend", "--wallet", "missing", "--txid", "ab" * 32, "--vout", "0",
        "--utxo-value", "5000", "--to", DEMO_P2PKH, "--amount", "1000",
    ])
    assert code in (1, 2)
    assert capsys.readouterr().err.strip() != ""
    assert list(tmp_wallets.iterdir()) == []


def test_shared_fee_helper_matches_task1_fallback_numbers():
    # Task 1 fallback used 10 + 148 + 34 * n. The shared helper must not change Task 1 fees.
    for outputs in (1, 2):
        assert estimate_tx_vbytes(1, outputs) == 10 + 148 + 34 * outputs
    assert estimate_tx_vbytes(3, 1) == 10 + 3 * 148 + 34
    assert estimate_tx_vbytes(1, 2, is_p2sh_2of2=True) == 10 + 260 + 68
    assert calculate_fee(1, 2, fee_rate_sat_vb=2, is_p2sh_2of2=True) == 676
    assert calculate_fee(1, 1, fee_rate_sat_vb=2, is_p2sh_2of2=True) == 608
    assert calculate_fee(fee_rate_sat_vb=1) == 192  # defaults: 1 P2PKH input, 1 output


@pytest.mark.parametrize("bad", [0, -1, True, 1.0, "1", None])
def test_fee_helpers_reject_bad_numbers(bad):
    for call in (
        lambda: estimate_tx_vbytes(bad, 1),
        lambda: estimate_tx_vbytes(1, bad),
        lambda: calculate_fee(1, 1, fee_rate_sat_vb=bad),
    ):
        with pytest.raises(ValueError, match="positive integer"):
            call()


def _outputs(**overrides):
    params = dict(utxo_value=10_000, amount_to_send=5_000, destination_address=DEMO_P2PKH,
                  change_address=DEMO_MULTISIG, fee_sats=500)
    return build_outputs_with_change(**{**params, **overrides})


def test_outputs_pay_the_right_addresses():
    pay, change = _outputs()
    assert (pay.nValue, change.nValue) == (5_000, 4_500)
    assert pay.scriptPubKey == CBitcoinAddress(DEMO_P2PKH).to_scriptPubKey()
    assert change.scriptPubKey == CBitcoinAddress(DEMO_MULTISIG).to_scriptPubKey()


@pytest.mark.parametrize(
    "change_left, expected",
    [(0, [5_000]), (545, [5_000]), (546, [5_000, 546]), (547, [5_000, 547])],
)
def test_change_boundary_is_exactly_the_dust_limit(change_left, expected):
    outputs = _outputs(utxo_value=5_500 + change_left)
    assert [output.nValue for output in outputs] == expected


def test_amount_and_balance_boundaries():
    assert _outputs(amount_to_send=546)[0].nValue == 546
    with pytest.raises(ValueError, match="dust"):
        _outputs(amount_to_send=545)
    with pytest.raises(ValueError, match="Insufficient"):
        _outputs(utxo_value=5_499)


@pytest.mark.parametrize("field", ["utxo_value", "amount_to_send", "fee_sats"])
def test_outputs_reject_bad_numbers(field):
    for bad in (0, -1, True, 6_000.0, "6000", None):
        with pytest.raises(ValueError, match=f"{field} must be a positive integer"):
            _outputs(**{field: bad})
