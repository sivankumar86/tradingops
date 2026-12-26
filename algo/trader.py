import json
import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import boto3

from paper_broker import PaperBroker, PaperConfig
from options_paper import OptionsPaper, OptionsConfig
from samco_client import SamcoClient
from state import DynamoState
from strategy import latest_signal, prepare_frame


def _parse_signal_map(raw):
    mapping = {}
    for i, pair in enumerate(raw.split(",")):
        pair = pair.strip()
        if not pair:
            continue
        if ":" not in pair:
            raise ValueError(f"Signal map entry {i}: '{pair}' missing ':' separator")
        signal_symbol, trading_symbol = pair.split(":", 1)
        signal_symbol = signal_symbol.strip().upper()
        trading_symbol = trading_symbol.strip().upper()
        if not signal_symbol or not trading_symbol:
            raise ValueError(f"Signal map entry {i}: empty symbol after split")
        mapping[signal_symbol] = trading_symbol
    return mapping


def _validate_config(config):
    errors = []
    if config.capital <= 0:
        errors.append("PAPER_CAPITAL must be > 0")
    if not (0 < config.risk_per_trade_pct <= 50):
        errors.append("RISK_PER_TRADE_PCT must be 0-50%")
    if config.max_position_value <= 0:
        errors.append("MAX_POSITION_VALUE must be > 0")
    if config.max_open_positions < 1:
        errors.append("MAX_OPEN_POSITIONS must be >= 1")
    if not (0 <= config.daily_loss_limit_pct <= 100):
        errors.append("DAILY_LOSS_LIMIT_PCT must be 0-100%")
    if not (0 <= config.max_total_loss_pct <= 100):
        errors.append("MAX_TOTAL_LOSS_PCT must be 0-100%")
    if config.slippage_bps < 0:
        errors.append("SLIPPAGE_BPS must be >= 0")
    if config.atr_multiplier <= 0:
        errors.append("ATR_MULTIPLIER must be > 0")
    if config.take_profit_pct < 0:
        errors.append("TAKE_PROFIT_PCT must be >= 0")
    if config.lookback_days < 60:
        errors.append("LOOKBACK_DAYS must be >= 60")
    if not config.signal_map:
        errors.append("SIGNAL_MAP or UNIVERSE must produce at least one mapping")
    if errors:
        raise ValueError("Invalid config: " + "; ".join(errors))


def _config_from_env():
    raw_map = os.environ.get(
        "SIGNAL_MAP",
        "NIFTY 50:NIFTYBEES,NIFTY BANK:BANKBEES",
    )
    signal_map = _parse_signal_map(raw_map)
    if not signal_map:
        universe = tuple(
            symbol.strip().upper()
            for symbol in os.environ.get("UNIVERSE", "NIFTYBEES,BANKBEES").split(",")
            if symbol.strip()
        )
        signal_map = {symbol: symbol for symbol in universe}
    universe = tuple(dict.fromkeys(signal_map.values()))
    capital = float(os.environ.get("PAPER_CAPITAL", "50000"))
    position_pct = float(os.environ.get("POSITION_PCT_OF_CAPITAL", "5.0"))
    max_position_pct = float(os.environ.get("MAX_POSITION_PCT_OF_CAPITAL", "10.0"))
    position_pct = max(0.0, min(position_pct, max_position_pct))
    config = PaperConfig(
        capital=capital,
        universe=universe,
        risk_per_trade_pct=float(os.environ.get("RISK_PER_TRADE_PCT", "1.0")),
        max_position_value=capital * position_pct / 100.0,
        max_open_positions=int(os.environ.get("MAX_OPEN_POSITIONS", "5")),
        daily_loss_limit_pct=float(os.environ.get("DAILY_LOSS_LIMIT_PCT", "5.0")),
        max_total_loss_pct=float(os.environ.get("MAX_TOTAL_LOSS_PCT", "5.0")),
        slippage_bps=float(os.environ.get("SLIPPAGE_BPS", "5")),
        adjust_bps=float(os.environ.get("ADJUST_BPS", "10")),
        max_adjustments=int(os.environ.get("MAX_ADJUSTMENTS", "3")),
        order_timeout_runs=int(os.environ.get("ORDER_TIMEOUT_RUNS", "3")),
        atr_multiplier=float(os.environ.get("ATR_MULTIPLIER", "1.5")),
        take_profit_pct=float(os.environ.get("TAKE_PROFIT_PCT", "45.0")),
        lookback_days=int(os.environ.get("LOOKBACK_DAYS", "180")),
        signal_map=signal_map,
        use_previous_close_filter=os.environ.get("PREVIOUS_CLOSE_FILTER", "true").strip().lower() == "true",
    )
    _validate_config(config)
    return config


