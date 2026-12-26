import os
import time

import boto3
import pandas as pd
from technical import extract_technical
from alphavantage_usa import get_usmarket
from events import get_us_event_alerts
from samco_ops import samcoAPI

samco = samcoAPI()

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
        return {"symbol": symbol, "day": day, "comments": "rsi : " + str(rsi_buy) + "c_buy : " + str(c_buy), "entry": "Next open (backtest rule)", "exit": "rsi_adx_sell or 20 bars", "recommend": "buy"}
    elif rsi_sell:
        return {"symbol": symbol, "day": day, "comments": "rsi : " + str(rsi_sell), "entry": "Next open (backtest rule)", "exit": "rsi_adx_buy or 20 bars", "recommend": "sell"}
    elif iron:
        max = ldf["max_40"].item()
        min = ldf["min_40"].item()
        open = ldf["open"].item()
        return {"symbol": symbol, "day": day, "comments": "iron_condor : min {} max {} open {}".format(min, max, open), "entry": "Not validated without options data", "exit": "Define risk before entry", "recommend": "iron condor"}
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
        "entry": "Alert only",
        "exit": "Alert only",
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


def run_us_analysis():
    result = []
    for i, symbol in enumerate(US_SYMBOLS):
        try:
            inverselist = get_usmarket(symbol)
            df = pd.DataFrame(inverselist)
            df = extract_technical(df)
            result.extend(analyse_symbol(df, symbol))
        except Exception as e:
            print("error : " + str(e))
        if i < len(US_SYMBOLS) - 1:
            time.sleep(1.2)  # AlphaVantage free tier: 1 request/second

    try:
        event_alerts, event_errors = get_us_event_alerts(
            US_SYMBOLS,
            os.environ.get("ALPHAVANTAGE_API_KEY"),
            lookahead_days=int(os.environ.get("EVENT_LOOKAHEAD_DAYS", "14")),
            earnings_blackout_days=int(os.environ.get("EARNINGS_BLACKOUT_DAYS", "14")),
            macro_blackout_days=int(os.environ.get("MACRO_BLACKOUT_DAYS", "1")),
        )
        for error in event_errors:
            print("Event calendar error : " + error)
        result.extend(event_alerts)
    except Exception as e:
        print("Event calendar error : " + str(e))

    print("US Results : ")
    print(result)
    return result


def run_samco_analysis():
    result = []
    fromdate = os.environ.get("SAMCO_FROM_DATE", "2024-10-11")
    try:
        request_login = samco.login()
        if request_login.get("status") != "Success":
            raise RuntimeError(request_login.get("statusMessage", "Samco login failed"))
        session_token = request_login['sessionToken']

        for symbol in SAMCO_SYMBOLS:
            inverselist = samco.getIndexHistory(session_token, symbol, fromdate)
            if inverselist.get("status") != "Success":
                print("error : " + str(inverselist.get("statusMessage")))
                continue
            df = pd.DataFrame(inverselist["indexCandleData"])
            df = extract_technical(df)
            result.extend(analyse_symbol(df, symbol))
    except Exception as e:
        print("Samco error : " + str(e))
    return result


def send_email_details(output):
    region = os.environ.get("SES_REGION", "ap-southeast-2")
    source = os.environ.get("SES_FROM_EMAIL", "tradingops@anaithum.com")
    to_addresses = [
        address.strip()
        for address in os.environ["SES_TO_EMAIL"].split(",")
        if address.strip()
    ]

    client = boto3.client('ses', region_name=region)
    response = client.send_email(
        Destination={
            'ToAddresses': to_addresses,
        },
        Message={
            'Body': {
                'Html': {
                    'Charset': 'UTF-8',
                    'Data': output.to_html(),
                },
            },
            'Subject': {
                'Charset': 'UTF-8',
                'Data': 'Stock Analysis',
            },
        },
        Source=source,
    )
    print(response)
    return response


def main():
    result = run_us_analysis()
    result.extend(run_samco_analysis())

    if result:
        output = pd.DataFrame(result)
        print(result)
        try:
            send_email_details(output)
        except Exception as e:
            print("Email error : " + str(e))
    return result


if __name__ == "__main__":
    main()