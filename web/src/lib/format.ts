/** Number formatting for metrics: always the interval, never a bare mean. */

import type { Interval } from "./api";

export function fmt(value: number | null | undefined, digits = 3): string {
  return value === null || value === undefined || Number.isNaN(value) ? "–" : value.toFixed(digits);
}

/** "0.512 [0.401, 0.623]": mean with its confidence interval. */
export function fmtInterval(i: Interval | undefined, digits = 3): string {
  if (!i) return "–";
  return `${fmt(i.mean, digits)} [${fmt(i.low, digits)}, ${fmt(i.high, digits)}]`;
}

/** Seconds between two ISO times (or until now), as "1m 05s". */
export function elapsed(start: string, end: string | null | undefined, now: Date = new Date()): string {
  const ms = (end ? new Date(end) : now).getTime() - new Date(start).getTime();
  const s = Math.max(0, Math.round(ms / 1000));
  const m = Math.floor(s / 60);
  return m > 0 ? `${m}m ${String(s % 60).padStart(2, "0")}s` : `${s}s`;
}
