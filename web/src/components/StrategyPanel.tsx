"use client";

import { useId, useState } from "react";
import { useExpirations, useStrategies } from "@/lib/api";
import type { CurvePoint, Leg, StrategyCard } from "@/lib/types";
import { decPct, directionKo, directionTone, money, price, regimeKo, regimeTone, signTone } from "@/lib/format";
import { Badge, cx, ErrorBox, Meter, Skeleton, SourceBadge, Term } from "./ui";

export default function StrategyPanel({ ticker, onOpen }: {
  ticker: string; onOpen: (name: string, legs: Leg[]) => void;
}) {
  const [exp, setExp] = useState<string | null>(null);
  const { data: exps } = useExpirations(ticker);
  const { data, error, mutate, isLoading } = useStrategies(ticker, exp);

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-panel px-4 py-3">
        <div className="flex flex-wrap items-center gap-2 text-[12px]">
          {data ? (
            <>
              <span className="text-muted">시장 판단</span>
              <Badge tone={directionTone[data.view.outlook]}>{directionKo[data.view.outlook]}</Badge>
              <span className="text-muted">
                (<Term tip="최근 20·50일 이동평균과 20일 수익률로 계산한 추세 점수(-1~1)">추세</Term>{" "}
                <span className={cx("num", signTone(data.view.trend_score))}>{data.view.trend_score.toFixed(2)}</span>
                {" · "}<Term tip="최근 48시간 AI 뉴스 센티먼트(-1~1, 영향도 가중)">뉴스</Term>{" "}
                <span className={cx("num", signTone(data.view.news_score))}>{data.view.news_score.toFixed(2)}</span>)
              </span>
              <Badge tone={regimeTone[data.iv_regime]}>{regimeKo[data.iv_regime]}</Badge>
              {data.earnings_warning && (
                <Badge tone="bg-warn/20 text-warn ring-warn/40" title="매수 전략 감점, 매도/스프레드 가점">⚠ 실적 D-{data.earnings.days_until}</Badge>
              )}
              {!data.earnings_warning && data.earnings_before_expiry && (
                <Badge tone="bg-warn/15 text-warn ring-warn/30" title="선택한 만기 전에 실적 발표가 있습니다. 적합도 점수에는 반영되지 않습니다.">⚠ 만기 전 실적 {data.earnings.date}</Badge>
              )}
              <SourceBadge source={data.source} />
            </>
          ) : <Skeleton className="h-5 w-72" />}
        </div>
        <label className="flex items-center gap-2 text-[12px] text-muted">
          만기
          <select value={exp ?? data?.expiration ?? ""} onChange={(e) => setExp(e.target.value)}
            className="rounded-md border border-line bg-panel-2 px-2 py-1 text-[12px] text-fg">
            {exps?.expirations.map((e) => <option key={e.date} value={e.date}>{e.date} ({e.dte}일)</option>)}
          </select>
        </label>
      </div>

      {error && <ErrorBox error={error} onRetry={() => mutate()} />}
      {isLoading && !data && (
        <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-64" />)}</div>
      )}
      {data && (
        <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
          {data.strategies.map((s, i) => <Card key={s.key} s={s} rank={i} spot={data.spot} onOpen={onOpen} />)}
        </div>
      )}
      {data && <p className="px-1 text-[11px] text-muted">{data.disclaimer}</p>}
    </div>
  );
}

function scoreTone(score: number) {
  return score >= 70 ? "text-bull" : score >= 45 ? "text-warn" : "text-bear";
}

