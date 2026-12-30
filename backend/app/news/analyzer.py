"""Zero-cost news impact analysis.

Order: local Ollama -> Google Gemini free tier -> FinBERT (only if installed and USE_FINBERT=1)
-> built-in financial keyword scoring. The last one always works, offline included.

Output for every item:
  direction: bullish | bearish | neutral      iv_impact: expand | contract | neutral
  sentiment: -1..1    impact_score: 0..100     summary_ko: 3 short Korean lines    engine: which one ran
"""
import json
import logging
import os
import re
import time
from typing import Dict, List, Optional

import httpx

from .. import config

log = logging.getLogger(__name__)

_availability: Dict[str, float] = {}  # engine -> timestamp it was last seen down


def _down_recently(engine: str, cooldown: float = 600) -> bool:
    return time.time() - _availability.get(engine, 0) < cooldown


def _mark_down(engine: str) -> None:
    _availability[engine] = time.time()


PROMPT = """You are a sell-side options strategist explaining news to a beginner Korean retail investor.
Ticker: {ticker}
Headline: {title}
Source: {source}

Judge the likely short-term effect on the stock and on its options implied volatility (IV).
Reply with JSON only, no prose:
{{"direction": "bullish|bearish|neutral",
  "iv_impact": "expand|contract|neutral",
  "sentiment": number between -1 and 1,
  "impact_score": integer 0-100 (how much this matters for the price),
  "summary_ko": ["3 short lines in Korean: 1) what happened 2) why it moves the stock 3) what it means for options/IV"]}}"""


def _validate(d: dict, engine: str) -> Optional[dict]:
    try:
        direction = d.get("direction", "neutral")
        iv = d.get("iv_impact", "neutral")
        if direction not in ("bullish", "bearish", "neutral") or iv not in ("expand", "contract", "neutral"):
            return None
        summary = d.get("summary_ko") or []
        if isinstance(summary, str):
            summary = [s for s in re.split(r"\n+", summary) if s.strip()]
        summary = [str(s).strip() for s in summary][:3]
        if not summary:
            return None
        return {"direction": direction, "iv_impact": iv,
                "sentiment": max(-1.0, min(1.0, float(d.get("sentiment", 0)))),
                "impact_score": int(max(0, min(100, float(d.get("impact_score", 50))))),
                "summary_ko": summary, "engine": engine}
    except (TypeError, ValueError):
        return None


def _extract_json(text: str) -> Optional[dict]:
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return None


def ollama(item: dict) -> Optional[dict]:
    if _down_recently("ollama"):
        return None
    try:
        resp = httpx.post(f"{config.OLLAMA_URL}/api/generate", timeout=60.0, json={
            "model": config.OLLAMA_MODEL, "stream": False, "format": "json",
            "prompt": PROMPT.format(ticker=item.get("ticker") or "MACRO", title=item["title"],
                                    source=item.get("source", ""))})
        resp.raise_for_status()
        return _validate(_extract_json(resp.json().get("response", "")) or {}, "ollama")
    except Exception as exc:
        log.info("ollama unavailable: %s", exc)
        _mark_down("ollama")
        return None


