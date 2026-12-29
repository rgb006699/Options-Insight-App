import threading
from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from .. import config, services
from ..data import market, options_chain, provider
from ..news import analyzer
from ..news import service as news
from .models import PositionCreate, SimulateRequest

router = APIRouter(prefix="/api/v1")


def _ticker(t: str) -> str:
    try:
        return services.check_ticker(t)
    except services.NotFound as e:
        raise HTTPException(404, str(e))


def _call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except services.NotFound as e:
        raise HTTPException(404, str(e))
    except services.BadRequest as e:
        raise HTTPException(422, str(e))
    except provider.DataUnavailable as e:
        raise HTTPException(503, f"data unavailable: {e}")


@router.get("/health")
def health():
    return {"status": "ok", "data_mode": config.DATA_MODE, "market_open": provider.is_market_open(),
            "server_time": provider.now_utc().isoformat(), "ai_engines": analyzer.engines_status(),
            "news_last_run": news.last_run, "watchlist": config.WATCHLIST}


@router.get("/watchlist")
def watchlist():
    return {"items": [_call(services.watchlist_item, t) for t in config.WATCHLIST]}


@router.get("/signals")
def signals():
    return _call(services.call_put_signals)


@router.get("/tickers/{ticker}/overview")
def overview(ticker: str):
    return _call(services.overview, _ticker(ticker))


@router.get("/tickers/{ticker}/history")
def history(ticker: str, days: int = Query(260, ge=20, le=500)):
    t = _ticker(ticker)
    h = _call(market.get_history, t, days)
    return {"ticker": t, "bars": h["data"], "source": h["source"], "as_of": h["as_of"]}


@router.get("/tickers/{ticker}/expirations")
def expirations(ticker: str):
    t = _ticker(ticker)
    e = _call(options_chain.get_expirations, t)
    return {"ticker": t, "expirations": [{"date": d, "dte": provider.days_to_expiry(d)} for d in e["data"]],
            "source": e["source"]}


@router.get("/tickers/{ticker}/chain")
def chain(ticker: str, expiration: Optional[str] = None):
    t = _ticker(ticker)
    exps = _call(options_chain.get_expirations, t)["data"]
    exp = expiration or (exps[0] if exps else None)
    if exp not in exps:
        raise HTTPException(422, f"expiration must be one of {exps}")
    return _call(options_chain.get_chain, t, exp)


@router.get("/tickers/{ticker}/gex")
def gex(ticker: str):
    return _call(services.gex_detail, _ticker(ticker))


@router.get("/tickers/{ticker}/forecast")
def forecast(ticker: str, expiration: Optional[str] = None):
    return _call(services.forecast, _ticker(ticker), expiration)


@router.get("/calibration")
def calibration():
    return _call(services.calibration_report)


@router.get("/tickers/{ticker}/flow")
def ticker_flow(ticker: str):
    return _call(services.flow_detail, _ticker(ticker))


@router.get("/flow/unusual")
def unusual(limit: int = Query(50, ge=1, le=200)):
    return _call(services.unusual_feed, limit)


@router.get("/flow/call-put")
def call_put(top: int = Query(10, ge=1, le=30)):
    return _call(services.call_put_today, top)


@router.get("/tickers/{ticker}/strategies")
def strategies(ticker: str, expiration: Optional[str] = None):
    return _call(services.strategies, _ticker(ticker), expiration)


@router.post("/simulate")
def simulate(req: SimulateRequest):
    t = _ticker(req.ticker)
    return _call(services.simulate, t, [l.model_dump() for l in req.legs], req.spot, req.iv_shift)


@router.get("/news")
def list_news(ticker: Optional[str] = None, category: Optional[str] = Query(None, pattern="^(ticker|macro|filing)$"),
              hours: int = Query(48, ge=1, le=336), limit: int = Query(50, ge=1, le=200)):
    t = _ticker(ticker) if ticker else None
    return {"items": news.list_news(t, category, hours, limit), "last_run": news.last_run}


@router.post("/news/refresh", status_code=202)
def refresh_news():
    threading.Thread(target=news.run_news_job, daemon=True).start()
    return {"status": "started", "last_run": news.last_run}


@router.get("/positions")
def positions(status: Optional[str] = Query(None, pattern="^(open|closed)$")):
    items = _call(services.list_positions, status)
    open_items = [p for p in items if p["status"] == "open"]
    return {"items": items, "totals": {
        "open_count": len(open_items),
        "unrealized_pnl": round(sum(p["unrealized_pnl"] for p in open_items), 2),
        "daily_theta": round(sum((p["greeks"] or {}).get("theta", 0) for p in open_items), 2)}}


@router.post("/positions", status_code=201)
def create_position(req: PositionCreate):
    t = _ticker(req.ticker)
    return _call(services.create_position, t, req.strategy_name, [l.model_dump() for l in req.legs], req.note)


@router.get("/positions/{pid}")
def get_position(pid: int):
    return _call(services.get_position, pid)


@router.post("/positions/{pid}/close")
def close_position(pid: int):
    return _call(services.close_position, pid)


@router.delete("/positions/{pid}", status_code=204)
def delete_position(pid: int):
    _call(services.delete_position, pid)
