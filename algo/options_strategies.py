"""Option trading strategies: iron condor, naked put, naked call."""
import uuid
from datetime import datetime, timezone


def _bid(row):
    prices = [float(item.get("price", 0)) for item in row.get("bestBids") or []]
    prices = [price for price in prices if price > 0]
    return max(prices) if prices else 0.0


def _ask(row):
    prices = [float(item.get("price", 0)) for item in row.get("bestAsks") or []]
    prices = [price for price in prices if price > 0]
    return min(prices) if prices else 0.0


def _liquid(row, max_spread_pct):
    bid = _bid(row)
    ask = _ask(row)
    if bid <= 0 or ask <= 0:
        return False
    midpoint = (bid + ask) / 2.0
    return (ask - bid) / midpoint * 100.0 <= max_spread_pct


class NakedPutStrategy:
    """Sell a naked put when RSI is oversold (RSI < 25) and market is bullish.
    Entry: 1 DTE below ATM, single short put.
    Exit: 50% credit, hard exit at 5 DTE.
    """

    def __init__(self, config):
        self.config = config

    def build_position(self, account, spot, today, rsi, chain, lot_size):
        """Build a naked put position."""
        if rsi > self.config.rsi_oversold_threshold:
            return None, "rsi_not_oversold"

        expiries = sorted({row.get("expiryDate") for row in chain if row.get("expiryDate")})
        put_expiry = None
        for exp in expiries:
            try:
                exp_date = datetime.strptime(exp, "%Y-%m-%d").date()
                if (exp_date - today).days >= 7:
                    put_expiry = exp
                    break
            except ValueError:
                continue

        if not put_expiry:
            return None, "no_suitable_expiry_for_naked_put"

        puts = [row for row in chain if row.get("optionType") == "PE" and row.get("expiryDate") == put_expiry]
        if not puts:
            return None, "no_puts_for_expiry"

        # Find ATM or slightly OTM put
        strikes = sorted({float(row["strikePrice"]) for row in puts})
        nearest = min(range(len(strikes)), key=lambda i: abs(strikes[i] - spot))
        atm_strike = strikes[nearest]

        short_put = None
        for row in puts:
            if float(row["strikePrice"]) == atm_strike and _liquid(row, self.config.max_leg_spread_pct):
                short_put = row
                break

        if not short_put:
            return None, "no_liquid_atm_put"

        price = _bid(short_put)
        if price <= 0:
            price = float(short_put.get("lastTradedPrice", 0))
        if price <= 0:
            return None, "no_put_price"

        credit = price
        max_loss = (atm_strike - credit) * lot_size

        max_position_value = (
            float(account.get("starting_capital", self.config.capital))
            * self.config.max_position_pct / 100.0
        )
        if max_loss > max_position_value or max_loss > float(account["cash"]):
            return None, "max_loss_exceeds_cap_or_cash"

        return {
            "strategy_type": "naked_put",
            "expiry": put_expiry,
            "legs": [{
                "tradingSymbol": short_put["tradingSymbol"],
                "optionType": "PE",
                "strikePrice": float(short_put["strikePrice"]),
                "side": "SELL",
                "entry_price": price * (1 - self.config.slippage_bps / 10000.0),
                "quantity": lot_size,
            }],
            "credit": credit,
            "credit_total": credit * lot_size,
            "max_loss": max_loss,
            "lot_size": lot_size,
            "quantity": lot_size,
        }, None


