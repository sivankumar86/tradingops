import os
import time

import boto3
import pandas as pd
from technical import extract_technical
from alphavantage_usa import get_usmarket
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
        return {"symbol": symbol, "day": day, "comments": "rsi : " + str(rsi_buy) + "c_buy : " + str(c_buy), "recommend": "buy"}
    elif rsi_sell:
        return {"symbol": symbol, "day": day, "comments": "rsi : " + str(rsi_sell), "recommend": "sell"}
    elif iron:
        max = ldf["max_40"].item()
        min = ldf["min_40"].item()
        open = ldf["open"].item()
        return {"symbol": symbol, "day": day, "comments": "iron_condor : min {} max {} open {}".format(min, max, open), "recommend": "iron condor"}
    return None


def run_us_analysis():
    result = []
    for i, symbol in enumerate(US_SYMBOLS):
        try:
            inverselist = get_usmarket(symbol)
            df = pd.DataFrame(inverselist)
            df = extract_technical(df)
            temp_res = analysis(df, symbol)
            if temp_res:
                result.append(temp_res)
        except Exception as e:
            print("error : " + str(e))
        if i < len(US_SYMBOLS) - 1:
            time.sleep(1.2)  # AlphaVantage free tier: 1 request/second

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
            temp_res = analysis(df, symbol)
            if temp_res:
                result.append(temp_res)
    except Exception as e:
        print("Samco error : " + str(e))
    return result


def send_email_details(output):
    region = os.environ.get("SES_REGION", "ap-southeast-2")
    source = os.environ.get("SES_FROM_EMAIL", "tradingops@anaithum.com")
    to_addresses = [
        address.strip()
        for address in os.environ.get("SES_TO_EMAIL", "redacted@example.com").split(",")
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