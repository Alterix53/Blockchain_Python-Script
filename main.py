"""Unified Command-Line Interface (CLI) for Blockchain Lab 2.

Owner: Member 1 (Tech Lead — Core & Testnet API)

Supports both direct subcommands (for scripts/demos) and an interactive menu
(when executed without arguments).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Optional

from config import DEFAULT_NETWORK, init_bitcoin_network
from testnet_api import BroadcastError, TestnetAPIClient, TestnetAPIError
from wallet_utils import (
    is_valid_testnet_address,
    list_saved_wallets,
    load_wallet_data,
    sats_to_btc,
)


def cmd_status(args: argparse.Namespace) -> int:
    """Display active Testnet status, block height, fees, and faucet links."""
    cfg = init_bitcoin_network(args.network)
    client = TestnetAPIClient(network=cfg.name)

    print(f"=== Bitcoin Testnet Status ({cfg.name}) ===")
    print(f"API Endpoints : {', '.join(cfg.api_base_urls)}")
    print(f"Explorer      : {cfg.explorer_base_url}")

    try:
        height = client.get_tip_height()
        fees = client.get_recommended_fees()
    except TestnetAPIError as exc:
        print(f"[ERROR] Failed to reach {cfg.name} API: {exc}", file=sys.stderr)
        return 1

    print(f"Tip Height    : {height:,}")
    print(
        "Fee Rates     : "
        f"fastest={fees['fastestFee']} | halfHour={fees['halfHourFee']} | "
        f"hour={fees['hourFee']} | min={fees['minimumFee']} sat/vB"
    )
    print("Faucets       :")
    for url in cfg.faucet_urls:
        print(f"  - {url}")
    return 0


def cmd_utxos(args: argparse.Namespace) -> int:
    """Query balance and UTXOs for a Testnet address."""
    cfg = init_bitcoin_network(args.network)
    address = args.address.strip()
    if not is_valid_testnet_address(address):
        print(f"[ERROR] Invalid Bitcoin Testnet address: {address}", file=sys.stderr)
        return 1

    client = TestnetAPIClient(network=cfg.name)
    try:
        balance = client.get_balance(address)
        utxos = client.get_utxos(address, confirmed_only=args.confirmed_only)
    except TestnetAPIError as exc:
        print(f"[ERROR] API error: {exc}", file=sys.stderr)
        return 1

    print(f"=== Address Info ({cfg.name}) ===")
    print(f"Address       : {address}")
    print(f"Explorer      : {client.get_address_explorer_url(address)}")
    print(
        f"Balance       : {balance['total']:,} sats ({sats_to_btc(balance['total'])} tBTC) "
        f"[confirmed: {balance['confirmed']:,}, unconfirmed: {balance['unconfirmed']:,}]"
    )
    print(f"UTXOs ({len(utxos)})     :")
    if not utxos:
        print("  (No UTXOs found — fund this address via a Testnet faucet first.)")
    else:
        for idx, u in enumerate(utxos):
            status = f"confirmed @ block {u.block_height}" if u.confirmed else "unconfirmed"
            print(
                f"  [{idx}] txid={u.txid}  vout={u.vout}  "
                f"value={u.value:,} sats ({sats_to_btc(u.value)} tBTC)  ({status})"
            )
    return 0


_TXID_HEX_RE = re.compile(r"^[0-9a-fA-F]{64}$")


def cmd_tx(args: argparse.Namespace) -> int:
    """Inspect a transaction on Bitcoin Testnet.

    Owner: Member 5 (QA — Transaction Inspection & Script Verification)
    """
    cfg = init_bitcoin_network(args.network)
    txid = args.txid.strip()
    if not _TXID_HEX_RE.fullmatch(txid):
        print(
            f"[ERROR] Invalid TXID (expected 64-character hexadecimal string): {txid}",
            file=sys.stderr,
        )
        return 1
    txid = txid.lower()

    client = TestnetAPIClient(network=cfg.name)
    try:
        tx_data = client.get_tx(txid)
    except (TestnetAPIError, ValueError) as exc:
        print(f"[ERROR] API error: {exc}", file=sys.stderr)
        return 1

    if not isinstance(tx_data, dict):
        print("[ERROR] Unexpected transaction payload returned by API.", file=sys.stderr)
        return 1

    status = tx_data.get("status") or {}
    confirmed = bool(status.get("confirmed", False))
    if confirmed:
        block_height = status.get("block_height")
        status_str = f"confirmed @ block {block_height:,}" if isinstance(block_height, int) else "confirmed"
    else:
        status_str = "unconfirmed (mempool)"

    size = tx_data.get("size")
    weight = tx_data.get("weight")
    if isinstance(size, int) and isinstance(weight, int):
        vsize = (weight + 3) // 4
        size_weight_str = f"{size:,} B / {weight:,} WU (~{vsize:,} vB)"
    elif isinstance(size, int):
        size_weight_str = f"{size:,} B"
    else:
        size_weight_str = "N/A"

    fee = tx_data.get("fee")
    fee_str = f"{fee:,} sats ({sats_to_btc(fee)} tBTC)" if isinstance(fee, int) else "N/A"

    vins = tx_data.get("vin") or []
    vouts = tx_data.get("vout") or []

    print(f"=== Transaction Info ({cfg.name}) ===")
    print(f"TXID          : {tx_data.get('txid', txid)}")
    print(f"Explorer      : {client.get_tx_explorer_url(txid)}")
    print(f"Status        : {status_str}")
    print(f"Size / Weight : {size_weight_str}")
    print(f"Fee           : {fee_str}")

    print(f"Inputs ({len(vins)})    :")
    for idx, vin in enumerate(vins):
        if vin.get("is_coinbase"):
            print(f"  [{idx}] coinbase")
            continue
        prev_txid = vin.get("txid", "?")
        prev_vout = vin.get("vout", "?")
        prevout = vin.get("prevout") or {}
        prev_val = prevout.get("value")
        prev_addr = prevout.get("scriptpubkey_address") or prevout.get("scriptpubkey_type") or "N/A"
        val_str = f"{prev_val:,} sats" if isinstance(prev_val, int) else "N/A"
        print(f"  [{idx}] prevout={prev_txid}:{prev_vout}  value={val_str}  addr={prev_addr}")
        scriptsig = vin.get("scriptsig") or "(empty)"
        scriptsig_asm = vin.get("scriptsig_asm") or "(empty)"
        print(f"      scriptSig     : {scriptsig}")
        print(f"      scriptSig ASM : {scriptsig_asm}")
        if vin.get("inner_redeemscript_asm"):
            print(f"      redeemScript  : {vin['inner_redeemscript_asm']}")
        if vin.get("witness"):
            print(f"      witness       : {len(vin['witness'])} item(s)")

    print(f"Outputs ({len(vouts)})   :")
    for idx, vout in enumerate(vouts):
        val = vout.get("value")
        val_str = f"{val:,} sats ({sats_to_btc(val)} tBTC)" if isinstance(val, int) else "N/A"
        spk_type = vout.get("scriptpubkey_type") or "unknown"
        spk_addr = vout.get("scriptpubkey_address") or "N/A"
        spk_hex = vout.get("scriptpubkey") or "(empty)"
        spk_asm = vout.get("scriptpubkey_asm") or "(empty)"
        print(f"  [{idx}] value={val_str}  type={spk_type}  addr={spk_addr}")
        print(f"      scriptPubKey     : {spk_hex}")
        print(f"      scriptPubKey ASM : {spk_asm}")

    return 0


def cmd_broadcast(args: argparse.Namespace) -> int:
    """Broadcast a raw signed transaction hex to Bitcoin Testnet."""
    cfg = init_bitcoin_network(args.network)
    client = TestnetAPIClient(network=cfg.name)
    try:
        txid = client.broadcast_tx(args.raw_tx_hex)
    except (ValueError, BroadcastError, TestnetAPIError) as exc:
        print(f"[ERROR] Broadcast failed: {exc}", file=sys.stderr)
        return 1

    print(f"[OK] Broadcast succeeded on {cfg.name}!")
    print(f"TXID          : {txid}")
    print(f"Explorer      : {client.get_tx_explorer_url(txid)}")
    return 0


def cmd_wallets(_args: argparse.Namespace) -> int:
    """List saved wallet JSON files."""
    wallets = list_saved_wallets()
    if not wallets:
        print("No saved wallets found in wallets/.")
        return 0
    print("Saved wallets:")
    for name in wallets:
        print(f"  - {name}")
    return 0


def cmd_task1(args: argparse.Namespace) -> int:
    """Dispatch Task 1 (P2PKH) commands to Member 2's module.

    Owner: Member 2 (Developer — Task 1)
    """
    cfg = init_bitcoin_network(args.network)
    import task1_p2pkh

    try:
        if args.action == "generate":
            result = task1_p2pkh.generate_p2pkh_wallet(save_name=args.name)
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0

        if args.action == "spend":
            if args.private_key:
                private_key_wif = args.private_key.strip()
            elif args.wallet:
                wallet = load_wallet_data(args.wallet)
                private_key_wif = wallet.get("private_key_wif")
                if not private_key_wif:
                    print(
                        f"[ERROR] Wallet '{args.wallet}' does not contain 'private_key_wif'.",
                        file=sys.stderr,
                    )
                    return 1
            else:
                print(
                    "[ERROR] Provide either --private-key or --wallet for task1 spend.",
                    file=sys.stderr,
                )
                return 1

            result = task1_p2pkh.spend_p2pkh_funds(
                private_key_wif=private_key_wif,
                txid=args.txid,
                output_index=args.vout,
                utxo_value=args.utxo_value,
                destination_address=args.to,
                amount_to_send=args.amount,
                fee_sats=args.fee,
                change_address=args.change_address,
                network=cfg.name,
            )
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0
    except (ValueError, FileNotFoundError, KeyError, BroadcastError, TestnetAPIError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    print(f"[ERROR] Unknown task1 action: {args.action}", file=sys.stderr)
    return 1


def cmd_task2(args: argparse.Namespace) -> int:
    """Dispatch Task 2 (2-of-2 Multisig P2SH) commands to Members 3 & 4's module.

    Owner: Members 3 & 4 (Developers — Task 2)
    """
    cfg = init_bitcoin_network(args.network)
    import task2_multisig

    try:
        if args.action == "generate":
            result = task2_multisig.generate_multisig_2of2_wallet(save_name=args.name)
            # Private keys are already in wallet_file; keep them out of terminals/screenshots.
            for key in ("private_key1_wif", "private_key2_wif"):
                result[key] = "<hidden - see wallet_file>"
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0
        if args.action == "spend":
            credentials = (args.private_key1, args.private_key2, args.redeem_script)
            if args.wallet is not None:
                if any(value is not None for value in credentials):
                    raise ValueError("Use --wallet or the three explicit signing arguments.")
                wallet = load_wallet_data(args.wallet)
                if not isinstance(wallet, dict):
                    raise ValueError("Wallet JSON must be an object.")
                credentials = (
                    wallet.get("private_key1_wif"),
                    wallet.get("private_key2_wif"),
                    wallet.get("redeem_script_hex"),
                )
            if not all(isinstance(value, str) and value.strip() for value in credentials):
                raise ValueError(
                    "Provide --wallet with both private keys and the redeem script, or "
                    "provide --private-key1, --private-key2 and --redeem-script together."
                )
            if args.wallet is not None and any(
                field in wallet for field in ("address", "public_key1_hex", "public_key2_hex")
            ):
                task2_multisig.validate_multisig_wallet(wallet)

            result = task2_multisig.spend_multisig_funds(
                private_key1_wif=credentials[0],
                private_key2_wif=credentials[1],
                redeem_script_hex=credentials[2],
                txid=args.txid,
                output_index=args.vout,
                utxo_value=args.utxo_value,
                destination_address=args.to,
                amount_to_send=args.amount,
                fee_sats=args.fee,
                change_address=args.change_address,
                network=cfg.name,
            )
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0
    except (ValueError, FileNotFoundError, KeyError, BroadcastError, TestnetAPIError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    print(f"[ERROR] Unknown task2 action: {args.action}", file=sys.stderr)
    return 1


def run_interactive_menu(network: str) -> int:
    """Interactive console menu for demos and manual workflows."""
    parser = build_parser()
    while True:
        print(f"\n=== Blockchain Lab 2 CLI ({network}) ===")
        print("1. Check Testnet status & fees")
        print("2. Query address balance & UTXOs")
        print("3. Inspect transaction by TXID")
        print("4. Broadcast raw transaction hex")
        print("5. List saved wallets")
        print("6. Task 1: Generate P2PKH wallet (Member 2)")
        print("7. Task 2: Generate 2-of-2 Multisig P2SH wallet (Members 3 & 4)")
        print("0. Exit")

        choice = input("Select an option: ").strip()
        if choice == "0":
            return 0
        if choice == "1":
            args = parser.parse_args(["--network", network, "status"])
            cmd_status(args)
        elif choice == "2":
            addr = input("Enter Testnet address: ").strip()
            args = parser.parse_args(["--network", network, "utxos", addr])
            cmd_utxos(args)
        elif choice == "3":
            txid = input("Enter TXID: ").strip()
            args = parser.parse_args(["--network", network, "tx", txid])
            cmd_tx(args)
        elif choice == "4":
            raw_hex = input("Enter raw transaction hex: ").strip()
            args = parser.parse_args(["--network", network, "broadcast", raw_hex])
            cmd_broadcast(args)
        elif choice == "5":
            args = parser.parse_args(["--network", network, "wallets"])
            cmd_wallets(args)
        elif choice == "6":
            name = input("Wallet name [task1_p2pkh]: ").strip() or "task1_p2pkh"
            args = parser.parse_args(["--network", network, "task1", "generate", "--name", name])
            cmd_task1(args)
        elif choice == "7":
            name = input("Wallet name [task2_multisig]: ").strip() or "task2_multisig"
            args = parser.parse_args(["--network", network, "task2", "generate", "--name", name])
            cmd_task2(args)
        else:
            print("Invalid choice. Please enter 0-7.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Blockchain Lab 2 — Bitcoin Script (P2PKH & 2-of-2 Multisig P2SH) CLI",
    )
    parser.add_argument(
        "--network",
        choices=("testnet4", "testnet3"),
        default=DEFAULT_NETWORK,
        help=f"Target Bitcoin Testnet network (default: {DEFAULT_NETWORK}).",
    )

    subparsers = parser.add_subparsers(dest="command")

    # status
    p_status = subparsers.add_parser("status", help="Check Testnet API, tip height, and fees")
    p_status.set_defaults(func=cmd_status)

    # utxos
    p_utxos = subparsers.add_parser("utxos", help="Fetch balance and UTXOs for an address")
    p_utxos.add_argument("address", help="Bitcoin Testnet address (m..., n..., 2..., tb1...)")
    p_utxos.add_argument(
        "--confirmed-only",
        action="store_true",
        help="Show only confirmed UTXOs",
    )
    p_utxos.set_defaults(func=cmd_utxos)

    # tx
    p_tx = subparsers.add_parser("tx", help="Inspect a transaction by TXID")
    p_tx.add_argument("txid", help="64-character transaction ID")
    p_tx.set_defaults(func=cmd_tx)

    # broadcast
    p_bcast = subparsers.add_parser("broadcast", help="Broadcast a raw signed transaction hex")
    p_bcast.add_argument("raw_tx_hex", help="Serialized signed transaction hex")
    p_bcast.set_defaults(func=cmd_broadcast)

    # wallets
    p_wallets = subparsers.add_parser("wallets", help="List saved wallet JSON files")
    p_wallets.set_defaults(func=cmd_wallets)

    # task1
    p_t1 = subparsers.add_parser("task1", help="Task 1: P2PKH operations (Member 2)")
    t1_sub = p_t1.add_subparsers(dest="action", required=True)
    p_t1_gen = t1_sub.add_parser("generate", help="Generate a new P2PKH wallet")
    p_t1_gen.add_argument("--name", default="task1_p2pkh", help="Wallet filename (without .json)")
    p_t1_gen.set_defaults(func=cmd_task1)

    p_t1_spend = t1_sub.add_parser("spend", help="Spend locked P2PKH funds")
    p_t1_spend.add_argument("--wallet", help="Saved wallet name in wallets/")
    p_t1_spend.add_argument("--private-key", help="WIF private key (overrides --wallet)")
    p_t1_spend.add_argument("--txid", required=True, help="UTXO transaction ID")
    p_t1_spend.add_argument("--vout", required=True, type=int, help="UTXO output index")
    p_t1_spend.add_argument("--utxo-value", required=True, type=int, help="UTXO value in satoshis")
    p_t1_spend.add_argument("--to", required=True, help="Destination Testnet address")
    p_t1_spend.add_argument("--amount", required=True, type=int, help="Amount to send in satoshis")
    p_t1_spend.add_argument("--fee", type=int, help="Optional explicit fee in satoshis")
    p_t1_spend.add_argument("--change-address", help="Optional change address")
    p_t1_spend.set_defaults(func=cmd_task1)

    # task2
    p_t2 = subparsers.add_parser("task2", help="Task 2: 2-of-2 Multisig P2SH operations (Members 3 & 4)")
    t2_sub = p_t2.add_subparsers(dest="action", required=True)
    p_t2_gen = t2_sub.add_parser("generate", help="Generate a 2-of-2 Multisig P2SH wallet")
    p_t2_gen.add_argument("--name", default="task2_multisig", help="Wallet filename (without .json)")
    p_t2_gen.set_defaults(func=cmd_task2)

    p_t2_spend = t2_sub.add_parser("spend", help="Spend locked 2-of-2 Multisig P2SH funds")
    p_t2_spend.add_argument("--wallet", help="Saved wallet name in wallets/")
    p_t2_spend.add_argument("--private-key1", help="First WIF private key")
    p_t2_spend.add_argument("--private-key2", help="Second WIF private key")
    p_t2_spend.add_argument("--redeem-script", help="Hex-encoded 2-of-2 redeemScript")
    p_t2_spend.add_argument("--txid", required=True, help="UTXO transaction ID")
    p_t2_spend.add_argument("--vout", required=True, type=int, help="UTXO output index")
    p_t2_spend.add_argument("--utxo-value", required=True, type=int, help="UTXO value in satoshis")
    p_t2_spend.add_argument("--to", required=True, help="Destination Testnet address")
    p_t2_spend.add_argument("--amount", required=True, type=int, help="Amount to send in satoshis")
    p_t2_spend.add_argument("--fee", type=int, help="Optional explicit fee in satoshis")
    p_t2_spend.add_argument("--change-address", help="Optional change address")
    p_t2_spend.set_defaults(func=cmd_task2)

    return parser


def main(argv: Optional[list[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        return run_interactive_menu(args.network)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
