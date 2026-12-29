"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { useSWRConfig } from "swr";
import {
  Area, CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { api, ApiError, useChain, useExpirations } from "@/lib/api";
import type { CurvePoint, Leg, LegType, OptionContract, Side, SimulateResponse } from "@/lib/types";
import { compactMoney, decPct, money, price, shortDate, signTone } from "@/lib/format";
import { cx, ErrorBox, Gauge, Panel, Skeleton, Term } from "./ui";

export interface Preset { name: string; legs: Leg[] }

type EditLeg = Omit<Leg, "premium" | "iv"> & { premium: number | null; iv: number | null; uid: number };

let uidSeq = 1;
const toEdit = (l: Leg): EditLeg => ({ ...l, uid: uidSeq++ });
const strip = (l: EditLeg) => {
  const { uid, ...rest } = l;
  void uid;
  return rest;
};

export default function Simulator({ ticker, spot, preset, onBreakevens }: {
  ticker: string; spot: number; preset: Preset | null; onBreakevens: (prices: number[]) => void;
}) {
  const { data: exps } = useExpirations(ticker);
  const defaultExp = useMemo(() => {
    const list = exps?.expirations ?? [];
    return (list.find((e) => e.dte >= 14 && e.dte <= 45) ?? list[list.length - 1])?.date ?? null;
  }, [exps]);
  const { data: defaultChain } = useChain(ticker, defaultExp);

  // null = untouched: show an at-the-money long call until the user edits or a preset is loaded
  const [editedLegs, setLegs] = useState<EditLeg[] | null>(() => (preset ? preset.legs.map(toEdit) : null));
  const [editedName, setName] = useState<string | null>(preset?.name ?? null);
  const defaultLegs = useMemo<EditLeg[]>(() => {
    const atm = defaultChain && nearest(defaultChain.calls, defaultChain.spot);
    return atm ? [{ type: "call", side: "long", strike: atm.strike, expiration: atm.expiration, quantity: 1,
      premium: null, iv: null, uid: uidSeq++ }] : [];
  }, [defaultChain]);
  const legs = editedLegs ?? defaultLegs;
  const name = editedName ?? (editedLegs ? "" : "콜 매수");

  const [ivShift, setIvShift] = useState(0);          // vol points, e.g. -10 = IV 10%p lower
  const [scenarioPct, setScenarioPct] = useState(0);  // % move from spot
  const [response, setResponse] = useState<SimulateResponse | null>(null);
  const [error, setError] = useState<Error | null>(null);
  const [busy, setBusy] = useState(false);
  const active = legs.length > 0 && legs.some((l) => l.type !== "stock");
  const result = active ? response : null;

  // The price chart marks these prices next to the forecast range
  useEffect(() => onBreakevens(result?.breakevens ?? []), [result, onBreakevens]);

  // Debounced simulation request
  const reqId = useRef(0);
  const legsKey = JSON.stringify(legs.map(strip));
  useEffect(() => {
    if (!active) return;
    const id = ++reqId.current;
    const t = setTimeout(async () => {
      setBusy(true);
      try {
        const res = await api.simulate({ ticker, legs: legs.map(strip), iv_shift: ivShift / 100 });
        if (id === reqId.current) {
          setResponse(res);
          setError(null);
        }
      } catch (e) {
        if (id === reqId.current) setError(e as Error);
      } finally {
        if (id === reqId.current) setBusy(false);
      }
    }, 250);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [legsKey, ivShift, ticker, active]);

  const update = (uid: number, patch: Partial<EditLeg>) =>
    setLegs(legs.map((l) => (l.uid === uid ? { ...l, ...patch } : l)));
  const remove = (uid: number) => setLegs(legs.filter((l) => l.uid !== uid));
  const add = (type: LegType, side: Side) => {
    const chain = defaultChain;
    if (type === "stock") {
      setLegs([...legs, { type, side, strike: null, expiration: null, quantity: 100, premium: null, iv: null, uid: uidSeq++ }]);
      return;
    }
    if (!chain) return;
    const atm = nearest(type === "call" ? chain.calls : chain.puts, chain.spot);
    if (atm) setLegs([...legs, { type, side, strike: atm.strike, expiration: atm.expiration, quantity: 1, premium: null, iv: null, uid: uidSeq++ }]);
  };

  const livePx = result?.live_spot ?? spot;
  const scenarioPrice = livePx * (1 + scenarioPct / 100);
  const scenario = result ? interpolate(result.curve, scenarioPrice) : null;

  return (
    <div className="space-y-3">
      <Panel title="포지션 구성" right={<span className="text-[11px] text-muted">행사가·만기를 바꾸면 즉시 다시 계산됩니다</span>}>
        <div className="space-y-2">
          {legs.map((l) => (
            <LegRow key={l.uid} ticker={ticker} leg={l} expirations={exps?.expirations ?? []}
              onChange={(p) => update(l.uid, p)} onRemove={() => remove(l.uid)} />
          ))}
          {!legs.length && <Skeleton className="h-10" />}
        </div>
        <div className="mt-3 flex flex-wrap gap-1.5">
          {([["call", "long", "+ 콜 매수"], ["put", "long", "+ 풋 매수"], ["call", "short", "+ 콜 매도"],
            ["put", "short", "+ 풋 매도"], ["stock", "long", "+ 주식 100주"]] as [LegType, Side, string][]).map(([t, s, label]) => (
            <button key={label} onClick={() => add(t, s)} disabled={legs.length >= 8}
              className="rounded-md border border-line px-2.5 py-1 text-[12px] text-fg-soft hover:border-line-strong hover:text-fg disabled:opacity-40">
              {label}
            </button>
          ))}
          <button onClick={() => setLegs([])} className="ml-auto rounded-md px-2.5 py-1 text-[12px] text-muted hover:text-bear">
            초기화
          </button>
        </div>
      </Panel>

      <Panel
        title={<span>손익(P&amp;L) 시뮬레이터 {busy && <span className="ml-2 text-[11px] font-normal text-muted">계산 중…</span>}</span>}
        right={<SaveButton ticker={ticker} name={name} setName={setName} result={result} />}
      >
        {error && <div className="mb-3"><ErrorBox error={error} /></div>}
        {!result && !error && <Skeleton className="h-[420px]" />}
        {result && (
          <>
            <Metrics r={result} />
            <OddsTable r={result} />

            <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
              <Slider label="시나리오 주가" tip="만기 전에 주가가 이 가격이 되면 손익이 얼마인지 아래에 표시합니다."
                value={scenarioPct} min={-25} max={25} step={0.5} onChange={setScenarioPct}
                display={`${price(scenarioPrice)} (${scenarioPct > 0 ? "+" : ""}${scenarioPct.toFixed(1)}%)`} />
              <Slider label="IV 변화" tip="내재변동성이 오르거나(이벤트 전) 내리면(실적 발표 후 IV Crush) 오늘 기준 손익이 어떻게 바뀌는지 봅니다."
                value={ivShift} min={-50} max={50} step={1} onChange={setIvShift}
                display={`${ivShift > 0 ? "+" : ""}${ivShift}%p`} />
            </div>
            {scenario && (
              <div className="mt-2 flex flex-wrap gap-x-6 gap-y-1 rounded-lg bg-white/[0.02] px-3 py-2 text-[12px]">
                <span className="text-muted">주가 {price(scenarioPrice)}일 때</span>
                <span>오늘 청산 시 <b className={cx("num", signTone(scenario.today))}>{money(scenario.today, { sign: true })}</b></span>
                <span>만기 시 <b className={cx("num", signTone(scenario.expiry))}>{money(scenario.expiry, { sign: true })}</b></span>
              </div>
            )}

            <PnlChart r={result} scenarioPrice={scenarioPrice} />
            <Heatmap r={result} scenarioPrice={scenarioPrice} />
            <GreeksBox r={result} />
          </>
        )}
      </Panel>
    </div>
  );
}

function nearest(rows: OptionContract[], spot: number) {
  return rows.reduce<OptionContract | null>((best, c) =>
    !best || Math.abs(c.strike - spot) < Math.abs(best.strike - spot) ? c : best, null);
}

function interpolate(curve: CurvePoint[], x: number) {
  if (!curve.length) return null;
  if (x <= curve[0].price) return { today: curve[0].pnl_today, expiry: curve[0].pnl_expiry };
  for (let i = 1; i < curve.length; i++) {
    const a = curve[i - 1], b = curve[i];
    if (x <= b.price) {
      const t = (x - a.price) / (b.price - a.price || 1);
      return { today: a.pnl_today + t * (b.pnl_today - a.pnl_today), expiry: a.pnl_expiry + t * (b.pnl_expiry - a.pnl_expiry) };
    }
  }
  const last = curve[curve.length - 1];
  return { today: last.pnl_today, expiry: last.pnl_expiry };
}

function LegRow({ ticker, leg, expirations, onChange, onRemove }: {
  ticker: string; leg: EditLeg; expirations: { date: string; dte: number }[];
  onChange: (p: Partial<EditLeg>) => void; onRemove: () => void;
}) {
  const { data: chain } = useChain(ticker, leg.type === "stock" ? null : leg.expiration);
  const rows = chain ? (leg.type === "call" ? chain.calls : chain.puts) : [];
  const contract = rows.find((c) => c.strike === leg.strike);
  const idx = rows.findIndex((c) => c.strike === leg.strike);
  const sel = "rounded-md border border-line bg-panel-2 px-2 py-1 text-[12px] text-fg";
  const reset = { premium: null, iv: null };

  const step = (d: number) => {
    const next = rows[idx + d];
    if (next) onChange({ strike: next.strike, ...reset });
  };

  return (
    <div className="flex flex-wrap items-center gap-2 rounded-lg border border-line bg-panel-2/50 px-2.5 py-2">
      <div className="flex overflow-hidden rounded-md border border-line text-[12px]">
        {(["long", "short"] as Side[]).map((s) => (
          <button key={s} onClick={() => onChange({ side: s, ...reset })}
            className={cx("px-2.5 py-1 font-medium", leg.side === s
              ? s === "long" ? "bg-bull/20 text-bull" : "bg-bear/20 text-bear" : "text-muted hover:text-fg-soft")}>
            {s === "long" ? "매수" : "매도"}
          </button>
        ))}
      </div>
      <input type="number" min={1} max={leg.type === "stock" ? 10000 : 100} value={leg.quantity}
        onChange={(e) => onChange({ quantity: Math.max(1, Number(e.target.value) || 1) })}
        className={cx(sel, "num w-16")} aria-label="수량" />
      {leg.type === "stock" ? (
        <span className="text-[12px] text-fg-soft">주 ({ticker} 주식)</span>
      ) : (
        <>
          <select value={leg.type} onChange={(e) => onChange({ type: e.target.value as LegType, ...reset })} className={sel}>
            <option value="call">콜</option>
            <option value="put">풋</option>
          </select>
          <select value={leg.expiration ?? ""} className={sel}
            onChange={(e) => onChange({ expiration: e.target.value, ...reset })}>
            {expirations.map((e) => <option key={e.date} value={e.date}>{shortDate(e.date)} ({e.dte}일)</option>)}
          </select>
          <div className="flex items-center">
            <button onClick={() => step(-1)} disabled={idx <= 0} className="px-1.5 text-muted hover:text-fg disabled:opacity-30" aria-label="낮은 행사가">‹</button>
            <select value={leg.strike ?? ""} className={cx(sel, "num")}
              onChange={(e) => onChange({ strike: Number(e.target.value), ...reset })}>
              {!rows.length && leg.strike != null && <option value={leg.strike}>{leg.strike}</option>}
              {rows.map((c) => (
                <option key={c.strike} value={c.strike}>
                  ${c.strike} {c.in_the_money ? "ITM" : ""}
                </option>
              ))}
            </select>
            <button onClick={() => step(1)} disabled={idx < 0 || idx >= rows.length - 1} className="px-1.5 text-muted hover:text-fg disabled:opacity-30" aria-label="높은 행사가">›</button>
          </div>
          {contract && (
            <span className="num text-[11px] text-muted">
              {price(leg.premium ?? contract.mark)} · Δ {contract.delta.toFixed(2)} · IV {(contract.iv * 100).toFixed(0)}%
              {contract.mark_source !== "mid" && (
                <span className="ml-1 text-warn" title="장 마감 등으로 호가가 없어 마지막 체결가/이론가를 사용">
                  ({contract.mark_source === "last" ? "최근가" : "이론가"})
                </span>
              )}
            </span>
          )}
        </>
      )}
      <button onClick={onRemove} className="ml-auto px-1.5 text-[16px] leading-none text-muted hover:text-bear" aria-label="레그 삭제">×</button>
    </div>
  );
}

function Metrics({ r }: { r: SimulateResponse }) {
  return (
    <div className="flex flex-wrap items-center gap-x-8 gap-y-3">
      <Gauge value={r.probability_of_profit} label="승률 (옵션)" />
      <MetricItem label="승률 (과거)" value={decPct(r.probability_history, 0)}
        tip="최근 30일 실제 변동성이 만기까지 이어진다고 볼 때의 승률입니다. 옵션 기준과 차이가 크면 결과가 그만큼 불확실합니다."
        sub={r.expected_value_history != null ? `기대값 ${money(r.expected_value_history, { sign: true })}` : undefined} />
      <MetricItem label={r.cost_type === "credit" ? "받는 프리미엄" : "지불 비용"} value={money(Math.abs(r.net_cost))}
        tip={r.cost_type === "credit" ? "포지션을 열 때 받는 돈(크레딧)" : "포지션을 열 때 내는 돈(데빗)"} />
      <MetricItem label="최대 수익" value={r.unlimited_profit ? "무제한" : money(r.max_profit)} tone="text-bull" />
      <MetricItem label="최대 손실" value={r.unlimited_loss ? "무제한" : money(r.max_loss)} tone="text-bear"
        tip={r.unlimited_loss ? "가격이 크게 움직이면 손실이 계속 커질 수 있습니다. 초보자에게 위험합니다." : undefined} />
      <MetricItem label="기대값 (EV)" value={money(r.expected_value, { sign: true })} tone={signTone(r.expected_value)}
        tip="옵션 가격이 암시하는 확률로 가중한 만기 평균 손익. 옵션이 공정 가격이면 0에 가깝고, 수수료와 호가 차이는 빠져 있습니다." />
      <MetricItem label="손익분기" value={r.breakevens.map((b) => price(b)).join(" / ") || "—"} />
      <MetricItem label="만기까지" value={`${r.days_to_expiry.toFixed(1)}일`} sub={r.expiration} />
    </div>
  );
}

/** Odds for each option leg; the two estimates are side by side so a disagreement is visible. */
function OddsTable({ r }: { r: SimulateResponse }) {
  return (
    <div className="mt-4 overflow-x-auto rounded-lg border border-line">
      <table className="num w-full text-[12px]">
        <thead className="text-left text-[11px] text-muted">
          <tr>
            <th className="px-3 py-1.5 font-normal">옵션</th>
            <th className="px-3 py-1.5 text-right font-normal"><Term tip="만기에 이 옵션이 행사 가치가 있는 상태로 끝날 확률 (옵션 가격 기준)">만기 내가격 · 옵션</Term></th>
            <th className="px-3 py-1.5 text-right font-normal">만기 내가격 · 과거</th>
            <th className="px-3 py-1.5 text-right font-normal"><Term tip="만기 전에 한 번이라도 주가가 행사가에 닿을 확률의 근사값. 만기 내가격 확률보다 항상 크거나 같습니다.">중간 도달</Term></th>
          </tr>
        </thead>
        <tbody>
          {r.leg_odds.map((o, i) => (
            <tr key={i} className="border-t border-line">
              <td className="px-3 py-1.5">{o.side === "long" ? "매수" : "매도"} ${o.strike} {o.type === "call" ? "콜" : "풋"}</td>
              <td className="px-3 py-1.5 text-right">{decPct(o.itm)}</td>
              <td className="px-3 py-1.5 text-right text-fg-soft">{decPct(o.itm_history)}</td>
              <td className="px-3 py-1.5 text-right">{decPct(o.touch)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {r.earnings_before_expiry && (
        <p className="border-t border-line px-3 py-1.5 text-[11.5px] text-warn">⚠ 만기 전에 실적 발표가 있습니다. 과거 기준 확률에는 이 영향이 들어 있지 않습니다.</p>
      )}
    </div>
  );
}

function MetricItem({ label, value, tone, tip, sub }: { label: string; value: string; tone?: string; tip?: string; sub?: string }) {
  return (
    <div>
      <div className="text-[11px] text-muted">{tip ? <Term tip={tip}>{label}</Term> : label}</div>
      <div className={cx("num mt-0.5 text-[16px] font-semibold", tone)}>{value}</div>
      {sub && <div className="text-[11px] text-muted">{sub}</div>}
    </div>
  );
}

function Slider({ label, tip, value, min, max, step, onChange, display }: {
  label: string; tip: string; value: number; min: number; max: number; step: number;
  onChange: (v: number) => void; display: string;
}) {
  return (
    <label className="block">
      <div className="mb-1 flex items-center justify-between text-[12px]">
        <Term tip={tip}><span className="text-muted">{label}</span></Term>
        <span className="flex items-center gap-2">
          <span className="num font-medium">{display}</span>
          {value !== 0 && <button type="button" onClick={() => onChange(0)} className="text-[11px] text-muted hover:text-fg">재설정</button>}
        </span>
      </div>
      <input type="range" min={min} max={max} step={step} value={value} onChange={(e) => onChange(Number(e.target.value))} className="w-full" />
    </label>
  );
}

function PnlChart({ r, scenarioPrice }: { r: SimulateResponse; scenarioPrice: number }) {
  const ys = r.curve.map((c) => c.pnl_expiry);
  const max = Math.max(...ys), min = Math.min(...ys);
  const zeroOffset = max <= 0 ? 0 : min >= 0 ? 1 : max / (max - min);
  return (
    <div className="mt-4 h-[300px]">
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={r.curve} margin={{ top: 16, right: 12, bottom: 0, left: 4 }}>
          <defs>
            <linearGradient id="pnlFill" x1="0" y1="0" x2="0" y2="1">
              <stop offset={0} stopColor="var(--color-bull)" stopOpacity={0.35} />
              <stop offset={zeroOffset} stopColor="var(--color-bull)" stopOpacity={0.05} />
              <stop offset={zeroOffset} stopColor="var(--color-bear)" stopOpacity={0.05} />
              <stop offset={1} stopColor="var(--color-bear)" stopOpacity={0.35} />
            </linearGradient>
            <linearGradient id="pnlStroke" x1="0" y1="0" x2="0" y2="1">
              <stop offset={zeroOffset} stopColor="var(--color-bull)" />
              <stop offset={zeroOffset} stopColor="var(--color-bear)" />
            </linearGradient>
          </defs>
          <CartesianGrid stroke="var(--color-line)" vertical={false} />
          <XAxis dataKey="price" type="number" domain={["dataMin", "dataMax"]} tickFormatter={(v) => `$${Math.round(v)}`}
            tick={{ fill: "var(--color-muted)", fontSize: 11 }} axisLine={false} tickLine={false} />
          <YAxis tickFormatter={(v) => compactMoney(v)} width={56}
            tick={{ fill: "var(--color-muted)", fontSize: 11 }} axisLine={false} tickLine={false} />
          <ReferenceLine y={0} stroke="var(--color-line-strong)" />
          {r.breakevens.map((b) => (
            <ReferenceLine key={b} x={b} stroke="var(--color-muted)" strokeDasharray="3 4"
              label={{ value: `BE $${b.toFixed(1)}`, position: "insideBottom", fill: "var(--color-muted)", fontSize: 10 }} />
          ))}
          <ReferenceLine x={r.live_spot} stroke="var(--color-fg-soft)" strokeDasharray="2 3"
            label={{ value: `현재 $${r.live_spot.toFixed(2)}`, position: "top", fill: "var(--color-fg-soft)", fontSize: 11 }} />
          {Math.abs(scenarioPrice - r.live_spot) > 0.01 && (
            <ReferenceLine x={scenarioPrice} stroke="var(--color-accent)"
              label={{ value: "시나리오", position: "insideTopRight", fill: "var(--color-accent)", fontSize: 10 }} />
          )}
          <Area type="linear" dataKey="pnl_expiry" stroke="url(#pnlStroke)" strokeWidth={2} fill="url(#pnlFill)" isAnimationActive={false} />
          <Line type="monotone" dataKey="pnl_today" stroke="var(--color-accent)" strokeWidth={1.6} strokeDasharray="5 3" dot={false} isAnimationActive={false} />
          <Tooltip
            cursor={{ stroke: "var(--color-line-strong)" }}
            content={({ active, payload }) => {
              const p = active && (payload?.[0]?.payload as CurvePoint | undefined);
              if (!p) return null;
              return (
                <div className="rounded-lg border border-line-strong bg-panel-2 px-3 py-2 text-[12px] shadow-xl">
                  <div className="num font-medium">주가 {price(p.price)}</div>
                  <div className="num">만기 <span className={signTone(p.pnl_expiry)}>{money(p.pnl_expiry, { sign: true })}</span></div>
                  <div className="num">오늘 <span className={signTone(p.pnl_today)}>{money(p.pnl_today, { sign: true })}</span></div>
                </div>
              );
            }}
          />
        </ComposedChart>
      </ResponsiveContainer>
      <div className="mt-1 flex gap-4 px-2 text-[11px] text-muted">
        <span><span className="mr-1 inline-block h-0.5 w-4 bg-bull align-middle" />만기 손익</span>
        <span><span className="mr-1 inline-block w-4 border-t-2 border-dashed border-accent align-middle" />오늘 손익 (IV 변화 반영)</span>
      </div>
    </div>
  );
}

function Heatmap({ r, scenarioPrice }: { r: SimulateResponse; scenarioPrice: number }) {
  const { prices, dates, pnl } = r.heatmap;
  const maxAbs = Math.max(1, ...pnl.flat().map(Math.abs));
  const nearestRow = prices.reduce((bi, p, i) => (Math.abs(p - scenarioPrice) < Math.abs(prices[bi] - scenarioPrice) ? i : bi), 0);
  const cell = (v: number) => {
    const a = Math.min(1, Math.abs(v) / maxAbs);
    const alpha = 0.08 + a * 0.62;
    return v >= 0 ? `rgba(16,185,129,${alpha})` : `rgba(255,107,107,${alpha})`;
  };
  return (
    <div className="mt-5">
      <div className="mb-1.5 flex items-center justify-between text-[12px]">
        <Term tip="세로는 주가, 가로는 날짜입니다. 각 칸은 그 날짜에 그 주가일 때의 예상 손익입니다. 시간이 지날수록 시간가치(Theta)가 어떻게 작용하는지 보입니다.">
          <span className="font-semibold">날짜별 예상 손익 히트맵</span>
        </Term>
        <span className="text-[11px] text-muted">초록 = 이익 · 빨강 = 손실</span>
      </div>
      <div className="scroll-thin overflow-x-auto">
        <table className="num w-full border-separate border-spacing-[2px] text-[10.5px]">
          <thead>
            <tr>
              <th className="sticky left-0 bg-panel px-1 text-right font-normal text-muted">주가 \ 날짜</th>
              {dates.map((d, i) => (
                <th key={i} className="px-1 font-normal text-muted">{i === dates.length - 1 ? "만기" : shortDate(d)}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {prices.map((p, ri) => (
              <tr key={ri}>
                <td className={cx("sticky left-0 bg-panel px-1 text-right", ri === nearestRow ? "font-semibold text-accent" : "text-fg-soft")}>
                  ${p.toFixed(p >= 100 ? 0 : 2)}
                </td>
                {pnl[ri].map((v, ci) => (
                  <td key={ci} title={`${dates[ci]} · $${p.toFixed(2)} → ${money(v, { sign: true })}`}
                    className={cx("rounded-[3px] px-1 py-0.5 text-center text-fg", ri === nearestRow && "ring-1 ring-accent/60")}
                    style={{ background: cell(v) }}>
                    {compactMoney(v)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function GreeksBox({ r }: { r: SimulateResponse }) {
  const items: [string, string, number][] = [
    ["Delta", r.greeks_explained.delta, r.greeks.delta],
    ["Gamma", r.greeks_explained.gamma, r.greeks.gamma],
    ["Theta", r.greeks_explained.theta, r.greeks.theta],
    ["Vega", r.greeks_explained.vega, r.greeks.vega],
  ];
  return (
    <div className="mt-5 grid grid-cols-1 gap-2 md:grid-cols-2">
      {items.map(([k, text, v]) => (
        <div key={k} className="rounded-lg border border-line bg-panel-2/40 px-3 py-2">
          <div className="flex items-baseline justify-between">
            <span className="text-[12px] font-semibold">{k}</span>
            <span className={cx("num text-[13px] font-semibold", signTone(v))}>{v > 0 ? "+" : ""}{v.toFixed(k === "Gamma" ? 3 : 2)}</span>
          </div>
          <p className="mt-0.5 text-[11.5px] leading-relaxed text-fg-soft">{text.split("→")[1]?.trim() ?? text}</p>
        </div>
      ))}
    </div>
  );
}

function SaveButton({ ticker, name, setName, result }: {
  ticker: string; name: string; setName: (s: string) => void; result: SimulateResponse | null;
}) {
  const { mutate } = useSWRConfig();
  const [state, setState] = useState<"idle" | "saving" | "saved" | "error">("idle");
  const [msg, setMsg] = useState("");
  const save = async () => {
    if (!result) return;
    setState("saving");
    try {
      await api.createPosition({ ticker, strategy_name: name.trim() || "사용자 전략", legs: result.legs });
      await mutate("/positions");
      setState("saved");
      setMsg("모의 포지션에 저장했습니다");
    } catch (e) {
      setState("error");
      setMsg(e instanceof ApiError ? e.message : "저장 실패");
    }
    setTimeout(() => setState("idle"), 2500);
  };
  return (
    <div className="flex items-center gap-2">
      {state !== "idle" && state !== "saving" && (
        <span className={cx("text-[11px]", state === "saved" ? "text-bull" : "text-bear")}>{msg}</span>
      )}
      <input value={name} onChange={(e) => setName(e.target.value)} placeholder="전략 이름" maxLength={80}
        className="w-36 rounded-md border border-line bg-panel-2 px-2 py-1 text-[12px]" />
      <button onClick={save} disabled={!result || state === "saving"}
        className="rounded-lg bg-bull px-3 py-1.5 text-[12px] font-semibold text-bg hover:bg-bull-soft disabled:opacity-40">
        {state === "saving" ? "저장 중…" : "모의 진입 저장"}
      </button>
    </div>
  );
}
