"use client";

import { useCallback, useState } from "react";
import { useOverview } from "@/lib/api";
import type { Leg } from "@/lib/types";
import AccessGate from "./AccessGate";
import CalibrationPanel from "./CalibrationPanel";
import CallPutPanel from "./CallPutPanel";
import NewsFeed from "./NewsFeed";
import Positions from "./Positions";
import PriceChart from "./PriceChart";
import ProbabilityPanel from "./ProbabilityPanel";
import SignalPanel from "./SignalPanel";
import Simulator, { type Preset } from "./Simulator";
import StrategyPanel from "./StrategyPanel";
import TickerHeader from "./TickerHeader";
import UnusualFeed from "./UnusualFeed";
import Watchlist from "./Watchlist";
import { ErrorBox, Skeleton, Tabs, useStoredValue } from "./ui";

type CenterTab = "strategies" | "probability" | "calibration" | "simulator" | "callput" | "positions";
const STORE_KEY = "oi.selectedTicker";
const NONE: number[] = [];

export default function Dashboard() {
  // The last ticker is remembered per browser (a convenience only); an explicit pick wins.
  const stored = useStoredValue(STORE_KEY);
  const [picked, setPicked] = useState<string | null>(null);
  const ticker = picked ?? stored ?? "SPY";
  const [tab, setTab] = useState<CenterTab>("strategies");
  const [preset, setPreset] = useState<{ id: number; value: Preset | null }>({ id: 0, value: null });
  const [pickedEm, setEmIndex] = useState<number | null>(null);

  const [breakevens, setBreakevens] = useState<number[]>([]);
  const onBreakevens = useCallback((b: number[]) => setBreakevens(b), []);

  const select = (t: string) => {
    setPicked(t);
    setBreakevens([]);
    setPreset((p) => ({ id: p.id + 1, value: null }));
    try { localStorage.setItem(STORE_KEY, t); } catch { /* ignore */ }
  };

  const openInSimulator = (name: string, legs: Leg[]) => {
    setPreset((p) => ({ id: p.id + 1, value: { name, legs } }));
    setTab("simulator");
  };

  const { data: ov, error, mutate } = useOverview(ticker);
  const moves = ov?.volatility.expected_moves ?? [];
  // default to the expiration closest to 30 days, the usual horizon for these strategies
  const default30 = moves.reduce((bi, m, i) => (Math.abs(m.dte - 30) < Math.abs(moves[bi].dte - 30) ? i : bi), 0);
  const emIndex = Math.min(pickedEm ?? default30, Math.max(0, moves.length - 1));
  const em = moves[emIndex];

  return (
    <div className="grid h-screen min-w-[1180px] grid-cols-[288px_minmax(0,1fr)_360px] gap-3 bg-bg p-3">
      <AccessGate />
      <Watchlist selected={ticker} onSelect={select} />

      <main className="scroll-thin min-h-0 space-y-3 overflow-y-auto pr-1">
        <SignalPanel ticker={ticker} />
        {error && <ErrorBox error={error} onRetry={() => mutate()} />}
        {!ov && !error && <Skeleton className="h-[170px]" />}
        {ov && ov.ticker === ticker && <TickerHeader ov={ov} emIndex={emIndex} onEmIndex={setEmIndex} />}

        <PriceChart ticker={ticker} expiration={ov?.ticker === ticker ? em?.expiration ?? null : null}
          breakevens={tab === "simulator" ? breakevens : NONE} />

        <div className="sticky top-0 z-10 -mx-1 flex items-center justify-between bg-bg/90 px-1 py-1 backdrop-blur">
          <Tabs<CenterTab> value={tab} onChange={setTab} tabs={[
            { id: "strategies", label: "전략 추천" },
            { id: "probability", label: "확률 분석" },
            { id: "simulator", label: "P&L 시뮬레이터" },
            { id: "callput", label: "콜·풋 동향" },
            { id: "positions", label: "내 모의 포지션" },
            { id: "calibration", label: "정확도 검증" },
          ]} />
          <span className="text-[11px] text-muted">교육·연구용 · 투자 권유 아님</span>
        </div>

        {tab === "strategies" && <StrategyPanel key={ticker} ticker={ticker} onOpen={openInSimulator} />}
        {tab === "simulator" && (
          ov ? <Simulator key={`${ticker}-${preset.id}`} ticker={ticker} spot={ov.quote.price} preset={preset.value}
              onBreakevens={onBreakevens} />
            : <Skeleton className="h-[500px]" />
        )}
        {tab === "probability" && (
          <ProbabilityPanel key={ticker} ticker={ticker} expiration={em?.expiration ?? null}
            expirations={moves} onExpiration={(d) => setEmIndex(moves.findIndex((m) => m.expiration === d))} />
        )}
        {tab === "calibration" && <CalibrationPanel />}
        {tab === "callput" && <CallPutPanel ticker={ticker} onSelect={select} />}
        {tab === "positions" && <Positions onSelect={select} />}
      </main>

      <aside className="flex min-h-0 flex-col gap-3">
        <NewsFeed ticker={ticker} />
        <UnusualFeed ticker={ticker} onSelect={select} />
      </aside>
    </div>
  );
}
