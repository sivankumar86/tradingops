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
    for pair in raw.split(","):
        if ":" not in pair:
            continue
        signal_symbol, trading_symbol = pair.split(":", 1)
        signal_symbol = signal_symbol.strip().upper()
        trading_symbol = trading_symbol.strip().upper()
        if signal_symbol and trading_symbol:
            mapping[signal_symbol] = trading_symbol
    return mapping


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
    return PaperConfig(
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


def _options_config_from_env():
    return OptionsConfig(
        enabled=os.environ.get("OPTIONS_ENABLED", "true").strip().lower() == "true",
        min_entry_dte=int(os.environ.get("OPTION_MIN_ENTRY_DTE", "22")),
        loss_recovery_dte=int(os.environ.get("OPTION_LOSS_RECOVERY_DTE", "21")),
        hard_exit_dte=int(os.environ.get("OPTION_HARD_EXIT_DTE", "5")),
        short_strike_pct=float(os.environ.get("OPTION_SHORT_STRIKE_PCT", "2.0")),
        wing_width_strikes=int(os.environ.get("OPTION_WING_WIDTH_STRIKES", "1")),
        profit_target_pct=float(os.environ.get("OPTION_PROFIT_TARGET_PCT", "25.0")),
        max_position_pct=float(os.environ.get("OPTION_MAX_POSITION_PCT", "10.0")),
        slippage_bps=float(os.environ.get("OPTION_SLIPPAGE_BPS", "5")),
        max_leg_spread_pct=float(os.environ.get("OPTION_MAX_LEG_SPREAD_PCT", "20.0")),
        lot_size=int(os.environ.get("OPTION_LOT_SIZE", "0")),
        capital=float(os.environ.get("PAPER_CAPITAL", "50000")),
        daily_loss_limit_pct=float(os.environ.get("DAILY_LOSS_LIMIT_PCT", "5.0")),
        max_total_loss_pct=float(os.environ.get("MAX_TOTAL_LOSS_PCT", "5.0")),
    )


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