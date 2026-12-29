"""Where paper-trading positions and logged forecasts live: Turso (hosted SQLite, over its HTTP API) when configured, else local SQLite.

Hosted free tiers wipe the local disk on restart, so positions and logged forecasts — data that can't be refetched —
go to Turso there. Everything else (cache, news) stays in the local SQLite file.
"""
import threading
from dataclasses import dataclass, field
from typing import Any, List, Optional, Sequence

import httpx

from . import config, db
from .data import provider

POSITIONS_SCHEMA = """CREATE TABLE IF NOT EXISTS positions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticker TEXT NOT NULL,
    strategy_name TEXT NOT NULL,
    legs TEXT NOT NULL,
    entry_spot REAL NOT NULL,
    entry_cost REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    note TEXT,
    opened_at TEXT NOT NULL,
    closed_at TEXT,
    close_value REAL
)"""

FORECAST_SCHEMA = """CREATE TABLE IF NOT EXISTS forecast_log (
    ticker TEXT NOT NULL,
    day TEXT NOT NULL,
    spot REAL NOT NULL,
    ranges TEXT NOT NULL,
    PRIMARY KEY (ticker, day)
)"""


@dataclass
class Result:
    rows: List[dict] = field(default_factory=list)
    lastrowid: Optional[int] = None


_schema_ready = False
_lock = threading.Lock()


def using_turso() -> bool:
    return bool(config.TURSO_DATABASE_URL)


def execute(sql: str, args: Sequence[Any] = ()) -> Result:
    if using_turso():
        _ensure_turso_schema()
        return _turso(sql, args)
    with db.connection() as conn:
        cur = conn.execute(sql, tuple(args))
        rows = [dict(r) for r in cur.fetchall()] if cur.description else []
        return Result(rows=rows, lastrowid=cur.lastrowid)


# ---------- Turso over HTTP (Hrana pipeline) ----------

def _turso_url() -> str:
    url = config.TURSO_DATABASE_URL.strip().rstrip("/")
    if url.startswith("libsql://"):
        url = "https://" + url[len("libsql://"):]
    return url + "/v2/pipeline"


def _encode(v: Any) -> dict:
    if v is None:
        return {"type": "null"}
    if isinstance(v, bool):
        return {"type": "integer", "value": str(int(v))}
    if isinstance(v, int):
        return {"type": "integer", "value": str(v)}
    if isinstance(v, float):
        return {"type": "float", "value": v}
    return {"type": "text", "value": str(v)}


def _decode(v: dict) -> Any:
    t = v.get("type")
    if t == "null":
        return None
    if t == "integer":
        return int(v["value"])
    if t == "float":
        return float(v["value"])
    return v.get("value")


def _turso(sql: str, args: Sequence[Any]) -> Result:
    body = {"requests": [{"type": "execute", "stmt": {"sql": sql, "args": [_encode(a) for a in args]}},
                         {"type": "close"}]}
    headers = {"Authorization": f"Bearer {config.TURSO_AUTH_TOKEN}"} if config.TURSO_AUTH_TOKEN else {}
    try:
        r = httpx.post(_turso_url(), json=body, headers=headers, timeout=15)
        r.raise_for_status()
        first = r.json()["results"][0]
    except (httpx.HTTPError, KeyError, IndexError, ValueError) as e:
        raise provider.DataUnavailable(f"position storage (Turso) unreachable: {e}") from e
    if first.get("type") != "ok":
        raise provider.DataUnavailable(f"position storage error: {first.get('error', {}).get('message', first)}")
    res = first["response"]["result"]
    cols = [c["name"] for c in res.get("cols", [])]
    rows = [{c: _decode(v) for c, v in zip(cols, row)} for row in res.get("rows", [])]
    rid = res.get("last_insert_rowid")
    return Result(rows=rows, lastrowid=int(rid) if rid is not None else None)


def _ensure_turso_schema() -> None:
    global _schema_ready
    if _schema_ready:
        return
    with _lock:
        if not _schema_ready:
            _turso(POSITIONS_SCHEMA, ())
            _turso(FORECAST_SCHEMA, ())
            _schema_ready = True
