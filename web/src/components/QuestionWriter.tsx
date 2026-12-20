"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { CATEGORIES, type Category, type Question, type QuestionCreate, type Questions, type StoredPassage } from "@/lib/api";
import { questionBody, questionProblems, toggle } from "@/lib/datasets";
import { queryTerms } from "@/lib/highlight";
import { ErrorBox } from "./ErrorBox";
import { Flags } from "./Flags";
import { PassageText } from "./PassageText";

export interface QuestionSource {
  label: string;
  load: () => Promise<Questions>;
  find: (text: string) => Promise<StoredPassage[]>;
  save: (body: QuestionCreate) => Promise<Question>;
}

/**
 * A person writes a question and ticks the passages that answer it. Nothing is
 * suggested or generated: the page saves exactly what was typed and ticked, and the
 * server's validator refuses anything invalid.
 */
export function QuestionWriter({ source }: { source: QuestionSource }) {
  const [data, setData] = useState<Questions | null>(null);
  const [qid, setQid] = useState("");
  const [question, setQuestion] = useState("");
  const [category, setCategory] = useState<Category | "">("");
  const [notes, setNotes] = useState("");
  const [relevant, setRelevant] = useState<string[]>([]);
  const [lookup, setLookup] = useState("");
  const [found, setFound] = useState<StoredPassage[]>([]);
  const [error, setError] = useState<unknown>(null);
  const [saved, setSaved] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const reload = useCallback(() => {
    source
      .load()
      .then((d) => {
        setData(d);
        setQid(d.next_qid);
      })
      .catch(setError);
  }, [source]);

  useEffect(reload, [reload]);

  async function search(event: FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      setFound(await source.find(lookup || question));
    } catch (err) {
      setError(err);
    }
  }

  const problems = questionProblems({ question, category, relevant });

  async function save() {
    if (!category || problems.length) return;
    setBusy(true);
    setError(null);
    setSaved(null);
    try {
      const q = await source.save(questionBody({ qid, question, category, relevant, notes }));
      setSaved(q.qid);
      setQuestion("");
      setNotes("");
      setRelevant([]);
      setCategory("");
      reload();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  const shown = [...found];
  for (const id of relevant) {
    if (!shown.some((p) => p.passage_id === id)) {
      shown.unshift({ passage_id: id, doc_id: "", lang: "mixed", page_start: 0, page_end: 0, text: "(ticked earlier)", flags: [] });
    }
  }

  return (
    <div className="stack">
      <p className="muted">
        Questions and their answering passages are written by a person. This form saves exactly what you type and tick
        to {source.label}; the validator refuses anything invalid and nothing is written then.
      </p>
      {data && (
        <div className="row">
          <span>{data.questions.length} questions</span>
          {Object.entries(data.category_counts).map(([c, n]) => (
            <span key={c} className="badge">
              {c}: {n}
            </span>
          ))}
        </div>
      )}
      {data && data.problems.length > 0 && (
        <div className="error" role="alert">
          The questions file has problems:
          <ul>
            {data.problems.map((p) => (
              <li key={p}>{p}</li>
            ))}
          </ul>
        </div>
      )}
      <div className="card stack">
        <div className="row">
          <label>
            Id
            <input aria-label="Question id" className="mono" value={qid} onChange={(e) => setQid(e.target.value)} />
          </label>
          <label>
            Category
            <select aria-label="Category" value={category} onChange={(e) => setCategory(e.target.value as Category | "")}>
              <option value="">choose…</option>
              {CATEGORIES.map((c) => (
                <option key={c}>{c}</option>
              ))}
            </select>
          </label>
          <label style={{ flex: 1 }}>
            Notes
            <input value={notes} onChange={(e) => setNotes(e.target.value)} />
          </label>
        </div>
        <label>
          Question
          <textarea
            aria-label="Question text"
            className="question-input"
            dir="auto"
            rows={2}
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
          />
        </label>
        <form className="row" onSubmit={search}>
          <label style={{ flex: 1 }}>
            Find passages (words or a passage id; empty: the question)
            <input aria-label="Find passages" dir="auto" value={lookup} onChange={(e) => setLookup(e.target.value)} />
          </label>
          <button type="submit">Find</button>
        </form>
        <div className="stack" aria-label="Passages to tick">
          {shown.map((p) => (
            <label key={p.passage_id} className={`hit${relevant.includes(p.passage_id) ? " relevant" : ""}`} style={{ color: "inherit" }}>
              <span className="hit-meta">
                <input
                  type="checkbox"
                  aria-label={`Answers: ${p.passage_id}`}
                  checked={relevant.includes(p.passage_id)}
                  onChange={() => setRelevant((cur) => toggle(cur, p.passage_id))}
                />
                <span className="mono">{p.passage_id}</span>
                {p.doc_id && <span className="badge">{p.lang}</span>}
                {p.page_start > 0 && (
                  <span>
                    p. {p.page_start}
                    {p.page_end !== p.page_start ? `–${p.page_end}` : ""}
                  </span>
                )}
                <Flags flags={p.flags} />
              </span>
              <PassageText
                text={p.text}
                display={p.display_text}
                lang={p.doc_id ? p.lang : undefined}
                terms={queryTerms(lookup || question)}
              />
            </label>
          ))}
        </div>
        <div className="row">
          <span>
            Ticked: <span className="mono">{relevant.join(", ") || "none"}</span>
          </span>
          <button className="primary" type="button" disabled={busy || problems.length > 0} onClick={save}>
            Save question
          </button>
        </div>
        {problems.length > 0 && (
          <ul className="muted" aria-label="Question problems">
            {problems.map((p) => (
              <li key={p}>{p}</li>
            ))}
          </ul>
        )}
        {saved && <p className="badge good">Saved {saved}.</p>}
        <ErrorBox error={error} />
      </div>
      {data && data.questions.length > 0 && (
        <details>
          <summary>Questions written so far</summary>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Id</th>
                  <th>Category</th>
                  <th>Question</th>
                  <th>Answering passages</th>
                </tr>
              </thead>
              <tbody>
                {data.questions.map((q) => (
                  <tr key={q.qid}>
                    <td className="mono">{q.qid}</td>
                    <td>{q.category}</td>
                    <td dir="auto">{q.question}</td>
                    <td className="mono">{q.relevant.join(" ") || "–"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      )}
    </div>
  );
}
