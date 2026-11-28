"""Task 2: Multisignature Transactions — 2-of-2 Multisig (P2SH).

Owner: Members 3 & 4 (Developers — Task 2)

Interface Contract (defined by Member 1 so `main.py` and `tests/test_scripts.py`
can integrate seamlessly once implemented):
- `generate_multisig_2of2_wallet(save_name="task2_multisig")`
- `create_signed_multisig_tx(...)`
- `spend_multisig_funds(...)`

Implementation Reminder (Bitcoin Script OP_CHECKMULTISIG off-by-one bug):
    scriptSig MUST start with an extra dummy `OP_0`:
    `CScript([OP_0, sig1, sig2, redeem_script])`

Shared utilities ready to import from Member 1:
- `from config import init_bitcoin_network`
- `from tx_helpers import create_txin, create_txout, calculate_fee, build_outputs_with_change`
- `from wallet_utils import save_wallet_data, load_wallet_data`
- `from testnet_api import TestnetAPIClient, broadcast_tx`
"""

from __future__ import annotations

from typing import Any, Optional

from config import init_bitcoin_network

init_bitcoin_network()

from bitcoin.core import CMutableTransaction


def generate_multisig_2of2_wallet(
    save_name: Optional[str] = "task2_multisig",
) -> dict[str, Any]:
    """Generate 2 random Testnet keypairs, 2-of-2 redeemScript, and P2SH address.

    Expected return dict keys:
        - `private_key1_wif` (str)
        - `private_key2_wif` (str)
        - `public_key1_hex` (str)
        - `public_key2_hex` (str)
        - `redeem_script_hex` (str): `OP_2 <pk1> <pk2> OP_2 OP_CHECKMULTISIG`
        - `address` (str): Testnet P2SH address (`2...`)
        - `wallet_file` (str | None): Path to saved JSON file if `save_name` is set
    """
    raise NotImplementedError(
        "Task 2 (`generate_multisig_2of2_wallet`) is owned by Members 3 & 4 and not yet implemented."
    )


def create_signed_multisig_tx(
    private_key1_wif: str,
    private_key2_wif: str,
    redeem_script_hex: str,
    txid: str,
    output_index: int,
    utxo_value: int,
    destination_address: str,
    amount_to_send: int,
    fee_sats: Optional[int] = None,
    change_address: Optional[str] = None,
) -> CMutableTransaction:
    """Build and sign a 2-of-2 P2SH multisig spending transaction (`SIGHASH_ALL`).

    Must sign the redeemScript with both keys (matching the key order in
    `redeem_script`) and include leading `OP_0` in `scriptSig`.
    """
    raise NotImplementedError(
        "Task 2 (`create_signed_multisig_tx`) is owned by Members 3 & 4 and not yet implemented."
    )


def spend_multisig_funds(
    private_key1_wif: str,
    private_key2_wif: str,
    redeem_script_hex: str,
    txid: str,
    output_index: int,
    utxo_value: int,
    destination_address: str,
    amount_to_send: int,
    fee_sats: Optional[int] = None,
    change_address: Optional[str] = None,
    network: Optional[str] = None,
) -> dict[str, Any]:
    """Sign and broadcast a 2-of-2 P2SH multisig transaction to Bitcoin Testnet.

    Expected return dict keys:
        - `txid` (str): Broadcast transaction ID
        - `raw_tx_hex` (str): Serialized signed transaction hex
        - `explorer_url` (str): Public Explorer link for the broadcast TXID
    """
    raise NotImplementedError(
        "Task 2 (`spend_multisig_funds`) is owned by Members 3 & 4 and not yet implemented."
    )
