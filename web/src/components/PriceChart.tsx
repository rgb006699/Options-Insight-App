"use client";

import { useMemo, useState } from "react";
import { useForecast, useGex, useHistory } from "@/lib/api";
import { compactMoney, int, pct, price, shortDate, signTone } from "@/lib/format";
import { macd, rsi, sma, type Series } from "@/lib/indicators";
import type { Bar, ConePoint, GexResponse, PriceRange } from "@/lib/types";
import { ChartTip, Key, linePath, niceTicks, useWidth } from "./chart";
import { cx, ErrorBox, Panel, Skeleton, SourceBadge, Term } from "./ui";

const H = 380;
const M = { top: 14, bottom: 24 };
const AXIS = 58;
const RANGES = [{ n: 21, label: "1M" }, { n: 63, label: "3M" }, { n: 126, label: "6M" }, { n: 252, label: "1Y" }];
const MAS = [
  { n: 20, color: "var(--color-ma-20)", dash: undefined },
  { n: 50, color: "var(--color-ma-50)", dash: "6 3" },
  { n: 200, color: "var(--color-ma-200)", dash: "2 3" },
];
const DAY = 86_400_000;
const utc = (d: string) => Date.parse(`${d}T00:00:00Z`);

type Toggle = "ma20" | "ma50" | "ma200" | "hist" | "rsi" | "macd";

function weekdaysBetween(from: string, to: string) {
  let n = 0;
  for (let t = utc(from) + DAY; t <= utc(to); t += DAY) if (![0, 6].includes(new Date(t).getUTCDay())) n++;
  return n;
}

/** Range at a day between expirations. Ranges widen with the square root of time. */
function rangeAt(cone: ConePoint[], spot: number, day: number, kind: "implied" | "history"): PriceRange | null {
  let a = { d: 0, r: { lo95: spot, lo68: spot, median: spot, hi68: spot, hi95: spot } as PriceRange };
  for (const c of cone) {
    const r = c[kind];
    if (!r) return null;
    if (day <= c.dte) {
      const t = (Math.sqrt(day) - Math.sqrt(a.d)) / (Math.sqrt(c.dte) - Math.sqrt(a.d) || 1);
      const mix = (k: keyof PriceRange) => a.r[k] + (r[k] - a.r[k]) * t;
      return { lo95: mix("lo95"), lo68: mix("lo68"), median: mix("median"), hi68: mix("hi68"), hi95: mix("hi95") };
    }
    a = { d: c.dte, r };
  }
  return a.r;
}

export default function PriceChart({ ticker, expiration, breakevens }: {
  ticker: string; expiration: string | null; breakevens: number[];
}) {
  const { data: hist, error: hErr } = useHistory(ticker, 500);
  const { data: gex, error: gErr } = useGex(ticker);
  const { data: fc, error: fErr } = useForecast(ticker, expiration);
  const [range, setRange] = useState(63);
  const [on, setOn] = useState<Record<Toggle, boolean>>({ ma20: true, ma50: true, ma200: false, hist: false, rsi: true, macd: false });
  const flip = (k: Toggle) => setOn((s) => ({ ...s, [k]: !s[k] }));
  const err = hErr ?? gErr;

  return (
    <Panel
      title="주가 · 예상 범위 · 딜러 감마(GEX)"
      right={
        <div className="flex items-center gap-2">
          {hist && <SourceBadge source={hist.source} />}
          <div className="flex rounded-md border border-line p-0.5">
            {RANGES.map((r) => (
              <button key={r.n} onClick={() => setRange(r.n)} aria-pressed={range === r.n}
                className={cx("rounded px-2 py-0.5 text-[11px]", range === r.n ? "bg-panel-2 text-fg" : "text-muted hover:text-fg-soft")}>
                {r.label}
              </button>
            ))}
          </div>
        </div>
      }
      bodyClass="px-2 pb-3 pt-2"
    >
      <div className="mb-1 flex flex-wrap items-center gap-1.5 px-2">
        {([["ma20", "MA 20"], ["ma50", "MA 50"], ["ma200", "MA 200"], ["hist", "과거 기준 범위"], ["rsi", "RSI"], ["macd", "MACD"]] as [Toggle, string][])
          .map(([k, label]) => (
            <button key={k} onClick={() => flip(k)} aria-pressed={on[k]}
              className={cx("rounded-md border px-2 py-0.5 text-[11px]", on[k] ? "border-line-strong bg-panel-2 text-fg" : "border-line text-muted hover:text-fg-soft")}>
              {label}
            </button>
          ))}
      </div>
      {err && <ErrorBox error={err} />}
      {fErr && !err && <p className="px-2 pb-1 text-[11px] text-warn">예상 범위를 불러오지 못했습니다: {fErr.message}</p>}
      {!err && (!hist || !gex) && <Skeleton className="h-[540px]" />}
      {!err && hist && gex && (
        <Plot key={ticker} bars={hist.bars} range={range} on={on} gex={gex}
          cone={fc?.ticker === ticker ? fc.cone.filter((c) => c.dte <= fc.dte) : []}
          earnings={fc?.earnings.date ?? null} breakevens={breakevens} />
      )}
    </Panel>
  );
}

