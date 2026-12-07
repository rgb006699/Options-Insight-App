"use client";

import { useState } from "react";
import { api, usePositions } from "@/lib/api";
import type { Position } from "@/lib/types";
import { money, pct, price, signTone } from "@/lib/format";
import { legSummary } from "./StrategyPanel";
import { Badge, cx, ErrorBox, Panel, Skeleton, Stat, Tabs } from "./ui";

type View = "open" | "closed";

export default function Positions({ onSelect }: { onSelect: (t: string) => void }) {
  const { data, error, mutate, isLoading } = usePositions();
  const [view, setView] = useState<View>("open");
  const [expanded, setExpanded] = useState<number | null>(null);
  const items = (data?.items ?? []).filter((p) => p.status === view);

  const act = async (fn: () => Promise<unknown>, confirmText?: string) => {
    if (confirmText && !window.confirm(confirmText)) return;
    try {
      await fn();
    } finally {
      mutate();
    }
  };

  return (
    <div className="space-y-3">
      <div className="grid grid-cols-3 gap-3 rounded-xl border border-line bg-panel px-5 py-4">
        <Stat label="보유 중인 모의 포지션" value={data ? `${data.totals.open_count}개` : "—"} />
        <Stat label="평가손익 합계" value={data ? money(data.totals.unrealized_pnl, { sign: true }) : "—"}
          tone={signTone(data?.totals.unrealized_pnl)} />
        <Stat label="하루 시간가치 변화 (Theta)" value={data ? money(data.totals.daily_theta, { sign: true }) : "—"}
          tone={signTone(data?.totals.daily_theta)}
          tip="주가가 그대로일 때 하루가 지나면 포지션 전체 가치가 이만큼 변합니다. +면 시간이 내 편입니다."
          sub="주가가 그대로일 때" />
      </div>

      <Panel title="모의 포지션 (Paper Trading)"
        right={<Tabs<View> value={view} onChange={setView} tabs={[{ id: "open", label: "보유" }, { id: "closed", label: "청산 완료" }]} />}
        bodyClass="p-0">
        {error && <div className="p-4"><ErrorBox error={error} onRetry={() => mutate()} /></div>}
        {isLoading && !data && <div className="p-4"><Skeleton className="h-32" /></div>}
        {data && !items.length && (
          <p className="p-6 text-center text-[12px] text-muted">
            {view === "open" ? "아직 저장한 모의 포지션이 없습니다. 시뮬레이터에서 “모의 진입 저장”을 눌러 보세요." : "청산한 포지션이 없습니다."}
          </p>
        )}
        {items.length > 0 && (
          <div className="scroll-thin overflow-x-auto">
            <table className="w-full text-[12px]">
              <thead className="text-left text-[11px] text-muted">
                <tr className="border-b border-line">
                  <th className="px-4 py-2 font-normal">종목 · 전략</th>
                  <th className="px-2 py-2 text-right font-normal">진입 비용</th>
                  <th className="px-2 py-2 text-right font-normal">현재 가치</th>
                  <th className="px-2 py-2 text-right font-normal">손익</th>
                  <th className="px-2 py-2 text-right font-normal">Theta/일</th>
                  <th className="px-2 py-2 text-right font-normal">보유</th>
                  <th className="px-4 py-2" />
                </tr>
              </thead>
              <tbody>
                {items.map((p) => (
                  <Row key={p.id} p={p} expanded={expanded === p.id}
                    onToggle={() => setExpanded((e) => (e === p.id ? null : p.id))}
                    onSelect={onSelect}
                    onClose={() => act(() => api.closePosition(p.id), `${p.ticker} ${p.strategy_name} 포지션을 현재 가치(${money(p.current_value)})로 청산할까요?`)}
                    onDelete={() => act(() => api.deletePosition(p.id), "이 모의 포지션 기록을 삭제할까요? 되돌릴 수 없습니다.")} />
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </div>
  );
}

function Row({ p, expanded, onToggle, onSelect, onClose, onDelete }: {
  p: Position; expanded: boolean; onToggle: () => void; onSelect: (t: string) => void;
  onClose: () => void; onDelete: () => void;
}) {
  return (
    <>
      <tr className="border-b border-line/60 hover:bg-white/[0.02]">
        <td className="px-4 py-2.5">
          <button onClick={() => onSelect(p.ticker)} className="font-semibold hover:text-accent">{p.ticker}</button>
          <span className="ml-2 text-fg-soft">{p.strategy_name}</span>
          {p.expired && <Badge className="ml-2" tone="bg-warn/15 text-warn ring-warn/30">만기 지남</Badge>}
          <div className="num mt-0.5 text-[11px] text-muted">{legSummary(p.legs)}</div>
        </td>
        <td className="num px-2 text-right">
          {money(Math.abs(p.entry_cost))}
          <div className="text-[10.5px] text-muted">{p.entry_cost < 0 ? "크레딧" : "데빗"} · {price(p.entry_spot)}</div>
        </td>
        <td className="num px-2 text-right">{money(p.current_value)}</td>
        <td className={cx("num px-2 text-right font-semibold", signTone(p.unrealized_pnl))}>
          {money(p.unrealized_pnl, { sign: true })}
          <div className="text-[10.5px] font-normal">{pct(p.pnl_pct, 1)}</div>
        </td>
        <td className={cx("num px-2 text-right", signTone(p.greeks?.theta))}>
          {p.greeks ? money(p.greeks.theta, { sign: true }) : "—"}
        </td>
        <td className="num px-2 text-right text-muted">{p.days_held.toFixed(1)}일</td>
        <td className="px-4 text-right whitespace-nowrap">
          <button onClick={onToggle} className="mr-2 text-[11px] text-muted hover:text-fg">{expanded ? "접기" : "상세"}</button>
          {p.status === "open" && (
            <button onClick={onClose} className="mr-2 rounded-md border border-line px-2 py-0.5 text-[11px] hover:border-line-strong">청산</button>
          )}
          <button onClick={onDelete} className="text-[11px] text-muted hover:text-bear">삭제</button>
        </td>
      </tr>
      {expanded && (
        <tr className="border-b border-line/60 bg-white/[0.015]">
          <td colSpan={7} className="px-4 py-3">
            {p.greeks_explained ? (
              <ul className="grid grid-cols-1 gap-1 text-[11.5px] leading-relaxed text-fg-soft md:grid-cols-2">
                {Object.values(p.greeks_explained).map((t) => <li key={t}>· {t}</li>)}
              </ul>
            ) : (
              <p className="text-[11.5px] text-muted">청산 완료: {p.closed_at?.slice(0, 16).replace("T", " ")} UTC</p>
            )}
            {p.note && <p className="mt-2 text-[11.5px] text-muted">메모: {p.note}</p>}
          </td>
        </tr>
      )}
    </>
  );
}
