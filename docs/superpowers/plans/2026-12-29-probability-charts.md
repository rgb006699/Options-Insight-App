# Detailed charts and probabilities: plan

**Spec:** `docs/superpowers/specs/2026-12-29-probability-charts-design.md`

**Constraints:** additive API changes only; no new dependencies; Korean UI copy; update `shared/API_SCHEMA.md` with the API.

**Review focus:** no usable smile (few quotes) -> one-IV model; ticker with under 31 bars -> no past-movement values;
mock data never logged or presented as real; stock split between forecast and expiry -> not scored; first use with an
empty log -> a clear "collecting" state.

1. [x] `backend/app/engine/distribution.py`: `Dist` (cdf, quantile, profit), `lognormal`, `implied(chain)`, `touch`.
2. [x] `strategy.analyze(..., implied, hist)`: PoP/EV from `Dist`; adds past-movement and one-IV PoP, per-leg odds.
3. [x] `services.forecast` + `GET /tickers/{t}/forecast`; earnings-before-expiry flags.
4. [x] `backend/app/engine/calibration.py`, `forecast_log`, `GET /calibration`; daily log from the scheduler.
5. [x] Web: `PriceChart`, `ProbabilityPanel`, `CalibrationPanel`; simulator and strategy cards.
