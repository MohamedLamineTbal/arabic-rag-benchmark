"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, type RunDetail, type RunMetrics, type RunSummary } from "@/lib/api";
import { fmt, fmtInterval, fmtTime } from "@/lib/format";
import { ErrorBox } from "./ErrorBox";
import { Markdown } from "./Markdown";

/** Metric names in the order metrics.json lists them for the first system. */
export function metricNames(metrics: RunMetrics): string[] {
  const first = Object.values(metrics.systems ?? {})[0];
  return first ? Object.keys(first.overall) : [];
}

export function MetricsTable({ metrics }: { metrics: RunMetrics }) {
  const names = metricNames(metrics);
  const systems = Object.entries(metrics.systems ?? {});
  const pct = Math.round((metrics.confidence ?? 0.95) * 100);
  return (
    <div className="table-wrap">
      <table aria-label="Overall metrics">
        <caption className="muted" style={{ textAlign: "start", captionSide: "bottom", paddingTop: 6 }}>
          Mean over {metrics.n_answerable ?? "?"} answerable questions, with {pct}% bootstrap intervals (
          {metrics.bootstrap_samples ?? "?"} samples).
        </caption>
        <thead>
          <tr>
            <th>System</th>
            {names.map((m) => (
              <th key={m} className="num">
                {m}
              </th>
            ))}
            <th className="num">latency ms (mean / p95)</th>
          </tr>
        </thead>
        <tbody>
          {systems.map(([name, s]) => (
            <tr key={name}>
              <td>
                {name} {name === metrics.baseline && <span className="badge">baseline</span>}
              </td>
              {names.map((m) => (
                <td key={m} className="num">
                  {fmtInterval(s.overall[m])}
                </td>
              ))}
              <td className="num">
                {fmt(s.latency_ms.mean, 1)} / {fmt(s.latency_ms.p95, 1)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function RunView({ runId }: { runId: string }) {
  const [run, setRun] = useState<RunDetail | null>(null);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    api.run(runId).then(setRun).catch(setError);
  }, [runId]);

  if (error) return <ErrorBox error={error} />;
  if (!run) return <p className="muted">Loading run…</p>;
  const git = (run.run.git ?? {}) as { commit?: string | null; dirty?: boolean | null };
  const startedAt = typeof run.run.started_at === "string" ? run.run.started_at : undefined;
  return (
    <div className="stack">
      <div className="row muted">
        <span title={startedAt}>Started {fmtTime(startedAt)}</span>
        <span className="mono">commit {git.commit?.slice(0, 10) ?? "unknown"}</span>
        {git.dirty && <span className="badge warn">uncommitted changes</span>}
        <span>Files: {run.files.join(", ")}</span>
      </div>
      {run.metrics ? <MetricsTable metrics={run.metrics} /> : <p className="notice">This run has no metrics.json.</p>}
      <p>
        <Link href={`/reports?a=${encodeURIComponent(run.run_id)}`}>Compare and inspect failures in Reports</Link>
      </p>
      <details open>
        <summary>summary.md</summary>
        <Markdown text={run.summary_md} />
      </details>
      {run.config_yaml && (
        <details>
          <summary>config.yaml used by the run</summary>
          <pre className="card mono">{run.config_yaml}</pre>
        </details>
      )}
    </div>
  );
}

export function RunList() {
  const [runs, setRuns] = useState<RunSummary[] | null>(null);
  const [error, setError] = useState<unknown>(null);
  useEffect(() => {
    api.runs().then(setRuns).catch(setError);
  }, []);
  if (error) return <ErrorBox error={error} />;
  if (!runs) return <p className="muted">Loading runs…</p>;
  if (runs.length === 0) return <p className="muted">No finished runs yet. Start one in the Experiment Lab.</p>;
  return (
    <div className="table-wrap">
      <table aria-label="Runs">
        <thead>
          <tr>
            <th>Run</th>
            <th>Started</th>
            <th>Systems</th>
            <th className="num">Questions</th>
            <th>Headline</th>
            <th>Commit</th>
          </tr>
        </thead>
        <tbody>
          {runs.map((r) => (
            <tr key={r.run_id}>
              <td>
                <Link href={`/runs/${encodeURIComponent(r.run_id)}`}>{r.run_id}</Link>
              </td>
              <td title={r.started_at ?? undefined}>{fmtTime(r.started_at)}</td>
              <td>{r.systems.join(", ")}</td>
              <td className="num">{r.n_questions ?? "–"}</td>
              <td>{r.headline_metric ?? "–"}</td>
              <td className="mono">
                {r.commit?.slice(0, 10) ?? "–"}
                {r.dirty ? " (dirty)" : ""}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
