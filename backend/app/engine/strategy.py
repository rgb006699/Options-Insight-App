"""Strategy builder, P&L simulation (curve + heatmap), risk metrics and recommendation scoring.

Leg format (shared with the API):
  {"type": "call"|"put"|"stock", "side": "long"|"short", "strike": float|null,
   "expiration": "YYYY-MM-DD"|null, "quantity": int, "premium": float (per share), "iv": float|null}
Contracts are 100 shares; stock legs use quantity in shares.
"""
import math
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

from .. import config
from ..data import provider
from . import black_scholes as bs
from . import distribution
from . import plain_english

MULT = 100


# ---------- valuation ----------

def _sign(leg: dict) -> int:
    return 1 if leg["side"] == "long" else -1


def _units(leg: dict) -> int:
    return leg["quantity"] * (1 if leg["type"] == "stock" else MULT)


def entry_cost(legs: List[dict]) -> float:
    """Net debit (>0) or credit (<0) paid to open, in dollars."""
    return sum(_sign(l) * l["premium"] * _units(l) for l in legs)


def leg_value(leg: dict, spot: float, at: datetime, iv_shift: float = 0.0) -> float:
    if leg["type"] == "stock":
        return spot
    T = provider.years_to_expiry(leg["expiration"], at)
    iv = max((leg.get("iv") or 0.3) + iv_shift, 0.01)
    return bs.price(leg["type"], spot, leg["strike"], T, config.RISK_FREE_RATE, iv)


def position_value(legs: List[dict], spot: float, at: datetime, iv_shift: float = 0.0) -> float:
    return sum(_sign(l) * leg_value(l, spot, at, iv_shift) * _units(l) for l in legs)


def pnl(legs: List[dict], spot: float, at: datetime, iv_shift: float = 0.0) -> float:
    return position_value(legs, spot, at, iv_shift) - entry_cost(legs)


def position_greeks(legs: List[dict], spot: float, at: Optional[datetime] = None) -> Dict[str, float]:
    at = at or provider.now_utc()
    tot = {"delta": 0.0, "gamma": 0.0, "theta": 0.0, "vega": 0.0}
    for l in legs:
        if l["type"] == "stock":
            tot["delta"] += _sign(l) * l["quantity"]
            continue
        T = provider.years_to_expiry(l["expiration"], at)
        g = bs.greeks(l["type"], spot, l["strike"], T, config.RISK_FREE_RATE, l.get("iv") or 0.3)
        for k in tot:
            tot[k] += _sign(l) * g[k] * _units(l)
    return {k: round(v, 4) for k, v in tot.items()}


def first_expiration(legs: List[dict]) -> str:
    return min(l["expiration"] for l in legs if l["type"] != "stock")


# ---------- analysis ----------

def _price_grid(spot: float, iv: float, days: float, points: int = 121) -> List[float]:
    span = max(0.15, min(0.6, 3.5 * iv * math.sqrt(max(days, 1) / 365)))
    lo, hi = spot * (1 - span), spot * (1 + span)
    return [lo + (hi - lo) * i / (points - 1) for i in range(points)]


def leg_odds(legs: List[dict], expiration: str, implied: distribution.Dist,
             hist: Optional[distribution.Dist]) -> List[dict]:
    """In-the-money and touch probabilities for the option legs that expire at `expiration`."""
    out = []
    for l in legs:
        if l["type"] == "stock" or l["expiration"] != expiration:
            continue
        k = l["strike"]
        itm = lambda d: d.prob_above(k) if l["type"] == "call" else d.prob_below(k)
        out.append({"type": l["type"], "side": l["side"], "strike": k, "itm": round(itm(implied), 4),
                    "itm_history": round(itm(hist), 4) if hist else None, "touch": round(implied.touch(k), 4)})
    return out


def ev_signal(ev: float, cost: float, legs: List[dict], dist: distribution.Dist) -> str:
    """"positive"/"negative" only when EV, net of interest on the money tied up, exceeds the model's own pricing
    error on these option legs; otherwise "none"."""
    if dist.reprice_error_pct is None:
        return "none"
    contracts = sum(l["quantity"] for l in legs if l["type"] != "stock")
    noise = dist.reprice_error_pct / 100 * dist.spot * MULT * contracts
    edge = ev - cost * (math.exp(config.RISK_FREE_RATE * dist.T) - 1)
    return "none" if abs(edge) <= noise else "positive" if edge > 0 else "negative"


