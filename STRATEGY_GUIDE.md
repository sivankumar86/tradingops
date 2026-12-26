# Option Strategies Guide

## Overview
Your trading system now supports 3 option strategies, each triggered by different market conditions. All are **paper-trading only** and use defined-risk structures (capped losses).

---

## Strategy 1: Naked Put (Extreme Oversold)

### When Does It Trigger?
- **RSI < 25** (extreme oversold condition)
- Usually after sharp market drop (>2-3% down in one day)
- Entry allowed only if daily/total loss limits not breached

### What Gets Traded?
- **Underlying:** NIFTY (default)
- **Position:** Sell 1 ATM put
- **Quantity:** 1 lot (default 75 contracts)
- **Expiry:** 7-30 DTE (chooses nearest eligible expiry)
- **Strike:** At or near current spot price (ATM)

### Risk Management
- **Max loss per trade:** Defined as `(strike - credit received) × lot_size`
- **Cap:** Cannot exceed 10% of starting capital (configurable)
- **Requirement:** Must have enough cash to cover max loss
- **Daily loss limit:** 5% of starting capital blocks new entries
- **Total loss limit:** 5% of starting capital blocks new entries

### Exit Triggers
1. **Profit target:** When credit received > 50% → close immediately
2. **Recovery mode:** If DTE < 21 and position losing → close at first profit tick
3. **Hard exit:** At 5 DTE or below → close at market
4. **Stop loss:** Force close if mark price > entry price (losing trade)

### Real Example
```
Market scenario: NIFTY drops from 20000 to 18500 (RSI = 18)
  - Your signal: naked_put
  - You sell 18500 put, collect ₹200
  - Max loss: (18500 - 200) × 75 = 13.77 lakhs NO— ₹1.37L max risk
  
Outcome 1 (Bullish): NIFTY recovers to 19000
  - Put expires worthless, profit ₹200 × 75 = ₹15,000

Outcome 2 (Bearish): NIFTY drops to 18000
  - Put assigned, you're long NIFTY at 18500
  - Next day at 18200, you lose: (18500 - 18200) × 75 = ₹22,500
  - Hard stop at 5 DTE forces close
```

### Configuration
```bash
RSI_OVERSOLD_THRESHOLD=25.0        # Trigger at RSI < 25
OPTION_PROFIT_TARGET_PCT=25.0      # Close at 25% credit profit
OPTION_LOSS_RECOVERY_DTE=21        # Recovery mode start DTE
OPTION_HARD_EXIT_DTE=5             # Force close at <=5 DTE
OPTION_MAX_POSITION_PCT=10.0       # Max loss cap (% of capital)
```

---

## Strategy 2: Naked Call (Extreme Overbought)

### When Does It Trigger?
- **RSI > 75** (extreme overbought condition)
- Usually after sharp market rally (>2-3% up in one day)
- Entry allowed only if daily/total loss limits not breached

### What Gets Traded?
- **Underlying:** NIFTY (default)
- **Position:** Sell 1 ATM call
- **Quantity:** 1 lot (default 75 contracts)
- **Expiry:** 7-30 DTE (chooses nearest eligible expiry)
- **Strike:** At or near current spot price (ATM)

### Risk Management
- **Max loss per trade:** Approximated as 10% of strike price
  - Rationale: Unlikely to move >10% by expiry, accounts for extreme moves
- **Cap:** Cannot exceed 10% of starting capital (configurable)
- **Requirement:** Must have enough cash to cover max loss
- **Daily loss limit:** 5% of starting capital blocks new entries
- **Total loss limit:** 5% of starting capital blocks new entries

### Exit Triggers
1. **Profit target:** When credit received > 50% → close immediately
2. **Recovery mode:** If DTE < 21 and position losing → close at first profit tick
3. **Hard exit:** At 5 DTE or below → close at market
4. **Stop loss:** Force close if mark price > entry price (losing trade)

### Real Example
```
Market scenario: NIFTY rallies from 19500 to 20100 (RSI = 82)
  - Your signal: naked_call
  - You sell 20500 call, collect ₹150
  - Max loss: Approx (20500 × 0.10) × 75 = ₹1.54L
  
Outcome 1 (Bearish): NIFTY drops to 19800
  - Call expires worthless, profit ₹150 × 75 = ₹11,250

Outcome 2 (Bullish): NIFTY stays at 20200
  - Call has 300 value, your loss: (300 - 150) × 75 = ₹11,250
  - Hard stop at 5 DTE forces close at market
```

### Configuration
```bash
RSI_OVERBOUGHT_THRESHOLD=75.0      # Trigger at RSI > 75
OPTION_PROFIT_TARGET_PCT=25.0      # Close at 25% credit profit
OPTION_LOSS_RECOVERY_DTE=21        # Recovery mode start DTE
OPTION_HARD_EXIT_DTE=5             # Force close at <=5 DTE
OPTION_MAX_POSITION_PCT=10.0       # Max loss cap (% of capital)
```

---

