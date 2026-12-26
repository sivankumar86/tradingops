import math
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from zoneinfo import ZoneInfo


def _number(value, default=0.0):
    try:
        result = float(value)
        return result if math.isfinite(result) else default
    except (TypeError, ValueError):
        return default


def _bid(row):
    prices = [_number(item.get("price")) for item in row.get("bestBids") or []]
    prices = [price for price in prices if price > 0]
    return max(prices) if prices else 0.0


def _ask(row):
    prices = [_number(item.get("price")) for item in row.get("bestAsks") or []]
    prices = [price for price in prices if price > 0]
    return min(prices) if prices else 0.0


def _liquid(row, max_spread_pct):
    bid = _bid(row)
    ask = _ask(row)
    if bid <= 0 or ask <= 0:
        return False
    midpoint = (bid + ask) / 2.0
    return (ask - bid) / midpoint * 100.0 <= max_spread_pct


@dataclass
class OptionsConfig:
    enabled: bool = True
    underlying: str = "NIFTY"
    exchange: str = "NFO"
    min_entry_dte: int = 22
    loss_recovery_dte: int = 21
    hard_exit_dte: int = 5
    short_strike_pct: float = 2.0
    wing_width_strikes: int = 1
    max_wing_search_strikes: int = 3
    profit_target_pct: float = 25.0
    max_position_pct: float = 10.0
    slippage_bps: float = 5.0
    max_leg_spread_pct: float = 20.0
    lot_size: int = 0
    max_positions: int = 5
    capital: float = 50000.0
    daily_loss_limit_pct: float = 5.0
    max_total_loss_pct: float = 5.0
    signal_symbol: str = "NIFTY 50"
    trading_symbol: str = "NIFTYBEES"
    quote_missing_max_runs: int = 3
    strategies: tuple = ("iron_condor", "naked_put", "naked_call")
    rsi_oversold_threshold: float = 25.0
    rsi_overbought_threshold: float = 75.0
    # Risk management for naked strategies
    naked_max_loss_pct: float = 20.0  # Exit if position loses 20%
    naked_profit_target_pct: float = 50.0  # Exit if position gains 50%
    naked_hard_exit_dte: int = 3  # Force close at 3 DTE (tighter than condor)