function Plot({ bars, range, on, gex, cone, earnings, breakevens }: {
  bars: Bar[]; range: number; on: Record<Toggle, boolean>; gex: GexResponse;
  cone: ConePoint[]; earnings: string | null; breakevens: number[];
}) {
  const [ref, W] = useWidth();
  const [hoverX, setHoverX] = useState<number | null>(null);

  // Indicators use the full history so the first visible bar already has values
  const all = useMemo(() => {
    const c = bars.map((b) => b.close);
    return { ma: MAS.map((m) => sma(c, m.n)), rsi: rsi(c), macd: macd(c) };
  }, [bars]);

  const from = Math.max(0, bars.length - range);
  const view = bars.slice(from);
  const cut = (s: Series) => s.slice(from);
  const n = view.length;
  const last = view[n - 1];
  const spot = gex.spot;
  const target = cone[cone.length - 1];

  const plotW = Math.max(0, W - AXIS);
  const slots = target ? weekdaysBetween(last.date, target.expiration) : 0;
  const futureW = target ? Math.min(plotW * 0.36, Math.max(110, (plotW * slots) / (n + slots))) : 0;
  const pastW = plotW - futureW;
  const slot = pastW / n;
  const bx = (i: number) => (i + 0.5) * slot;
  const x0 = bx(n - 1);
  const dayX = (day: number) => x0 + (target ? (day / target.dte) * (plotW - x0 - 2) : 0);

  const domain = useMemo<[number, number]>(() => {
    const vals = view.flatMap((b) => [b.low, b.high]);
    if (target) vals.push(target.implied.lo95, target.implied.hi95);
    if (target?.history && on.hist) vals.push(target.history.lo95, target.history.hi95);
    for (const v of [gex.call_wall, gex.put_wall, gex.gamma_flip]) if (v) vals.push(v);
    const lo = Math.min(...vals), hi = Math.max(...vals), pad = (hi - lo) * 0.04;
    return [Math.max(0, lo - pad), hi + pad];
  }, [view, target, gex, on.hist]);
  const y = (p: number) => M.top + (1 - (p - domain[0]) / (domain[1] - domain[0])) * (H - M.top - M.bottom);
  const inside = (p: number | null): p is number => p != null && p >= domain[0] && p <= domain[1];

  const days = target ? Array.from({ length: 41 }, (_, i) => (target.dte * (i / 40) ** 2)) : [];
  const band = (kind: "implied" | "history", lo: "lo68" | "lo95", hi: "hi68" | "hi95") => {
    const rs = days.map((d) => ({ d, r: rangeAt(cone, spot, d, kind) }));
    if (!rs.length || rs.some((p) => !p.r)) return "";
    const top = rs.map((p) => `${dayX(p.d).toFixed(1)},${y(p.r![hi]).toFixed(1)}`);
    const bottom = rs.map((p) => `${dayX(p.d).toFixed(1)},${y(p.r![lo]).toFixed(1)}`).reverse();
    return `M${top.join("L")}L${bottom.join("L")}Z`;
  };

  const panes: { id: "vol" | "rsi" | "macd"; h: number }[] = [{ id: "vol", h: 62 }];
  if (on.rsi) panes.push({ id: "rsi", h: 72 });
  if (on.macd) panes.push({ id: "macd", h: 72 });
  const totalH = H + panes.reduce((a, p) => a + p.h, 0);

  const earnDay = earnings && target ? Math.round((utc(earnings) - (utc(target.expiration) - target.dte * DAY)) / DAY) : null;
  const showEarn = earnDay != null && target && earnDay >= 0 && earnDay <= target.dte;

  const hoverBar = hoverX != null && hoverX < pastW ? Math.max(0, Math.min(n - 1, Math.floor(hoverX / slot))) : null;
  const hoverDay = hoverX != null && hoverX >= pastW && target
    ? Math.max(0, Math.min(target.dte, Math.round(((hoverX - x0) / (plotW - x0 - 2)) * target.dte))) : null;
  const every = Math.max(1, Math.ceil(64 / slot));

  const levels = [
    { v: gex.call_wall, color: "var(--color-bear)", label: "콜 월" },
    { v: gex.put_wall, color: "var(--color-bull)", label: "풋 월" },
    { v: gex.gamma_flip, color: "var(--color-warn)", label: "감마 플립", dash: "5 4" },
  ].filter((l) => l.v != null).sort((a, b) => b.v! - a.v!);
  // Keep level labels apart when two levels share nearly the same price
  const labelYs = levels.reduce<number[]>((ys, l) => [...ys, Math.max(y(l.v!) - 4, (ys[ys.length - 1] ?? -Infinity) + 13)], []);

  let top = H;
  return (
    <>
      <div className="flex">
        <div ref={ref} className="relative min-w-0 flex-1" style={{ height: totalH }}
          onPointerMove={(e) => {
            const x = e.clientX - e.currentTarget.getBoundingClientRect().left;
            setHoverX(x <= plotW ? x : null);
          }}
          onPointerLeave={() => setHoverX(null)}>
          {W > 0 && (
            <svg width={W} height={totalH} role="img"
              aria-label={`최근 ${n}거래일 주가${target ? `와 ${target.expiration}까지의 예상 범위 ${price(target.implied.lo68)}~${price(target.implied.hi68)} (68%)` : ""}`}>
              {niceTicks(domain[0], domain[1], 6).map((t) => (
                <g key={t}>
                  <line x1={0} x2={plotW} y1={y(t)} y2={y(t)} stroke="var(--color-line)" />
                  <text x={plotW + 8} y={y(t) + 4} fontSize={11} fill="var(--color-muted)">${t}</text>
                </g>
              ))}

              {target && (
                <>
                  <path d={band("implied", "lo95", "hi95")} fill="var(--color-accent)" fillOpacity={0.1} />
                  <path d={band("implied", "lo68", "hi68")} fill="var(--color-accent)" fillOpacity={0.2} />
                  {on.hist && <path d={band("history", "lo68", "hi68")} fill="none" stroke="var(--color-hist)" strokeWidth={1.5} strokeDasharray="5 3" />}
                  <line x1={pastW} x2={pastW} y1={M.top} y2={H - M.bottom} stroke="var(--color-line-strong)" />
                </>
              )}

              {levels.map((l, i) => (
                <g key={l.label}>
                  <line x1={0} x2={plotW} y1={y(l.v!)} y2={y(l.v!)} stroke={l.color} strokeWidth={1.2} strokeOpacity={0.8} strokeDasharray={l.dash} />
                  <text x={6} y={labelYs[i]} fontSize={11} fontWeight={600} fill="var(--color-fg)" stroke="var(--color-panel)" strokeWidth={3} paintOrder="stroke">
                    {l.label} ${l.v}
                  </text>
                </g>
              ))}

              {view.map((b, i) => {
                const up = b.close >= b.open, color = up ? "var(--color-bull)" : "var(--color-bear)";
                const w = Math.max(1, Math.min(12, slot * 0.68));
                const yo = y(Math.max(b.open, b.close)), yc = y(Math.min(b.open, b.close));
                return (
                  <g key={b.date}>
                    <line x1={bx(i)} x2={bx(i)} y1={y(b.high)} y2={y(b.low)} stroke={color} strokeWidth={1} />
                    <rect x={bx(i) - w / 2} y={yo} width={w} height={Math.max(1, yc - yo)} fill={color} />
                  </g>
                );
              })}
              {MAS.map((m, k) => on[`ma${m.n}` as Toggle] && (
                <path key={m.n} fill="none" stroke={m.color} strokeWidth={1.5} strokeDasharray={m.dash}
                  d={linePath(cut(all.ma[k]).map((v, i) => (inside(v) ? [bx(i), y(v)] : null)))} />
              ))}

              {showEarn && (
                <g>
                  <line x1={dayX(earnDay)} x2={dayX(earnDay)} y1={M.top + 14} y2={H - M.bottom} stroke="var(--color-warn)" strokeDasharray="3 3" />
                  <text x={Math.min(dayX(earnDay), plotW - 30)} y={M.top + 9} textAnchor="middle" fontSize={11} fill="var(--color-warn)">실적 {shortDate(earnings!)}</text>
                </g>
              )}
              {target && breakevens.filter(inside).map((b) => (
                <g key={b}>
                  <line x1={pastW} x2={plotW} y1={y(b)} y2={y(b)} stroke="var(--color-fg)" strokeDasharray="2 3" />
                  <text x={pastW + 5} y={y(b) - 4} fontSize={10.5} fill="var(--color-fg)" stroke="var(--color-panel)" strokeWidth={3} paintOrder="stroke">손익분기 ${b.toFixed(2)}</text>
                </g>
              ))}

              <line x1={0} x2={plotW} y1={y(spot)} y2={y(spot)} stroke="var(--color-fg-soft)" strokeOpacity={0.5} strokeDasharray="2 3" />
              <rect x={plotW + 2} y={y(spot) - 9} width={AXIS - 4} height={18} rx={3} fill="var(--color-fg)" />
              <text x={plotW + AXIS / 2} y={y(spot) + 4} textAnchor="middle" fontSize={11} fontWeight={600} fill="var(--color-bg)">{spot.toFixed(2)}</text>

              {view.map((b, i) => (n - 1 - i) % every === 0 && bx(i) > 16 && (i < n - 1 || !target) && (
                <text key={b.date} x={bx(i)} y={H - 7} textAnchor="middle" fontSize={11} fill="var(--color-muted)">{shortDate(b.date)}</text>
              ))}
              {target && (
                <>
                  <text x={pastW} y={H - 7} textAnchor="middle" fontSize={11} fill="var(--color-fg-soft)">현재</text>
                  <text x={plotW} y={H - 7} textAnchor="end" fontSize={11} fill="var(--color-fg-soft)">만기 {shortDate(target.expiration)}</text>
                </>
              )}

              {panes.map((p) => {
                const t = top;
                top += p.h;
                return <SubPane key={p.id} id={p.id} top={t} h={p.h} plotW={plotW} slot={slot} bx={bx} view={view}
                  rsi={cut(all.rsi)} macd={{ line: cut(all.macd.line), signal: cut(all.macd.signal), hist: cut(all.macd.hist) }} />;
              })}

              {hoverX != null && (
                <line x1={hoverBar != null ? bx(hoverBar) : dayX(hoverDay ?? 0)} x2={hoverBar != null ? bx(hoverBar) : dayX(hoverDay ?? 0)}
                  y1={M.top} y2={totalH} stroke="var(--color-line-strong)" />
              )}
            </svg>
          )}
          {hoverBar != null && <BarTip x={hoverX!} width={W} bar={view[hoverBar]} prev={bars[from + hoverBar - 1]}
            ma={MAS.map((m, k) => ({ n: m.n, v: on[`ma${m.n}` as Toggle] ? all.ma[k][from + hoverBar] : null }))}
            rsi={on.rsi ? all.rsi[from + hoverBar] : null} />}
          {hoverDay != null && target && <FutureTip x={hoverX!} width={W} day={hoverDay} target={target}
            implied={rangeAt(cone, spot, hoverDay, "implied")} history={on.hist ? rangeAt(cone, spot, hoverDay, "history") : null} />}
        </div>
        <GexProfile gex={gex} domain={domain} />
      </div>

      <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 px-2 text-[11px] text-fg-soft">
        {target && <><Key color="var(--color-accent)" box>옵션 기준 예상 범위 (진한 띠 68%, 옅은 띠 95%)</Key>
          {on.hist && target.history && <Key color="var(--color-hist)" dashed>과거 기준 68%</Key>}</>}
        {MAS.map((m) => on[`ma${m.n}` as Toggle] && <Key key={m.n} color={m.color} dashed={!!m.dash}>MA {m.n}</Key>)}
        <Term tip={gex.levels_explained.call_wall}>콜 월</Term>
        <Term tip={gex.levels_explained.put_wall}>풋 월</Term>
        <Term tip={gex.levels_explained.gamma_flip}>감마 플립{gex.gamma_flip == null ? " (범위 밖)" : ""}</Term>
      </div>
      {target && (
        <p className="mt-1.5 px-2 text-[12px] leading-relaxed text-fg-soft">
          {target.expiration}까지 옵션 시장은 <b className="num text-fg">{price(target.implied.lo68)} ~ {price(target.implied.hi68)}</b> 안에서 끝날 확률을 약 68%로 봅니다.
          {" "}방향 예측이 아니라 변동 폭의 추정치입니다.
        </p>
      )}
    </>
  );
}

