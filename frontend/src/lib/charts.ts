/**
 * Small, dependency-free chart geometry so the public insights charts need no chart library (constitution VI) and can be unit
 * tested with plain node. Colours are chosen to stay distinguishable for the common kinds of colour blindness, and every chart is
 * paired with a data table in the component, so nothing is conveyed by colour alone.
 */
export type Point = { x: number; y: number | null };
export type Series = { id: string; label: string; color: string; points: Point[] };

export const PALETTE = ["#0f766e", "#c2410c", "#4338ca", "#a16207", "#be185d", "#1d4ed8", "#4d7c0f"];

export function niceTicks(min: number, max: number, target = 5): number[] {
  if (!Number.isFinite(min) || !Number.isFinite(max)) return [];
  if (min === max) return [min];
  const rough = (max - min) / Math.max(1, target);
  const magnitude = Math.pow(10, Math.floor(Math.log10(rough)));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * magnitude).find((s) => s >= rough) ?? 10 * magnitude;
  const start = Math.floor(min / step) * step;
  const ticks: number[] = [];
  // Walk by whole steps from the start and stop at the first tick at or above the maximum, so the last tick always covers the data.
  for (let i = 0; i < 1000; i += 1) {
    const value = start + i * step;
    ticks.push(Number(value.toFixed(10)));
    if (value >= max - step * 1e-9) break;
  }
  return ticks;
}

export function scaleLinear(domain: [number, number], range: [number, number]): (value: number) => number {
  const [d0, d1] = domain;
  const [r0, r1] = range;
  if (d0 === d1) return () => (r0 + r1) / 2;
  return (value) => r0 + ((value - d0) / (d1 - d0)) * (r1 - r0);
}

/** SVG path for one series. A missing value (null, for example a figure the publisher suppressed) breaks the line rather than being drawn as zero. */
export function linePath(points: Point[], x: (v: number) => number, y: (v: number) => number): string {
  let path = "";
  let drawing = false;
  for (const point of points) {
    if (point.y === null || !Number.isFinite(point.y)) {
      drawing = false;
      continue;
    }
    path += `${drawing ? "L" : "M"}${x(point.x).toFixed(1)},${y(point.y).toFixed(1)}`;
    drawing = true;
  }
  return path;
}

export function extent(series: Series[]): { x: [number, number]; y: [number, number] } | null {
  const xs: number[] = [];
  const ys: number[] = [];
  for (const s of series) {
    for (const p of s.points) {
      xs.push(p.x);
      if (p.y !== null && Number.isFinite(p.y)) ys.push(p.y);
    }
  }
  if (xs.length === 0 || ys.length === 0) return null;
  return { x: [Math.min(...xs), Math.max(...xs)], y: [Math.min(...ys), Math.max(...ys)] };
}

/** "2026-Q2" to a number that sorts and spaces quarters evenly (year + quarter / 4); null for anything else. */
export function quarterValue(quarter: string): number | null {
  const match = /^(\d{4})-Q([1-4])$/.exec(quarter);
  return match ? Number(match[1]) + (Number(match[2]) - 1) / 4 : null;
}

export function quarterLabel(value: number): string {
  const year = Math.floor(value + 1e-9);
  const quarter = Math.round((value - year) * 4) + 1;
  return `${year}-Q${quarter}`;
}
