# Backtest results

Generated: 2026-12-26 10:30 UTC

**Research only.** This is a long-only backtest of the underlying signal rules. It is not an options backtest and does not model premiums, IV, strikes, assignment, or option liquidity. Past performance does not guarantee future results.

- Data: Yahoo Finance daily OHLCV, period `5y`, unadjusted prices.
- Execution: signal at bar close, entry/exit at the next bar open.
- Cost assumption: 5.0 bps per side.
- One position per symbol; no shorting; open positions closed at end of data.
- Out-of-sample section: trades entered in the last 30% of each symbol's bars.
- No parameter optimization was performed.

## Strategy rules

| Strategy | Entry | Exit | Max hold |
|---|---|---|---|
| current_buy_signal | rsi_adx_buy OR candle_buy | rsi_adx_sell | 20 bars |
| trend_pullback | rsi_adx_buy AND close > SMA50 AND +DI > -DI | rsi_adx_sell OR close < SMA50 OR -DI > +DI | 20 bars |
| bollinger_reversion | bb_buy | close >= middle Bollinger Band OR bb_sell | 10 bars |

## Data ranges

| Symbol | Bars | Start | End |
|---|---|---|---|
| SPY | 1255 | 2021-12-27 | 2026-12-24 |
| QQQ | 1255 | 2021-12-27 | 2026-12-24 |
| VXX | 1255 | 2021-12-27 | 2026-12-24 |
| AMZN | 1255 | 2021-12-27 | 2026-12-24 |
| NVDA | 1255 | 2021-12-27 | 2026-12-24 |
| META | 1255 | 2021-12-27 | 2026-12-24 |
| GOOG | 1255 | 2021-12-27 | 2026-12-24 |
| AAPL | 1255 | 2021-12-27 | 2026-12-24 |
| MSFT | 1255 | 2021-12-27 | 2026-12-24 |
| NIFTY 50 | 1235 | 2021-12-24 | 2026-12-24 |
| NIFTY BANK | 1234 | 2021-12-24 | 2026-12-24 |

## Full-period results

