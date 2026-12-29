import math
from datetime import date

import numpy as np
import pytest

from app import forecast_log, services
from app.data import mock, options_chain, provider
from app.engine import black_scholes as bs
from app.engine import calibration, distribution, strategy


def make_chain(iv_of, spot=100.0, T=0.1, strikes=range(60, 141, 2)):
    def row(kind, k):
        iv = iv_of(k)
        return {"type": kind, "strike": float(k), "iv": iv, "mark": bs.price(kind, spot, k, T, 0.04, iv),
                "open_interest": 100, "volume": 10}
    return {"spot": spot, "calls": [row("call", k) for k in strikes], "puts": [row("put", k) for k in strikes]}


def skew(k):
    return 0.30 - 0.35 * math.log(k / 100)


def test_flat_smile_matches_black_scholes():
    d = distribution.from_smile(100, 0.1, 0.3, lambda k: 0.3)
    for k in (85, 95, 100, 110):
        assert d.prob_above(k) == pytest.approx(bs.prob_above(100, k, 0.1, 0.04, 0.3), abs=0.005)


def test_smile_reprices_skewed_quotes_better_than_one_iv():
    chain = make_chain(skew)
    d = distribution.implied(chain, 0.1)
    assert d.model == "smile"
    flat = distribution.lognormal(100, 0.3, 0.1)
    quotes = [(c["type"], c["strike"], c["mark"]) for c in chain["puts"] if 85 <= c["strike"] < 100]
    assert distribution._reprice_error(d, quotes) < 0.3 * distribution._reprice_error(flat, quotes)
    assert d.prob_below(82) > flat.prob_below(82)          # downside skew means a fatter left tail


def test_distribution_is_valid_and_centred_on_the_forward():
    d = distribution.implied(make_chain(skew), 0.1)
    assert (np.diff(d.cdf) >= 0).all() and d.cdf[0] == 0 and d.cdf[-1] == pytest.approx(1)
    mean = float((np.diff(d.cdf) * (d.x[1:] + d.x[:-1]) / 2).sum())
    assert mean == pytest.approx(100 * math.exp(0.04 * 0.1), rel=1e-6)
    r = d.range()
    assert r["lo95"] < r["lo68"] < r["median"] < r["hi68"] < r["hi95"]


def test_too_few_quotes_fall_back_to_one_iv():
    assert distribution.implied(make_chain(skew, strikes=(98, 100, 102)), 0.1).model == "flat"


def test_tails_have_no_false_bump_and_ranges_widen_with_time():
    previous = None
    for T in (0.02, 0.05, 0.1, 0.15):
        d = distribution.implied(make_chain(skew, T=T, strikes=range(70, 131)), T)
        edges = np.linspace(d.quantile(0.002), d.quantile(0.998), 61)
        bins = np.diff([d.prob_below(e) for e in edges])
        moves = np.diff(bins)
        signs = np.sign(moves[np.abs(moves) > bins.max() * 0.01])
        assert ((signs[:-1] < 0) & (signs[1:] > 0)).sum() == 0      # never rises again after falling
        r = d.range()
        assert previous is None or (r["lo95"] < previous["lo95"] and r["hi95"] > previous["hi95"])
        previous = r


def test_header_and_chart_show_the_same_range(client):
    moves = client.get("/api/v1/tickers/NVDA/overview").json()["volatility"]["expected_moves"]
    cone = client.get("/api/v1/tickers/NVDA/forecast").json()["cone"]
    assert [(m["lower"], m["upper"]) for m in moves] == [(c["implied"]["lo68"], c["implied"]["hi68"]) for c in cone]


def test_touch_is_at_least_the_finish_probability_and_matches_simulation():
    d = distribution.lognormal(100, 0.3, 0.1)
    rng = np.random.default_rng(1)
    steps = 2000
    dt = 0.1 / steps
    peak, level = np.zeros(8000), np.zeros(8000)
    for _ in range(steps):
        level += (0.04 - 0.045) * dt + 0.3 * math.sqrt(dt) * rng.standard_normal(8000)
        peak = np.maximum(peak, level)
    simulated = (peak >= math.log(1.08)).mean()
    assert d.touch(108) == pytest.approx(simulated, abs=0.02)
    for k in (80, 95, 105, 120):
        assert d.touch(k) >= (d.prob_above(k) if k > 100 else d.prob_below(k))
    assert d.touch(100) == 1


def test_iv_shift_widens_and_scaling_moves_the_range():
    chain = make_chain(skew)
    base, wide = distribution.implied(chain, 0.1), distribution.implied(chain, 0.1, iv_shift=0.2)
    assert wide.range()["hi95"] > base.range()["hi95"] and wide.range()["lo95"] < base.range()["lo95"]
    moved = base.scaled(110)
    assert moved.quantile(0.5) == pytest.approx(base.quantile(0.5) * 1.1)
    assert moved.iv_at(110) == pytest.approx(base.iv_at(100))