def _validate_options_config(config):
    errors = []
    if config.min_entry_dte < 7:
        errors.append("OPTION_MIN_ENTRY_DTE must be >= 7")
    if config.hard_exit_dte >= config.loss_recovery_dte:
        errors.append("OPTION_HARD_EXIT_DTE must be < OPTION_LOSS_RECOVERY_DTE")
    if not (0 < config.short_strike_pct < 10):
        errors.append("OPTION_SHORT_STRIKE_PCT must be 0-10%")
    if config.wing_width_strikes < 1:
        errors.append("OPTION_WING_WIDTH_STRIKES must be >= 1")
    if not (10 <= config.profit_target_pct <= 100):
        errors.append("OPTION_PROFIT_TARGET_PCT must be 10-100%")
    if not (0 < config.max_position_pct <= 50):
        errors.append("OPTION_MAX_POSITION_PCT must be 0-50%")
    if config.max_positions < 1:
        errors.append("OPTION_MAX_POSITIONS must be >= 1")
    if config.rsi_oversold_threshold >= 50:
        errors.append("RSI_OVERSOLD_THRESHOLD must be < 50")
    if config.rsi_overbought_threshold <= 50:
        errors.append("RSI_OVERBOUGHT_THRESHOLD must be > 50")
    # Naked strategy risk validation
    if not (5 <= config.naked_max_loss_pct <= 50):
        errors.append("NAKED_MAX_LOSS_PCT must be 5-50% (stop loss threshold)")
    if not (25 <= config.naked_profit_target_pct <= 100):
        errors.append("NAKED_PROFIT_TARGET_PCT must be 25-100%")
    if config.naked_hard_exit_dte < 1 or config.naked_hard_exit_dte > config.hard_exit_dte:
        errors.append("NAKED_HARD_EXIT_DTE must be 1+ and <= HARD_EXIT_DTE")
    if errors:
        raise ValueError("Invalid options config: " + "; ".join(errors))


def _options_config_from_env():
    strategies_raw = os.environ.get("OPTION_STRATEGIES", "iron_condor,naked_put,naked_call").lower()
    strategies = tuple(s.strip() for s in strategies_raw.split(",") if s.strip())

    config = OptionsConfig(
        enabled=os.environ.get("OPTIONS_ENABLED", "true").strip().lower() == "true",
        min_entry_dte=int(os.environ.get("OPTION_MIN_ENTRY_DTE", "22")),
        loss_recovery_dte=int(os.environ.get("OPTION_LOSS_RECOVERY_DTE", "21")),
        hard_exit_dte=int(os.environ.get("OPTION_HARD_EXIT_DTE", "5")),
        short_strike_pct=float(os.environ.get("OPTION_SHORT_STRIKE_PCT", "2.0")),
        wing_width_strikes=int(os.environ.get("OPTION_WING_WIDTH_STRIKES", "1")),
        max_wing_search_strikes=int(os.environ.get("OPTION_MAX_WING_SEARCH_STRIKES", "3")),
        profit_target_pct=float(os.environ.get("OPTION_PROFIT_TARGET_PCT", "25.0")),
        max_position_pct=float(os.environ.get("OPTION_MAX_POSITION_PCT", "10.0")),
        slippage_bps=float(os.environ.get("OPTION_SLIPPAGE_BPS", "5")),
        max_leg_spread_pct=float(os.environ.get("OPTION_MAX_LEG_SPREAD_PCT", "20.0")),
        lot_size=int(os.environ.get("OPTION_LOT_SIZE", "0")),
        max_positions=int(os.environ.get("OPTION_MAX_POSITIONS", "5")),
        capital=float(os.environ.get("PAPER_CAPITAL", "50000")),
        daily_loss_limit_pct=float(os.environ.get("DAILY_LOSS_LIMIT_PCT", "5.0")),
        max_total_loss_pct=float(os.environ.get("MAX_TOTAL_LOSS_PCT", "5.0")),
        strategies=strategies,
        rsi_oversold_threshold=float(os.environ.get("RSI_OVERSOLD_THRESHOLD", "25.0")),
        rsi_overbought_threshold=float(os.environ.get("RSI_OVERBOUGHT_THRESHOLD", "75.0")),
        # Naked strategy risk management
        naked_max_loss_pct=float(os.environ.get("NAKED_MAX_LOSS_PCT", "20.0")),
        naked_profit_target_pct=float(os.environ.get("NAKED_PROFIT_TARGET_PCT", "50.0")),
        naked_hard_exit_dte=int(os.environ.get("NAKED_HARD_EXIT_DTE", "3")),
    )
    _validate_options_config(config)
    return config


