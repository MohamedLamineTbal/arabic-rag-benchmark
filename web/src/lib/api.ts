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

export interface Chunking {
  strategy: "sentences" | "articles";
  target_words: number;
  overlap_words: number;
  max_sentence_words: number;
  min_article_words: number;
}

export type NormalizationOverride = Partial<
  Record<"alef" | "ta_marbuta" | "alef_maqsura" | "diacritics" | "tatweel" | "digits", boolean | null>
>;

export interface SystemConfig {
  name: string;
  retriever: RetrieverName;
  normalization?: NormalizationOverride;
  dense_model?: string | null;
}

export interface DenseModelInfo {
  key: string;
  model: string;
  revision: string;
}

export interface RerankInfo {
  model: string;
  revision: string;
  first_stage: "bm25" | "dense" | "hybrid";
  candidates: number;
}

export interface ConfigDetail {
  name: string;
  yaml: string;
  chunking: Chunking;
  labels: { chunking: string; settings: Chunking; min_overlap: number | null };
  systems: SystemConfig[];
  baseline: string;
  dense_models: DenseModelInfo[];
  rerank: RerankInfo | null;
  top_k: number;
  ks: number[];
  headline_metric: string;
}

export interface ConfigDraft {
  name: string;
  base?: string | null;
  description?: string;
  chunking?: Chunking | null;
  systems?: SystemConfig[] | null;
  baseline?: string | null;
  rerank_first_stage?: "bm25" | "dense" | "hybrid" | null;
  rerank_candidates?: number | null;
  labels_min_overlap?: number | null;
}

export interface SavedConfig {
  name: string;
  base: string;
  info: ConfigInfo;
}

export type JobStatus = "running" | "succeeded" | "failed";
export type JobStage = "ingesting" | "evaluating" | "finished";

export interface EvaluationJob {
  job_id: string;
  config: string;
  name: string;
  status: JobStatus;
  stage?: JobStage;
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
  config: (name: string, f?: Fetch) => request<ConfigDetail>(`/configs/${enc(name)}`, {}, f),
  saveConfig: (draft: ConfigDraft, f?: Fetch) =>
    request<SavedConfig>("/configs", { method: "POST", body: JSON.stringify(draft) }, f),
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
