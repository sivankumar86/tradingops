#!/usr/bin/env python3
"""Print realized and unrealized P&L for the paper-trading account."""

import argparse
import os
import sys

from samco_client import SamcoClient
from state import DynamoState


def _bid(quote):
    bids = quote.get("bestBids") or []
    if bids:
        return float(bids[0]["price"])
    return float(quote.get("lastTradedPrice") or 0)


def _money(value):
    return "Rs {:,.2f}".format(value)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--table", default=os.environ.get("PAPER_TABLE"),
                        help="DynamoDB table name (or set PAPER_TABLE)")
    parser.add_argument("--region", default=os.environ.get("AWS_REGION", "ap-southeast-2"))
    parser.add_argument("--no-quotes", action="store_true",
                        help="Skip live Samco quotes; show realized P&L only")
    args = parser.parse_args()

    if not args.table:
        parser.error("--table or PAPER_TABLE is required")

    state = DynamoState(args.table, region_name=args.region)
    account = state.get_account() or {}
    positions = state.get_positions()
    trades = state.get_recent_trades(50)

    realized = float(account.get("realized_pnl", 0))
    cash = float(account.get("cash", 0))
    day_start = float(account.get("day_start_equity", 0))

    quotes = {}
    if positions and not args.no_quotes:
        if not os.environ.get("SAMCO_API_KEY") or not os.environ.get("SAMCO_API_SECRET"):
            print("SAMCO_API_KEY/SAMCO_API_SECRET not set; unrealized P&L needs quotes.")
            print("Use --no-quotes to show realized P&L only.\n")
        else:
            client = SamcoClient()
            client.login()
            for symbol in positions:
                try:
                    quotes[symbol] = client.get_quote(symbol)
                except Exception as exc:
                    print("Quote error for {}: {}".format(symbol, exc))

    unrealized = 0.0
    market_value = 0.0
    print("Open positions")
    print("--------------")
    if not positions:
        print("None")
    for symbol, position in positions.items():
        quantity = int(position["quantity"])
        average = float(position["avg_price"])
        price = _bid(quotes[symbol]) if symbol in quotes else None
        if price is None:
            pnl_text = "n/a (no quote)"
        else:
            pnl = (price - average) * quantity
            unrealized += pnl
            market_value += price * quantity
            pnl_text = _money(pnl)
        print("{}: qty={} avg={} current={} unrealized={}".format(
            symbol,
            quantity,
            _money(average),
            _money(price) if price is not None else "n/a",
            pnl_text,
        ))

    equity = cash + market_value
    print("\nAccount summary")
    print("---------------")
    print("Realized P&L:   {}".format(_money(realized)))
    print("Unrealized P&L: {}".format(_money(unrealized)))
    print("Total P&L:      {}".format(_money(realized + unrealized)))
    print("Cash:           {}".format(_money(cash)))
    print("Equity:         {}".format(_money(equity)))
    if day_start:
        print("Day P&L:        {}".format(_money(equity - day_start)))

    print("\nRecent closed trades")
    print("--------------------")
    if not trades:
        print("None")
    for trade in trades:
        pnl = float(trade.get("profit_or_loss", trade.get("pnl", 0)))
        result = trade.get("result") or ("PROFIT" if pnl >= 0 else "LOSS")
        print("{} {} qty={} entry={} exit={} {} {}".format(
            trade.get("timestamp", ""),
            trade.get("symbol", ""),
            trade.get("quantity", ""),
            _money(float(trade.get("entry_price", 0))),
            _money(float(trade.get("exit_price", 0))),
            result,
            _money(pnl),
        ))


if __name__ == "__main__":
    main()