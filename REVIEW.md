# Trading Ops System Review

## Overview
Your algo trading system is well-structured for a paper-trading educational platform. It's organized into signal generation (indicators/), execution (algo/), and cloud infrastructure (cloudformation/). Good separation of concerns between technical analysis, broker simulation, and AWS deployment.

---

## Critical Issues

### 1. **Stop Loss Logic Bug in Paper Broker** ⚠️ HIGH
**File:** `algo/paper_broker.py:279-282`

```python
position["stop_price"] = max(
    float(position.get("stop_price", 0)),
    highest - stop_distance,
)
```

**Problem:** The trailing stop never moves down—`max()` only allows increases. If ATR shrinks or the market pulls back, the stop remains at the highest peak.

**Impact:** Stops may be too tight on consolidations or too loose if volatility compresses.

**Fix:**
```python
# Trailing stop should move with ATR, but allow it to tighten
position["stop_price"] = highest - stop_distance
```

---

### 2. **Options Position Tracking Missing Critical Check** ⚠️ HIGH
**File:** `algo/options_paper.py:299-389`

The options `run()` method never checks if a position exists before updating it. If `_current_debit()` returns `None` (bad quotes), the position stays in state but never gets evaluated for exit conditions on subsequent runs.

**Impact:** Positions can get stuck and never close, inflating liability.

**Fix:** Add explicit cleanup for stale positions:
```python
# After line 318
if debit is None:
    # Mark for cleanup if quote missing for N consecutive runs
    position['quote_errors'] = position.get('quote_errors', 0) + 1
    if position['quote_errors'] > 2:
        self._close(position, float(position.get('current_debit', position['entry_credit'])), 
                   "quote_missing_timeout", account, events)
        positions.pop(position_id, None)
    continue
```

---

### 3. **Float Conversion Silent Failures** ⚠️ MEDIUM
**File:** `algo/strategy.py:35-42`, `algo/paper_broker.py:84-85`

```python
# strategy.py - doesn't validate signal_close
signal_close = float(row["close"])

# paper_broker.py - equity calculation can include stale avg_price
equity += int(position["quantity"]) * price
```

If a quote is malformed (NaN, None, negative), these conversions either crash or produce wrong numbers.

**Fix:**
```python
def _safe_float(value, default=0.0, min_val=None):
    try:
        f = float(value)
        if math.isfinite(f) and (min_val is None or f >= min_val):
            return f
    except (ValueError, TypeError):
        pass
    return default

# Usage
signal_close = _safe_float(row["close"], min_val=0.0)
equity += int(position["quantity"]) * _safe_float(price, min_val=0.0)
```

---

### 4. **Race Condition: Multiple Exits on Same Position** ⚠️ MEDIUM
**File:** `algo/paper_broker.py:260-299`

Order processing happens before signal exits. If a position hits stop loss AND receives an exit signal in the same run:

```
1. _process_order() closes position (removes from dict)
2. signal loop tries to close same position → KeyError/silent skip
3. Duplicate P&L recorded or missed event
```

**Impact:** Exit events/reasons can be lost or inconsistent in reporting.

**Fix:**
```python
# Line 264: Create a "closed_this_run" set
closed_this_run = set()

# In _process_order callback:
closed_this_run.add(symbol)

# Line 296-299: Check before signal exit
if symbol not in closed_this_run and signal.get("exit"):
    self._close_position(...)
    closed_this_run.add(symbol)
```

---

## High Priority Issues

### 5. **Account Reset Not Atomic** ⚠️ MEDIUM
**File:** `algo/paper_broker.py:65-76`

New accounts initialize without a lock. Between checking `if not account:` and `save_account()`, two concurrent Lambda invocations could both create accounts, overwriting capital.

**Fix:**
```python
def _load_account(self):
    account = self.state.get_account()
    if not account:
        account = { ... }
        # Use conditional write if DynamoDB supports it
        try:
            self.state.save_account_if_new(account)  # Conditional put
        except DynamoDB.ConditionalCheckFailedException:
            account = self.state.get_account()  # Retry read
    return account
```

---

### 6. **Missing Validation on Environment Config** ⚠️ MEDIUM
**File:** `algo/trader.py:28-62`

Config values come from environment with no bounds checking:

```python
position_pct = float(os.environ.get("POSITION_PCT_OF_CAPITAL", "5.0"))
max_position_pct = float(os.environ.get("MAX_POSITION_PCT_OF_CAPITAL", "10.0"))
position_pct = max(0.0, min(position_pct, max_position_pct))  # Only clamps here
```

If someone sets `PAPER_CAPITAL="-100"` or `RISK_PER_TRADE_PCT="1000"`, the system initializes without error.

