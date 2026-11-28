"""Shared Bitcoin transaction building utilities for Task 1 (P2PKH) and Task 2 (Multisig).

Implements the helper functions referenced in Lab 02.pdf (`create_txin`, `create_txout`)
plus fee estimation and change-output calculation so Member 2 and Member 3 can focus
strictly on script generation and signing.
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
_TXID_RE = re.compile(r"^[0-9a-fA-F]{64}$")


def create_txin(
    txid: str,
    output_index: int,
    sequence: int = 0xFFFFFFFF,
) -> CMutableTxIn:
    """Create a transaction input referencing a previous UTXO.

    Handles the big-endian display TXID -> little-endian internal byte-order
    conversion via `lx(txid)`.
    """
    if not isinstance(txid, str) or not _TXID_RE.match(txid.strip()):
        raise ValueError("txid must be a 64-character hexadecimal string.")
    if not isinstance(output_index, int) or isinstance(output_index, bool) or output_index < 0:
        raise ValueError("output_index (vout) must be a non-negative integer.")
    if not isinstance(sequence, int) or not (0 <= sequence <= 0xFFFFFFFF):
        raise ValueError("sequence must be an integer between 0 and 0xFFFFFFFF.")

    outpoint = COutPoint(lx(txid.strip()), output_index)
    return CMutableTxIn(outpoint, nSequence=sequence)


def create_txout(
    amount_sats: int,
    destination_address: str,
) -> CMutableTxOut:
    """Create a transaction output locking `amount_sats` to a Testnet address."""
    if not isinstance(amount_sats, int) or isinstance(amount_sats, bool) or amount_sats <= 0:
        raise ValueError("amount_sats must be a positive integer.")
    if not is_valid_testnet_address(destination_address):
        raise ValueError(f"Invalid Bitcoin Testnet address: {destination_address!r}")

    script_pubkey = CBitcoinAddress(destination_address.strip()).to_scriptPubKey()
    return CMutableTxOut(amount_sats, script_pubkey)


def estimate_tx_vbytes(
    num_inputs: int,
    num_outputs: int,
    is_p2sh_2of2: bool = False,
) -> int:
    """Estimate legacy transaction size in virtual bytes (vB).

    - Overhead: 10 vB (version + input/output varints + locktime)
    - P2PKH input: ~148 vB
    - P2SH 2-of-2 multisig input: ~297 vB (OP_0 + 2 DER sigs + 2-of-2 redeemScript)
    - Legacy P2PKH/P2SH output: ~34 vB
    """
    if num_inputs <= 0 or num_outputs <= 0:
        raise ValueError("num_inputs and num_outputs must be positive integers.")
    input_size = 297 if is_p2sh_2of2 else 148
    return 10 + (num_inputs * input_size) + (num_outputs * 34)


def calculate_fee(
    num_inputs: int = 1,
    num_outputs: int = 1,
    fee_rate_sat_vb: int = DEFAULT_FEE_RATE,
    is_p2sh_2of2: bool = False,
) -> int:
    """Calculate miner fee in satoshis for the given transaction shape and fee rate."""
    if fee_rate_sat_vb <= 0:
        raise ValueError("fee_rate_sat_vb must be a positive integer.")
    vbytes = estimate_tx_vbytes(num_inputs, num_outputs, is_p2sh_2of2=is_p2sh_2of2)
    return vbytes * fee_rate_sat_vb


def build_outputs_with_change(
    utxo_value: int,
    amount_to_send: int,
    destination_address: str,
    change_address: str,
    fee_sats: int,
    dust_limit: int = DUST_THRESHOLD_SATS,
) -> list[CMutableTxOut]:
    """Build transaction outputs, adding a change output when above the dust threshold.

    If `change` is positive but below `dust_limit`, the tiny remainder is donated
    to the miner fee rather than creating an unspendable dust output.
    """
    if utxo_value <= 0:
        raise ValueError("utxo_value must be positive.")
    if amount_to_send <= 0:
        raise ValueError("amount_to_send must be positive.")
    if fee_sats <= 0:
        raise ValueError("fee_sats must be positive.")
    if amount_to_send < dust_limit:
        raise ValueError(
            f"amount_to_send ({amount_to_send} sats) is below dust threshold ({dust_limit} sats)."
        )

    total_required = amount_to_send + fee_sats
    if utxo_value < total_required:
        raise ValueError(
            f"Insufficient UTXO value ({utxo_value} sats) for amount "
            f"({amount_to_send} sats) + fee ({fee_sats} sats) = {total_required} sats."
        )

    outputs = [create_txout(amount_to_send, destination_address)]
    change_sats = utxo_value - total_required

    if change_sats >= dust_limit:
        outputs.append(create_txout(change_sats, change_address))

    return outputs


def tx_to_hex(tx: CTransaction) -> str:
    """Serialize a python-bitcoinlib transaction object into lowercase hex."""
    return tx.serialize().hex()
