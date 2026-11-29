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

import os
from typing import Any, Optional

from config import DEFAULT_FEE_RATE, init_bitcoin_network
from testnet_api import TestnetAPIClient
from tx_helpers import (
    DUST_THRESHOLD_SATS,
    build_outputs_with_change,
    calculate_fee,
    create_txin,
    create_txout,
    tx_to_hex,
)
from wallet_utils import is_valid_testnet_address, save_wallet_data

init_bitcoin_network()

from bitcoin.core import CMutableTransaction, CMutableTxOut
from bitcoin.core.script import CScript, SIGHASH_ALL, SignatureHash
from bitcoin.core.scripteval import SCRIPT_VERIFY_P2SH, VerifyScript
from bitcoin.wallet import CBitcoinSecret, CBitcoinSecretError, P2PKHBitcoinAddress


def _validate_positive_int(value: Any, name: str) -> int:
    """Validate that `value` is a strictly positive integer (excluding bool)."""
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{name} must be a positive integer.")
    return value


def _estimate_p2pkh_fee(
    num_outputs: int,
    fee_rate_sat_vb: int = DEFAULT_FEE_RATE,
) -> int:
    """Delegate fee calculation to `tx_helpers`, with a P2PKH fallback until Task 2 merges."""
    try:
        return calculate_fee(
            num_inputs=1,
            num_outputs=num_outputs,
            fee_rate_sat_vb=fee_rate_sat_vb,
            is_p2sh_2of2=False,
        )
    except NotImplementedError:
        _validate_positive_int(num_outputs, "num_outputs")
        _validate_positive_int(fee_rate_sat_vb, "fee_rate_sat_vb")
        # Legacy P2PKH estimate: 10 vB overhead + 148 vB input + 34 vB per output
        vbytes = 10 + 148 + (34 * num_outputs)
        return vbytes * fee_rate_sat_vb


def _build_p2pkh_outputs(
    utxo_value: int,
    amount_to_send: int,
    destination_address: str,
    change_address: str,
    fee_sats: int,
    dust_limit: int = DUST_THRESHOLD_SATS,
) -> list[CMutableTxOut]:
    """Delegate output/change building to `tx_helpers`, with a fallback until Task 2 merges."""
    try:
        return build_outputs_with_change(
            utxo_value=utxo_value,
            amount_to_send=amount_to_send,
            destination_address=destination_address,
            change_address=change_address,
            fee_sats=fee_sats,
            dust_limit=dust_limit,
        )
    except NotImplementedError:
        _validate_positive_int(utxo_value, "utxo_value")
        _validate_positive_int(amount_to_send, "amount_to_send")
        _validate_positive_int(fee_sats, "fee_sats")
        if amount_to_send < dust_limit:
            raise ValueError(
                f"amount_to_send ({amount_to_send} sats) is below dust limit ({dust_limit} sats)."
            )
        if utxo_value < amount_to_send + fee_sats:
            raise ValueError(
                f"Insufficient UTXO value: {utxo_value} sats < "
                f"amount ({amount_to_send}) + fee ({fee_sats})."
            )

        outputs = [create_txout(amount_to_send, destination_address)]
        change_sats = utxo_value - amount_to_send - fee_sats
        if change_sats >= dust_limit:
            outputs.append(create_txout(change_sats, change_address))
        return outputs


