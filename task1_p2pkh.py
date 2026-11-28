"""Task 1: Basic Script Execution — Pay-to-Public-Key-Hash (P2PKH).

Owner: Member 2 (Developer — Task 1)

Interface Contract (defined by Member 1 so `main.py` and `tests/test_scripts.py`
can integrate seamlessly once implemented):
- `generate_p2pkh_wallet(save_name="task1_p2pkh")`
- `create_signed_p2pkh_tx(...)`
- `spend_p2pkh_funds(...)`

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


def generate_p2pkh_wallet(save_name: Optional[str] = "task1_p2pkh") -> dict[str, Any]:
    """Generate a random Testnet private key, public key, and P2PKH address.

    Expected return dict keys:
        - `private_key_wif` (str): WIF-encoded Testnet private key
        - `public_key_hex` (str): Hex-encoded compressed public key
        - `address` (str): Testnet P2PKH address (`m...` or `n...`)
        - `script_pubkey_hex` (str): Hex-encoded locking script
        - `wallet_file` (str | None): Path to saved JSON file if `save_name` is set
    """
    raise NotImplementedError(
        "Task 1 (`generate_p2pkh_wallet`) is owned by Member 2 and not yet implemented."
    )


def create_signed_p2pkh_tx(
    private_key_wif: str,
    txid: str,
    output_index: int,
    utxo_value: int,
    destination_address: str,
    amount_to_send: int,
    fee_sats: Optional[int] = None,
    change_address: Optional[str] = None,
) -> CMutableTransaction:
    """Build and sign a P2PKH spending transaction (`SIGHASH_ALL`).

    Must produce a valid `CMutableTransaction` whose `vin[0].scriptSig` passes
    `VerifyScript(tx.vin[0].scriptSig, source_scriptPubKey, tx, 0, (SCRIPT_VERIFY_P2SH,))`.
    """
    raise NotImplementedError(
        "Task 1 (`create_signed_p2pkh_tx`) is owned by Member 2 and not yet implemented."
    )


def spend_p2pkh_funds(
    private_key_wif: str,
    txid: str,
    output_index: int,
    utxo_value: int,
    destination_address: str,
    amount_to_send: int,
    fee_sats: Optional[int] = None,
    change_address: Optional[str] = None,
    network: Optional[str] = None,
) -> dict[str, Any]:
    """Sign and broadcast a P2PKH transaction to Bitcoin Testnet.

    Expected return dict keys:
        - `txid` (str): Broadcast transaction ID
        - `raw_tx_hex` (str): Serialized signed transaction hex
        - `explorer_url` (str): Public Explorer link for the broadcast TXID
    """
    raise NotImplementedError(
        "Task 1 (`spend_p2pkh_funds`) is owned by Member 2 and not yet implemented."
    )
