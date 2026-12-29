/** Technical indicators over daily closes. Values are null until enough bars exist. */
export type Series = (number | null)[];

export function sma(v: number[], n: number): Series {
  let sum = 0;
  return v.map((x, i) => {
    sum += x - (i >= n ? v[i - n] : 0);
    return i >= n - 1 ? sum / n : null;
  });
}

/** Exponential average seeded with a simple average; leading nulls are skipped. */
export function ema(v: Series, n: number): Series {
  const out: Series = v.map(() => null);
  const start = v.findIndex((x) => x != null);
  if (start < 0 || v.length - start < n) return out;
  let e = (v.slice(start, start + n) as number[]).reduce((a, b) => a + b, 0) / n;
  out[start + n - 1] = e;
  for (let i = start + n; i < v.length; i++) out[i] = e += (2 / (n + 1)) * ((v[i] as number) - e);
  return out;
}

/** Wilder's RSI, 0..100. */
export function rsi(v: number[], n = 14): Series {
  const out: Series = v.map(() => null);
  let up = 0, down = 0;
  for (let i = 1; i < v.length; i++) {
    const d = v[i] - v[i - 1], g = Math.max(d, 0), l = Math.max(-d, 0);
    if (i <= n) { up += g / n; down += l / n; }
    else { up = (up * (n - 1) + g) / n; down = (down * (n - 1) + l) / n; }
    if (i >= n) out[i] = up + down === 0 ? 50 : (100 * up) / (up + down);
  }
  return out;
}

export function macd(v: number[]): { line: Series; signal: Series; hist: Series } {
  const fast = ema(v, 12), slow = ema(v, 26);
  const line = v.map((_, i) => (fast[i] != null && slow[i] != null ? fast[i]! - slow[i]! : null));
  const signal = ema(line, 9);
  return { line, signal, hist: line.map((x, i) => (x != null && signal[i] != null ? x - signal[i]! : null)) };
}
