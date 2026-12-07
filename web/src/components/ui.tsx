"use client";

import { useSyncExternalStore, type ReactNode } from "react";
import type { DataSource } from "@/lib/types";

export function cx(...c: (string | false | null | undefined)[]) {
  return c.filter(Boolean).join(" ");
}

// A shared 30-second clock. The server snapshot is 0, so nothing time-based is prerendered.
const clockListeners = new Set<() => void>();
let clockNow = 0;
let clockTimer: ReturnType<typeof setInterval> | undefined;

function subscribeClock(cb: () => void) {
  clockListeners.add(cb);
  if (!clockTimer) {
    clockTimer = setInterval(() => {
      clockNow = Date.now();
      clockListeners.forEach((l) => l());
    }, 30_000);
  }
  return () => {
    clockListeners.delete(cb);
    if (!clockListeners.size && clockTimer) {
      clearInterval(clockTimer);
      clockTimer = undefined;
    }
  };
}

/** Current time in ms (0 during server rendering). */
export function useNow(): number {
  return useSyncExternalStore(
    subscribeClock,
    () => (clockNow ||= Date.now()),
    () => 0,
  );
}

/** Read a localStorage value without hydration mismatches (null on the server or when storage is blocked). */
export function useStoredValue(key: string): string | null {
  return useSyncExternalStore(
    (cb) => {
      window.addEventListener("storage", cb);
      return () => window.removeEventListener("storage", cb);
    },
    () => {
      try {
        return localStorage.getItem(key);
      } catch {
        return null;
      }
    },
    () => null,
  );
}

export function Panel({ title, right, children, className, bodyClass }: {
  title?: ReactNode; right?: ReactNode; children: ReactNode; className?: string; bodyClass?: string;
}) {
  return (
    <section className={cx("rounded-xl border border-line bg-panel", className)}>
      {(title || right) && (
        <header className="flex items-center justify-between gap-3 border-b border-line px-4 py-2.5">
          <h2 className="text-[13px] font-semibold tracking-tight text-fg">{title}</h2>
          {right}
        </header>
      )}
      <div className={cx("p-4", bodyClass)}>{children}</div>
    </section>
  );
}

export function Badge({ children, tone = "bg-white/5 text-fg-soft ring-white/10", className, title }: {
  children: ReactNode; tone?: string; className?: string; title?: string;
}) {
  return (
    <span title={title} className={cx(
      "inline-flex items-center gap-1 whitespace-nowrap rounded-md px-1.5 py-0.5 text-[11px] font-medium ring-1 ring-inset",
      tone, className)}>
      {children}
    </span>
  );
}

const sourceMeta: Record<DataSource, { label: string; tone: string; tip: string }> = {
  live: { label: "실시간", tone: "bg-bull/10 text-bull ring-bull/25", tip: "방금 무료 소스에서 받은 데이터" },
  cache: { label: "캐시", tone: "bg-white/5 text-muted ring-white/10", tip: "15분 이내에 받은 데이터" },
  stale_cache: { label: "지연", tone: "bg-warn/10 text-warn ring-warn/25", tip: "소스 응답 실패로 이전 데이터를 표시 중" },
  mock: { label: "샘플", tone: "bg-bear/10 text-bear ring-bear/25", tip: "오프라인 샘플 데이터 (실제 시세 아님)" },
  derived: { label: "계산", tone: "bg-white/5 text-muted ring-white/10", tip: "백엔드 계산값" },
};

export function SourceBadge({ source }: { source: DataSource }) {
  const m = sourceMeta[source] ?? sourceMeta.cache;
  return <Badge tone={m.tone} title={m.tip}>{m.label}</Badge>;
}

/** A professional term with its plain-Korean meaning shown on hover/focus. */
export function Term({ children, tip }: { children: ReactNode; tip: string }) {
  return (
    <span className="group relative inline-flex cursor-help items-center" tabIndex={0}>
      <span className="border-b border-dotted border-muted/60">{children}</span>
      <span role="tooltip" className="pointer-events-none absolute bottom-full left-1/2 z-30 mb-2 hidden w-64 -translate-x-1/2 rounded-lg border border-line-strong bg-panel-2 px-3 py-2 text-left text-[12px] font-normal leading-relaxed text-fg-soft shadow-xl group-hover:block group-focus:block">
        {tip}
      </span>
    </span>
  );
}

