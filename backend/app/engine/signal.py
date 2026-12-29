"""One call-vs-put reading per ticker from every chart and data trend in the app.

`call_pct` is the weighted share of signals that lean toward calls, NOT the chance of a profit: over 10 years the
chart signals barely predicted direction (correlation with the next 5-21 days about 0.01). `past_record` reports what
really happened after similar charts, so the two can be shown side by side.
"""
from typing import Dict, List, Optional

import numpy as np

WEIGHTS = {"trend": 0.15, "macd": 0.10, "rsi": 0.10,
           "volume": 0.15, "premium": 0.10, "unusual": 0.15, "gamma": 0.10, "news": 0.15}
CHART = ("trend", "macd", "rsi")
LABELS = {"trend": "주가 추세", "macd": "MACD", "rsi": "RSI", "volume": "콜·풋 거래량", "premium": "콜·풋 거래대금",
          "unusual": "이상 옵션 거래", "gamma": "감마 위치", "news": "AI 뉴스"}
MIN_BARS = 80
HORIZON = 5         # trading days
LEAN = 0.15         # |score| below this counts as neutral
VERDICT = 7         # points away from 50 before one side is called stronger


def _clip(v: float) -> float:
    return max(-1.0, min(1.0, float(v)))


def _ema(v: np.ndarray, n: int) -> np.ndarray:
    out, a = np.empty(len(v)), 2 / (n + 1)
    out[0] = v[0]
    for i in range(1, len(v)):
        out[i] = out[i - 1] + a * (v[i] - out[i - 1])
    return out


def _rolling_mean(v: np.ndarray, n: int) -> np.ndarray:
    out = np.full(len(v), np.nan)
    c = np.concatenate([[0.0], np.cumsum(v)])
    out[n - 1:] = (c[n:] - c[:-n]) / n
    return out


def chart_series(closes: List[float]) -> Optional[Dict[str, np.ndarray]]:
    """Trend, MACD and RSI for every day (each uses only data up to that day). None when history is too short."""
    c = np.asarray(closes, float)
    if len(c) < MIN_BARS:
        return None
    n = len(c)
    ma20, ma50 = _rolling_mean(c, 20), _rolling_mean(c, 50)
    ret20 = np.full(n, np.nan)
    ret20[20:] = c[20:] / c[:-20] - 1
    trend = np.clip((ma20 / ma50 - 1) * 20 + ret20 * 5, -1, 1)     # same formula as strategy.market_view

    line = _ema(c, 12) - _ema(c, 26)
    hist = (line - _ema(line, 9)) / c
    size = np.sqrt(_rolling_mean(hist ** 2, 60))
    macd = np.clip(np.divide(hist, 2 * size, out=np.zeros(n), where=size > 1e-9), -1, 1)

    d = np.diff(c)
    up, down = np.maximum(d, 0), np.maximum(-d, 0)
    rsi = np.full(n, np.nan)
    u, w = up[:14].mean(), down[:14].mean()
    for i in range(14, n):
        if i > 14:
            u, w = (u * 13 + up[i - 1]) / 14, (w * 13 + down[i - 1]) / 14
        rsi[i] = 100 * u / (u + w) if u + w else 50.0
    return {"trend": trend, "macd": macd, "rsi": np.clip((rsi - 50) / 20, -1, 1),
            "ma_gap": ma20 / ma50 - 1, "macd_hist": hist, "rsi_value": rsi}


def _chart_mix(s: Dict[str, np.ndarray]) -> np.ndarray:
    return sum(WEIGHTS[k] * s[k] for k in CHART) / sum(WEIGHTS[k] for k in CHART)


def _side(v: float) -> str:
    return "bullish" if v > LEAN else "bearish" if v < -LEAN else "neutral"


