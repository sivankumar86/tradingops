import os
import time

import requests


def get_usmarket(symbol) -> list:
    api_key = os.environ.get("ALPHAVANTAGE_API_KEY")
    if not api_key:
        raise ValueError("ALPHAVANTAGE_API_KEY environment variable is required")
    url = f'https://www.alphavantage.co/query?function=TIME_SERIES_DAILY&symbol={symbol}&apikey={api_key}'  # &outputsize=full
    message = "unexpected response"
    for attempt in range(4):
        r = requests.get(url, timeout=60)
        data = r.json()
        if "Time Series (Daily)" in data:
            reformat = []
            for key, value in data["Time Series (Daily)"].items():
                reformat.append({"date": key,
                                 "open": value["1. open"],
                                 "high": value["2. high"],
                                 "low": value["3. low"],
                                 "close": value["4. close"]
                                 })
            inverselist = reformat[::-1]
            return inverselist
        if data.get("Error Message"):
            message = data["Error Message"]
            break
        message = data.get("Information") or data.get("Note") or str(data)
        if "per day" in message:
            break  # daily quota exhausted; retrying won't help
        if attempt < 3:
            time.sleep(2 ** (attempt + 1))  # 2s, 4s, 8s backoff
    raise RuntimeError(f"AlphaVantage error for {symbol}: {message}")