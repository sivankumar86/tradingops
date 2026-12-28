import math
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd

from signals import analysis
from technical import extract_technical


def _safe_float(value, default=0.0, min_val=None, max_val=None):
    """Safely convert to float with optional bounds checking."""
    try:
        f = float(value)
        if not math.isfinite(f):
            return default
        if min_val is not None and f < min_val:
            return default
        if max_val is not None and f > max_val:
            return default
        return f
    except (ValueError, TypeError):
        return default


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


def latest_signal(df, symbol="", live_price=None, use_previous_close_filter=True):
    row = df.iloc[-1]
    signal_close = _safe_float(row["close"], min_val=0.001)
    if live_price is None:
        previous_close = _safe_float(df.iloc[-2]["close"], min_val=0.001) if len(df) > 1 else signal_close
        current_price = signal_close
    else:
        previous_close = signal_close
        current_price = _safe_float(live_price, min_val=0.001)
    bullish = current_price > previous_close
    bearish = current_price < previous_close
    alert = analysis(df, symbol)
    entry = bool(alert and alert["recommend"] == "buy")
    exit_signal = bool(alert and alert["recommend"] == "sell")
    if use_previous_close_filter:
        entry = entry and bullish
        exit_signal = exit_signal or bearish
    return {
        "date": row["date"],
        "close": signal_close,
        "live_price": current_price,
        "previous_close": previous_close,
        "bullish": bullish,
        "bearish": bearish,
        "atr": _safe_float(row["atr"], min_val=0.0),
        "rsi": _safe_float(row["rsi"], min_val=0.0, max_val=100.0),
        "adx": _safe_float(row["adx"], min_val=0.0),
        "entry": entry,
        "exit": exit_signal,
        "alert": alert,
    }


def position_size(equity, price, atr, risk_per_trade_pct, max_position_value,
                  atr_multiplier=1.5):
    """Educational sizing: risk budget / ATR stop, capped by position value."""
    price = _safe_float(price, min_val=0.001)
    equity = _safe_float(equity, min_val=0.001)
    atr = _safe_float(atr, min_val=0.0)

    if price <= 0 or equity <= 0:
        return 0, 0.0

    # Fallback ATR if zero or missing
    if atr <= 0:
        atr = price * 0.005

    stop_distance = max(atr * atr_multiplier, price * 0.002)
    risk_budget = equity * risk_per_trade_pct / 100.0
    quantity = math.floor(risk_budget / stop_distance)
    quantity = min(quantity, math.floor(max_position_value / price))
    return max(quantity, 0), stop_distance# CI/CD test - Tue Dec 29 04:03:21 AEDT 2026
# CI test - Tue Dec 29 04:13:06 AEDT 2026
# Both indicators and algo test
# Algo CI test - Tue Dec 29 04:18:10 AEDT 2026
# Both indicators and algo final test
