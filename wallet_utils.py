"""Wallet persistence, unit conversion, and Testnet address validation helpers.

Private keys and redeem scripts are stored as local JSON files inside `wallets/`
(git-ignored) so teammates do not lose keys after requesting Testnet faucet funds.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Any, Optional, Union

from config import DEFAULT_WALLET_DIR, init_bitcoin_network

SATOSHIS_PER_BTC = 100_000_000
_SAFE_NAME_RE = re.compile(r"^[A-Za-z0-9_-]+$")
_TESTNET_PREFIXES = ("m", "n", "2", "tb1")


def sats_to_btc(sats: int) -> str:
    """Convert an integer amount of satoshis to an 8-decimal BTC string."""
    if not isinstance(sats, int):
        raise TypeError("sats must be an integer.")
    btc_val = Decimal(sats) / Decimal(SATOSHIS_PER_BTC)
    return f"{btc_val:.8f}"


def btc_to_sats(btc: Union[int, float, str, Decimal]) -> int:
    """Convert a BTC amount to an exact integer number of satoshis."""
    try:
        dec = Decimal(str(btc).strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid BTC amount: {btc!r}") from exc
    if dec < 0:
        raise ValueError("BTC amount cannot be negative.")
    return int((dec * Decimal(SATOSHIS_PER_BTC)).to_integral_value(rounding=ROUND_HALF_UP))


def is_valid_testnet_address(address: str) -> bool:
    """Validate whether a string is a valid Bitcoin Testnet address (P2PKH, P2SH, or Bech32)."""
    if not isinstance(address, str):
        return False
    cleaned = address.strip()
    if not cleaned:
        return False

    init_bitcoin_network()
    from bitcoin.wallet import CBitcoinAddress, CBitcoinAddressError

    # Ensure it uses a Testnet prefix (reject Mainnet 1..., 3..., bc1...)
    if not cleaned.lower().startswith(_TESTNET_PREFIXES):
        return False

    try:
        CBitcoinAddress(cleaned)
        return True
    except (CBitcoinAddressError, ValueError, Exception):
        return False


def _validate_wallet_name(name: str) -> str:
    cleaned = name.strip()
    if not cleaned or not _SAFE_NAME_RE.match(cleaned):
        raise ValueError(
            "Wallet name must contain only alphanumeric characters, '-' or '_'."
        )
    return cleaned


def get_wallet_dir(wallet_dir: Optional[Path] = None) -> Path:
    """Resolve and ensure the wallet storage directory exists."""
    target = Path(wallet_dir) if wallet_dir is not None else DEFAULT_WALLET_DIR
    target.mkdir(parents=True, exist_ok=True)
    return target


def save_wallet_data(
    name: str,
    data: dict[str, Any],
    wallet_dir: Optional[Path] = None,
) -> Path:
    """Save wallet metadata (keys, addresses, redeem script) to a local JSON file."""
    safe_name = _validate_wallet_name(name)
    directory = get_wallet_dir(wallet_dir)
    filepath = directory / f"{safe_name}.json"

    payload = dict(data)
    payload.setdefault("saved_at", datetime.now(timezone.utc).isoformat())

    filepath.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return filepath


def load_wallet_data(
    name: str,
    wallet_dir: Optional[Path] = None,
) -> dict[str, Any]:
    """Load saved wallet data from a local JSON file."""
    safe_name = _validate_wallet_name(name)
    directory = get_wallet_dir(wallet_dir)
    filepath = directory / f"{safe_name}.json"
    if not filepath.exists():
        raise FileNotFoundError(f"Wallet file not found: {filepath}")
    return json.loads(filepath.read_text(encoding="utf-8"))


def list_saved_wallets(wallet_dir: Optional[Path] = None) -> list[str]:
    """Return sorted names of all saved wallet JSON files."""
    directory = get_wallet_dir(wallet_dir)
    return sorted(p.stem for p in directory.glob("*.json"))
