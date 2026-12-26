import math
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from strategy import position_size
from quote_utils import bid_from_quote, ask_from_quote, safe_float


# Use shared utilities
_bid = bid_from_quote
_ask = ask_from_quote


def _tick(quote):
    return float(quote.get("tickSize") or 0.05)


def _round_tick(price, tick):
    if tick <= 0:
        tick = 0.05
    return round(price / tick) * tick


@dataclass
class PaperConfig:
    capital: float = 50000.0
    universe: tuple = ("NIFTYBEES", "BANKBEES")
    risk_per_trade_pct: float = 1.0
    max_position_value: float = 2500.0
    max_open_positions: int = 5
    daily_loss_limit_pct: float = 5.0
    max_total_loss_pct: float = 5.0
    slippage_bps: float = 5.0
    adjust_bps: float = 10.0
    max_adjustments: int = 3
    order_timeout_runs: int = 3
    atr_multiplier: float = 1.5
    take_profit_pct: float = 45.0
    lookback_days: int = 180
    strategy_name: str = "daily_indicator"
    use_previous_close_filter: bool = True
    signal_map: dict = field(default_factory=lambda: {
        "NIFTY 50": "NIFTYBEES",
        "NIFTY BANK": "BANKBEES",
    })


class PaperBroker:
    """Simulated order handling. It never calls a broker order endpoint."""

    def __init__(self, state, config):
        self.state = state
        self.config = config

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

    def _equity(self, account, positions, quotes):
        equity = safe_float(account.get("cash"), min_val=0.0)
        equity += safe_float(account.get("options_reserved", 0), min_val=0.0)
        equity -= safe_float(account.get("options_liability", 0), min_val=0.0)
        for symbol, position in positions.items():
            quote = quotes.get(symbol)
            price = _bid(quote) if quote else safe_float(position.get("avg_price"), min_val=0.0)
            if price > 0:
                equity += int(position.get("quantity", 0)) * price
        return equity

    def _fill_buy(self, order, price, account, positions, events):
        price = safe_float(price, min_val=0.001)
        if price <= 0:
            self.state.delete_order(order["order_id"])
            events.append({
                "type": "order_cancelled",
                "symbol": order["symbol"],
                "reason": "invalid_price",
            })
            return False

        quantity = min(
            int(order.get("quantity", 0)),
            int(math.floor(safe_float(account.get("cash"), min_val=0.0) / price)),
        )
        if quantity < 1:
            self.state.delete_order(order["order_id"])
            events.append({
                "type": "order_cancelled",
                "symbol": order["symbol"],
                "reason": "insufficient_cash",
            })
            return False

        account["cash"] = safe_float(account.get("cash"), min_val=0.0) - quantity * price
        position = {
            "symbol": order["symbol"],
            "strategy": order.get("strategy", self.config.strategy_name),
            "quantity": quantity,
            "avg_price": price,
            "entry_time": datetime.now(timezone.utc).isoformat(),
            "stop_distance": float(order["stop_distance"]),
            "stop_price": price - float(order["stop_distance"]),
            "highest_price": price,
            "atr": float(order.get("atr", 0)),
        }
        positions[order["symbol"]] = position
        self.state.save_position(order["symbol"], position)
        self.state.delete_order(order["order_id"])
        events.append({
            "type": "fill_buy",
            "symbol": order["symbol"],
            "quantity": quantity,
            "price": round(price, 2),
        })
        return True

    def _close_position(self, symbol, position, price, reason, account, positions, events):
        price = safe_float(price, min_val=0.001)
        quantity = int(position.get("quantity", 0))
        if quantity < 1 or price <= 0:
            return
        account["cash"] = safe_float(account.get("cash"), min_val=0.0) + quantity * price
        entry_price = safe_float(position.get("avg_price"), min_val=0.001)
        pnl = (price - entry_price) * quantity
        account["realized_pnl"] = safe_float(account.get("realized_pnl", 0)) + pnl
        account["last_trade_pnl"] = pnl
        account["last_trade_result"] = "PROFIT" if pnl >= 0 else "LOSS"
        strategy = position.get("strategy", self.config.strategy_name)
        strategy_pnl = account.get("strategy_realized_pnl", {})
        strategy_pnl[strategy] = float(strategy_pnl.get(strategy, 0)) + pnl
        account["strategy_realized_pnl"] = strategy_pnl
        now = datetime.now(timezone.utc).isoformat()
        self.state.add_trade({
            "timestamp": now,
            "symbol": symbol,
            "strategy": position.get("strategy", self.config.strategy_name),
            "quantity": quantity,
            "entry_price": float(position["avg_price"]),
            "exit_price": price,
            "pnl": pnl,
            "profit_or_loss": pnl,
            "result": "PROFIT" if pnl >= 0 else "LOSS",
            "realized_pnl_after": account["realized_pnl"],
            "reason": reason,
            "entry_time": position.get("entry_time"),
            "exit_time": now,
        })
        self.state.delete_position(symbol)
        positions.pop(symbol, None)
        events.append({
            "type": "fill_sell",
            "symbol": symbol,
            "quantity": quantity,
            "price": round(price, 2),
            "pnl": round(pnl, 2),
            "reason": reason,
        })

    def _process_order(self, order, account, positions, quotes, events):
        symbol = order["symbol"]
        quote = quotes.get(symbol)
        if not quote:
            return
        bid = _bid(quote)
        ask = _ask(quote)
        if bid <= 0 or ask <= 0:
            return

        order["runs_open"] = int(order.get("runs_open", 0)) + 1
        slippage = self.config.slippage_bps / 10000.0

        if order["side"] == "BUY":
            if ask <= float(order["limit_price"]):
                self._fill_buy(order, ask * (1 + slippage), account, positions, events)
                return
            if int(order.get("adjustments", 0)) < self.config.max_adjustments:
                new_limit = min(
                    ask,
                    float(order["limit_price"]) * (1 + self.config.adjust_bps / 10000.0),
                )
                new_limit = _round_tick(new_limit, _tick(quote))
                if new_limit >= ask:
                    self._fill_buy(order, ask * (1 + slippage), account, positions, events)
                    return
                order["limit_price"] = new_limit
                order["adjustments"] = int(order.get("adjustments", 0)) + 1
                self.state.save_order(order)
                events.append({
                    "type": "order_adjusted",
                    "symbol": symbol,
                    "limit_price": round(new_limit, 2),
                })
                return
            if order["runs_open"] >= self.config.order_timeout_runs:
                self.state.delete_order(order["order_id"])
                events.append({
                    "type": "order_cancelled",
                    "symbol": symbol,
                    "reason": "timeout",
                })
                return
            self.state.save_order(order)
            return

        # SELL orders are only used if a pending exit was created.
        if symbol not in positions:
            self.state.delete_order(order["order_id"])
            return
        position = positions[symbol]
        if bid >= float(order["limit_price"]):
            self._close_position(symbol, position, bid * (1 - slippage),
                                 "limit_exit", account, positions, events)
            self.state.delete_order(order["order_id"])
            return
        if int(order.get("adjustments", 0)) < self.config.max_adjustments:
            new_limit = max(
                bid,
                float(order["limit_price"]) * (1 - self.config.adjust_bps / 10000.0),
            )
            new_limit = _round_tick(new_limit, _tick(quote))
            if new_limit <= bid:
                self._close_position(symbol, position, bid * (1 - slippage),
                                     "adjusted_exit", account, positions, events)
                self.state.delete_order(order["order_id"])
                return
            order["limit_price"] = new_limit
            order["adjustments"] = int(order.get("adjustments", 0)) + 1
            self.state.save_order(order)
            events.append({
                "type": "exit_adjusted",
                "symbol": symbol,
                "limit_price": round(new_limit, 2),
            })
            return

        self._close_position(symbol, position, bid * (1 - slippage),
                             "timeout_market_exit", account, positions, events)
        self.state.delete_order(order["order_id"])

    def run(self, quotes, signals, evaluate_signals=True):
        account = self._load_account()
        positions = self.state.get_positions()
        orders = self.state.get_orders()
        events = []
        slippage = self.config.slippage_bps / 10000.0
        closed_this_run = set()

        equity_before = self._equity(account, positions, quotes)
        today = datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()
        if account.get("day") != today:
            account["day"] = today
            account["day_start_equity"] = equity_before
        day_start = float(account.get("day_start_equity", equity_before))

        if evaluate_signals:
            for order in list(orders.values()):
                self._process_order(order, account, positions, quotes, events)

            for symbol, position in list(positions.items()):
                if symbol in closed_this_run:
                    continue
                quote = quotes.get(symbol)
                if not quote:
                    continue
                bid = _bid(quote)
                if bid <= 0:
                    continue
                signal = signals.get(symbol) or {}
                atr = float(signal.get("atr") or position.get("atr") or 0)
                highest = max(float(position.get("highest_price", position["avg_price"])), bid)
                position["highest_price"] = highest
                stop_distance = float(position.get("stop_distance", 0))
                if atr > 0:
                    stop_distance = max(stop_distance, atr * self.config.atr_multiplier)
                position["stop_distance"] = stop_distance
                # Trailing stop: recalculate, don't use max() which prevents tightening
                position["stop_price"] = highest - stop_distance

                if self.config.take_profit_pct > 0:
                    target_price = float(position["avg_price"]) * (
                        1 + self.config.take_profit_pct / 100.0
                    )
                    if bid >= target_price:
                        self._close_position(symbol, position, bid * (1 - slippage),
                                             "profit_target", account, positions, events)
                        closed_this_run.add(symbol)
                        continue
                if bid <= float(position["stop_price"]):
                    self._close_position(symbol, position, bid * (1 - slippage),
                                         "stop", account, positions, events)
                    closed_this_run.add(symbol)
                    continue
                if signal.get("exit"):
                    self._close_position(symbol, position, bid * (1 - slippage),
                                         "signal", account, positions, events)
                    closed_this_run.add(symbol)
                    continue
                self.state.save_position(symbol, position)

            equity_now = self._equity(account, positions, quotes)
            day_pnl = equity_now - day_start
            starting_capital = float(account.get("starting_capital", self.config.capital))
            loss_limit = starting_capital * self.config.daily_loss_limit_pct / 100.0
            total_loss_limit = starting_capital * self.config.max_total_loss_pct / 100.0
            total_pnl = equity_now - starting_capital
            entries_allowed = day_pnl > -loss_limit and total_pnl > -total_loss_limit
            open_orders = self.state.get_orders()

            if entries_allowed:
                for symbol in self.config.universe:
                    if len(positions) >= self.config.max_open_positions:
                        break
                    if symbol in positions:
                        continue
                    if any(order["symbol"] == symbol for order in open_orders.values()):
                        continue
                    signal = signals.get(symbol)
                    quote = quotes.get(symbol)
                    if not signal or not quote or not signal.get("entry"):
                        continue
                    ask = _ask(quote)
                    if ask <= 0:
                        continue

                    quantity, stop_distance = position_size(
                        equity_now,
                        ask,
                        float(signal.get("atr", 0)),
                        self.config.risk_per_trade_pct,
                        self.config.max_position_value,
                        self.config.atr_multiplier,
                    )
                    quantity = min(
                        quantity,
                        int(math.floor(float(account["cash"]) / ask)),
                    )
                    if quantity < 1:
                        continue

                    limit_price = _round_tick(min(float(signal["close"]), ask),
                                              _tick(quote))
                    order = {
                        "order_id": uuid.uuid4().hex,
                        "symbol": symbol,
                        "strategy": self.config.strategy_name,
                        "side": "BUY",
                        "quantity": quantity,
                        "limit_price": limit_price,
                        "stop_distance": stop_distance,
                        "atr": float(signal.get("atr", 0)),
                        "adjustments": 0,
                        "runs_open": 0,
                        "created_at": datetime.now(timezone.utc).isoformat(),
                    }
                    if ask <= limit_price:
                        self._fill_buy(order, ask * (1 + slippage),
                                       account, positions, events)
                    else:
                        self.state.save_order(order)
                        events.append({
                            "type": "order_placed",
                            "symbol": symbol,
                            "quantity": quantity,
                            "limit_price": round(limit_price, 2),
                        })
            else:
                reason = "daily_loss_limit" if day_pnl <= -loss_limit else "total_loss_limit"
                events.append({
                    "type": "entries_blocked",
                    "reason": reason,
                    "day_pnl": round(day_pnl, 2),
                    "total_pnl": round(total_pnl, 2),
                })
            account["last_signal_date"] = today
        else:
            events.append({
                "type": "pnl_update",
                "reason": "daily signals already evaluated",
            })

        equity_after = self._equity(account, positions, quotes)
        account["day"] = today
        account["day_start_equity"] = day_start
        account["last_equity"] = equity_after
        account["last_run"] = datetime.now(timezone.utc).isoformat()
        self.state.save_account(account)
        self.state.add_equity_snapshot({
            "timestamp": account["last_run"],
            "equity": equity_after,
            "cash": float(account["cash"]),
            "day_pnl": equity_after - day_start,
        })

        return {
            "mode": "PAPER",
            "timestamp": account["last_run"],
            "equity": round(equity_after, 2),
            "cash": round(float(account["cash"]), 2),
            "day_pnl": round(equity_after - day_start, 2),
            "realized_pnl": round(float(account.get("realized_pnl", 0)), 2),
            "positions": list(positions.values()),
            "pending_orders": list(self.state.get_orders().values()),
            "signals_evaluated": evaluate_signals,
            "events": events,
        }