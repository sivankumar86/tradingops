#!/usr/bin/env python3
"""Research backtest for the underlying signal rules.

This is a long-only equity/index backtest, not an options backtest. It does not
model option premiums, IV, strikes, assignment, or option-specific risk.
"""

import argparse
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import yfinance as yf

try:
    from technical import extract_technical
except ImportError:  # pragma: no cover - allows `python -m indicators.backtest`
    from indicators.technical import extract_technical


SYMBOL_MAP = {
    "NIFTY 50": "^NSEI",
    "NIFTY BANK": "^NSEBANK",
}
DEFAULT_SYMBOLS = [
    "SPY", "QQQ", "VXX", "AMZN", "NVDA", "META",
    "GOOG", "AAPL", "MSFT", "NIFTY 50", "NIFTY BANK",
]
COST_BPS = 5.0  # per side, covers a simple slippage/fee assumption

STRATEGIES = {
    "current_buy_signal": {
        "entry": lambda df: df["rsi_adx_buy"] | df["candle_buy"],
        "exit": lambda df: df["rsi_adx_sell"],
        "max_hold": 20,
        "entry_rule": "rsi_adx_buy OR candle_buy",
        "exit_rule": "rsi_adx_sell",
    },
    "trend_pullback": {
        "entry": lambda df: df["trend_pullback_buy"],
        "exit": lambda df: df["trend_pullback_exit"],
        "max_hold": 20,
        "entry_rule": "rsi_adx_buy AND close > SMA50 AND +DI > -DI",
        "exit_rule": "rsi_adx_sell OR close < SMA50 OR -DI > +DI",
    },
    "bollinger_reversion": {
        "entry": lambda df: df["bb_buy"],
        "exit": lambda df: df["bb_reversion_exit"],
        "max_hold": 10,
        "entry_rule": "bb_buy",
        "exit_rule": "close >= middle Bollinger Band OR bb_sell",
    },
}


def load_data(symbol, period):
    ticker = SYMBOL_MAP.get(symbol, symbol)
    raw = yf.Ticker(ticker).history(period=period, auto_adjust=False)
    if raw.empty:
        raise ValueError("no data returned for {}".format(ticker))
    raw = raw.reset_index()
    date_column = "Date" if "Date" in raw.columns else raw.columns[0]
    df = pd.DataFrame({
        "date": pd.to_datetime(raw[date_column]).dt.strftime("%Y-%m-%d"),
        "open": raw["Open"].astype(float),
        "high": raw["High"].astype(float),
        "low": raw["Low"].astype(float),
        "close": raw["Close"].astype(float),
        "volume": raw["Volume"].astype(float),
    })
    return df


def _close_trade(position, exit_date, exit_price, exit_index, reason):
    return {
        "entry_date": position["entry_date"],
        "exit_date": exit_date,
        "entry_price": position["entry_price"],
        "exit_price": exit_price,
        "bars_held": exit_index - position["entry_index"],
        "return": exit_price / position["entry_price"] - 1.0,
        "exit_reason": reason,
    }


def run_backtest(df, entry_mask, exit_mask, max_hold, cost_bps=COST_BPS):
    """Long-only, one position at a time, execute at the next bar's open."""
    df = df.reset_index(drop=True)
    entry_mask = pd.Series(entry_mask).fillna(False).astype(bool).to_numpy()
    exit_mask = pd.Series(exit_mask).fillna(False).astype(bool).to_numpy()
    cost = cost_bps / 10000.0

    trades = []
    position = None
    pending_entry = False
    pending_exit = False
    pending_reason = None

    for i in range(len(df) - 1):
        if position is None and pending_entry:
            position = {
                "entry_index": i,
                "entry_date": df.at[i, "date"],
                "entry_price": float(df.at[i, "open"]) * (1 + cost),
            }
            pending_entry = False
        elif position is not None and pending_exit:
            exit_price = float(df.at[i, "open"]) * (1 - cost)
            trades.append(_close_trade(
                position, df.at[i, "date"], exit_price, i, pending_reason
            ))
            position = None
            pending_exit = False
            pending_reason = None

        if position is None:
            if entry_mask[i]:
                pending_entry = True
        elif exit_mask[i] or (i - position["entry_index"] >= max_hold):
            pending_exit = True
            pending_reason = "signal" if exit_mask[i] else "time_stop"

    if position is not None:
        exit_price = float(df.at[len(df) - 1, "close"]) * (1 - cost)
        trades.append(_close_trade(
            position, df.at[len(df) - 1, "date"], exit_price,
            len(df) - 1, "end_of_data"
        ))
    return trades


