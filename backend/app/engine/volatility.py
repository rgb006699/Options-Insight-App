"""Realized volatility, IV rank/percentile estimates and expected move."""
import math
from typing import List, Optional


def realized_vol(closes: List[float], window: int = 30) -> Optional[float]:
    """Annualized close-to-close historical volatility over the last `window` returns."""
    if len(closes) < window + 1:
        return None
    rets = [math.log(closes[i] / closes[i - 1]) for i in range(len(closes) - window, len(closes))]
    mean = sum(rets) / len(rets)
    var = sum((r - mean) ** 2 for r in rets) / (len(rets) - 1)
    return math.sqrt(var) * math.sqrt(252)


def rolling_realized_vol(closes: List[float], window: int = 30) -> List[float]:
    return [v for v in (realized_vol(closes[: i + 1], window) for i in range(window, len(closes))) if v]


def iv_rank_estimate(current_iv: float, closes: List[float], window: int = 30) -> dict:
    """Free data has no IV history, so rank/percentile are estimated against the past year
    of rolling realized volatility, scaled by a typical IV/HV premium (~1.1x)."""
    series = [v * 1.1 for v in rolling_realized_vol(closes[-260:], window)]
    if not series or current_iv is None:
        return {"iv_rank": None, "iv_percentile": None, "method": "unavailable"}
    lo, hi = min(series), max(series)
    rank = 0.0 if hi == lo else (current_iv - lo) / (hi - lo) * 100
    pct = sum(1 for v in series if v < current_iv) / len(series) * 100
    return {"iv_rank": round(max(0.0, min(100.0, rank)), 1), "iv_percentile": round(pct, 1),
            "method": "hv_proxy_1y"}


def expected_move(spot: float, iv: float, days: float) -> dict:
    """One-standard-deviation move by expiry: spot * IV * sqrt(days/365)."""
    move = spot * iv * math.sqrt(max(days, 0) / 365.0)
    return {"dollars": round(move, 2), "percent": round(move / spot * 100, 2),
            "upper": round(spot + move, 2), "lower": round(spot - move, 2)}


def iv_regime(iv_rank: Optional[float]) -> str:
    if iv_rank is None:
        return "normal"
    if iv_rank >= 50:
        return "high"
    if iv_rank <= 25:
        return "low"
    return "normal"