def analyze(legs: List[dict], spot: float, ref_iv: Optional[float] = None, heatmap_cols: int = 8,
            heatmap_rows: int = 21, implied: Optional[distribution.Dist] = None,
            hist: Optional[distribution.Dist] = None) -> dict:
    now = provider.now_utc()
    exp = first_expiration(legs)
    exp_dt = provider.expiry_datetime(exp)
    T = provider.years_to_expiry(exp, now)
    days = max(T * 365, 0.0)
    ivs = [l["iv"] for l in legs if l["type"] != "stock" and l.get("iv")]
    iv = ref_iv or (sum(ivs) / len(ivs) if ivs else 0.3)

    grid = _price_grid(spot, iv, days)
    at_exp = [pnl(legs, s, exp_dt) for s in grid]
    today = [pnl(legs, s, now) for s in grid]

    # Breakevens: zero crossings of the expiry curve
    breakevens = []
    for i in range(1, len(grid)):
        a, b = at_exp[i - 1], at_exp[i]
        if (a < 0) != (b < 0):
            breakevens.append(round(grid[i - 1] + (grid[i] - grid[i - 1]) * (-a) / (b - a), 2))

    # Max profit / loss with unlimited detection from the slope at the grid ends
    far_hi = pnl(legs, spot * 5, exp_dt)
    far_lo = pnl(legs, 0.01, exp_dt)
    # payoff kinks sit exactly at the strikes, so evaluate there too
    at_strikes = [pnl(legs, l["strike"], exp_dt) for l in legs if l["type"] != "stock"]
    max_profit = max(at_exp + at_strikes + [far_lo])
    max_loss = min(at_exp + at_strikes + [far_lo])
    unlimited_profit = far_hi > max_profit + 1
    unlimited_loss = far_hi < max_loss - 1
    if not unlimited_profit:
        max_profit = max(max_profit, far_hi)
    if not unlimited_loss:
        max_loss = min(max_loss, far_hi)

    # Probability of profit & expected value from the distribution at expiry
    flat = distribution.lognormal(spot, iv, T)
    main = implied or flat

    def at_expiry(s: float) -> float:
        return pnl(legs, s, exp_dt)

    pop, ev = main.profit(at_expiry)
    pop_flat = flat.profit(at_expiry)[0] if main is not flat else pop
    pop_hist, ev_hist = hist.profit(at_expiry) if hist else (None, None)

    # Heatmap: price rows x date columns
    cols = max(2, heatmap_cols)
    dates = [now + (exp_dt - now) * (i / (cols - 1)) for i in range(cols)]
    row_prices = _price_grid(spot, iv, days, points=heatmap_rows)
    heat = [[round(pnl(legs, s, d)) for d in dates] for s in reversed(row_prices)]

    greeks = position_greeks(legs, spot, now)
    cost = entry_cost(legs)
    return {
        "spot": spot,
        "expiration": exp,
        "days_to_expiry": round(days, 2),
        "net_cost": round(cost, 2),
        "cost_type": "debit" if cost > 0 else "credit",
        "max_profit": None if unlimited_profit else round(max_profit, 2),
        "max_loss": None if unlimited_loss else round(max_loss, 2),
        "unlimited_profit": unlimited_profit,
        "unlimited_loss": unlimited_loss,
        "breakevens": breakevens,
        "probability_of_profit": round(pop, 4),
        "expected_value": round(ev, 2),
        "expected_value_signal": ev_signal(ev, cost, legs, main),
        "probability_model": main.model,
        "probability_flat": round(pop_flat, 4),
        "probability_history": None if pop_hist is None else round(pop_hist, 4),
        "expected_value_history": None if ev_hist is None else round(ev_hist, 2),
        "leg_odds": leg_odds(legs, exp, main, hist),
        "greeks": greeks,
        "greeks_explained": plain_english.greeks_explained(greeks),
        "curve": [{"price": round(s, 2), "pnl_expiry": round(a, 2), "pnl_today": round(t, 2)}
                  for s, a, t in zip(grid, at_exp, today)],
        "heatmap": {
            "prices": [round(s, 2) for s in reversed(row_prices)],
            "dates": [d.astimezone(provider.NY).date().isoformat() for d in dates],
            "pnl": heat,
        },
    }


# ---------- strategy construction ----------

def _pick(rows: List[dict], target_delta: float) -> dict:
    return min(rows, key=lambda c: abs(abs(c["delta"]) - target_delta))