**Fix:**
```python
def _validate_config(config):
    errors = []
    if config.capital <= 0:
        errors.append("PAPER_CAPITAL must be > 0")
    if not (0 < config.risk_per_trade_pct <= 50):
        errors.append("RISK_PER_TRADE_PCT must be 0-50%")
    if config.max_open_positions < 1:
        errors.append("MAX_OPEN_POSITIONS must be >= 1")
    if errors:
        raise ValueError("Invalid config: " + "; ".join(errors))
```

---

### 7. **Options Iron Condor Strike Selection Can Fail Silently** ⚠️ MEDIUM
**File:** `algo/options_paper.py:107-138`

`_select_short()` and `_select_wing()` return `None` without logging which leg failed. If short call is found but short put isn't, the error message is generic "no_liquid_short_strikes".

**Impact:** Harder to debug why entries are blocked.

**Fix:**
```python
def _build_condor(self, account, spot, today):
    # ... 
    short_call = self._select_short(calls, spot * (1 + self.config.short_strike_pct / 100.0))
    if not short_call:
        return None, f"no_liquid_call_strike_near_{spot:.0f}"
    
    short_put = self._select_short(puts, spot * (1 - self.config.short_strike_pct / 100.0))
    if not short_put:
        return None, f"no_liquid_put_strike_near_{spot:.0f}"
    # ... etc
```

---

## Medium Priority Issues

### 8. **Rounding Error Accumulation in P&L**
**File:** `algo/paper_broker.py:161, 289-290`

Prices are rounded to 2 decimals for display, but internal calculations use full precision. Over hundreds of trades, cumulative rounding differences can appear.

**Current:** ✓ Actually handled well—you round for display only, not for P&L calc. No issue here.

---

### 9. **Options Leg Liquidity Filter Too Broad** 
**File:** `algo/options_paper.py:128`

```python
for step in range(1, self.config.wing_width_strikes + 3):  # +3 is magic number
```

Why `+3`? Should be a config parameter or documented. If a wing can't be found within configured width, it searches 3 extra strikes anyway.

**Fix:**
```python
# Add to OptionsConfig
max_wing_search_strikes: int = 3  # Additional strikes to search beyond wing_width

# Then use:
for step in range(1, self.config.wing_width_strikes + self.config.max_wing_search_strikes):
```

---

### 10. **Signal Map Parsing Fragile**
**File:** `algo/trader.py:15-25`

```python
for pair in raw.split(","):
    if ":" not in pair:
        continue  # Silently skips malformed entries
```

If `SIGNAL_MAP="NIFTY 50:NIFTYBEES,MALFORMED,NIFTY BANK:BANKBEES"`, the malformed entry is silently dropped. User may think it's being processed.

**Fix:**
```python
def _parse_signal_map(raw):
    mapping = {}
    for i, pair in enumerate(raw.split(",")):
        pair = pair.strip()
        if not pair:
            continue
        if ":" not in pair:
            raise ValueError(f"Signal map entry {i}: '{pair}' missing ':' separator")
        # ... rest of parsing
    return mapping
```

---

### 11. **Missing Trade Entry Time for Iron Condor**
**File:** `algo/options_paper.py:273-289`

Iron condor trades record `entry_time`, but ETF trades in `paper_broker.py:139-153` also record it. The two should use consistent timestamps (both should use the actual entry time, not the signal date).

**Current:** Iron condor uses `datetime.now(timezone.utc).isoformat()` (correct—actual fill time).
ETF uses same. ✓ No issue.

---

### 12. **ATR Scaling Assumes Perfect Correlation**
**File:** `algo/trader.py:154-157`

```python
if etf_price > 0 and index_close > 0:
    signal["atr"] = signal["atr"] * (etf_price / index_close)
```

This scales ATR by the price ratio, assuming the index and ETF move identically. They don't—especially for BANKBEES vs NIFTY BANK. 

**Impact:** Stop distances may be too tight or loose depending on the index-ETF spread.

**Better approach:**
```python
# Calculate ATR on actual ETF candles if available, don't scale from index
# Or add a scaling factor config
atr_scale_factor = float(os.environ.get("ATR_SCALE_FACTOR", "1.0"))
signal["atr"] = signal["atr"] * atr_scale_factor
```

---

## Code Quality Issues

### 13. **Inconsistent Error Handling**
- `samco_client.py`: Raises exceptions, lets them bubble
- `trader.py:159-160`: Catches and logs, continues
- `options_paper.py:313-318`: Catches and logs via events

Pick one pattern. I'd suggest: **raise for critical failures, catch for data quality issues**.

---

### 14. **State Mutations Without Snapshots**
**File:** `algo/paper_broker.py:273-282`

Positions are mutated in-place but only saved selectively (line 300). If `_equity()` or `_process_order()` raises between mutation and save, the position state is inconsistent.

