"""Cache-first fetch with live -> stale cache -> mock fallback, plus market-time helpers."""
import logging
from datetime import date, datetime, time as dtime, timedelta, timezone
from typing import Any, Callable, Dict

from .. import config, db

log = logging.getLogger(__name__)

try:
    from zoneinfo import ZoneInfo

    NY = ZoneInfo("America/New_York")
except Exception:  # pragma: no cover - tzdata missing
    NY = timezone(timedelta(hours=-5))


class DataUnavailable(Exception):
    pass


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def now_ny() -> datetime:
    return now_utc().astimezone(NY)


def is_market_open(at: datetime = None) -> bool:
    t = (at or now_utc()).astimezone(NY)
    if t.weekday() >= 5:
        return False
    return dtime(9, 30) <= t.time() < dtime(16, 0)


def expiry_datetime(expiration: str) -> datetime:
    d = date.fromisoformat(expiration)
    return datetime.combine(d, dtime(16, 0), tzinfo=NY)


def years_to_expiry(expiration: str, at: datetime = None) -> float:
    delta = expiry_datetime(expiration) - (at or now_utc())
    return max(delta.total_seconds(), 0.0) / (365.0 * 24 * 3600)


def days_to_expiry(expiration: str, at: datetime = None) -> int:
    today = (at or now_utc()).astimezone(NY).date()
    return (date.fromisoformat(expiration) - today).days


def fetch(key: str, ttl_sec: float, live_fn: Callable[[], Any], mock_fn: Callable[[], Any]) -> Dict[str, Any]:
    """Return {"data", "source", "as_of"}; source is live | cache | stale_cache | mock."""
    fresh = db.cache_get(key, max_age_sec=ttl_sec)
    if fresh and (config.DATA_MODE != "live" or fresh["source"] == "live"):
        src = "cache" if fresh["source"] == "live" else fresh["source"]
        return {"data": fresh["data"], "source": src, "as_of": _iso(fresh["updated_at"])}

    if config.DATA_MODE == "mock":
        data = mock_fn()
        db.cache_set(key, data, "mock")
        return {"data": data, "source": "mock", "as_of": now_utc().isoformat()}

    try:
        data = live_fn()
        if data is None or (hasattr(data, "__len__") and len(data) == 0):
            raise DataUnavailable(f"empty live response for {key}")
        db.cache_set(key, data, "live")
        return {"data": data, "source": "live", "as_of": now_utc().isoformat()}
    except Exception as exc:  # network errors, rate limits, parsing problems
        log.warning("live fetch failed for %s: %s", key, exc)
        stale = db.cache_get(key)
        if stale and stale["source"] == "live":
            return {"data": stale["data"], "source": "stale_cache", "as_of": _iso(stale["updated_at"])}
        if config.DATA_MODE == "live":
            raise DataUnavailable(str(exc)) from exc
        data = mock_fn()
        db.cache_set(key, data, "mock")
        return {"data": data, "source": "mock", "as_of": now_utc().isoformat()}


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