def ticker_signals(closes: List[float], mix: dict, unusual: List[dict], levels: dict, spot: float,
                   news: dict) -> List[dict]:
    """Every signal as {key, label, score -1..1 (+ = calls), lean, detail, weight}; signals without data are left out."""
    out = []

    def add(key: str, score: float, detail: str, lean: Optional[str] = None) -> None:
        score = _clip(score)
        out.append({"key": key, "label": LABELS[key], "score": round(score, 3), "lean": lean or _side(score),
                    "detail": detail, "weight": WEIGHTS[key]})

    s = chart_series(closes)
    if s:
        gap = s["ma_gap"][-1] * 100
        add("trend", s["trend"][-1], f"20일 평균이 50일 평균보다 {abs(gap):.1f}% {'높음' if gap >= 0 else '낮음'}")
        add("macd", s["macd"][-1], "단기 상승 힘이 붙는 중" if s["macd_hist"][-1] >= 0 else "단기 상승 힘이 빠지는 중")
        add("rsi", s["rsi"][-1], f"RSI {s['rsi_value'][-1]:.0f} (50보다 높으면 최근 오른 힘이 더 셈)")
    if mix["pcr_volume"] is not None:
        add("volume", (0.85 - mix["pcr_volume"]) / 0.3, f"거래량 콜 {mix['call_pct']:.0f}% · 풋 {100 - mix['call_pct']:.0f}%",
            mix["sentiment"])       # same label as the put/call badge elsewhere in the app
    money = mix["call_premium"] + mix["put_premium"]
    if money:
        share = mix["call_premium"] / money * 100
        add("premium", (share - 50) / 20, f"거래대금 콜 {share:.0f}% · 풋 {100 - share:.0f}%")
    calls = sum(u["premium"] for u in unusual if u["type"] == "call")
    total = sum(u["premium"] for u in unusual)
    if total:
        add("unusual", (calls / total - 0.5) * 2, f"이상 거래 {len(unusual)}건 금액 중 콜 {calls / total * 100:.0f}%")
    call_wall, put_wall, flip = levels["call_wall"], levels["put_wall"], levels["gamma_flip"]
    if call_wall and put_wall and call_wall > put_wall:
        room = _clip(((call_wall - spot) - (spot - put_wall)) / (call_wall - put_wall))
        text = f"콜 월까지 {abs(call_wall / spot - 1) * 100:.1f}%, 풋 월까지 {abs(put_wall / spot - 1) * 100:.1f}%"
        if flip:
            room = (room + (0.5 if spot >= flip else -0.5)) / 2
            text += f" · 감마 플립 {'위' if spot >= flip else '아래'}"
        add("gamma", room, text)
    if news["score"] is not None:
        add("news", news["score"] / 0.3, f"최근 48시간 뉴스 {news['count']}건", news["label"])
    return out


def combine(signals: List[dict]) -> dict:
    w = sum(s["weight"] for s in signals)
    if not w:
        return {"call_pct": None, "put_pct": None, "verdict": "neutral"}
    call = round(50 + 50 * sum(s["weight"] * s["score"] for s in signals) / w)
    return dict(split(call))


def split(call: int) -> dict:
    return {"call_pct": call, "put_pct": 100 - call,
            "verdict": "bullish" if call >= 50 + VERDICT else "bearish" if call <= 50 - VERDICT else "neutral"}


def past_record(closes: Dict[str, List[float]]) -> dict:
    """How often prices were higher HORIZON trading days later, by what the charts (trend, MACD, RSI) said that day."""
    mixes, ups = [], []
    for c in closes.values():
        s = chart_series(c)
        if not s:
            continue
        c = np.asarray(c, float)
        m = _chart_mix(s)[:-HORIZON]
        ok = ~np.isnan(m)
        mixes.append(m[ok])
        ups.append((c[HORIZON:] > c[:-HORIZON])[ok])
    if not mixes:
        return {"horizon": HORIZON, "n": 0, "base_up_pct": None, "by_lean": {}}
    m, up = np.concatenate(mixes), np.concatenate(ups)
    groups = {"bullish": m > LEAN, "bearish": m < -LEAN, "neutral": np.abs(m) <= LEAN}
    return {"horizon": HORIZON, "n": len(up), "base_up_pct": round(float(up.mean()) * 100, 1),
            "by_lean": {k: {"n": int(g.sum()), "up_pct": round(float(up[g].mean()) * 100, 1)}
                        for k, g in groups.items() if g.sum() >= 100}}


def chart_lean(closes: List[float]) -> Optional[str]:
    s = chart_series(closes)
    return _side(float(_chart_mix(s)[-1])) if s else None
