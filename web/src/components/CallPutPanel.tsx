"use client";

import { useState } from "react";
import { Cell, Pie, PieChart } from "recharts";
import { useCallPut } from "@/lib/api";
import { compactMoney, directionKo, directionTone, int, shortDate } from "@/lib/format";
import type { PopularContract, TickerCallPut } from "@/lib/types";
import { Badge, cx, ErrorBox, Panel, Skeleton, SourceBadge, Term } from "./ui";

const BULL = "var(--color-bull)";
const BEAR = "var(--color-bear)";

/** Watchlist-wide call/put split for today, per-ticker split, and the most-traded contracts. */
export default function CallPutPanel({ ticker, onSelect }: { ticker: string; onSelect: (t: string) => void }) {
  const { data, error, mutate } = useCallPut(10);
  const [scope, setScope] = useState<"all" | "ticker">("all");

  if (error) return <ErrorBox error={error} onRetry={() => mutate()} />;
  if (!data) return <div className="space-y-3"><Skeleton className="h-[190px]" /><Skeleton className="h-[320px]" /></div>;

  const t = data.total;
  const row = data.tickers.find((r) => r.ticker === ticker);
  const calls = scope === "all" ? data.popular_calls : row?.top_calls ?? [];
  const puts = scope === "all" ? data.popular_puts : row?.top_puts ?? [];

  return (
    <div className="space-y-3">
      <Panel
        title={<>오늘의 콜 / 풋 비중 <span className="ml-1 font-normal text-muted">관심종목 전체 · {shortDate(data.session_date)}</span></>}
        right={<div className="flex items-center gap-1.5">
          {!data.market_open && <Badge tone="bg-white/5 text-muted ring-white/10">장 마감 · 직전 거래일</Badge>}
          <SourceBadge source={data.source} />
        </div>}
      >
        <div className="grid grid-cols-[150px_minmax(0,1fr)] items-center gap-6">
          <Donut callPct={t.call_pct ?? 0} putPct={t.put_pct ?? 0} />
          <div className="min-w-0 space-y-3">
            <SplitBar label="거래량 (계약 수)" callPct={t.call_pct} callText={int(t.call_volume)} putText={int(t.put_volume)} />
            <SplitBar label="거래대금 (프리미엄)" callPct={t.call_premium_pct}
              callText={compactMoney(t.call_premium)} putText={compactMoney(t.put_premium)}
              tip="거래량 × 옵션 가격 × 100. 싼 외가격 콜이 많이 거래되면 계약 수는 콜이 많아도 금액은 풋이 클 수 있습니다." />
            <div className="flex items-start gap-2 text-[12px] leading-relaxed text-fg-soft">
              <Badge tone={directionTone[t.sentiment]}>{directionKo[t.sentiment]}</Badge>
              <span>
                <Term tip="풋 거래량 ÷ 콜 거래량. 0.7 이하면 콜 우세(낙관), 1.0 이상이면 풋 우세(방어)로 봅니다.">PCR</Term>{" "}
                <span className="num font-medium text-fg">{t.pcr_volume?.toFixed(2) ?? "—"}</span>
                {t.explained && <> · {t.explained}</>}
              </span>
            </div>
          </div>
        </div>
      </Panel>

      <Panel title="종목별 콜 / 풋 비중" right={<Legend />} bodyClass="px-4 py-3">
        <ul className="space-y-1.5">
          {data.tickers.map((r) => (
            <TickerRow key={r.ticker} r={r} selected={r.ticker === ticker} onClick={() => onSelect(r.ticker)} />
          ))}
        </ul>
        <p className="mt-3 text-[11px] text-muted">
          오른쪽 숫자 = 오늘 총 거래 계약 수 (많은 순). 종목을 누르면 선택됩니다. {data.note}
        </p>
      </Panel>

      <Panel
        title={<Term tip="오늘 거래량이 가장 많은 개별 옵션 계약입니다. 무료 데이터로는 매수/매도 방향을 알 수 없어, 많이 거래됐다는 사실만 보여줍니다.">인기 옵션 계약</Term>}
        right={<div className="flex rounded-md bg-panel-2 p-0.5 text-[11px]">
          {(["all", "ticker"] as const).map((s) => (
            <button key={s} onClick={() => setScope(s)}
              className={cx("rounded px-2 py-0.5", scope === s ? "bg-white/10 text-fg" : "text-muted hover:text-fg-soft")}>
              {s === "all" ? "전체 Top 10" : `${ticker} Top 3`}
            </button>
          ))}
        </div>}
        bodyClass="grid grid-cols-2 gap-4 p-4"
      >
        <ContractList title="인기 콜" tone="text-bull" bar="bg-bull/15" items={calls} showTicker={scope === "all"} onSelect={onSelect} />
        <ContractList title="인기 풋" tone="text-bear" bar="bg-bear/15" items={puts} showTicker={scope === "all"} onSelect={onSelect} />
      </Panel>
    </div>
  );
}

function Donut({ callPct, putPct }: { callPct: number; putPct: number }) {
  const lead = callPct >= putPct ? { label: "콜", v: callPct, c: "text-bull" } : { label: "풋", v: putPct, c: "text-bear" };
  return (
    <div className="relative h-[150px] w-[150px]">
      <PieChart width={150} height={150}>
        <Pie data={[{ v: callPct }, { v: putPct }]} dataKey="v" innerRadius={52} outerRadius={70} startAngle={90} endAngle={-270}
          stroke="var(--color-panel)" strokeWidth={2} isAnimationActive={false}>
          <Cell fill={BULL} /><Cell fill={BEAR} />
        </Pie>
      </PieChart>
      <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
        <span className={cx("num text-[22px] font-semibold", lead.c)}>{lead.v.toFixed(1)}%</span>
        <span className="text-[11px] text-muted">{lead.label} 비중</span>
      </div>
    </div>
  );
}