def _leg(c: dict, side: str, qty: int = 1) -> dict:
    return {"type": c["type"], "side": side, "strike": c["strike"], "expiration": c["expiration"],
            "quantity": qty, "premium": c["mark"], "iv": c["iv"]}


def _wing(rows: List[dict], short: dict, direction: int, width: float) -> Optional[dict]:
    """Protective leg about `width` dollars beyond the short strike (direction +1 = higher)."""
    beyond = [c for c in rows if (c["strike"] - short["strike"]) * direction > 0]
    if not beyond:
        return None
    target = short["strike"] + direction * width
    return min(beyond, key=lambda c: abs(c["strike"] - target))


def _wing_width(spot: float) -> float:
    """Spread width of roughly 2% of the stock price (e.g. ~$15 on SPY, ~$2.5 on a $130 stock)."""
    return max(1.0, spot * 0.02)


CREDIT_KEYS = {"bull_put_credit_spread", "bear_call_credit_spread", "iron_condor", "cash_secured_put"}
DEBIT_VERTICALS = {"bull_call_spread", "bear_put_spread"}


def _sane(key: str, legs: List[dict]) -> bool:
    """Drop combinations whose quoted prices are impossible (stale after-hours quotes)."""
    cost = entry_cost(legs)
    if key in CREDIT_KEYS:
        if cost >= 0:
            return False
        if key != "cash_secured_put":
            strikes = sorted(l["strike"] for l in legs)
            max_width = max(b - a for a, b in zip(strikes, strikes[1:])) if key != "iron_condor" else \
                max(strikes[1] - strikes[0], strikes[3] - strikes[2])
            return -cost < max_width * MULT
    if key in DEBIT_VERTICALS:
        width = abs(legs[0]["strike"] - legs[1]["strike"])
        return 0 < cost < width * MULT
    return True


def build_candidates(chain: dict) -> Dict[str, Tuple[List[dict], dict]]:
    """Return {key: (legs, meta)} for every strategy we can build from this chain."""
    calls = [c for c in chain["calls"] if c["mark"] > 0]
    puts = [c for c in chain["puts"] if c["mark"] > 0]
    spot = chain["spot"]
    out: Dict[str, Tuple[List[dict], dict]] = {}
    if not calls or not puts:
        return out

    atm_call, atm_put = _pick(calls, 0.5), _pick(puts, 0.5)
    out["long_call"] = ([_leg(atm_call, "long")], {})
    out["long_put"] = ([_leg(atm_put, "long")], {})

    c30 = _pick(calls, 0.30)
    if c30["strike"] > atm_call["strike"]:
        out["bull_call_spread"] = ([_leg(atm_call, "long"), _leg(c30, "short")], {})
    p30 = _pick(puts, 0.30)
    if p30["strike"] < atm_put["strike"]:
        out["bear_put_spread"] = ([_leg(atm_put, "long"), _leg(p30, "short")], {})

    width = _wing_width(spot)
    wing_p = _wing(puts, p30, -1, width)
    if wing_p:
        out["bull_put_credit_spread"] = ([_leg(p30, "short"), _leg(wing_p, "long")], {})
    wing_c = _wing(calls, c30, +1, width)
    if wing_c:
        out["bear_call_credit_spread"] = ([_leg(c30, "short"), _leg(wing_c, "long")], {})

    c20, p20 = _pick(calls, 0.20), _pick(puts, 0.20)
    c10, p10 = _wing(calls, c20, +1, width), _wing(puts, p20, -1, width)
    if c10 and p10 and p20["strike"] < spot < c20["strike"]:
        out["iron_condor"] = ([_leg(p10, "long"), _leg(p20, "short"), _leg(c20, "short"), _leg(c10, "long")], {})

    stock = {"type": "stock", "side": "long", "strike": None, "expiration": None, "quantity": 100,
             "premium": spot, "iv": None}
    out["covered_call"] = ([stock, _leg(c30, "short")], {})
    out["cash_secured_put"] = ([_leg(p30, "short")], {"collateral": round(p30["strike"] * MULT, 2)})
    out["long_straddle"] = ([_leg(atm_call, "long"), _leg(atm_put, "long")], {})
    return {k: v for k, v in out.items() if _sane(k, v[0])}


