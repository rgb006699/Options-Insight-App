import type { Direction, IvImpact, IvRegime } from "./types";

const usd2 = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", minimumFractionDigits: 2, maximumFractionDigits: 2 });
const usd0 = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 });

export const price = (v: number | null | undefined) => (v == null ? "—" : usd2.format(v));

/** Whole-dollar amount with explicit sign: +$1,234 / -$560 */
export const money = (v: number | null | undefined, opts: { sign?: boolean } = {}) => {
  if (v == null) return "—";
  const s = usd0.format(Math.abs(v));
  if (!opts.sign) return v < 0 ? `-${s}` : s;
  return v > 0 ? `+${s}` : v < 0 ? `-${s}` : s;
};

export const compactMoney = (v: number) => {
  const a = Math.abs(v);
  const sign = v < 0 ? "-" : "";
  if (a >= 1e9) return `${sign}$${(a / 1e9).toFixed(1)}B`;
  if (a >= 1e6) return `${sign}$${(a / 1e6).toFixed(1)}M`;
  if (a >= 1e3) return `${sign}$${(a / 1e3).toFixed(0)}K`;
  return `${sign}$${a.toFixed(0)}`;
};

export const pct = (v: number | null | undefined, digits = 2, sign = true) =>
  v == null ? "—" : `${sign && v > 0 ? "+" : ""}${v.toFixed(digits)}%`;

/** Decimal (0.4802) to "48.0%" */
export const decPct = (v: number | null | undefined, digits = 1) => (v == null ? "—" : `${(v * 100).toFixed(digits)}%`);

export const int = (v: number) => v.toLocaleString("en-US");

export const signTone = (v: number | null | undefined) =>
  v == null || v === 0 ? "text-muted" : v > 0 ? "text-bull" : "text-bear";

export const directionTone: Record<Direction, string> = {
  bullish: "bg-bull/15 text-bull ring-bull/30",
  bearish: "bg-bear/15 text-bear ring-bear/30",
  neutral: "bg-warn/15 text-warn ring-warn/30",
};
export const sideKo: Record<Direction, string> = { bullish: "콜 우세", bearish: "풋 우세", neutral: "비슷함" };
export const directionKo: Record<Direction, string> = { bullish: "강세", bearish: "약세", neutral: "중립" };

export const ivImpactKo: Record<IvImpact, string> = { expand: "IV↑ 확대", contract: "IV↓ 축소", neutral: "IV 영향 적음" };
export const ivImpactTone: Record<IvImpact, string> = {
  expand: "bg-warn/15 text-warn ring-warn/30",
  contract: "bg-sky-400/10 text-sky-300 ring-sky-400/25",
  neutral: "bg-white/5 text-muted ring-white/10",
};

export const regimeKo: Record<IvRegime, string> = { high: "고IV", normal: "보통IV", low: "저IV" };
export const regimeTone: Record<IvRegime, string> = {
  high: "bg-warn/15 text-warn ring-warn/30",
  normal: "bg-white/5 text-fg-soft ring-white/10",
  low: "bg-sky-400/10 text-sky-300 ring-sky-400/25",
};

export function relativeTime(iso: string, now: number): string {
  const diff = Math.max(0, now - new Date(iso).getTime());
  const m = Math.floor(diff / 60000);
  if (m < 1) return "방금";
  if (m < 60) return `${m}분 전`;
  const h = Math.floor(m / 60);
  if (h < 24) return `${h}시간 전`;
  return `${Math.floor(h / 24)}일 전`;
}

export const shortDate = (iso: string) => {
  const [, m, d] = iso.slice(0, 10).split("-");
  return `${Number(m)}/${Number(d)}`;
};
