"use client";

import { useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { api, type FailureReport, type QueryRows, type RunDetail, type RunSummary } from "@/lib/api";
import { fmtInterval } from "@/lib/format";
import {
  answerLanguages,
  comparisonCsv,
  comparisonMarkdown,
  comparisonRows,
  failuresByCause,
  failuresCsv,
  failuresMarkdown,
  verdict,
  type CauseMode,
  type RunComparison,
} from "@/lib/reports";
import { ErrorBox } from "./ErrorBox";
import { Flags } from "./Flags";
import { DifferenceChart, IntervalChart } from "./IntervalChart";
import { metricNames } from "./RunView";

function download(name: string, text: string, type: string) {
  const url = URL.createObjectURL(new Blob([text], { type: `${type};charset=utf-8` }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
}

type Choice = "a" | "system_a" | "b" | "system_b" | "metric" | "failure_system" | "group_by";

/**
 * Puts choices in the page's address, so a reload or a shared link keeps them; "" takes one out.
 * It replaces the address, so Back leaves the page instead of undoing each choice.
 */
function writeChoices(choices: Partial<Record<Choice, string>>) {
  const params = new URLSearchParams(window.location.search);
  for (const [name, value] of Object.entries(choices)) {
    if (value) params.set(name, value);
    else params.delete(name);
  }
  window.history.replaceState(null, "", `?${params}`);
}

/** A person's choices, read from the address; "" where they made none. */
function useChoices(): (name: Choice) => string {
  const params = useSearchParams();
  return (name) => params.get(name) ?? "";
}

function useRun(id: string) {
  const [run, setRun] = useState<RunDetail | null>(null);
  const [error, setError] = useState<unknown>(null);
  useEffect(() => {
    if (!id) return;
    api
      .run(id)
      .then((r) => {
        setRun(r);
        setError(null);
      })
      .catch(setError);
  }, [id]);
  return { run: run?.run_id === id ? run : null, error };
}

function Overview({ runs, run, rows }: { runs: RunSummary[]; run: RunDetail | null; rows: QueryRows | null }) {
  const systems = [...new Set(runs.flatMap((r) => r.systems))].sort();
  const counts = run?.metrics?.category_counts ?? {};
  const langs = rows ? answerLanguages(rows.rows) : {};
  return (
    <section className="card stack" aria-label="Overview">
      <h2 style={{ marginTop: 0 }}>Overview</h2>
      <div className="row">
        <span>
          <strong>{runs.length}</strong> runs
        </span>
        <span>
          <strong>{systems.length}</strong> systems tested: <span className="mono">{systems.join(", ")}</span>
        </span>
      </div>
      {run && (
        <div className="row">
          <span>Query types in {run.run_id}:</span>
          {Object.entries(counts).map(([c, n]) => (
            <span key={c} className={`badge${n === 0 ? "" : " good"}`}>
              {c}: {n}
            </span>
          ))}
        </div>
      )}
      {rows && (
        <div className="row">
          <span>Language of the answers:</span>
          {Object.entries(langs).map(([l, n]) => (
            <span key={l} className="badge">
              {l}: {n}
            </span>
          ))}
        </div>
      )}
    </section>
  );
}

function Failures({ runId, report }: { runId: string; report: FailureReport | null }) {
  const choice = useChoices();
  if (!report) return <p className="muted">Loading failures…</p>;
  const all = report.failures;
  if (!all) {
    return (
      <div className="stack">
        <p className="notice">This run predates failures.jsonl; its failure report is shown as written.</p>
        <pre className="card" style={{ whiteSpace: "pre-wrap" }} dir="auto">
          {report.failures_md}
        </pre>
      </div>
    );
  }
  // While no cause is confirmed, that grouping is one group holding everything.
  const anyConfirmed = all.some((f) => f.confirmed_cause !== "unconfirmed");
  const choiceMode = choice("group_by");
  const fallbackMode: CauseMode = anyConfirmed ? "confirmed" : "suggested";
  const mode = choiceMode === "confirmed" || choiceMode === "suggested" ? choiceMode : fallbackMode;
  const systems = [...new Set(all.map((f) => f.system))];
  const choiceSystem = choice("failure_system");
  const system = systems.includes(choiceSystem) ? choiceSystem : "";
  const records = system ? all.filter((f) => f.system === system) : all;
  const groups = failuresByCause(records, mode);
  return (
    <div className="stack">
      <div className="row">
        <label>
          Group by
          <select aria-label="Group failures by" value={mode} onChange={(e) => writeChoices({ group_by: e.target.value })}>
            <option value="confirmed">confirmed cause (by a person)</option>
            <option value="suggested">suggested cause (automatic hint)</option>
          </select>
        </label>
        <label>
          System
          <select aria-label="Failure system" value={system} onChange={(e) => writeChoices({ failure_system: e.target.value })}>
            <option value="">all</option>
            {systems.map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </label>
        <button type="button" onClick={() => download(`${runId}_failures.md`, failuresMarkdown(records, mode, runId), "text/markdown")}>
          Export failures (Markdown)
        </button>
        <button type="button" onClick={() => download(`${runId}_failures.csv`, failuresCsv(records), "text/csv")}>
          Export failures (CSV)
        </button>
      </div>
      {choiceSystem && !system && <p className="notice">No failures from {choiceSystem} in this run; showing all systems instead.</p>}
      <p>
        {records.length} failures (no labelled passage in the top k); every one is listed.
      </p>
      {groups.length > 0 && !anyConfirmed && mode === "suggested" && (
        <p className="notice">No cause confirmed by a person yet; grouped by automatic hint.</p>
      )}
      {groups.map(([cause, group]) => (
        <details key={cause}>
          <summary>
            <strong>{cause}</strong> ({group.length})
          </summary>
          {group.map((f) => (
            <article key={`${f.system}-${f.qid}`} className="hit" aria-label={`Failure ${f.system} ${f.qid}`}>
              <details>
                <summary>
                  <span className="mono">
                    {f.system} · {f.qid}
                  </span>{" "}
                  <span className="badge">{f.category}</span>{" "}
                  <span className="muted">
                    confirmed: {f.confirmed_cause}
                    {f.confirmed_note ? ` (${f.confirmed_note})` : ""} · suggested: {f.suggested_cause}
                  </span>
                  <strong dir="auto" style={{ display: "block" }}>
                    {f.question}
                  </strong>
                </summary>
                <div className="card stack" style={{ marginTop: 8 }}>
                  {Object.entries(f.hints).length > 0 && (
                    <ul className="muted" style={{ margin: 0 }}>
                      {Object.entries(f.hints).map(([k, v]) => (
                        <li key={k}>
                          {k}: <span dir="auto">{v}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                  <div className="columns" style={{ marginTop: 0 }}>
                    <div>
                      <h3>Expected</h3>
                      {f.expected.map((p) => (
                        <div key={p.passage_id} className="hit relevant">
                          <div className="hit-meta">
                            <span className="mono">{p.passage_id}</span>
                            <span className="badge">{p.lang}</span>
                            <span>p. {p.page_start}</span>
                            <Flags flags={p.flags} />
                          </div>
                          <p className="hit-text" dir={p.lang === "ar" ? "rtl" : p.lang === "en" ? "ltr" : "auto"} lang={p.lang === "en" ? "en" : "ar"}>
                            {p.excerpt}
                          </p>
                        </div>
                      ))}
                    </div>
                    <div>
                      <h3>Retrieved instead</h3>
                      {f.retrieved.length === 0 && <p className="muted">Nothing was retrieved.</p>}
                      {f.retrieved.map((p) => (
                        <div key={p.passage_id} className="hit">
                          <div className="hit-meta">
                            <strong>#{p.rank}</strong>
                            <span className="mono">{p.passage_id}</span>
                            <span className="badge">{p.lang}</span>
                            <Flags flags={p.flags} />
                          </div>
                          <p className="hit-text" dir={p.lang === "ar" ? "rtl" : p.lang === "en" ? "ltr" : "auto"} lang={p.lang === "en" ? "en" : "ar"}>
                            {p.excerpt}
                          </p>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              </details>
            </article>
          ))}
        </details>
      ))}
    </div>
  );
}

export function Reports() {
  const choice = useChoices();
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [cmp, setCmp] = useState<RunComparison | null>(null);
  const [rows, setRows] = useState<QueryRows | null>(null);
  const [failures, setFailures] = useState<FailureReport | null>(null);
  const [error, setError] = useState<unknown>(null);

  // Until a person chooses run B, it is run A itself, so both systems come from one
  // experiment; a run with a single system is compared with the newest other run.
  const systemsOf = (id: string) => runs.find((r) => r.run_id === id)?.systems ?? [];
  const runBFor = (runA: string, chosen: string) => {
    if (chosen || systemsOf(runA).length !== 1) return chosen || runA;
    return runs.find((r) => r.run_id !== runA)?.run_id ?? runA;
  };
  const choiceRunA = choice("a");
  const newest = runs[0]?.run_id ?? "";
  const a = choiceRunA || newest;
  const b = runs.length > 0 ? runBFor(a, choice("b")) : "";
  const runA = useRun(a);
  const runB = useRun(b);
  const ma = runA.run?.metrics;
  const mb = runB.run?.metrics;

  // A person's choice holds while it exists in the chosen run; otherwise the defaults:
  // A's baseline against B's baseline, or against another system when A and B are one run.
  const choiceA = choice("system_a");
  const choiceB = choice("system_b");
  const choiceMetric = choice("metric");
  const namesA = Object.keys(ma?.systems ?? {});
  const namesB = Object.keys(mb?.systems ?? {});
  const systemA = namesA.includes(choiceA) ? choiceA : (ma?.baseline ?? namesA[0] ?? "");
  const defaultB = a === b ? namesB.find((n) => n !== systemA) : mb?.baseline;
  const systemB = namesB.includes(choiceB) ? choiceB : (defaultB ?? namesB[0] ?? "");
  const metrics = ma ? metricNames(ma) : [];
  const metric = metrics.includes(choiceMetric) ? choiceMetric : (ma?.headline_metric ?? metrics[0] ?? "");

  const missing = [
    { label: "System A", loaded: ma, run: a, asked: choiceA, shown: systemA },
    { label: "System B", loaded: mb, run: b, asked: choiceB, shown: systemB },
    { label: "Metric", loaded: ma, run: a, asked: choiceMetric, shown: metric },
  ].filter((m) => m.loaded && m.asked && m.asked !== m.shown);

  /** Changes a run and forgets the chosen systems that the runs now compared do not have. */
  function chooseRun(side: "a" | "b", id: string) {
    const nextA = side === "a" ? id : a;
    const nextB = runBFor(nextA, side === "b" ? id : choice("b"));
    writeChoices({
      [side]: id,
      system_a: systemsOf(nextA).includes(choiceA) ? choiceA : "",
      system_b: systemsOf(nextB).includes(choiceB) ? choiceB : "",
      failure_system: systemsOf(nextA).includes(choice("failure_system")) ? choice("failure_system") : "",
    });
  }

  useEffect(() => {
    api.runs().then(setRuns).catch(setError);
  }, []);

  // The newest run changes over time, so the address names it from the start.
  useEffect(() => {
    if (!choiceRunA && newest) writeChoices({ a: newest });
  }, [choiceRunA, newest]);

  useEffect(() => {
    if (!a) return;
    api.failures(a).then(setFailures).catch(() => setFailures({ run_id: a, counts: null, failures_md: "This run has no failure report.", failures: null }));
    api.queries(a).then(setRows).catch(setError);
  }, [a]);

  useEffect(() => {
    if (!a || !b || !systemA || !systemB || !metric) return;
    api
      .compare({ a, system_a: systemA, b, system_b: systemB, metric })
      .then((c) => {
        setCmp(c);
        setError(null);
      })
      .catch((err) => {
        setCmp(null);
        setError(err);
      });
  }, [a, b, systemA, systemB, metric]);

  const table = ma && mb && systemA && systemB && metric ? comparisonRows(ma, systemA, mb, systemB, metric, cmp) : [];
  const labelA = `${a} / ${systemA}`;
  const labelB = `${b} / ${systemB}`;

  if (runs.length === 0 && !error) return <p className="muted">No finished runs yet.</p>;

  return (
    <div className="stack">
      <ErrorBox error={error ?? runA.error ?? runB.error} />
      <Overview runs={runs} run={runA.run} rows={rows} />

      <section className="card stack" aria-label="Compare">
        <h2 style={{ marginTop: 0 }}>Compare two systems</h2>
        <div className="row">
          {(
            [
              ["A", "a", a, "system_a", systemA, ma],
              ["B", "b", b, "system_b", systemB, mb],
            ] as const
          ).map(([side, runChoice, run, systemChoice, sys, m]) => (
            <fieldset key={side}>
              <legend>{side}</legend>
              <div className="row">
                <label>
                  Run
                  <select aria-label={`Run ${side}`} value={run} onChange={(e) => chooseRun(runChoice, e.target.value)}>
                    {!runs.some((r) => r.run_id === run) && <option>{run}</option>}
                    {runs.map((r) => (
                      <option key={r.run_id}>{r.run_id}</option>
                    ))}
                  </select>
                </label>
                <label>
                  System
                  <select aria-label={`System ${side}`} value={sys} onChange={(e) => writeChoices({ [systemChoice]: e.target.value })}>
                    {Object.keys(m?.systems ?? {}).map((s) => (
                      <option key={s}>{s}</option>
                    ))}
                  </select>
                </label>
              </div>
            </fieldset>
          ))}
          <label>
            Metric
            <select aria-label="Metric" value={metric} onChange={(e) => writeChoices({ metric: e.target.value })}>
              {metrics.map((n) => (
                <option key={n}>{n}</option>
              ))}
            </select>
          </label>
        </div>
        {missing.map((m) => (
          <p key={m.label} className="notice">
            {`${m.label}: run ${m.run} has no ${m.asked}; showing ${m.shown} instead.`}
          </p>
        ))}
        {cmp && !cmp.paired && (
          <p className="notice" role="status">
            No paired difference: {cmp.reason}. Each side&apos;s own intervals are still shown.
          </p>
        )}
        {cmp && (
          <p className="muted">
            Difference is B minus A, a paired bootstrap over questions (seed {cmp.seed}, {cmp.samples} resamples,{" "}
            {Math.round(cmp.confidence * 100)}% intervals, settings of run {cmp.a}). B is better or worse only when the
            whole interval excludes 0. Read n: with very few questions a bootstrap interval says little (with one
            question it has no width at all).
          </p>
        )}
        {table.length > 0 && (
          <>
            <h3>{metric} per category</h3>
            <IntervalChart rows={table} labelA={labelA} labelB={labelB} />
            <h3>Difference (B − A)</h3>
            <DifferenceChart rows={table} />
            <div className="table-wrap pinned">
              <table aria-label="Comparison table">
                <thead>
                  <tr>
                    <th>Group</th>
                    <th className="num">n</th>
                    <th className="num">A: {labelA}</th>
                    <th className="num">B: {labelB}</th>
                    <th className="num">B − A</th>
                    <th>Verdict</th>
                  </tr>
                </thead>
                <tbody>
                  {table.map((r) => (
                    <tr key={r.group}>
                      <td>{r.group}</td>
                      <td className="num">{r.diff?.n ?? r.a?.n ?? "–"}</td>
                      <td className="num">{fmtInterval(r.a)}</td>
                      <td className="num">{fmtInterval(r.b)}</td>
                      <td className="num">{fmtInterval(r.diff)}</td>
                      <td>{verdict(r.diff)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="row">
              <button type="button" onClick={() => download(`compare_${metric}.md`, comparisonMarkdown(table, cmp, labelA, labelB, metric), "text/markdown")}>
                Export comparison (Markdown)
              </button>
              <button type="button" onClick={() => download(`compare_${metric}.csv`, comparisonCsv(table), "text/csv")}>
                Export comparison (CSV)
              </button>
            </div>
          </>
        )}
      </section>

      <section className="card stack" aria-label="Failures">
        <h2 style={{ marginTop: 0 }}>Failures of run A by cause</h2>
        {a && <Failures runId={a} report={failures?.run_id === a ? failures : null} />}
      </section>
    </div>
  );
}