function Card({ s, rank, spot, onOpen }: {
  s: StrategyCard; rank: number; spot: number; onOpen: (name: string, legs: Leg[]) => void;
}) {
  const [open, setOpen] = useState(false);
  const m = s.metrics;
  const top = rank < 3;
  return (
    <article className={cx("flex flex-col rounded-xl border bg-panel p-4", top ? "border-line-strong" : "border-line opacity-90")}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            {rank === 0 && <Badge tone="bg-accent/15 text-accent ring-accent/30">추천 1위</Badge>}
            <h3 className="text-[14px] font-semibold">{s.name_ko}</h3>
          </div>
          <div className="text-[11px] text-muted">{s.name} · {legSummary(s.legs)}</div>
        </div>
        <div className="text-right">
          <div className={cx("num text-[22px] font-semibold leading-none", scoreTone(s.score))}>{s.score}</div>
          <div className="text-[10px] text-muted">적합도</div>
        </div>
      </div>

      <p className="mt-2 text-[12px] leading-relaxed text-fg-soft">{s.summary_ko}</p>

      <div className="mt-3 flex items-center gap-3">
        <MiniCurve curve={s.curve} spot={spot} />
        <dl className="grid flex-1 grid-cols-2 gap-x-3 gap-y-1.5 text-[11px]">
          <dt className="text-muted">최대 수익</dt>
          <dd className="num text-right text-bull">{m.unlimited_profit ? "무제한" : money(m.max_profit)}</dd>
          <dt className="text-muted">최대 손실</dt>
          <dd className="num text-right text-bear">{m.unlimited_loss ? "무제한" : money(m.max_loss)}</dd>
          <dt className="text-muted">{m.cost_type === "credit" ? "받는 프리미엄" : "지불 비용"}</dt>
          <dd className="num text-right">{money(Math.abs(m.net_cost))}</dd>
          <dt className="text-muted"><Term tip="만기 시 손익이 0이 되는 주가">손익분기</Term></dt>
          <dd className="num text-right">{m.breakevens.map((b) => price(b)).join(" / ") || "—"}</dd>
          <dt className="text-muted"><Term tip="기대값(EV): 옵션 가격이 암시하는 확률로 가중한 만기 평균 손익. 회색 값은 모델 오차나 이자 수준이라 의미가 없고 적합도 점수에도 넣지 않습니다.">기대값</Term></dt>
          <dd className={cx("num text-right", m.expected_value_signal === "none" ? "text-muted" : signTone(m.expected_value))}>{money(m.expected_value, { sign: true })}</dd>
        </dl>
      </div>

      <div className="mt-3">
        <div className="mb-1 flex justify-between text-[11px]">
          <Term tip="승률(PoP): 만기에 이익으로 끝날 확률. 옵션은 행사가별 옵션 가격이 암시하는 값, 과거는 최근 30일 실제 변동성 기준입니다.">승률</Term>
          <span className="num font-medium">옵션 {decPct(m.probability_of_profit, 0)} <span className="text-muted">· 과거 {decPct(m.probability_history, 0)}</span></span>
        </div>
        <Meter value={m.probability_of_profit * 100}
          tone={m.probability_of_profit >= 0.6 ? "bg-bull" : m.probability_of_profit >= 0.4 ? "bg-warn" : "bg-bear"} />
      </div>

      {s.reasons.length > 0 && (
        <ul className="mt-3 space-y-1 text-[11.5px] leading-relaxed text-fg-soft">
          {s.reasons.map((r) => <li key={r} className="flex gap-1.5"><span className="text-muted">•</span>{r}</li>)}
        </ul>
      )}

      {open && (
        <div className="mt-3 space-y-2 rounded-lg bg-white/[0.02] p-3 text-[11.5px] leading-relaxed">
          <p><span className="font-semibold text-bull">진입</span> <span className="text-fg-soft">{s.scenarios.entry}</span></p>
          <p><span className="font-semibold text-warn">청산</span> <span className="text-fg-soft">{s.scenarios.exit}</span></p>
          <p className="text-muted">{m.greeks_explained.theta}</p>
          {s.meta.collateral && <p className="text-muted">필요 담보 현금 {money(s.meta.collateral)}</p>}
        </div>
      )}

      <div className="mt-auto flex items-center justify-between gap-2 pt-3">
        <button onClick={() => setOpen((o) => !o)} className="text-[12px] text-muted hover:text-fg-soft">
          {open ? "접기" : "진입·청산 시나리오"}
        </button>
        <button onClick={() => onOpen(s.name_ko, s.legs)}
          className="rounded-lg bg-accent/15 px-3 py-1.5 text-[12px] font-medium text-accent ring-1 ring-accent/30 hover:bg-accent/25">
          시뮬레이터에서 열기 →
        </button>
      </div>
    </article>
  );
}

export function legSummary(legs: Leg[]) {
  return legs.map((l) => {
    if (l.type === "stock") return `주식 ${l.quantity}주 ${l.side === "long" ? "매수" : "매도"}`;
    return `${l.side === "long" ? "+" : "−"}${l.quantity} ${l.strike}${l.type === "call" ? "C" : "P"}`;
  }).join(" / ");
}

function MiniCurve({ curve, spot }: { curve: CurvePoint[]; spot: number }) {
  const id = useId();
  const W = 120, H = 64;
  if (curve.length < 2) return null;
  const xs = curve.map((c) => c.price), ys = curve.map((c) => c.pnl_expiry);
  const x0 = Math.min(...xs), x1 = Math.max(...xs);
  const y0 = Math.min(0, ...ys), y1 = Math.max(0, ...ys);
  const sx = (x: number) => ((x - x0) / (x1 - x0 || 1)) * W;
  const sy = (y: number) => H - 4 - ((y - y0) / (y1 - y0 || 1)) * (H - 8);
  const d = curve.map((c, i) => `${i ? "L" : "M"}${sx(c.price).toFixed(1)},${sy(c.pnl_expiry).toFixed(1)}`).join(" ");
  const zero = sy(0);
  return (
    <svg width={W} height={H} className="shrink-0" aria-hidden>
      <defs>
        <clipPath id={`${id}a`}><rect x={0} y={0} width={W} height={zero} /></clipPath>
        <clipPath id={`${id}b`}><rect x={0} y={zero} width={W} height={H - zero} /></clipPath>
      </defs>
      <line x1={0} x2={W} y1={zero} y2={zero} stroke="var(--color-line-strong)" />
      <line x1={sx(spot)} x2={sx(spot)} y1={0} y2={H} stroke="var(--color-fg-soft)" strokeOpacity={0.4} strokeDasharray="2 3" />
      <path d={d} fill="none" stroke="var(--color-bull)" strokeWidth={1.8} clipPath={`url(#${id}a)`} />
      <path d={d} fill="none" stroke="var(--color-bear)" strokeWidth={1.8} clipPath={`url(#${id}b)`} />
    </svg>
  );
}
