"use client";

import { useState } from "react";
import { useForecast } from "@/lib/api";
import { decPct, price, shortDate } from "@/lib/format";
import type { ExpectedMove, ForecastResponse } from "@/lib/types";
import { ChartTip, Key, linePath, niceTicks, useWidth } from "./chart";
import { cx, ErrorBox, Panel, Skeleton, SourceBadge, Term } from "./ui";

export default function ProbabilityPanel({ ticker, expiration, expirations, onExpiration }: {
  ticker: string; expiration: string | null; expirations: ExpectedMove[]; onExpiration: (date: string) => void;
}) {
  const { data: f, error, mutate } = useForecast(ticker, expiration);
  return (
    <Panel title="만기 가격 확률"
      right={
        <div className="flex items-center gap-2">
          {f && <SourceBadge source={f.source} />}
          <select value={expiration ?? ""} onChange={(e) => onExpiration(e.target.value)} aria-label="만기"
            className="rounded-md border border-line bg-panel-2 px-2 py-1 text-[12px] text-fg">
            {expirations.map((e) => <option key={e.expiration} value={e.expiration}>{e.expiration} ({e.dte}일)</option>)}
          </select>
        </div>
      }>
      {error && <ErrorBox error={error} onRetry={() => mutate()} />}
      {!f && !error && <Skeleton className="h-[520px]" />}
      {f && <Body f={f} />}
    </Panel>
  );
}

function Body({ f }: { f: ForecastResponse }) {
  const c = f.cone.find((x) => x.expiration === f.expiration)!;
  const jump = f.history_max_day_pct != null && f.history_max_day_pct >= 10;
  return (
    <div className="space-y-5">
      {f.earnings_before_expiry && (
        <p className="rounded-lg border border-warn/40 bg-warn/[0.08] px-3 py-2 text-[12px] leading-relaxed text-warn">
          만기 전에 실적 발표({f.earnings.date})가 있습니다. 옵션 기준에는 그 기대가 들어 있지만 과거 기준에는 없습니다.
        </p>
      )}
      <div className="grid gap-x-8 gap-y-3 text-[12px] md:grid-cols-2">
        <RangeRow name="옵션 기준" color="var(--color-accent)" r={c.implied}
          note={f.model === "smile" ? "행사가별 옵션 가격에서 계산" : "이 만기는 단일 변동성이 호가와 더 잘 맞아 그 값을 사용"} />
        {c.history ? (
          <RangeRow name="과거 움직임 기준" color="var(--color-hist)" r={c.history}
            note={`최근 30일 변동성 ${decPct(f.history_hv30, 0)} 유지 가정${jump ? ` · 하루 ${f.history_max_day_pct}% 급변이 포함되어 범위가 부풀었을 수 있음` : ""}`} />
        ) : <p className="text-muted">과거 움직임 기준: 거래 기록이 31일보다 짧아 계산하지 않았습니다.</p>}
      </div>
      <Distribution f={f} />
      <TargetPrice f={f} />
      <StrikeTable f={f} />
      <p className="text-[11.5px] leading-relaxed text-muted">
        옵션 기준 확률에는 투자자가 위험을 피하려고 더 내는 값이 섞여 있어 실제 확률과 다를 수 있습니다. 방향 예측이나 매매 권유가 아닙니다.
        {f.reprice_error_pct != null && ` 이 모델과 실제 옵션 호가의 평균 차이는 주가의 ${f.reprice_error_pct.toFixed(3)}%입니다.`}
      </p>
    </div>
  );
}

function RangeRow({ name, color, r, note }: { name: string; color: string; r: ForecastResponse["cone"][number]["implied"]; note: string }) {
  return (
    <div>
      <Key color={color}><span className="font-semibold text-fg">{name}</span></Key>
      <div className="num mt-1">68% {price(r.lo68)} ~ {price(r.hi68)}</div>
      <div className="num text-fg-soft">95% {price(r.lo95)} ~ {price(r.hi95)}</div>
      <div className="mt-0.5 text-[11px] text-muted">{note}</div>
    </div>
  );
}

