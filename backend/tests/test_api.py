def test_health(client):
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    body = r.json()
    assert body["data_mode"] == "mock" and len(body["watchlist"]) == 14


def test_watchlist(client):
    items = client.get("/api/v1/watchlist").json()["items"]
    assert [i["ticker"] for i in items][:2] == ["SPY", "NVDA"]
    orcl = next(i for i in items if i["ticker"] == "ORCL")
    assert orcl["earnings"]["warning"] is True
    spy = next(i for i in items if i["ticker"] == "SPY")
    assert spy["earnings"]["date"] is None


def test_unknown_ticker_404(client):
    assert client.get("/api/v1/tickers/ZZZZ/overview").status_code == 404


def test_overview_chain_gex_flow(client):
    ov = client.get("/api/v1/tickers/nvda/overview").json()
    assert ov["ticker"] == "NVDA" and ov["volatility"]["expected_moves"]
    exp = ov["expirations"][0]
    ch = client.get(f"/api/v1/tickers/NVDA/chain?expiration={exp}").json()
    assert ch["calls"] and {"delta", "gamma", "theta", "vega", "mark_source"} <= set(ch["calls"][0])
    assert client.get("/api/v1/tickers/NVDA/chain?expiration=2099-01-01").status_code == 422
    g = client.get("/api/v1/tickers/NVDA/gex").json()
    assert g["call_wall"] and g["put_wall"]
    f = client.get("/api/v1/tickers/NVDA/flow").json()
    assert all(u["vol_oi_ratio"] is None or u["vol_oi_ratio"] >= 2.0 for u in f["unusual"])
    assert f["put_call_history"]


def test_call_put_today(client):
    body = client.get("/api/v1/flow/call-put?top=5").json()
    t = body["total"]
    assert len(body["tickers"]) == 14
    assert t["call_volume"] == sum(r["call_volume"] for r in body["tickers"])
    assert abs(t["call_pct"] + t["put_pct"] - 100) < 0.2
    for r in body["tickers"]:
        assert len(r["top_calls"]) <= 3 and all(c["type"] == "call" for c in r["top_calls"])
    assert len(body["popular_calls"]) <= 5 and len(body["popular_puts"]) <= 5
    vols = [c["volume"] for c in body["popular_puts"]]
    assert vols == sorted(vols, reverse=True)
    assert all(c["type"] == "put" for c in body["popular_puts"])


def test_unusual_feed(client):
    body = client.get("/api/v1/flow/unusual?limit=10").json()
    assert len(body["items"]) <= 10
    premiums = [i["premium"] for i in body["items"]]
    assert premiums == sorted(premiums, reverse=True)


def test_strategies(client):
    body = client.get("/api/v1/tickers/SPCX/strategies").json()
    scores = [s["score"] for s in body["strategies"]]
    assert scores == sorted(scores, reverse=True)
    top = body["strategies"][0]
    assert {"max_profit", "max_loss", "probability_of_profit", "expected_value", "breakevens"} <= set(top["metrics"])
    assert body["disclaimer"]


def test_simulate_fills_from_chain(client):
    exp = client.get("/api/v1/tickers/AAPL/expirations").json()["expirations"][-1]["date"]
    chain = client.get(f"/api/v1/tickers/AAPL/chain?expiration={exp}").json()
    k = min(chain["calls"], key=lambda c: abs(c["strike"] - chain["spot"]))["strike"]
    body = {"ticker": "AAPL", "legs": [{"type": "call", "side": "long", "strike": k, "expiration": exp}]}
    r = client.post("/api/v1/simulate", json=body)
    assert r.status_code == 200, r.text
    sim = r.json()
    assert sim["legs"][0]["premium"] > 0 and sim["curve"] and sim["heatmap"]["pnl"]
    shifted = client.post("/api/v1/simulate", json=dict(body, iv_shift=-0.1)).json()
    assert shifted["curve"][60]["pnl_today"] < sim["curve"][60]["pnl_today"]
    bad = dict(body, legs=[{"type": "call", "side": "long", "strike": 1.23, "expiration": exp}])
    assert client.post("/api/v1/simulate", json=bad).status_code == 422


def test_paper_trading_lifecycle(client):
    strat = client.get("/api/v1/tickers/MSFT/strategies").json()["strategies"][0]
    r = client.post("/api/v1/positions", json={"ticker": "MSFT", "strategy_name": strat["name"],
                                                "legs": strat["legs"], "note": "test"})
    assert r.status_code == 201, r.text
    pos = r.json()
    assert pos["status"] == "open" and pos["greeks"] is not None
    # valued at the same marks it was entered at -> no phantom P&L on day 0
    assert abs(pos["unrealized_pnl"]) < 1
    listing = client.get("/api/v1/positions").json()
    assert listing["totals"]["open_count"] >= 1
    closed = client.post(f"/api/v1/positions/{pos['id']}/close").json()
    assert closed["status"] == "closed"
    assert client.post(f"/api/v1/positions/{pos['id']}/close").status_code == 422
    assert client.delete(f"/api/v1/positions/{pos['id']}").status_code == 204
    assert client.get(f"/api/v1/positions/{pos['id']}").status_code == 404


def test_news_job_mock(client):
    from app.news import service

    res = service.run_news_job(allow_llm=False)
    assert res["source"] == "mock" and res["new"] > 0
    body = client.get("/api/v1/news").json()
    assert body["items"] and len(body["items"][0]["analysis"]["summary_ko"]) == 3
    macro = client.get("/api/v1/news?category=macro").json()["items"]
    assert macro and all(i["ticker"] is None for i in macro)


def test_every_watchlist_ticker_is_fully_configured():
    from app import config
    from app.data import mock
    from app.news import analyzer
    for t in config.WATCHLIST:
        assert t in config.COMPANY_NAMES and t in mock.PROFILES and t in analyzer.TICKER_KO
        assert (t in mock.EARNINGS_OFFSETS) != (t in config.ETFS)
