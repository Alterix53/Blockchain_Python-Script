"""Offline Bitcoin Script Verification Tests (`VerifyScript`).

Owner: Member 5 (QA — Script Verification & Diagrams)

Once Member 2 (`task1_p2pkh.py`) and Members 3 & 4 (`task2_multisig.py`) implement
their transaction signing functions, remove `@pytest.mark.skip` and implement
each test case using `bitcoin.core.scripteval.VerifyScript`.
"""

from __future__ import annotations

import pytest


@pytest.mark.skip(reason="Pending Member 2 implementation of task1_p2pkh.py")
def test_p2pkh_valid_signature_passes_verify_script():
    """Valid P2PKH scriptSig + scriptPubKey should pass VerifyScript."""


@pytest.mark.skip(reason="Pending Member 2 implementation of task1_p2pkh.py")
def test_p2pkh_wrong_private_key_fails_verify_script():
    """Signing a P2PKH UTXO with a mismatched private key must fail VerifyScript."""


@pytest.mark.skip(reason="Pending Members 3 & 4 implementation of task2_multisig.py")
def test_multisig_2of2_valid_signatures_pass_verify_script():
    """Valid 2-of-2 P2SH multisig ([OP_0, sig1, sig2, redeemScript]) must pass VerifyScript."""


@pytest.mark.skip(reason="Pending Members 3 & 4 implementation of task2_multisig.py")
def test_multisig_2of2_missing_second_signature_fails():
    """Providing only 1 of 2 signatures must fail VerifyScript."""


@pytest.mark.skip(reason="Pending Members 3 & 4 implementation of task2_multisig.py")
def test_multisig_2of2_missing_dummy_op0_fails():
    """Omitting leading OP_0 (OP_CHECKMULTISIG off-by-one bug) must fail VerifyScript."""


@pytest.mark.skip(reason="Pending Members 3 & 4 implementation of task2_multisig.py")
def test_multisig_2of2_reversed_signature_order_fails():
    """Providing [OP_0, sig2, sig1, redeemScript] in wrong order must fail VerifyScript."""