def test_analyze_agrees_with_the_distribution():
    exp = mock.expirations()[-1]
    T = provider.years_to_expiry(exp)
    leg = {"type": "call", "side": "long", "strike": 100, "expiration": exp, "quantity": 1, "premium": 3.0, "iv": 0.3}
    d, h = distribution.implied(make_chain(skew, T=T), T), distribution.lognormal(100, 0.2, T, "history")
    a = strategy.analyze([leg], 100, 0.3, implied=d, hist=h)
    assert a["probability_of_profit"] == pytest.approx(d.prob_above(103), abs=0.002)
    assert a["probability_history"] == pytest.approx(h.prob_above(103), abs=0.002)
    assert a["leg_odds"][0]["itm"] == pytest.approx(d.prob_above(100), abs=0.001)


def test_small_expected_values_are_not_a_signal():
    d = distribution.lognormal(100, 0.3, 0.1)
    d.reprice_error_pct = 0.03                  # $3 per contract
    call = [{"type": "call", "quantity": 1}]
    assert strategy.ev_signal(2.0, 300, call, d) == "none"
    assert strategy.ev_signal(40.0, 300, call, d) == "positive"
    assert strategy.ev_signal(-40.0, 300, call, d) == "negative"
    stock = [{"type": "stock", "quantity": 100}, {"type": "call", "quantity": 1}]
    assert strategy.ev_signal(40.0, 9800, stock, d) == "none"   # just interest on $9,800
    d.reprice_error_pct = None
    assert strategy.ev_signal(40.0, 300, call, d) == "none"


def test_calibration_recovers_known_hit_rates():
    rng = np.random.default_rng(3)
    closes = {str(i): list(100 * np.exp(np.cumsum(rng.normal(0, 0.01, 500)))) for i in range(10)}
    r = calibration.history_model(closes, 5)
    assert r["hit68"] == pytest.approx(0.68, abs=0.05) and r["hit95"] == pytest.approx(0.95, abs=0.03)
    assert r["independent_periods"] == (500 - 30 - 5) // 5
    assert calibration.history_model({"NEW": [100.0] * 10}, 5)["n"] == 0


def test_score_log_counts_hits_and_skips_splits_and_pending():
    rng = dict(lo95=90, lo68=95, hi68=105, hi95=110)
    rows = [{"ticker": "A", "day": "2026-01-05", "spot": 100, "ranges": [dict(rng, expiration="2026-01-09"),
                                                                        dict(rng, expiration="2026-03-01")]},
            {"ticker": "B", "day": "2026-01-05", "spot": 100, "ranges": [dict(rng, expiration="2026-01-09")]},
            {"ticker": "S", "day": "2026-01-05", "spot": 1000, "ranges": [dict(rng, expiration="2026-01-09")]}]
    bar = lambda end: [{"date": "2026-01-05", "close": 100}, {"date": "2026-01-09", "close": end}]
    s = calibration.score_log(rows, {"A": bar(102), "B": bar(108), "S": bar(100)}, date(2026, 2, 1))
    assert (s["n"], s["hit68"], s["hit95"], s["pending"]) == (2, 0.5, 1.0, 1)
    assert calibration.score_log([], {}, date(2026, 2, 1))["hit68"] is None


def test_mock_data_is_never_logged(monkeypatch):
    monkeypatch.setattr(provider, "is_market_open", lambda at=None: True)
    services.log_forecast("SPY")
    assert forecast_log.rows() == []


def test_live_forecast_is_logged_once_a_day(monkeypatch):
    chains = options_chain.get_all_chains("SPY")
    monkeypatch.setattr(provider, "is_market_open", lambda at=None: True)
    monkeypatch.setattr(options_chain, "get_all_chains", lambda t: dict(chains, source="live"))
    services.log_forecast("SPY")
    services.log_forecast("SPY")
    rows = forecast_log.rows()
    assert len(rows) == 1 and len(rows[0]["ranges"]) == len(chains["expirations"])
    services.store.execute("DELETE FROM forecast_log")


def test_forecast_endpoint(client):
    f = client.get("/api/v1/tickers/ORCL/forecast").json()
    assert f["earnings_before_expiry"] is True           # mock ORCL reports in 4 days
    assert sum(b["implied"] for b in f["bins"]) == pytest.approx(0.996, abs=0.01)
    above = [s["above"] for s in f["strikes"]]
    assert above == sorted(above, reverse=True) and 5 <= len(above) <= 16
    widths = [c["implied"]["hi68"] - c["implied"]["lo68"] for c in f["cone"]]
    assert widths == sorted(widths)
    assert client.get("/api/v1/tickers/ORCL/forecast?expiration=2099-01-01").status_code == 422


def test_calibration_endpoint(client):
    c = client.get("/api/v1/calibration").json()
    assert [h["horizon"] for h in c["history_model"]] == [5, 10, 21]
    assert c["source"] == "mock" and c["implied_model"]["n"] == 0


def test_short_history_has_no_past_movement_values(client, monkeypatch):
    monkeypatch.setattr(services, "_closes", lambda t: [100.0] * 10)
    f = client.get("/api/v1/tickers/SPCX/forecast").json()
    assert f["cone"][0]["history"] is None and f["bins"][0]["history"] is None