## Strategy 3: Iron Condor (Neutral/Range)

### When Does It Trigger?
- **Market near 20-day range midpoint** (within 10%)
- **Low volatility** (daily range < 1.5× ATR)
- Entry allowed only if daily/total loss limits not breached
- Entry allowed once per day (after first entry/exit)

### What Gets Traded?
- **Underlying:** NIFTY (default)
- **Position:** 4 legs (2 short, 2 long for protection)
  - Short call 2% OTM
  - Long call 1-3 strikes higher (wing)
  - Short put 2% OTM
  - Long put 1-3 strikes lower (wing)
- **Quantity:** 1 lot per leg (default 75 contracts)
- **Expiry:** 22+ DTE (at least 22 days to expiry)

### Structure Diagram
```
Call side:                Put side:
  20500 C (BUY)            18500 P (BUY)
  20200 C (SELL)           18800 P (SELL)
  
Market: 19500 (range 19200-19800)

Max Profit: Total credit received
Max Loss: Width of the spread - credit received
         = 300 - credit → Limited, defined
```

### Risk Management
- **Max loss per trade:** `max(call_width, put_width) - net_credit`
  - Example: 300 width - 50 credit = 250 max loss per unit = 18,750 for 75 lots
- **Cap:** Cannot exceed 10% of starting capital (configurable)
- **Requirement:** Must have enough cash to cover max loss
- **Daily loss limit:** 5% of starting capital blocks new entries
- **Total loss limit:** 5% of starting capital blocks new entries

