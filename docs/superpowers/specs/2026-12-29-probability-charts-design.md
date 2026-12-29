# Detailed charts and probabilities: design (approved 2026-12-29)

**Why:** the app should support a more accurate read of a stock and its options. More digits do not help unless the
probabilities behind them are better and can be checked.

**Goals**
- Candles, volume, moving averages, RSI, MACD, 1Y range; the 68%/95% range drawn to the *right* of today.
- Probabilities from per-strike volatility, next to a past-movement estimate; finish-in-the-money and touch probabilities.
- A screen that shows how often past forecasts were right, and a daily log so option-based forecasts can be scored later.
- Flag every expiration that has an earnings report before it.

**Non-goals:** iOS screens, paid data, VWAP (needs intraday bars), new chart libraries, changes to the scoring weights.
iOS keeps working because API changes only add fields (its PoP/EV values do improve).

**Approaches considered:** (1) extend the current engine and draw with SVG - chosen, stays at $0; (2) paid options
data - better history, monthly cost; (3) a new chart library - extra dependency, and it cannot share the GEX price axis.

**Model decision (measured on cached live quotes, 2026-12-29, 10 tickers x 5 expirations)**

| Model | mean repricing error, % of spot | inside bid/ask |
|---|---|---|
| one ATM IV for all strikes (before) | 0.084% | 36% |
| smile fitted within 3 sigma | 0.026% | about 80% |

A few short expirations price better with one IV, so each expiration uses whichever model reprices its own quotes better.
Scaling the past-movement range by past fat tails did not improve hit rates consistently, so it was left out.