| Symbol | Strategy | Trades | Win rate | Avg trade | Total return | Max drawdown | Profit factor | Buy & hold |
|---|---|---|---:|---:|---:|---:|---:|---:|
| SPY | current_buy_signal | 16 | 75.00% | 2.40% | 43.20% | -8.15% | 2.79 | 55.10% |
| SPY | trend_pullback | 0 | n/a | n/a | n/a | n/a | n/a | 55.10% |
| SPY | bollinger_reversion | 29 | 75.86% | 0.53% | 15.31% | -8.60% | 1.64 | 55.10% |
| QQQ | current_buy_signal | 21 | 66.67% | 1.83% | 37.28% | -13.79% | 1.71 | 68.74% |
| QQQ | trend_pullback | 0 | n/a | n/a | n/a | n/a | n/a | 68.74% |
| QQQ | bollinger_reversion | 22 | 45.45% | -1.05% | -22.33% | -20.93% | 0.54 | 68.74% |
| VXX | current_buy_signal | 28 | 28.57% | -1.75% | -53.58% | -56.05% | 0.71 | -94.18% |
| VXX | trend_pullback | 0 | n/a | n/a | n/a | n/a | n/a | -94.18% |
| VXX | bollinger_reversion | 24 | 50.00% | -0.05% | -6.72% | -38.10% | 0.98 | -94.18% |
| AMZN | current_buy_signal | 18 | 50.00% | 0.40% | 1.88% | -24.45% | 1.12 | 61.61% |
| AMZN | trend_pullback | 0 | n/a | n/a | n/a | n/a | n/a | 61.61% |
| AMZN | bollinger_reversion | 22 | 68.18% | 1.26% | 26.76% | -19.69% | 1.69 | 61.61% |
| NVDA | current_buy_signal | 20 | 50.00% | 2.87% | 34.44% | -35.75% | 1.50 | 358.33% |
| NVDA | trend_pullback | 0 | n/a | n/a | n/a | n/a | n/a | 358.33% |
| NVDA | bollinger_reversion | 25 | 60.00% | 1.24% | 27.79% | -35.20% | 1.50 | 358.33% |
| META | current_buy_signal | 18 | 66.67% | 1.54% | 13.78% | -28.62% | 1.35 | 112.86% |
| META | trend_pullback | 0 | n/a | n/a | n/a | n/a | n/a | 112.86% |
| META | bollinger_reversion | 24 | 66.67% | 1.80% | 45.76% | -18.80% | 1.92 | 112.86% |
| GOOG | current_buy_signal | 19 | 52.63% | 1.36% | 21.55% | -22.63% | 1.48 | 95.32% |
| GOOG | trend_pullback | 0 | n/a | n/a | n/a | n/a | n/a | 95.32% |
| GOOG | bollinger_reversion | 24 | 62.50% | 1.01% | 21.63% | -16.52% | 1.55 | 95.32% |
| AAPL | current_buy_signal | 20 | 55.00% | 2.21% | 47.02% | -10.30% | 2.07 | 91.69% |
| AAPL | trend_pullback | 0 | n/a | n/a | n/a | n/a | n/a | 91.69% |
| AAPL | bollinger_reversion | 24 | 62.50% | 1.10% | 27.24% | -14.10% | 1.90 | 91.69% |
| MSFT | current_buy_signal | 22 | 50.00% | 0.18% | -1.88% | -19.32% | 1.06 | 36.26% |
| MSFT | trend_pullback | 0 | n/a | n/a | n/a | n/a | n/a | 36.26% |
| MSFT | bollinger_reversion | 27 | 66.67% | 1.49% | 44.43% | -11.31% | 2.05 | 36.26% |
| NIFTY 50 | current_buy_signal | 21 | 42.86% | 0.96% | 20.62% | -4.99% | 1.95 | 48.68% |
| NIFTY 50 | trend_pullback | 0 | n/a | n/a | n/a | n/a | n/a | 48.68% |
| NIFTY 50 | bollinger_reversion | 22 | 72.73% | 0.82% | 18.84% | -11.45% | 2.18 | 48.68% |
| NIFTY BANK | current_buy_signal | 19 | 57.89% | 1.48% | 30.86% | -6.23% | 2.97 | 80.67% |
| NIFTY BANK | trend_pullback | 0 | n/a | n/a | n/a | n/a | n/a | 80.67% |
| NIFTY BANK | bollinger_reversion | 23 | 65.22% | 0.33% | 6.72% | -13.91% | 1.33 | 80.67% |

## Out-of-sample results (last 30%)

