"""Unusual options activity (Vol/OI) and put/call ratios, with a daily PCR history kept in SQLite."""
from datetime import date
from typing import List

from .. import config, db


def unusual_activity(ticker: str, chains: List[dict], spot: float) -> List[dict]:
    out = []
    for ch in chains:
        for c in ch["calls"] + ch["puts"]:
            ratio = c["vol_oi_ratio"]
            if c["volume"] < config.UNUSUAL_MIN_VOLUME:
                continue
            if ratio is None and c["open_interest"] > 0:
                continue
            if ratio is not None and ratio < config.UNUSUAL_VOL_OI_RATIO:
                continue
            # Deep ITM / far-from-spot contracts behave like stock (rolls, synthetic trades) and would
            # dominate a premium-ranked feed, so only near-the-money activity counts as a signal.
            if abs(c["strike"] / spot - 1) > 0.30 or abs(c["delta"]) >= 0.95:
                continue
            premium = c["volume"] * c["mark"] * 100
            otm = (c["strike"] > spot) if c["type"] == "call" else (c["strike"] < spot)
            bias = "bullish" if c["type"] == "call" else "bearish"
            out.append({
                "ticker": ticker,
                "contract_symbol": c["contract_symbol"],
                "type": c["type"],
                "strike": c["strike"],
                "expiration": c["expiration"],
                "dte": c["dte"],
                "volume": c["volume"],
                "open_interest": c["open_interest"],
                "vol_oi_ratio": ratio,
                "mark": c["mark"],
                "premium": round(premium),
                "iv": c["iv"],
                "otm": otm,
                "bias": bias,
                "explained": (f"{c['expiration']} 만기 ${c['strike']:g} {'콜' if c['type'] == 'call' else '풋'}: "
                              f"거래량 {c['volume']:,}건이 기존 미결제약정 {c['open_interest']:,}건의 "
                              f"{ratio if ratio else '∞'}배 → 새로운 대규모 포지션이 열렸을 가능성"),
            })
    out.sort(key=lambda x: x["premium"], reverse=True)
    return out


def put_call_ratio(chains: List[dict]) -> dict:
    call_vol = sum(c["volume"] for ch in chains for c in ch["calls"])
    put_vol = sum(c["volume"] for ch in chains for c in ch["puts"])
    call_oi = sum(c["open_interest"] for ch in chains for c in ch["calls"])
    put_oi = sum(c["open_interest"] for ch in chains for c in ch["puts"])
    pcr_vol = round(put_vol / call_vol, 3) if call_vol else None
    pcr_oi = round(put_oi / call_oi, 3) if call_oi else None
    if pcr_vol is None:
        label = "neutral"
    elif pcr_vol >= 1.0:
        label = "bearish"
    elif pcr_vol <= 0.7:
        label = "bullish"
    else:
        label = "neutral"
    return {"call_volume": call_vol, "put_volume": put_vol, "call_oi": call_oi, "put_oi": put_oi,
            "pcr_volume": pcr_vol, "pcr_oi": pcr_oi, "sentiment": label}


def record_pcr(ticker: str, pcr: dict, max_days: int = 120) -> List[dict]:
    """Append today's PCR to the per-ticker history (one point per day) and return the history."""
    key = f"pcr_hist:{ticker}"
    cached = db.cache_get(key)
    hist = cached["data"] if cached else []
    today = date.today().isoformat()
    point = {"date": today, "pcr_volume": pcr["pcr_volume"], "pcr_oi": pcr["pcr_oi"]}
    hist = [h for h in hist if h["date"] != today] + [point]
    hist = hist[-max_days:]
    db.cache_set(key, hist, "derived")
    return hist


def _popular_row(ticker: str, c: dict, spot: float) -> dict:
    otm = (c["strike"] > spot) if c["type"] == "call" else (c["strike"] < spot)
    return {"ticker": ticker, "contract_symbol": c["contract_symbol"], "type": c["type"], "strike": c["strike"],
            "expiration": c["expiration"], "dte": c["dte"], "volume": c["volume"],
            "open_interest": c["open_interest"], "mark": c["mark"], "premium": round(c["volume"] * c["mark"] * 100),
            "iv": c["iv"], "otm": otm, "moneyness_pct": round((c["strike"] / spot - 1) * 100, 1)}


def call_put_mix(ticker: str, chains: List[dict], spot: float, top: int = 5) -> dict:
    """Today's call vs put split for one ticker (contracts and premium) plus its most-traded contracts."""
    calls = [c for ch in chains for c in ch["calls"] if c["volume"] > 0]
    puts = [c for ch in chains for c in ch["puts"] if c["volume"] > 0]
    cv, pv = sum(c["volume"] for c in calls), sum(c["volume"] for c in puts)
    cp = sum(c["volume"] * c["mark"] * 100 for c in calls)
    pp = sum(c["volume"] * c["mark"] * 100 for c in puts)
    total = cv + pv
    pcr = round(pv / cv, 3) if cv else None
    label = "neutral" if pcr is None else "bearish" if pcr >= 1.0 else "bullish" if pcr <= 0.7 else "neutral"
    by_vol = lambda xs: sorted(xs, key=lambda c: c["volume"], reverse=True)[:top]
    return {
        "ticker": ticker, "spot": spot,
        "call_volume": cv, "put_volume": pv,
        "call_pct": round(cv / total * 100, 1) if total else None,
        "put_pct": round(pv / total * 100, 1) if total else None,
        "call_premium": round(cp), "put_premium": round(pp),
        "pcr_volume": pcr, "sentiment": label,
        "top_calls": [_popular_row(ticker, c, spot) for c in by_vol(calls)],
        "top_puts": [_popular_row(ticker, c, spot) for c in by_vol(puts)],
    }
