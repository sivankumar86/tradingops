import csv
import io
import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

ALPHAVANTAGE_URL = "https://www.alphavantage.co/query"
MACRO_CALENDAR_URL = "https://xoomar.com/api/markets/calendar"
FOMC_CALENDAR_URL = "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"


def us_today():
    return datetime.now(ZoneInfo("America/New_York")).date()


def _alert(symbol, event_date, description, days_until, blackout_days):
    action = "NO NEW TRADE" if days_until <= blackout_days else "EVENT WATCH"
    return {
        "symbol": symbol,
        "day": event_date.isoformat(),
        "comments": "{} in {} day(s)".format(description, days_until),
        "recommend": action,
    }


def get_earnings_alerts(symbols, api_key, lookahead_days=14, blackout_days=14,
                        today=None, timeout=60):
    """One AlphaVantage request for the full calendar, filtered to our symbols."""
    if not api_key:
        raise ValueError("ALPHAVANTAGE_API_KEY is required for the earnings calendar")
    today = today or us_today()
    end = today + timedelta(days=lookahead_days)

    response = requests.get(ALPHAVANTAGE_URL, params={
        "function": "EARNINGS_CALENDAR",
        "horizon": "3month",
        "apikey": api_key,
    }, timeout=timeout)
    response.raise_for_status()

    text = response.text
    if text.lstrip().startswith("{"):
        data = response.json()
        raise RuntimeError(data.get("Information") or data.get("Note")
                           or data.get("Error Message") or "AlphaVantage earnings error")

    alerts = []
    for row in csv.DictReader(io.StringIO(text)):
        symbol = row.get("symbol")
        if symbol not in symbols:
            continue
        try:
            event_date = datetime.strptime(row.get("reportDate", ""), "%Y-%m-%d").date()
        except ValueError:
            continue
        if not (today <= event_date <= end):
            continue
        days = (event_date - today).days
        when = row.get("timeOfTheDay") or "time not supplied"
        alerts.append(_alert(symbol, event_date, "Earnings ({})".format(when),
                             days, blackout_days))
    return alerts


def get_macro_calendar_alerts(lookahead_days=14, blackout_days=1,
                              today=None, timeout=60):
    """High-impact US macro releases from a keyless calendar feed."""
    today = today or us_today()
    end = today + timedelta(days=lookahead_days)

    response = requests.get(MACRO_CALENDAR_URL, params={
        "from": today.isoformat(),
        "to": end.isoformat(),
        "importance": "high",
    }, timeout=timeout)
    response.raise_for_status()
    data = response.json()
    rows = data.get("data", []) if isinstance(data, dict) else data

    alerts = []
    seen = set()
    for row in rows:
        try:
            event_date = datetime.fromisoformat(
                row["scheduledAt"].replace("Z", "+00:00")
            ).astimezone(ZoneInfo("America/New_York")).date()
        except (KeyError, ValueError):
            continue
        if not (today <= event_date <= end):
            continue
        name = row.get("eventName") or "US macro release"
        key = (name, event_date)
        if key in seen:
            continue
        seen.add(key)
        days = (event_date - today).days
        alerts.append(_alert("US_MACRO", event_date, name, days, blackout_days))
    return alerts


def get_fomc_alerts(lookahead_days=14, blackout_days=1, today=None, timeout=60):
    """FOMC decision dates from the Federal Reserve's official calendar."""
    today = today or us_today()
    end = today + timedelta(days=lookahead_days)

    response = requests.get(FOMC_CALENDAR_URL,
                            headers={"User-Agent": "Mozilla/5.0"}, timeout=timeout)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")

    alerts = []
    for year in sorted({today.year, end.year}):
        heading = next(
            (tag for tag in soup.find_all(["h4", "h5"])
             if "{} FOMC Meetings".format(year) in tag.get_text()),
            None,
        )
        if not heading:
            continue
        panel = heading.find_parent(class_="panel")
        if not panel:
            continue
        for row in panel.select("div.fomc-meeting"):
            match = re.match(r"^([A-Za-z]+)\s+(\d{1,2})(?:-(\d{1,2}))?",
                             row.get_text(" ", strip=True))
            if not match:
                continue
            try:
                month = datetime.strptime(match.group(1), "%B").month
                event_date = date(year, month, int(match.group(3) or match.group(2)))
            except ValueError:
                continue
            if today <= event_date <= end:
                days = (event_date - today).days
                alerts.append(_alert("US_MACRO", event_date,
                                     "FOMC rate decision", days, blackout_days))
    return alerts


def get_us_event_alerts(symbols, alphavantage_api_key,
                        lookahead_days=14, earnings_blackout_days=14,
                        macro_blackout_days=1, today=None):
    """Return (alerts, errors) without letting one provider break the others."""
    today = today or us_today()
    alerts = []
    errors = []
    sources = [
        ("earnings", lambda: get_earnings_alerts(
            symbols, alphavantage_api_key, lookahead_days,
            earnings_blackout_days, today)),
        ("macro calendar", lambda: get_macro_calendar_alerts(
            lookahead_days, macro_blackout_days, today)),
        ("FOMC", lambda: get_fomc_alerts(
            lookahead_days, macro_blackout_days, today)),
    ]
    for label, fetch in sources:
        try:
            alerts.extend(fetch())
        except Exception as exc:
            errors.append("{}: {}".format(label, exc))
    return alerts, errors