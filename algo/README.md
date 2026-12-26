# Paper-trading algo (Indian market)

This is a **paper-trading only** application. It uses Samco market data and simulates orders, positions and P&L in DynamoDB. It never calls Samco's order-placement endpoints and cannot place real trades. `REAL_TRADING_ENABLED` is locked to `false`; setting it to `true` stops the Lambda.

## Strategy

The strategy reuses `indicators/technical.py` unchanged on **daily candles**:

- Entry: `rsi_adx_buy` or `candle_buy` on the latest completed daily candle.
- Exit: `rsi_adx_sell` on the completed daily candle, or the ATR trailing-stop risk rule.
- Signals are evaluated once per day at the **10:00 IST** run. The 12:00 and 14:00 runs only update P&L.
- Universe: `NIFTYBEES` and `BANKBEES` for simulated execution; signals are computed on the same `NIFTY 50` and `NIFTY BANK` index candles as the alert email. US tickers remain in the alert email only and are never paper-traded.
- The schedule stays at 10:00, 12:00 and 14:00 IST, Monday–Friday.

This is an educational simulation, not a validated or profitable strategy.

## Position and risk rules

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