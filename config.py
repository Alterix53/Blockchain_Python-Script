"""Core configuration, Testnet network registry, and Windows OpenSSL bootstrap.

Member 1 (Tech Lead) Core Module:
- Automatically resolves OpenSSL `libcrypto` on Windows (Python 3.12/3.13) so
  `python-bitcoinlib` works out-of-the-box without manual DLL copying.
- Calls `bitcoin.SelectParams('testnet')` to ensure Testnet address prefixes
  (`m`/`n` for P2PKH, `2` for P2SH) and Testnet WIF keys.
- Provides unified API endpoints, Explorer URLs, and Faucet links for both
  Bitcoin Testnet4 (default) and Testnet3.
"""

from __future__ import annotations

import ctypes.util
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

DEFAULT_NETWORK = os.getenv("BITCOIN_NETWORK", "testnet3").strip().lower()
DEFAULT_API_TIMEOUT = int(os.getenv("API_TIMEOUT", "15"))
DEFAULT_FEE_RATE = int(os.getenv("DEFAULT_FEE_RATE", "2"))

_raw_wallet_dir = os.getenv("WALLET_DIR", "wallets").strip()
DEFAULT_WALLET_DIR = (
    Path(_raw_wallet_dir)
    if Path(_raw_wallet_dir).is_absolute()
    else BASE_DIR / _raw_wallet_dir
)

_OPENSSL_BOOTSTRAPPED = False
_RESOLVED_OPENSSL_DLL: Optional[str] = None
_BITCOIN_PARAMS_SELECTED = False


@dataclass(frozen=True)
class NetworkConfig:
    """Configuration for a Bitcoin Testnet network (Testnet4 or Testnet3)."""

    name: str
    bitcoin_params: str
    api_base_urls: tuple[str, ...]
    explorer_base_url: str
    faucet_urls: tuple[str, ...]

    def tx_explorer_url(self, txid: str) -> str:
        return f"{self.explorer_base_url.rstrip('/')}/tx/{txid}"

    def address_explorer_url(self, address: str) -> str:
        return f"{self.explorer_base_url.rstrip('/')}/address/{address}"


NETWORKS: dict[str, NetworkConfig] = {
    "testnet4": NetworkConfig(
        name="testnet4",
        bitcoin_params="testnet",
        api_base_urls=("https://mempool.space/testnet4/api",),
        explorer_base_url="https://mempool.space/testnet4",
        faucet_urls=(
            "https://mempool.space/testnet4/faucet",
            "https://coinfaucet.eu/en/btc-testnet4/",
            "https://testnet.help/",
        ),
    ),
    "testnet3": NetworkConfig(
        name="testnet3",
        bitcoin_params="testnet",
        api_base_urls=(
            "https://blockstream.info/testnet/api",
            "https://mempool.space/testnet/api",
        ),
        explorer_base_url="https://blockstream.info/testnet",
        faucet_urls=(
            "https://coinfaucet.eu/en/btc-testnet/",
            "https://tbtc.bitaps.com/",
        ),
    ),
}


def _find_windows_libcrypto() -> Optional[str]:
    """Search known Windows locations for an OpenSSL libcrypto DLL."""
    candidate_dirs = [
        Path(sys.base_prefix) / "DLLs",
        Path(sys.prefix) / "DLLs",
        Path(sys.executable).resolve().parent,
        Path(r"C:\Program Files\Git\mingw64\bin"),
        Path(r"C:\Program Files\OpenSSL-Win64\bin"),
        Path(r"C:\OpenSSL-Win64\bin"),
    ]
    candidate_names = (
        "libcrypto-3.dll",
        "libcrypto-3-x64.dll",
        "libcrypto-1_1-x64.dll",
        "libeay32.dll",
    )

    for directory in candidate_dirs:
        if not directory.is_dir():
            continue
        for dll_name in candidate_names:
            candidate = directory / dll_name
            if candidate.is_file():
                return str(candidate)
    return None


def bootstrap_openssl() -> Optional[str]:
    """Ensure `python-bitcoinlib` can load OpenSSL via ctypes on Windows.

    In `python-bitcoinlib`, `bitcoin.core.key` calls:
        ctypes.util.find_library('ssl.35') or find_library('ssl') or find_library('libeay32')
    On Windows with Python 3.12/3.13, all three often return `None` even though
    Python ships `DLLs/libcrypto-3.dll` with all required `BN_*` and `EC_*`
    symbols. This bootstrapper locates the DLL and wraps `find_library` cleanly.
    """
    global _OPENSSL_BOOTSTRAPPED, _RESOLVED_OPENSSL_DLL
    if _OPENSSL_BOOTSTRAPPED:
        return _RESOLVED_OPENSSL_DLL

    _OPENSSL_BOOTSTRAPPED = True
    if sys.platform != "win32":
        return None

    # If the OS already resolves one of the names python-bitcoinlib expects, do nothing.
    if (
        ctypes.util.find_library("ssl.35")
        or ctypes.util.find_library("ssl")
        or ctypes.util.find_library("libeay32")
    ):
        return None

    dll_path = _find_windows_libcrypto()
    if not dll_path:
        return None

    dll_dir = str(Path(dll_path).parent)
    if hasattr(os, "add_dll_directory"):
        try:
            os.add_dll_directory(dll_dir)
        except OSError:
            pass

    original_find_library = ctypes.util.find_library

    def _patched_find_library(name: str) -> Optional[str]:
        found = original_find_library(name)
        if found:
            return found
        if name in {"ssl", "ssl.35", "libeay32", "crypto"}:
            return dll_path
        return None

    ctypes.util.find_library = _patched_find_library  # type: ignore[assignment]
    _RESOLVED_OPENSSL_DLL = dll_path
    return dll_path


def get_network_config(network: Optional[str] = None) -> NetworkConfig:
    """Return the NetworkConfig for the requested or default Testnet network."""
    key = (network or DEFAULT_NETWORK).strip().lower()
    if key == "testnet":
        key = "testnet3"
    if key not in NETWORKS:
        supported = ", ".join(sorted(NETWORKS.keys()))
        raise ValueError(f"Unsupported network {network!r}. Supported: {supported}")
    return NETWORKS[key]


def init_bitcoin_network(network: Optional[str] = None) -> NetworkConfig:
    """Bootstrap OpenSSL, configure `python-bitcoinlib` for Testnet, and return config."""
    global _BITCOIN_PARAMS_SELECTED
    cfg = get_network_config(network)
    bootstrap_openssl()

    if not _BITCOIN_PARAMS_SELECTED:
        import bitcoin

        bitcoin.SelectParams(cfg.bitcoin_params)
        _BITCOIN_PARAMS_SELECTED = True

    return cfg