def gemini(item: dict) -> Optional[dict]:
    if not config.GEMINI_API_KEY or _down_recently("gemini"):
        return None
    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{config.GEMINI_MODEL}:generateContent"
        resp = httpx.post(url, timeout=30.0, headers={"x-goog-api-key": config.GEMINI_API_KEY}, json={
            "contents": [{"parts": [{"text": PROMPT.format(ticker=item.get("ticker") or "MACRO",
                                                           title=item["title"], source=item.get("source", ""))}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2}})
        if resp.status_code == 429:  # free-tier quota hit: back off
            _mark_down("gemini")
            return None
        resp.raise_for_status()
        text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
        return _validate(_extract_json(text) or {}, "gemini")
    except Exception as exc:
        log.info("gemini unavailable: %s", exc)
        _mark_down("gemini")
        return None


_finbert = None


def finbert(item: dict) -> Optional[dict]:
    global _finbert
    if os.environ.get("USE_FINBERT") != "1":
        return None
    try:
        if _finbert is None:
            from transformers import pipeline  # optional heavy dependency

            _finbert = pipeline("text-classification", model="ProsusAI/finbert")
        res = _finbert(item["title"][:512])[0]
    except Exception as exc:
        log.info("finbert unavailable: %s", exc)
        return None
    label = res["label"].lower()
    sentiment = res["score"] if label == "positive" else -res["score"] if label == "negative" else 0.0
    kw = keyword(item)  # reuse keyword rules for IV impact and the Korean summary
    direction = "bullish" if sentiment > 0.2 else "bearish" if sentiment < -0.2 else "neutral"
    kw.update({"direction": direction, "sentiment": round(sentiment, 3), "engine": "finbert"})
    kw["summary_ko"][1] = _direction_line(direction, [])
    return kw


# ---------- keyword fallback ----------

BULLISH = {
    "beat": 2, "beats": 2, "tops": 2, "record": 1.5, "upgrade": 2, "upgraded": 2, "raises": 1.5, "raised": 1.5,
    "surge": 1.5, "surges": 1.5, "soar": 1.5, "soars": 1.5, "jumps": 1.2, "rally": 1.2, "rallies": 1.2,
    "rise": 1, "rises": 1, "gains": 1, "climbs": 1, "raise price target": 2, "raises price target": 2,
    "boosts": 1, "accelerates": 1,
    "outperform": 1.5, "buy rating": 2, "strong demand": 1.5, "partnership": 1, "deal": 0.8, "approval": 1.5,
    "approved": 1.5, "launch success": 2, "successful launch": 2, "buyback": 1.5, "dividend increase": 1.5,
    "rate cut": 1.5, "cuts rates": 1.5, "cooling inflation": 1.2, "price target raised": 2, "growth": 0.6,
    "wins contract": 1.8, "contract win": 1.8, "all-time high": 1.5,
}
BEARISH = {
    "miss": 2, "misses": 2, "downgrade": 2, "downgraded": 2, "cuts guidance": 2.5, "lowers guidance": 2.5,
    "plunge": 1.8, "plunges": 1.8, "falls": 1, "drops": 1, "slump": 1.5, "tumbles": 1.5, "sell-off": 1.5,
    "lawsuit": 1.5, "probe": 1.5, "investigation": 1.5, "antitrust": 1.5, "recall": 1.5, "layoffs": 1,
    "tariff": 1.2, "tariffs": 1.2, "ban": 1.5, "export restrictions": 2, "rate hike": 1.5, "hot inflation": 1.5,
    "explosion": 2, "launch failure": 2.5, "scrubbed": 1, "delay": 1, "delayed": 1, "underperform": 1.5,
    "sell rating": 2, "price target cut": 2, "warning": 1, "recession": 1.5, "shutdown": 1.2,
    "weaknesses": 1.5, "scrutiny": 1.2, "crisis": 1.5, "uncertainty": 0.8, "cuts price target": 2,
}
IV_EXPAND = ["earnings", "fomc", "fed decision", "cpi", "jobs report", "payrolls", "guidance", "investigation",
             "lawsuit", "launch", "ipo", "lockup", "tariff", "election", "fda", "antitrust", "merger",
             "acquisition", "ahead of", "upcoming", "next week", "shutdown"]
IV_CONTRACT = ["reported", "results", "after earnings", "post-earnings", "deal closes", "completed",
               "resolved", "settles", "settlement", "ceasefire", "eases"]
HIGH_IMPACT = ["earnings", "guidance", "fomc", "federal reserve", "cpi", "sec", "8-k", "acquisition", "merger",
               "downgrade", "upgrade", "launch", "tariff", "export"]

TICKER_KO = {"SPY": "S&P 500", "NVDA": "엔비디아", "AAPL": "애플", "AMZN": "아마존", "SPCX": "스페이스X",
             "MSFT": "마이크로소프트", "AMD": "AMD", "META": "메타", "ORCL": "오라클", "NFLX": "넷플릭스",
             "QQQ": "나스닥 100", "IWM": "미국 소형주", "MU": "마이크론", "TSLA": "테슬라"}


def _hits(text: str, lexicon: Dict[str, float]) -> List[str]:
    return [w for w in lexicon if re.search(rf"\b{re.escape(w)}\b", text)]


def _direction_line(direction: str, words: List[str]) -> str:
    clue = f" (핵심 단어: {', '.join(words[:3])})" if words else ""
    return {"bullish": f"긍정적 재료로 해석되어 주가에 상승 압력이 될 가능성이 큽니다{clue}",
            "bearish": f"부정적 재료로 해석되어 주가에 하락 압력이 될 가능성이 큽니다{clue}",
            "neutral": f"주가 방향에 미치는 영향은 제한적인 중립 뉴스로 보입니다{clue}"}[direction]


def keyword(item: dict) -> dict:
    text = item["title"].lower()
    bull, bear = _hits(text, BULLISH), _hits(text, BEARISH)
    raw = sum(BULLISH[w] for w in bull) - sum(BEARISH[w] for w in bear)
    sentiment = max(-1.0, min(1.0, raw / 3.0))
    direction = "bullish" if sentiment > 0.15 else "bearish" if sentiment < -0.15 else "neutral"

    expand = [w for w in IV_EXPAND if w in text]
    contract = [w for w in IV_CONTRACT if w in text]
    iv_impact = "expand" if len(expand) > len(contract) else "contract" if contract else "neutral"
    high = [w for w in HIGH_IMPACT if re.search(rf"\b{re.escape(w)}\b", text)]
    impact = 25 + 12 * len(bull + bear) + 10 * len(high)
    if item.get("category") == "filing":
        impact += 10
    if item.get("category") == "macro":
        impact += 5

    who = TICKER_KO.get(item.get("ticker") or "", "시장 전반(매크로)")
    iv_line = {"expand": "이벤트성 재료라 결과가 나오기 전까지 옵션 IV(프리미엄)가 오를 수 있습니다",
               "contract": "불확실성이 해소되는 재료라 IV가 내려가며 옵션 프리미엄이 줄어들 수 있습니다 (IV Crush)",
               "neutral": "옵션 IV에 미치는 영향은 크지 않을 것으로 보입니다"}[iv_impact]
    return {
        "direction": direction,
        "iv_impact": iv_impact,
        "sentiment": round(sentiment, 3),
        "impact_score": int(min(100, impact)),
        "summary_ko": [f"[{who}] {item['title']}", _direction_line(direction, bull + bear), iv_line],
        "engine": "keyword",
    }


def analyze(item: dict, allow_llm: bool = True) -> dict:
    if allow_llm:
        for engine in (ollama, gemini, finbert):
            res = engine(item)
            if res:
                return res
    return keyword(item)


def engines_status() -> Dict[str, str]:
    status = {}
    try:
        httpx.get(f"{config.OLLAMA_URL}/api/tags", timeout=1.0).raise_for_status()
        status["ollama"] = "available"
    except Exception:
        status["ollama"] = "unavailable"
    status["gemini"] = "configured" if config.GEMINI_API_KEY else "no_api_key"
    status["finbert"] = "enabled" if os.environ.get("USE_FINBERT") == "1" else "disabled"
    status["keyword"] = "available"
    return status