### Exit Triggers
1. **Profit target:** When unrealized P&L > 25% of credit received → close immediately
2. **Recovery mode:** If DTE < 21 and position losing → close at first profitable quote
3. **Hard exit:** At 5 DTE or below → close at market, regardless of P&L
4. **Stop loss:** When max loss exceeded (shouldn't happen if sized correctly)

### Real Example
```
Market scenario: NIFTY at 19500, range 19200-19800, RSI 50 (neutral), ATR 150
  - Signal: iron_condor (near midpoint + consolidation)
  - Your legs:
    * Buy 20500 call (OTM +1000, protection)
    * Sell 20200 call (OTM +700, 2%)
    * Buy 18500 put (OTM -1000, protection)
    * Sell 18800 put (OTM -700, 2%)
  - Collect: 150 (short calls) + 180 (short puts) = 330 credit
  - Max loss: 300 (call width) - 330 = NO LOSS possible (rare)
            or 300 (put width) - 330 = NO LOSS possible
  - Most likely: credit < width, e.g., 250 max loss per unit = 18,750 for 75 lots

Outcome 1 (Bullish): NIFTY rallies to 20300 at expiry
  - 20500 call protection kicks in, loss capped
  - 18500 put expires worthless
  - Net profit/loss: depends on fills

Outcome 2 (Bearish): NIFTY drops to 18700 at expiry
  - 20500 call expires worthless
  - 18500 put protection kicks in, loss capped
  - Net profit/loss: depends on fills

Outcome 3 (Neutral): NIFTY stays 19200-19800
  - Both short strikes expire worthless
  - Profit: Full credit received (330)
```

### Configuration
```bash
OPTION_MIN_ENTRY_DTE=22            # At least 22 days to expiry
OPTION_SHORT_STRIKE_PCT=2.0        # Shorts 2% OTM
OPTION_WING_WIDTH_STRIKES=1        # Wings 1 strike step away
OPTION_MAX_WING_SEARCH_STRIKES=3   # Search up to 3 steps for liquidity
OPTION_PROFIT_TARGET_PCT=25.0      # Close at 25% profit
OPTION_LOSS_RECOVERY_DTE=21        # Recovery mode start DTE
OPTION_HARD_EXIT_DTE=5             # Force close at <=5 DTE
OPTION_MAX_POSITION_PCT=10.0       # Max loss cap (% of capital)
```

---

## Comparison Table

| Aspect | Naked Put | Naked Call | Iron Condor |
|--------|-----------|-----------|------------|
| **Trigger** | RSI < 25 | RSI > 75 | Range midpoint |
| **Market View** | Oversold → rebound | Overbought → pullback | Neutral, stay range |
| **Position** | 1 short put | 1 short call | 4-leg condor |
| **Legs** | 1 | 1 | 4 |
| **DTE** | 7-30 | 7-30 | 22+ |
| **Max Loss** | Strike - credit | 10% of strike (approx) | Width - credit |
| **Profit Target** | 50% credit | 50% credit | 25% credit |
| **Best Case** | Stock rallies, expires worthless | Stock falls, expires worthless | Stock stays in range |
| **Worst Case** | Stock crashes, assigned short | Stock rallies, assigned short | Stock moves >width |
| **Frequency** | Rare (RSI < 25 uncommon) | Rare (RSI > 75 uncommon) | Frequent (neutral common) |

---

## Deployment Checklist

### Enable All Strategies
```bash
export OPTION_STRATEGIES=iron_condor,naked_put,naked_call
export OPTION_MAX_POSITIONS=5  # Can have 5 positions (mixed strategies)
export RSI_OVERSOLD_THRESHOLD=25.0
export RSI_OVERBOUGHT_THRESHOLD=75.0
./algo/deploy.sh
```

### Enable Iron Condor Only (Conservative)
```bash
export OPTION_STRATEGIES=iron_condor
./algo/deploy.sh
```

### Monitor During Paper Trading
1. **Check daily P&L:**
   ```bash
   python algo/pnl.py --table tradingops-paper-tradingops-paper
   ```

2. **Strategy breakdown:**
   - Realized by: iron_condor, naked_put, naked_call
   - Unrealized by: each active position

3. **Watch for:**
   - Extreme signal frequency (RSI < 25 or > 75 often?)
   - Option entries vs ETF entries (which performs better?)
   - Quote timeout force closes (should be rare)

4. **Performance targets (2-4 week paper trial):**
   - Iron condor: 50-75% win rate, 25% profit target
   - Naked put: Rare entries, high win rate on oversold bounces
   - Naked call: Rare entries, high win rate on overbought pullbacks

---

## Risk Scenarios

### Scenario 1: Flash Crash (Market drops 5% in 1 hour)
- **RSI instantly <25** → naked put signal
- Position takes max loss right away
- 5% capital limit prevents catastrophic loss
- **Outcome:** Paper account demonstrates crisis handling

### Scenario 2: Momentum Up (Market rallies 3% over 3 days)
- **RSI slowly rises to 80** → naked call signal
- Position profits on retracement
- **Outcome:** Catch reversion in strong trend

### Scenario 3: Sideways Market (Market consolidates for 2 weeks)
- **Range midpoint + low vol** → iron condor signals repeatedly
- Multiple iron condors at different DTE
- Max 5 concurrent positions, so limited exposure
- **Outcome:** Collect credit from range-bound market

---

## Troubleshooting

### "No option entry signal" Event
**Cause:** One of:
- Signal not matching (RSI not < 25 or > 75, not near range mid)
- Daily loss limit breached (can't enter new positions)
- Total loss limit breached (can't enter new positions)
- Quote missing (can't get current prices)
- Max positions reached (5 open positions)

**Fix:**
- Check market conditions (RSI, volatility, range)
- Review P&L (might be in max loss state)
- Restart Lambda or check Samco API health

### "Option entry skipped" Event
**Cause:** One of:
- Max loss > available cash
- Max loss > position cap (10% of capital)
- No liquid strikes at target OTM levels
- No liquid wing strikes
- No suitable expiry (22+ DTE for condor, 7+ for naked)

**Fix:**
- Increase capital or reduce position size
- Adjust RSI thresholds (make less sensitive)
- Adjust OTM % (try 1.5% instead of 2%)

### "Option closed: quote missing" Event
**Cause:** 3 consecutive runs without price data for position legs

**Fix:**
- Check Samco API connectivity
- Verify option chain has 4 legs for condor
- Restart Lambda

---

## Expected Performance (Hypothetical)

Over 4 weeks of paper trading with ₹50,000 capital:

| Strategy | Expected Trades | Win Rate | Avg Profit | Expected Return |
|----------|-----------------|----------|-----------|-----------------|
| Iron Condor | 15-20 | 65% | ₹2,000 | 15-20% (best case) |
| Naked Put | 1-3 | 70% | ₹5,000 | 2-4% |
| Naked Call | 1-3 | 70% | ₹5,000 | 2-4% |
| **Total** | **17-26** | **~65%** | **~₹24,000** | **~20-25%** |

**Important:** These are optimistic estimates. Actual results depend heavily on market conditions.

---

## Next Steps

1. **Deploy and monitor for 4 weeks** with all strategies enabled
2. **Review P&L weekly** using `pnl.py` script
3. **Tune thresholds** based on signal frequency:
   - If naked put triggers too often: raise `RSI_OVERSOLD_THRESHOLD` to 30-35
   - If naked put never triggers: lower to 20-22
4. **Consider live trading** only after 4 weeks of consistent profitability (>15% return)
5. **Future enhancements:** Greeks-based sizing, straddles, spreads, staggered entries

---

## References

- **RSI:** Relative Strength Index (momentum, 0-100 scale)
  - < 30: Oversold (potential bounce)
  - > 70: Overbought (potential pullback)
  - Extreme: < 25 or > 75 (rare, strong reversal signal)

- **ATR:** Average True Range (volatility measure in price units)
  - Low ATR: Quiet market
  - High ATR: Volatile market
  - Consolidation: Range < 1.5× ATR

- **DTE:** Days To Expiry (time decay)
  - 22+: Slow theta decay, good for condor
  - 7-21: Moderate decay, good for naked
  - 5 or less: Rapid decay, exit immediately

- **OTM:** Out of The Money (how far strike from spot)
  - 1% OTM: Close to spot, higher risk/reward
  - 2% OTM: Moderate risk/reward
  - 3%+ OTM: Lower risk, lower credit
