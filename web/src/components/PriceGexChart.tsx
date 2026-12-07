"use client";

import { useMemo, useState } from "react";
import {
  Area, AreaChart, CartesianGrid, ReferenceArea, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { useGex, useHistory } from "@/lib/api";
import type { ExpectedMove, GexResponse } from "@/lib/types";
import { compactMoney, price, shortDate } from "@/lib/format";
import { ErrorBox, Panel, Skeleton, SourceBadge, Term } from "./ui";

const H = 360;
const M = { top: 12, bottom: 26 }; // shared vertical margins so both charts use the same price scale
const RANGES = [{ id: 30, label: "1M" }, { id: 65, label: "3M" }, { id: 130, label: "6M" }] as const;

export default function PriceGexChart({ ticker, em }: { ticker: string; em?: ExpectedMove }) {
  const { data: hist, error: hErr } = useHistory(ticker, 130);
  const { data: gex, error: gErr } = useGex(ticker);
  const [range, setRange] = useState<number>(65);

  const bars = useMemo(() => hist?.bars.slice(-range) ?? [], [hist, range]);

  const domain = useMemo<[number, number] | null>(() => {
    if (!bars.length) return null;
    const vals = bars.flatMap((b) => [b.low, b.high]);
    for (const v of [gex?.call_wall, gex?.put_wall, gex?.gamma_flip, em?.upper, em?.lower]) if (v) vals.push(v);
    const lo = Math.min(...vals), hi = Math.max(...vals);
    const pad = (hi - lo) * 0.06;
    return [Math.max(0, lo - pad), hi + pad];
  }, [bars, gex, em]);

  const err = hErr ?? gErr;
  return (
    <Panel
      title={<span>주가 · 딜러 감마(GEX) 지지/저항</span>}
      right={
        <div className="flex items-center gap-2">
          {gex && <SourceBadge source={gex.source} />}
          <div className="flex rounded-md border border-line p-0.5">
            {RANGES.map((r) => (
              <button key={r.id} onClick={() => setRange(r.id)}
                className={`rounded px-2 py-0.5 text-[11px] ${range === r.id ? "bg-panel-2 text-fg" : "text-muted hover:text-fg-soft"}`}>
                {r.label}
              </button>
            ))}
          </div>
        </div>
      }
      bodyClass="px-2 pb-3 pt-3"
    >
      {err && <ErrorBox error={err} />}
      {!err && (!domain || !gex) && <Skeleton className="h-[360px]" />}
      {!err && domain && gex && (
        <>
          <div className="flex">
            <div className="min-w-0 flex-1" style={{ height: H }}>
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={bars} margin={{ top: M.top, right: 4, bottom: 0, left: 0 }}>
                  <defs>
                    <linearGradient id="px" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="var(--color-accent)" stopOpacity={0.28} />
                      <stop offset="100%" stopColor="var(--color-accent)" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid stroke="var(--color-line)" vertical={false} />
                  <XAxis dataKey="date" tickFormatter={shortDate} height={M.bottom} minTickGap={40}
                    tick={{ fill: "var(--color-muted)", fontSize: 11 }} axisLine={false} tickLine={false} />
                  <YAxis domain={domain} orientation="right" width={58} tickFormatter={(v) => `$${Math.round(v)}`}
                    tick={{ fill: "var(--color-muted)", fontSize: 11 }} axisLine={false} tickLine={false} allowDataOverflow />
                  {em && (
                    <ReferenceArea y1={em.lower} y2={em.upper} fill="var(--color-accent)" fillOpacity={0.06}
                      stroke="var(--color-accent)" strokeOpacity={0.2} strokeDasharray="2 4" />
                  )}
                  <Area type="monotone" dataKey="close" stroke="var(--color-accent)" strokeWidth={1.8}
                    fill="url(#px)" isAnimationActive={false} />
                  <Level y={gex.call_wall} color="var(--color-bear)" label="콜 월" />
                  <Level y={gex.put_wall} color="var(--color-bull)" label="풋 월" />
                  <Level y={gex.gamma_flip} color="var(--color-warn)" label="감마 플립" dashed />
                  <Tooltip
                    cursor={{ stroke: "var(--color-line-strong)" }}
                    content={({ active, payload }) => {
                      const b = active && payload?.[0]?.payload;
                      if (!b) return null;
                      return (
                        <div className="rounded-lg border border-line-strong bg-panel-2 px-3 py-2 text-[12px] shadow-xl">
                          <div className="text-muted">{b.date}</div>
                          <div className="num mt-0.5">종가 {price(b.close)}</div>
                          <div className="num text-muted">고 {price(b.high)} · 저 {price(b.low)}</div>
                        </div>
                      );
                    }}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
            <GexProfile gex={gex} domain={domain} />
          </div>
          <Legend gex={gex} em={em} />
        </>
      )}
    </Panel>
  );
}

function Level({ y, color, label, dashed }: { y: number | null; color: string; label: string; dashed?: boolean }) {
  if (y == null) return null;
  return (
    <ReferenceLine y={y} stroke={color} strokeWidth={1.4} strokeDasharray={dashed ? "5 4" : undefined} ifOverflow="extendDomain"
      label={{ value: `${label} $${y}`, position: "insideTopLeft", fill: color, fontSize: 11, fontWeight: 600 }} />
  );
}

/** Horizontal GEX bars by strike on the same price axis as the chart: calls right (green), puts left (red). */
function GexProfile({ gex, domain }: { gex: GexResponse; domain: [number, number] }) {
  const W = 170;
  const plotH = H - M.top - M.bottom;
  const [lo, hi] = domain;
  const y = (p: number) => M.top + (1 - (p - lo) / (hi - lo)) * plotH;
  const rows = gex.strikes.filter((s) => s.strike >= lo && s.strike <= hi);
  const maxAbs = Math.max(1, ...rows.map((s) => Math.max(Math.abs(s.call_gex), Math.abs(s.put_gex))));
  const step = rows.length > 1 ? Math.abs(y(rows[1].strike) - y(rows[0].strike)) : 8;
  const barH = Math.max(1.5, Math.min(10, step * 0.7));
  const mid = W / 2;
  const scale = (v: number) => (Math.abs(v) / maxAbs) * (mid - 6);
  const [hover, setHover] = useState<number | null>(null);
  const h = rows.find((r) => r.strike === hover);

  return (
    <div className="relative shrink-0 border-l border-line" style={{ width: W, height: H }}>
      <svg width={W} height={H} role="img" aria-label="행사가별 감마 노출">
        <line x1={mid} x2={mid} y1={M.top} y2={H - M.bottom} stroke="var(--color-line-strong)" />
        <line x1={0} x2={W} y1={y(gex.spot)} y2={y(gex.spot)} stroke="var(--color-fg-soft)" strokeDasharray="2 3" strokeOpacity={0.6} />
        {rows.map((s) => (
          <g key={s.strike} onMouseEnter={() => setHover(s.strike)} onMouseLeave={() => setHover(null)}>
            <rect x={0} y={y(s.strike) - step / 2} width={W} height={Math.max(step, 4)} fill="transparent" />
            <rect x={mid} y={y(s.strike) - barH / 2} width={scale(s.call_gex)} height={barH} rx={1.5}
              fill="var(--color-bull)" fillOpacity={hover === s.strike ? 1 : 0.75} />
            <rect x={mid - scale(s.put_gex)} y={y(s.strike) - barH / 2} width={scale(s.put_gex)} height={barH} rx={1.5}
              fill="var(--color-bear)" fillOpacity={hover === s.strike ? 1 : 0.75} />
          </g>
        ))}
        <text x={mid - 6} y={H - 8} textAnchor="end" fontSize={10} fill="var(--color-bear)">풋 GEX</text>
        <text x={mid + 6} y={H - 8} fontSize={10} fill="var(--color-bull)">콜 GEX</text>
      </svg>
      {h && (
        <div className="pointer-events-none absolute right-full z-20 mr-2 w-44 rounded-lg border border-line-strong bg-panel-2 px-3 py-2 text-[11px] shadow-xl"
          style={{ top: Math.max(0, y(h.strike) - 40) }}>
          <div className="num font-semibold text-fg">행사가 ${h.strike}</div>
          <div className="num text-bull">콜 {compactMoney(h.call_gex)} · OI {h.call_oi.toLocaleString()}</div>
          <div className="num text-bear">풋 {compactMoney(h.put_gex)} · OI {h.put_oi.toLocaleString()}</div>
          <div className="num text-muted">순 {compactMoney(h.net_gex)}</div>
        </div>
      )}
    </div>
  );
}

function Legend({ gex, em }: { gex: GexResponse; em?: ExpectedMove }) {
  return (
    <div className="mt-2 grid grid-cols-1 gap-2 px-2 text-[12px] leading-relaxed text-fg-soft md:grid-cols-3">
      <LegendItem color="bg-bear" title={`콜 월 ${gex.call_wall != null ? "$" + gex.call_wall : "—"}`} tip={gex.levels_explained.call_wall} />
      <LegendItem color="bg-bull" title={`풋 월 ${gex.put_wall != null ? "$" + gex.put_wall : "—"}`} tip={gex.levels_explained.put_wall} />
      <LegendItem color="bg-warn" title={`감마 플립 ${gex.gamma_flip != null ? "$" + gex.gamma_flip : "범위 밖"}`} tip={gex.levels_explained.gamma_flip} />
      {em && (
        <p className="text-[11px] text-muted md:col-span-3">
          <span className="mr-1 inline-block h-2 w-3 rounded-sm bg-accent/30 align-middle" />
          {em.explained}
        </p>
      )}
    </div>
  );
}

function LegendItem({ color, title, tip }: { color: string; title: string; tip: string }) {
  return (
    <div className="flex items-start gap-2 rounded-lg bg-white/[0.02] px-2.5 py-1.5">
      <span className={`mt-1.5 h-0.5 w-3 shrink-0 ${color}`} />
      <div>
        <Term tip={tip}><span className="num font-medium text-fg">{title}</span></Term>
      </div>
    </div>
  );
}