class NakedCallStrategy:
    """Sell a naked call when RSI is overbought (RSI > 75) and market is bearish.
    Entry: 1 DTE above ATM, single short call.
    Exit: 50% credit, hard exit at 5 DTE.
    """

    def __init__(self, config):
        self.config = config

    def build_position(self, account, spot, today, rsi, chain, lot_size):
        """Build a naked call position."""
        if rsi < self.config.rsi_overbought_threshold:
            return None, "rsi_not_overbought"

        expiries = sorted({row.get("expiryDate") for row in chain if row.get("expiryDate")})
        call_expiry = None
        for exp in expiries:
            try:
                exp_date = datetime.strptime(exp, "%Y-%m-%d").date()
                if (exp_date - today).days >= 7:
                    call_expiry = exp
                    break
            except ValueError:
                continue

        if not call_expiry:
            return None, "no_suitable_expiry_for_naked_call"

        calls = [row for row in chain if row.get("optionType") == "CE" and row.get("expiryDate") == call_expiry]
        if not calls:
            return None, "no_calls_for_expiry"

        # Find ATM or slightly OTM call
        strikes = sorted({float(row["strikePrice"]) for row in calls})
        nearest = min(range(len(strikes)), key=lambda i: abs(strikes[i] - spot))
        atm_strike = strikes[nearest]

        short_call = None
        for row in calls:
            if float(row["strikePrice"]) == atm_strike and _liquid(row, self.config.max_leg_spread_pct):
                short_call = row
                break

        if not short_call:
            return None, "no_liquid_atm_call"

        price = _bid(short_call)
        if price <= 0:
            price = float(short_call.get("lastTradedPrice", 0))
        if price <= 0:
            return None, "no_call_price"

        credit = price
        # For naked short call, max loss is theoretically unlimited, so we use strike difference
        max_loss_per_unit = atm_strike * 0.1  # Approximate: 10% move as max loss scenario
        max_loss = max_loss_per_unit * lot_size

        max_position_value = (
            float(account.get("starting_capital", self.config.capital))
            * self.config.max_position_pct / 100.0
        )
        if max_loss > max_position_value or max_loss > float(account["cash"]):
            return None, "max_loss_exceeds_cap_or_cash"

        return {
            "strategy_type": "naked_call",
            "expiry": call_expiry,
            "legs": [{
                "tradingSymbol": short_call["tradingSymbol"],
                "optionType": "CE",
                "strikePrice": float(short_call["strikePrice"]),
                "side": "SELL",
                "entry_price": price * (1 - self.config.slippage_bps / 10000.0),
                "quantity": lot_size,
            }],
            "credit": credit,
            "credit_total": credit * lot_size,
            "max_loss": max_loss,
            "lot_size": lot_size,
            "quantity": lot_size,
        }, None


