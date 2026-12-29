"""Background jobs: hourly news + AI analysis, and a 15-minute market-data cache warm-up."""
import logging
import time

from apscheduler.schedulers.background import BackgroundScheduler

from . import config, services
from .news import service as news

log = logging.getLogger(__name__)
_scheduler = None


def warm_market_cache() -> None:
    for t in config.WATCHLIST:
        try:
            services.watchlist_item(t)
            services.log_forecast(t)
            time.sleep(1.0)  # be gentle with free endpoints
        except Exception as exc:
            log.warning("cache warm-up failed for %s: %s", t, exc)


def start() -> None:
    global _scheduler
    if _scheduler or not config.ENABLE_SCHEDULER:
        return
    _scheduler = BackgroundScheduler(timezone="UTC")
    _scheduler.add_job(news.run_news_job, "interval", minutes=config.NEWS_INTERVAL_MIN, id="news",
                       next_run_time=_soon(5), max_instances=1, coalesce=True)
    _scheduler.add_job(warm_market_cache, "interval", seconds=config.CHAIN_CACHE_TTL_SEC, id="market",
                       next_run_time=_soon(2), max_instances=1, coalesce=True)
    _scheduler.start()
    log.info("scheduler started: news every %s min, market cache every %s s",
             config.NEWS_INTERVAL_MIN, config.CHAIN_CACHE_TTL_SEC)


def stop() -> None:
    global _scheduler
    if _scheduler:
        _scheduler.shutdown(wait=False)
        _scheduler = None


def _soon(seconds: int):
    from datetime import datetime, timedelta, timezone

    return datetime.now(timezone.utc) + timedelta(seconds=seconds)
