# Options Insight — iOS (SwiftUI)

iPhone app that talks to the local backend (`/backend`) using the contract in `/shared/API_SCHEMA.md`.
Dark mode only, same palette as the web dashboard (emerald = gain, coral = loss, amber = caution).

## Tabs

| Tab | What it does |
|---|---|
| 관심종목 | Watchlist (auto-refresh 60 s). Tap a ticker for price chart with call wall / put wall / gamma flip and the ~30-day expected-move band, GEX by strike, AI strategy cards and unusual flow. “시뮬레이터에서 조정하기” sends a card to the simulator. |
| AI 뉴스 | News with 3-line Korean summaries, direction, IV impact and impact score. Filter 전체/종목/매크로, pull to refresh, “지금 수집” runs collection now. Tap opens the article. |
| 시뮬레이터 | One-handed P&L lab. Drag on the chart to scrub a scenario price (instant, computed on-device from the curve). Drag the ruler to step strikes (per leg, or the whole strategy keeping its shape), slide across the expiration strip, IV-shift slider. Leg changes are re-priced by `/simulate` with a 150 ms debounce. Haptic tick on every step. PoP gauge, max profit/loss, EV, plain-Korean Greeks, date × price heatmap, save as paper position. |
| 모의 포지션 | Totals (open count, unrealized P&L, daily theta), swipe to close (청산) or delete (삭제) with confirmation, auto-refresh 60 s. |

## Run

Requirements: Xcode 26+ (built and tested with Xcode 27.2), [XcodeGen](https://github.com/yonaskolb/XcodeGen) (`brew install xcodegen`).

```bash
cd backend && .venv/bin/uvicorn app.main:app --port 8000      # in one terminal
cd ios && xcodegen generate && open OptionsInsight.xcodeproj  # then Run on an iPhone simulator
```

The simulator reaches the Mac at `localhost`, so the default server address works.

**Physical iPhone:** start the backend with `--host 0.0.0.0`, then in the app tap ⚙︎ (watchlist tab) and enter
`http://<your Mac's Wi-Fi IP>:8000/api/v1`. “연결 확인” checks it. Plain HTTP on the local network is allowed via
`NSAllowsLocalNetworking`; set your own signing team in Xcode to install on a device.

## Tests

```bash
cd ios && xcodebuild test -scheme OptionsInsight -destination 'platform=iOS Simulator,name=iPhone 18 Pro'
```

`OptionsInsightTests/Fixtures/*.json` are real backend responses (recorded in mock mode). The tests decode every one
into the Swift models, so schema drift fails the build. Re-record them after changing `API_SCHEMA.md`.

## Layout

```
project.yml                 XcodeGen spec (iOS 18+, Swift 6, main-actor default isolation)
OptionsInsight/
  App/OptionsInsightApp.swift  entry, AppState (tab + simulator preset), RootView, settings sheet
  Core/Models.swift            Codable mirror of API_SCHEMA.md (snake_case via key strategy, tolerant enums)
  Core/APIClient.swift         async/await REST client, Korean error messages
  Core/Format.swift            money/percent/date formatting, enum labels and colors
  Shared/                      Theme tokens and reusable views (Card, Pill, TermLabel ⓘ, gauges)
  Features/Watchlist/          list + ticker detail (Swift Charts)
  Features/News/
  Features/Simulator/          view model, scrubbers (StepScrubber, ExpirationStrip), payoff chart, heatmap
  Features/Positions/
OptionsInsightTests/          fixture decoding + curve interpolation tests
```