def _send_summary(result):
    recipients = [
        address.strip()
        for address in os.environ.get("ALERT_EMAIL", "").split(",")
        if address.strip()
    ]
    if not recipients:
        return
    ses = boto3.client("ses", region_name=os.environ.get("SES_REGION", "ap-southeast-2"))
    ses.send_email(
        Source=os.environ.get("SES_FROM_EMAIL", "tradingops@anaithum.com"),
        Destination={"ToAddresses": recipients},
        Message={
            "Subject": {"Data": "Paper trading summary", "Charset": "UTF-8"},
            "Body": {
                "Text": {
                    "Data": json.dumps(result, indent=2, default=str),
                    "Charset": "UTF-8",
                }
            },
        },
    )


def run():
    if os.environ.get("REAL_TRADING_ENABLED", "false").strip().lower() == "true":
        raise RuntimeError(
            "This build is paper-only. REAL_TRADING_ENABLED must remain false."
        )

    config = _config_from_env()
    client = SamcoClient()
    client.login()
    state = DynamoState(os.environ["PAPER_TABLE"])
    broker = PaperBroker(state, config)

    now = datetime.now(ZoneInfo("Asia/Kolkata"))
    today = now.date().isoformat()
    from_date = (now - timedelta(days=config.lookback_days)).date().isoformat()

    quotes = {}
    signals = {}
    errors = []
    evaluate_signals = True
    for symbol in config.universe:
        try:
            quotes[symbol] = client.get_quote(symbol)
        except Exception as exc:
            errors.append({"symbol": symbol, "error": str(exc)})

    if evaluate_signals:
        for signal_symbol, trading_symbol in config.signal_map.items():
            try:
                candles = client.get_index_daily_candles(
                    signal_symbol,
                    from_date,
                    today,
                )
                index_quote = client.get_index_quote(signal_symbol)
                live_spot = float(index_quote.get("spotPrice") or 0) or None
                signal = latest_signal(
                    prepare_frame(candles),
                    symbol=signal_symbol,
                    live_price=live_spot,
                    use_previous_close_filter=config.use_previous_close_filter,
                )
                etf_quote = quotes.get(trading_symbol) or {}
                etf_price = float(etf_quote.get("lastTradedPrice") or 0)
                index_close = signal["close"]
                signal["index_close"] = index_close
                if etf_price > 0 and index_close > 0:
                    signal["atr"] = signal["atr"] * (etf_price / index_close)
                    signal["close"] = etf_price
                signals[trading_symbol] = signal
            except Exception as exc:
                errors.append({"symbol": signal_symbol, "error": str(exc)})

    options_config = _options_config_from_env()
    options_result = None
    if options_config.enabled:
        options_engine = OptionsPaper(client, state, options_config)
        options_result = options_engine.run(client, signals)

    result = broker.run(quotes, signals, evaluate_signals=evaluate_signals)
    if options_result is not None:
        result["options"] = options_result
    result["signals"] = signals
    result["errors"] = errors
    _send_summary(result)
    return result