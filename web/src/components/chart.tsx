"use client";

import { useCallback, useState, type ReactNode } from "react";

/** Current pixel width of an element, for SVG charts drawn at real size. */
export function useWidth(): [(el: HTMLElement | null) => (() => void) | void, number] {
  const [width, setWidth] = useState(0);
  const ref = useCallback((el: HTMLElement | null) => {
    if (!el) return;
    const o = new ResizeObserver(([e]) => setWidth(Math.floor(e.contentRect.width)));
    o.observe(el);
    return () => o.disconnect();
  }, []);
  return [ref, width];
}

export const linePath = (pts: ([number, number] | null)[]) => {
  let pen = "M";
  return pts.map((p) => {
    if (!p) { pen = "M"; return ""; }
    const s = `${pen}${p[0].toFixed(1)},${p[1].toFixed(1)}`;
    pen = "L";
    return s;
  }).join("");
};

export function niceTicks(lo: number, hi: number, count: number): number[] {
  const raw = (hi - lo) / count;
  if (!(raw > 0)) return [lo];
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw)!;
  const out = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) out.push(Number(v.toFixed(6)));
  return out;
}

/** Tooltip box pinned to one side of the pointer inside a relative container. */
export function ChartTip({ x, width, top = 8, children }: { x: number; width: number; top?: number; children: ReactNode }) {
  const right = x > width / 2;
  return (
    <div className="pointer-events-none absolute z-20 rounded-lg border border-line-strong bg-panel-2 px-3 py-2 text-[12px] shadow-xl"
      style={{ top, ...(right ? { right: width - x + 12 } : { left: x + 12 }) }}>
      {children}
    </div>
  );
}

export function Key({ color, dashed, box, children }: { color: string; dashed?: boolean; box?: boolean; children: ReactNode }) {
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
      {box ? <span className="h-2.5 w-3 rounded-sm" style={{ background: color, opacity: 0.45 }} />
        : <span className="w-4 border-t-2" style={{ borderColor: color, borderStyle: dashed ? "dashed" : "solid" }} />}
      {children}
    </span>
  );
}
