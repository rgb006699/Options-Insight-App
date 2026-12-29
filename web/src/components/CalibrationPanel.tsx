"use client";

import { useState } from "react";
import { useCalibration } from "@/lib/api";
import { decPct, int } from "@/lib/format";
import type { CalibrationResponse, HistoryModelScore } from "@/lib/types";
import { Key, linePath } from "./chart";
import { ErrorBox, Panel, Skeleton, SourceBadge, Tabs, Term } from "./ui";

export default function CalibrationPanel() {
  const { data, error, mutate } = useCalibration();
  const [horizon, setHorizon] = useState("21");
  const m = data?.history_model.find((h) => String(h.horizon) === horizon);
  return (
    <div className="space-y-3">
      <Panel title="과거 움직임 기준 모델의 적중률"
        right={<div className="flex items-center gap-2">
          {data && <SourceBadge source={data.source} />}
          <Tabs value={horizon} onChange={setHorizon} tabs={[{ id: "5", label: "5거래일" }, { id: "10", label: "10거래일" }, { id: "21", label: "21거래일" }]} />
        </div>}>
        {error && <ErrorBox error={error} onRetry={() => mutate()} />}
        {!data && !error && <Skeleton className="h-[380px]" />}
        {data && m && (m.n ? <History m={m} data={data} /> : <p className="text-[12px] text-muted">검증할 과거 데이터가 부족합니다.</p>)}
      </Panel>
      {data && <ImpliedLog s={data.implied_model} />}
    </div>
  );
}