function SubPane({ id, top, h, plotW, slot, bx, view, rsi, macd }: {
  id: "vol" | "rsi" | "macd"; top: number; h: number; plotW: number; slot: number; bx: (i: number) => number;
  view: Bar[]; rsi: Series; macd: { line: Series; signal: Series; hist: Series };
}) {
  const t = top + 16, b = top + h - 4;
  const w = Math.max(1, Math.min(12, slot * 0.68));
  const at = (v: number, lo: number, hi: number) => b - ((v - lo) / (hi - lo || 1)) * (b - t);
  const pts = (s: Series, lo: number, hi: number) => linePath(s.map((v, i) => (v != null ? [bx(i), at(v, lo, hi)] : null)));
  const label = { vol: "거래량", rsi: "RSI 14", macd: "MACD 12·26·9 (실선) / 시그널 (점선)" }[id];
  const maxV = Math.max(1, ...view.map((v) => v.volume));
  const m = Math.max(1e-6, ...[...macd.line, ...macd.signal, ...macd.hist].map((v) => Math.abs(v ?? 0)));
  return (
    <g>
      <line x1={0} x2={plotW} y1={top} y2={top} stroke="var(--color-line-strong)" />
      <text x={6} y={top + 12} fontSize={10.5} fill="var(--color-muted)">{label}</text>
      {id === "vol" && view.map((v, i) => (
        <rect key={v.date} x={bx(i) - w / 2} width={w} y={at(v.volume, 0, maxV)} height={b - at(v.volume, 0, maxV)}
          fill={v.close >= v.open ? "var(--color-bull)" : "var(--color-bear)"} fillOpacity={0.55} />
      ))}
      {id === "vol" && <text x={plotW + 8} y={t + 6} fontSize={10.5} fill="var(--color-muted)">{(maxV / 1e6).toFixed(0)}M</text>}
      {id === "rsi" && (
        <>
          {[30, 70].map((v) => (
            <g key={v}>
              <line x1={0} x2={plotW} y1={at(v, 0, 100)} y2={at(v, 0, 100)} stroke="var(--color-line-strong)" strokeDasharray="3 3" />
              <text x={plotW + 8} y={at(v, 0, 100) + 4} fontSize={10.5} fill="var(--color-muted)">{v}</text>
            </g>
          ))}
          <path d={pts(rsi, 0, 100)} fill="none" stroke="var(--color-accent)" strokeWidth={1.5} />
        </>
      )}
      {id === "macd" && (
        <>
          {macd.hist.map((v, i) => v != null && (
            <rect key={i} x={bx(i) - w / 2} width={w} y={Math.min(at(v, -m, m), at(0, -m, m))} height={Math.max(0.5, Math.abs(at(v, -m, m) - at(0, -m, m)))}
              fill={v >= 0 ? "var(--color-bull)" : "var(--color-bear)"} fillOpacity={0.45} />
          ))}
          <text x={plotW + 8} y={at(0, -m, m) + 4} fontSize={10.5} fill="var(--color-muted)">0</text>
          <path d={pts(macd.line, -m, m)} fill="none" stroke="var(--color-accent)" strokeWidth={1.5} />
          <path d={pts(macd.signal, -m, m)} fill="none" stroke="var(--color-hist)" strokeWidth={1.5} strokeDasharray="4 3" />
        </>
      )}
    </g>
  );
}

