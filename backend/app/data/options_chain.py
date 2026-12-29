"""Option chains from yfinance (max 5 expirations within 60 days), normalized with our own Greeks.

Raw chains are cached for 15 minutes; normalization (mark price, IV, Greeks) is redone on read
against the latest spot so Greeks stay consistent.
"""
import math
from typing import Callable, Dict, List, Optional

import numpy as np

from .. import config
from ..engine import black_scholes as bs
from ..engine import volatility as vol
from . import market, mock, provider


def _yf():
    import yfinance as yf

    return yf


def _num(v, default=0.0) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return default
    return default if math.isnan(f) else f


TARGET_DTES = [0, 7, 14, 30, 45, 60]  # nearest, weekly, 2 weeks, monthly, 45-day, 60-day


def select_expirations(candidates: List[str], limit: int = None) -> List[str]:
    """Pick up to `limit` expirations spread over 1..MAX_DAYS_TO_EXPIRY days instead of the first N.

    Names with daily expiries would otherwise fill all 5 slots with the next week, leaving nothing
    in the 14-45 DTE range that spreads and condors need.
    """
    limit = limit or config.MAX_EXPIRATIONS
    pool = sorted(e for e in candidates if 1 <= provider.days_to_expiry(e) <= config.MAX_DAYS_TO_EXPIRY)
    chosen: List[str] = []
    for target in TARGET_DTES:
        if len(chosen) >= limit:
            break
        remaining = [e for e in pool if e not in chosen]
        if remaining:
            chosen.append(min(remaining, key=lambda e: abs(provider.days_to_expiry(e) - target)))
    return sorted(chosen)


def get_expirations(ticker: str) -> dict:
    def live():
        return select_expirations(list(_yf().Ticker(ticker).options))

    return provider.fetch(f"expirations:{ticker}", config.CHAIN_CACHE_TTL_SEC, live,
                          lambda: select_expirations(mock.expirations()))


def _raw_chain(ticker: str, expiration: str, spot: float) -> dict:
    def live():
        oc = _yf().Ticker(ticker).option_chain(expiration)
        cols = ["contractSymbol", "strike", "lastPrice", "bid", "ask", "volume", "openInterest",
                "impliedVolatility", "inTheMoney"]
        return {"calls": oc.calls[cols].to_dict("records"), "puts": oc.puts[cols].to_dict("records")}

    return provider.fetch(f"chain:{ticker}:{expiration}", config.CHAIN_CACHE_TTL_SEC, live,
                          lambda: mock.raw_chain(ticker, expiration, spot))


def fallback_vol(ticker: str) -> float:
    closes = [b["close"] for b in market.get_history(ticker)["data"]]
    hv = vol.realized_vol(closes, 30)
    return hv * 1.1 if hv else mock.profile(ticker)["iv"]


def _sane_iv(v: Optional[float]) -> bool:
    return v is not None and 0.03 <= v <= 3.0


def fit_smile(points: List[tuple], spot: float) -> Optional[Callable[[float], float]]:
    """Weighted quadratic fit of IV against log-moneyness, from (strike, iv, weight) points.

    Used when there are no live quotes: single last trades are noisy and can be days old,
    but together they describe the expiration's volatility smile well.
    """
    pts = [(math.log(k / spot), iv, w) for k, iv, w in points if _sane_iv(iv) and abs(math.log(k / spot)) <= 0.35]
    if len(pts) < 5:
        return None
    x = np.array([p[0] for p in pts])
    y = np.array([p[1] for p in pts])
    raw_w = np.array([p[2] for p in pts]) + 1.0
    w = np.sqrt(np.minimum(raw_w, 10 * np.median(raw_w)))  # cap so one big strike cannot dominate
    # Unweighted robust passes first so stale prints are found even on high-OI strikes,
    # then one weighted fit on the clean points.
    for _ in range(3):
        coef = np.polyfit(x, y, 2)
        resid = np.abs(y - np.polyval(coef, x))
        mad = float(np.median(resid))
        keep = resid <= max(0.04, 3.0 * mad)
        if keep.all() or keep.sum() < 5:
            break
        x, y, w = x[keep], y[keep], w[keep]
    coef = np.polyfit(x, y, 2, w=w)
    lo, hi = float(x.min()), float(x.max())

    def smile(strike: float) -> float:
        k = min(max(math.log(strike / spot), lo), hi)  # flat extrapolation outside the data
        return float(min(3.0, max(0.03, np.polyval(coef, k))))

    smile.bounds = (spot * math.exp(lo), spot * math.exp(hi))   # strikes the fit is based on
    return smile


