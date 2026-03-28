# Main entry point for CLI tool to interact with the trading bot

from __future__ import annotations
from dotenv import load_dotenv
load_dotenv()

import argparse
import json
import os
import sys
import textwrap
from typing import Optional

# ── Bootstrap logging before any other bot imports 
from bot.logging_config import setup_logging

logger = setup_logging()  # returns root 'trading_bot' logger; side-effect: sets up handlers

from bot.logging_config import get_logger
from bot.client import BinanceFuturesClient, BinanceAPIError
from bot.orders import OrderService

_log = get_logger("cli")


# helpers 


def _get_client() -> BinanceFuturesClient:
    """Build client from environment variables.

    Required env vars:
        BINANCE_API_KEY    — Testnet API key
        BINANCE_API_SECRET — Testnet API secret

    Optional:
        BINANCE_BASE_URL   — Override base URL (default: testnet)
    """
    API_KEY = os.environ.get("BINANCE_API_KEY", "").strip()
    API_SECRET = os.environ.get("BINANCE_API_SECRET", "").strip()

    if not API_KEY or not API_SECRET:
        _log.error(
            "BINANCE_API_KEY and BINANCE_API_SECRET environment variables are required."
        )
        print(
            "\n[ERROR] Missing credentials.\n"
            "Set BINANCE_API_KEY and BINANCE_API_SECRET environment variables.\n"
            "Example:\n"
            "  export BINANCE_API_KEY=your_key\n"
            "  export BINANCE_API_SECRET=your_secret\n",
            file=sys.stderr,
        )
        sys.exit(1)

    base_url = os.environ.get("BINANCE_BASE_URL", "https://testnet.binancefuture.com")
    return BinanceFuturesClient(api_key=API_KEY, api_secret=API_SECRET, base_url=base_url)


def _print_separator(title: str = "") -> None:
    width = 60
    if title:
        pad = (width - len(title) - 2) // 2
        print("─" * pad + f" {title} " + "─" * pad)
    else:
        print("─" * width)


def _print_order_request_summary(
    symbol: str,
    side: str,
    order_type: str,
    quantity: float,
    price: Optional[float],
    stop_price: Optional[float],
) -> None:
    _print_separator("ORDER REQUEST")
    print(f"  Symbol     : {symbol}")
    print(f"  Side       : {side}")
    print(f"  Type       : {order_type}")
    print(f"  Quantity   : {quantity}")
    if price is not None:
        print(f"  Price      : {price}")
    if stop_price is not None:
        print(f"  Stop Price : {stop_price}")
    _print_separator()


# ── Sub-command handlers ──────────────────────────────────────────────────────


def cmd_place(args: argparse.Namespace) -> int:
    """Handle the 'place' sub-command."""
    client = _get_client()
    service = OrderService(client)

    _print_order_request_summary(
        symbol=args.symbol,
        side=args.side,
        order_type=args.order_type,
        quantity=args.quantity,
        price=args.price,
        stop_price=args.stop_price,
    )

    result = service.place_order(
        symbol=args.symbol,
        side=args.side,
        order_type=args.order_type,
        quantity=args.quantity,
        price=args.price,
        stop_price=args.stop_price,
        time_in_force=args.time_in_force,
    )

    _print_separator("ORDER RESPONSE")
    print(result.summary())
    _print_separator()

    if args.json:
        print("\nRaw JSON response:")
        print(json.dumps(result.raw_response, indent=2))

    return 0 if result.success else 1


