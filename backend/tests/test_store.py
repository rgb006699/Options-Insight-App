"""Turso path: a fake Hrana endpoint backed by in-memory SQLite stands in for the hosted database."""
import sqlite3

import httpx
import pytest

from app import config, store
from app.data import provider


class FakeTurso:
    def __init__(self):
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        self.calls = []

    def post(self, url, json=None, headers=None, timeout=None):
        self.calls.append((url, headers))
        stmt = json["requests"][0]["stmt"]
        args = [store._decode(a) for a in stmt["args"]]
        cur = self.db.execute(stmt["sql"], args)
        self.db.commit()
        cols = [{"name": d[0]} for d in (cur.description or [])]
        rows = [[store._encode(v) for v in r] for r in cur.fetchall()]
        result = {"cols": cols, "rows": rows, "affected_row_count": cur.rowcount,
                  "last_insert_rowid": str(cur.lastrowid) if cur.lastrowid else None}
        body = {"results": [{"type": "ok", "response": {"type": "execute", "result": result}},
                            {"type": "ok", "response": {"type": "close"}}]}
        return httpx.Response(200, json=body, request=httpx.Request("POST", url))


@pytest.fixture
def turso(monkeypatch):
    fake = FakeTurso()
    monkeypatch.setattr(config, "TURSO_DATABASE_URL", "libsql://oi-test.turso.io")
    monkeypatch.setattr(config, "TURSO_AUTH_TOKEN", "tok")
    monkeypatch.setattr(store, "_schema_ready", False)
    monkeypatch.setattr(store.httpx, "post", fake.post)
    return fake


def test_paper_trading_on_turso(client, turso):
    strat = client.get("/api/v1/tickers/MSFT/strategies").json()["strategies"][0]
    r = client.post("/api/v1/positions", json={"ticker": "MSFT", "strategy_name": strat["name"],
                                               "legs": strat["legs"], "note": "turso"})
    assert r.status_code == 201
    pos = r.json()
    assert client.get("/api/v1/positions").json()["items"][0]["id"] == pos["id"]
    assert client.post(f"/api/v1/positions/{pos['id']}/close").json()["status"] == "closed"
    assert client.delete(f"/api/v1/positions/{pos['id']}").status_code == 204
    assert client.get(f"/api/v1/positions/{pos['id']}").status_code == 404
    url, headers = turso.calls[0]
    assert url == "https://oi-test.turso.io/v2/pipeline" and headers == {"Authorization": "Bearer tok"}


def test_turso_down_is_503(client, monkeypatch):
    monkeypatch.setattr(config, "TURSO_DATABASE_URL", "https://oi-test.turso.io")
    monkeypatch.setattr(store, "_schema_ready", True)

    def boom(*a, **k):
        raise httpx.ConnectError("down")
    monkeypatch.setattr(store.httpx, "post", boom)
    assert client.get("/api/v1/positions").status_code == 503


def test_encode_decode_roundtrip():
    for v in (None, 3, 2.5, "x"):
        assert store._decode(store._encode(v)) == v
