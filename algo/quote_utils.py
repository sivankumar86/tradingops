"""Shared utilities for quote parsing and price calculations."""
import math


def safe_float(value, default=0.0, min_val=None, max_val=None):
    """Safely convert to float with optional bounds checking."""
    try:
        f = float(value)
        if not math.isfinite(f):
            return default
        if min_val is not None and f < min_val:
            return default
        if max_val is not None and f > max_val:
            return default
        return f
    except (TypeError, ValueError):
        return default


def bid_from_quote(quote):
    """Extract best bid from quote."""
    bids = quote.get("bestBids") or []
    if bids:
        return safe_float(bids[0].get("price"), min_val=0.0)
    return safe_float(quote.get("lastTradedPrice"), min_val=0.0)


def ask_from_quote(quote):
    """Extract best ask from quote."""
    asks = quote.get("bestAsks") or []
    if asks:
        return safe_float(asks[0].get("price"), min_val=0.0)
    return safe_float(quote.get("lastTradedPrice"), min_val=0.0)


def midpoint_from_quote(quote):
    """Calculate midpoint from bid/ask."""
    bid = bid_from_quote(quote)
    ask = ask_from_quote(quote)
    if bid > 0 and ask > 0:
        return (bid + ask) / 2.0
    return bid if bid > 0 else ask


def spread_pct_from_quote(quote):
    """Calculate bid-ask spread as percentage."""
    bid = bid_from_quote(quote)
    ask = ask_from_quote(quote)
    if bid <= 0 or ask <= 0:
        return 100.0
    mid = (bid + ask) / 2.0
    if mid <= 0:
        return 100.0
    return ((ask - bid) / mid) * 100.0


def is_liquid(quote, max_spread_pct=20.0):
    """Check if quote has acceptable liquidity."""
    spread = spread_pct_from_quote(quote)
    return spread <= max_spread_pct and spread_pct_from_quote(quote) >= 0.0


def tick_round(price, tick_size=0.05):
    """Round price to nearest tick."""
    if tick_size <= 0:
        tick_size = 0.05
    return round(price / tick_size) * tick_size
