"""Offline Bitcoin Script Verification Tests (`VerifyScript`).

Owner: Member 5 (QA — Script Verification & Diagrams)

Verifies P2PKH (`task1_p2pkh.py`) and 2-of-2 P2SH Multisig (`task2_multisig.py`)
locking and unlocking scripts offline using `bitcoin.core.scripteval.VerifyScript`.
"""

from __future__ import annotations

import pytest

from config import init_bitcoin_network
from task1_p2pkh import create_signed_p2pkh_tx, generate_p2pkh_wallet
from task2_multisig import create_signed_multisig_tx, generate_multisig_2of2_wallet

init_bitcoin_network()

from bitcoin.core import ValidationError, x
from bitcoin.core.script import CScript, OP_0
from bitcoin.core.scripteval import (
    SCRIPT_VERIFY_CLEANSTACK,
    SCRIPT_VERIFY_NULLDUMMY,
    SCRIPT_VERIFY_P2SH,
    VerifyScript,
)
from bitcoin.wallet import CBitcoinAddress

_SAMPLE_TXID = "a" * 64
_P2PKH_VERIFY_FLAGS = (SCRIPT_VERIFY_P2SH, SCRIPT_VERIFY_CLEANSTACK)
_MULTISIG_VERIFY_FLAGS = (
    SCRIPT_VERIFY_P2SH,
    SCRIPT_VERIFY_NULLDUMMY,
    SCRIPT_VERIFY_CLEANSTACK,
)


def _make_p2pkh_destination() -> str:
    return generate_p2pkh_wallet(save_name=None)["address"]


def test_p2pkh_valid_signature_passes_verify_script():
    """Valid P2PKH scriptSig + scriptPubKey should pass VerifyScript."""
    wallet = generate_p2pkh_wallet(save_name=None)
    dest_address = _make_p2pkh_destination()

    tx = create_signed_p2pkh_tx(
        private_key_wif=wallet["private_key_wif"],
        txid=_SAMPLE_TXID,
        output_index=0,
        utxo_value=20_000,
        destination_address=dest_address,
        amount_to_send=10_000,
    )

    source_script_pubkey = CScript(x(wallet["script_pubkey_hex"]))
    VerifyScript(
        tx.vin[0].scriptSig,
        source_script_pubkey,
        tx,
        0,
        _P2PKH_VERIFY_FLAGS,
    )
    assert len(tx.vout) == 2
    assert tx.vout[0].nValue == 10_000


def test_p2pkh_wrong_private_key_fails_verify_script():
    """Signing a P2PKH UTXO with a mismatched private key must fail VerifyScript."""
    owner_wallet = generate_p2pkh_wallet(save_name=None)
    attacker_wallet = generate_p2pkh_wallet(save_name=None)
    dest_address = _make_p2pkh_destination()

    # Transaction is signed with attacker's key instead of owner's key
    tx = create_signed_p2pkh_tx(
        private_key_wif=attacker_wallet["private_key_wif"],
        txid=_SAMPLE_TXID,
        output_index=0,
        utxo_value=20_000,
        destination_address=dest_address,
        amount_to_send=10_000,
    )

    owner_script_pubkey = CScript(x(owner_wallet["script_pubkey_hex"]))
    with pytest.raises(ValidationError):
        VerifyScript(
            tx.vin[0].scriptSig,
            owner_script_pubkey,
            tx,
            0,
            _P2PKH_VERIFY_FLAGS,
        )


def test_multisig_2of2_valid_signatures_pass_verify_script():
    """Valid 2-of-2 P2SH multisig ([OP_0, sig1, sig2, redeemScript]) must pass VerifyScript."""
    wallet = generate_multisig_2of2_wallet(save_name=None)
    dest_address = _make_p2pkh_destination()

    tx = create_signed_multisig_tx(
        private_key1_wif=wallet["private_key1_wif"],
        private_key2_wif=wallet["private_key2_wif"],
        redeem_script_hex=wallet["redeem_script_hex"],
        txid=_SAMPLE_TXID,
        output_index=0,
        utxo_value=50_000,
        destination_address=dest_address,
        amount_to_send=30_000,
    )

    source_script_pubkey = CBitcoinAddress(wallet["address"]).to_scriptPubKey()
    VerifyScript(
        tx.vin[0].scriptSig,
        source_script_pubkey,
        tx,
        0,
        _MULTISIG_VERIFY_FLAGS,
    )
    assert len(tx.vout) == 2
    assert tx.vout[0].nValue == 30_000


