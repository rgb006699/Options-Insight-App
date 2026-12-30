"""Free news sources: Yahoo Finance RSS, Google News RSS, Finviz headlines, SEC 8-K Atom, Finnhub free tier.

Every source is best-effort: a failing source is logged and skipped.
"""
import hashlib
import logging
import re
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from typing import Dict, List, Optional
from urllib.parse import quote_plus

import httpx

from .. import config

log = logging.getLogger(__name__)

MACRO_QUERIES = {
    "fed": "FOMC OR \"Federal Reserve\" interest rates",
    "inflation": "CPI OR PCE inflation report stocks",
    "jobs": "jobs report nonfarm payrolls unemployment",
    "policy": "tariffs OR \"White House\" OR Congress stock market",
}

TICKER_QUERIES = {
    "SPY": "S&P 500 stock market",
    "QQQ": "Nasdaq 100 stock market",
    "IWM": "Russell 2000 small cap stocks",
    "SPCX": "SpaceX stock SPCX",
}


def _client() -> httpx.Client:
    return httpx.Client(timeout=10.0, follow_redirects=True, headers={"User-Agent": config.HTTP_USER_AGENT})


def _item(ticker: Optional[str], category: str, title: str, link: str, source: str,
          published: Optional[datetime]) -> dict:
    title = re.sub(r"\s+", " ", unescape(title or "")).strip()
    key = re.sub(r"[^a-z0-9]", "", title.lower())[:120]
    return {
        "id": hashlib.sha1(f"{ticker}|{key}".encode()).hexdigest()[:20],
        "ticker": ticker,
        "category": category,
        "title": title,
        "link": link,
        "source": source,
        "published_at": (published or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat(),
    }


def _parse_date(entry) -> Optional[datetime]:
    for field in ("published", "updated"):
        raw = entry.get(field)
        if raw:
            try:
                return parsedate_to_datetime(raw)
            except Exception:
                try:
                    return datetime.fromisoformat(raw.replace("Z", "+00:00"))
                except Exception:
                    pass
    return None


def _rss(client: httpx.Client, url: str, ticker: Optional[str], category: str, source: str,
         limit: int = 10) -> List[dict]:
    import feedparser

    resp = client.get(url)
    resp.raise_for_status()
    feed = feedparser.parse(resp.content)
    out = []
    for e in feed.entries[:limit]:
        src = source
        if source == "google_news" and e.get("source"):
            src = f"google_news:{e['source'].get('title', '')}"
        out.append(_item(ticker, category, e.get("title", ""), e.get("link", ""), src, _parse_date(e)))
    return out


def yahoo(client, ticker: str) -> List[dict]:
    url = f"https://feeds.finance.yahoo.com/rss/2.0/headline?s={ticker}&region=US&lang=en-US"
    return _rss(client, url, ticker, "ticker", "yahoo_rss")


def google_news(client, query: str, ticker: Optional[str], category: str) -> List[dict]:
    url = f"https://news.google.com/rss/search?q={quote_plus(query + ' when:1d')}&hl=en-US&gl=US&ceid=US:en"
    return _rss(client, url, ticker, category, "google_news", limit=8)


_FINVIZ_LINK = re.compile(r'<a[^>]*class="tab-link-news"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', re.S)


def finviz(client, ticker: str) -> List[dict]:
    resp = client.get(f"https://finviz.com/quote.ashx?t={ticker}",
                      headers={"User-Agent": "Mozilla/5.0 (Macintosh) OptionsInsight/0.1"})
    resp.raise_for_status()
    out = []
    for href, title in _FINVIZ_LINK.findall(resp.text)[:10]:
        out.append(_item(ticker, "ticker", re.sub(r"<[^>]+>", "", title), href, "finviz", None))
    return out


def sec_filings(client, ticker: str) -> List[dict]:
    url = (f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={ticker}"
           "&type=8-K&dateb=&owner=include&count=5&output=atom")
    items = _rss(client, url, ticker, "filing", "sec_edgar", limit=5)
    cutoff = datetime.now(timezone.utc) - timedelta(days=7)
    return [i for i in items if datetime.fromisoformat(i["published_at"]) >= cutoff]


def finnhub(client, ticker: str) -> List[dict]:
    if not config.FINNHUB_API_KEY:
        return []
    today = date.today()
    resp = client.get("https://finnhub.io/api/v1/company-news",
                      params={"symbol": ticker, "from": (today - timedelta(days=2)).isoformat(),
                              "to": today.isoformat()},
                      headers={"X-Finnhub-Token": config.FINNHUB_API_KEY})
    resp.raise_for_status()
    return [_item(ticker, "ticker", n.get("headline", ""), n.get("url", ""), f"finnhub:{n.get('source', '')}",
                  datetime.fromtimestamp(n.get("datetime", 0), tz=timezone.utc))
            for n in resp.json()[:10]]


def collect_all(tickers: List[str]) -> Dict[str, object]:
    """Collect ticker and macro news. Returns {"items": [...], "errors": {source: count}}."""
    items: List[dict] = []
    errors: Dict[str, int] = {}

    def run(name, fn, *args):
        try:
            items.extend(fn(*args))
        except Exception as exc:
            errors[name] = errors.get(name, 0) + 1
            log.info("news source %s failed: %s", name, exc)

    with _client() as client:
        for t in tickers:
            run("yahoo_rss", yahoo, client, t)
            q = TICKER_QUERIES.get(t, f"{config.COMPANY_NAMES.get(t, t)} stock {t}")
            run("google_news", google_news, client, q, t, "ticker")
            run("finviz", finviz, client, t)
            if t not in config.ETFS:
                run("sec_edgar", sec_filings, client, t)
            run("finnhub", finnhub, client, t)
        for _, q in MACRO_QUERIES.items():
            run("google_news_macro", google_news, client, q, None, "macro")

    seen, unique = set(), []
    for i in items:
        if i["title"] and i["id"] not in seen:
            seen.add(i["id"])
            unique.append(i)
    return {"items": unique, "errors": errors}