**Fix:** Use immutable update patterns or ensure save always happens:
```python
def _update_position_stops(self, position, bid, signal, ...):
    updated = {**position}  # Copy
    updated["highest_price"] = max(...)
    updated["stop_price"] = ...
    return updated  # Let caller decide to save
```

---

### 15. **Magic Numbers Scattered**
- `strategy.py:68`: `0.002` (stop fallback)
- `strategy.py:49`: `45.0, 65.0` (RSI thresholds)
- `technical.py:45`: `15` (RSI window)
- `options_paper.py:50`: `20.0` (max spread %)

Create a `constants.py` or config class for these.

---

### 16. **No Input Validation on Quotes**
**File:** `algo/paper_broker.py:88-93`

```python
def _fill_buy(self, order, price, ...):
    price = float(price)  # Assumes price is valid
    quantity = min(int(order["quantity"]), ...)
```

If Samco returns a negative or zero price, quantity becomes 0 silently. Better to validate earlier.

---

## Testing & Observability

### 17. **No Tests Visible**
I see `indicators/test.py` (6 lines—empty stub). Critical trading logic (position sizing, P&L calc, options selection) should have unit tests.

**Suggested additions:**
- `test_paper_broker.py`: Test fill logic, stop loss, equity calc
- `test_options_paper.py`: Test condor building, leg selection
- `test_strategy.py`: Test signal generation with mock data

---

### 18. **Limited Logging**
Lambda logs errors/exceptions but not decision points (why an entry was skipped, why a quote was rejected).

**Add debug logging:**
```python
# trader.py:160
except Exception as exc:
    errors.append({"symbol": signal_symbol, "error": str(exc)})
    print(f"DEBUG: Signal prep failed for {signal_symbol}: {exc}", file=sys.stderr)
```

---

## Security Notes ✓

- ✓ Paper-only flag (`REAL_TRADING_ENABLED`) is correctly enforced
- ✓ No order placement endpoints are called
- ✓ Credentials are from environment (not hardcoded)
- ✓ DynamoDB uses boto3 credentials (IAM managed)

**Minor:** Add an audit log to DynamoDB if positions/orders are ever deleted unexpectedly.

---

## Performance Notes

### 19. **Options Chain Query Runs Per Position**
**File:** `algo/options_paper.py:307-312`

```python
for position_id, position in list(positions.items()):
    chain = client.get_option_chain(...)  # Called once per position
```

If you have 5 open positions with the same expiry, you fetch the same chain 5 times.

**Fix:**
```python
# Group by expiry first
positions_by_expiry = {}
for pid, pos in positions.items():
    exp = pos["expiry"]
    if exp not in positions_by_expiry:
        positions_by_expiry[exp] = []
    positions_by_expiry[exp].append((pid, pos))

for expiry, pos_list in positions_by_expiry.items():
    chain = client.get_option_chain(..., expiry_date=expiry)
    chain_by_symbol = {row["tradingSymbol"]: row for row in chain}
    for position_id, position in pos_list:
        debit = self._current_debit(position, chain_by_symbol)
        # ... process
```

---

### 20. **Redundant Conversion Functions**
`_bid()` and `_ask()` are defined in both `paper_broker.py` and `options_paper.py` (same logic). Extract to a shared module.

---

## Recommendations Summary

| Priority | Item | Effort | Impact |
|----------|------|--------|--------|
| 🔴 Critical | Stop loss logic (issue #1) | 5m | Stops may not work | 
| 🔴 Critical | Options position stuck (issue #2) | 10m | Liability bloat |
| 🟠 High | Float conversion safety (issue #3) | 15m | Data corruption |
| 🟠 High | Race condition exits (issue #4) | 20m | P&L tracking |
| 🟡 Medium | Account initialization race (issue #5) | 20m | Capital loss |
| 🟡 Medium | Config validation (issue #6) | 15m | Bad configs fail early |
| 🟡 Medium | Strike selection logging (issue #7) | 10m | Debugging |
| 🟡 Medium | Wing search magic number (issue #9) | 5m | Maintainability |
| 🟡 Medium | Signal map parsing (issue #10) | 10m | User feedback |
| 🟡 Medium | ATR scaling assumption (issue #12) | 15m | Signal quality |

---

## Next Steps

1. **Fix stop loss logic** (issue #1) — this is the most likely to cause unexpected behavior
2. **Add position stuck-check** (issue #2) — prevents liability creep
3. **Add config validation** (issue #6) — prevents invalid deployments
4. **Write unit tests** (issue #17) — catch regressions early
5. **Extract shared utilities** (quote parsing, conversions) into a `utils.py`

This is a solid foundation for a paper-trading system. The logic is clear and the separation between signal/broker/state is clean. These fixes will make it more robust.