class IronCondorStrategy:
    """Sell iron condor when market is neutral (at range midpoint).
    2% OTM shorts, defined-risk wings.
    """

    def __init__(self, config):
        self.config = config

    def _select_short(self, rows, target, search_width=4):
        strikes = sorted({float(row["strikePrice"]) for row in rows})
        if not strikes:
            return None
        nearest = min(range(len(strikes)), key=lambda i: abs(strikes[i] - target))
        for offset in range(0, search_width):
            for index in (nearest - offset, nearest + offset):
                if 0 <= index < len(strikes):
                    row = next(
                        row for row in rows
                        if float(row["strikePrice"]) == strikes[index]
                    )
                    if _liquid(row, self.config.max_leg_spread_pct):
                        return row
        return None

    def _select_wing(self, rows, short_strike, direction):
        strikes = sorted({float(row["strikePrice"]) for row in rows})
        if short_strike not in strikes:
            return None
        index = strikes.index(short_strike)
        for step in range(1, self.config.wing_width_strikes + self.config.max_wing_search_strikes):
            wing_index = index + step * direction
            if not (0 <= wing_index < len(strikes)):
                continue
            row = next(
                row for row in rows
                if float(row["strikePrice"]) == strikes[wing_index]
            )
            if _liquid(row, self.config.max_leg_spread_pct):
                return row
        return None

    def build_position(self, account, spot, today, range_min, range_max, chain, lot_size):
        """Build iron condor at range midpoint."""
        range_mid = (range_min + range_max) / 2.0

        # Find expiry with 22+ DTE
        expiries = sorted({row.get("expiryDate") for row in chain if row.get("expiryDate")})
        expiry = None
        for exp in expiries:
            try:
                exp_date = datetime.strptime(exp, "%Y-%m-%d").date()
                if (exp_date - today).days >= self.config.min_entry_dte:
                    expiry = exp
                    break
            except ValueError:
                continue

        if not expiry:
            return None, "no_expiry_with_sufficient_dte"

        chain_filtered = [row for row in chain if row.get("expiryDate") == expiry]
        calls = [row for row in chain_filtered if row.get("optionType") == "CE"]
        puts = [row for row in chain_filtered if row.get("optionType") == "PE"]

        short_call = self._select_short(calls, range_mid * (1 + self.config.short_strike_pct / 100.0))
        if not short_call:
            return None, f"no_liquid_call_strike_near_{range_mid * 1.02:.0f}"

        short_put = self._select_short(puts, range_mid * (1 - self.config.short_strike_pct / 100.0))
        if not short_put:
            return None, f"no_liquid_put_strike_near_{range_mid * 0.98:.0f}"

        long_call = self._select_wing(calls, float(short_call["strikePrice"]), 1)
        if not long_call:
            return None, f"no_liquid_call_wing_above_{float(short_call['strikePrice']):.0f}"

        long_put = self._select_wing(puts, float(short_put["strikePrice"]), -1)
        if not long_put:
            return None, f"no_liquid_put_wing_below_{float(short_put['strikePrice']):.0f}"

        # Calculate credit
        short_call_price = _bid(short_call)
        if short_call_price <= 0:
            short_call_price = float(short_call.get("lastTradedPrice", 0))
        long_call_price = _ask(long_call)
        if long_call_price <= 0:
            long_call_price = float(long_call.get("lastTradedPrice", 0))
        short_put_price = _bid(short_put)
        if short_put_price <= 0:
            short_put_price = float(short_put.get("lastTradedPrice", 0))
        long_put_price = _ask(long_put)
        if long_put_price <= 0:
            long_put_price = float(long_put.get("lastTradedPrice", 0))

        credit = (short_call_price - long_call_price + short_put_price - long_put_price)
        if credit <= 0:
            return None, "no_net_credit"

        call_width = float(long_call["strikePrice"]) - float(short_call["strikePrice"])
        put_width = float(short_put["strikePrice"]) - float(long_put["strikePrice"])
        max_loss_per_unit = max(call_width, put_width) - credit
        if max_loss_per_unit <= 0:
            return None, "invalid_risk_calculation"

        max_loss_total = max_loss_per_unit * lot_size
        max_position_value = (
            float(account.get("starting_capital", self.config.capital))
            * self.config.max_position_pct / 100.0
        )
        if max_loss_total > max_position_value or max_loss_total > float(account["cash"]):
            return None, "max_loss_exceeds_cap_or_cash"

        return {
            "strategy_type": "iron_condor",
            "expiry": expiry,
            "legs": [
                {
                    "tradingSymbol": short_call["tradingSymbol"],
                    "optionType": "CE",
                    "strikePrice": float(short_call["strikePrice"]),
                    "side": "SELL",
                    "entry_price": short_call_price * (1 - self.config.slippage_bps / 10000.0),
                    "quantity": lot_size,
                },
                {
                    "tradingSymbol": long_call["tradingSymbol"],
                    "optionType": "CE",
                    "strikePrice": float(long_call["strikePrice"]),
                    "side": "BUY",
                    "entry_price": long_call_price * (1 + self.config.slippage_bps / 10000.0),
                    "quantity": lot_size,
                },
                {
                    "tradingSymbol": short_put["tradingSymbol"],
                    "optionType": "PE",
                    "strikePrice": float(short_put["strikePrice"]),
                    "side": "SELL",
                    "entry_price": short_put_price * (1 - self.config.slippage_bps / 10000.0),
                    "quantity": lot_size,
                },
                {
                    "tradingSymbol": long_put["tradingSymbol"],
                    "optionType": "PE",
                    "strikePrice": float(long_put["strikePrice"]),
                    "side": "BUY",
                    "entry_price": long_put_price * (1 + self.config.slippage_bps / 10000.0),
                    "quantity": lot_size,
                },
            ],
            "credit": credit,
            "credit_total": credit * lot_size,
            "max_loss": max_loss_total,
            "lot_size": lot_size,
            "quantity": lot_size,
        }, None
