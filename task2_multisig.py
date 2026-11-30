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

import os
from typing import Any, Optional

from config import init_bitcoin_network
from testnet_api import TestnetAPIClient, UTXO
from wallet_utils import get_wallet_dir, save_wallet_data

init_bitcoin_network()

from bitcoin.base58 import Base58Error
from bitcoin.core import CMutableTransaction, x
from bitcoin.core.key import CPubKey
from bitcoin.core.script import CScript, OP_2, OP_CHECKMULTISIG
from bitcoin.wallet import CBitcoinSecret, P2SHBitcoinAddress

# ---------------------------------------------------------------------------
# Part A - Multisig setup & lock funds
# ---------------------------------------------------------------------------

# Only these wallet fields may leave the machine. Private keys are NOT in this list.
HANDOVER_PUBLIC_FIELDS = (
    "address",
    "redeem_script_hex",
    "public_key1_hex",
    "public_key2_hex",
)


def build_redeem_script(public_key1_hex: str, public_key2_hex: str) -> CScript:
    """Build `OP_2 <pk1> <pk2> OP_2 OP_CHECKMULTISIG` from two compressed public keys.

    Key order is significant: swapping the keys gives a different script, a different
    HASH160 and therefore a different P2SH address.
    """
    public_keys: list[CPubKey] = []
    for label, key_hex in (("1", public_key1_hex), ("2", public_key2_hex)):
        try:
            public_key = CPubKey(x(key_hex.strip()))
        except (ValueError, AttributeError) as exc:
            raise ValueError(f"Public key {label} is not valid hex.") from exc
        if not (public_key.is_fullyvalid and public_key.is_compressed):
            raise ValueError(f"Public key {label} must be a valid 33-byte compressed key.")
        public_keys.append(public_key)
    if public_keys[0] == public_keys[1]:
        raise ValueError("The two public keys must be different for a real 2-of-2.")
    return CScript([OP_2, public_keys[0], public_keys[1], OP_2, OP_CHECKMULTISIG])


def redeem_script_to_address(redeem_script: CScript) -> str:
    """Return the Testnet P2SH address (`2...`) committing to HASH160(redeem_script)."""
    return str(P2SHBitcoinAddress.from_redeemScript(redeem_script))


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
    if save_name is not None:
        wallet_path = get_wallet_dir() / f"{save_name.strip()}.json"
        if wallet_path.exists():
            # `save_wallet_data` overwrites silently. Losing this file means losing both
            # private keys, i.e. losing every coin locked in the multisig address.
            raise ValueError(
                f"Wallet '{save_name}' already exists at {wallet_path}. "
                "Use another --name instead of overwriting its private keys."
            )

    secret1 = CBitcoinSecret.from_secret_bytes(os.urandom(32))
    secret2 = CBitcoinSecret.from_secret_bytes(os.urandom(32))
    redeem_script = build_redeem_script(secret1.pub.hex(), secret2.pub.hex())

    wallet: dict[str, Any] = {
        "private_key1_wif": str(secret1),
        "private_key2_wif": str(secret2),
        "public_key1_hex": secret1.pub.hex(),
        "public_key2_hex": secret2.pub.hex(),
        "redeem_script_hex": redeem_script.hex(),
        "address": redeem_script_to_address(redeem_script),
    }
    validate_multisig_wallet(wallet)

    wallet_file: Optional[str] = None
    if save_name is not None:
        wallet_file = str(save_wallet_data(save_name, {"type": "p2sh_multisig_2of2", **wallet}))
    return {**wallet, "wallet_file": wallet_file}


def validate_multisig_wallet(wallet: dict[str, Any]) -> None:
    """Prove that keys, redeem script and address all belong to the same setup.

    Raises `ValueError` naming the first broken link of the chain
    private keys -> public keys -> redeem script -> P2SH address.
    """
    missing = [name for name in HANDOVER_PUBLIC_FIELDS if not isinstance(wallet.get(name), str)]
    if missing:
        raise ValueError(f"Wallet data is missing: {', '.join(missing)}.")

    for n in ("1", "2"):
        wif = wallet.get(f"private_key{n}_wif")
        if wif is None:
            continue  # public-only handover file: nothing to check at this link
        try:
            derived_public_key = CBitcoinSecret(wif).pub.hex()
        except (Base58Error, ValueError, TypeError) as exc:
            raise ValueError(f"private_key{n}_wif is not a valid Testnet WIF.") from exc
        if derived_public_key != wallet[f"public_key{n}_hex"]:
            raise ValueError(f"private_key{n}_wif does not match public_key{n}_hex.")

    expected_script = build_redeem_script(wallet["public_key1_hex"], wallet["public_key2_hex"])
    if expected_script.hex() != wallet["redeem_script_hex"]:
        raise ValueError("redeem_script_hex does not match the two public keys (or their order).")
    if redeem_script_to_address(expected_script) != wallet["address"]:
        raise ValueError("address is not the Testnet P2SH address of redeem_script_hex.")


def find_multisig_utxo(
    address: str,
    network: Optional[str] = None,
    confirmed_only: bool = True,
) -> UTXO:
    """Return the largest unspent output locked to the multisig address."""
    utxos = TestnetAPIClient(network=network).get_utxos(address, confirmed_only=confirmed_only)
    if not utxos:
        raise ValueError(f"No spendable UTXO found for {address} yet.")
    return max(utxos, key=lambda utxo: utxo.value)


def build_handover(wallet: dict[str, Any], utxo: UTXO, network: str) -> dict[str, Any]:
    """Collect the PUBLIC data Part B needs. Never copies private keys."""
    validate_multisig_wallet(wallet)
    handover: dict[str, Any] = {field: wallet[field] for field in HANDOVER_PUBLIC_FIELDS}
    handover["network"] = network
    handover["utxo"] = {
        "txid": utxo.txid,
        "vout": utxo.vout,
        "value_sats": utxo.value,
        "confirmed": utxo.confirmed,
        "block_height": utxo.block_height,
    }
    return handover


# ---------------------------------------------------------------------------
# Part B - Spend multisig & broadcast
# ---------------------------------------------------------------------------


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
