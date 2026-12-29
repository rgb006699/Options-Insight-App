"""Daily log of option-implied price ranges. Free sources have no option history, so it is collected from now on."""
import json
from typing import List

from . import store


def has(ticker: str, day: str) -> bool:
    return bool(store.execute("SELECT 1 AS ok FROM forecast_log WHERE ticker=? AND day=?", (ticker, day)).rows)


def add(ticker: str, day: str, spot: float, ranges: List[dict]) -> None:
    store.execute("INSERT OR IGNORE INTO forecast_log(ticker, day, spot, ranges) VALUES (?,?,?,?)",
                  (ticker, day, float(spot), json.dumps(ranges)))


def rows() -> List[dict]:
    return [dict(r, ranges=json.loads(r["ranges"]))
            for r in store.execute("SELECT ticker, day, spot, ranges FROM forecast_log ORDER BY day").rows]
