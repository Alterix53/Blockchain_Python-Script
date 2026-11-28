"""Bitcoin Testnet REST API client (Esplora / Mempool.space compatible).

Supports both Bitcoin Testnet4 (default) and Testnet3 with automatic fallback
across configured API endpoints.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional, Union

import requests

from config import DEFAULT_API_TIMEOUT, NetworkConfig, get_network_config


class TestnetAPIError(RuntimeError):
    """Raised when a Bitcoin Testnet API request fails."""

    __test__ = False


class BroadcastError(TestnetAPIError):
    """Raised when broadcasting a signed transaction is rejected by the network."""


@dataclass(frozen=True)
class UTXO:
    """Represents an Unspent Transaction Output returned by an Esplora API."""

    txid: str
    vout: int
    value: int  # satoshis
    confirmed: bool
    block_height: Optional[int] = None
    block_time: Optional[int] = None

    @classmethod
    def from_esplora(cls, raw: dict[str, Any]) -> "UTXO":
        status = raw.get("status") or {}
        return cls(
            txid=str(raw["txid"]),
            vout=int(raw["vout"]),
            value=int(raw["value"]),
            confirmed=bool(status.get("confirmed", False)),
            block_height=status.get("block_height"),
            block_time=status.get("block_time"),
        )


def serialize_tx_to_hex(tx_or_hex: Union[str, bytes, bytearray, Any]) -> str:
    """Convert a CTransaction, raw bytes, or hex string into a clean hex string."""
    if hasattr(tx_or_hex, "serialize") and callable(tx_or_hex.serialize):
        raw_bytes = tx_or_hex.serialize()
        return raw_bytes.hex()
    if isinstance(tx_or_hex, (bytes, bytearray)):
        if not tx_or_hex:
            raise ValueError("Transaction bytes cannot be empty.")
        return bytes(tx_or_hex).hex()
    if isinstance(tx_or_hex, str):
        cleaned = tx_or_hex.strip()
        if not cleaned:
            raise ValueError("Transaction hex string cannot be empty.")
        try:
            bytes.fromhex(cleaned)
        except ValueError as exc:
            raise ValueError(f"Invalid transaction hex string: {exc}") from exc
        return cleaned.lower()
    raise TypeError(
        "tx_or_hex must be a python-bitcoinlib transaction, bytes, or hex string."
    )


class TestnetAPIClient:
    """Client for querying UTXOs, balances, fees, and broadcasting on Testnet."""

    __test__ = False

    def __init__(
        self,
        network: Optional[str] = None,
        timeout: Optional[int] = None,
        session: Optional[requests.Session] = None,
    ) -> None:
        self.config: NetworkConfig = get_network_config(network)
        self.timeout: int = timeout if timeout is not None else DEFAULT_API_TIMEOUT
        self.session: requests.Session = session or requests.Session()

    def _request(
        self,
        method: str,
        path: str,
        *,
        data: Optional[str] = None,
        headers: Optional[dict[str, str]] = None,
        error_cls: type[TestnetAPIError] = TestnetAPIError,
    ) -> requests.Response:
        """Perform an HTTP request with automatic fallback across configured endpoints."""
        normalized_path = path if path.startswith("/") else f"/{path}"
        last_error: Optional[Exception] = None

        for base_url in self.config.api_base_urls:
            url = f"{base_url.rstrip('/')}{normalized_path}"
            try:
                resp = self.session.request(
                    method=method,
                    url=url,
                    data=data,
                    headers=headers,
                    timeout=(min(5, self.timeout), self.timeout),
                )
            except requests.RequestException as exc:
                last_error = exc
                continue

            if 200 <= resp.status_code < 300:
                return resp

            # Retry fallback endpoints on transient 5xx / 429 errors
            if resp.status_code >= 500 or resp.status_code == 429:
                last_error = error_cls(
                    f"HTTP {resp.status_code} from {url}: {resp.text.strip()}"
                )
                continue

            # 4xx client/consensus errors should be surfaced immediately
            raise error_cls(
                f"HTTP {resp.status_code} from {url}: {resp.text.strip()}"
            )

        raise error_cls(
            f"All API endpoints failed for {method} {normalized_path} "
            f"on {self.config.name}: {last_error}"
        )

    def get_tip_height(self) -> int:
        """Return the current blockchain tip height."""
        resp = self._request("GET", "/blocks/tip/height")
        return int(resp.text.strip())

    def get_utxos(self, address: str, confirmed_only: bool = False) -> list[UTXO]:
        """Fetch all UTXOs for a Bitcoin Testnet address."""
        if not address or not address.strip():
            raise ValueError("Bitcoin address must not be empty.")
        resp = self._request("GET", f"/address/{address.strip()}/utxo")
        utxos = [UTXO.from_esplora(item) for item in resp.json()]
        if confirmed_only:
            utxos = [u for u in utxos if u.confirmed]
        return utxos

    def get_balance(self, address: str) -> dict[str, int]:
        """Return confirmed, unconfirmed, and total balance (in satoshis)."""
        if not address or not address.strip():
            raise ValueError("Bitcoin address must not be empty.")
        resp = self._request("GET", f"/address/{address.strip()}")
        payload = resp.json()
        chain_stats = payload.get("chain_stats") or {}
        mempool_stats = payload.get("mempool_stats") or {}

        confirmed = int(chain_stats.get("funded_txo_sum", 0)) - int(
            chain_stats.get("spent_txo_sum", 0)
        )
        unconfirmed = int(mempool_stats.get("funded_txo_sum", 0)) - int(
            mempool_stats.get("spent_txo_sum", 0)
        )
        return {
            "confirmed": confirmed,
            "unconfirmed": unconfirmed,
            "total": confirmed + unconfirmed,
        }

    def get_tx(self, txid: str) -> dict[str, Any]:
        """Fetch decoded JSON details for a transaction ID."""
        resp = self._request("GET", f"/tx/{txid.strip()}")
        return resp.json()

    def get_tx_hex(self, txid: str) -> str:
        """Fetch the raw serialized transaction hex for a transaction ID."""
        resp = self._request("GET", f"/tx/{txid.strip()}/hex")
        return resp.text.strip()

    def get_recommended_fees(self) -> dict[str, int]:
        """Return recommended fee rates in sat/vB (mempool.space format)."""
        try:
            resp = self._request("GET", "/v1/fees/recommended")
            data = resp.json()
            return {
                "fastestFee": int(data.get("fastestFee", 2)),
                "halfHourFee": int(data.get("halfHourFee", 2)),
                "hourFee": int(data.get("hourFee", 1)),
                "economyFee": int(data.get("economyFee", 1)),
                "minimumFee": int(data.get("minimumFee", 1)),
            }
        except TestnetAPIError:
            # Safe fallback for Esplora servers without /v1/fees/recommended
            return {
                "fastestFee": 2,
                "halfHourFee": 2,
                "hourFee": 1,
                "economyFee": 1,
                "minimumFee": 1,
            }

    def broadcast_tx(self, tx_or_hex: Union[str, bytes, bytearray, Any]) -> str:
        """Broadcast a signed raw transaction and return the resulting TXID."""
        raw_hex = serialize_tx_to_hex(tx_or_hex)
        resp = self._request(
            "POST",
            "/tx",
            data=raw_hex,
            headers={"Content-Type": "text/plain"},
            error_cls=BroadcastError,
        )
        txid = resp.text.strip()
        if len(txid) != 64:
            raise BroadcastError(f"Unexpected broadcast response (not a TXID): {txid}")
        return txid

    def get_tx_explorer_url(self, txid: str) -> str:
        """Return the public Explorer URL for a transaction ID."""
        return self.config.tx_explorer_url(txid.strip())

    def get_address_explorer_url(self, address: str) -> str:
        """Return the public Explorer URL for an address."""
        return self.config.address_explorer_url(address.strip())


def get_utxos(
    address: str,
    confirmed_only: bool = False,
    network: Optional[str] = None,
) -> list[UTXO]:
    """Convenience helper to fetch UTXOs for an address on the active Testnet."""
    client = TestnetAPIClient(network=network)
    return client.get_utxos(address, confirmed_only=confirmed_only)


def broadcast_tx(
    tx: Union[str, bytes, bytearray, Any],
    network: Optional[str] = None,
) -> str:
    """Convenience helper matching Lab 02.pdf naming to broadcast a signed transaction."""
    client = TestnetAPIClient(network=network)
    return client.broadcast_tx(tx)