function BarTip({ x, width, bar, prev, ma, rsi }: {
  x: number; width: number; bar: Bar; prev?: Bar; ma: { n: number; v: number | null }[]; rsi: number | null;
}) {
  const chg = prev ? (bar.close / prev.close - 1) * 100 : null;
  return (
    <ChartTip x={x} width={width}>
      <div className="text-muted">{bar.date}</div>
      <div className="num mt-0.5 font-medium">종가 {price(bar.close)} <span className={signTone(chg)}>{pct(chg)}</span></div>
      <div className="num text-fg-soft">시 {price(bar.open)} · 고 {price(bar.high)} · 저 {price(bar.low)}</div>
      <div className="num text-fg-soft">거래량 {int(bar.volume)}</div>
      {ma.map((m) => m.v != null && <div key={m.n} className="num text-fg-soft">MA {m.n} {price(m.v)}</div>)}
      {rsi != null && <div className="num text-fg-soft">RSI {rsi.toFixed(0)}</div>}
    </ChartTip>
  );
}

function FutureTip({ x, width, day, target, implied, history }: {
  x: number; width: number; day: number; target: ConePoint; implied: PriceRange | null; history: PriceRange | null;
}) {
  if (!implied) return null;
  const date = new Date(utc(target.expiration) - (target.dte - day) * DAY).toISOString().slice(0, 10);
  return (
    <ChartTip x={x} width={width}>
      <div className="text-muted">{date} · {day}일 뒤</div>
      <div className="num mt-0.5">68% {price(implied.lo68)} ~ {price(implied.hi68)}</div>
      <div className="num">95% {price(implied.lo95)} ~ {price(implied.hi95)}</div>
      {history && <div className="num text-fg-soft">과거 기준 68% {price(history.lo68)} ~ {price(history.hi68)}</div>}
    </ChartTip>
  );
}

/** Horizontal GEX bars by strike on the same price axis as the chart: calls right (green), puts left (red). */
function GexProfile({ gex, domain }: { gex: GexResponse; domain: [number, number] }) {
  const W = 150;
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
        <text x={mid - 6} y={H - 7} textAnchor="end" fontSize={10} fill="var(--color-muted)">풋 GEX</text>
        <text x={mid + 6} y={H - 7} fontSize={10} fill="var(--color-muted)">콜 GEX</text>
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
