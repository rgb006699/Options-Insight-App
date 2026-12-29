"""Composes data + engines into the payloads served by the API."""
import json
from datetime import datetime, timezone
from typing import Dict, List, Optional

from . import config, db, forecast_log, store
from .data import market, options_chain, provider
from .engine import calibration, distribution, flow, gex, plain_english, signal, strategy
from .engine import volatility as vol
from .news import service as news


class NotFound(Exception):
    pass


class BadRequest(Exception):
    pass


def check_ticker(ticker: str) -> str:
    t = ticker.upper()
    if t not in config.WATCHLIST:
        raise NotFound(f"{ticker} is not in the watchlist ({', '.join(config.WATCHLIST)})")
    return t


def _closes(ticker: str) -> List[float]:
    return [b["close"] for b in market.get_history(ticker)["data"]]


def volatility_summary(ticker: str, all_chains: dict) -> dict:
    closes = _closes(ticker)
    chains = all_chains["chains"]
    spot = all_chains["spot"]
    # IV rank convention uses ~30-day IV; front weeklies are too noisy (and stale after hours)
    ref = min(chains, key=lambda c: abs(c["dte"] - 30)) if chains else None
    atm = options_chain.atm_iv(ref) if ref else None
    hv20, hv30 = vol.realized_vol(closes, 20), vol.realized_vol(closes, 30)
    rank = vol.iv_rank_estimate(atm, closes)
    regime = vol.iv_regime(rank["iv_rank"])
    moves = []
    for ch in chains:
        iv = options_chain.atm_iv(ch)
        if iv:
            T = provider.years_to_expiry(ch["expiration"])
            em = vol.expected_move(spot, iv, T * 365)
            d = distribution.implied(ch, T)
            if d:   # the same 68% range as the price chart
                r = d.range()
                half = (r["hi68"] - r["lo68"]) / 2
                em = {"dollars": round(half, 2), "percent": round(half / spot * 100, 2),
                      "upper": r["hi68"], "lower": r["lo68"]}
            moves.append(dict(em, expiration=ch["expiration"], dte=ch["dte"], iv=round(iv, 4),
                              explained=plain_english.expected_move_explained(em, ch["expiration"])))
    return {
        "atm_iv": round(atm, 4) if atm else None,
        "hv20": round(hv20, 4) if hv20 else None,
        "hv30": round(hv30, 4) if hv30 else None,
        "iv_hv_ratio": round(atm / hv30, 2) if atm and hv30 else None,
        "iv_rank": rank["iv_rank"],
        "iv_percentile": rank["iv_percentile"],
        "iv_rank_method": rank["method"],
        "regime": regime,
        "explained": plain_english.iv_explained(atm, rank["iv_rank"], regime) if atm else None,
        "expected_moves": moves,
    }


HISTORY_DAYS = 500
CALIBRATION_HORIZONS = (5, 10, 21)


def _hist_dist(ticker: str, spot: float, T: float) -> Optional[distribution.Dist]:
    hv = vol.realized_vol(_closes(ticker), 30)
    return distribution.lognormal(spot, hv, T, model="history") if hv else None


def _earnings_before(earnings: dict, expiration: str) -> bool:
    return bool(earnings["date"]) and earnings["date"] <= expiration


