# Options Insight

A personal US stock and options analysis tool for 14 tickers (SPY, NVDA, AAPL, AMZN, SPCX, MSFT, AMD, META, ORCL, NFLX, QQQ, IWM, MU, TSLA).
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

## Deploy for free (use it from any device)

The dashboard goes to GitHub Pages, the API to Render's free tier, and paper trades to Turso (hosted SQLite).
Nothing secret is committed: every key below is typed into the hosts' own settings pages.

1. **Turso (paper trades).** Sign up at turso.tech → create a database → copy its URL (`libsql://….turso.io`)
   and create a database token.
2. **Render (API).** Sign up at render.com with GitHub → **New → Blueprint** → pick this repo. It reads
   `render.yaml` and asks for:
   - `ACCESS_CODE`: any long passphrase you choose. Every app/browser will ask for it once.
   - `TURSO_DATABASE_URL`, `TURSO_AUTH_TOKEN`: from step 1.
   - `GEMINI_API_KEY`: optional (free key from Google AI Studio). Without it, news uses keyword scoring.
   When it's live, open `https://<your-service>.onrender.com/api/v1/health`.
3. **GitHub Pages (dashboard).** In this repo: **Settings → Pages → Source: GitHub Actions**. Then
   **Settings → Secrets and variables → Actions → Variables → New variable**: `API_BASE` =
   `https://<your-service>.onrender.com/api/v1`. Re-run the "Deploy dashboard to GitHub Pages" workflow
   (Actions tab). The dashboard is then at `https://<user>.github.io/Options-Insight-App/`.
4. **iPhone.** Settings (⚙︎) → server address = the Render URL above, access code = your `ACCESS_CODE`.

Notes: the free API sleeps after ~15 min idle, so the first request takes 30–60 s (the dashboard says so).
If Yahoo blocks Render's servers, responses show the 지연/샘플 (delayed/sample) badge instead of live data.
Ollama isn't available on the hosted API. Local development is unchanged: with no `ACCESS_CODE` and no
Turso variables, the API is open and stores everything in `backend/data/`.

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
    distribution.py    price distribution from the volatility smile or past movement: PoP, EV, touch odds
    calibration.py     hit rates of past forecasts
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
- **Probabilities** come from option quotes (risk-neutral), not from a view on direction. The past-movement version assumes the last 30 days' volatility continues and knows nothing about earnings.
- **Option-implied hit rates** need a history no free source has. The API logs each ticker's ranges once per trading day while it runs during market hours, and scores them after expiry.
- **Flow direction** is unknown. Free chains do not say whether a trade was bought or sold, so `bias` assumes calls are bullish and puts are bearish.
- **GEX** uses the standard public-tool assumption: dealers are long calls and short puts.
- **After hours** bid/ask are 0. `mark` then falls back to the last price, then to the Black-Scholes value (`mark_source` says which).
- **SEC EDGAR** rejects requests that carry no contact information. Set `HTTP_USER_AGENT` with your own contact to enable it. Until then that source is skipped.
