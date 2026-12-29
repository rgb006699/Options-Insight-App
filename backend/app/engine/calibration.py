"""How often past forecasts were right.

`history_model`: replays the past-movement model (HV30, lognormal) on daily closes; each forecast uses only
data known on its own day. `score_log`: scores option-implied forecasts that were logged before their expiry.
"""
import math
from datetime import date
from typing import Dict, List

from .. import config
from . import black_scholes as bs
from . import volatility as vol

WINDOW = 30
LEVELS = [i / 10 for i in range(1, 10)]


def _pit(ret: float, sigma: float, days: int) -> float:
    """Forecast probability of ending at or below the price that actually happened."""
    T = days / 252
    return bs.norm_cdf((ret - (config.RISK_FREE_RATE - 0.5 * sigma * sigma) * T) / (sigma * math.sqrt(T)))


def _summary(pits: List[float]) -> dict:
    n = len(pits)
    if not n:
        return {"n": 0, "hit68": None, "hit95": None}
    return {"n": n, "hit68": round(sum(0.16 <= p <= 0.84 for p in pits) / n, 4),
            "hit95": round(sum(0.025 <= p <= 0.975 for p in pits) / n, 4)}


def history_model(closes: Dict[str, List[float]], horizon: int) -> dict:
    by_ticker, periods = {}, 0
    for t, c in closes.items():
        pits = []
        for i in range(WINDOW, len(c) - horizon):
            sigma = vol.realized_vol(c[: i + 1], WINDOW)
            if sigma:
                pits.append(_pit(math.log(c[i + horizon] / c[i]), sigma, horizon))
        by_ticker[t] = pits
        periods = max(periods, len(pits) // horizon)
    pooled = [p for pits in by_ticker.values() for p in pits]
    return dict(_summary(pooled), horizon=horizon, independent_periods=periods,
                reliability=[{"forecast": q, "actual": round(sum(p <= q for p in pooled) / len(pooled), 4)}
                             for q in LEVELS] if pooled else [],
                tickers=[dict(_summary(p), ticker=t) for t, p in by_ticker.items()])


def score_log(rows: List[dict], bars: Dict[str, List[dict]], today: date) -> dict:
    """rows: {"ticker","day","spot","ranges":[{expiration, lo95, lo68, hi68, hi95}]}"""
    n = in68 = in95 = pending = 0
    for row in rows:
        closes = {b["date"]: b["close"] for b in bars.get(row["ticker"], [])}
        same_day = closes.get(row["day"])
        for r in row["ranges"]:
            if date.fromisoformat(r["expiration"]) >= today:
                pending += 1
                continue
            end = closes.get(r["expiration"])
            # A close far from the logged price means a split rescaled the history: cannot be compared.
            if end is None or same_day is None or not 0.75 < same_day / row["spot"] < 1.33:
                continue
            n += 1
            in68 += r["lo68"] <= end <= r["hi68"]
            in95 += r["lo95"] <= end <= r["hi95"]
    return {"n": n, "hit68": round(in68 / n, 4) if n else None, "hit95": round(in95 / n, 4) if n else None,
            "pending": pending, "days_logged": len({r["day"] for r in rows}),
            "since": min((r["day"] for r in rows), default=None)}
