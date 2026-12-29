"use client";

import { useState } from "react";
import { useSignals } from "@/lib/api";
import { directionTone, sideKo } from "@/lib/format";
import type { CallPutSplit } from "@/lib/types";
import { Badge, cx, ErrorBox, Skeleton, SourceBadge, Term } from "./ui";

function SplitRow({ label, split }: { label: string; split: CallPutSplit }) {
  if (split.call_pct == null || split.put_pct == null) {
    return <p className="text-[12px] text-muted">{label}: 계산할 데이터가 부족합니다.</p>;
  }
  return (
    <div>
      <div className="mb-1.5 flex items-center justify-between gap-2">
        <span className="text-[13px] font-semibold">{label}</span>
        <Badge tone={directionTone[split.verdict]}>{sideKo[split.verdict]}</Badge>
      </div>
      <div className="flex items-baseline justify-between">
        <span className="text-[12px] text-bull">콜 <b className="num text-[22px] font-semibold">{split.call_pct}%</b></span>
        <span className="text-[12px] text-bear">풋 <b className="num text-[22px] font-semibold">{split.put_pct}%</b></span>
      </div>
      <div className="mt-1 flex h-2.5 gap-0.5 overflow-hidden rounded-full" aria-hidden="true">
        <div className="bg-bull" style={{ width: `${split.call_pct}%` }} />
        <div className="flex-1 bg-bear" />
      </div>
    </div>
  );
}

/** Main-screen summary: which side, calls or puts, do all charts and data trends lean toward right now. */
export default function SignalPanel({ ticker }: { ticker: string }) {
  const { data, error, mutate } = useSignals();
  const [open, setOpen] = useState(false);
  if (error && !data) return <ErrorBox error={error} onRetry={() => mutate()} />;
  if (!data) return <Skeleton className="h-[172px]" />;

  const t = data.tickers.find((x) => x.ticker === ticker);
  const past = t?.chart_lean ? data.record.by_lean[t.chart_lean] : undefined;
  const base = data.record.base_up_pct;

  return (
    <section className="rounded-xl border border-line bg-panel px-5 py-4" aria-label="콜·풋 신호 종합">
      <header className="mb-3 flex items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <h2 className="text-[14px] font-semibold tracking-tight">
            <Term tip="주가 추세, MACD, RSI, 옵션 거래량과 거래대금, 이상 거래, 감마, 뉴스가 콜과 풋 중 어느 쪽으로 기울었는지 합친 값입니다. 50%면 균형입니다.">
              콜·풋 신호 종합
            </Term>
          </h2>
          <SourceBadge source={data.source} />
        </div>
        {t && (
          <button onClick={() => setOpen(!open)} aria-expanded={open}
            className="text-[12px] font-medium text-accent hover:underline">
            {open ? "근거 접기" : `근거 ${t.signals.length}개 보기`}
          </button>
        )}
      </header>

      <div className="grid grid-cols-2 gap-8">
        {t ? <SplitRow label={ticker} split={t} />
          : <p className="text-[12px] text-muted">{ticker} 데이터를 지금 받을 수 없습니다.</p>}
        <SplitRow label={`관심종목 평균 (${data.tickers.length}개)`} split={data.overall} />
      </div>

      {open && t && (
        <ul className="mt-4 grid grid-cols-2 gap-x-8 border-t border-line pt-2">
          {t.signals.map((s) => (
            <li key={s.key} className="flex items-center justify-between gap-3 py-1.5 text-[12px]">
              <span className="min-w-0">
                <span className="font-medium">{s.label}</span>
                <span className="ml-2 text-muted">{s.detail}</span>
              </span>
              <Badge tone={directionTone[s.lean]}>{sideKo[s.lean]}</Badge>
            </li>
          ))}
        </ul>
      )}

      <p className="mt-3 text-[12px] leading-relaxed text-fg-soft">
        <b className="font-semibold">수익이 날 확률이 아닙니다.</b>{" "}
        {past && base != null && (
          <>과거 이런 차트 뒤 {data.record.horizon}거래일 후 주가가 오른 비율은 <b className="num">{past.up_pct}%</b>로,
            평소 <b className="num">{base}%</b>와 {Math.abs(past.up_pct - base) < 3 ? "거의 같았습니다." : "차이가 있었습니다."}</>
        )}
        {t?.earnings_warning && (
          <span className={cx("text-warn", past && "ml-1")}>
            실적 발표 D-{t.earnings_days}: 신호와 상관없이 크게 움직일 수 있습니다.
          </span>
        )}
      </p>
    </section>
  );
}