function Distribution({ f }: { f: ForecastResponse }) {
  const [ref, W] = useWidth();
  const [hover, setHover] = useState<number | null>(null);
  const H = 220, top = 20, bottom = 24;
  const lo = f.bins[0].from, hi = f.bins[f.bins.length - 1].to;
  const max = Math.max(...f.bins.map((b) => Math.max(b.implied, b.history ?? 0)));
  const x = (p: number) => ((p - lo) / (hi - lo)) * W;
  const y = (v: number) => H - bottom - (v / max) * (H - top - bottom);
  const mid = (b: ForecastResponse["bins"][number]) => (b.from + b.to) / 2;
  const hist = f.bins[0].history != null;
  const h = hover != null ? f.bins[hover] : null;
  return (
    <div>
      <div className="mb-1 flex flex-wrap items-center gap-x-4 text-[11px] text-fg-soft">
        <span className="text-[12px] font-semibold text-fg">{shortDate(f.expiration)} 만기 가격 분포</span>
        <Key color="var(--color-accent)" box>옵션 기준</Key>
        {hist && <Key color="var(--color-hist)">과거 기준</Key>}
      </div>
      <div ref={ref} className="relative" style={{ height: H }}
        onPointerMove={(e) => {
          const px = e.clientX - e.currentTarget.getBoundingClientRect().left;
          setHover(Math.max(0, Math.min(f.bins.length - 1, Math.floor((px / W) * f.bins.length))));
        }}
        onPointerLeave={() => setHover(null)}>
        {W > 0 && (
          <svg width={W} height={H} role="img" aria-label={`${f.expiration} 만기 가격 분포`}>
            {f.bins.map((b, i) => (
              <rect key={b.from} x={x(b.from) + 0.75} width={Math.max(1, x(b.to) - x(b.from) - 1.5)} y={y(b.implied)} height={H - bottom - y(b.implied)}
                fill="var(--color-accent)" fillOpacity={hover === i ? 0.9 : 0.5} />
            ))}
            {hist && <path d={linePath(f.bins.map((b) => [x(mid(b)), y(b.history!)]))} fill="none" stroke="var(--color-hist)" strokeWidth={2} />}
            <line x1={0} x2={W} y1={H - bottom} y2={H - bottom} stroke="var(--color-line-strong)" />
            <line x1={x(f.spot)} x2={x(f.spot)} y1={top - 4} y2={H - bottom} stroke="var(--color-fg)" strokeDasharray="2 3" />
            <text x={x(f.spot)} y={11} textAnchor="middle" fontSize={11} fill="var(--color-fg)">현재 {price(f.spot)}</text>
            {niceTicks(lo, hi, 8).filter((t) => x(t) > 18 && x(t) < W - 18).map((t) => (
              <text key={t} x={x(t)} y={H - 7} textAnchor="middle" fontSize={11} fill="var(--color-muted)">${t}</text>
            ))}
          </svg>
        )}
        {h && (
          <ChartTip x={x(mid(h))} width={W} top={24}>
            <div className="num text-muted">{price(h.from)} ~ {price(h.to)}</div>
            <div className="num">옵션 기준 {decPct(h.implied)}</div>
            {h.history != null && <div className="num text-fg-soft">과거 기준 {decPct(h.history)}</div>}
          </ChartTip>
        )}
      </div>
    </div>
  );
}

