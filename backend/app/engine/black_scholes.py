"""Black-Scholes-Merton pricing, Greeks and implied volatility (pure Python, no SciPy)."""
import math
from typing import Dict, Optional

SQRT_2PI = math.sqrt(2.0 * math.pi)
MIN_T = 1.0 / (365.0 * 24.0)  # one hour, avoids division by zero at expiry


def norm_pdf(x: float) -> float:
    return math.exp(-0.5 * x * x) / SQRT_2PI


def norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _d1_d2(S: float, K: float, T: float, r: float, sigma: float, q: float = 0.0):
    T = max(T, MIN_T)
    sigma = max(sigma, 1e-4)
    vol_sqrt_t = sigma * math.sqrt(T)
    d1 = (math.log(S / K) + (r - q + 0.5 * sigma * sigma) * T) / vol_sqrt_t
    return d1, d1 - vol_sqrt_t, T, sigma


def intrinsic(option_type: str, S: float, K: float) -> float:
    return max(S - K, 0.0) if option_type == "call" else max(K - S, 0.0)


def price(option_type: str, S: float, K: float, T: float, r: float, sigma: float, q: float = 0.0) -> float:
    if T <= 0:
        return intrinsic(option_type, S, K)
    d1, d2, T, sigma = _d1_d2(S, K, T, r, sigma, q)
    disc_q, disc_r = math.exp(-q * T), math.exp(-r * T)
    if option_type == "call":
        return S * disc_q * norm_cdf(d1) - K * disc_r * norm_cdf(d2)
    return K * disc_r * norm_cdf(-d2) - S * disc_q * norm_cdf(-d1)


def greeks(option_type: str, S: float, K: float, T: float, r: float, sigma: float, q: float = 0.0) -> Dict[str, float]:
    """Per-share Greeks. theta is per calendar day, vega and rho per 1 vol/rate point (1%)."""
    d1, d2, T, sigma = _d1_d2(S, K, T, r, sigma, q)
    disc_q, disc_r = math.exp(-q * T), math.exp(-r * T)
    pdf_d1 = norm_pdf(d1)
    sqrt_t = math.sqrt(T)
    gamma = disc_q * pdf_d1 / (S * sigma * sqrt_t)
    vega = S * disc_q * pdf_d1 * sqrt_t / 100.0
    common_theta = -(S * disc_q * pdf_d1 * sigma) / (2.0 * sqrt_t)
    if option_type == "call":
        delta = disc_q * norm_cdf(d1)
        theta = common_theta - r * K * disc_r * norm_cdf(d2) + q * S * disc_q * norm_cdf(d1)
        rho = K * T * disc_r * norm_cdf(d2) / 100.0
    else:
        delta = -disc_q * norm_cdf(-d1)
        theta = common_theta + r * K * disc_r * norm_cdf(-d2) - q * S * disc_q * norm_cdf(-d1)
        rho = -K * T * disc_r * norm_cdf(-d2) / 100.0
    return {"delta": delta, "gamma": gamma, "theta": theta / 365.0, "vega": vega, "rho": rho}


def implied_vol(option_type: str, market_price: float, S: float, K: float, T: float, r: float,
                q: float = 0.0) -> Optional[float]:
    """Bisection IV solver. Returns None if the price is outside no-arbitrage bounds."""
    if market_price is None or market_price <= 0 or T <= 0:
        return None
    lower_bound = intrinsic(option_type, S * math.exp(-q * T), K * math.exp(-r * T))
    if market_price < lower_bound - 1e-6:
        return None
    lo, hi = 1e-3, 5.0
    if price(option_type, S, K, T, r, hi, q) < market_price:
        return None
    for _ in range(100):
        mid = 0.5 * (lo + hi)
        if price(option_type, S, K, T, r, mid, q) > market_price:
            hi = mid
        else:
            lo = mid
        if hi - lo < 1e-5:
            break
    return 0.5 * (lo + hi)


def prob_above(S: float, K: float, T: float, r: float, sigma: float) -> float:
    """Risk-neutral probability that the price ends above K at T (= N(d2))."""
    if T <= 0:
        return 1.0 if S > K else 0.0
    _, d2, _, _ = _d1_d2(S, K, T, r, sigma)
    return norm_cdf(d2)