# direction: +1 bullish, -1 bearish, 0 neutral, "vol" = needs a big move. vega: +1 long vol, -1 short vol
PROFILES = {
    "long_call": {"name": "Long Call", "name_ko": "콜 매수", "direction": 1, "vega": 1,
                  "summary_ko": "주가 상승에 베팅. 손실은 지불한 프리미엄으로 제한, 이익은 무제한"},
    "long_put": {"name": "Long Put", "name_ko": "풋 매수", "direction": -1, "vega": 1,
                 "summary_ko": "주가 하락에 베팅. 손실은 프리미엄으로 제한"},
    "bull_call_spread": {"name": "Bull Call Spread", "name_ko": "강세 콜 스프레드", "direction": 1, "vega": 1,
                         "summary_ko": "콜을 사고 더 높은 행사가 콜을 팔아 비용을 낮춘 상승 베팅 (이익·손실 모두 제한)"},
    "bear_put_spread": {"name": "Bear Put Spread", "name_ko": "약세 풋 스프레드", "direction": -1, "vega": 1,
                        "summary_ko": "풋을 사고 더 낮은 행사가 풋을 팔아 비용을 낮춘 하락 베팅"},
    "bull_put_credit_spread": {"name": "Bull Put Credit Spread", "name_ko": "강세 풋 크레딧 스프레드",
                               "direction": 1, "vega": -1,
                               "summary_ko": "풋을 팔고 더 낮은 풋을 사서 보험. 주가가 행사가 위에 머물면 받은 프리미엄이 수익"},
    "bear_call_credit_spread": {"name": "Bear Call Credit Spread", "name_ko": "약세 콜 크레딧 스프레드",
                                "direction": -1, "vega": -1,
                                "summary_ko": "콜을 팔고 더 높은 콜을 사서 보험. 주가가 행사가 아래에 머물면 프리미엄이 수익"},
    "iron_condor": {"name": "Iron Condor", "name_ko": "아이언 콘도르", "direction": 0, "vega": -1,
                    "summary_ko": "주가가 일정 범위(박스권) 안에 머물면 수익. 고IV 횡보장에 적합"},
    "covered_call": {"name": "Covered Call", "name_ko": "커버드 콜", "direction": 0.5, "vega": -1,
                     "summary_ko": "주식 100주 보유 + 콜 매도로 월세처럼 프리미엄 수취. 상승 이익은 행사가까지 제한"},
    "cash_secured_put": {"name": "Cash-Secured Put", "name_ko": "현금 담보 풋 매도", "direction": 0.5, "vega": -1,
                         "summary_ko": "원하는 가격에 주식을 살 현금을 담보로 풋 매도. 안 떨어지면 프리미엄 수익"},
    "long_straddle": {"name": "Long Straddle", "name_ko": "롱 스트래들", "direction": "vol", "vega": 1,
                      "summary_ko": "방향과 무관하게 큰 변동에 베팅. 저IV에서 큰 이벤트를 앞둘 때 사용"},
}


def market_view(closes: List[float], news_sentiment: Optional[float]) -> dict:
    """Combine price trend and news sentiment into a directional score in [-1, 1]."""
    trend = 0.0
    if len(closes) >= 50:
        sma20 = sum(closes[-20:]) / 20
        sma50 = sum(closes[-50:]) / 50
        ret20 = closes[-1] / closes[-21] - 1
        trend = max(-1.0, min(1.0, (sma20 / sma50 - 1) * 20 + ret20 * 5))
    news = news_sentiment if news_sentiment is not None else 0.0
    score = 0.6 * trend + 0.4 * news
    outlook = "bullish" if score > 0.2 else "bearish" if score < -0.2 else "neutral"
    return {"trend_score": round(trend, 3), "news_score": round(news, 3), "direction_score": round(score, 3),
            "outlook": outlook}