class OptionsPaper:
    """Paper-only NIFTY iron-condor simulation. No order endpoints are called."""

    def __init__(self, client, state, config):
        self.client = client
        self.state = state
        self.config = config
        self._lot_size = config.lot_size or None

    def _load_account(self):
        account = self.state.get_account()
        if not account:
            account = {
                "cash": self.config.capital,
                "starting_capital": self.config.capital,
                "realized_pnl": 0.0,
                "day": None,
                "day_start_equity": self.config.capital,
            }
            self.state.save_account(account)
        return account

    def _get_lot_size(self):
        if self._lot_size:
            return self._lot_size
        results = self.client.search_scrip(self.config.underlying, self.config.exchange)
        for row in results:
            if row.get("instrument") == "OPTIDX" and row.get("quantityInLots"):
                self._lot_size = int(row["quantityInLots"])
                return self._lot_size
        raise RuntimeError("Could not determine option lot size")

    def _select_expiry(self, today):
        rows = self.client.get_option_chain(
            self.config.underlying,
            exchange=self.config.exchange,
        )
        expiries = sorted({row.get("expiryDate") for row in rows if row.get("expiryDate")})
        for expiry in expiries:
            try:
                expiry_date = datetime.strptime(expiry, "%Y-%m-%d").date()
            except ValueError:
                continue
            if (expiry_date - today).days >= self.config.min_entry_dte:
                return expiry
        return None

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

    def _leg(self, row, side, lot_size):
        price = _bid(row) if side == "SELL" else _ask(row)
        if price <= 0:
            return None
        slippage = self.config.slippage_bps / 10000.0
        price = price * (1 - slippage) if side == "SELL" else price * (1 + slippage)
        return {
            "tradingSymbol": row["tradingSymbol"],
            "optionType": row["optionType"],
            "strikePrice": float(row["strikePrice"]),
            "expiryDate": row["expiryDate"],
            "side": side,
            "entry_price": price,
            "quantity": lot_size,
        }

    def _build_condor(self, account, spot, today):
        expiry = self._select_expiry(today)
        if not expiry:
            return None, "no_expiry"
        chain = self.client.get_option_chain(
            self.config.underlying,
            expiry_date=expiry,
            exchange=self.config.exchange,
        )
        calls = [row for row in chain if row.get("optionType") == "CE"]
        puts = [row for row in chain if row.get("optionType") == "PE"]

        short_call = self._select_short(
            calls,
            spot * (1 + self.config.short_strike_pct / 100.0),
        )
        if not short_call:
            return None, f"no_liquid_call_strike_near_{spot:.0f}"

        short_put = self._select_short(
            puts,
            spot * (1 - self.config.short_strike_pct / 100.0),
        )
        if not short_put:
            return None, f"no_liquid_put_strike_near_{spot:.0f}"

        long_call = self._select_wing(
            calls,
            float(short_call["strikePrice"]),
            1,
        )
        if not long_call:
            return None, f"no_liquid_call_wing_above_{float(short_call['strikePrice']):.0f}"

        long_put = self._select_wing(
            puts,
            float(short_put["strikePrice"]),
            -1,
        )
        if not long_put:
            return None, f"no_liquid_put_wing_below_{float(short_put['strikePrice']):.0f}"

        lot_size = self._get_lot_size()
        legs = []
        for row, side in (
            (short_call, "SELL"),
            (long_call, "BUY"),
            (short_put, "SELL"),
            (long_put, "BUY"),
        ):
            leg = self._leg(row, side, lot_size)
            if not leg:
                return None, "bad_leg_quote"
            legs.append(leg)

        credit = sum(
            leg["entry_price"] if leg["side"] == "SELL" else -leg["entry_price"]
            for leg in legs
        )
        if credit <= 0:
            return None, "no_credit"

        call_width = float(long_call["strikePrice"]) - float(short_call["strikePrice"])
        put_width = float(short_put["strikePrice"]) - float(long_put["strikePrice"])
        max_loss_per_unit = max(call_width, put_width) - credit
        if max_loss_per_unit <= 0:
            return None, "invalid_risk"

        max_loss_total = max_loss_per_unit * lot_size
        max_position_value = (
            float(account.get("starting_capital", self.config.capital))
            * self.config.max_position_pct / 100.0
        )
        if max_loss_total > max_position_value:
            return None, "max_loss_exceeds_position_cap"
        if max_loss_total > float(account["cash"]):
            return None, "insufficient_cash"

        return {
            "expiry": expiry,
            "legs": legs,
            "credit": credit,
            "credit_total": credit * lot_size,
            "max_loss": max_loss_total,
            "lot_size": lot_size,
            "quantity": lot_size,
        }, None

    def _current_debit(self, position, chain_by_symbol):
        debit = 0.0
        for leg in position["legs"]:
            row = chain_by_symbol.get(leg["tradingSymbol"])
            if not row:
                return None
            if leg["side"] == "SELL":
                price = _ask(row)
                if price <= 0:
                    price = _number(row.get("lastTradedPrice"))
                if price <= 0:
                    return None
                debit += price * (1 + self.config.slippage_bps / 10000.0)
            else:
                price = _bid(row)
                if price <= 0:
                    price = _number(row.get("lastTradedPrice"))
                debit -= price * (1 - self.config.slippage_bps / 10000.0)
        return max(debit, 0.0)

    def _close(self, position, debit, reason, account, events):
        quantity = int(position["quantity"])
        pnl = (float(position["entry_credit"]) - debit) * quantity
        account["cash"] = float(account["cash"]) + float(position["reserved"]) - debit * quantity
        account["options_reserved"] = max(
            0.0,
            float(account.get("options_reserved", 0)) - float(position["reserved"]),
        )
        account["realized_pnl"] = float(account.get("realized_pnl", 0)) + pnl
        account["last_trade_pnl"] = pnl
        account["last_trade_result"] = "PROFIT" if pnl >= 0 else "LOSS"
        strategy_pnl = account.get("strategy_realized_pnl", {})
        strategy_pnl["iron_condor"] = float(strategy_pnl.get("iron_condor", 0)) + pnl
        account["strategy_realized_pnl"] = strategy_pnl

        now = datetime.now(timezone.utc).isoformat()
        self.state.add_trade({
            "timestamp": now,
            "symbol": position["underlying"],
            "strategy": "iron_condor",
            "expiry": position["expiry"],
            "quantity": quantity,
            "entry_price": float(position["entry_credit"]),
            "exit_price": debit,
            "pnl": pnl,
            "profit_or_loss": pnl,
            "result": "PROFIT" if pnl >= 0 else "LOSS",
            "realized_pnl_after": account["realized_pnl"],
            "reason": reason,
            "entry_time": position.get("opened_at"),
            "exit_time": now,
        })
        self.state.delete_option_position(position["position_id"])
        events.append({
            "type": "option_exit",
            "strategy": "iron_condor",
            "expiry": position["expiry"],
            "pnl": round(pnl, 2),
            "reason": reason,
        })

    def run(self, client, signals):
        account = self._load_account()
        positions = self.state.get_option_positions()
        events = []
        today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
        remaining_liability = 0.0

        # Cache chains by expiry to avoid duplicate fetches
        chains_by_expiry = {}

        for position_id, position in list(positions.items()):
            expiry = position["expiry"]
            if expiry not in chains_by_expiry:
                chain = client.get_option_chain(
                    self.config.underlying,
                    expiry_date=expiry,
                    exchange=self.config.exchange,
                )
                chains_by_expiry[expiry] = {row["tradingSymbol"]: row for row in chain}

            chain_by_symbol = chains_by_expiry[expiry]
            debit = self._current_debit(position, chain_by_symbol)
            if debit is None:
                position["quote_errors"] = position.get("quote_errors", 0) + 1
                if position["quote_errors"] >= self.config.quote_missing_max_runs:
                    self._close(position, float(position.get("current_debit", position.get("entry_credit", 0))),
                               "quote_missing_timeout", account, events)
                    self.state.delete_option_position(position_id)
                    events.append({
                        "type": "option_closed_no_quotes",
                        "position_id": position_id,
                        "reason": f"quote_missing_{position['quote_errors']}_runs",
                    })
                    continue
                events.append({
                    "type": "option_quote_missing",
                    "position_id": position_id,
                    "run": position["quote_errors"],
                })
                continue

            # Reset quote error counter on successful quote
            position["quote_errors"] = 0

            quantity = int(position["quantity"])
            pnl = (float(position["entry_credit"]) - debit) * quantity
            position["current_debit"] = debit
            position["unrealized_pnl"] = pnl
            dte = (datetime.strptime(position["expiry"], "%Y-%m-%d").date() - today).days

            # Risk management: check for stop loss (critical for naked strategies)
            strategy = position.get("strategy", "iron_condor")
            reason = None

            if strategy in ("naked_put", "naked_call"):
                # Naked strategies have tighter stop losses
                entry_credit_total = float(position.get("entry_credit_total", 0))
                loss_pct = -pnl / entry_credit_total * 100.0 if entry_credit_total > 0 else 0

                # Hard exit at 3 DTE for naked strategies (tighter than condor's 5)
                if dte <= self.config.naked_hard_exit_dte:
                    reason = f"naked_hard_exit_dte_{self.config.naked_hard_exit_dte}"
                # Stop loss: exit on X% loss (default 20%)
                elif loss_pct >= self.config.naked_max_loss_pct:
                    reason = f"naked_stop_loss_{loss_pct:.1f}pct"
                    events.append({
                        "type": "naked_stop_loss_triggered",
                        "strategy": strategy,
                        "loss_pct": round(loss_pct, 2),
                        "unrealized_pnl": round(pnl, 2),
                    })
                # Profit target: exit at X% profit (default 50%)
                elif pnl >= entry_credit_total * self.config.naked_profit_target_pct / 100.0:
                    reason = f"naked_profit_target_{self.config.naked_profit_target_pct}pct"
                # Recovery mode: below 21 DTE, close at first profit
                elif dte < self.config.loss_recovery_dte and pnl < 0:
                    position["recovery_mode"] = True
                    if pnl >= 0:
                        reason = "naked_recovery_green"
            else:
                # Iron condor (original logic)
                if dte < self.config.loss_recovery_dte and pnl < 0:
                    position["recovery_mode"] = True

                if dte <= self.config.hard_exit_dte:
                    reason = "dte_5"
                elif position.get("recovery_mode") and pnl >= 0:
                    reason = "recovery_green"
                elif pnl >= float(position["entry_credit_total"]) * self.config.profit_target_pct / 100.0:
                    reason = "profit_target"

            if reason:
                self._close(position, debit, reason, account, events)
                positions.pop(position_id, None)
            else:
                remaining_liability += debit * quantity
                self.state.save_option_position(position)

        account["options_liability"] = remaining_liability

        if not positions and account.get("last_option_entry_date") != today.isoformat():
            starting_capital = float(account.get("starting_capital", self.config.capital))
            last_equity = float(account.get("last_equity", starting_capital))
            day_start = float(account.get("day_start_equity", starting_capital))
            daily_limit = starting_capital * self.config.daily_loss_limit_pct / 100.0
            total_limit = starting_capital * self.config.max_total_loss_pct / 100.0
            entries_allowed = (
                last_equity - day_start > -daily_limit
                and last_equity - starting_capital > -total_limit
            )
            signal = signals.get(self.config.trading_symbol) or {}
            alert = signal.get("alert") or {}
            market_view = "bullish" if signal.get("bullish") else "bearish" if signal.get("bearish") else "neutral"
            if entries_allowed and alert.get("recommend") == "iron condor":
                index_quote = client.get_index_quote("NIFTY 50")
                spot = float(index_quote.get("spotPrice") or 0)
                if spot > 0:
                    condor, reason = self._build_condor(account, spot, today)
                    if condor:
                        position = self._open(condor, account, events, today, market_view)
                        positions[position["position_id"]] = position
                    else:
                        events.append({
                            "type": "option_entry_skipped",
                            "reason": reason,
                        })
            elif not entries_allowed:
                events.append({
                    "type": "option_entries_blocked",
                    "reason": "loss_limit",
                })
            else:
                events.append({"type": "no_option_entry_signal"})

        account["last_option_run"] = datetime.now(timezone.utc).isoformat()
        self.state.save_account(account)
        return {
            "positions": list(positions.values()),
            "events": events,
            "market_view": market_view if 'market_view' in locals() else "unknown",
            "reserved": float(account.get("options_reserved", 0)),
            "liability": float(account.get("options_liability", 0)),
        }

    def _open(self, condor, account, events, today, market_view):
        quantity = condor["quantity"]
        credit_total = condor["credit"] * quantity
        account["cash"] = float(account["cash"]) - condor["max_loss"] + credit_total
        account["options_reserved"] = (
            float(account.get("options_reserved", 0)) + condor["max_loss"]
        )
        position = {
            "position_id": uuid.uuid4().hex,
            "strategy": "iron_condor",
            "underlying": self.config.underlying,
            "expiry": condor["expiry"],
            "market_view": market_view,
            "lot_size": condor["lot_size"],
            "quantity": quantity,
            "entry_credit": condor["credit"],
            "entry_credit_total": credit_total,
            "max_loss": condor["max_loss"],
            "reserved": condor["max_loss"],
            "legs": condor["legs"],
            "recovery_mode": False,
            "opened_at": datetime.now(timezone.utc).isoformat(),
        }
        self.state.save_option_position(position)
        account["last_option_entry_date"] = today.isoformat()
        events.append({
            "type": "option_entry",
            "strategy": "iron_condor",
            "expiry": condor["expiry"],
            "market_view": market_view,
            "credit": round(credit_total, 2),
            "max_loss": round(condor["max_loss"], 2),
            "legs": condor["legs"],
        })
        return position