def forecast(ticker: str, expiration: Optional[str] = None) -> dict:
    """Price ranges for every expiration, plus the full distribution and strike odds for one of them."""
    a = options_chain.get_all_chains(ticker)
    exp = expiration or strategy.pick_strategy_expiration(a["expirations"])
    if exp not in a["expirations"]:
        raise BadRequest(f"expiration {exp} not available; choose one of {a['expirations']}")
    spot, e = a["spot"], market.get_earnings(ticker)["data"]
    cone, chosen, chosen_hist = [], None, None
    for ch in a["chains"]:
        T = provider.years_to_expiry(ch["expiration"])
        d = distribution.implied(ch, T)
        if d is None:
            continue
        h = _hist_dist(ticker, spot, T)
        cone.append({"expiration": ch["expiration"], "dte": ch["dte"], "model": d.model, "implied": d.range(),
                     "history": h.range() if h else None,
                     "earnings_before": _earnings_before(e, ch["expiration"])})
        if ch["expiration"] == exp:
            chosen, chosen_hist, chain = d, h, ch
    if chosen is None:
        raise provider.DataUnavailable(f"no usable quotes for {exp}")

    closes = _closes(ticker)
    hv30 = vol.realized_vol(closes, 30)
    recent = closes[-31:]
    max_day = max((abs(b / a - 1) for a, b in zip(recent, recent[1:])), default=None)

    lo, hi = chosen.quantile(0.002), chosen.quantile(0.998)
    n = 60
    edges = [lo + (hi - lo) * i / n for i in range(n + 1)]
    bins = [{"from": round(p, 2), "to": round(q, 2),
             "implied": round(chosen.prob_below(q) - chosen.prob_below(p), 5),
             "history": round(chosen_hist.prob_below(q) - chosen_hist.prob_below(p), 5) if chosen_hist else None}
            for p, q in zip(edges, edges[1:])]

    listed = sorted({c["strike"] for c in chain["calls"] + chain["puts"]
                     if chosen.quantile(0.02) <= c["strike"] <= chosen.quantile(0.98)})
    step = max(1, -(-len(listed) // 15))
    atm = min(range(len(listed)), key=lambda i: abs(listed[i] - spot)) if listed else 0
    odds = [{"strike": k, "above": round(chosen.prob_above(k), 4),
             "above_history": round(chosen_hist.prob_above(k), 4) if chosen_hist else None,
             "touch": round(chosen.touch(k), 4)} for k in listed[atm % step::step]]
    return {"ticker": ticker, "spot": spot, "expiration": exp, "dte": chain["dte"], "model": chosen.model,
            "reprice_error_pct": round(chosen.reprice_error_pct, 3) if chosen.reprice_error_pct is not None else None,
            "history_hv30": round(hv30, 4) if hv30 else None,
            "history_max_day_pct": round(max_day * 100, 1) if max_day is not None else None,
            "cone": cone, "bins": bins, "strikes": odds, "earnings": e,
            "earnings_before_expiry": _earnings_before(e, exp), "source": a["source"], "as_of": chain["as_of"]}


def calibration_report() -> dict:
    """Hit rates of the past-movement model and of the logged option-implied forecasts."""
    cached = db.cache_get("calibration", 3600)
    if cached:
        return cached["data"]
    hist = {t: market.get_history(t, HISTORY_DAYS) for t in config.WATCHLIST}
    closes = {t: [b["close"] for b in h["data"]] for t, h in hist.items()}
    sources = {h["source"] for h in hist.values()}
    dates = [b["date"] for h in hist.values() for b in h["data"]]
    res = {"history_model": [calibration.history_model(closes, h) for h in CALIBRATION_HORIZONS],
           "implied_model": calibration.score_log(forecast_log.rows(), {t: h["data"] for t, h in hist.items()},
                                                  provider.now_ny().date()),
           "from": min(dates), "to": max(dates),
           "source": "mock" if "mock" in sources else sorted(sources)[0]}
    if res["source"] != "mock":     # retry live data on the next call
        db.cache_set("calibration", res, "derived")
    return res


def log_forecast(ticker: str) -> None:
    """Keep today's option-implied ranges (first live reading of each session) to score after expiry."""
    day = provider.now_ny().date().isoformat()
    if not provider.is_market_open() or forecast_log.has(ticker, day):
        return
    a = options_chain.get_all_chains(ticker)
    if a["source"] not in ("live", "cache"):
        return
    ranges = []
    for ch in a["chains"]:
        d = distribution.implied(ch, provider.years_to_expiry(ch["expiration"]))
        if d:
            ranges.append(dict(d.range(), expiration=ch["expiration"], model=d.model))
    forecast_log.add(ticker, day, a["spot"], ranges)


def watchlist_item(ticker: str) -> dict:
    def build():
        q = market.get_quote(ticker)
        e = market.get_earnings(ticker)
        all_chains = options_chain.get_all_chains(ticker)
        v = volatility_summary(ticker, all_chains)
        return {
            "ticker": ticker, "name": q["data"]["name"], "price": q["data"]["price"],
            "change": q["data"]["change"], "change_pct": q["data"]["change_pct"],
            "atm_iv": v["atm_iv"], "iv_rank": v["iv_rank"], "iv_regime": v["regime"],
            "earnings": e["data"],
            "source": all_chains["source"], "as_of": q["as_of"],
        }

    cached = db.cache_get(f"summary:{ticker}", config.CHAIN_CACHE_TTL_SEC)
    item = cached["data"] if cached else None
    if item is None:
        item = build()
        db.cache_set(f"summary:{ticker}", item, "derived")
    # news sentiment is cheap and changes hourly, so always read it fresh
    return dict(item, news_sentiment=news.ticker_sentiment(ticker))


def overview(ticker: str) -> dict:
    q = market.get_quote(ticker)
    e = market.get_earnings(ticker)
    all_chains = options_chain.get_all_chains(ticker)
    g = gex.compute(all_chains["spot"], all_chains["chains"])
    pcr = flow.put_call_ratio(all_chains["chains"])
    earnings = dict(e["data"])
    if earnings["warning"]:
        earnings["warning_explained"] = (f"⚠️ 실적 발표 D-{earnings['days_until']}: 발표 직후 IV가 급락(IV Crush)하는 "
                                         "경향이 있어 옵션 매수 포지션은 주가가 맞아도 손실이 날 수 있습니다")
    return {
        "ticker": ticker,
        "quote": q["data"],
        "market_open": provider.is_market_open(),
        "earnings": earnings,
        "volatility": volatility_summary(ticker, all_chains),
        "gex_levels": {k: g[k] for k in ("net_gex", "regime", "regime_explained", "call_wall", "put_wall",
                                         "gamma_flip", "levels_explained")},
        "put_call": pcr,
        "news_sentiment": news.ticker_sentiment(ticker),
        "expirations": all_chains["expirations"],
        "source": all_chains["source"],
        "as_of": q["as_of"],
    }


def gex_detail(ticker: str) -> dict:
    a = options_chain.get_all_chains(ticker)
    return dict(gex.compute(a["spot"], a["chains"]), ticker=ticker, expirations=a["expirations"],
                source=a["source"])


def flow_detail(ticker: str) -> dict:
    a = options_chain.get_all_chains(ticker)
    pcr = flow.put_call_ratio(a["chains"])
    return {"ticker": ticker, "spot": a["spot"], "unusual": flow.unusual_activity(ticker, a["chains"], a["spot"]),
            "put_call": pcr, "put_call_history": flow.record_pcr(ticker, pcr), "source": a["source"]}


def unusual_feed(limit: int = 50) -> dict:
    items, market_pcr = [], {"call_volume": 0, "put_volume": 0}
    for t in config.WATCHLIST:
        a = options_chain.get_all_chains(t)
        items.extend(flow.unusual_activity(t, a["chains"], a["spot"]))
        p = flow.put_call_ratio(a["chains"])
        market_pcr["call_volume"] += p["call_volume"]
        market_pcr["put_volume"] += p["put_volume"]
    items.sort(key=lambda x: x["premium"], reverse=True)
    cv, pv = market_pcr["call_volume"], market_pcr["put_volume"]
    ratio = round(pv / cv, 3) if cv else None
    label = "neutral" if ratio is None else "bearish" if ratio >= 1.0 else "bullish" if ratio <= 0.7 else "neutral"
    summary = {"pcr_volume": ratio, "sentiment": label,
               "explained": (f"관심종목 전체 풋/콜 거래량 비율 {ratio}: " +
                             {"bearish": "풋(하락 대비) 거래가 더 많아 방어적인 분위기",
                              "bullish": "콜(상승 베팅) 거래가 우세한 낙관적 분위기",
                              "neutral": "콜·풋 수급이 균형"}[label]) if ratio else None}
    return {"items": items[:limit], "market_put_call": summary}


def call_put_today(top: int = 10) -> dict:
    """Watchlist-wide call/put mix for today's session, per ticker, and the most-traded contracts."""
    rows = []
    for t in config.WATCHLIST:
        a = options_chain.get_all_chains(t)
        rows.append(dict(flow.call_put_mix(t, a["chains"], a["spot"], top=top), source=a["source"]))
    cv = sum(r["call_volume"] for r in rows)
    pv = sum(r["put_volume"] for r in rows)
    cp = sum(r["call_premium"] for r in rows)
    pp = sum(r["put_premium"] for r in rows)
    total = cv + pv
    pcr = round(pv / cv, 3) if cv else None
    label = "neutral" if pcr is None else "bearish" if pcr >= 1.0 else "bullish" if pcr <= 0.7 else "neutral"
    call_pct = round(cv / total * 100, 1) if total else None
    put_pct = round(pv / total * 100, 1) if total else None
    explained = None
    if total:
        lean = {"bullish": "콜(상승 베팅)이 우세한 낙관적 분위기", "bearish": "풋(하락 대비)이 우세한 방어적 분위기",
                "neutral": "콜·풋이 비교적 균형"}[label]
        explained = f"오늘 관심종목 옵션 거래 {total:,}계약 중 콜 {call_pct}% · 풋 {put_pct}% → {lean}"
    pick = lambda key: sorted((c for r in rows for c in r[key]), key=lambda c: c["volume"], reverse=True)[:top]
    popular_calls, popular_puts = pick("top_calls"), pick("top_puts")
    for r in rows:
        r["top_calls"], r["top_puts"] = r["top_calls"][:3], r["top_puts"][:3]
    rows.sort(key=lambda r: r["call_volume"] + r["put_volume"], reverse=True)
    sources = {r["source"] for r in rows}
    return {
        "session_date": provider.now_ny().date().isoformat(),
        "market_open": provider.is_market_open(),
        "total": {"call_volume": cv, "put_volume": pv, "call_pct": call_pct, "put_pct": put_pct,
                  "call_premium": cp, "put_premium": pp,
                  "call_premium_pct": round(cp / (cp + pp) * 100, 1) if cp + pp else None,
                  "pcr_volume": pcr, "sentiment": label, "explained": explained},
        "tickers": rows,
        "popular_calls": popular_calls,
        "popular_puts": popular_puts,
        "note": f"선택된 만기(최대 {config.MAX_EXPIRATIONS}개, {config.MAX_DAYS_TO_EXPIRY}일 이내)의 당일 거래량 기준. "
                "장 마감 후에는 직전 거래일 수치입니다.",
        "source": "mock" if "mock" in sources else sorted(sources)[0],
    }


def _signal_record() -> dict:
    cached = db.cache_get("signal_record", 3600)
    if cached:
        return cached["data"]
    hist = {t: market.get_history(t, HISTORY_DAYS) for t in config.WATCHLIST}
    res = signal.past_record({t: [b["close"] for b in h["data"]] for t, h in hist.items()})
    if all(h["source"] != "mock" for h in hist.values()):
        db.cache_set("signal_record", res, "derived")
    return res


def _signal_item(ticker: str) -> dict:
    a = options_chain.get_all_chains(ticker)
    spot, closes = a["spot"], _closes(ticker)
    signals = signal.ticker_signals(
        closes, flow.call_put_mix(ticker, a["chains"], spot), flow.unusual_activity(ticker, a["chains"], spot),
        gex.compute(spot, a["chains"]), spot, news.ticker_sentiment(ticker))
    earnings = market.get_earnings(ticker)["data"]
    return dict(signal.combine(signals), ticker=ticker, chart_lean=signal.chart_lean(closes), signals=signals,
                earnings_warning=earnings["warning"], earnings_days=earnings["days_until"], source=a["source"])


def call_put_signals() -> dict:
    """Call-vs-put reading for each ticker and their plain average. A ticker without data is left out."""
    rows, error = [], None
    for t in config.WATCHLIST:
        cached = db.cache_get(f"signal:{t}", 300)
        if cached:
            rows.append(cached["data"])
            continue
        try:
            row = _signal_item(t)
        except provider.DataUnavailable as e:
            error = e
            continue
        db.cache_set(f"signal:{t}", row, "derived")
        rows.append(row)
    scored = [r["call_pct"] for r in rows if r["call_pct"] is not None]
    if not scored:
        raise error or provider.DataUnavailable("no signals")
    sources = {r["source"] for r in rows}
    return {"overall": signal.split(round(sum(scored) / len(scored))), "tickers": rows, "record": _signal_record(),
            "source": "mock" if "mock" in sources else sorted(sources)[0],
            "note": "여러 신호가 콜과 풋 중 어느 쪽으로 기울었는지 보여주는 값이며, 수익이 날 확률이 아닙니다."}


def strategies(ticker: str, expiration: Optional[str] = None) -> dict:
    a = options_chain.get_all_chains(ticker)
    exp = expiration or strategy.pick_strategy_expiration(a["expirations"])
    chain = next((c for c in a["chains"] if c["expiration"] == exp), None)
    if chain is None:
        raise BadRequest(f"expiration {exp} not available; choose one of {a['expirations']}")
    v = volatility_summary(ticker, a)
    e = market.get_earnings(ticker)["data"]
    sent = news.ticker_sentiment(ticker)
    T = provider.years_to_expiry(exp)
    res = strategy.recommend(chain, _closes(ticker), sent["score"], v["regime"], e["warning"],
                             options_chain.atm_iv(chain), distribution.implied(chain, T),
                             _hist_dist(ticker, a["spot"], T))
    res.update(ticker=ticker, spot=a["spot"], iv_rank=v["iv_rank"], earnings=e,
               earnings_before_expiry=_earnings_before(e, exp), source=a["source"],
               disclaimer="교육·연구용 모의 분석입니다. 투자 권유가 아니며 실제 매매 판단과 책임은 본인에게 있습니다.")
    return res


# ---------- simulator ----------

def fill_legs(ticker: str, legs: List[dict], spot: float) -> List[dict]:
    """Fill missing premium/iv from the live chain; validates strikes and expirations."""
    out = []
    chains: Dict[str, dict] = {}
    allowed = options_chain.get_expirations(ticker)["data"]
    for leg in legs:
        leg = dict(leg)
        if leg["type"] == "stock":
            leg.update(strike=None, expiration=None, iv=None)
            if leg.get("premium") is None:
                leg["premium"] = spot
            out.append(leg)
            continue
        if not leg.get("expiration") or leg.get("strike") is None:
            raise BadRequest("option legs need strike and expiration")
        if leg.get("premium") is None or leg.get("iv") is None:
            exp = leg["expiration"]
            if exp not in allowed:
                raise BadRequest(f"expiration {exp} not available; choose one of {allowed}")
            if exp not in chains:
                chains[exp] = options_chain.get_chain(ticker, exp, spot)
            rows = chains[exp]["calls" if leg["type"] == "call" else "puts"]
            match = next((c for c in rows if abs(c["strike"] - leg["strike"]) < 1e-6), None)
            if match is None:
                raise BadRequest(f"strike {leg['strike']} not listed for {exp}")
            if leg.get("premium") is None:
                leg["premium"] = match["mark"]
            if leg.get("iv") is None:
                leg["iv"] = match["iv"]
        out.append(leg)
    if not any(l["type"] != "stock" for l in out):
        raise BadRequest("at least one option leg is required")
    return out


def simulate(ticker: str, legs: List[dict], spot: Optional[float], iv_shift: float = 0.0) -> dict:
    live_spot = market.get_quote(ticker)["data"]["price"]
    filled = fill_legs(ticker, legs, live_spot)
    if iv_shift:
        filled_sim = [dict(l, iv=(l["iv"] + iv_shift) if l["iv"] else None) for l in filled]
    else:
        filled_sim = filled
    # Same reference IV as the strategy cards (ATM IV of the first expiration) so PoP/EV match
    exp = strategy.first_expiration(filled)
    T = provider.years_to_expiry(exp)
    at = spot or live_spot
    try:
        chain = options_chain.get_chain(ticker, exp, live_spot)
        ref_iv = options_chain.atm_iv(chain)
        implied = distribution.implied(chain, T, iv_shift)
        implied = implied.scaled(at) if implied else None
    except Exception:
        ref_iv = implied = None
    if ref_iv and iv_shift:
        ref_iv = max(0.01, ref_iv + iv_shift)
    a = strategy.analyze(filled_sim, at, ref_iv, implied=implied, hist=_hist_dist(ticker, at, T))
    # the position was opened at today's prices; only the scenario IV changes
    a["net_cost"] = round(strategy.entry_cost(filled), 2)
    earnings = market.get_earnings(ticker)["data"]
    return dict(a, ticker=ticker, legs=filled, earnings_before_expiry=_earnings_before(earnings, exp), live_spot=live_spot, iv_shift=iv_shift)


# ---------- paper trading ----------

def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def create_position(ticker: str, strategy_name: str, legs: List[dict], note: Optional[str]) -> dict:
    spot = market.get_quote(ticker)["data"]["price"]
    filled = fill_legs(ticker, legs, spot)
    cost = strategy.entry_cost(filled)
    pid = store.execute(
        "INSERT INTO positions(ticker,strategy_name,legs,entry_spot,entry_cost,status,note,opened_at)"
        " VALUES (?,?,?,?,?,'open',?,?)",
        (ticker, strategy_name, json.dumps(filled), spot, cost, note, _now())).lastrowid
    return get_position(pid)


def _value_position(row) -> dict:
    legs = json.loads(row["legs"])
    ticker = row["ticker"]
    base = {"id": row["id"], "ticker": ticker, "strategy_name": row["strategy_name"], "legs": legs,
            "entry_spot": row["entry_spot"], "entry_cost": round(row["entry_cost"], 2), "status": row["status"],
            "note": row["note"], "opened_at": row["opened_at"], "closed_at": row["closed_at"]}
    opened = datetime.fromisoformat(row["opened_at"])
    base["days_held"] = round((datetime.now(timezone.utc) - opened).total_seconds() / 86400, 2)

    if row["status"] == "closed":
        value = row["close_value"]
        spot = None
        greeks = None
    else:
        spot = market.get_quote(ticker)["data"]["price"]
        now = provider.now_utc()
        # Value each leg the same way it was entered: today's chain mark when the contract is
        # still listed (IV refreshed too), Black-Scholes otherwise, intrinsic once expired.
        live_legs, value = [], 0.0
        for l in legs:
            mark = None
            if l["type"] != "stock" and provider.years_to_expiry(l["expiration"]) > 0:
                try:
                    ch = options_chain.get_chain(ticker, l["expiration"], spot)
                    rows = ch["calls" if l["type"] == "call" else "puts"]
                    m = next((c for c in rows if abs(c["strike"] - l["strike"]) < 1e-6), None)
                    if m:
                        l, mark = dict(l, iv=m["iv"]), m["mark"]
                except Exception:
                    pass
            per_share = mark if mark is not None else strategy.leg_value(l, spot, now)
            value += strategy._sign(l) * per_share * strategy._units(l)
            live_legs.append(l)
        greeks = strategy.position_greeks(live_legs, spot)
    pnl_value = value - row["entry_cost"]
    basis = abs(row["entry_cost"]) or 1.0
    base.update(current_spot=spot, current_value=round(value, 2), unrealized_pnl=round(pnl_value, 2),
                pnl_pct=round(pnl_value / basis * 100, 2), greeks=greeks,
                greeks_explained=plain_english.greeks_explained(greeks) if greeks else None,
                expired=all(provider.years_to_expiry(l["expiration"]) <= 0 for l in legs if l["type"] != "stock"))
    return base


def list_positions(status: Optional[str] = None) -> List[dict]:
    sql, args = "SELECT * FROM positions", []
    if status:
        sql += " WHERE status = ?"
        args.append(status)
    sql += " ORDER BY opened_at DESC"
    return [_value_position(r) for r in store.execute(sql, args).rows]


def _get_row(pid: int):
    rows = store.execute("SELECT * FROM positions WHERE id = ?", (pid,)).rows
    row = rows[0] if rows else None
    if not row:
        raise NotFound(f"position {pid} not found")
    return row


def get_position(pid: int) -> dict:
    return _value_position(_get_row(pid))


def close_position(pid: int) -> dict:
    row = _get_row(pid)
    if row["status"] == "closed":
        raise BadRequest("position already closed")
    current = _value_position(row)
    store.execute("UPDATE positions SET status='closed', closed_at=?, close_value=? WHERE id=?",
                  (_now(), current["current_value"], pid))
    return get_position(pid)


def delete_position(pid: int) -> None:
    _get_row(pid)
    store.execute("DELETE FROM positions WHERE id = ?", (pid,))
