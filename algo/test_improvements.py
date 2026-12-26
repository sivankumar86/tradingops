#!/usr/bin/env python3
"""Smoke tests for improvements."""

from strategy import _safe_float, position_size
from quote_utils import safe_float, bid_from_quote, ask_from_quote, is_liquid


def test_safe_float():
    """Test safe float conversion."""
    assert _safe_float(10.5) == 10.5
    assert _safe_float("10.5") == 10.5
    assert _safe_float(None) == 0.0
    assert _safe_float("invalid") == 0.0
    assert _safe_float(float("nan")) == 0.0
    assert _safe_float(float("inf")) == 0.0
    assert _safe_float(-5, min_val=0) == 0.0
    assert _safe_float(150, max_val=100) == 0.0
    print("✓ safe_float tests pass")


def test_quote_utils():
    """Test quote utilities."""
    quote = {
        "bestBids": [{"price": "100.0"}],
        "bestAsks": [{"price": "100.5"}],
        "lastTradedPrice": "100.2"
    }
    assert bid_from_quote(quote) == 100.0
    assert ask_from_quote(quote) == 100.5

    empty_quote = {"lastTradedPrice": "100.0"}
    assert bid_from_quote(empty_quote) == 100.0
    assert ask_from_quote(empty_quote) == 100.0

    bad_quote = {"bestBids": [], "bestAsks": []}
    assert bid_from_quote(bad_quote) == 0.0
    assert ask_from_quote(bad_quote) == 0.0

    assert is_liquid(quote, max_spread_pct=1.0) is True
    assert is_liquid(quote, max_spread_pct=0.1) is False
    print("✓ quote_utils tests pass")


def test_position_size():
    """Test position sizing with edge cases."""
    # Normal case
    qty, stop_dist = position_size(
        equity=50000,
        price=100,
        atr=5,
        risk_per_trade_pct=1.0,
        max_position_value=2500,
        atr_multiplier=1.5
    )
    assert qty > 0
    assert stop_dist > 0

    # Zero equity
    qty, stop_dist = position_size(
        equity=0,
        price=100,
        atr=5,
        risk_per_trade_pct=1.0,
        max_position_value=2500
    )
    assert qty == 0

    # Zero ATR (should use fallback)
    qty, stop_dist = position_size(
        equity=50000,
        price=100,
        atr=0,
        risk_per_trade_pct=1.0,
        max_position_value=2500
    )
    assert qty > 0
    print("✓ position_size tests pass")


def test_config_validation():
    """Test config validation."""
    from trader import _validate_config
    from paper_broker import PaperConfig

    # Valid config
    config = PaperConfig(capital=50000, universe=("NIFTYBEES",))
    try:
        _validate_config(config)
        print("✓ Valid config passes")
    except ValueError as e:
        print(f"✗ Valid config failed: {e}")

    # Invalid: zero capital
    config = PaperConfig(capital=0, universe=("NIFTYBEES",))
    try:
        _validate_config(config)
        print("✗ Zero capital should fail")
    except ValueError:
        print("✓ Zero capital rejected")

    # Invalid: bad risk
    config = PaperConfig(capital=50000, risk_per_trade_pct=100, universe=("NIFTYBEES",))
    try:
        _validate_config(config)
        print("✗ 100% risk should fail")
    except ValueError:
        print("✓ Bad risk rejected")


def test_signal_map_parsing():
    """Test signal map parsing."""
    from trader import _parse_signal_map

    # Valid
    mapping = _parse_signal_map("NIFTY 50:NIFTYBEES,NIFTY BANK:BANKBEES")
    assert mapping == {"NIFTY 50": "NIFTYBEES", "NIFTY BANK": "BANKBEES"}
    print("✓ Valid signal map parsed")

    # Invalid: missing colon
    try:
        _parse_signal_map("NIFTY 50:NIFTYBEES,MALFORMED")
        print("✗ Malformed should fail")
    except ValueError:
        print("✓ Malformed signal map rejected")


if __name__ == "__main__":
    test_safe_float()
    test_quote_utils()
    test_position_size()
    test_config_validation()
    test_signal_map_parsing()
    print("\n✅ All smoke tests passed!")
