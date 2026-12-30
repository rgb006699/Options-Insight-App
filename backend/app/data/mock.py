"""Deterministic, realistic offline data so the app works on weekends, offline and in tests.

Numbers are synthetic. They are seeded per ticker and per day, so they stay stable within a day.
"""
import hashlib
import math
import random
from datetime import date, timedelta
from typing import Dict, List

from .. import config
from ..engine import black_scholes as bs
from . import provider

# reference price, typical IV and strike step - synthetic levels, not real quotes
PROFILES: Dict[str, Dict[str, float]] = {
    "SPY": {"price": 655.0, "iv": 0.15, "step": 5},
    "NVDA": {"price": 182.0, "iv": 0.45, "step": 2.5},
    "AAPL": {"price": 262.0, "iv": 0.24, "step": 2.5},
    "AMZN": {"price": 232.0, "iv": 0.32, "step": 2.5},
    "SPCX": {"price": 128.0, "iv": 0.78, "step": 2.5},
    "MSFT": {"price": 505.0, "iv": 0.24, "step": 5},
    "AMD": {"price": 215.0, "iv": 0.52, "step": 2.5},
    "META": {"price": 680.0, "iv": 0.36, "step": 5},
    "ORCL": {"price": 238.0, "iv": 0.48, "step": 2.5},
    "NFLX": {"price": 108.0, "iv": 0.38, "step": 1},
    "QQQ": {"price": 675.0, "iv": 0.20, "step": 5},
    "IWM": {"price": 267.0, "iv": 0.22, "step": 2.5},
    "MU": {"price": 712.0, "iv": 0.65, "step": 10},
    "TSLA": {"price": 384.0, "iv": 0.50, "step": 5},
}

# Days from today until the next (synthetic) earnings date; ORCL is inside the D-7 window on purpose.
EARNINGS_OFFSETS = {"NVDA": 79, "AAPL": 52, "AMZN": 54, "SPCX": 33, "MSFT": 50, "AMD": 57,
                    "META": 51, "ORCL": 4, "NFLX": 38, "MU": 85, "TSLA": 29}


def _rng(*parts) -> random.Random:
    seed = hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()
    return random.Random(int(seed[:16], 16))


def profile(ticker: str) -> Dict[str, float]:
    return PROFILES.get(ticker, {"price": 100.0, "iv": 0.35, "step": 2.5})


def history(ticker: str, days: int = 260) -> List[dict]:
    p = profile(ticker)
    rng = _rng("hist", ticker, date.today().isoformat())
    daily_vol = p["iv"] * 0.9 / math.sqrt(252)
    closes = [p["price"]]
    for _ in range(days - 1):  # walk backwards from the reference price
        closes.append(closes[-1] / math.exp(rng.gauss(0.0004, daily_vol)))
    closes.reverse()
    out, d = [], date.today()
    trading_days = []
    while len(trading_days) < days:
        if d.weekday() < 5:
            trading_days.append(d)
        d -= timedelta(days=1)
    trading_days.reverse()
    for day, close in zip(trading_days, closes):
        rng_day = _rng("bar", ticker, day.isoformat())
        spread = close * daily_vol * 0.8
        open_ = close + rng_day.uniform(-spread, spread)
        high = max(open_, close) + abs(rng_day.gauss(0, spread * 0.6))
        low = min(open_, close) - abs(rng_day.gauss(0, spread * 0.6))
        out.append({"date": day.isoformat(), "open": round(open_, 2), "high": round(high, 2),
                    "low": round(low, 2), "close": round(close, 2),
                    "volume": int(rng_day.uniform(0.6, 1.4) * _base_volume(ticker))})
    return out


def _base_volume(ticker: str) -> float:
    return {"SPY": 70e6, "NVDA": 180e6, "AAPL": 50e6, "SPCX": 60e6}.get(ticker, 25e6)


def quote(ticker: str) -> dict:
    hist = history(ticker, 5)
    last, prev = hist[-1]["close"], hist[-2]["close"]
    return {"price": last, "prev_close": prev, "change": round(last - prev, 2),
            "change_pct": round((last / prev - 1) * 100, 2), "volume": hist[-1]["volume"]}


def expirations() -> List[str]:
    """All weekly Friday expirations within the window (Thursday when Friday is a market holiday)."""
    today = provider.now_ny().date()
    out, d = [], today + timedelta(days=1)
    while (d - today).days <= config.MAX_DAYS_TO_EXPIRY:
        if d.weekday() == 4:
            exp = d - timedelta(days=1) if (d.month, d.day) in ((12, 25), (1, 1), (7, 4)) else d
            out.append(exp.isoformat())
        d += timedelta(days=1)
    return out


def raw_chain(ticker: str, expiration: str, spot: float) -> Dict[str, List[dict]]:
    """Rows shaped like yfinance's option_chain DataFrames (records)."""
    p = profile(ticker)
    step = p["step"]
    T = max(provider.years_to_expiry(expiration), 1 / 365)
    rng = _rng("chain", ticker, expiration, date.today().isoformat())
    center = round(spot / step) * step
    n = 24
    strikes = [round(center + i * step, 2) for i in range(-n, n + 1)]
    calls, puts = [], []
    for k in strikes:
        moneyness = math.log(k / spot)
        iv = p["iv"] * (1 + 0.9 * moneyness * moneyness / max(T, 0.02) * 0.02) - 0.08 * moneyness
        iv = max(iv, 0.05)
        dist = abs(k - spot) / (spot * p["iv"] * math.sqrt(T) + 1e-9)
        round_bonus = 2.2 if k % (step * 4) == 0 else 1.0
        base_oi = 4000 * math.exp(-0.5 * dist * dist) * round_bonus + 150
        for kind, bucket in (("call", calls), ("put", puts)):
            # calls carry more OI above spot, puts below - creates realistic walls
            skew = 1.5 if (kind == "call" and k > spot) or (kind == "put" and k < spot) else 0.7
            oi = int(base_oi * skew * rng.uniform(0.6, 1.4))
            volume = int(oi * rng.uniform(0.05, 0.6))
            if rng.random() < 0.04:  # sprinkle unusual activity
                volume = int(oi * rng.uniform(2.2, 6.0)) + 600
            theo = bs.price(kind, spot, k, T, config.RISK_FREE_RATE, iv)
            half_spread = max(0.01, theo * 0.03)
            closed = not provider.is_market_open()
            bucket.append({
                "contractSymbol": f"{ticker}{expiration.replace('-', '')[2:]}{kind[0].upper()}{int(k * 1000):08d}",
                "strike": k,
                "lastPrice": round(theo * rng.uniform(0.97, 1.03), 2),
                # mimic the after-hours zero quotes yfinance returns
                "bid": 0.0 if closed else round(max(theo - half_spread, 0.0), 2),
                "ask": 0.0 if closed else round(theo + half_spread, 2),
                "volume": volume,
                "openInterest": oi,
                "impliedVolatility": iv,
                "inTheMoney": (spot > k) if kind == "call" else (spot < k),
            })
    return {"calls": calls, "puts": puts}


def earnings_date(ticker: str):
    if ticker not in EARNINGS_OFFSETS:
        return None
    return (date.today() + timedelta(days=EARNINGS_OFFSETS[ticker])).isoformat()
