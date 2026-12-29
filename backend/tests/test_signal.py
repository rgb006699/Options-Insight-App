import math

import numpy as np
import pytest

from app import config
from app.engine import signal

UP = [100 * 1.004 ** i * (1 + 0.004 * math.sin(i)) for i in range(120)]
DOWN = list(reversed(UP))
LEVELS = {"call_wall": 110, "put_wall": 90, "gamma_flip": 98}


def mix(call, put):
    return {"pcr_volume": put / call, "call_pct": call / (call + put) * 100, "call_premium": call, "put_premium": put,
            "sentiment": "bullish" if call > put else "bearish"}


def read(closes, m, unusual=(), news=None):
    s = signal.ticker_signals(closes, m, list(unusual), LEVELS, 100, {"score": news, "count": 3, "label": "neutral"})
    return signal.combine(s), {x["key"]: x for x in s}


def test_everything_pointing_one_way_picks_that_side():
    call, _ = read(UP, mix(300, 100), [{"type": "call", "premium": 9}], 0.4)
    put, _ = read(DOWN, mix(100, 300), [{"type": "put", "premium": 9}], -0.4)
    assert call["verdict"] == "bullish" and call["call_pct"] > 75
    assert put["verdict"] == "bearish" and put["put_pct"] > 65
    assert call["call_pct"] + call["put_pct"] == 100


def test_missing_data_is_left_out_not_counted_as_neutral():
    r, keys = read([100.0] * 10, mix(300, 100))
    assert set(keys) == {"volume", "premium", "gamma"}
    assert r["call_pct"] > 70
    assert signal.combine([])["call_pct"] is None


def test_news_and_volume_use_the_labels_shown_elsewhere():
    _, keys = read(UP, mix(300, 100), news=0.1)
    assert keys["news"]["lean"] == "neutral" and keys["news"]["score"] > signal.LEAN
    assert keys["volume"]["lean"] == "bullish"


def test_weights_sum_to_one_and_verdict_needs_a_clear_lead():
    assert sum(signal.WEIGHTS.values()) == pytest.approx(1)
    assert [signal.split(c)["verdict"] for c in (43, 44, 56, 57)] == ["bearish", "neutral", "neutral", "bullish"]


def test_chart_series_never_looks_ahead():
    rng = np.random.default_rng(1)
    c = list(100 * np.exp(np.cumsum(rng.normal(0, 0.02, 200))))
    full, cut = signal.chart_series(c), signal.chart_series(c[:150])
    for k in signal.CHART:
        assert full[k][149] == pytest.approx(cut[k][-1])


def test_past_record_is_about_half_on_random_prices():
    rng = np.random.default_rng(2)
    closes = {str(i): list(100 * np.exp(np.cumsum(rng.normal(0, 0.01, 500)))) for i in range(20)}
    r = signal.past_record(closes)
    assert r["base_up_pct"] == pytest.approx(50, abs=5)
    assert all(abs(g["up_pct"] - r["base_up_pct"]) < 6 for g in r["by_lean"].values())
    assert signal.past_record({"NEW": [1.0] * 5})["n"] == 0


def test_signals_endpoint(client):
    r = client.get("/api/v1/signals").json()
    assert [t["ticker"] for t in r["tickers"]] == list(config.WATCHLIST)
    for t in r["tickers"] + [r["overall"]]:
        assert t["call_pct"] + t["put_pct"] == 100 and 0 <= t["call_pct"] <= 100
    assert r["record"]["horizon"] == 5 and r["record"]["n"] > 0 and r["source"] == "mock"
