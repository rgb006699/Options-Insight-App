"""Price distribution at expiry: implied by option quotes (volatility smile) or by past movement (lognormal at HV).

Everything downstream (probabilities, expected value, forecast ranges) reads from one `Dist`, so numbers agree.
Option-implied probabilities are risk-neutral: they include a risk premium and are not a forecast of direction.
"""
import math
from dataclasses import dataclass, field, replace
from typing import Callable, List, Optional, Tuple

import numpy as np

from .. import config
from . import black_scholes as bs

POINTS = 801
SPAN_SD = 8.0
FIT_SD = 3.0       # fit the smile where quotes are liquid; far wings distort the middle
MIN_BID = 0.05


@dataclass
class Dist:
    x: np.ndarray                       # price edges, ascending
    cdf: np.ndarray                     # P(price <= x)
    spot: float
    T: float
    model: str                          # "smile" | "flat" | "history"
    iv_at: Callable[[float], float] = field(repr=False, default=None)
    reprice_error_pct: Optional[float] = None   # mean |model - quote| as % of spot

    def prob_below(self, k: float) -> float:
        return float(np.interp(k, self.x, self.cdf, left=0.0, right=1.0))

    def prob_above(self, k: float) -> float:
        return 1.0 - self.prob_below(k)

    def quantile(self, p: float) -> float:
        return float(np.interp(p, self.cdf, self.x))

    def range(self) -> dict:
        lo95, lo68, mid, hi68, hi95 = (round(self.quantile(p), 2) for p in (0.025, 0.16, 0.5, 0.84, 0.975))
        return {"lo95": lo95, "lo68": lo68, "median": mid, "hi68": hi68, "hi95": hi95}

    def profit(self, pnl: Callable[[float], float]) -> Tuple[float, float]:
        """(probability of profit, expected value) of a payoff at expiry."""
        v = np.array([pnl(float(s)) for s in self.x])
        mass = np.diff(self.cdf)
        a, b = v[:-1], v[1:]
        crossing = (a > 0) != (b > 0)
        width = np.where(crossing, np.abs(b - a), 1.0)
        share = np.where(crossing, np.maximum(a, b) / width, (a > 0).astype(float))
        pop = float((mass * share).sum())
        ev = float((mass * (a + b) / 2).sum())
        return min(1.0, max(0.0, pop)), ev

    def touch(self, k: float) -> float:
        """Approximate probability of trading at `k` at any time before expiry (reflection formula at that strike's IV)."""
        if k == self.spot:
            return 1.0
        sd = max(self.iv_at(k), 1e-4) * math.sqrt(max(self.T, bs.MIN_T))
        nu = config.RISK_FREE_RATE * self.T - 0.5 * sd * sd
        b = math.log(k / self.spot)
        s = 1.0 if b > 0 else -1.0
        p = bs.norm_cdf((-s * b + s * nu) / sd) + math.exp(min(50.0, 2 * nu * b / (sd * sd))) * \
            bs.norm_cdf((-s * b - s * nu) / sd)
        finish = self.prob_above(k) if b > 0 else self.prob_below(k)
        return min(1.0, max(finish, p))

    def scaled(self, spot: float) -> "Dist":
        """Same shape around another spot (the smile moves with the price)."""
        f, base = spot / self.spot, self.iv_at
        return replace(self, x=self.x * f, spot=spot, iv_at=lambda k: base(k / f))


def _edges(spot: float, sigma: float, T: float) -> np.ndarray:
    sd = max(sigma, 0.01) * math.sqrt(max(T, bs.MIN_T))
    return spot * np.exp(np.linspace(-SPAN_SD * sd, SPAN_SD * sd, POINTS))


def lognormal(spot: float, sigma: float, T: float, model: str = "flat") -> Dist:
    T, sigma = max(T, bs.MIN_T), max(sigma, 0.01)
    x = _edges(spot, sigma, T)
    cdf = np.array([1.0 - bs.prob_above(spot, float(k), T, config.RISK_FREE_RATE, sigma) for k in x])
    cdf[0], cdf[-1] = 0.0, 1.0
    return Dist(x=x, cdf=cdf, spot=spot, T=T, model=model, iv_at=lambda k: sigma)


