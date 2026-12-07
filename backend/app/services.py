"""Composes data + engines into the payloads served by the API."""
import json
from datetime import datetime, timezone
from typing import Dict, List, Optional

from . import config, db
from .data import market, options_chain, provider
from .engine import flow, gex, plain_english, strategy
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
            em = vol.expected_move(spot, iv, provider.years_to_expiry(ch["expiration"]) * 365)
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


def strategies(ticker: str, expiration: Optional[str] = None) -> dict:
    a = options_chain.get_all_chains(ticker)
    exp = expiration or strategy.pick_strategy_expiration(a["expirations"])
    chain = next((c for c in a["chains"] if c["expiration"] == exp), None)
    if chain is None:
        raise BadRequest(f"expiration {exp} not available; choose one of {a['expirations']}")
    v = volatility_summary(ticker, a)
    e = market.get_earnings(ticker)["data"]
    sent = news.ticker_sentiment(ticker)
    res = strategy.recommend(chain, _closes(ticker), sent["score"], v["regime"], e["warning"],
                             options_chain.atm_iv(chain))
    res.update(ticker=ticker, spot=a["spot"], iv_rank=v["iv_rank"], earnings=e, source=a["source"],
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
    try:
        exp = strategy.first_expiration(filled)
        ref_iv = options_chain.atm_iv(options_chain.get_chain(ticker, exp, live_spot))
    except Exception:
        ref_iv = None
    if ref_iv and iv_shift:
        ref_iv = max(0.01, ref_iv + iv_shift)
    a = strategy.analyze(filled_sim, spot or live_spot, ref_iv)
    # the position was opened at today's prices; only the scenario IV changes
    a["net_cost"] = round(strategy.entry_cost(filled), 2)
    return dict(a, ticker=ticker, legs=filled, live_spot=live_spot, iv_shift=iv_shift)


# ---------- paper trading ----------

def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def create_position(ticker: str, strategy_name: str, legs: List[dict], note: Optional[str]) -> dict:
    spot = market.get_quote(ticker)["data"]["price"]
    filled = fill_legs(ticker, legs, spot)
    cost = strategy.entry_cost(filled)
    with db.connection() as conn:
        cur = conn.execute(
            "INSERT INTO positions(ticker,strategy_name,legs,entry_spot,entry_cost,status,note,opened_at)"
            " VALUES (?,?,?,?,?,'open',?,?)",
            (ticker, strategy_name, json.dumps(filled), spot, cost, note, _now()))
        pid = cur.lastrowid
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
    with db.connection() as conn:
        rows = conn.execute(sql, args).fetchall()
    return [_value_position(r) for r in rows]


def _get_row(pid: int):
    with db.connection() as conn:
        row = conn.execute("SELECT * FROM positions WHERE id = ?", (pid,)).fetchone()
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
    with db.connection() as conn:
        conn.execute("UPDATE positions SET status='closed', closed_at=?, close_value=? WHERE id=?",
                     (_now(), current["current_value"], pid))
    return get_position(pid)


def delete_position(pid: int) -> None:
    _get_row(pid)
    with db.connection() as conn:
        conn.execute("DELETE FROM positions WHERE id = ?", (pid,))
