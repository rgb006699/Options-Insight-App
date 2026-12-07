"use client";

import { useState } from "react";
import { useUnusual } from "@/lib/api";
import { compactMoney, directionKo, directionTone, int, shortDate } from "@/lib/format";
import { Badge, cx, ErrorBox, Skeleton, Term } from "./ui";

export default function UnusualFeed({ ticker, onSelect }: { ticker: string; onSelect: (t: string) => void }) {
  const { data, error, mutate, isLoading } = useUnusual(40);
  const [onlyTicker, setOnlyTicker] = useState(false);
  const items = (data?.items ?? []).filter((i) => !onlyTicker || i.ticker === ticker);
  const mkt = data?.market_put_call;

  return (
    <section className="flex min-h-0 flex-1 flex-col rounded-xl border border-line bg-panel">
      <header className="border-b border-line px-4 py-2.5">
        <div className="flex items-center justify-between">
          <h2 className="text-[13px] font-semibold">
            <Term tip="거래량이 기존 미결제약정(OI)의 2배 이상인 계약. 새로운 대규모 포지션(기관 플로우)일 수 있습니다. 무료 데이터로는 매수/매도 방향을 알 수 없어 콜=강세, 풋=약세로 표시합니다.">
              이상 옵션 거래
            </Term>
          </h2>
          <label className="flex items-center gap-1.5 text-[11px] text-muted">
            <input type="checkbox" checked={onlyTicker} onChange={(e) => setOnlyTicker(e.target.checked)} />
            {ticker}만
          </label>
        </div>
        {mkt?.explained && (
          <p className="mt-1.5 text-[11px] leading-relaxed text-fg-soft">
            <Badge tone={directionTone[mkt.sentiment]} className="mr-1">{directionKo[mkt.sentiment]}</Badge>
            {mkt.explained}
          </p>
        )}
      </header>
      <div className="scroll-thin min-h-0 flex-1 overflow-y-auto">
        {error && <div className="p-3"><ErrorBox error={error} onRetry={() => mutate()} /></div>}
        {isLoading && !data && <div className="space-y-2 p-3">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-14" />)}</div>}
        {data && !items.length && <p className="p-4 text-[12px] text-muted">조건(Vol/OI ≥ 2, 거래량 ≥ 500)에 맞는 거래가 없습니다.</p>}
        <ul className="divide-y divide-line">
          {items.map((u) => (
            <li key={u.contract_symbol}>
              <button onClick={() => onSelect(u.ticker)} title={u.explained}
                className="grid w-full grid-cols-[1fr_auto] gap-x-2 px-4 py-2 text-left hover:bg-white/[0.02]">
                <div className="flex items-center gap-1.5">
                  <span className="text-[12.5px] font-semibold">{u.ticker}</span>
                  <span className={cx("num text-[12px] font-medium", u.type === "call" ? "text-bull" : "text-bear")}>
                    ${u.strike}{u.type === "call" ? "C" : "P"}
                  </span>
                  <span className="text-[11px] text-muted">{shortDate(u.expiration)} · {u.dte}일</span>
                  {u.otm && <Badge className="!px-1 !py-0 text-[10px]">OTM</Badge>}
                </div>
                <span className="num text-right text-[12.5px] font-semibold">{compactMoney(u.premium)}</span>
                <div className="num text-[11px] text-muted">
                  거래 {int(u.volume)} / OI {int(u.open_interest)} ·{" "}
                  <span className="text-warn">{u.vol_oi_ratio != null ? `${u.vol_oi_ratio.toFixed(1)}배` : "신규"}</span>
                </div>
                <span className="text-right">
                  <Badge tone={directionTone[u.bias]} className="!py-0 text-[10px]">{directionKo[u.bias]}</Badge>
                </span>
              </button>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
