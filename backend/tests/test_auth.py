from app import config


def test_access_code_required_when_set(client, monkeypatch):
    monkeypatch.setattr(config, "ACCESS_CODE", "s3cret")
    r = client.get("/api/v1/watchlist")
    assert r.status_code == 401 and "접근 코드" in r.json()["detail"]
    assert client.get("/api/v1/watchlist", headers={"X-Access-Code": "wrong"}).status_code == 401
    assert client.get("/api/v1/watchlist", headers={"X-Access-Code": "s3cret"}).status_code == 200
    assert client.get("/api/v1/watchlist?code=s3cret").status_code == 200


def test_open_paths_and_preflight(client, monkeypatch):
    monkeypatch.setattr(config, "ACCESS_CODE", "s3cret")
    assert client.get("/api/v1/health").status_code == 200
    assert client.get("/").status_code == 200
    pre = client.options("/api/v1/watchlist", headers={
        "Origin": "https://rgb006699.github.io", "Access-Control-Request-Method": "GET",
        "Access-Control-Request-Headers": "x-access-code"})
    assert pre.status_code == 200


def test_no_code_configured_is_open(client, monkeypatch):
    monkeypatch.setattr(config, "ACCESS_CODE", "")
    assert client.get("/api/v1/watchlist").status_code == 200
