"""SQLite storage: a key/value cache with TTL, news items, and paper-trading positions."""
import json
import sqlite3
import threading
import time
from contextlib import contextmanager
from typing import Any, Optional

from . import config

_lock = threading.RLock()
_initialized = False

SCHEMA = """
CREATE TABLE IF NOT EXISTS cache (
    key TEXT PRIMARY KEY,
    payload TEXT NOT NULL,
    source TEXT NOT NULL,
    updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS news (
    id TEXT PRIMARY KEY,
    ticker TEXT,
    category TEXT NOT NULL,
    title TEXT NOT NULL,
    link TEXT,
    source TEXT,
    published_at TEXT,
    collected_at TEXT NOT NULL,
    analysis TEXT
);
CREATE INDEX IF NOT EXISTS idx_news_ticker ON news(ticker, published_at);
CREATE TABLE IF NOT EXISTS positions (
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
);
CREATE TABLE IF NOT EXISTS forecast_log (
    ticker TEXT NOT NULL,
    day TEXT NOT NULL,
    spot REAL NOT NULL,
    ranges TEXT NOT NULL,
    PRIMARY KEY (ticker, day)
);
"""


def _connect() -> sqlite3.Connection:
    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(config.DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def connection():
    global _initialized
    with _lock:
        conn = _connect()
        try:
            if not _initialized:
                conn.executescript(SCHEMA)
                _initialized = True
            yield conn
            conn.commit()
        finally:
            conn.close()


def reset_for_tests() -> None:
    global _initialized
    _initialized = False


# ---------- cache ----------

def cache_get(key: str, max_age_sec: Optional[float] = None) -> Optional[dict]:
    """Return {"data", "source", "updated_at", "age_sec"} or None when missing/expired."""
    with connection() as conn:
        row = conn.execute("SELECT payload, source, updated_at FROM cache WHERE key=?", (key,)).fetchone()
    if not row:
        return None
    age = time.time() - row["updated_at"]
    if max_age_sec is not None and age > max_age_sec:
        return None
    return {"data": json.loads(row["payload"]), "source": row["source"], "updated_at": row["updated_at"], "age_sec": age}


def cache_set(key: str, data: Any, source: str) -> None:
    with connection() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO cache(key, payload, source, updated_at) VALUES (?,?,?,?)",
            (key, json.dumps(data, default=str), source, time.time()),
        )
