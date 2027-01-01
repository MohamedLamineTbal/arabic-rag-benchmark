"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  api,
  type ConfigDetail,
  type ConfigInfo,
  type EvaluationJob,
  type RetrieverName,
  type SavedConfig,
  type SystemConfig,
} from "@/lib/api";
import { elapsed } from "@/lib/format";
import { describeChunking, SERVED } from "@/lib/labels";
import {
  formFromDetail,
  needsLabelMapping,
  normalizationChanges,
  problems,
  toDraft,
  USES_EMBEDDINGS,
  type LabForm,
} from "@/lib/lab";
import { ErrorBox } from "./ErrorBox";

const RETRIEVERS: RetrieverName[] = ["bm25", "dense", "hybrid", "rerank"];
const POLL_MS = 1500;

function NumberField({
  label,
  value,
  onChange,
  min = 0,
}: {
  label: string;
  value: number;
  onChange: (v: number) => void;
  min?: number;
}) {
  return (
    <label>
      {label}
      <input type="number" min={min} value={value} onChange={(e) => onChange(Number(e.target.value))} />
    </label>
  );
}

function SystemsEditor({
  form,
  detail,
  update,
}: {
  form: LabForm;
  detail: ConfigDetail;
  update: (f: Partial<LabForm>) => void;
}) {
  function set(i: number, change: Partial<SystemConfig>) {
    update({ systems: form.systems.map((s, j) => (j === i ? { ...s, ...change } : s)) });
  }
  return (
    <fieldset>
      <legend>Methods</legend>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Name</th>
              <th>Retrieval method</th>
              <th>Embedding model</th>
              <th>Normalization changes</th>
              <th>
                <span className="sr-only">Actions</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {form.systems.map((s, i) => (
              <tr key={i}>
                <td>
                  <input aria-label={`Method ${i + 1} name`} value={s.name} onChange={(e) => set(i, { name: e.target.value })} />
                </td>
                <td>
                  <select
                    aria-label={`Method ${i + 1} retriever`}
                    value={s.retriever}
                    onChange={(e) => set(i, { retriever: e.target.value as RetrieverName })}
                  >
                    {RETRIEVERS.map((r) => (
                      <option key={r} value={r} disabled={r === "rerank" && detail.rerank === null}>
                        {r}
                      </option>
                    ))}
                  </select>
                </td>
                <td>
                  {USES_EMBEDDINGS.includes(s.retriever) ? (
                    <select
                      aria-label={`Method ${i + 1} embedding model`}
                      value={s.dense_model ?? "default"}
                      onChange={(e) => set(i, { dense_model: e.target.value === "default" ? null : e.target.value })}
                    >
                      {detail.dense_models.map((d) => (
                        <option key={d.key} value={d.key}>
                          {d.key === "default" ? d.model : `${d.key}: ${d.model}`}
                        </option>
                      ))}
                    </select>
                  ) : (
                    <span className="muted">none</span>
                  )}
                </td>
                <td className="mono">
                  {Object.entries(normalizationChanges(s.normalization))
                    .map(([k, v]) => `${k}=${v}`)
                    .join(" ") || "–"}
                </td>
                <td>
                  <button type="button" onClick={() => update({ systems: form.systems.filter((_, j) => j !== i) })}>
                    Remove
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="row" style={{ marginTop: 8 }}>
        <button
          type="button"
          onClick={() =>
            update({ systems: [...form.systems, { name: `method_${form.systems.length + 1}`, retriever: "bm25" }] })
          }
        >
          Add method
        </button>
        <label>
          Baseline (comparisons are against it)
          <select value={form.baseline} onChange={(e) => update({ baseline: e.target.value })}>
            {form.systems.map((s) => (
              <option key={s.name}>{s.name}</option>
            ))}
          </select>
        </label>
      </div>
    </fieldset>
  );
}

export function JobStatusLine({ job }: { job: EvaluationJob }) {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    if (job.status !== "running") return;
    const t = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(t);
  }, [job.status]);
  const tone = job.status === "succeeded" ? "good" : job.status === "failed" ? "bad" : "warn";
  return (
    <div className="stack" data-testid="job">
      <div className="row" style={{ alignItems: "center" }}>
        <span className={`badge ${tone}`}>{job.status}</span>
        {job.stage && <span className="badge">{job.stage}</span>}
        <span className="mono">{job.job_id}</span>
        <span>
          {job.config} / {job.name}
        </span>
        <span className="muted">{elapsed(job.started_at, job.finished_at, now)}</span>
        {job.run_id && <Link href={`/runs/${encodeURIComponent(job.run_id)}`}>Open results</Link>}
      </div>
      {job.status === "running" && (
        <div className="progress" aria-label="Run in progress">
          <span style={{ width: job.stage === "ingesting" ? "33%" : "66%" }} />
        </div>
      )}
      {job.error && (
        <p className="error job-error" role="alert">
          {job.error}
        </p>
      )}
    </div>
  );
}

export function Lab() {
  const [configs, setConfigs] = useState<ConfigInfo[]>([]);
  const [detail, setDetail] = useState<ConfigDetail | null>(null);
  const [form, setForm] = useState<LabForm | null>(null);
  const [lastSaved, setLastSaved] = useState<SavedConfig | null>(null);
  const [cleanForm, setCleanForm] = useState<LabForm | null>(null); // as last loaded or saved
  const [savedYaml, setSavedYaml] = useState<string | null>(null);
  const [runName, setRunName] = useState("lab");
  const [jobs, setJobs] = useState<EvaluationJob[]>([]);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  function loadBase(name: string) {
    api
      .config(name)
      .then((d) => {
        setDetail(d);
        const loaded = formFromDetail(d);
        setForm(loaded);
        setCleanForm(loaded);
        setLastSaved(null);
      })
      .catch(setError);
  }

  useEffect(() => {
    api
      .configs()
      .then((list) => {
        setConfigs(list);
        const first = list.find((c) => c.served && c.valid) ?? list.find((c) => c.valid);
        if (first) loadBase(first.name);
      })
      .catch(setError);
    api.evaluations().then(setJobs).catch(setError);
  }, []);

  const running = jobs.some((j) => j.status === "running");
  useEffect(() => {
    if (!running) return;
    const t = setInterval(() => api.evaluations().then(setJobs).catch(setError), POLL_MS);
    return () => clearInterval(t);
  }, [running]);

  if (!form || !detail) {
    return (
      <>
        <ErrorBox error={error} />
        {!error && <p className="muted">Loading configs…</p>}
      </>
    );
  }

  const update = (change: Partial<LabForm>) => setForm({ ...form, ...change });
  // Every edit makes a new form, so a saved config counts only until the next edit.
  const edited = form !== cleanForm;
  const saved = edited ? null : lastSaved;
  const found = problems(form, detail);
  const mapping = needsLabelMapping(form, detail);
  const c = form.chunking;

  function chooseBase(name: string) {
    if (edited && !window.confirm("Discard your unsaved changes?")) return;
    loadBase(name);
  }

  async function save() {
    if (!form || !detail) return;
    setBusy(true);
    setError(null);
    try {
      const result = await api.saveConfig(toDraft(form, detail));
      setLastSaved(result);
      setCleanForm(form);
      setSavedYaml(null);
      setSavedYaml((await api.config(result.name)).yaml);
      setConfigs(await api.configs());
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  async function run(config: string) {
    setBusy(true);
    setError(null);
    try {
      const job = await api.startEvaluation({ config, name: runName });
      setJobs((cur) => [job, ...cur.filter((j) => j.job_id !== job.job_id)]);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="stack">
      <section className="card stack" aria-label="Configure">
        <h2 style={{ marginTop: 0 }}>1. Configure</h2>
        <div className="row">
          <label>
            Start from config (its documents and questions are kept)
            <select aria-label="Base config" value={form.base} onChange={(e) => chooseBase(e.target.value)}>
              {configs.map((cfg) => (
                <option key={cfg.name} value={cfg.name} disabled={!cfg.valid}>
                  {cfg.name}
                  {cfg.served ? ` (${SERVED})` : ""}
                </option>
              ))}
            </select>
          </label>
          <span className="muted">
            Questions were labelled on{" "}
            <span title={detail.labels.chunking}>{describeChunking(detail.labels.chunking)}</span>
          </span>
        </div>

        <fieldset>
          <legend>Chunking</legend>
          <div className="row">
            <label>
              Strategy
              <select
                value={c.strategy}
                onChange={(e) => update({ chunking: { ...c, strategy: e.target.value as "sentences" | "articles" } })}
              >
                <option value="sentences">sentences</option>
                <option value="articles">articles (never cross a legal article)</option>
              </select>
            </label>
            <NumberField
              label="Words per chunk"
              min={1}
              value={c.target_words}
              onChange={(v) => update({ chunking: { ...c, target_words: v } })}
            />
            <NumberField
              label="Overlap words"
              value={c.overlap_words}
              onChange={(v) => update({ chunking: { ...c, overlap_words: v } })}
            />
            <NumberField
              label="Max sentence words"
              min={1}
              value={c.max_sentence_words}
              onChange={(v) => update({ chunking: { ...c, max_sentence_words: v } })}
            />
            {c.strategy === "articles" && (
              <NumberField
                label="Min article words"
                value={c.min_article_words}
                onChange={(v) => update({ chunking: { ...c, min_article_words: v } })}
              />
            )}
          </div>
          {mapping && (
            <div className="notice stack" style={{ marginTop: 8 }}>
              <span>
                The questions were labelled on{" "}
                <span title={detail.labels.chunking}>{describeChunking(detail.labels.chunking)}</span>. With new chunks,
                a new chunk counts as correct when it shares enough words with a labelled one. Choose that share, from 0
                to 1, measured on the shorter of the two; there is no default.
              </span>
              <label>
                Label overlap (0–1)
                <input
                  aria-label="Label overlap"
                  value={form.labelsMinOverlap}
                  onChange={(e) => update({ labelsMinOverlap: e.target.value })}
                  placeholder="e.g. 0.5"
                />
              </label>
            </div>
          )}
        </fieldset>

        <SystemsEditor form={form} detail={detail} update={update} />

        {detail.rerank && (
          <fieldset>
            <legend>Reranker</legend>
            <p className="muted" style={{ margin: "0 0 8px" }}>
              Model: <span className="mono">{detail.rerank.model}</span>
            </p>
            <div className="row">
              <label>
                First stage
                <select
                  value={form.rerankFirstStage ?? detail.rerank.first_stage}
                  onChange={(e) => update({ rerankFirstStage: e.target.value as "bm25" | "dense" | "hybrid" })}
                >
                  <option value="bm25">bm25</option>
                  <option value="dense">dense</option>
                  <option value="hybrid">hybrid</option>
                </select>
              </label>
              <NumberField
                label="Candidates rescored"
                min={Math.max(...detail.ks)}
                value={form.rerankCandidates ?? detail.rerank.candidates}
                onChange={(v) => update({ rerankCandidates: v })}
              />
            </div>
          </fieldset>
        )}

        <div className="row">
          <label>
            Config name
            <input
              aria-label="Config name"
              value={form.name}
              onChange={(e) => update({ name: e.target.value })}
              placeholder="e.g. small_chunks"
            />
          </label>
          <label style={{ flex: 1 }}>
            Description (optional)
            <input value={form.description} onChange={(e) => update({ description: e.target.value })} />
          </label>
          <button className="primary" type="button" disabled={busy || found.length > 0} onClick={save}>
            Save config
          </button>
        </div>
        {found.length > 0 && (
          <ul className="muted" aria-label="Problems">
            {found.map((p) => (
              <li key={p}>{p}</li>
            ))}
          </ul>
        )}
      </section>

      <ErrorBox error={error} />

      <section className="card stack" aria-label="Run">
        <h2 style={{ marginTop: 0 }}>2. Run</h2>
        {saved && (
          <p>
            Saved <span className="mono">configs/{saved.name}.yaml</span> (from {saved.base}).
          </p>
        )}
        {saved && savedYaml && (
          <details>
            <summary>Show the saved file</summary>
            <pre className="mono">{savedYaml}</pre>
          </details>
        )}
        <div className="row">
          <label>
            Run name
            <input aria-label="Run name" value={runName} onChange={(e) => setRunName(e.target.value)} />
          </label>
          <button
            className="primary"
            type="button"
            disabled={busy || running || !saved}
            onClick={() => saved && run(saved.name)}
          >
            Run {saved ? saved.name : "the saved config"}
          </button>
          <button type="button" disabled={busy || running} onClick={() => run(form.base)}>
            Run {form.base} as it is
          </button>
        </div>
        {!saved && (
          <p className="hint" data-testid="run-saved-hint">
            To run your changes, save the config above first.
          </p>
        )}
        {running && <p className="hint">A run is in progress; the next one can start when it finishes.</p>}
        <p className="muted">
          Runs go one at a time. Documents not yet processed with these settings are processed first. Each run is saved
          in its own folder and never overwritten.
        </p>
      </section>

      <section className="card stack" aria-label="Progress">
        <h2 style={{ marginTop: 0 }}>3. Progress</h2>
        {jobs.length === 0 && <p className="muted">No runs started since the server started.</p>}
        {jobs.map((j) => (
          <JobStatusLine key={j.job_id} job={j} />
        ))}
        <p>
          <Link href="/runs">All runs</Link>
        </p>
      </section>
    </div>
  );
}
