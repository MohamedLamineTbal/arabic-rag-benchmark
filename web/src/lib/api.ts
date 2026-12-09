/**
 * Typed client for the FastAPI backend (src/arag/api/schemas.py).
 *
 * The browser calls this app's own /api/* routes, which the Next.js server forwards to
 * ARAG_API_URL (see app/api/[...path]/route.ts). NEXT_PUBLIC_API_BASE overrides the
 * prefix when the backend is called directly instead.
 */

export type Lang = "ar" | "en" | "mixed";
export type RetrieverName = "bm25" | "dense" | "hybrid" | "rerank";

export interface Health {
  status: "ok";
  version: string;
  config: string;
}

export interface SystemInfo {
  name: string;
  retriever: RetrieverName;
  dense_model: string | null;
  available: boolean;
}

export interface ConfigInfo {
  name: string;
  served: boolean;
  valid: boolean;
  error: string | null;
  ingested: boolean;
  chunking: string | null;
  baseline: string | null;
  systems: SystemInfo[];
}

export interface Passage {
  passage_id: string;
  doc_id: string;
  title: string | null;
  lang: Lang;
  page_start: number;
  page_end: number;
  text: string;
  flags: string[];
}

export interface Hit {
  rank: number;
  score: number;
  passage: Passage;
}

export interface SearchRequest {
  query: string;
  config?: string | null;
  systems?: string[] | null;
  k?: number | null;
}

export interface SearchResponse {
  config: string;
  query: string;
  k: number;
  results: Record<string, Hit[]>;
}

export interface RunSummary {
  run_id: string;
  started_at: string | null;
  command: string | null;
  commit: string | null;
  dirty: boolean | null;
  n_questions: number | null;
  headline_metric: string | null;
  baseline: string | null;
  systems: string[];
}

/** One bootstrap interval as metrics.json writes it. */
export interface Interval {
  mean: number;
  low: number;
  high: number;
  n: number;
}

export interface DiffInterval extends Interval {
  ci_excludes_zero: boolean;
}

export interface SystemMetrics {
  overall: Record<string, Interval>;
  per_category: Record<string, Record<string, Interval>>;
  latency_ms: { mean: number; p95: number };
}

/** metrics.json; fields are optional because older runs wrote fewer of them. */
export interface RunMetrics {
  n_questions?: number;
  n_answerable?: number;
  category_counts?: Record<string, number>;
  baseline?: string;
  headline_metric?: string;
  confidence?: number;
  bootstrap_samples?: number;
  systems?: Record<string, SystemMetrics>;
  comparisons_vs_baseline?: Record<string, Record<string, DiffInterval>>;
  failures?: Record<string, unknown>;
  [key: string]: unknown;
}

export interface RunDetail {
  run_id: string;
  run: Record<string, unknown>;
  metrics: RunMetrics | null;
  summary_md: string;
  config_yaml: string | null;
  files: string[];
}

export interface QueryRows {
  run_id: string;
  columns: string[];
  rows: Record<string, string>[];
}

export interface FailureReport {
  run_id: string;
  counts: Record<string, unknown> | null;
  failures_md: string;
}

export type JobStatus = "running" | "succeeded" | "failed";

export interface EvaluationJob {
  job_id: string;
  config: string;
  name: string;
  status: JobStatus;
  started_at: string;
  finished_at: string | null;
  run_id: string | null;
  error: string | null;
}

/** An error the backend answered with; `detail` is its message. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly detail: string,
  ) {
    super(`${status}: ${detail}`);
    this.name = "ApiError";
  }
}

export function apiBase(): string {
  return (process.env.NEXT_PUBLIC_API_BASE ?? "/api").replace(/\/+$/, "");
}

/** Turn FastAPI's error body (a string or a list of validation errors) into one message. */
export function errorDetail(body: unknown, fallback: string): string {
  if (body && typeof body === "object" && "detail" in body) {
    const detail = (body as { detail: unknown }).detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) {
      return detail
        .map((d) => {
          const loc = Array.isArray(d?.loc) ? d.loc.join(".") : "";
          return loc ? `${loc}: ${d?.msg ?? ""}` : String(d?.msg ?? d);
        })
        .join("; ");
    }
  }
  return fallback;
}

type Fetch = typeof fetch;

export async function request<T>(
  path: string,
  init: RequestInit = {},
  fetcher: Fetch = fetch,
): Promise<T> {
  const response = await fetcher(`${apiBase()}${path}`, {
    ...init,
    headers: init.body && !(init.body instanceof FormData)
      ? { "Content-Type": "application/json", ...init.headers }
      : init.headers,
    cache: "no-store",
  });
  const text = await response.text();
  let body: unknown = null;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    body = text;
  }
  if (!response.ok) {
    throw new ApiError(response.status, errorDetail(body, text || response.statusText));
  }
  return body as T;
}

function query(params: Record<string, string | undefined>): string {
  const entries = Object.entries(params).filter((e): e is [string, string] => e[1] !== undefined);
  return entries.length ? `?${new URLSearchParams(entries).toString()}` : "";
}

const enc = encodeURIComponent;

export const api = {
  health: (f?: Fetch) => request<Health>("/health", {}, f),
  configs: (f?: Fetch) => request<ConfigInfo[]>("/configs", {}, f),
  search: (body: SearchRequest, f?: Fetch) =>
    request<SearchResponse>("/search", { method: "POST", body: JSON.stringify(body) }, f),
  runs: (f?: Fetch) => request<RunSummary[]>("/runs", {}, f),
  run: (id: string, f?: Fetch) => request<RunDetail>(`/runs/${enc(id)}`, {}, f),
  queries: (id: string, filter: { system?: string; category?: string } = {}, f?: Fetch) =>
    request<QueryRows>(`/runs/${enc(id)}/queries${query(filter)}`, {}, f),
  failures: (id: string, f?: Fetch) => request<FailureReport>(`/runs/${enc(id)}/failures`, {}, f),
  startEvaluation: (body: { config?: string | null; name: string }, f?: Fetch) =>
    request<EvaluationJob>("/evaluations", { method: "POST", body: JSON.stringify(body) }, f),
  evaluations: (f?: Fetch) => request<EvaluationJob[]>("/evaluations", {}, f),
  evaluation: (id: string, f?: Fetch) => request<EvaluationJob>(`/evaluations/${enc(id)}`, {}, f),
};