function SplitBar({ label, callPct, callText, putText, tip }: {
  label: string; callPct: number | null; callText: string; putText: string; tip?: string;
}) {
  const c = callPct ?? 50;
  return (
    <div>
      <div className="mb-1 flex justify-between text-[11px] text-muted">
        <span>{tip ? <Term tip={tip}>{label}</Term> : label}</span>
      </div>
      <div className="flex h-6 overflow-hidden rounded-md text-[11px] font-medium">
        <div className="num flex items-center bg-bull/80 px-2 text-bg" style={{ width: `${c}%` }}>
          {c >= 18 && <>콜 {c.toFixed(1)}%</>}
        </div>
        <div className="num flex flex-1 items-center justify-end bg-bear/80 px-2 text-bg">
          {100 - c >= 18 && <>풋 {(100 - c).toFixed(1)}%</>}
        </div>
      </div>
      <div className="num mt-0.5 flex justify-between text-[11px] text-fg-soft">
        <span>{callText}</span><span>{putText}</span>
      </div>
    </div>
  );
}

function Legend() {
  return (
    <div className="flex items-center gap-3 text-[11px] text-muted">
      <span className="flex items-center gap-1"><i className="h-2 w-2 rounded-sm bg-bull" />콜</span>
      <span className="flex items-center gap-1"><i className="h-2 w-2 rounded-sm bg-bear" />풋</span>
    </div>
  );
}

function TickerRow({ r, selected, onClick }: { r: TickerCallPut; selected: boolean; onClick: () => void }) {
  const c = r.call_pct ?? 50;
  return (
    <li>
      <button onClick={onClick} title={`콜 ${int(r.call_volume)} · 풋 ${int(r.put_volume)} · PCR ${r.pcr_volume ?? "—"}`}
        className={cx("grid w-full grid-cols-[52px_minmax(0,1fr)_92px_64px] items-center gap-3 rounded-md px-2 py-1 text-left hover:bg-white/[0.03]",
          selected && "bg-white/[0.05] ring-1 ring-inset ring-line-strong")}>
        <span className="text-[12.5px] font-semibold">{r.ticker}</span>
        <div className="relative flex h-4 overflow-hidden rounded">
          <div className="bg-bull/80" style={{ width: `${c}%` }} />
          <div className="flex-1 bg-bear/80" />
          <div className="absolute inset-y-0 left-1/2 w-px bg-bg/70" />
        </div>
        <span className="num text-right text-[11.5px]">
          <span className="text-bull">{Math.round(c)}</span>
          <span className="text-muted"> / </span>
          <span className="text-bear">{100 - Math.round(c)}</span>
          <span className="ml-1 text-muted">%</span>
        </span>
        <span className="num text-right text-[11px] text-muted">{compactCount(r.call_volume + r.put_volume)}</span>
      </button>
    </li>
  );
}

function ContractList({ title, tone, bar, items, showTicker, onSelect }: {
  title: string; tone: string; bar: string; items: PopularContract[]; showTicker: boolean; onSelect: (t: string) => void;
}) {
  const max = Math.max(1, ...items.map((i) => i.volume));
  return (
    <div className="min-w-0">
      <h3 className={cx("mb-1.5 text-[12px] font-semibold", tone)}>{title}</h3>
      {!items.length && <p className="text-[12px] text-muted">오늘 거래가 없습니다.</p>}
      <ol className="space-y-1">
        {items.map((c, i) => (
          <li key={c.contract_symbol}>
            <button onClick={() => onSelect(c.ticker)} className="relative w-full overflow-hidden rounded-md px-2 py-1.5 text-left hover:bg-white/[0.03]"
              title={`${c.contract_symbol} · OI ${int(c.open_interest)} · IV ${(c.iv * 100).toFixed(0)}% · 거래대금 ${compactMoney(c.premium)}`}>
              <div className={cx("absolute inset-y-0 left-0", bar)} style={{ width: `${(c.volume / max) * 100}%` }} />
              <div className="relative grid grid-cols-[16px_minmax(0,1fr)_auto] items-baseline gap-2">
                <span className="num text-[11px] text-muted">{i + 1}</span>
                <span className="truncate text-[12px]">
                  {showTicker && <span className="mr-1 font-semibold">{c.ticker}</span>}
                  <span className={cx("num font-medium", tone)}>${c.strike}{c.type === "call" ? "C" : "P"}</span>
                  <span className="ml-1.5 text-[11px] text-muted">
                    {shortDate(c.expiration)} · {c.dte}일 · {c.moneyness_pct > 0 ? "+" : ""}{c.moneyness_pct}%
                  </span>
                </span>
                <span className="num text-right text-[12px] font-semibold">{int(c.volume)}</span>
              </div>
            </button>
          </li>
        ))}
      </ol>
    </div>
  );
}

function compactCount(v: number) {
  if (v >= 1e6) return `${(v / 1e6).toFixed(2)}M`;
  if (v >= 1e3) return `${(v / 1e3).toFixed(0)}K`;
  return String(v);
}
