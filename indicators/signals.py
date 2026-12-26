import os

import pandas as pd

US_SYMBOLS = ["SPY", "QQQ", "VXX", "AMZN", "NVDA", "META", "GOOG", "AAPL", "MSFT"]
SAMCO_SYMBOLS = ["NIFTY BANK", "NIFTY 50"]


def analysis(df, symbol):
    ldf = df.tail(1)
    rsi_buy = ldf["rsi_adx_buy"].item()
    rsi_sell = ldf["rsi_adx_sell"].item()
    c_buy = ldf["candle_buy"].item()
    iron = ldf["iron_condor"].item()

    day = ldf["date"].item()
    if rsi_buy or c_buy:
        return {"symbol": symbol, "day": day, "comments": "rsi : " + str(rsi_buy) + "c_buy : " + str(c_buy), "recommend": "buy"}
    elif rsi_sell:
        return {"symbol": symbol, "day": day, "comments": "rsi : " + str(rsi_sell), "recommend": "sell"}
    elif iron:
        max = ldf["max_40"].item()
        min = ldf["min_40"].item()
        open = ldf["open"].item()
        return {"symbol": symbol, "day": day, "comments": "iron_condor : min {} max {} open {}".format(min, max, open), "recommend": "iron condor"}
    return None


def adx_alert(df, symbol):
    """Alert when ADX changes quickly; ADX measures strength, not direction."""
    ldf = df.tail(1)
    adx = ldf["adx"].item()
    change = ldf["adx_change"].item()
    change_3 = ldf["adx_change_3"].item()
    if pd.isna(adx) or pd.isna(change):
        return None

    threshold_1d = float(os.environ.get("ADX_CHANGE_1D", "2.0"))
    threshold_3d = float(os.environ.get("ADX_CHANGE_3D", "5.0"))
    change_3 = 0.0 if pd.isna(change_3) else change_3

    fast_1d = abs(change) >= threshold_1d
    fast_3d = abs(change_3) >= threshold_3d
    if not (fast_1d or fast_3d):
        return None

    if fast_1d:
        direction = "rising" if change > 0 else "falling"
    else:
        direction = "rising" if change_3 > 0 else "falling"

    adx_pos = ldf["adx_pos"].item()
    adx_neg = ldf["adx_neg"].item()
    di_bias = "bullish" if adx_pos > adx_neg else "bearish"
    return {
        "symbol": symbol,
        "day": ldf["date"].item(),
        "comments": "ADX {:.1f}; 1d {:+.1f}; 3d {:+.1f}; +DI {:.1f}; -DI {:.1f} ({} bias)".format(
            adx, change, change_3, adx_pos, adx_neg, di_bias),
        "recommend": "ADX {} fast".format(direction),
    }


def analyse_symbol(df, symbol):
    """Keep trade signals and ADX warnings as separate rows."""
    signals = []
    signal = analysis(df, symbol)
    if signal:
        signals.append(signal)
    alert = adx_alert(df, symbol)
    if alert:
        signals.append(alert)
    return signals