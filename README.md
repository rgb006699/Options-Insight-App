# Options Insight

A personal US stock and options analysis tool for 10 tickers (SPY, NVDA, AAPL, AMZN, SPCX, MSFT, AMD, META, ORCL, NFLX).
It costs $0 to run: free data sources, our own Black-Scholes and GEX calculations, and local or free-tier AI.

> For learning and research only. This is not investment advice. Paper trading only, and no real orders are placed.

| Folder | What | Status |
|---|---|---|
| `backend/` | FastAPI: data collection, Greeks/GEX/flow engines, hourly news + AI, strategy scoring, paper trading | Step 1 ✅ |
| `shared/API_SCHEMA.md` | REST contract shared by web and iOS | Step 1 ✅ |
| `web/` | Next.js desktop dashboard (see `web/README.md`) | Step 2 ✅ |
| `ios/` | SwiftUI iPhone app: watchlist, AI news, touch-drag simulator, paper positions (see `ios/README.md`) | Step 3 ✅ |

## Run the backend

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --reload --port 8000
```

Open http://localhost:8000/docs.

- **Offline / weekend:** `DATA_MODE=mock .venv/bin/uvicorn app.main:app --port 8000` serves realistic synthetic data. In the default `auto` mode, mock data is used automatically when a live source fails. Every response has a `source` field (`live`, `cache`, `stale_cache` or `mock`) so the UI can show what it is displaying.
- **AI summaries:** install [Ollama](https://ollama.com) and run `ollama pull llama3.1:8b`, or set `GEMINI_API_KEY` (free tier) in `backend/.env`. If neither is available, the built-in keyword scorer is used.
- **Tests:** `cd backend && .venv/bin/python -m pytest -q` (runs fully offline)

## How the backend works

```
backend/app/
  config.py            watchlist, limits, env settings
  db.py                SQLite: cache (TTL), news, positions
  data/
    provider.py        cache-first fetch: live → stale cache → mock; market clock
    market.py          quotes, history, earnings date (yfinance)
    options_chain.py   ≤5 expirations spread over 60 days, 15-min cache, mark/IV/Greeks normalization
    mock.py            deterministic offline data
  engine/
    black_scholes.py   price, Greeks, implied vol, probabilities
    gex.py             GEX by strike, call wall, put wall, gamma flip
    volatility.py      HV, IV rank estimate, expected move
    flow.py            unusual activity (Vol/OI ≥ 2), put/call ratios and history
    strategy.py        strategy builder, P&L curve + heatmap, PoP/EV, scoring
    plain_english.py   Korean explanations of the Greeks, IV and expected move
  news/
    collector.py       Yahoo RSS, Google News RSS, Finviz, SEC 8-K, Finnhub
    analyzer.py        Ollama → Gemini → FinBERT (optional) → keyword fallback
    service.py         hourly job, storage, per-ticker sentiment
  services.py          composes the API payloads, paper-trading valuation
  scheduler.py         news every 60 min, market cache warm-up every 15 min
  api/                 routes and request models
```

### Known limits of free data
- **IV Rank / Percentile** are estimates. There is no free IV history, so the current IV is ranked against a year of rolling realized volatility × 1.1.
- **Flow direction** is unknown. Free chains do not say whether a trade was bought or sold, so `bias` assumes calls are bullish and puts are bearish.
- **GEX** uses the standard public-tool assumption: dealers are long calls and short puts.
- **After hours** bid/ask are 0. `mark` then falls back to the last price, then to the Black-Scholes value (`mark_source` says which).
- **SEC EDGAR** rejects requests that carry no contact information. Set `HTTP_USER_AGENT` with your own contact to enable it. Until then that source is skipped.
