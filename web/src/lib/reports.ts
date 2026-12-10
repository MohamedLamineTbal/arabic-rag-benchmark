/** Reports: comparison rows, failures grouped by cause, and exports. Nothing is dropped. */

import { CATEGORIES, type Interval, type RunMetrics } from "./api";

export interface Difference {
  mean: number;
  low: number;
  high: number;
  n: number;
  ci_excludes_zero: boolean;
}

export interface RunComparison {
  a: string;
  system_a: string;
  b: string;
  system_b: string;
  metric: string;
  seed: number;
  samples: number;
  confidence: number;
  paired: boolean;
  reason: string | null;
  only_a: string[];
  only_b: string[];
  overall: Difference | null;
  per_category: Record<string, Difference>;
}

export interface FailurePassage {
  rank?: number;
  passage_id: string;
  doc_id: string;
  lang: string;
  page_start: number;
  page_end: number;
  flags: string[];
  excerpt: string;
}

export interface FailureRecord {
  system: string;
  qid: string;
  category: string;
  question: string;
  confirmed_cause: string;
  confirmed_note: string;
  suggested_cause: string;
  hints: Record<string, string>;
  expected: FailurePassage[];
  retrieved: FailurePassage[];
}

export interface ComparisonRow {
  group: string; // "overall" or a category
  a: Interval | undefined;
  b: Interval | undefined;
  diff: Difference | undefined;
}

/** One row for overall and one per category present in either run, in the fixed category order. */
export function comparisonRows(
  a: RunMetrics,
  systemA: string,
  b: RunMetrics,
  systemB: string,
  metric: string,
  cmp: RunComparison | null,
): ComparisonRow[] {
  const sa = a.systems?.[systemA];
  const sb = b.systems?.[systemB];
  const present = new Set([...Object.keys(sa?.per_category ?? {}), ...Object.keys(sb?.per_category ?? {})]);
  const extra = [...present].filter((c) => !(CATEGORIES as readonly string[]).includes(c)).sort();
  const cats = [...CATEGORIES.filter((c) => present.has(c)), ...extra];
  return [
    { group: "overall", a: sa?.overall[metric], b: sb?.overall[metric], diff: cmp?.overall ?? undefined },
    ...cats.map((c) => ({
      group: c,
      a: sa?.per_category[c]?.[metric],
      b: sb?.per_category[c]?.[metric],
      diff: cmp?.per_category[c],
    })),
  ];
}

/** "better", "worse" or "no difference shown": only when the whole interval excludes zero. */
export function verdict(diff: Difference | undefined): string {
  if (!diff) return "not computed";
  if (!diff.ci_excludes_zero) return "no difference shown";
  return diff.low > 0 ? "B better" : "B worse";
}

export type CauseMode = "confirmed" | "suggested";

/** Failures grouped by cause, every failure kept, groups ordered largest first. */
export function failuresByCause(records: FailureRecord[], mode: CauseMode): [string, FailureRecord[]][] {
  const groups = new Map<string, FailureRecord[]>();
  for (const r of records) {
    const cause = mode === "confirmed" ? r.confirmed_cause : r.suggested_cause;
    groups.set(cause, [...(groups.get(cause) ?? []), r]);
  }
  return [...groups.entries()].sort((x, y) => y[1].length - x[1].length || x[0].localeCompare(y[0]));
}

