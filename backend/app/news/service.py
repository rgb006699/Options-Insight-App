"""Hourly news job, storage and per-ticker sentiment aggregation."""
import json
import logging
import threading
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from .. import config, db
from . import analyzer, collector

log = logging.getLogger(__name__)
_run_lock = threading.Lock()
last_run: dict = {"started_at": None, "finished_at": None, "collected": 0, "new": 0, "errors": {},
                  "source": None}

SAMPLE_HEADLINES = [
    ("NVDA", "ticker", "Nvidia shares rise after analysts raise price target on strong data center demand"),
    ("AAPL", "ticker", "Apple faces EU antitrust investigation over App Store rules"),
    ("AMZN", "ticker", "Amazon wins contract to expand AWS cloud capacity for federal agencies"),
    ("SPCX", "ticker", "SpaceX schedules next Starship launch window for next week"),
    ("MSFT", "ticker", "Microsoft upgraded to buy as Azure growth accelerates"),
    ("AMD", "ticker", "AMD drops as export restrictions on AI chips tighten"),
    ("META", "ticker", "Meta announces record ad revenue growth and new buyback"),
    ("ORCL", "ticker", "Oracle earnings ahead of next week: options imply a large move"),
    ("NFLX", "ticker", "Netflix subscriber growth tops estimates; shares surge"),
    ("QQQ", "ticker", "Nasdaq 100 climbs as big tech extends gains"),
    ("IWM", "ticker", "Small caps lag as Treasury yields rise"),
    ("MU", "ticker", "Micron raises guidance on strong memory chip demand"),
    ("TSLA", "ticker", "Tesla shares fall after deliveries miss estimates"),
    ("SPY", "ticker", "S&P 500 holds near all-time high ahead of CPI report"),
    (None, "macro", "Fed officials signal possible rate cut at upcoming FOMC meeting"),
    (None, "macro", "CPI report next week expected to show cooling inflation"),
    (None, "macro", "New tariffs on semiconductor imports under review by White House"),
]


def _sample_items() -> List[dict]:
    now = datetime.now(timezone.utc)
    out = []
    for i, (t, cat, title) in enumerate(SAMPLE_HEADLINES):
        item = collector._item(t, cat, f"[샘플] {title}", "", "mock", now - timedelta(minutes=17 * i))
        out.append(item)
    return out


def _store(items: List[dict], allow_llm: bool) -> int:
    new = 0
    llm_budget = config.AI_MAX_ITEMS_PER_RUN
    now = datetime.now(timezone.utc).isoformat()
    with db.connection() as conn:
        existing = {r["id"] for r in conn.execute("SELECT id FROM news")}
    for it in items:
        if it["id"] in existing:
            continue
        use_llm = allow_llm and llm_budget > 0
        analysis = analyzer.analyze(it, allow_llm=use_llm)
        if analysis["engine"] in ("ollama", "gemini"):
            llm_budget -= 1
        with db.connection() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO news(id,ticker,category,title,link,source,published_at,collected_at,analysis)"
                " VALUES (?,?,?,?,?,?,?,?,?)",
                (it["id"], it["ticker"], it["category"], it["title"], it["link"], it["source"],
                 it["published_at"], now, json.dumps(analysis, ensure_ascii=False)))
        new += 1
    return new


def run_news_job(allow_llm: bool = True) -> dict:
    """Collect + analyze. Safe to call from the scheduler and from the API (single-flight)."""
    if not _run_lock.acquire(blocking=False):
        return dict(last_run, status="already_running")
    try:
        last_run.update(started_at=datetime.now(timezone.utc).isoformat(), errors={})
        if config.DATA_MODE == "mock":
            result = {"items": [], "errors": {"all": "mock mode"}}
        else:
            result = collector.collect_all(config.WATCHLIST)
        items = result["items"]
        source = "live"
        if not items and config.DATA_MODE != "live":
            items, source = _sample_items(), "mock"
        new = _store(items, allow_llm)
        last_run.update(finished_at=datetime.now(timezone.utc).isoformat(), collected=len(items), new=new,
                        errors=result["errors"], source=source, status="ok")
        _prune()
        return dict(last_run)
    finally:
        _run_lock.release()


def _prune(days: int = 14) -> None:
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    with db.connection() as conn:
        conn.execute("DELETE FROM news WHERE published_at < ?", (cutoff,))


def _row(r) -> dict:
    return {"id": r["id"], "ticker": r["ticker"], "category": r["category"], "title": r["title"],
            "link": r["link"], "source": r["source"], "published_at": r["published_at"],
            "collected_at": r["collected_at"], "analysis": json.loads(r["analysis"]) if r["analysis"] else None}


def list_news(ticker: Optional[str] = None, category: Optional[str] = None, hours: int = 48,
              limit: int = 50) -> List[dict]:
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
    sql, args = "SELECT * FROM news WHERE published_at >= ?", [cutoff]
    if ticker:
        sql += " AND ticker = ?"
        args.append(ticker)
    if category:
        sql += " AND category = ?"
        args.append(category)
    sql += " ORDER BY published_at DESC LIMIT ?"
    args.append(limit)
    with db.connection() as conn:
        return [_row(r) for r in conn.execute(sql, args)]


def ticker_sentiment(ticker: str, hours: int = 48) -> dict:
    """Impact-weighted sentiment of the ticker's news plus macro news at half weight."""
    items = list_news(ticker, hours=hours, limit=100)
    macro = list_news(category="macro", hours=hours, limit=30)
    num = den = 0.0
    for it, w in [(i, 1.0) for i in items] + [(m, 0.5) for m in macro]:
        a = it["analysis"] or {}
        weight = w * (a.get("impact_score", 50) / 100)
        num += weight * a.get("sentiment", 0)
        den += weight
    score = num / den if den else None
    if score is None:
        label = "neutral"
    else:
        label = "bullish" if score > 0.15 else "bearish" if score < -0.15 else "neutral"
    expand = sum(1 for i in items if (i["analysis"] or {}).get("iv_impact") == "expand")
    return {"score": round(score, 3) if score is not None else None, "label": label,
            "count": len(items), "iv_expand_signals": expand}
