import os

import requests


BASE_URL = "https://tradeapi.samco.in"


class SamcoClient:
    """Read-only Samco client for authentication, quotes and candles."""

    def __init__(self, api_key=None, api_secret=None, timeout=60):
        self.api_key = api_key or os.environ["SAMCO_API_KEY"]
        self.api_secret = api_secret or os.environ["SAMCO_API_SECRET"]
        self.timeout = timeout
        self.session_token = None

    def login(self):
        response = requests.post(
            "{}/session/token".format(BASE_URL),
            json={"apiKey": self.api_key, "apiSecret": self.api_secret},
            timeout=self.timeout,
        )
        response.raise_for_status()
        data = response.json()
        if data.get("status") != "Success":
            raise RuntimeError(data.get("statusMessage", "Samco login failed"))
        self.session_token = data["sessionToken"]
        return self.session_token

    def _get(self, path, params):
        if not self.session_token:
            self.login()
        response = requests.get(
            "{}{}".format(BASE_URL, path),
            params=params,
            headers={
                "Accept": "application/json",
                "x-session-token": self.session_token,
            },
            timeout=self.timeout,
        )
        response.raise_for_status()
        data = response.json()
        if data.get("status") != "Success":
            raise RuntimeError(data.get("statusMessage", "Samco request failed"))
        return data

    def get_quote(self, symbol, exchange="NSE"):
        data = self._get("/quote/getQuote", {
            "symbolName": symbol,
            "exchange": exchange,
        })
        return data["quoteDetails"]

    def get_intraday_candles(self, symbol, from_dt, to_dt, interval="15", exchange="NSE"):
        data = self._get("/intraday/candleData", {
            "symbolName": symbol,
            "exchange": exchange,
            "fromDate": from_dt,
            "toDate": to_dt,
            "interval": interval,
        })
        return data.get("intradayCandleData", [])

    def get_daily_candles(self, symbol, from_date, to_date, exchange="NSE"):
        data = self._get("/history/candleData", {
            "symbolName": symbol,
            "exchange": exchange,
            "fromDate": from_date,
            "toDate": to_date,
        })
        return data.get("historicalCandleData", [])

    def get_index_daily_candles(self, symbol, from_date, to_date):
        data = self._get("/history/indexCandleData", {
            "indexName": symbol,
            "fromDate": from_date,
            "toDate": to_date,
        })
        return data.get("indexCandleData", [])