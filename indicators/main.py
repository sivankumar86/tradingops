import os
import time

import boto3
import pandas as pd
from technical import extract_technical
from alphavantage_usa import get_usmarket
from events import get_us_event_alerts
from samco_ops import samcoAPI
from signals import US_SYMBOLS, SAMCO_SYMBOLS, analyse_symbol

samco = samcoAPI()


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
    main()# CI/CD test - Tue Dec 29 04:03:21 AEDT 2026
# CI test - Tue Dec 29 04:10:59 AEDT 2026
# CI retry - Tue Dec 29 04:12:23 AEDT 2026
# Both indicators and algo test
# CI retry with updated IAM - Tue Dec 29 04:13:45 AEDT 2026
# CI with comprehensive IAM - Tue Dec 29 04:14:49 AEDT 2026
# CI with final IAM policy - Tue Dec 29 04:16:11 AEDT 2026
# Both indicators and algo final test
# Email test - should send to sivankumar86@gmail.com - Tue Dec 29 04:19:52 AEDT 2026
# Final test - signal fixes and email
# Force redeploy indicators
# Final signal fix - column checks
# ADX fix
