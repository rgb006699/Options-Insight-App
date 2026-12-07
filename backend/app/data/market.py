"""Quotes, price history and earnings dates from yfinance, with mock fallback."""
import math
from datetime import date
from typing import Optional

from .. import config
from . import mock, provider


def _yf():
    import yfinance as yf  # imported lazily so mock mode needs no network stack

    return yf


def _clean(v, nd=2):
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) else round(f, nd)


def get_history(ticker: str, days: int = 260) -> dict:
    def live():
        df = _yf().Ticker(ticker).history(period="2y" if days > 250 else "1y", auto_adjust=False)
        df = df.tail(days)
        return [{"date": idx.date().isoformat(), "open": _clean(r["Open"]), "high": _clean(r["High"]),
                 "low": _clean(r["Low"]), "close": _clean(r["Close"]), "volume": int(r["Volume"] or 0)}
                for idx, r in df.iterrows() if not math.isnan(r["Close"])]

    return provider.fetch(f"history:{ticker}:{days}", 3600, live, lambda: mock.history(ticker, days))


def get_quote(ticker: str) -> dict:
    def live():
        df = _yf().Ticker(ticker).history(period="5d", interval="1d", auto_adjust=False)
        closes = [c for c in df["Close"].tolist() if not math.isnan(c)]
        if len(closes) < 2:
            raise provider.DataUnavailable("not enough quote history")
        last, prev = closes[-1], closes[-2]
        try:  # intraday price when available
            fi = _yf().Ticker(ticker).fast_info
            lp = float(fi["last_price"])
            if lp > 0 and not math.isnan(lp):
                last = lp
        except Exception:
            pass
        return {"price": round(last, 2), "prev_close": round(prev, 2), "change": round(last - prev, 2),
                "change_pct": round((last / prev - 1) * 100, 2), "volume": int(df["Volume"].iloc[-1] or 0)}

    res = provider.fetch(f"quote:{ticker}", config.QUOTE_CACHE_TTL_SEC, live, lambda: mock.quote(ticker))
    res["data"] = dict(res["data"], ticker=ticker, name=config.COMPANY_NAMES.get(ticker, ticker))
    return res


def get_earnings(ticker: str) -> dict:
    """{"date": ISO or None, "days_until": int or None, "warning": bool}."""

    def live():
        cal = _yf().Ticker(ticker).calendar
        dates = []
        if isinstance(cal, dict):
            dates = cal.get("Earnings Date") or []
        today = date.today()
        future = sorted(d for d in dates if isinstance(d, date) and d >= today)
        # ETFs (SPY) legitimately have no earnings; store a sentinel so we do not retry/mock it
        return {"date": future[0].isoformat() if future else None, "checked": True}

    def mock_fn():
        return {"date": mock.earnings_date(ticker), "checked": True}

    res = provider.fetch(f"earnings:{ticker}", config.EARNINGS_CACHE_TTL_SEC, live, mock_fn)
    d: Optional[str] = res["data"].get("date")
    days_until = (date.fromisoformat(d) - date.today()).days if d else None
    warning = days_until is not None and 0 <= days_until <= config.EARNINGS_WARNING_DAYS
    res["data"] = {"date": d, "days_until": days_until, "warning": warning}
    return res
