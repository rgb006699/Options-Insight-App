# Free Hosting Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Use Options Insight from any device at $0: dashboard on GitHub Pages, API on Render free tier, paper trades in Turso.

**Architecture:** The web app is already client-only (SWR against the REST API), so a static export works once Cache Components are off for that build. The FastAPI backend gets an access-code check (header `X-Access-Code`, env `ACCESS_CODE`) and a positions store that talks to Turso over its HTTP API when `TURSO_DATABASE_URL` is set and keeps local SQLite otherwise. The cache and news stay in ephemeral SQLite.

**Tech Stack:** Next.js 16.5 static export, GitHub Actions + Pages, FastAPI on Render (render.yaml), Turso HTTP pipeline API via httpx, SwiftUI.

**Spec:** Approved in conversation on 2026-12-09 (option C).

## Global Constraints
- Zero cost: GitHub Pages, Render free web service, Turso free tier.
- No secrets in the repo (it is public); all keys live in Render env vars.
- Local development keeps working unchanged: no `ACCESS_CODE` = open API, no Turso vars = local SQLite.
- Pages URL: `https://rgb006699.github.io/Options-Insight-App/` (basePath `/Options-Insight-App`).

## Review Focus
- Wrong or missing access code → API returns 401 with a Korean message; dashboard re-prompts instead of showing a generic error.
- `/health` and `/` stay open so Render health checks and connection tests work without the code.
- CORS preflight (OPTIONS) must not require the code, or the browser never sends the real request.
- Render cold start (30–60 s) → the dashboard shows a "server waking up" hint instead of failing.
- Turso unreachable → positions endpoints return 503, not 500.

---

### Task 1: Backend access code
**Files:** Modify `backend/app/config.py`, `backend/app/main.py`; Test `backend/tests/test_auth.py`
- [ ] Test: with `ACCESS_CODE` set, `/api/v1/watchlist` → 401 without header, 200 with `X-Access-Code`; `/api/v1/health` → 200 without; OPTIONS preflight → 200.
- [ ] Implement middleware in `main.py`; `config.ACCESS_CODE = _env("ACCESS_CODE", "")`. Compare with `hmac.compare_digest`. Also accept `?code=` for browser checks.
- [ ] Run full backend suite; commit.

### Task 2: Turso positions store
**Files:** Create `backend/app/store.py`; Modify `backend/app/services.py` (positions only); Test `backend/tests/test_store.py`
- [ ] `store.execute(sql: str, args: Sequence) -> Result(rows: list[dict], lastrowid: int | None)`; Turso backend posts to `{url}/v2/pipeline` with `Authorization: Bearer {token}`, `libsql://` rewritten to `https://`, typed args (`integer`/`float`/`text`/`null`), creates the positions table once.
- [ ] Test the Turso request/response mapping with a stubbed httpx transport; positions API tests keep passing on SQLite.
- [ ] Map Turso failures to `provider.DataUnavailable` (→ 503). Commit.

### Task 3: Render config
**Files:** Create `render.yaml`, `backend/runtime.txt` / `.python-version`
- [ ] Web service `options-insight-api`, rootDir `backend`, free plan, `pip install -r requirements.txt`, `uvicorn app.main:app --host 0.0.0.0 --port $PORT`, healthCheckPath `/api/v1/health`, env vars `ACCESS_CODE`, `TURSO_DATABASE_URL`, `TURSO_AUTH_TOKEN`, `GEMINI_API_KEY` (sync: false), `CORS_ORIGINS=https://rgb006699.github.io`.

### Task 4: Static web + Pages
**Files:** Modify `web/next.config.ts`, `web/src/lib/api.ts`, `web/src/components/Dashboard.tsx` (or ui); Create `web/src/components/AccessGate.tsx`, `.github/workflows/pages.yml`
- [ ] `STATIC_EXPORT=1` → `output: "export"`, `basePath: "/Options-Insight-App"`, `cacheComponents`/`partialPrefetching` off, `images.unoptimized`.
- [ ] API base from `NEXT_PUBLIC_API_BASE` at build; code stored in `localStorage["oi.accessCode"]`, sent as `X-Access-Code`; 401 → gate prompt.
- [ ] Workflow: on push to main touching `web/**`, build with Node 22 and deploy via `actions/deploy-pages`. Repo variable `API_BASE` → `NEXT_PUBLIC_API_BASE`.
- [ ] Verify `STATIC_EXPORT=1 npm run build` produces `web/out/index.html`; typecheck + lint.

### Task 5: iOS access code
**Files:** Modify `ios/OptionsInsight/Core/APIClient.swift`, `ios/OptionsInsight/App/OptionsInsightApp.swift`
- [ ] `@AppStorage("accessCode")` field in SettingsSheet; APIClient sends `X-Access-Code` when non-empty; 401 → Korean message pointing to Settings.
- [ ] Build + tests.

### Task 6: Docs, verify, push
- [ ] README "Deploy (free)" section with the user's click-by-click steps.
- [ ] Run backend tests, web build, iOS tests; run backend locally with `ACCESS_CODE` and check the static build against it; commit and push.