def score_strategy(key: str, analysis: dict, view: dict, iv_regime: str, earnings_warning: bool) -> Tuple[int, List[str]]:
    prof = PROFILES[key]
    reasons: List[str] = []
    s = 50.0
    d = view["direction_score"]
    direction = prof["direction"]

    if direction == "vol":
        fit = 0.6 - abs(d)  # wants no strong lean, just movement
        s += 10 * fit
    else:
        if view["outlook"] == "neutral":
            fit = 1 - abs(direction) * 1.2
        else:
            fit = direction * (1 if d > 0 else -1)
        s += 18 * fit
        if fit > 0.3:
            reasons.append(f"현재 시장 판단({_outlook_ko(view['outlook'])})과 전략 방향이 일치")
        elif fit < -0.3:
            reasons.append(f"현재 시장 판단({_outlook_ko(view['outlook'])})과 전략 방향이 반대")

    if iv_regime == "high":
        s += 12 * (-prof["vega"])
        reasons.append("IV가 높아 옵션이 비쌈 → 매도(크레딧) 전략 유리" if prof["vega"] < 0
                       else "IV가 높아 옵션 매수 비용이 큼 → 불리")
    elif iv_regime == "low":
        s += 12 * prof["vega"]
        reasons.append("IV가 낮아 옵션이 쌈 → 매수(데빗) 전략 유리" if prof["vega"] > 0
                       else "IV가 낮아 받는 프리미엄이 적음 → 매도 전략 매력 감소")

    if earnings_warning:
        if prof["vega"] > 0 and key != "long_straddle":
            s -= 12
            reasons.append("⚠️ 실적 발표 임박: 발표 직후 IV 급락(IV Crush)으로 매수 포지션 가치가 깎일 위험")
        elif prof["vega"] < 0:
            s += 8
            reasons.append("실적 발표 임박: 부풀려진 IV를 파는 매도/스프레드 전략에 가중치")

    pop = analysis["probability_of_profit"]
    s += (pop - 0.5) * 20
    if analysis["max_loss"] is None:
        s -= 10
        reasons.append("최대 손실이 무제한 → 초보자에게 위험")
    if analysis["expected_value_signal"] == "positive":
        s += 5
    return int(max(1, min(99, round(s)))), reasons


def _outlook_ko(o: str) -> str:
    return {"bullish": "강세", "bearish": "약세", "neutral": "중립/횡보"}[o]


def scenarios(key: str, analysis: dict) -> dict:
    credit = analysis["cost_type"] == "credit"
    if credit:
        entry = "IV가 높고 주가가 예상 범위 안에 머물 것으로 볼 때 진입"
        exit_ = ("받은 프리미엄의 50% 이익이 나면 조기 청산, 손실이 받은 프리미엄의 2배에 이르면 손절, "
                 "만기 21일 전후로 포지션 정리 검토")
    else:
        entry = "IV가 낮고 예상 방향으로의 움직임이 뚜렷할 때 진입"
        exit_ = "지불한 금액의 +50~100% 이익에서 일부/전부 청산, -50% 손실 시 손절, 만기 1주 전 시간가치 급감 전에 정리"
    if key == "covered_call":
        exit_ = "주가가 행사가 근처까지 오르면 롤오버(만기 연장) 검토, 주가 급락 시 주식 손실에 유의"
    return {"entry": entry, "exit": exit_}


def recommend(chain: dict, closes: List[float], news_sentiment: Optional[float], iv_regime: str,
              earnings_warning: bool, ref_iv: Optional[float] = None,
              implied: Optional[distribution.Dist] = None, hist: Optional[distribution.Dist] = None) -> dict:
    view = market_view(closes, news_sentiment)
    cards = []
    for key, (legs, meta) in build_candidates(chain).items():
        a = analyze(legs, chain["spot"], ref_iv, heatmap_cols=6, heatmap_rows=15, implied=implied, hist=hist)
        score, reasons = score_strategy(key, a, view, iv_regime, earnings_warning)
        prof = PROFILES[key]
        cards.append({
            "key": key, "name": prof["name"], "name_ko": prof["name_ko"], "summary_ko": prof["summary_ko"],
            "score": score, "reasons": reasons, "legs": legs, "meta": meta,
            "metrics": {k: a[k] for k in ("net_cost", "cost_type", "max_profit", "max_loss", "unlimited_profit",
                                          "unlimited_loss", "breakevens", "probability_of_profit",
                                          "expected_value", "greeks", "greeks_explained", "days_to_expiry",
                                          "expected_value_signal", "probability_model", "probability_flat", "probability_history",
                                          "expected_value_history", "leg_odds")},
            "curve": a["curve"][::4],
            "scenarios": scenarios(key, a),
        })
    cards.sort(key=lambda c: c["score"], reverse=True)
    return {"view": view, "iv_regime": iv_regime, "earnings_warning": earnings_warning,
            "expiration": chain["expiration"], "strategies": cards}


def pick_strategy_expiration(expirations: List[str]) -> Optional[str]:
    """Prefer 14-45 DTE (theta/gamma balance); otherwise the furthest available within the window."""
    if not expirations:
        return None
    ranked = sorted(expirations, key=lambda e: (not 14 <= provider.days_to_expiry(e) <= 45,
                                                -provider.days_to_expiry(e)))
    return ranked[0]
