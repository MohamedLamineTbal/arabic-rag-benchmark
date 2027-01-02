"use client";

import { useEffect, useMemo, useState, type FormEvent, type KeyboardEvent } from "react";
import {
  api,
  type AskResponse,
  type ConfigInfo,
  type Question,
  type SearchResponse,
  type SearchState,
} from "@/lib/api";
import { queryTerms } from "@/lib/highlight";
import { RETRIEVER_LABEL, searchedNote, SERVED } from "@/lib/labels";
import { parseIds } from "@/lib/ranks";
import { AnswerBox } from "./AnswerBox";
import { ErrorBox } from "./ErrorBox";
import { ResultColumn } from "./ResultColumn";

/** How often to ask the server whether its search models are loaded. */
const LOADING_POLL_MS = 2000;

export interface PlaygroundProps {
  initialQuery?: string;
  initialRelevant?: string;
  initialConfig?: string;
}

export function Playground({ initialQuery = "", initialRelevant = "", initialConfig }: PlaygroundProps) {
  const [configs, setConfigs] = useState<ConfigInfo[]>([]);
  const [configName, setConfigName] = useState<string | undefined>(initialConfig);
  const [selected, setSelected] = useState<string[]>([]);
  const [reference, setReference] = useState<string>("");
  const [query, setQuery] = useState(initialQuery);
  const [relevantText, setRelevantText] = useState(initialRelevant);
  const [k, setK] = useState(10);
  const [result, setResult] = useState<SearchResponse | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [labelled, setLabelled] = useState<Question[]>([]);
  const [picked, setPicked] = useState(""); // the benchmark question in the box, until it is edited
  const [answerFrom, setAnswerFrom] = useState("");
  const [answer, setAnswer] = useState<AskResponse | null>(null);
  const [answerError, setAnswerError] = useState<unknown>(null);
  const [answering, setAnswering] = useState(false);
  const [models, setModels] = useState<SearchState>("idle");
  const [healthChecks, setHealthChecks] = useState(0);

  useEffect(() => {
    let stopped = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const check = () => {
      api
        .health()
        .then((health) => {
          if (stopped) return;
          setModels(health.search);
          if (health.search === "loading") timer = setTimeout(check, LOADING_POLL_MS);
        })
        .catch(() => {
          if (!stopped) timer = setTimeout(check, LOADING_POLL_MS); // the server may still be starting
        });
    };
    check();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [healthChecks]);

  useEffect(() => {
    api
      .configs()
      .then((list) => {
        setConfigs(list);
        const chosen = list.find((c) => c.name === initialConfig) ?? list.find((c) => c.served) ?? list[0];
        if (chosen) {
          setConfigName(chosen.name);
          const ready = chosen.systems.filter((s) => s.available).map((s) => s.name);
          setSelected(ready);
          setReference(chosen.baseline && ready.includes(chosen.baseline) ? chosen.baseline : (ready[0] ?? ""));
        }
      })
      .catch(setError);
  }, [initialConfig]);

  useEffect(() => {
    if (!configName) return;
    // Labelled questions are optional: a config without questions just has none to pick.
    api
      .configQuestions(configName)
      .then((q) => setLabelled(q.questions))
      .catch(() => setLabelled([]));
  }, [configName]);

  /** Results and answers belong to the question they were made for: never show them with another's labels. */
  function clearShown() {
    setResult(null);
    setAnswer(null);
    setAnswerError(null);
  }

  function pickLabelled(qid: string) {
    setPicked(qid);
    const q = labelled.find((x) => x.qid === qid);
    if (!q) return;
    clearShown();
    setQuery(q.question);
    setRelevantText(q.relevant.join(" "));
  }

  const config = configs.find((c) => c.name === configName);
  const relevant = useMemo(() => parseIds(relevantText), [relevantText]);
  const category = labelled.find((q) => q.qid === picked)?.category;

  function chooseConfig(name: string) {
    const next = configs.find((c) => c.name === name);
    setConfigName(name);
    setPicked("");
    clearShown();
    const ready = next?.systems.filter((s) => s.available).map((s) => s.name) ?? [];
    setSelected(ready);
    setReference(next?.baseline && ready.includes(next.baseline) ? next.baseline : (ready[0] ?? ""));
  }

  function toggle(name: string) {
    setSelected((cur) => (cur.includes(name) ? cur.filter((s) => s !== name) : [...cur, name]));
  }

  const canSearch = !busy && query.trim() !== "" && selected.length > 0;

  /** Enter searches; Shift+Enter adds a line, and Enter that confirms a composed word is left alone. */
  function searchOnEnter(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
    event.preventDefault();
    if (canSearch) event.currentTarget.form?.requestSubmit();
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!canSearch) return;
    setBusy(true);
    setError(null);
    setAnswer(null);
    setAnswerError(null);
    try {
      setResult(await api.search({ query: query.trim(), config: configName, systems: selected, k, category }));
      setHealthChecks((n) => n + 1); // the search may have loaded the models
    } catch (err) {
      setError(err);
      setResult(null);
    } finally {
      setBusy(false);
    }
  }

  const answerSystem = selected.includes(answerFrom) ? answerFrom : (selected[0] ?? "");

  async function writeAnswer() {
    if (!query.trim() || !answerSystem) return;
    setAnswering(true);
    setAnswerError(null);
    try {
      setAnswer(await api.ask({ query: query.trim(), config: configName, system: answerSystem, category }));
    } catch (err) {
      setAnswerError(err);
      setAnswer(null);
    } finally {
      setAnswering(false);
    }
  }

  const shown = result ? Object.keys(result.results) : [];
  const terms = useMemo(() => (result ? queryTerms(result.query) : []), [result]);
  const ref = shown.includes(reference) ? reference : (shown[0] ?? "");

  return (
    <div className="stack">
      <form onSubmit={submit} className="stack card" aria-label="Search">
        <label>
          Question
          <textarea
            className="question-input"
            dir="auto"
            rows={2}
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setPicked("");
            }}
            onKeyDown={searchOnEnter}
            placeholder="اكتب سؤالك هنا… or type a question in English"
          />
        </label>
        <div className="row">
          <label>
            Config
            <select value={configName ?? ""} onChange={(e) => chooseConfig(e.target.value)}>
              {configs.map((c) => (
                <option key={c.name} value={c.name} disabled={!c.valid}>
                  {c.name}
                  {c.served ? ` (${SERVED})` : ""}
                  {!c.valid ? " (invalid)" : !c.ingested ? " (documents not processed)" : ""}
                </option>
              ))}
            </select>
          </label>
          <label>
            Passages per method
            <input type="number" min={1} max={100} value={k} onChange={(e) => setK(Number(e.target.value))} />
          </label>
          <label>
            Compare ranks against
            <select value={reference} onChange={(e) => setReference(e.target.value)}>
              {selected.map((s) => (
                <option key={s}>{s}</option>
              ))}
            </select>
          </label>
        </div>
        {config && (
          <fieldset>
            <legend>Methods</legend>
            <div className="row">
              {config.systems.map((s) => (
                <label key={s.name} className="row" style={{ flexDirection: "row", alignItems: "center" }}>
                  <input
                    type="checkbox"
                    checked={selected.includes(s.name)}
                    disabled={!s.available}
                    onChange={() => toggle(s.name)}
                  />
                  <span title={s.available ? `retriever: ${s.retriever}` : "needs a model library that is not installed"}>
                    {s.name}{" "}
                    <span className="muted">
                      · {RETRIEVER_LABEL[s.retriever]}
                      {s.available ? "" : " (unavailable)"}
                    </span>
                  </span>
                </label>
              ))}
            </div>
          </fieldset>
        )}
        {config && !config.ingested && (
          <p className="notice">
            The documents of this config are not processed yet. Run{" "}
            <code>uv run arag ingest -c configs/{config.name}.yaml</code> in the project folder, then reload.
          </p>
        )}
        {models === "loading" && config?.served && (
          <p className="notice" role="status">
            Loading the search models. This happens once after the server starts and takes about a minute. You can
            search now: the first search waits for it, later searches are fast.
          </p>
        )}
        {models === "failed" && config?.served && (
          <p className="notice" role="status">
            The search models could not be loaded when the server started (the server log says why). The first search
            loads them again and may take about a minute.
          </p>
        )}
        {labelled.length > 0 && (
          <label>
            Or pick a benchmark question (fills in the question and its correct passages)
            <select
              aria-label="Labelled question"
              value={picked}
              disabled={busy || answering}
              onChange={(e) => pickLabelled(e.target.value)}
            >
              <option value="">choose…</option>
              {labelled.map((q) => (
                <option key={q.qid} value={q.qid}>
                  {q.qid} [{q.category}] {q.question}
                </option>
              ))}
            </select>
          </label>
        )}
        <label>
          Correct passage ids (optional): shows whether each method found them
          <input
            className="mono"
            value={relevantText}
            onChange={(e) => setRelevantText(e.target.value)}
            placeholder="e.g. labor_regulations_ar-0053"
          />
        </label>
        <div className="row">
          <button className="primary" type="submit" disabled={!canSearch}>
            {busy ? (models === "loading" ? "Searching… (loading models)" : "Searching…") : "Search"}
          </button>
          {config?.generation ? (
            <>
              <label>
                Answer from
                <select value={answerSystem} onChange={(e) => setAnswerFrom(e.target.value)}>
                  {selected.map((name) => (
                    <option key={name}>{name}</option>
                  ))}
                </select>
              </label>
              <button
                type="button"
                onClick={writeAnswer}
                disabled={answering || !query.trim() || !answerSystem}
                title="The config's answer model writes an answer from this method's top passages, citing them"
              >
                {answering ? "Writing…" : "Write an answer"}
              </button>
            </>
          ) : (
            config && (
              <span className="muted">Written answers need a config with an answer model, such as generation.</span>
            )
          )}
        </div>
      </form>
      <ErrorBox error={answerError} />
      {answer && <AnswerBox result={answer} />}
      <ErrorBox error={error} />
      {result?.searched_lang && <p className="notice">{searchedNote(result.searched_lang)}</p>}
      {result && (
        <div className="columns">
          {shown.map((system) => (
            <ResultColumn
              key={system}
              system={system}
              hits={result.results[system] ?? []}
              reference={ref}
              referenceHits={result.results[ref]}
              relevant={relevant}
              terms={terms}
              config={result.config}
            />
          ))}
        </div>
      )}
    </div>
  );
}
