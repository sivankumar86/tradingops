import pandas as pd
from ta.volatility import BollingerBands, AverageTrueRange
from ta.momentum import RSIIndicator
from ta.trend import ADXIndicator

def extract_technical(df) -> pd:
    df["open"] = pd.to_numeric(df["open"])
    df["close"] = pd.to_numeric(df["close"])
    df["high"] = pd.to_numeric(df["high"])
    df["low"] = pd.to_numeric(df["low"])
    if "vix" in df.columns:
        df["vix"] = pd.to_numeric(df["vix"])
    indicator_bb = BollingerBands(close=df["close"], window=20, window_dev=2)
    # Add Bollinger Bands features
    df['bb_bbm'] = indicator_bb.bollinger_mavg()
    df['bb_bbh'] = indicator_bb.bollinger_hband()
    df['bb_bbl'] = indicator_bb.bollinger_lband()
    # Add Bollinger Band high indicator
    df['bb_bbhi'] = indicator_bb.bollinger_hband_indicator()
    df['bb_bbha'] = df['bb_bbhi'].rolling(window=3).max()

    # Add Bollinger Band low indicator
    df['bb_bbli'] = indicator_bb.bollinger_lband_indicator()
    df['bb_bbla'] = df['bb_bbli'].rolling(window=3).max()
    df['sma_20'] = df['close'].rolling(window=20).mean()
    df['sma_50'] = df['close'].rolling(window=50).mean()
    df['max_40'] = df['close'].rolling(window=40).max()
    df['min_40'] = df['close'].rolling(window=40).min()
    # Add Width Size Bollinger Bands
    df['bb_bbw'] = indicator_bb.bollinger_wband()
    # Add Percentage Bollinger Bands
    df['bb_bbp'] = indicator_bb.bollinger_pband()
    indicator_rsi = RSIIndicator(close=df["close"], window=15)
    df["rsi"] = indicator_rsi.rsi()
    df["width"] = df.apply(lambda row: row["open"] - row["close"], axis=1)
    df["tail"] = df.apply(lambda row: row["open"] - row["low"] if 0 > row["width"] else row["close"] - row["low"],
                          axis=1)
    df["rsi_y"] = df["rsi"].shift(1)
    df["is_red_day"] = df["close"] < df["open"]
    df["is_green_day"] = df["close"] > df["open"]
    df["prev_is_red"] = df["is_red_day"].shift(1).fillna(False).astype(bool)
    df["prev_is_green"] = df["is_green_day"].shift(1).fillna(False).astype(bool)
    df["first_red_after_green"] = df["is_red_day"] & ~df["prev_is_red"]
    df["first_green_after_red"] = df["is_green_day"] & ~df["prev_is_green"]
    indicator_adx = ADXIndicator(close=df["close"], high=df["high"], low=df["low"], window=15)
    df["adx"] = indicator_adx.adx()
    df["adx_pos"] = indicator_adx.adx_pos()
    df["adx_neg"] = indicator_adx.adx_neg()
    df["adx_change"] = df["adx"].diff()
    df["adx_change_3"] = df["adx"].diff(3)
    df["iron_condor"] = df.apply(
        lambda row: True if (0.01 * row["open"]) > abs(((row["max_40"] + row["min_40"])/2) - row["close"]) else False,
        axis=1)
    df["rsi_adx_buy"] = df.apply(lambda row: True if 45 > row["rsi"] > row["rsi_y"] and row["adx"] > 20  else False,
                                 axis=1)
    df["bb_buy"] = df.apply(lambda row: True if  row["rsi"] > row["rsi_y"] and row["bb_bbla"] > 0 else False,
                                 axis=1)
    df["rsi_adx_sell"] = df.apply(lambda row: True if 65 < row["rsi"] < row["rsi_y"] and row["adx"] > 20 else False,
                                  axis=1)
    df["bb_sell"] = df.apply(lambda row: True if row["rsi"] < row["rsi_y"] and row["bb_bbha"] > 0  else False,
                                  axis=1)
    df["candle_buy"] = df.apply(
        lambda row: True if 45 > row["rsi"] > row["rsi_y"] and abs(row["width"]) > (0.001 * row["open"]) and row[
            "tail"] > (2 * abs(row["width"])) else False, axis=1)
    df["trend_pullback_buy"] = (
        df["rsi_adx_buy"]
        & (df["close"] > df["sma_50"])
        & (df["adx_pos"] > df["adx_neg"])
    )
    df["trend_pullback_exit"] = (
        df["rsi_adx_sell"]
        | (df["close"] < df["sma_50"])
        | (df["adx_neg"] > df["adx_pos"])
    )
    df["bb_reversion_exit"] = (df["close"] >= df["bb_bbm"]) | df["bb_sell"]
    indicator_atr = AverageTrueRange(high=df["high"], low=df["low"], close=df["close"], window=14)
    df["atr"] = indicator_atr.average_true_range()
    df["atr_pct"] = df["atr"] / df["close"]

    # Extreme correction signals for options strategies
    df["rsi_extreme_oversold"] = df["rsi"] < 25.0  # Oversold: potential for naked put
    df["rsi_extreme_overbought"] = df["rsi"] > 75.0  # Overbought: potential for naked call
    df["high_volatility"] = df["atr_pct"] > df["atr_pct"].rolling(window=20).mean() * 1.5

    # Range detection for iron condor
    df["range_high"] = df["close"].rolling(window=20).max()
    df["range_low"] = df["close"].rolling(window=20).min()
    df["range_mid"] = (df["range_high"] + df["range_low"]) / 2.0
    df["close_to_range_mid"] = abs(df["close"] - df["range_mid"]) < (df["range_high"] - df["range_low"]) * 0.1
    df["in_consolidation"] = (df["high"] - df["low"]) < df["atr"] * 1.5

    # Covered call / credit spread alert (Rule 1)
    # RSI > 65 AND close > 20 MA AND first red day
    df["covered_call_alert"] = (
        (df["rsi"] > 65) &
        (df["close"] > df["sma_20"]) &
        df["first_red_after_green"]
    )

    # Cash put / credit put alert (Rule 2)
    # RSI < 35 AND close is 2% less than 20 MA AND VIX between 20-30 (if available) AND first green day
    if "vix" in df.columns:
        vix_check = (df["vix"] >= 20) & (df["vix"] <= 30)
    else:
        vix_check = pd.Series([True] * len(df), index=df.index)
    df["cash_put_alert"] = (
        (df["rsi"] < 35) &
        (df["close"] < df["sma_20"] * 0.98) &
        vix_check &
        df["first_green_after_red"]
    )
    return df
