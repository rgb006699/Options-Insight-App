# Options Insight — Web (Step 2)

Desktop dashboard built with Next.js 16 (App Router), TypeScript, Tailwind CSS 4, Recharts and SWR.
All data comes from the backend REST API described in [`../shared/API_SCHEMA.md`](../shared/API_SCHEMA.md).
`src/lib/types.ts` mirrors that document, so update both together.

## Run

```bash
# 1) backend (from the repo root)
cd backend && .venv/bin/uvicorn app.main:app --port 8000
# 2) web
cd web && npm install && npm run dev
```

Open http://localhost:3000. If the API is elsewhere, set `NEXT_PUBLIC_API_BASE` in `.env.local` (see `.env.example`).

## Layout

| Column | Component | What it shows |
|---|---|---|
| Left | `Watchlist` | 10 tickers: price, change, IV regime + IV Rank, AI news sentiment, earnings D-day (amber ⚠ within 7 days) |
| Center | `TickerHeader` | Price, ATM IV, IV Rank, HV30, expected move per expiration, put/call ratio, net GEX, earnings warning |
| | `PriceGexChart` | Price chart with call wall / put wall / gamma flip lines and the expected-move band, plus GEX by strike on the same price scale |
| | `StrategyPanel` | Scored strategy cards with max profit/loss, win probability, EV, break-evens, reasons, entry/exit scenarios |
| | `Simulator` | Leg editor (side, call/put, expiration, strike stepping), scenario price and IV sliders, P&L curve (expiry vs today), price × date heatmap, Greeks in Korean, save as paper position |
| | `Positions` | Paper positions with live value, P&L, daily theta, close/delete |
| Right | `NewsFeed` | Hourly AI news briefing (all / selected ticker / macro), manual refresh |
| | `UnusualFeed` | Unusual options activity across the watchlist, market put/call summary |

Every panel shows a data-source badge (실시간 / 캐시 / 지연 / 샘플), so offline sample data is never mistaken for real quotes.

## Notes
- The page is a client app inside `<Suspense>`. With Cache Components on, Next.js 16 forbids reading the clock during prerender (`node_modules/next/dist/docs/messages/blocking-prerender-current-time-client.md`). Time is read through `useNow()` (`useSyncExternalStore`), which is 0 on the server.
- `npm run build`, `npx tsc --noEmit` and `npm run lint` all pass.
