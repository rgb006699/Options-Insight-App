"use client";

import { useState } from "react";
import { api, useNews } from "@/lib/api";
import { directionKo, directionTone, ivImpactKo, ivImpactTone, relativeTime } from "@/lib/format";
import type { NewsItem } from "@/lib/types";
import { Badge, cx, ErrorBox, Meter, Skeleton, Tabs, useNow } from "./ui";

type Filter = "all" | "ticker" | "macro";

export default function NewsFeed({ ticker }: { ticker: string }) {
  const [filter, setFilter] = useState<Filter>("all");
  const { data, error, mutate, isLoading } = useNews(
    filter === "ticker" ? ticker : null, filter === "macro" ? "macro" : null);
  const now = useNow();
  const [refreshing, setRefreshing] = useState(false);

  const refresh = async () => {
    setRefreshing(true);
    try {
      await api.refreshNews();
      setTimeout(() => { mutate(); setRefreshing(false); }, 8000);
    } catch {
      setRefreshing(false);
    }
  };

  const run = data?.last_run;
  return (
    <section className="flex min-h-0 flex-1 flex-col rounded-xl border border-line bg-panel">
      <header className="border-b border-line px-4 py-2.5">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-[13px] font-semibold">AI 뉴스 브리핑</h2>
          <button onClick={refresh} disabled={refreshing}
            className="text-[11px] text-muted hover:text-fg disabled:opacity-50">
            {refreshing ? "수집 중…" : "지금 수집"}
          </button>
        </div>
        <div className="mt-2 flex items-center justify-between gap-2">
          <Tabs<Filter> value={filter} onChange={setFilter}
            tabs={[{ id: "all", label: "전체" }, { id: "ticker", label: ticker }, { id: "macro", label: "매크로" }]} />
          {run?.finished_at && now > 0 && (
            <span className="text-[10.5px] text-muted" title="매시간 자동 수집">
              {relativeTime(run.finished_at, now)} 갱신{run.source === "mock" ? " · 샘플" : ""}
            </span>
          )}
        </div>
      </header>
      <div className="scroll-thin min-h-0 flex-1 overflow-y-auto">
        {error && <div className="p-3"><ErrorBox error={error} onRetry={() => mutate()} /></div>}
        {isLoading && !data && <div className="space-y-2 p-3">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-28" />)}</div>}
        {data && !data.items.length && (
          <p className="p-4 text-[12px] text-muted">최근 48시간 뉴스가 없습니다. “지금 수집”을 눌러 보세요.</p>
        )}
        <ul className="divide-y divide-line">
          {data?.items.map((n) => <NewsRow key={n.id} n={n} now={now} />)}
        </ul>
      </div>
    </section>
  );
}

function NewsRow({ n, now }: { n: NewsItem; now: number }) {
  const a = n.analysis;
  const [l1, l2, l3] = a?.summary_ko ?? [];
  const source = n.source.replace(/^google_news:/, "").replace(/^finnhub:/, "").replace("yahoo_rss", "Yahoo")
    .replace("sec_edgar", "SEC 공시").replace("finviz", "Finviz");
  return (
    <li className="px-4 py-3">
      <div className="flex flex-wrap items-center gap-1">
        <Badge tone={n.ticker ? "bg-accent/10 text-accent ring-accent/25" : "bg-white/5 text-fg-soft ring-white/10"}>
          {n.ticker ?? "매크로"}
        </Badge>
        {a && <Badge tone={directionTone[a.direction]}>{directionKo[a.direction]}</Badge>}
        {a && <Badge tone={ivImpactTone[a.iv_impact]}>{ivImpactKo[a.iv_impact]}</Badge>}
        {n.category === "filing" && <Badge>공시</Badge>}
      </div>
      <a href={n.link || undefined} target="_blank" rel="noreferrer noopener"
        className={cx("mt-1.5 block text-[12.5px] font-medium leading-snug text-fg", n.link && "hover:text-accent")}>
        {n.title}
      </a>
      {a && (
        <>
          <ol className="mt-1.5 space-y-0.5 text-[11.5px] leading-relaxed text-fg-soft">
            {[l2, l3].filter(Boolean).map((line, i) => <li key={i}>· {line}</li>)}
          </ol>
          {l1 && !l1.includes(n.title) && <p className="mt-0.5 text-[11.5px] text-fg-soft">· {l1}</p>}
          <div className="mt-2 flex items-center gap-2">
            <span className="w-14 shrink-0 text-[10.5px] text-muted">영향도 {a.impact_score}</span>
            <Meter value={a.impact_score} tone={a.impact_score >= 60 ? "bg-warn" : "bg-accent/70"} />
          </div>
        </>
      )}
      <div className="mt-1.5 flex justify-between text-[10.5px] text-muted">
        <span className="truncate">{source}{a ? ` · ${a.engine === "keyword" ? "키워드 분석" : a.engine}` : ""}</span>
        {now > 0 && <span className="shrink-0">{relativeTime(n.published_at, now)}</span>}
      </div>
    </li>
  );
}
