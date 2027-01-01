/** Formatting for metrics (always the interval, never a bare mean) and times. */

import type { Interval } from "./api";

export function fmt(value: number | null | undefined, digits = 3): string {
  return value === null || value === undefined || Number.isNaN(value) ? "–" : value.toFixed(digits);
}

/** "0.512 [0.401, 0.623]": mean with its confidence interval. */
export function fmtInterval(i: Interval | null | undefined, digits = 3): string {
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

/** "2026-12-11 19:41 UTC", in the zone the time was recorded in, so it matches the run id. */
export function fmtTime(iso: string | null | undefined): string {
  if (!iso) return "–";
  const m = /^(\d{4}-\d\d-\d\d)T(\d\d:\d\d)[\d:.]*(Z|[+-]\d\d:\d\d)?$/.exec(iso);
  if (!m) return iso;
  const [, day, time, zone] = m;
  if (!zone) return `${day} ${time}`;
  return `${day} ${time} UTC${zone === "Z" || zone === "+00:00" ? "" : zone}`;
}