def _with_tails(smile: Callable[[float], float], spot: float, sd: float) -> Callable[[float], float]:
    """Continue the smile past its last quote with a slope that fades out. Going flat at once would bend the
    price curve there and put a false bump of probability at that strike."""
    lo, hi = (math.log(k / spot) for k in smile.bounds)
    iv = lambda x: smile(spot * math.exp(x))
    step = (hi - lo) * 0.02
    slope_lo, slope_hi = (iv(lo + step) - iv(lo)) / step, (iv(hi) - iv(hi - step)) / step

    def at(k: float) -> float:
        x = math.log(k / spot)
        if x < lo:
            return max(0.01, iv(lo) - slope_lo * sd * (1 - math.exp((x - lo) / sd)))
        if x > hi:
            return max(0.01, iv(hi) + slope_hi * sd * (1 - math.exp((hi - x) / sd)))
        return iv(x)

    return at


def from_smile(spot: float, T: float, atm: float, iv_at: Callable[[float], float]) -> Dist:
    """Breeden-Litzenberger: the slope of call prices across strikes gives the cumulative probability."""
    T, r = max(T, bs.MIN_T), config.RISK_FREE_RATE
    x = _edges(spot, atm, T)
    iv = np.array([iv_at(float(k)) for k in x])
    # Light smoothing, so a small corner in the fitted smile does not put false mass at one price.
    half = POINTS // 16
    w = np.exp(-0.5 * (np.arange(-half, half + 1) / (half / 4)) ** 2)
    iv = np.convolve(np.pad(iv, half, mode="edge"), w / w.sum(), "valid")
    calls = np.array([bs.price("call", spot, float(k), T, r, float(v)) for k, v in zip(x, iv)])
    raw = 1.0 + np.gradient(calls, x) * math.exp(r * T)
    mass = np.clip(np.diff(raw), 0.0, None)     # quote noise can imply slightly negative mass
    cdf = np.concatenate([[0.0], np.cumsum(mass) / mass.sum()])
    mean = float((np.diff(cdf) * (x[1:] + x[:-1]) / 2).sum())
    x = x * (spot * math.exp(r * T) / mean)     # keep the average at the forward price
    return Dist(x=x, cdf=cdf, spot=spot, T=T, model="smile",
                iv_at=lambda k: float(np.interp(k, x, iv)))


def _reprice_error(d: Dist, quotes: List[Tuple[str, float, float]]) -> float:
    mass, mid = np.diff(d.cdf), (d.x[1:] + d.x[:-1]) / 2
    disc = math.exp(-config.RISK_FREE_RATE * d.T)
    err = [abs(disc * float((mass * np.maximum(mid - k if kind == "call" else k - mid, 0)).sum()) - mark)
           for kind, k, mark in quotes]
    return float(np.mean(err)) / d.spot * 100


def implied(chain: dict, T: float, iv_shift: float = 0.0) -> Optional[Dist]:
    """Distribution implied by one expiration. Uses the smile only if it reprices the quotes better than one IV."""
    from ..data import options_chain    # imports the engine package itself

    spot, atm = chain["spot"], options_chain.atm_iv(chain)
    if not atm:
        return None
    flat = lognormal(spot, atm, T)
    reach = max(0.02, FIT_SD * atm * math.sqrt(max(T, bs.MIN_T)))
    rows = [c for c in chain["calls"] if c["strike"] >= spot] + [c for c in chain["puts"] if c["strike"] < spot]
    rows = [c for c in rows if c["strike"] > 0 and abs(math.log(c["strike"] / spot)) <= reach and c["mark"] > MIN_BID]
    smile = options_chain.fit_smile([(c["strike"], c["iv"], c["open_interest"] + c["volume"]) for c in rows], spot)
    if smile:
        smile = _with_tails(smile, spot, atm * math.sqrt(max(T, bs.MIN_T)))
    best = flat
    if rows:
        quotes = [(c["type"], c["strike"], c["mark"]) for c in rows]
        flat.reprice_error_pct = _reprice_error(flat, quotes)
        if smile:
            fitted = from_smile(spot, T, atm, smile)
            fitted.reprice_error_pct = _reprice_error(fitted, quotes)
            if fitted.reprice_error_pct <= flat.reprice_error_pct:
                best = fitted
    if not iv_shift:
        return best
    atm = max(0.01, atm + iv_shift)
    if best.model == "flat":
        return lognormal(spot, atm, T)
    return from_smile(spot, T, atm, lambda k: max(0.01, smile(k) + iv_shift))