def calculate_metrics(trades):
    if not trades:
        return {
            "trades": 0,
            "win_rate": None,
            "avg_return": None,
            "total_return": None,
            "profit_factor": None,
            "max_drawdown": None,
        }
    returns = np.array([trade["return"] for trade in trades], dtype=float)
    equity = np.cumprod(1.0 + returns)
    peaks = np.maximum.accumulate(equity)
    drawdowns = equity / peaks - 1.0
    wins = returns[returns > 0]
    losses = returns[returns < 0]
    profit_factor = wins.sum() / abs(losses.sum()) if losses.sum() else float("inf")
    return {
        "trades": len(returns),
        "win_rate": float((returns > 0).mean()),
        "avg_return": float(returns.mean()),
        "total_return": float(equity[-1] - 1.0),
        "profit_factor": float(profit_factor),
        "max_drawdown": float(drawdowns.min()),
    }


def _pct(value):
    return "n/a" if value is None else "{:.2f}%".format(value * 100)


def _number(value):
    if value is None:
        return "n/a"
    if value == float("inf"):
        return "inf"
    return "{:.2f}".format(value)


def _row(symbol, strategy, metrics, buy_hold):
    return "| {} | {} | {} | {} | {} | {} | {} | {} | {} |".format(
        symbol,
        strategy,
        metrics["trades"],
        _pct(metrics["win_rate"]),
        _pct(metrics["avg_return"]),
        _pct(metrics["total_return"]),
        _pct(metrics["max_drawdown"]),
        _number(metrics["profit_factor"]),
        _pct(buy_hold),
    )


