# Paper-trading algo (Indian market)

This is a **paper-trading only** application. It uses Samco market data and simulates orders, positions and P&L in DynamoDB. It never calls Samco's order-placement endpoints and cannot place real trades. `REAL_TRADING_ENABLED` is locked to `false`; setting it to `true` stops the Lambda.

## Strategy

The strategy reuses `indicators/technical.py` unchanged on **daily candles**:

- Entry: `rsi_adx_buy` or `candle_buy` on the completed daily candle, only when live index spot is above the latest completed daily close (bullish). Bearish/live-below-close conditions exit long ETF positions; no short selling.
- Exit: `rsi_adx_sell`, a bearish live-spot cross, the ATR trailing stop, or the configurable profit target.
- Entries and exits are evaluated at all three runs: 10:00, 12:00 and 14:00 IST. The daily candle is completed before the session, while fills and stops use current quotes.
- The schedule stays at 10:00, 12:00 and 14:00 IST, Monday–Friday.

This is an educational simulation, not a validated or profitable strategy.

## Options paper module

A separate paper-only NIFTY iron-condor simulation is included:

- Entry trigger: the same `iron_condor` alert shown by the alert email (neutral range-midpoint condition).
- Expiry: nearest available expiry with at least 22 DTE.
- Strikes: short call/put about 2% OTM, with protective wings one to three strike steps further out; illiquid legs are skipped.
- Defined risk: maximum loss is capped at 10% of the ₹50,000 exercise allocation per condor; trades that exceed the cap are skipped.
- Profit target: 25% of the credit received.
- Recovery rule: below 21 DTE, a losing position is closed at the first profitable quote.
- Hard exit: at or below 5 DTE, close regardless of P&L.
- Live index spot versus the prior daily close is recorded as bullish/bearish context.
- Option positions and per-strategy realized P&L are stored in DynamoDB.

This module never calls Samco order endpoints. It is a simulation of a defined-risk options structure, not a validated strategy.

- Exercise allocation: **₹50,000** (5% of ₹10,00,000).
- Default position size: **5% of the exercise allocation = ₹2,500** per symbol.
- `PositionPctOfCapital` can be raised up to the hard cap `MaxPositionPctOfCapital` (10% = ₹5,000).
- ATR-based stop distance and a 1% risk budget further constrain quantity.
- Maximum 5 simultaneous positions.
- Daily loss guard: 5% of the exercise allocation across all positions blocks new entries.
- Total loss guard: 5% of the exercise allocation from starting equity blocks new entries.
- Exits are simulated at the bid minus slippage, with limit adjustment/timeout handling for entries.

## Fill simulation

- Entries use a limit price based on the signal close and current ask.
- If the limit is marketable, the simulated fill uses the ask plus `SlippageBps`.
- Unfilled orders are adjusted by `AdjustBps` up to `MaxAdjustments`; after `OrderTimeoutRuns` they are cancelled.
- Exits use the bid minus slippage. There is no basket order API.

## DynamoDB records

| pk | Contents |
|---|---|
| `ACCOUNT` | Cash, realized P&L, day-start equity, last signal date |
| `POSITION` | Open simulated positions and trailing stops |
| `ORDER` | Pending simulated orders |
| `TRADE` | Closed trades with signed `profit_or_loss`, `result`, and `realized_pnl_after` |
| `EQUITY` | Equity/P&L snapshots for each run |

Positive `profit_or_loss` is a profit; negative is a loss. Alert records are not stored in DynamoDB; this table contains paper-trading records only.

## Deploy

From the repository root:

```bash
chmod +x algo/deploy.sh
./algo/deploy.sh
```

The script prompts for Samco credentials (hidden), optional alert email, SES settings, paper capital, and the index-to-ETF signal map. It builds a Linux/Python 3.12 package and deploys the `tradingops-paper` stack.

## Local P&L report

Set the Samco credentials and run:

```bash
export SAMCO_API_KEY='<your key>'
export SAMCO_API_SECRET='<your secret>'
.venv/bin/python algo/pnl.py --table tradingops-paper-tradingops-paper
```

The report shows realized P&L, unrealized P&L from open positions, total P&L, cash, equity, and recent closed trades. Use `--no-quotes` to skip live quotes and show realized P&L only.

## Notes

- Simulated fills are approximations; real fills can differ.
- The app does not place, modify, or cancel real orders.
- Review at least a couple of months of paper P&L before considering any separate, professionally reviewed live system.