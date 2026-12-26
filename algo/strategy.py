import math
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd

from signals import analysis
from technical import extract_technical


def prepare_frame(candles):
    """Convert Samco daily candles to an indicator-ready frame."""
    df = pd.DataFrame(candles)
    if df.empty:
        raise ValueError("no candles returned")
    df = df.rename(columns={"dateTime": "date"})
    if "date" not in df.columns:
        raise ValueError("candle data has no date field")
    for column in ("open", "high", "low", "close", "volume"):
        df[column] = pd.to_numeric(df[column], errors="coerce")
    df = df.dropna(subset=["open", "high", "low", "close"])
    df["date"] = df["date"].astype(str)
    df = df.sort_values("date").reset_index(drop=True)

    # Ignore a candle for the current session; signals use completed daily bars.
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()
    if len(df) > 1 and df.iloc[-1]["date"][:10] == today:
        df = df.iloc[:-1].copy()
    if len(df) < 60:
        raise ValueError("not enough completed candles: {}".format(len(df)))
    return extract_technical(df)


def latest_signal(df, symbol=""):
    row = df.iloc[-1]
    alert = analysis(df, symbol)
    return {
        "date": row["date"],
        "close": float(row["close"]),
        "atr": float(row["atr"]),
        "rsi": float(row["rsi"]),
        "adx": float(row["adx"]),
        "entry": bool(alert and alert["recommend"] == "buy"),
        "exit": bool(alert and alert["recommend"] == "sell"),
        "alert": alert,
    }


def position_size(equity, price, atr, risk_per_trade_pct, max_position_value,
                  atr_multiplier=1.5):
    """Educational sizing: risk budget / ATR stop, capped by position value."""
    if price <= 0 or equity <= 0:
        return 0, 0.0
    if not math.isfinite(atr) or atr <= 0:
        atr = price * 0.005
    stop_distance = max(atr * atr_multiplier, price * 0.002)
    risk_budget = equity * risk_per_trade_pct / 100.0
    quantity = math.floor(risk_budget / stop_distance)
    quantity = min(quantity, math.floor(max_position_value / price))
    return max(quantity, 0), stop_distance