/** Share of the distribution above a price. Null outside the charted range. */
function above(f: ForecastResponse, p: number, kind: "implied" | "history") {
  const { bins } = f;
  if (bins[0][kind] == null || !(p >= bins[0].from && p <= bins[bins.length - 1].to)) return null;
  const s = f.strikes;
  const key = kind === "implied" ? "above" as const : "above_history" as const;
  // Start from an exact strike value, then add the bins between it and p
  const a = s[0];
  if (!a || a[key] == null) return null;
  const upTo = (q: number) => bins.reduce((t, b) => t + b[kind]! * Math.max(0, Math.min(1, (q - b.from) / (b.to - b.from))), 0);
  return Math.max(0, Math.min(1, a[key]! + upTo(a.strike) - upTo(p)));
}

function TargetPrice({ f }: { f: ForecastResponse }) {
  const [text, setText] = useState("");
  const p = Number(text);
  const valid = text.trim() !== "" && Number.isFinite(p) && p > 0;
  const a = valid ? above(f, p, "implied") : null, h = valid ? above(f, p, "history") : null;
  return (
    <div className="flex flex-wrap items-center gap-x-5 gap-y-2 rounded-lg border border-line bg-panel-2/40 px-3 py-2.5 text-[12px]">
      <label className="flex items-center gap-2">
        <span className="text-fg-soft">목표 주가 $</span>
        <input type="number" min={0} step="any" value={text} onChange={(e) => setText(e.target.value)} placeholder={f.spot.toFixed(0)}
          className="num w-28 rounded-md border border-line bg-panel px-2 py-1 text-[13px]" />
      </label>
      {!valid && <span className="text-muted">가격을 넣으면 만기에 그 위나 아래에서 끝날 확률을 보여줍니다.</span>}
      {valid && a == null && <span className="text-fg-soft">표시 범위 밖입니다. 옵션 기준으로 확률이 매우 낮은 가격입니다.</span>}
      {a != null && (
        <>
          <span>위에서 마감 <b className="num">{decPct(a)}</b>{h != null && <span className="num text-muted"> (과거 {decPct(h)})</span>}</span>
          <span>아래에서 마감 <b className="num">{decPct(1 - a)}</b>{h != null && <span className="num text-muted"> (과거 {decPct(1 - h)})</span>}</span>
        </>
      )}
    </div>
  );
}

function StrikeTable({ f }: { f: ForecastResponse }) {
  const nearest = f.strikes.reduce((b, s, i) => (Math.abs(s.strike - f.spot) < Math.abs(f.strikes[b].strike - f.spot) ? i : b), 0);
  const th = "px-3 py-1.5 text-right font-normal";
  const td = "px-3 py-1 text-right";
  return (
    <div className="overflow-x-auto">
      <table className="num w-full text-[12px]">
        <thead className="text-[11px] text-muted">
          <tr>
            <th className="px-3 py-1.5 text-left font-normal">행사가</th>
            <th className={th}>현재가 대비</th>
            <th className={th}><Term tip="만기에 주가가 행사가보다 높게 끝날 확률. 콜이 내가격으로 끝날 확률과 같습니다.">위에서 마감 (콜 내가격)</Term></th>
            <th className={th}><Term tip="만기에 주가가 행사가보다 낮게 끝날 확률. 풋이 내가격으로 끝날 확률과 같습니다.">아래에서 마감 (풋 내가격)</Term></th>
            <th className={th}>위에서 마감 · 과거</th>
            <th className={th}><Term tip="만기 전에 한 번이라도 이 가격에 닿을 확률의 근사값 (옵션 기준)">중간 도달</Term></th>
          </tr>
        </thead>
        <tbody>
          {f.strikes.map((s, i) => (
            <tr key={s.strike} className={cx("border-t border-line", i === nearest && "bg-accent/10")}>
              <td className="px-3 py-1 font-medium">${s.strike}</td>
              <td className={cx(td, "text-muted")}>{((s.strike / f.spot - 1) * 100).toFixed(1)}%</td>
              <td className={td}>{decPct(s.above)}</td>
              <td className={td}>{decPct(1 - s.above)}</td>
              <td className={cx(td, "text-fg-soft")}>{decPct(s.above_history)}</td>
              <td className={td}>{decPct(s.touch)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