export function Stat({ label, value, sub, tone, tip }: {
  label: string; value: ReactNode; sub?: ReactNode; tone?: string; tip?: string;
}) {
  return (
    <div className="min-w-0">
      <div className="text-[11px] text-muted">{tip ? <Term tip={tip}>{label}</Term> : label}</div>
      <div className={cx("num mt-0.5 text-[15px] font-semibold", tone ?? "text-fg")}>{value}</div>
      {sub && <div className="mt-0.5 text-[11px] text-muted">{sub}</div>}
    </div>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cx("animate-pulse rounded-md bg-white/[0.04]", className)} />;
}

export function ErrorBox({ error, onRetry }: { error: Error; onRetry?: () => void }) {
  return (
    <div className="rounded-lg border border-bear/30 bg-bear/5 px-3 py-2.5 text-[12px] text-bear-soft">
      <div>{error.message}</div>
      {onRetry && (
        <button onClick={onRetry} className="mt-1.5 text-[12px] font-medium text-fg underline underline-offset-2">
          다시 시도
        </button>
      )}
    </div>
  );
}

/** Semicircle gauge for 0..1 values such as probability of profit. */
export function Gauge({ value, label, size = 88 }: { value: number; label: string; size?: number }) {
  const v = Math.max(0, Math.min(1, value));
  const r = size / 2 - 7;
  const cxp = size / 2;
  const cyp = size / 2;
  const arc = (from: number, to: number) => {
    const a0 = Math.PI * (1 - from);
    const a1 = Math.PI * (1 - to);
    const x0 = cxp + r * Math.cos(a0), y0 = cyp - r * Math.sin(a0);
    const x1 = cxp + r * Math.cos(a1), y1 = cyp - r * Math.sin(a1);
    return `M ${x0} ${y0} A ${r} ${r} 0 0 1 ${x1} ${y1}`;
  };
  const color = v >= 0.6 ? "var(--color-bull)" : v >= 0.4 ? "var(--color-warn)" : "var(--color-bear)";
  return (
    <div className="flex flex-col items-center" style={{ width: size }}>
      <svg width={size} height={size / 2 + 6} viewBox={`0 0 ${size} ${size / 2 + 6}`} aria-label={`${label} ${Math.round(v * 100)}%`}>
        <path d={arc(0, 1)} stroke="var(--color-line-strong)" strokeWidth={7} fill="none" strokeLinecap="round" />
        {v > 0.005 && <path d={arc(0, v)} stroke={color} strokeWidth={7} fill="none" strokeLinecap="round" />}
      </svg>
      <div className="num -mt-5 text-[15px] font-semibold" style={{ color }}>{Math.round(v * 100)}%</div>
      <div className="mt-0.5 text-[11px] text-muted">{label}</div>
    </div>
  );
}

/** Small horizontal meter (0..100). */
export function Meter({ value, tone = "bg-accent" }: { value: number; tone?: string }) {
  return (
    <div className="h-1.5 w-full overflow-hidden rounded-full bg-white/[0.06]">
      <div className={cx("h-full rounded-full", tone)} style={{ width: `${Math.max(2, Math.min(100, value))}%` }} />
    </div>
  );
}

export function Tabs<T extends string>({ tabs, value, onChange }: {
  tabs: { id: T; label: ReactNode }[]; value: T; onChange: (v: T) => void;
}) {
  return (
    <div role="tablist" className="inline-flex rounded-lg border border-line bg-panel p-0.5">
      {tabs.map((t) => (
        <button key={t.id} role="tab" aria-selected={value === t.id} onClick={() => onChange(t.id)}
          className={cx("rounded-md px-3 py-1.5 text-[12px] font-medium transition-colors",
            value === t.id ? "bg-panel-2 text-fg shadow-sm ring-1 ring-line-strong" : "text-muted hover:text-fg-soft")}>
          {t.label}
        </button>
      ))}
    </div>
  );
}

export function DashboardSkeleton() {
  return (
    <div className="grid h-screen grid-cols-[288px_minmax(0,1fr)_360px] gap-3 bg-bg p-3">
      <Skeleton className="h-full" />
      <div className="flex flex-col gap-3">
        <Skeleton className="h-28" />
        <Skeleton className="h-[380px]" />
        <Skeleton className="flex-1" />
      </div>
      <Skeleton className="h-full" />
    </div>
  );
}