def generate_p2pkh_wallet(save_name: Optional[str] = "task1_p2pkh") -> dict[str, Any]:
    """Generate a random Testnet private key, public key, and P2PKH address.

    Expected return dict keys:
        - `private_key_wif` (str): WIF-encoded Testnet private key
        - `public_key_hex` (str): Hex-encoded compressed public key
        - `address` (str): Testnet P2PKH address (`m...` or `n...`)
        - `script_pubkey_hex` (str): Hex-encoded locking script
        - `wallet_file` (str | None): Path to saved JSON file if `save_name` is set
    """
    init_bitcoin_network()

    secret_key = CBitcoinSecret.from_secret_bytes(os.urandom(32))
    address = P2PKHBitcoinAddress.from_pubkey(secret_key.pub)
    script_pubkey = address.to_scriptPubKey()

    wallet_payload: dict[str, Any] = {
        "type": "p2pkh",
        "private_key_wif": str(secret_key),
        "public_key_hex": secret_key.pub.hex(),
        "address": str(address),
        "script_pubkey_hex": script_pubkey.hex(),
    }

    wallet_file: Optional[str] = None
    if save_name is not None:
        saved_path = save_wallet_data(save_name, wallet_payload)
        wallet_file = str(saved_path)

    return {
        "private_key_wif": wallet_payload["private_key_wif"],
        "public_key_hex": wallet_payload["public_key_hex"],
        "address": wallet_payload["address"],
        "script_pubkey_hex": wallet_payload["script_pubkey_hex"],
        "wallet_file": wallet_file,
    }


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
    init_bitcoin_network()

    if not isinstance(private_key_wif, str) or not private_key_wif.strip():
        raise ValueError("private_key_wif must be a non-empty Testnet WIF string.")
    try:
        secret_key = CBitcoinSecret(private_key_wif.strip())
    except (CBitcoinSecretError, ValueError) as exc:
        raise ValueError(f"Invalid Testnet WIF private key: {exc}") from exc

    _validate_positive_int(utxo_value, "utxo_value")
    _validate_positive_int(amount_to_send, "amount_to_send")

    source_address = P2PKHBitcoinAddress.from_pubkey(secret_key.pub)
    source_script_pubkey = source_address.to_scriptPubKey()

    if change_address is None:
        resolved_change_address = str(source_address)
    elif isinstance(change_address, str) and is_valid_testnet_address(change_address):
        resolved_change_address = change_address.strip()
    else:
        raise ValueError(f"Invalid change address: {change_address!r}")

    if fee_sats is not None:
        _validate_positive_int(fee_sats, "fee_sats")
        resolved_fee = fee_sats
    else:
        fee_2out = _estimate_p2pkh_fee(num_outputs=2)
        fee_1out = _estimate_p2pkh_fee(num_outputs=1)
        surplus = utxo_value - amount_to_send
        if surplus >= fee_2out + DUST_THRESHOLD_SATS:
            resolved_fee = fee_2out
        elif surplus >= fee_1out:
            # Donate sub-dust / boundary surplus to miner fee so 1-output tx never underpays a 2-output tx.
            resolved_fee = surplus
        else:
            resolved_fee = fee_1out

    txin = create_txin(txid, output_index)
    txouts = _build_p2pkh_outputs(
        utxo_value=utxo_value,
        amount_to_send=amount_to_send,
        destination_address=destination_address,
        change_address=resolved_change_address,
        fee_sats=resolved_fee,
    )
    tx = CMutableTransaction([txin], txouts)

    sighash = SignatureHash(source_script_pubkey, tx, 0, SIGHASH_ALL)
    signature = secret_key.sign(sighash) + bytes([SIGHASH_ALL])
    txin.scriptSig = CScript([signature, secret_key.pub])

    VerifyScript(
        tx.vin[0].scriptSig,
        source_script_pubkey,
        tx,
        0,
        (SCRIPT_VERIFY_P2SH,),
    )
    return tx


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
    cfg = init_bitcoin_network(network)
    tx = create_signed_p2pkh_tx(
        private_key_wif=private_key_wif,
        txid=txid,
        output_index=output_index,
        utxo_value=utxo_value,
        destination_address=destination_address,
        amount_to_send=amount_to_send,
        fee_sats=fee_sats,
        change_address=change_address,
    )
    raw_tx_hex = tx_to_hex(tx)
    client = TestnetAPIClient(network=cfg.name)
    broadcast_txid = client.broadcast_tx(tx)
    return {
        "txid": broadcast_txid,
        "raw_tx_hex": raw_tx_hex,
        "explorer_url": client.get_tx_explorer_url(broadcast_txid),
    }