def test_multisig_2of2_missing_second_signature_fails():
    """Providing only 1 of 2 signatures must fail VerifyScript."""
    wallet = generate_multisig_2of2_wallet(save_name=None)
    dest_address = _make_p2pkh_destination()

    tx = create_signed_multisig_tx(
        private_key1_wif=wallet["private_key1_wif"],
        private_key2_wif=wallet["private_key2_wif"],
        redeem_script_hex=wallet["redeem_script_hex"],
        txid=_SAMPLE_TXID,
        output_index=0,
        utxo_value=50_000,
        destination_address=dest_address,
        amount_to_send=30_000,
    )

    _, sig1, _sig2, redeem_script = list(tx.vin[0].scriptSig)
    tx.vin[0].scriptSig = CScript([OP_0, sig1, redeem_script])

    source_script_pubkey = CBitcoinAddress(wallet["address"]).to_scriptPubKey()
    with pytest.raises(ValidationError):
        VerifyScript(
            tx.vin[0].scriptSig,
            source_script_pubkey,
            tx,
            0,
            _MULTISIG_VERIFY_FLAGS,
        )


def test_multisig_2of2_missing_dummy_op0_fails():
    """Omitting leading OP_0 (OP_CHECKMULTISIG off-by-one bug) must fail VerifyScript."""
    wallet = generate_multisig_2of2_wallet(save_name=None)
    dest_address = _make_p2pkh_destination()

    tx = create_signed_multisig_tx(
        private_key1_wif=wallet["private_key1_wif"],
        private_key2_wif=wallet["private_key2_wif"],
        redeem_script_hex=wallet["redeem_script_hex"],
        txid=_SAMPLE_TXID,
        output_index=0,
        utxo_value=50_000,
        destination_address=dest_address,
        amount_to_send=30_000,
    )

    _, sig1, sig2, redeem_script = list(tx.vin[0].scriptSig)
    tx.vin[0].scriptSig = CScript([sig1, sig2, redeem_script])

    source_script_pubkey = CBitcoinAddress(wallet["address"]).to_scriptPubKey()
    with pytest.raises(ValidationError):
        VerifyScript(
            tx.vin[0].scriptSig,
            source_script_pubkey,
            tx,
            0,
            _MULTISIG_VERIFY_FLAGS,
        )


def test_multisig_2of2_reversed_signature_order_fails():
    """Providing [OP_0, sig2, sig1, redeemScript] in wrong order must fail VerifyScript."""
    wallet = generate_multisig_2of2_wallet(save_name=None)
    dest_address = _make_p2pkh_destination()

    tx = create_signed_multisig_tx(
        private_key1_wif=wallet["private_key1_wif"],
        private_key2_wif=wallet["private_key2_wif"],
        redeem_script_hex=wallet["redeem_script_hex"],
        txid=_SAMPLE_TXID,
        output_index=0,
        utxo_value=50_000,
        destination_address=dest_address,
        amount_to_send=30_000,
    )

    _, sig1, sig2, redeem_script = list(tx.vin[0].scriptSig)
    tx.vin[0].scriptSig = CScript([OP_0, sig2, sig1, redeem_script])

    source_script_pubkey = CBitcoinAddress(wallet["address"]).to_scriptPubKey()
    with pytest.raises(ValidationError):
        VerifyScript(
            tx.vin[0].scriptSig,
            source_script_pubkey,
            tx,
            0,
            _MULTISIG_VERIFY_FLAGS,
        )
