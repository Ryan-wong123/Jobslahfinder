import { extent, linePath, niceTicks, quarterLabel, scaleLinear, type Series } from "@/lib/charts";

type Props = {
  title: string;
  series: Series[];
  yLabel: string;
  formatY?: (value: number) => string;
  height?: number;
};

/**
 * Accessible SVG line chart with no chart library. A missing value breaks the line (it is never drawn as zero), the legend is text, and
 * the parent shows the same numbers in a table, so nothing depends on colour alone.
 */
export function LineChart({ title, series, yLabel, formatY = (v) => String(v), height = 260 }: Props) {
  const box = extent(series);
  if (!box) return <p className="text-sm text-zinc-600">No data to chart.</p>;
  const width = 640;
  const pad = { left: 52, right: 12, top: 12, bottom: 30 };
  const yTicks = niceTicks(Math.min(0, box.y[0]), box.y[1]);
  const yDomain: [number, number] = [yTicks[0] ?? 0, yTicks[yTicks.length - 1] ?? box.y[1]];
  const x = scaleLinear(box.x, [pad.left, width - pad.right]);
  const y = scaleLinear(yDomain, [height - pad.bottom, pad.top]);
  const xTicks = niceTicks(box.x[0], box.x[1], 6).filter((t) => t >= box.x[0] - 1e-9 && t <= box.x[1] + 1e-9);
  return (
    <figure>
      <svg role="img" aria-label={title} viewBox={`0 0 ${width} ${height}`} className="h-auto w-full">
        <title>{title}</title>
        {yTicks.map((tick) => (
          <g key={`y${tick}`}>
            <line x1={pad.left} x2={width - pad.right} y1={y(tick)} y2={y(tick)} stroke="#e4e4e7" strokeWidth={1} />
            <text x={pad.left - 6} y={y(tick) + 4} textAnchor="end" fontSize={11} fill="#52525b">{formatY(tick)}</text>
          </g>
        ))}
        {xTicks.map((tick) => (
          <text key={`x${tick}`} x={x(tick)} y={height - 8} textAnchor="middle" fontSize={11} fill="#52525b">{quarterLabel(tick).slice(0, 4)}</text>
        ))}
        <text x={12} y={pad.top + 2} fontSize={11} fill="#52525b" transform={`rotate(-90 12 ${height / 2})`} textAnchor="middle">{yLabel}</text>
        {series.map((s) => (
          <path key={s.id} d={linePath(s.points, x, y)} fill="none" stroke={s.color} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
        ))}
      </svg>
      <figcaption className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-zinc-700">
        {series.map((s) => (
          <span key={s.id} className="inline-flex items-center gap-1.5">
            <span aria-hidden="true" className="inline-block h-0.5 w-5" style={{ backgroundColor: s.color }} />
            {s.label}
          </span>
        ))}
      </figcaption>
    </figure>
  );
}
