"use client";

import type { OverviewResponse } from "@/lib/types";
import { compactMoney, decPct, directionKo, directionTone, int, pct, price, regimeKo, regimeTone, signTone } from "@/lib/format";
import { Badge, cx, SourceBadge, Stat, Term } from "./ui";

export default function TickerHeader({ ov, emIndex, onEmIndex }: {
  ov: OverviewResponse; emIndex: number; onEmIndex: (i: number) => void;
}) {
  const v = ov.volatility;
  const g = ov.gex_levels;
  const em = v.expected_moves[Math.min(emIndex, v.expected_moves.length - 1)];

  return (
    <section className="rounded-xl border border-line bg-panel">
      <div className="flex flex-wrap items-end justify-between gap-4 px-5 pt-4">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-[22px] font-semibold tracking-tight">{ov.ticker}</h2>
            <span className="text-[13px] text-muted">{ov.quote.name}</span>
            <SourceBadge source={ov.source} />
          </div>
          <div className="mt-1 flex items-baseline gap-3">
            <span className="num text-[28px] font-semibold leading-none">{price(ov.quote.price)}</span>
            <span className={cx("num text-[14px] font-medium", signTone(ov.quote.change))}>
              {ov.quote.change > 0 ? "+" : ""}{ov.quote.change.toFixed(2)} ({pct(ov.quote.change_pct)})
            </span>
            <span className="text-[11px] text-muted">거래량 {int(ov.quote.volume)}</span>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <Badge tone={regimeTone[v.regime]}>{regimeKo[v.regime]}</Badge>
          <Badge tone={g.regime === "positive" ? "bg-bull/10 text-bull ring-bull/25" : "bg-bear/10 text-bear ring-bear/25"}
            title={g.regime_explained}>
            감마 {g.regime === "positive" ? "양(+)" : "음(−)"}
          </Badge>
          <Badge tone={directionTone[ov.news_sentiment.label]}>AI 뉴스 {directionKo[ov.news_sentiment.label]}</Badge>
          <Badge tone={directionTone[ov.put_call.sentiment]} title="풋/콜 거래량 비율 기준">
            옵션 수급 {directionKo[ov.put_call.sentiment]}
          </Badge>
        </div>
      </div>

      {ov.earnings.warning && (
        <div className="mx-5 mt-3 rounded-lg border border-warn/40 bg-warn/[0.08] px-3 py-2 text-[12px] leading-relaxed text-warn">
          {ov.earnings.warning_explained ?? `실적 발표 D-${ov.earnings.days_until}`}
          <span className="ml-1 text-fg-soft">({ov.earnings.date})</span>
        </div>
      )}

      <div className="grid grid-cols-2 gap-x-6 gap-y-4 px-5 py-4 md:grid-cols-4 xl:grid-cols-7">
        <Stat label="ATM IV" value={decPct(v.atm_iv)}
          tip="내재변동성(IV): 옵션 가격에 반영된 앞으로의 예상 변동성. 높을수록 옵션이 비쌉니다. (약 30일 만기 기준)"
          sub={v.explained ? undefined : "—"} />
        <Stat label="IV Rank" value={v.iv_rank != null ? v.iv_rank.toFixed(0) : "—"}
          tip="IV Rank: 현재 IV가 지난 1년 범위에서 어디쯤인지(0~100). 무료 데이터 한계로 실현변동성 기반 추정치입니다. 50 이상이면 매도 전략, 25 이하면 매수 전략이 유리한 편."
          sub={`백분위 ${v.iv_percentile != null ? v.iv_percentile.toFixed(0) : "—"}`} />
        <Stat label="HV30" value={decPct(v.hv30)}
          tip="역사적 변동성(HV): 지난 30거래일 동안 실제로 움직인 변동성(연율화)."
          sub={v.iv_hv_ratio != null ? `IV/HV ${v.iv_hv_ratio.toFixed(2)}배` : undefined} />
        <div className="min-w-0 xl:col-span-2">
          <div className="flex items-center gap-1.5 text-[11px] text-muted">
            <Term tip="예상 변동폭: 옵션 가격이 암시하는 만기 68% 범위입니다. ± 값은 범위 폭의 절반이며, 위아래가 똑같지 않을 수 있습니다.">
              예상 변동폭
            </Term>
            <div className="flex gap-0.5">
              {v.expected_moves.map((m, i) => (
                <button key={m.expiration} onClick={() => onEmIndex(i)}
                  className={cx("rounded px-1 text-[10px]", i === emIndex ? "bg-accent/20 text-accent" : "hover:text-fg-soft")}>
                  {m.dte}D
                </button>
              ))}
            </div>
          </div>
          {em ? (
            <>
              <div className="num mt-0.5 text-[15px] font-semibold">±{price(em.dollars)} <span className="text-[12px] text-muted">(±{em.percent.toFixed(1)}%)</span></div>
              <div className="num mt-0.5 text-[11px] text-muted">{price(em.lower)} ~ {price(em.upper)} · {em.expiration}</div>
            </>
          ) : <div className="mt-0.5 text-muted">—</div>}
        </div>
        <Stat label="풋/콜 비율" value={ov.put_call.pcr_volume?.toFixed(2) ?? "—"}
          tip="Put/Call Ratio(거래량): 1보다 크면 풋(하락 대비)이 더 많이 거래됨 → 방어적, 0.7 이하면 콜 우세 → 낙관적."
          sub={`미결제 ${ov.put_call.pcr_oi?.toFixed(2) ?? "—"}`} />
        <Stat label="순 GEX" value={compactMoney(g.net_gex)} tone={g.net_gex >= 0 ? "text-bull" : "text-bear"}
          tip={`딜러 감마 노출(1% 변동당 $). ${g.regime_explained}`} sub="1% 변동당" />
      </div>
    </section>
  );
}
