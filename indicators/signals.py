import os

import pandas as pd

US_SYMBOLS = ["SPY", "QQQ", "VXX", "AMZN", "NVDA", "META", "GOOG", "AAPL", "MSFT"]
SAMCO_SYMBOLS = ["NIFTY BANK", "NIFTY 50"]


def analysis(df, symbol):
    ldf = df.tail(1)
    # Safely convert to bool, defaulting to False if NaN
    rsi_buy = bool(ldf["rsi_adx_buy"].item()) if pd.notna(ldf["rsi_adx_buy"].item()) else False
    rsi_sell = bool(ldf["rsi_adx_sell"].item()) if pd.notna(ldf["rsi_adx_sell"].item()) else False
    c_buy = bool(ldf["candle_buy"].item()) if pd.notna(ldf["candle_buy"].item()) else False
    iron = bool(ldf["iron_condor"].item()) if pd.notna(ldf["iron_condor"].item()) else False
    rsi_val = float(ldf["rsi"].item()) if pd.notna(ldf["rsi"].item()) else 0.0
    close_to_mid = bool(ldf["close_to_range_mid"].item()) if pd.notna(ldf["close_to_range_mid"].item()) else False
    consolidation = bool(ldf["in_consolidation"].item()) if pd.notna(ldf["in_consolidation"].item()) else False

    day = ldf["date"].item()

    # Extreme correction strategies have highest priority
    rsi_oversold = bool(ldf["rsi_extreme_oversold"].item()) if "rsi_extreme_oversold" in ldf.columns and pd.notna(ldf["rsi_extreme_oversold"].item()) else False
    rsi_overbought = bool(ldf["rsi_extreme_overbought"].item()) if "rsi_extreme_overbought" in ldf.columns and pd.notna(ldf["rsi_extreme_overbought"].item()) else False

    if rsi_val < 25.0 and rsi_oversold:
        return {
            "symbol": symbol,
            "day": day,
            "comments": f"Extreme oversold RSI {rsi_val:.1f} - naked put opportunity",
            "recommend": "naked_put"
        }
    elif rsi_val > 75.0 and rsi_overbought:
        return {
            "symbol": symbol,
            "day": day,
            "comments": f"Extreme overbought RSI {rsi_val:.1f} - naked call opportunity",
            "recommend": "naked_call"
        }
    # Iron condor when neutral and in range
    elif close_to_mid and consolidation:
        range_min = ldf["range_low"].item()
        range_max = ldf["range_high"].item()
        return {
            "symbol": symbol,
            "day": day,
            "comments": f"Consolidation near range mid {ldf['range_mid'].item():.0f} (range {range_min:.0f}-{range_max:.0f})",
            "recommend": "iron_condor"
        }
    # Traditional entry/exit signals
    elif rsi_buy or c_buy:
        return {
            "symbol": symbol,
            "day": day,
            "comments": f"rsi_adx_buy: {rsi_buy} | candle_buy: {c_buy}",
            "recommend": "buy"
        }
    elif rsi_sell:
        return {"symbol": symbol, "day": day, "comments": f"rsi_adx_sell: {rsi_sell}", "recommend": "sell"}
    elif iron:
        max_val = ldf["max_40"].item()
        min_val = ldf["min_40"].item()
        open_val = ldf["open"].item()
        return {
            "symbol": symbol,
            "day": day,
            "comments": f"iron_condor_pattern: min {min_val:.0f} max {max_val:.0f} open {open_val:.0f}",
            "recommend": "iron_condor"
        }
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

    adx_pos = ldf["adx_pos"].item() if pd.notna(ldf["adx_pos"].item()) else 0.0
    adx_neg = ldf["adx_neg"].item() if pd.notna(ldf["adx_neg"].item()) else 0.0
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