| Symbol | Strategy | Trades | Win rate | Avg trade | Total return | Max drawdown | Profit factor | Buy & hold |
|---|---|---|---:|---:|---:|---:|---:|---:|
| SPY | current_buy_signal | 2 | 100.00% | 3.78% | 7.70% | 0.00% | inf | 20.38% |
| SPY | trend_pullback | 0 | n/a | n/a | n/a | n/a | n/a | 20.38% |
| SPY | bollinger_reversion | 12 | 75.00% | 0.41% | 4.76% | -3.44% | 1.73 | 20.38% |
| QQQ | current_buy_signal | 6 | 83.33% | 1.45% | 7.16% | -13.79% | 1.63 | 24.22% |
| QQQ | trend_pullback | 0 | n/a | n/a | n/a | n/a | n/a | 24.22% |
| QQQ | bollinger_reversion | 9 | 55.56% | -0.40% | -4.11% | -10.17% | 0.76 | 24.22% |
| VXX | current_buy_signal | 12 | 25.00% | -6.26% | -55.62% | -51.48% | 0.10 | -62.03% |
| VXX | trend_pullback | 0 | n/a | n/a | n/a | n/a | n/a | -62.03% |
| VXX | bollinger_reversion | 7 | 14.29% | -1.53% | -10.62% | -15.93% | 0.37 | -62.03% |
| AMZN | current_buy_signal | 5 | 60.00% | 1.07% | 4.89% | -6.92% | 1.76 | 22.80% |
| AMZN | trend_pullback | 0 | n/a | n/a | n/a | n/a | n/a | 22.80% |
| AMZN | bollinger_reversion | 8 | 87.50% | 3.00% | 25.24% | -8.63% | 3.78 | 22.80% |
| NVDA | current_buy_signal | 5 | 40.00% | -4.92% | -25.97% | -35.75% | 0.38 | -10.09% |
| NVDA | trend_pullback | 0 | n/a | n/a | n/a | n/a | n/a | -10.09% |
| NVDA | bollinger_reversion | 9 | 55.56% | 0.31% | 1.55% | -13.56% | 1.14 | -10.09% |
| META | current_buy_signal | 7 | 85.71% | 4.49% | 32.22% | 0.00% | 3.20 | 0.44% |
| META | trend_pullback | 0 | n/a | n/a | n/a | n/a | n/a | 0.44% |
| META | bollinger_reversion | 9 | 55.56% | 0.48% | 3.19% | -11.94% | 1.25 | 0.44% |
| GOOG | current_buy_signal | 5 | 80.00% | 4.26% | 22.37% | -1.51% | 15.11 | 62.23% |
| GOOG | trend_pullback | 0 | n/a | n/a | n/a | n/a | n/a | 62.23% |
| GOOG | bollinger_reversion | 8 | 75.00% | 1.92% | 14.92% | -9.26% | 2.34 | 62.23% |
| AAPL | current_buy_signal | 4 | 100.00% | 6.67% | 29.46% | 0.00% | inf | 71.91% |
| AAPL | trend_pullback | 0 | n/a | n/a | n/a | n/a | n/a | 71.91% |
| AAPL | bollinger_reversion | 7 | 57.14% | 1.07% | 7.23% | -7.07% | 2.00 | 71.91% |
| MSFT | current_buy_signal | 7 | 57.14% | 0.71% | 3.00% | -15.85% | 1.29 | -5.91% |
| MSFT | trend_pullback | 0 | n/a | n/a | n/a | n/a | n/a | -5.91% |
| MSFT | bollinger_reversion | 7 | 42.86% | -0.04% | -1.30% | -11.31% | 0.98 | -5.91% |
| NIFTY 50 | current_buy_signal | 5 | 40.00% | -0.17% | -1.01% | -3.13% | 0.85 | 0.14% |
| NIFTY 50 | trend_pullback | 0 | n/a | n/a | n/a | n/a | n/a | 0.14% |
| NIFTY 50 | bollinger_reversion | 7 | 42.86% | -0.97% | -6.99% | -9.93% | 0.51 | 0.14% |
| NIFTY BANK | current_buy_signal | 5 | 60.00% | 2.27% | 11.62% | -0.89% | 5.40 | 11.23% |
| NIFTY BANK | trend_pullback | 0 | n/a | n/a | n/a | n/a | n/a | 11.23% |
| NIFTY BANK | bollinger_reversion | 8 | 50.00% | -1.24% | -10.11% | -10.74% | 0.38 | 11.23% |

## Pooled full-period results

| Strategy | Trades | Win rate | Avg trade | Total return | Max drawdown | Profit factor |
|---|---:|---:|---:|---:|---:|---:|
| current_buy_signal | 222 | 52.70% | 1.09% | 293.60% | -73.19% | 1.35 |
| trend_pullback | 0 | n/a | n/a | n/a | n/a | n/a |
| bollinger_reversion | 266 | 63.53% | 0.79% | 459.17% | -39.42% | 1.47 |

## Pooled out-of-sample results

| Strategy | Trades | Win rate | Avg trade | Total return | Max drawdown | Profit factor |
|---|---:|---:|---:|---:|---:|---:|
| current_buy_signal | 63 | 60.32% | 0.27% | -5.20% | -73.58% | 1.09 |
| trend_pullback | 0 | n/a | n/a | n/a | n/a | n/a |
| bollinger_reversion | 91 | 57.14% | 0.30% | 19.83% | -24.84% | 1.18 |

## Iron condor flag

The `iron_condor` flag is not an options backtest. It only marks price near the 40-bar midpoint. A real condor test needs historical option chains, IV, strike selection, credit received, assignment, and fill assumptions. No entry or exit should be inferred from this flag alone.