def cmd_account(args: argparse.Namespace) -> int:
    """Handle the 'account' sub-command."""
    client = _get_client()
    _print_separator("ACCOUNT INFO")
    try:
        info = client.get_account_info()
        print(f"  Total Wallet Balance  : {info.get('totalWalletBalance', 'N/A')} USDT")
        print(f"  Total Unrealised PnL  : {info.get('totalUnrealizedProfit', 'N/A')} USDT")
        print(f"  Available Balance     : {info.get('availableBalance', 'N/A')} USDT")
        print(f"  Can Trade             : {info.get('canTrade', 'N/A')}")
        if args.json:
            print("\nFull JSON:")
            print(json.dumps(info, indent=2))
    except BinanceAPIError as exc:
        print(f"API Error {exc.code}: {exc.msg}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    _print_separator()
    return 0


def cmd_orders(args: argparse.Namespace) -> int:

    client = _get_client()
    _print_separator("OPEN ORDERS")
    try:
        orders = client.get_open_orders(symbol=args.symbol)
        if not orders:
            print("  No open orders.")
        else:
            for o in orders:
                print(
                    f"  [{o.get('orderId')}] {o.get('symbol')} | "
                    f"{o.get('side')} {o.get('type')} | "
                    f"qty={o.get('origQty')} | price={o.get('price')} | "
                    f"status={o.get('status')}"
                )
        if args.json:
            print("\nFull JSON:")
            print(json.dumps(orders, indent=2))
    except BinanceAPIError as exc:
        print(f"API Error {exc.code}: {exc.msg}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    _print_separator()
    return 0


def cmd_cancel(args: argparse.Namespace) -> int:
    """Handle the 'cancel' sub-command."""
    client = _get_client()
    _print_separator("CANCEL ORDER")
    try:
        result = client.cancel_order(symbol=args.symbol, order_id=args.order_id)
        print(f"  Cancelled order {result.get('orderId')} — status: {result.get('status')}")
        if args.json:
            print(json.dumps(result, indent=2))
    except BinanceAPIError as exc:
        print(f"API Error {exc.code}: {exc.msg}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    _print_separator()
    return 0


# ── Argument parser ───────────────────────────────────────────────────────────


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="trading_bot",
        description=textwrap.dedent(
            """\
              BINANCE_API_SECRET    — your testnet API secret
              BINANCE_BASE_URL      — (optional) override base URL
            """
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    subparsers = parser.add_subparsers(dest="command", metavar="COMMAND")
    subparsers.required = True

    # ── place ──────────────────────────────────────────────────────────────────
    place_parser = subparsers.add_parser(
        "place",
        help="Place a new order",
        description="Place a MARKET, LIMIT, or STOP_MARKET order on Binance Futures Testnet.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=textwrap.dedent(
            """\
            Examples:
              # Market buy
              python cli.py place --symbol BTCUSDT --side BUY --type MARKET --quantity 0.001

              # Limit sell
              python cli.py place --symbol ETHUSDT --side SELL --type LIMIT --quantity 0.1 --price 3200

              # Stop-market buy (bonus)
              python cli.py place --symbol BTCUSDT --side BUY --type STOP_MARKET --quantity 0.001 --stop-price 70000
            """
        ),
    )
    place_parser.add_argument(
        "--symbol", "-s", required=True, metavar="SYMBOL",
        help="Trading pair symbol, e.g. BTCUSDT",
    )
    place_parser.add_argument(
        "--side", required=True, choices=["BUY", "SELL"],
        help="Order side: BUY or SELL",
    )
    place_parser.add_argument(
        "--type", dest="order_type", required=True,
        choices=["MARKET", "LIMIT", "STOP_MARKET", "STOP"],
        help="Order type",
    )
    place_parser.add_argument(
        "--quantity", "-q", required=True, type=float, metavar="QTY",
        help="Order quantity (base asset)",
    )
    place_parser.add_argument(
        "--price", "-p", type=float, default=None, metavar="PRICE",
        help="Limit price (required for LIMIT / STOP orders)",
    )
    place_parser.add_argument(
        "--stop-price", type=float, default=None, metavar="STOP_PRICE",
        dest="stop_price",
        help="Stop trigger price (required for STOP_MARKET / STOP orders)",
    )
    place_parser.add_argument(
        "--time-in-force", default="GTC", choices=["GTC", "IOC", "FOK"],
        dest="time_in_force",
        help="Time-in-force for LIMIT orders (default: GTC)",
    )
    place_parser.add_argument(
        "--json", action="store_true", help="Print raw JSON response",
    )
    place_parser.set_defaults(func=cmd_place)

    # ── account ────────────────────────────────────────────────────────────────
    acc_parser = subparsers.add_parser("account", help="Show account info")
    acc_parser.add_argument("--json", action="store_true", help="Print raw JSON")
    acc_parser.set_defaults(func=cmd_account)

    # ── orders ─────────────────────────────────────────────────────────────────
    orders_parser = subparsers.add_parser("orders", help="List open orders")
    orders_parser.add_argument(
        "--symbol", "-s", default=None, metavar="SYMBOL",
        help="Filter by symbol (optional)",
    )
    orders_parser.add_argument("--json", action="store_true", help="Print raw JSON")
    orders_parser.set_defaults(func=cmd_orders)

    # ── cancel ─────────────────────────────────────────────────────────────────
    cancel_parser = subparsers.add_parser("cancel", help="Cancel an open order")
    cancel_parser.add_argument("--symbol", "-s", required=True, help="Trading symbol")
    cancel_parser.add_argument(
        "--order-id", required=True, type=int, dest="order_id", help="Order ID to cancel"
    )
    cancel_parser.add_argument("--json", action="store_true", help="Print raw JSON")
    cancel_parser.set_defaults(func=cmd_cancel)

    return parser


# ── Entry point ───────────────────────────────────────────────────────────────


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    sys.exit(args.func(args))


if __name__ == "__main__":
    main()
