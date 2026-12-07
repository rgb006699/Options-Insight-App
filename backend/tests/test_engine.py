from datetime import datetime, timedelta, timezone

import pytest

from app.data import mock, options_chain, provider
from app.engine import black_scholes as bs
from app.engine import gex, strategy
from app.engine import volatility as vol
from app.news import analyzer


def test_black_scholes_reference_values():
    # Hull textbook example: S=K=100, T=1, r=5%, sigma=20%
    assert bs.price("call", 100, 100, 1, 0.05, 0.2) == pytest.approx(10.4506, abs=1e-3)
    assert bs.price("put", 100, 100, 1, 0.05, 0.2) == pytest.approx(5.5735, abs=1e-3)


def test_put_call_parity_and_greeks_signs():
    S, K, T, r, s = 120, 115, 0.3, 0.04, 0.35
    c, p = bs.price("call", S, K, T, r, s), bs.price("put", S, K, T, r, s)
    assert c - p == pytest.approx(S - K * 2.718281828 ** (-r * T), abs=1e-3)
    gc, gp = bs.greeks("call", S, K, T, r, s), bs.greeks("put", S, K, T, r, s)
    assert 0 < gc["delta"] < 1 and -1 < gp["delta"] < 0
    assert gc["gamma"] == pytest.approx(gp["gamma"])
    assert gc["theta"] < 0 and gc["vega"] > 0


def test_implied_vol_roundtrip():
    px = bs.price("put", 50, 55, 0.2, 0.04, 0.42)
    assert bs.implied_vol("put", px, 50, 55, 0.2, 0.04) == pytest.approx(0.42, abs=1e-3)
    assert bs.implied_vol("call", 0.0, 50, 55, 0.2, 0.04) is None


def test_zero_bid_ask_falls_back_to_last_then_theoretical():
    exp = mock.expirations()[1]
    T, dte = provider.years_to_expiry(exp), provider.days_to_expiry(exp)
    theo = round(bs.price("call", 100, 100, T, 0.04, 0.3), 2)
    last = round(theo * 1.05, 2)  # recent trade close to the model value -> kept
    row = {"contractSymbol": "X", "strike": 100, "bid": 0, "ask": 0, "lastPrice": last, "volume": 10,
           "openInterest": 100, "impliedVolatility": 0.00001}
    c = options_chain._normalize(row, "call", 100, T, exp, dte, 0.3)
    assert c["mark"] == last and c["mark_source"] == "last"
    row.update(lastPrice=0)
    c = options_chain._normalize(row, "call", 100, T, exp, dte, 0.3)
    assert c["mark_source"] == "theoretical" and c["mark"] > 0 and c["iv_source"] == "hv_fallback"


def test_expirations_limited_and_spread():
    today = provider.now_ny().date()
    daily = [(today + timedelta(days=i)).isoformat() for i in range(0, 120)]
    exps = options_chain.select_expirations(daily)
    dtes = [provider.days_to_expiry(e) for e in exps]
    assert len(exps) == 5 and min(dtes) >= 1 and max(dtes) <= 60
    assert any(14 <= d <= 45 for d in dtes)  # strategy engine needs this range
    assert options_chain.get_expirations("SPY")["data"] == sorted(options_chain.get_expirations("SPY")["data"])


def test_gex_levels_bracket_spot():
    a = options_chain.get_all_chains("SPY")
    g = gex.compute(a["spot"], a["chains"])
    assert g["call_wall"] >= a["spot"] >= g["put_wall"]
    assert g["regime"] in ("positive", "negative")
    assert g["strikes"] and "net_gex" in g["strikes"][0]


def test_vertical_spread_metrics():
    exp = mock.expirations()[-1]
    legs = [
        {"type": "call", "side": "long", "strike": 100, "expiration": exp, "quantity": 1, "premium": 5.0, "iv": 0.3},
        {"type": "call", "side": "short", "strike": 110, "expiration": exp, "quantity": 1, "premium": 2.0, "iv": 0.3},
    ]
    a = strategy.analyze(legs, 100)
    assert a["net_cost"] == pytest.approx(300)
    assert a["max_loss"] == pytest.approx(-300, abs=1)
    assert a["max_profit"] == pytest.approx(700, abs=1)
    assert a["breakevens"] == [pytest.approx(103, abs=0.1)]
    assert 0 < a["probability_of_profit"] < 1
    assert len(a["heatmap"]["pnl"]) == len(a["heatmap"]["prices"])


