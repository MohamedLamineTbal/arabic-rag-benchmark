import { useEffect, useRef, useState } from "react";
import type { Interval } from "@/lib/api";
import { fmtInterval } from "@/lib/format";
import type { Difference } from "@/lib/reports";

const ROW = 28;
const LEFT = 130;
const RIGHT = 16;
const TOP = 22;
const MAX_WIDTH = 640;

/** The width to draw at: the space there is, so a small screen does not shrink the text. */
function useDrawingWidth() {
  const ref = useRef<HTMLElement>(null);
  const [width, setWidth] = useState(MAX_WIDTH);
  useEffect(() => {
    if (!ref.current) return;
    const observer = new ResizeObserver(([entry]) => {
      // 0 means the chart is hidden for now
      if (entry?.contentRect.width) setWidth(Math.min(MAX_WIDTH, Math.round(entry.contentRect.width)));
    });
    observer.observe(ref.current);
    return () => observer.disconnect();
  }, []);
  return { ref, width };
}

function scale(lo: number, hi: number, width: number) {
  const span = hi - lo || 1;
  return (v: number) => LEFT + ((v - lo) / span) * (width - LEFT - RIGHT);
}

function ticks(lo: number, hi: number): number[] {
  return [0, 0.25, 0.5, 0.75, 1].map((t) => lo + t * (hi - lo));
}

function finite(i: Interval | Difference | undefined): i is Interval {
  return !!i && Number.isFinite(i.mean) && Number.isFinite(i.low) && Number.isFinite(i.high);
}

function Axis({ lo, hi, height, x }: { lo: number; hi: number; height: number; x: (v: number) => number }) {
  return (
    <g>
      {ticks(lo, hi).map((t) => (
        <g key={t}>
          <line className="grid" x1={x(t)} x2={x(t)} y1={TOP - 6} y2={height - 4} />
          <text x={x(t)} y={12} textAnchor="middle">
            {t.toFixed(2)}
          </text>
        </g>
      ))}
    </g>
  );
}

export interface IntervalRow {
  group: string;
  a: Interval | undefined;
  b: Interval | undefined;
}

/** Each group's mean and interval for two series, side by side on one shared axis. */
export function IntervalChart({ rows, labelA, labelB }: { rows: IntervalRow[]; labelA: string; labelB: string }) {
  const { ref, width } = useDrawingWidth();
  const values = rows.flatMap((r) => [r.a, r.b]).filter(finite);
  const lo = Math.min(0, ...values.map((v) => v.low));
  const hi = Math.max(1, ...values.map((v) => v.high));
  const x = scale(lo, hi, width);
  const height = TOP + rows.length * ROW + 6;
  return (
    <figure ref={ref} style={{ margin: 0 }}>
      <div className="legend" aria-hidden="true">
        <span>
          <span className="swatch" style={{ background: "var(--chart-a)" }} />A: {labelA}
        </span>
        <span>
          <span className="swatch" style={{ background: "var(--chart-b)" }} />B: {labelB}
        </span>
      </div>
      <svg className="chart" viewBox={`0 0 ${width} ${height}`} role="img" aria-label={`Means with intervals per group, A ${labelA}, B ${labelB}`}>
        <Axis lo={lo} hi={hi} height={height} x={x} />
        {rows.map((r, idx) => {
          const y = TOP + idx * ROW + ROW / 2;
          return (
            <g key={r.group}>
              <rect className="hit-area" x={0} y={y - ROW / 2} width={width} height={ROW}>
                <title>{`${r.group}\nA ${labelA}: ${fmtInterval(r.a)} (n=${r.a?.n ?? 0})\nB ${labelB}: ${fmtInterval(r.b)} (n=${r.b?.n ?? 0})`}</title>
              </rect>
              <text x={LEFT - 8} y={y + 4} textAnchor="end">
                {r.group}
              </text>
              {(
                [
                  ["a", r.a, -5],
                  ["b", r.b, 5],
                ] as const
              ).map(([key, value, dy]) => {
                const v: Interval | undefined = finite(value) ? value : undefined;
                return v ? (
                  <g key={key} className={`series-${key}`} pointerEvents="none">
                    <line className="ci" x1={x(v.low)} x2={x(v.high)} y1={y + dy} y2={y + dy} />
                    <circle cx={x(v.mean)} cy={y + dy} r={4} />
                  </g>
                ) : (
                  <text key={key} x={x(lo) + 4} y={y + dy + 4} pointerEvents="none">
                    {key.toUpperCase()}: no value
                  </text>
                );
              })}
            </g>
          );
        })}
      </svg>
    </figure>
  );
}

/** B minus A per group with its interval; a filled dot means the interval excludes zero. */
export function DifferenceChart({ rows }: { rows: { group: string; diff: Difference | undefined }[] }) {
  const { ref, width } = useDrawingWidth();
  const values = rows.map((r) => r.diff).filter((d): d is Difference => finite(d));
  const reach = Math.max(0.1, ...values.flatMap((v) => [Math.abs(v.low), Math.abs(v.high)]));
  const x = scale(-reach, reach, width);
  const height = TOP + rows.length * ROW + 6;
  return (
    <figure ref={ref} style={{ margin: 0 }}>
      <div className="legend" aria-hidden="true">
        <span>B − A with its interval. Filled: the interval excludes 0. Open: no difference shown.</span>
      </div>
      <svg className="chart" viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Paired difference B minus A per group">
        <Axis lo={-reach} hi={reach} height={height} x={x} />
        <line className="zero" x1={x(0)} x2={x(0)} y1={TOP - 6} y2={height - 4} />
        {rows.map((r, idx) => {
          const y = TOP + idx * ROW + ROW / 2;
          const d = r.diff;
          return (
            <g key={r.group}>
              <rect className="hit-area" x={0} y={y - ROW / 2} width={width} height={ROW}>
                <title>{`${r.group}: ${d ? `${fmtInterval(d)} over ${d.n} paired questions` : "not computed"}`}</title>
              </rect>
              <text x={LEFT - 8} y={y + 4} textAnchor="end">
                {r.group}
              </text>
              {finite(d) && d ? (
                <g className="series-b" pointerEvents="none">
                  <line className="ci" x1={x(d.low)} x2={x(d.high)} y1={y} y2={y} />
                  <circle cx={x(d.mean)} cy={y} r={4.5} className={d.ci_excludes_zero ? undefined : "open"} />
                </g>
              ) : (
                <text x={x(-reach) + 4} y={y + 4} pointerEvents="none">
                  not computed
                </text>
              )}
            </g>
          );
        })}
      </svg>
    </figure>
  );
}