function History({ m, data }: { m: HistoryModelScore; data: CalibrationResponse }) {
  return (
    <>
      <p className="text-[12px] leading-relaxed text-fg-soft">
        {data.from} ~ {data.to}의 날마다 그날까지의 데이터만으로 범위를 만들고, {m.horizon}거래일 뒤 실제 주가가 그 안에 들었는지 셌습니다.
      </p>
      <div className="mt-4 flex flex-wrap items-start gap-x-10 gap-y-6">
        <div className="space-y-4">
          <Hit target={0.68} actual={m.hit68!} />
          <Hit target={0.95} actual={m.hit95!} />
          <p className="max-w-60 text-[11.5px] leading-relaxed text-muted">
            예측 {int(m.n)}개지만 기간이 서로 겹치고 종목도 함께 움직입니다. 겹치지 않는 구간은 종목당 최대 {m.independent_periods}개라, 몇 %p 차이는 우연일 수 있습니다.
          </p>
        </div>
        <Reliability m={m} />
        <table className="num text-[12px]">
          <thead className="text-[11px] text-muted">
            <tr><th className="pr-6 pb-1 text-left font-normal">종목</th><th className="pr-6 pb-1 text-right font-normal">68% 범위</th><th className="pb-1 text-right font-normal">95% 범위</th></tr>
          </thead>
          <tbody>
            {m.tickers.map((t) => (
              <tr key={t.ticker} className="border-t border-line">
                <td className="py-1 pr-6">{t.ticker}</td>
                <td className="py-1 pr-6 text-right">{decPct(t.hit68, 0)}</td>
                <td className="py-1 text-right">{decPct(t.hit95, 0)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

function Hit({ target, actual }: { target: number; actual: number }) {
  const d = (actual - target) * 100;
  const verdict = Math.abs(d) < 1.5 ? "목표와 비슷함" : d < 0 ? "범위가 실제보다 좁았음" : "범위가 실제보다 넓었음";
  return (
    <div>
      <div className="text-[11px] text-muted">{target * 100}% 범위에 실제로 든 비율</div>
      <div className="num text-[24px] font-semibold leading-tight">{decPct(actual)}</div>
      <div className="text-[11.5px] text-fg-soft">{verdict} ({d > 0 ? "+" : ""}{d.toFixed(1)}%p)</div>
    </div>
  );
}

/** Forecast vs. actual frequency. A perfect model sits on the diagonal. */
function Reliability({ m }: { m: HistoryModelScore }) {
  const S = 250, L = 38, B = 34, T = 8;
  const x = (v: number) => L + v * (S - L - 18), y = (v: number) => T + (1 - v) * (S - T - B);
  const [hover, setHover] = useState<number | null>(null);
  const h = hover != null ? m.reliability[hover] : null;
  return (
    <figure>
      <figcaption className="mb-1 flex items-center gap-4 text-[11px] text-fg-soft">
        <Term tip="예를 들어 '이 가격 아래로 끝날 확률 30%'라고 한 경우가 실제로 30% 일어났으면 점이 대각선 위에 놓입니다.">예측 확률과 실제 빈도</Term>
        <Key color="var(--color-muted)" dashed>완벽한 예측</Key>
      </figcaption>
      <svg width={S} height={S} role="img" aria-label="예측 확률과 실제 빈도 비교">
        {[0, 0.5, 1].map((v) => (
          <g key={v}>
            <line x1={L} x2={S - 18} y1={y(v)} y2={y(v)} stroke="var(--color-line)" />
            <text x={L - 6} y={y(v) + 4} textAnchor="end" fontSize={10.5} fill="var(--color-muted)">{v * 100}%</text>
            <text x={x(v)} y={S - B + 14} textAnchor="middle" fontSize={10.5} fill="var(--color-muted)">{v * 100}%</text>
          </g>
        ))}
        <text x={x(0.5)} y={S - 4} textAnchor="middle" fontSize={10.5} fill="var(--color-muted)">예측 확률 (세로: 실제 빈도)</text>
        <line x1={x(0)} y1={y(0)} x2={x(1)} y2={y(1)} stroke="var(--color-muted)" strokeDasharray="4 4" />
        <path d={linePath(m.reliability.map((r) => [x(r.forecast), y(r.actual)]))} fill="none" stroke="var(--color-hist)" strokeWidth={2} />
        {m.reliability.map((r, i) => (
          <g key={r.forecast} onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)}>
            <circle cx={x(r.forecast)} cy={y(r.actual)} r={11} fill="transparent" />
            <circle cx={x(r.forecast)} cy={y(r.actual)} r={4} fill="var(--color-hist)" stroke="var(--color-panel)" strokeWidth={2} />
          </g>
        ))}
      </svg>
      <div className="num h-4 text-[11.5px] text-fg-soft">{h && `예측 ${decPct(h.forecast, 0)} → 실제 ${decPct(h.actual)}`}</div>
    </figure>
  );
}

function ImpliedLog({ s }: { s: CalibrationResponse["implied_model"] }) {
  return (
    <Panel title="옵션 기준 모델의 적중률">
      {s.n > 0 ? (
        <div className="flex flex-wrap gap-x-10 gap-y-4">
          <Hit target={0.68} actual={s.hit68!} />
          <Hit target={0.95} actual={s.hit95!} />
          <p className="max-w-80 text-[11.5px] leading-relaxed text-muted">
            {s.since}부터 {s.days_logged}일 기록, 만기가 지난 예측 {int(s.n)}개로 계산했습니다. 대기 중 {int(s.pending)}개.
            {s.n < 200 && " 아직 표본이 적어 참고만 하세요."}
          </p>
        </div>
      ) : (
        <p className="text-[12px] leading-relaxed text-fg-soft">
          {s.days_logged > 0
            ? `${s.since}부터 ${s.days_logged}일 기록했고 예측 ${int(s.pending)}개가 만기를 기다리고 있습니다. 만기가 지나면 여기에 적중률이 나옵니다.`
            : "아직 기록이 없습니다. 미국 장중에 서버가 켜져 있으면 하루 한 번 예상 범위를 자동으로 저장하고, 만기가 지나면 적중률을 계산합니다."}
        </p>
      )}
    </Panel>
  );
}