def test_naked_call_reports_unlimited_loss():
    exp = mock.expirations()[-1]
    legs = [{"type": "call", "side": "short", "strike": 105, "expiration": exp, "quantity": 1, "premium": 2.0,
             "iv": 0.3}]
    a = strategy.analyze(legs, 100)
    assert a["unlimited_loss"] and a["max_loss"] is None
    assert a["max_profit"] == pytest.approx(200, abs=1)


def test_earnings_warning_penalizes_long_premium():
    a = options_chain.get_all_chains("ORCL")
    chain = a["chains"][-1]
    closes = [100.0] * 60
    base = {c["key"]: c["score"] for c in strategy.recommend(chain, closes, 0, "normal", False)["strategies"]}
    warned = {c["key"]: c["score"] for c in strategy.recommend(chain, closes, 0, "normal", True)["strategies"]}
    assert warned["long_call"] < base["long_call"]
    assert warned["iron_condor"] > base["iron_condor"]


def test_spreads_have_equal_wings_and_sane_prices():
    a = options_chain.get_all_chains("SPY")
    chain = a["chains"][-1]
    cands = strategy.build_candidates(chain)
    ic = cands["iron_condor"][0]
    strikes = sorted(l["strike"] for l in ic)
    assert abs((strikes[1] - strikes[0]) - (strikes[3] - strikes[2])) <= 5  # one strike step on SPY mock
    for key, (legs, _) in cands.items():
        cost = strategy.entry_cost(legs)
        if key in strategy.CREDIT_KEYS:
            assert cost < 0, key


def test_inconsistent_quotes_are_dropped():
    exp = mock.expirations()[-1]
    # short leg priced below the further-OTM long leg: impossible credit spread
    legs = [{"type": "put", "side": "short", "strike": 100, "expiration": exp, "quantity": 1, "premium": 1.0, "iv": 0.3},
            {"type": "put", "side": "long", "strike": 99, "expiration": exp, "quantity": 1, "premium": 1.2, "iv": 0.3}]
    assert not strategy._sane("bull_put_credit_spread", legs)


def test_stale_last_price_replaced_by_model():
    exp = mock.expirations()[1]
    T, dte = provider.years_to_expiry(exp), provider.days_to_expiry(exp)
    row = {"contractSymbol": "X", "strike": 100, "bid": 0, "ask": 0, "lastPrice": 9.0, "volume": 10,
           "openInterest": 100, "impliedVolatility": 0.0}
    c = options_chain._normalize(row, "call", 100, T, exp, dte, 0.3)
    assert c["mark_source"] == "theoretical" and c["mark"] < 9.0


def test_smile_fit_ignores_stale_outliers():
    spot = 100.0
    pts = [(k, 0.20 + 0.5 * (k / spot - 1) ** 2, 100) for k in range(80, 121, 2)]
    pts += [(104, 0.03, 5000), (96, 1.5, 5000)]  # junk prints with big weights
    smile = options_chain.fit_smile(pts, spot)
    assert smile is not None
    assert smile(100) == pytest.approx(0.20, abs=0.02)
    assert smile(200) == pytest.approx(smile(120))  # flat beyond the data


def test_unusual_activity_skips_deep_itm():
    from app.engine import flow

    exp = mock.expirations()[0]
    base = {"expiration": exp, "dte": 5, "open_interest": 100, "volume": 5000, "vol_oi_ratio": 50.0,
            "mark": 1.0, "iv": 0.4, "contract_symbol": "X"}
    near = dict(base, type="call", strike=105, delta=0.3)
    deep = dict(base, type="call", strike=20, delta=1.0, mark=118.0, contract_symbol="Y")
    out = flow.unusual_activity("NVDA", [{"calls": [near, deep], "puts": []}], 100)
    assert [o["strike"] for o in out] == [105]


def test_expected_move():
    em = vol.expected_move(100, 0.365, 36.5)
    assert em["dollars"] == pytest.approx(11.54, abs=0.01)


def test_keyword_fallback_analysis():
    r = analyzer.keyword({"title": "Nvidia beats estimates, raises guidance", "ticker": "NVDA", "category": "ticker"})
    assert r["direction"] == "bullish" and len(r["summary_ko"]) == 3 and r["engine"] == "keyword"
    r = analyzer.keyword({"title": "AMD downgraded amid antitrust probe ahead of earnings", "ticker": "AMD",
                          "category": "ticker"})
    assert r["direction"] == "bearish" and r["iv_impact"] == "expand"
