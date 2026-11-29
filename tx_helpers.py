"""Shared Bitcoin transaction building utilities for Task 1 (P2PKH) and Task 2 (Multisig).

Ownership split:
- `tx_to_hex` & `DUST_THRESHOLD_SATS`: Member 1 (Core utility)
- `create_txin`, `create_txout`: Member 2 (Task 1 — input/output builders)
- `estimate_tx_vbytes`, `calculate_fee`, `build_outputs_with_change`: Members 3 & 4 (Task 2 — fee & change logic)
"""

from __future__ import annotations

import re

from config import DEFAULT_FEE_RATE, init_bitcoin_network
from wallet_utils import is_valid_testnet_address

# Ensure Testnet parameters & OpenSSL are ready before importing bitcoin.core
init_bitcoin_network()

from bitcoin.core import CMutableTxIn, CMutableTxOut, COutPoint, CTransaction, lx
from bitcoin.wallet import CBitcoinAddress

DUST_THRESHOLD_SATS = 546
_TXID_HEX_RE = re.compile(r"^[0-9a-fA-F]{64}$")


def create_txin(
    txid: str,
    output_index: int,
    sequence: int = 0xFFFFFFFF,
) -> CMutableTxIn:
    """Create a transaction input referencing a previous UTXO.

    Owner: Member 2 (Task 1)

    Requirements:
    - Validate `txid` is a 64-character hexadecimal string, `output_index >= 0`,
      and `0 <= sequence <= 0xFFFFFFFF`.
    - Convert big-endian display `txid` to little-endian internal byte order
      using `lx(txid)` and construct `CMutableTxIn(COutPoint(...), nSequence=sequence)`.
    """
    if not isinstance(txid, str) or not _TXID_HEX_RE.fullmatch(txid.strip()):
        raise ValueError("txid must be a 64-character hexadecimal string.")
    if isinstance(output_index, bool) or not isinstance(output_index, int) or not (0 <= output_index <= 0xFFFFFFFF):
        raise ValueError("output_index must be a non-negative 32-bit integer.")
    if isinstance(sequence, bool) or not isinstance(sequence, int) or not (0 <= sequence <= 0xFFFFFFFF):
        raise ValueError("sequence must be an integer between 0 and 0xFFFFFFFF.")

    prevout = COutPoint(lx(txid.strip()), output_index)
    return CMutableTxIn(prevout, nSequence=sequence)


def create_txout(
    amount_sats: int,
    destination_address: str,
) -> CMutableTxOut:
    """Create a transaction output locking `amount_sats` to a Testnet address.

    Owner: Member 2 (Task 1)

    Requirements:
    - Validate `amount_sats > 0` (integer, not bool) and `is_valid_testnet_address(destination_address)`.
    - Convert `destination_address` to `scriptPubKey` via `CBitcoinAddress(...).to_scriptPubKey()`
      and return `CMutableTxOut(amount_sats, script_pubkey)`.
    """
    if isinstance(amount_sats, bool) or not isinstance(amount_sats, int) or amount_sats <= 0:
        raise ValueError("amount_sats must be a positive integer.")
    if not isinstance(destination_address, str) or not is_valid_testnet_address(destination_address):
        raise ValueError(f"Invalid Bitcoin Testnet address: {destination_address!r}")

    script_pubkey = CBitcoinAddress(destination_address.strip()).to_scriptPubKey()
    return CMutableTxOut(amount_sats, script_pubkey)


def estimate_tx_vbytes(
    num_inputs: int,
    num_outputs: int,
    is_p2sh_2of2: bool = False,
) -> int:
    """Estimate legacy transaction size in virtual bytes (vB).

    Owner: Members 3 & 4 (Task 2)

    Expected formula:
    - Overhead: 10 vB (version + input/output varints + locktime)
    - P2PKH input: ~148 vB
    - P2SH 2-of-2 multisig input: ~297 vB (OP_0 + 2 DER sigs + 2-of-2 redeemScript)
    - Legacy P2PKH/P2SH output: ~34 vB
    """
    raise NotImplementedError(
        "Helper `estimate_tx_vbytes` is owned by Members 3 & 4 and not yet implemented."
    )


def calculate_fee(
    num_inputs: int = 1,
    num_outputs: int = 1,
    fee_rate_sat_vb: int = DEFAULT_FEE_RATE,
    is_p2sh_2of2: bool = False,
) -> int:
    """Calculate miner fee in satoshis for the given transaction shape and fee rate.

    Owner: Members 3 & 4 (Task 2)

    Requirements:
    - Validate `fee_rate_sat_vb > 0`.
    - Return `estimate_tx_vbytes(...) * fee_rate_sat_vb`.
    """
    raise NotImplementedError(
        "Helper `calculate_fee` is owned by Members 3 & 4 and not yet implemented."
    )


def build_outputs_with_change(
    utxo_value: int,
    amount_to_send: int,
    destination_address: str,
    change_address: str,
    fee_sats: int,
    dust_limit: int = DUST_THRESHOLD_SATS,
) -> list[CMutableTxOut]:
    """Build transaction outputs, adding a change output when above the dust threshold.

    Owner: Members 3 & 4 (Task 2)

    Requirements:
    - Validate positive `utxo_value`, `amount_to_send`, `fee_sats`.
    - Raise `ValueError` if `amount_to_send < dust_limit` or `utxo_value < amount_to_send + fee_sats`.
    - Create primary output via `create_txout(amount_to_send, destination_address)`.
    - If `change_sats = utxo_value - amount_to_send - fee_sats >= dust_limit`,
      append a change output via `create_txout(change_sats, change_address)`;
      otherwise donate tiny dust change to the miner fee.
    """
    raise NotImplementedError(
        "Helper `build_outputs_with_change` is owned by Members 3 & 4 and not yet implemented."
    )


def tx_to_hex(tx: CTransaction) -> str:
    """Serialize a python-bitcoinlib transaction object into lowercase hex."""
    return tx.serialize().hex()
