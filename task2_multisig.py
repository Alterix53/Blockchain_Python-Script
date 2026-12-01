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
from testnet_api import TestnetAPIClient, TestnetAPIError, UTXO
from tx_helpers import DUST_THRESHOLD_SATS, build_outputs_with_change, calculate_fee, create_txin, tx_to_hex
from wallet_utils import get_wallet_dir, is_valid_testnet_address, save_wallet_data

init_bitcoin_network()

from bitcoin.base58 import Base58Error, CBase58Data
from bitcoin.core import CMutableTransaction, MoneyRange, ValidationError, b2lx, x
from bitcoin.core.key import CPubKey
from bitcoin.core.script import CScript, OP_0, OP_2, OP_CHECKMULTISIG, SIGHASH_ALL, SignatureHash
from bitcoin.core.scripteval import (
    SCRIPT_VERIFY_CLEANSTACK,
    SCRIPT_VERIFY_NULLDUMMY,
    SCRIPT_VERIFY_P2SH,
    VerifyScript,
)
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


_SECP256K1_ORDER = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141


def _read_multisig_secret(wif: str, label: str) -> CBitcoinSecret:
    """Read a compressed Testnet WIF with a valid secp256k1 scalar."""
    try:
        payload = CBase58Data(wif.strip())
        if len(payload) != 33 or payload[-1] != 1:
            raise ValueError
        if not 0 < int.from_bytes(payload[:32], "big") < _SECP256K1_ORDER:
            raise ValueError
        return CBitcoinSecret(wif.strip())
    except (Base58Error, AttributeError, IndexError, TypeError, ValueError):
        raise ValueError(f"Private key {label} must be a valid compressed Testnet WIF.") from None


def _read_redeem_script(redeem_script_hex: str) -> CScript:
    """Decode the supplied script bytes, preserving their P2SH commitment."""
    try:
        return CScript(x(redeem_script_hex.strip()))
    except (ValueError, AttributeError, TypeError):
        raise ValueError("Redeem script must be valid hexadecimal.") from None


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
    init_bitcoin_network()
    secret1 = _read_multisig_secret(private_key1_wif, "1")
    secret2 = _read_multisig_secret(private_key2_wif, "2")
    expected_script = build_redeem_script(secret1.pub.hex(), secret2.pub.hex())
    redeem_script = _read_redeem_script(redeem_script_hex)
    if redeem_script != expected_script:
        raise ValueError("Redeem script must be canonical 2-of-2 and match both keys in order.")

    txin = create_txin(txid, output_index)
    if txin.prevout.is_null():
        raise ValueError("A null outpoint cannot be spent.")
    for name, value in (("utxo_value", utxo_value), ("amount_to_send", amount_to_send)):
        if type(value) is not int or not MoneyRange(value) or value == 0:
            raise ValueError(f"{name} must be a positive integer within Bitcoin's money range.")

    source = P2SHBitcoinAddress.from_redeemScript(redeem_script)
    if change_address is None:
        change_address = str(source)
    if not is_valid_testnet_address(change_address):
        raise ValueError("Invalid Bitcoin Testnet change address.")
    if not is_valid_testnet_address(destination_address):
        raise ValueError("Invalid Bitcoin Testnet destination address.")

    if fee_sats is None:
        fee_with_change = calculate_fee(num_outputs=2, is_p2sh_2of2=True)
        fee_without_change = calculate_fee(is_p2sh_2of2=True)
        surplus = utxo_value - amount_to_send
        if surplus >= fee_with_change + DUST_THRESHOLD_SATS:
            fee_sats = fee_with_change
        else:
            # Absorb the boundary surplus so the helper cannot create change at a lower fee.
            fee_sats = max(fee_without_change, surplus)
    outputs = build_outputs_with_change(
        utxo_value, amount_to_send, destination_address, change_address, fee_sats
    )
    tx = CMutableTransaction([txin], outputs)
    sighash = SignatureHash(redeem_script, tx, 0, SIGHASH_ALL)
    sig1 = secret1.sign(sighash) + bytes([SIGHASH_ALL])
    sig2 = secret2.sign(sighash) + bytes([SIGHASH_ALL])
    # CHECKMULTISIG historically pops one extra element. NULLDUMMY requires it empty.
    tx.vin[0].scriptSig = CScript([OP_0, sig1, sig2, redeem_script])
    try:
        VerifyScript(
            tx.vin[0].scriptSig,
            source.to_scriptPubKey(),
            tx,
            0,
            flags=(SCRIPT_VERIFY_P2SH, SCRIPT_VERIFY_NULLDUMMY, SCRIPT_VERIFY_CLEANSTACK),
        )
    except ValidationError:
        raise ValueError("Local multisig script verification failed.") from None
    return tx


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
    cfg = init_bitcoin_network(network)
    client = TestnetAPIClient(network=cfg.name)
    prevout = create_txin(txid, output_index).prevout
    if prevout.is_null():
        raise ValueError("A null outpoint cannot be spent.")
    txid = b2lx(prevout.hash)
    source = P2SHBitcoinAddress.from_redeemScript(_read_redeem_script(redeem_script_hex))

    previous_tx = client.get_tx(txid)
    outputs = previous_tx.get("vout") if isinstance(previous_tx, dict) else None
    if not isinstance(outputs, list):
        raise TestnetAPIError("Invalid previous transaction outputs returned by the Testnet API.")
    if output_index >= len(outputs):
        raise ValueError("The referenced output does not exist.")
    output = outputs[output_index]
    if not isinstance(output, dict) or type(output.get("value")) is not int:
        raise TestnetAPIError("Invalid previous output returned by the Testnet API.")
    if output["value"] != utxo_value:
        raise ValueError("The previous output value does not match utxo_value.")
    locking_script = output.get("scriptpubkey")
    if not isinstance(locking_script, str) or locking_script.lower() != source.to_scriptPubKey().hex():
        raise ValueError("The previous output locking script does not match the multisig wallet.")
    utxo = next(
        (item for item in client.get_utxos(str(source))
         if item.txid == txid and item.vout == output_index),
        None,
    )
    if utxo is None:
        raise ValueError("The referenced output is missing from the unspent set or already spent.")
    if utxo.value != utxo_value:
        raise ValueError("The unspent output value does not match utxo_value.")

    signed_tx = create_signed_multisig_tx(
        private_key1_wif, private_key2_wif, redeem_script_hex, txid, output_index,
        utxo_value, destination_address, amount_to_send, fee_sats, change_address,
    )
    raw_tx_hex = tx_to_hex(signed_tx)
    broadcast_txid = client.broadcast_tx(raw_tx_hex)
    return {
        "txid": broadcast_txid,
        "raw_tx_hex": raw_tx_hex,
        "explorer_url": client.get_tx_explorer_url(broadcast_txid),
    }