def _normalize(row: dict, kind: str, spot: float, T: float, expiration: str, dte: int, hv_iv: float,
               smile: Optional[Callable[[float], float]] = None) -> dict:
    r = config.RISK_FREE_RATE
    strike = _num(row.get("strike"))
    bid, ask, last = _num(row.get("bid")), _num(row.get("ask")), _num(row.get("lastPrice"))
    volume, oi = int(_num(row.get("volume"))), int(_num(row.get("openInterest")))
    quoted = bid > 0 and ask > 0

    if quoted:
        # Live two-sided quote: solve IV from the mid; Yahoo's own IV is only meaningful here
        iv = bs.implied_vol(kind, (bid + ask) / 2, spot, strike, T, r)
        iv_source = "solved_mid"
        if not _sane_iv(iv):
            y_iv = _num(row.get("impliedVolatility"))
            iv, iv_source = (y_iv, "provider") if _sane_iv(y_iv) else (smile(strike) if smile else hv_iv,
                                                                      "smile_fit" if smile else "hv_fallback")
        theo = bs.price(kind, spot, strike, T, r, iv)
        mark, mark_source = (bid + ask) / 2, "mid"
    else:
        # After hours bid/ask are 0. Price from the fitted smile and keep the last trade only
        # when it still agrees with it (last trades can be days old).
        model_iv, iv_source = (smile(strike), "smile_fit") if smile else (hv_iv, "hv_fallback")
        theo = bs.price(kind, spot, strike, T, r, model_iv)
        iv = model_iv
        if last > 0 and abs(last - theo) <= max(0.05, 0.2 * theo):
            mark, mark_source = last, "last"
            solved = bs.implied_vol(kind, last, spot, strike, T, r)
            if _sane_iv(solved):
                iv, iv_source = solved, "solved_last"
        else:
            mark, mark_source = theo, "theoretical"

    g = bs.greeks(kind, spot, strike, T, r, iv)
    return {
        "contract_symbol": row.get("contractSymbol"),
        "type": kind,
        "strike": round(strike, 2),
        "expiration": expiration,
        "dte": dte,
        "bid": round(bid, 2),
        "ask": round(ask, 2),
        "last": round(last, 2),
        "mark": round(mark, 2),
        "mark_source": mark_source,
        "theoretical": round(theo, 2),
        "volume": volume,
        "open_interest": oi,
        "vol_oi_ratio": round(volume / oi, 2) if oi > 0 else None,
        "iv": round(iv, 4),
        "iv_source": iv_source,
        "in_the_money": spot > strike if kind == "call" else spot < strike,
        "delta": round(g["delta"], 4),
        "gamma": round(g["gamma"], 6),
        "theta": round(g["theta"], 4),
        "vega": round(g["vega"], 4),
    }


def _smile_from_raw(raw: dict, spot: float, T: float) -> Optional[Callable[[float], float]]:
    """IV points from OTM contracts (more liquid, less early-exercise noise): mids when quoted,
    else last trades."""
    if T <= 0:
        return None
    r = config.RISK_FREE_RATE
    points = []
    for kind, rows in (("call", raw["calls"]), ("put", raw["puts"])):
        for row in rows:
            k = _num(row.get("strike"))
            if k <= 0 or (kind == "call" and k < spot * 0.97) or (kind == "put" and k > spot * 1.03):
                continue
            bid, ask, last = _num(row.get("bid")), _num(row.get("ask")), _num(row.get("lastPrice"))
            px = (bid + ask) / 2 if bid > 0 and ask > 0 else last
            if px <= 0.05:
                continue
            iv = bs.implied_vol(kind, px, spot, k, T, r)
            if _sane_iv(iv):
                points.append((k, iv, _num(row.get("openInterest")) + _num(row.get("volume"))))
    return fit_smile(points, spot)


def get_chain(ticker: str, expiration: str, spot: Optional[float] = None, hv_iv: Optional[float] = None) -> dict:
    spot = spot or market.get_quote(ticker)["data"]["price"]
    hv_iv = hv_iv or fallback_vol(ticker)
    raw = _raw_chain(ticker, expiration, spot)
    T = provider.years_to_expiry(expiration)
    dte = provider.days_to_expiry(expiration)
    smile = _smile_from_raw(raw["data"], spot, T)
    calls = [_normalize(row, "call", spot, T, expiration, dte, hv_iv, smile) for row in raw["data"]["calls"]]
    puts = [_normalize(row, "put", spot, T, expiration, dte, hv_iv, smile) for row in raw["data"]["puts"]]
    calls.sort(key=lambda c: c["strike"])
    puts.sort(key=lambda c: c["strike"])
    return {"ticker": ticker, "expiration": expiration, "dte": dte, "spot": spot,
            "source": raw["source"], "as_of": raw["as_of"], "calls": calls, "puts": puts}


def get_all_chains(ticker: str) -> Dict[str, object]:
    """All allowed expirations for a ticker (used by GEX, flow and strategy engines)."""
    exps = get_expirations(ticker)
    quote = market.get_quote(ticker)
    spot = quote["data"]["price"]
    hv_iv = fallback_vol(ticker)
    chains: List[dict] = [get_chain(ticker, e, spot, hv_iv) for e in exps["data"]]
    sources = {c["source"] for c in chains} | {quote["source"]}
    return {"ticker": ticker, "spot": spot, "expirations": exps["data"], "chains": chains,
            "source": "mock" if "mock" in sources else sorted(sources)[0]}


def atm_iv(chain: dict) -> Optional[float]:
    """Average IV of the call and put nearest to spot."""
    spot = chain["spot"]
    ivs = []
    for side in ("calls", "puts"):
        rows = chain[side]
        if rows:
            ivs.append(min(rows, key=lambda c: abs(c["strike"] - spot))["iv"])
    return sum(ivs) / len(ivs) if ivs else None