def write_report(path, period, rows, oos_rows, pooled_rows, pooled_oos_rows, ranges):
    lines = [
        "# Backtest results",
        "",
        "Generated: {}".format(datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")),
        "",
        "**Research only.** This is a long-only backtest of the underlying signal rules. "
        "It is not an options backtest and does not model premiums, IV, strikes, "
        "assignment, or option liquidity. Past performance does not guarantee future results.",
        "",
        "- Data: Yahoo Finance daily OHLCV, period `{}`, unadjusted prices.".format(period),
        "- Execution: signal at bar close, entry/exit at the next bar open.",
        "- Cost assumption: {} bps per side.".format(COST_BPS),
        "- One position per symbol; no shorting; open positions closed at end of data.",
        "- Out-of-sample section: trades entered in the last 30% of each symbol's bars.",
        "- No parameter optimization was performed.",
        "",
        "## Strategy rules",
        "",
        "| Strategy | Entry | Exit | Max hold |",
        "|---|---|---|---|",
    ]
    for name, spec in STRATEGIES.items():
        lines.append("| {} | {} | {} | {} bars |".format(
            name, spec["entry_rule"], spec["exit_rule"], spec["max_hold"]
        ))
    lines += [
        "",
        "## Data ranges",
        "",
        "| Symbol | Bars | Start | End |",
        "|---|---|---|---|",
    ]
    for symbol, info in ranges.items():
        lines.append("| {} | {} | {} | {} |".format(
            symbol, info["bars"], info["start"], info["end"]
        ))

    for title, table_rows in [
        ("Full-period results", rows),
        ("Out-of-sample results (last 30%)", oos_rows),
    ]:
        lines += [
            "",
            "## " + title,
            "",
            "| Symbol | Strategy | Trades | Win rate | Avg trade | Total return | Max drawdown | Profit factor | Buy & hold |",
            "|---|---|---|---:|---:|---:|---:|---:|---:|",
        ]
        lines.extend(table_rows)

    for title, table_rows in [
        ("Pooled full-period results", pooled_rows),
        ("Pooled out-of-sample results", pooled_oos_rows),
    ]:
        lines += [
            "",
            "## " + title,
            "",
            "| Strategy | Trades | Win rate | Avg trade | Total return | Max drawdown | Profit factor |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
        lines.extend(table_rows)

    lines += [
        "",
        "## Iron condor flag",
        "",
        "The `iron_condor` flag is not an options backtest. It only marks price near "
        "the 40-bar midpoint. A real condor test needs historical option chains, "
        "IV, strike selection, credit received, assignment, and fill assumptions. "
        "No entry or exit should be inferred from this flag alone.",
        "",
    ]
    with open(path, "w") as handle:
        handle.write("\n".join(lines))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--period", default="5y")
    parser.add_argument("--output", default="backtest_results.md")
    parser.add_argument("--symbols", nargs="*", default=DEFAULT_SYMBOLS)
    parser.add_argument("--cost-bps", type=float, default=COST_BPS)
    args = parser.parse_args()

    rows = []
    oos_rows = []
    ranges = {}
    trades_by_strategy = {name: [] for name in STRATEGIES}
    oos_trades_by_strategy = {name: [] for name in STRATEGIES}
    buy_hold_by_symbol = {}

    for symbol in args.symbols:
        try:
            df = extract_technical(load_data(symbol, args.period))
        except Exception as exc:
            print("{}: data error: {}".format(symbol, exc))
            continue

        split_index = int(len(df) * 0.7)
        split_date = df.at[split_index, "date"]
        ranges[symbol] = {
            "bars": len(df),
            "start": df.at[0, "date"],
            "end": df.at[len(df) - 1, "date"],
        }
        buy_hold_by_symbol[symbol] = {
            "full": float(df["close"].iloc[-1] / df["close"].iloc[0] - 1),
            "oos": float(df["close"].iloc[-1] / df["close"].iloc[split_index] - 1),
        }

        for name, spec in STRATEGIES.items():
            trades = run_backtest(
                df,
                spec["entry"](df),
                spec["exit"](df),
                spec["max_hold"],
                args.cost_bps,
            )
            for trade in trades:
                trade["symbol"] = symbol
                trade["strategy"] = name
            trades_by_strategy[name].extend(trades)
            oos_trades = [t for t in trades if t["entry_date"] >= split_date]
            oos_trades_by_strategy[name].extend(oos_trades)

            rows.append(_row(symbol, name, calculate_metrics(trades),
                             buy_hold_by_symbol[symbol]["full"]))
            oos_rows.append(_row(symbol, name, calculate_metrics(oos_trades),
                                 buy_hold_by_symbol[symbol]["oos"]))

    pooled_rows = []
    pooled_oos_rows = []
    for name in STRATEGIES:
        metrics = calculate_metrics(trades_by_strategy[name])
        pooled_rows.append("| {} | {} | {} | {} | {} | {} | {} |".format(
            name, metrics["trades"], _pct(metrics["win_rate"]),
            _pct(metrics["avg_return"]), _pct(metrics["total_return"]),
            _pct(metrics["max_drawdown"]), _number(metrics["profit_factor"]),
        ))
        oos_metrics = calculate_metrics(oos_trades_by_strategy[name])
        pooled_oos_rows.append("| {} | {} | {} | {} | {} | {} | {} |".format(
            name, oos_metrics["trades"], _pct(oos_metrics["win_rate"]),
            _pct(oos_metrics["avg_return"]), _pct(oos_metrics["total_return"]),
            _pct(oos_metrics["max_drawdown"]), _number(oos_metrics["profit_factor"]),
        ))

    write_report(args.output, args.period, rows, oos_rows,
                 pooled_rows, pooled_oos_rows, ranges)
    print("Wrote {}".format(args.output))
    for row in pooled_rows:
        print(row)
    print("Out-of-sample:")
    for row in pooled_oos_rows:
        print(row)


if __name__ == "__main__":
    main()