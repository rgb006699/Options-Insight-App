"use client";

import { useHealth, useSignals, useWatchlist } from "@/lib/api";
import { decPct, directionKo, directionTone, pct, price, regimeKo, regimeTone, signTone } from "@/lib/format";
import { Badge, cx, ErrorBox, Skeleton, SourceBadge } from "./ui";

export default function Watchlist({ selected, onSelect }: { selected: string; onSelect: (t: string) => void }) {
  const { data, error, mutate, isLoading } = useWatchlist();
  const { data: health } = useHealth();
  const { data: signals } = useSignals();

  return (
    <aside className="flex h-full min-h-0 flex-col rounded-xl border border-line bg-panel">
      <header className="border-b border-line px-4 py-3">
        <div className="flex items-center justify-between">
          <h1 className="text-[15px] font-semibold tracking-tight">
            Options <span className="text-accent">Insight</span>
          </h1>
          {health && (
            <Badge tone={health.market_open ? "bg-bull/10 text-bull ring-bull/25" : "bg-white/5 text-muted ring-white/10"}>
              <span className={cx("size-1.5 rounded-full", health.market_open ? "bg-bull" : "bg-muted")} />
              {health.market_open ? "정규장" : "장 마감"}
            </Badge>
          )}
        </div>
        <p className="mt-1 text-[11px] text-muted">관심종목{data ? ` ${data.items.length}` : ""} · 60초마다 갱신</p>
      </header>

      <div className="scroll-thin min-h-0 flex-1 overflow-y-auto p-2">
        {error && <div className="p-2"><ErrorBox error={error} onRetry={() => mutate()} /></div>}
        {isLoading && !data && Array.from({ length: 14 }).map((_, i) => <Skeleton key={i} className="mb-1.5 h-[74px]" />)}
        <ul className="space-y-1">
          {data?.items.map((it) => {
            const active = it.ticker === selected;
            const sig = signals?.tickers.find((s) => s.ticker === it.ticker);
            return (
              <li key={it.ticker}>
                <button onClick={() => onSelect(it.ticker)} aria-current={active}
                  className={cx("w-full rounded-lg border px-3 py-2.5 text-left transition-colors",
                    active ? "border-accent/50 bg-accent/[0.07]" : "border-transparent hover:bg-white/[0.03]")}>
                  <div className="flex items-baseline justify-between gap-2">
                    <div className="min-w-0">
                      <span className="text-[14px] font-semibold">{it.ticker}</span>
                      <span className="ml-1.5 truncate text-[11px] text-muted">{it.name}</span>
                    </div>
                    <span className="num text-[13px] font-medium">{price(it.price)}</span>
                  </div>
                  <div className="mt-1 flex items-center justify-between gap-2">
                    <div className="flex flex-wrap gap-1">
                      <Badge tone={regimeTone[it.iv_regime]} title={`ATM IV ${decPct(it.atm_iv)} · IV Rank ${it.iv_rank ?? "—"}`}>
                        {regimeKo[it.iv_regime]} {it.iv_rank != null ? Math.round(it.iv_rank) : ""}
                      </Badge>
                      <Badge tone={directionTone[it.news_sentiment.label]} title={`뉴스 ${it.news_sentiment.count}건 기준 AI 센티먼트`}>
                        뉴스 {directionKo[it.news_sentiment.label]}
                      </Badge>
                      {it.earnings.days_until != null && (
                        <Badge tone={it.earnings.warning ? "bg-warn/20 text-warn ring-warn/40" : "bg-white/5 text-muted ring-white/10"}
                          title={`실적 발표 ${it.earnings.date}`}>
                          {it.earnings.warning && "⚠ "}실적 D-{it.earnings.days_until}
                        </Badge>
                      )}
                    </div>
                    <span className={cx("num shrink-0 text-[12px] font-medium", signTone(it.change_pct))}>
                      {pct(it.change_pct)}
                    </span>
                  </div>
                  {sig?.call_pct != null && (
                    <div className="mt-1.5 flex items-center gap-2 text-[11px]" title="콜·풋 신호 종합 (수익 확률 아님)">
                      <span className="num w-12 text-bull">콜 {sig.call_pct}</span>
                      <span className="flex h-1.5 flex-1 gap-0.5 overflow-hidden rounded-full" aria-hidden="true">
                        <span className="bg-bull" style={{ width: `${sig.call_pct}%` }} />
                        <span className="flex-1 bg-bear" />
                      </span>
                      <span className="num w-12 text-right text-bear">풋 {sig.put_pct}</span>
                    </div>
                  )}
                </button>
              </li>
            );
          })}
        </ul>
      </div>

      <footer className="flex items-center justify-between gap-2 border-t border-line px-4 py-2 text-[11px] text-muted">
        <span>
          AI: {health ? (health.ai_engines.ollama === "available" ? "Ollama"
            : health.ai_engines.gemini === "configured" ? "Gemini" : "키워드 분석") : "—"}
        </span>
        {data?.items[0] && <SourceBadge source={data.items[0].source} />}
      </footer>
    </aside>
  );
}
