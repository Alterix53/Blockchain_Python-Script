"""Unified Command-Line Interface (CLI) for Blockchain Lab 2.

Owner: Member 1 (Tech Lead — Core & Testnet API)

Supports both direct subcommands (for scripts/demos) and an interactive menu
(when executed without arguments).
"""

from __future__ import annotations

import argparse
import json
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


def cmd_tx(args: argparse.Namespace) -> int:
    """Inspect a transaction on Bitcoin Testnet."""
    cfg = init_bitcoin_network(args.network)
    client = TestnetAPIClient(network=cfg.name)
    txid = args.txid.strip()
    try:
        tx_data = client.get_tx(txid)
    except TestnetAPIError as exc:
        print(f"[ERROR] Could not fetch transaction {txid}: {exc}", file=sys.stderr)
        return 1

    status = tx_data.get("status") or {}
    confirmed = status.get("confirmed", False)
    print(f"=== Transaction ({cfg.name}) ===")
    print(f"TXID          : {tx_data.get('txid', txid)}")
    print(f"Explorer      : {client.get_tx_explorer_url(txid)}")
    print(
        f"Status        : {'Confirmed @ block ' + str(status.get('block_height')) if confirmed else 'Unconfirmed (in mempool)'}"
    )
    print(f"Size / Weight : {tx_data.get('size')} bytes / {tx_data.get('weight')} WU")
    print(f"Fee           : {tx_data.get('fee')} sats")
    print(f"Inputs / Outs : {len(tx_data.get('vin', []))} / {len(tx_data.get('vout', []))}")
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
    """Dispatch Task 1 (P2PKH) commands to Member 2's module."""
    import task1_p2pkh

    init_bitcoin_network(args.network)
    try:
        if args.action == "generate":
            result = task1_p2pkh.generate_p2pkh_wallet(save_name=args.name)
            print(json.dumps(result, indent=2))
            return 0
        if args.action == "spend":
            private_key_wif = args.private_key
            if not private_key_wif and args.wallet:
                wallet = load_wallet_data(args.wallet)
                private_key_wif = wallet["private_key_wif"]
            if not private_key_wif:
                print(
                    "[ERROR] Provide either --wallet <name> or --private-key <wif>.",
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
                network=args.network,
            )
            print(json.dumps(result, indent=2))
            return 0
    except NotImplementedError as exc:
        print(f"[PENDING] {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"[ERROR] Task 1 failed: {exc}", file=sys.stderr)
        return 1
    return 1


def cmd_task2(args: argparse.Namespace) -> int:
    """Dispatch Task 2 (2-of-2 Multisig P2SH) commands to Members 3 & 4's module."""
    import task2_multisig

    init_bitcoin_network(args.network)
    try:
        if args.action == "generate":
            result = task2_multisig.generate_multisig_2of2_wallet(save_name=args.name)
            print(json.dumps(result, indent=2))
            return 0
        if args.action == "spend":
            pk1, pk2, redeem_hex = args.private_key1, args.private_key2, args.redeem_script
            if args.wallet:
                wallet = load_wallet_data(args.wallet)
                pk1 = pk1 or wallet["private_key1_wif"]
                pk2 = pk2 or wallet["private_key2_wif"]
                redeem_hex = redeem_hex or wallet["redeem_script_hex"]
            if not (pk1 and pk2 and redeem_hex):
                print(
                    "[ERROR] Provide --wallet <name> or all of --private-key1, "
                    "--private-key2, --redeem-script.",
                    file=sys.stderr,
                )
                return 1
            result = task2_multisig.spend_multisig_funds(
                private_key1_wif=pk1,
                private_key2_wif=pk2,
                redeem_script_hex=redeem_hex,
                txid=args.txid,
                output_index=args.vout,
                utxo_value=args.utxo_value,
                destination_address=args.to,
                amount_to_send=args.amount,
                fee_sats=args.fee,
                change_address=args.change_address,
                network=args.network,
            )
            print(json.dumps(result, indent=2))
            return 0
    except NotImplementedError as exc:
        print(f"[PENDING] {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"[ERROR] Task 2 failed: {exc}", file=sys.stderr)
        return 1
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
