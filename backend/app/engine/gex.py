"""Dealer gamma exposure (GEX), call wall, put wall and gamma flip.

Convention (same as most public GEX tools): customers are assumed net long calls and long puts,
so dealers are long call gamma and short put gamma.
  call GEX = +gamma * OI * 100 * S^2 * 0.01   (dollars of delta change per 1% move)
  put  GEX = -gamma * OI * 100 * S^2 * 0.01
"""
from collections import defaultdict
from typing import Dict, List, Optional

from .. import config
from ..data import provider
from . import black_scholes as bs


def _gex_value(gamma: float, oi: int, spot: float, sign: int) -> float:
    return sign * gamma * oi * 100 * spot * spot * 0.01


def _total_gex_at(spot: float, contracts: List[dict]) -> float:
    total = 0.0
    for c in contracts:
        if c["open_interest"] <= 0:
            continue
        T = provider.years_to_expiry(c["expiration"])
        g = bs.greeks(c["type"], spot, c["strike"], T, config.RISK_FREE_RATE, c["iv"])["gamma"]
        total += _gex_value(g, c["open_interest"], spot, 1 if c["type"] == "call" else -1)
    return total


def find_gamma_flip(spot: float, contracts: List[dict], span: float = 0.2, steps: int = 80) -> Optional[float]:
    """Price where total dealer gamma changes sign, nearest to spot (linear interpolation)."""
    lo, hi = spot * (1 - span), spot * (1 + span)
    levels = [lo + (hi - lo) * i / steps for i in range(steps + 1)]
    values = [_total_gex_at(s, contracts) for s in levels]
    crossings = []
    for i in range(1, len(levels)):
        a, b = values[i - 1], values[i]
        if a == 0 or (a < 0) != (b < 0):
            x = levels[i - 1] + (levels[i] - levels[i - 1]) * (0 - a) / ((b - a) or 1e-9)
            crossings.append(x)
    if not crossings:
        return None
    return round(min(crossings, key=lambda x: abs(x - spot)), 2)


def compute(spot: float, chains: List[dict], band: float = 0.25) -> dict:
    contracts = [c for ch in chains for c in ch["calls"] + ch["puts"]]
    by_strike: Dict[float, Dict[str, float]] = defaultdict(
        lambda: {"call_gex": 0.0, "put_gex": 0.0, "call_oi": 0, "put_oi": 0})
    for c in contracts:
        if c["open_interest"] <= 0:
            continue
        row = by_strike[c["strike"]]
        if c["type"] == "call":
            row["call_gex"] += _gex_value(c["gamma"], c["open_interest"], spot, 1)
            row["call_oi"] += c["open_interest"]
        else:
            row["put_gex"] += _gex_value(c["gamma"], c["open_interest"], spot, -1)
            row["put_oi"] += c["open_interest"]

    strikes = []
    for k in sorted(by_strike):
        if abs(k / spot - 1) > band:
            continue
        r = by_strike[k]
        strikes.append({"strike": k, "call_gex": round(r["call_gex"]), "put_gex": round(r["put_gex"]),
                        "net_gex": round(r["call_gex"] + r["put_gex"]),
                        "call_oi": r["call_oi"], "put_oi": r["put_oi"]})

    above = [s for s in strikes if s["strike"] >= spot] or strikes
    below = [s for s in strikes if s["strike"] <= spot] or strikes
    call_wall = max(above, key=lambda s: s["call_gex"])["strike"] if above else None
    put_wall = min(below, key=lambda s: s["put_gex"])["strike"] if below else None
    net = sum(s["net_gex"] for s in strikes)
    flip = find_gamma_flip(spot, contracts) if contracts else None

    if net >= 0:
        regime_ko = "양(+)의 감마: 딜러가 주가 변동을 상쇄하는 방향으로 헤지 → 변동성 축소·박스권 경향"
    else:
        regime_ko = "음(-)의 감마: 딜러 헤지가 주가 움직임을 증폭 → 급등락(변동성 확대) 위험"
    return {
        "spot": spot,
        "net_gex": round(net),
        "regime": "positive" if net >= 0 else "negative",
        "regime_explained": regime_ko,
        "call_wall": call_wall,
        "put_wall": put_wall,
        "gamma_flip": flip,
        "levels_explained": {
            "call_wall": "콜 월: 콜 감마가 가장 큰 행사가. 딜러 매도 헤지가 몰려 핵심 저항선 역할",
            "put_wall": "풋 월: 풋 감마가 가장 큰 행사가. 딜러 매수 헤지가 몰려 핵심 지지선 역할",
            "gamma_flip": "감마 플립: 이 가격 위에서는 변동성이 줄고, 아래로 내려가면 변동성이 커지기 쉬운 경계",
        },
        "strikes": strikes,
        "unit": "USD per 1% move",
    }
