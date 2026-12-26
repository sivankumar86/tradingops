import json
import os

import requests


class samcoAPI:
    BASE_URL = "https://tradeapi.samco.in"

    def __init__(self, api_key=None, api_secret=None):
        self.api_key = api_key or os.environ.get("SAMCO_API_KEY")
        self.api_secret = api_secret or os.environ.get("SAMCO_API_SECRET")

    @staticmethod
    def _headers(session_token=None):
        headers = {
            'Content-Type': 'application/json',
            'Accept': 'application/json'
        }
        if session_token:
            headers['x-session-token'] = session_token
        return headers

    def login(self):
        """Generate a session token (valid until 08:00 IST next day)."""
        if not self.api_key or not self.api_secret:
            raise ValueError(
                "SAMCO_API_KEY and SAMCO_API_SECRET must be set. "
                "Create an app at https://tradeapi.samco.in/app/login"
            )
        requestBody = {
            "apiKey": self.api_key,
            "apiSecret": self.api_secret
        }
        r = requests.post(f'{self.BASE_URL}/session/token',
                          data=json.dumps(requestBody),
                          headers=self._headers(), timeout=60)
        r.raise_for_status()
        return r.json()

    def getIndexHistory(self, session_token, symbol, fromdate, todate=None):
        params = {
            'indexName': symbol,
            'fromDate': fromdate
        }
        if todate:
            params['toDate'] = todate
        r = requests.get(f'{self.BASE_URL}/history/indexCandleData',
                         params=params,
                         headers=self._headers(session_token), timeout=60)
        r.raise_for_status()
        return r.json()

    def getQuote(self, session_token, symbol):
        r = requests.get(f'{self.BASE_URL}/quote/getQuote',
                         params={
                             'symbolName': symbol, "exchange": "NFO"
                         },
                         headers=self._headers(session_token), timeout=60)
        r.raise_for_status()
        return r.json()

    def placeOrder(self, session_token, requestBody):
        r = requests.post(f'{self.BASE_URL}/order/placeOrder',
                          data=json.dumps(requestBody),
                          headers=self._headers(session_token), timeout=60)
        r.raise_for_status()
        return r.json()