export function csvCell(value: unknown): string {
  const text = value === null || value === undefined ? "" : String(value);
  return /[",\n\r]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

export function toCsv(header: string[], rows: unknown[][]): string {
  return [header, ...rows].map((r) => r.map(csvCell).join(",")).join("\n") + "\n";
}

function mdCell(value: unknown): string {
  return String(value ?? "").replace(/\|/g, "\\|").replace(/\n/g, " ");
}

function mdTable(header: string[], rows: unknown[][]): string[] {
  return [`| ${header.join(" | ")} |`, `|${header.map(() => "---").join("|")}|`, ...rows.map((r) => `| ${r.map(mdCell).join(" | ")} |`)];
}

const iv = (i: Interval | Difference | undefined, d = 4) =>
  i ? `${i.mean.toFixed(d)} [${i.low.toFixed(d)}, ${i.high.toFixed(d)}]` : "–";

const COMPARISON_HEADER = [
  "group", "n_a", "a_mean", "a_low", "a_high", "n_b", "b_mean", "b_low", "b_high",
  "n_pairs", "diff_mean", "diff_low", "diff_high", "ci_excludes_zero", "verdict",
];

/** Full-precision CSV of a comparison (numbers as the API sent them, not rounded). */
export function comparisonCsv(rows: ComparisonRow[]): string {
  return toCsv(
    COMPARISON_HEADER,
    rows.map((r) => [
      r.group, r.a?.n, r.a?.mean, r.a?.low, r.a?.high, r.b?.n, r.b?.mean, r.b?.low, r.b?.high,
      r.diff?.n, r.diff?.mean, r.diff?.low, r.diff?.high, r.diff?.ci_excludes_zero, verdict(r.diff),
    ]),
  );
}

export function comparisonMarkdown(rows: ComparisonRow[], cmp: RunComparison | null, labelA: string, labelB: string, metric: string): string {
  const lines = [
    `# ${metric}: ${labelB} vs ${labelA}`,
    "",
    `A = ${labelA}, B = ${labelB}. Values are means with their confidence intervals; the difference is B minus A,` +
      " a paired bootstrap over questions. B is called better or worse only when the whole interval of the difference" +
      " is above or below zero.",
    "",
  ];
  if (cmp) {
    lines.push(`Seed ${cmp.seed}, ${cmp.samples} resamples, ${Math.round(cmp.confidence * 100)}% intervals (from run ${cmp.a}).`, "");
    if (!cmp.paired) lines.push(`**No paired difference:** ${cmp.reason}`, "");
  }
  lines.push(
    ...mdTable(
      ["group", "n", "A", "B", "B − A", "verdict"],
      rows.map((r) => [r.group, r.a?.n ?? "–", iv(r.a), iv(r.b), iv(r.diff), verdict(r.diff)]),
    ),
  );
  return lines.join("\n") + "\n";
}

const FAILURE_HEADER = [
  "system", "qid", "category", "question", "confirmed_cause", "confirmed_note", "suggested_cause",
  "hints", "expected", "expected_flags", "retrieved",
];

export function failuresCsv(records: FailureRecord[]): string {
  return toCsv(
    FAILURE_HEADER,
    records.map((r) => [
      r.system, r.qid, r.category, r.question, r.confirmed_cause, r.confirmed_note, r.suggested_cause,
      Object.entries(r.hints).map(([k, v]) => `${k}: ${v}`).join("; "),
      r.expected.map((p) => p.passage_id).join(" "),
      [...new Set(r.expected.flatMap((p) => p.flags))].join(" "),
      r.retrieved.map((p) => p.passage_id).join(" "),
    ]),
  );
}

export function failuresMarkdown(records: FailureRecord[], mode: CauseMode, runId: string): string {
  const lines = [`# Failures of ${runId} by ${mode} cause`, "", `${records.length} failures; none left out.`, ""];
  for (const [cause, group] of failuresByCause(records, mode)) {
    lines.push(`## ${cause} (${group.length})`, "");
    for (const r of group) {
      lines.push(`### ${r.system} · ${r.qid} · ${r.category}`, "", `**Question:** ${r.question}`, "");
      lines.push(`Confirmed: ${r.confirmed_cause}${r.confirmed_note ? ` (${r.confirmed_note})` : ""}. Suggested: ${r.suggested_cause}.`, "");
      for (const [k, v] of Object.entries(r.hints)) lines.push(`- ${k}: ${v}`);
      lines.push("", "Expected:", ...r.expected.map((p) => `- \`${p.passage_id}\` (${p.lang}, p.${p.page_start}${p.flags.length ? ", " + p.flags.join(" ") : ""}): ${mdCell(p.excerpt)}`));
      lines.push("", "Retrieved instead:", ...r.retrieved.map((p) => `${p.rank ?? ""}. \`${p.passage_id}\` (${p.lang}): ${mdCell(p.excerpt)}`), "");
    }
  }
  return lines.join("\n").trimEnd() + "\n";
}

/** How many answerable questions have their answer in each language (from per_query.csv). */
export function answerLanguages(rows: Record<string, string>[]): Record<string, number> {
  const seen = new Map<string, string>();
  for (const r of rows) if (r.relevant && !seen.has(r.qid ?? "")) seen.set(r.qid ?? "", r.relevant_langs || "unknown");
  const counts: Record<string, number> = {};
  for (const lang of seen.values()) counts[lang] = (counts[lang] ?? 0) + 1;
  return counts;
}
