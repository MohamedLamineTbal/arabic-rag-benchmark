"use client";

import { useEffect, useMemo, useState, type FormEvent } from "react";
import {
  api,
  type CollectionDetail,
  type ConfigInfo,
  type DocumentUpload,
  type Collection,
  type IngestResult,
  type Lang,
  type Pages,
  type Passages,
} from "@/lib/api";
import { filterPassages, uploadMissing } from "@/lib/datasets";
import { queryTerms } from "@/lib/highlight";
import { describeChunking } from "@/lib/labels";
import { ErrorBox } from "./ErrorBox";
import { Flags } from "./Flags";
import { PassageText } from "./PassageText";
import { QuestionWriter, type QuestionSource } from "./QuestionWriter";

type Target = { kind: "config"; name: string } | { kind: "collection"; id: string };
type Tab = "documents" | "pages" | "chunks" | "questions";

const EMPTY_UPLOAD: DocumentUpload = {
  doc_id: "",
  title: "",
  lang: "ar",
  type: "",
  publisher: "",
  source: "",
  license: "",
  date: "",
  pair_id: "",
  notes: "",
};

/** The mark on a required field; the text says what it means. */
function Required() {
  return (
    <span className="required" title="required">
      *<span className="sr-only"> (required)</span>
    </span>
  );
}

function NewCollection({ onCreated }: { onCreated: (c: Collection) => void }) {
  const [id, setId] = useState("");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [error, setError] = useState<unknown>(null);
  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      onCreated(await api.createCollection({ collection_id: id, title, description }));
      setId("");
      setTitle("");
      setDescription("");
    } catch (err) {
      setError(err);
    }
  }
  return (
    <form className="card stack" onSubmit={submit} aria-label="New collection">
      <h2 style={{ margin: 0 }}>New collection</h2>
      <div className="row">
        <label>
          <span>
            Collection id <Required />
          </span>
          <input
            aria-label="Collection id"
            className="mono"
            required
            value={id}
            onChange={(e) => setId(e.target.value)}
            placeholder="e.g. hr_policies"
          />
        </label>
        <label>
          <span>
            Title <Required />
          </span>
          <input aria-label="Collection title" required value={title} onChange={(e) => setTitle(e.target.value)} />
        </label>
        <label style={{ flex: 1 }}>
          Description
          <input value={description} onChange={(e) => setDescription(e.target.value)} />
        </label>
        <button type="submit" disabled={!id || !title}>
          Create collection
        </button>
      </div>
      {(!id || !title) && (
        <p className="hint" data-testid="collection-missing">
          To create it, fill in: {[!id && "Collection id", !title && "Title"].filter(Boolean).join(", ")}.
        </p>
      )}
      <ErrorBox error={error} />
    </form>
  );
}

function UploadForm({ collectionId, onUploaded }: { collectionId: string; onUploaded: () => void }) {
  const [meta, setMeta] = useState<DocumentUpload>(EMPTY_UPLOAD);
  const [file, setFile] = useState<File | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const set = (k: keyof DocumentUpload) => (e: { target: { value: string } }) => setMeta({ ...meta, [k]: e.target.value });
  const missing = uploadMissing(meta, file);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!file || missing.length > 0) return;
    setBusy(true);
    setError(null);
    try {
      await api.upload(collectionId, meta, file);
      setMeta(EMPTY_UPLOAD);
      setFile(null);
      (event.target as HTMLFormElement).reset();
      onUploaded();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="card stack" onSubmit={submit} aria-label="Upload a PDF">
      <h3>Upload a PDF</h3>
      <p className="muted">
        Fields marked <Required /> are required. The file is kept in this collection; the benchmark&apos;s own documents are
        never changed.
      </p>
      <div className="row">
        <label>
          <span>
            PDF <Required />
          </span>
          <input
            aria-label="PDF file"
            type="file"
            required
            accept="application/pdf,.pdf"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          />
        </label>
        <label>
          <span>
            Document id <Required />
          </span>
          <input
            aria-label="Document id"
            className="mono"
            required
            value={meta.doc_id}
            onChange={set("doc_id")}
            placeholder="e.g. leave_policy_ar"
          />
        </label>
        <label style={{ flex: 1 }}>
          <span>
            Title <Required />
          </span>
          <input aria-label="Document title" dir="auto" required value={meta.title} onChange={set("title")} />
        </label>
        <label>
          Language
          <select aria-label="Document language" value={meta.lang} onChange={(e) => setMeta({ ...meta, lang: e.target.value as Lang })}>
            <option value="ar">ar</option>
            <option value="en">en</option>
            <option value="mixed">mixed</option>
          </select>
        </label>
      </div>
      <div className="row">
        <label>
          <span>
            Type <Required />
          </span>
          <input aria-label="Document type" required value={meta.type} onChange={set("type")} placeholder="e.g. policy" />
        </label>
        <label>
          <span>
            Publisher <Required />
          </span>
          <input aria-label="Publisher" required value={meta.publisher} onChange={set("publisher")} />
        </label>
        <label style={{ flex: 1 }}>
          <span>
            Source (URL or note) <Required />
          </span>
          <input aria-label="Source" required value={meta.source} onChange={set("source")} />
        </label>
        <label>
          <span>
            License <Required />
          </span>
          <input
            aria-label="License"
            required
            value={meta.license}
            onChange={set("license")}
            placeholder="e.g. CC-BY-4.0"
          />
        </label>
        <label>
          <span>
            Date <Required />
          </span>
          <input aria-label="Date" type="date" required value={meta.date} onChange={set("date")} />
        </label>
      </div>
      <div className="row">
        <label>
          Pair id (same document in the other language)
          <input value={meta.pair_id ?? ""} onChange={set("pair_id")} />
        </label>
        <label style={{ flex: 1 }}>
          Notes
          <input value={meta.notes ?? ""} onChange={set("notes")} />
        </label>
        <button className="primary" type="submit" disabled={busy || missing.length > 0}>
          Upload
        </button>
      </div>
      {missing.length > 0 && (
        <p className="hint" data-testid="upload-missing">
          To upload, fill in: {missing.join(", ")}.
        </p>
      )}
      <ErrorBox error={error} />
    </form>
  );
}

function PagesView({ collectionId, detail, config }: { collectionId: string; detail: CollectionDetail; config: string }) {
  const [docId, setDocId] = useState(detail.documents[0]?.doc_id ?? "");
  const [pages, setPages] = useState<Pages | null>(null);
  const [error, setError] = useState<unknown>(null);
  const lang = detail.documents.find((d) => d.doc_id === docId)?.lang;
  useEffect(() => {
    if (!docId) return;
    api.pages(collectionId, docId, config).then(setPages).catch(setError);
  }, [collectionId, docId, config]);
  if (!detail.documents.length) return <p className="muted">Upload a document first.</p>;
  return (
    <div className="stack">
      <label>
        Document
        <select aria-label="Document" value={docId} onChange={(e) => setDocId(e.target.value)}>
          {detail.documents.map((d) => (
            <option key={d.doc_id} value={d.doc_id}>
              {d.doc_id}: {d.title}
            </option>
          ))}
        </select>
      </label>
      <ErrorBox error={error} />
      <p className="muted">Text as extracted, before header and footer removal. Flagged pages are shown, never repaired.</p>
      {pages?.pages.map((p) => (
        <article key={p.number} className="card" aria-label={`Page ${p.number}`}>
          <div className="hit-meta">
            <strong>Page {p.number}</strong>
            <Flags flags={p.flags} />
            {p.flags.length === 0 && <span className="badge good">no flags</span>}
            <span className="mono">
              {Object.entries(p.stats)
                .map(([k, v]) => `${k}=${v}`)
                .join(" ")}
            </span>
          </div>
          <PassageText text={p.text || "(no text extracted)"} display={p.display_text || undefined} lang={lang} />
        </article>
      ))}
    </div>
  );
}

function ChunksView({ collectionId, config }: { collectionId: string; config: string }) {
  const [data, setData] = useState<Passages | null>(null);
  const [filter, setFilter] = useState("");
  const [flaggedOnly, setFlaggedOnly] = useState(false);
  const [error, setError] = useState<unknown>(null);
  useEffect(() => {
    api.passages(collectionId, { config }).then(setData).catch(setError);
  }, [collectionId, config]);
  const shown = useMemo(() => {
    const list = filterPassages(data?.passages ?? [], filter);
    return flaggedOnly ? list.filter((p) => p.flags.length > 0) : list;
  }, [data, filter, flaggedOnly]);
  if (error) return <ErrorBox error={error} />;
  if (!data) return <p className="muted">Loading chunks…</p>;
  return (
    <div className="stack">
      <div className="row">
        <span>
          {data.total} chunks, chunking <span className="mono">{data.chunking}</span>
        </span>
        <label style={{ flex: 1 }}>
          Filter
          <input aria-label="Filter chunks" dir="auto" value={filter} onChange={(e) => setFilter(e.target.value)} />
        </label>
        <label style={{ flexDirection: "row", alignItems: "center" }}>
          <input type="checkbox" checked={flaggedOnly} onChange={() => setFlaggedOnly(!flaggedOnly)} /> flagged only
        </label>
      </div>
      {shown.map((p) => (
        <article key={p.passage_id} className="hit">
          <div className="hit-meta">
            <span className="mono">{p.passage_id}</span>
            <span className="badge">{p.lang}</span>
            <span>
              p. {p.page_start}
              {p.page_end !== p.page_start ? `–${p.page_end}` : ""}
            </span>
            <Flags flags={p.flags} />
          </div>
          <PassageText text={p.text} display={p.display_text} lang={p.lang} terms={queryTerms(filter)} collapsible />
        </article>
      ))}
    </div>
  );
}

function CollectionPanel({ collectionId, configs }: { collectionId: string; configs: ConfigInfo[] }) {
  const served = configs.find((c) => c.served)?.name ?? configs[0]?.name ?? "";
  const [config, setConfig] = useState(served);
  const [tab, setTab] = useState<Tab>("documents");
  const [detail, setDetail] = useState<CollectionDetail | null>(null);
  const [ingest, setIngest] = useState<IngestResult | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    api.collection(collectionId, config).then(setDetail).catch(setError);
  }, [collectionId, config, version]);

  const source: QuestionSource = useMemo(
    () => ({
      label: `the questions file of collection ${collectionId}`,
      load: () => api.collectionQuestions(collectionId, config),
      find: async (text) => filterPassages((await api.passages(collectionId, { config })).passages, text),
      save: (body) => api.saveCollectionQuestion(collectionId, body, config),
    }),
    [collectionId, config],
  );

  function onUploaded() {
    setIngest(null); // it counted the documents before this one
    setVersion((v) => v + 1);
  }

  async function runIngest() {
    setBusy(true);
    setError(null);
    try {
      setIngest(await api.ingest(collectionId, config));
      setVersion((v) => v + 1);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  if (!detail) return error ? <ErrorBox error={error} /> : <p className="muted">Loading collection…</p>;
  const tabs: Tab[] = ["documents", "pages", "chunks", "questions"];
  return (
    <section className="stack" aria-label={`Collection ${collectionId}`}>
      <div className="row">
        <h2 style={{ margin: 0 }}>{detail.collection.title}</h2>
        <span className="muted">{detail.collection.description}</span>
      </div>
      <div className="row">
        <label>
          Process with the settings of config (text extraction, cleaning, chunking)
          <select aria-label="Settings config" value={config} onChange={(e) => setConfig(e.target.value)}>
            {configs.filter((c) => c.valid).map((c) => (
              <option key={c.name}>{c.name}</option>
            ))}
          </select>
        </label>
        <span className={`badge ${detail.ingested && !detail.outdated ? "good" : "warn"}`} title={detail.chunking}>
          {detail.outdated
            ? "new documents not processed yet: press Ingest"
            : `${detail.ingested ? "processed" : "not processed yet"} into ${describeChunking(detail.chunking)}`}
        </span>
        <button type="button" onClick={runIngest} disabled={busy || detail.documents.length === 0}>
          {busy ? "Ingesting…" : "Ingest"}
        </button>
      </div>
      {detail.documents.length === 0 && (
        <p className="hint" data-testid="ingest-hint">
          Upload a PDF below; then Ingest extracts its text and cuts it into chunks.
        </p>
      )}
      <ErrorBox error={error} />
      {ingest && (
        <p className="badge good">
          Ingested {ingest.passages} passages from {ingest.documents.length} documents.
        </p>
      )}
      <div className="row" role="tablist">
        {tabs.map((t) => (
          <button key={t} type="button" role="tab" aria-selected={tab === t} className={tab === t ? "primary" : ""} onClick={() => setTab(t)}>
            {t}
          </button>
        ))}
      </div>
      {tab === "documents" && (
        <div className="stack">
          <div className="table-wrap">
            <table aria-label="Documents">
              <thead>
                <tr>
                  <th>Id</th>
                  <th>Title</th>
                  <th>Lang</th>
                  <th>Publisher</th>
                  <th>License</th>
                  <th>Date</th>
                  <th>Source</th>
                </tr>
              </thead>
              <tbody>
                {detail.documents.map((d) => (
                  <tr key={d.doc_id}>
                    <td className="mono">{d.doc_id}</td>
                    <td dir="auto">{d.title}</td>
                    <td>{d.lang}</td>
                    <td>{d.publisher}</td>
                    <td>{d.license}</td>
                    <td>{d.date}</td>
                    <td style={{ overflowWrap: "anywhere" }}>{d.url}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {detail.documents.length === 0 && <p className="muted">No documents yet.</p>}
          <UploadForm collectionId={collectionId} onUploaded={onUploaded} />
          {detail.report_md && (
            <details>
              <summary>Last ingestion report</summary>
              <pre className="card" style={{ whiteSpace: "pre-wrap" }} dir="auto">
                {detail.report_md}
              </pre>
            </details>
          )}
        </div>
      )}
      {tab === "pages" && <PagesView collectionId={collectionId} detail={detail} config={config} />}
      {tab === "chunks" &&
        (detail.ingested ? <ChunksView key={version} collectionId={collectionId} config={config} /> : <p className="notice">Ingest the collection first.</p>)}
      {tab === "questions" &&
        (detail.ingested ? <QuestionWriter key={`${config}-${version}`} source={source} /> : <p className="notice">Ingest the collection first: questions point at its chunks.</p>)}
    </section>
  );
}

function ConfigQuestions({ config }: { config: ConfigInfo }) {
  const source: QuestionSource = useMemo(
    () => ({
      label: `the benchmark questions file of ${config.name}`,
      load: () => api.configQuestions(config.name),
      find: async (text) => {
        const res = await api.search({ query: text, config: config.name, k: 20 });
        const seen = new Map<string, (typeof res.results)[string][number]["passage"]>();
        for (const hits of Object.values(res.results)) for (const h of hits) seen.set(h.passage.passage_id, h.passage);
        return [...seen.values()];
      },
      save: (body) => api.saveConfigQuestion(config.name, body),
    }),
    [config.name],
  );
  if (!config.ingested) return <p className="notice">Config {config.name} is not ingested yet.</p>;
  return (
    <section className="stack" aria-label={`Benchmark questions of ${config.name}`}>
      <h2 style={{ margin: 0 }}>Benchmark questions ({config.name})</h2>
      <p className="muted">Passages are found with the config&apos;s search; tick only the ones that answer the question.</p>
      <QuestionWriter source={source} />
    </section>
  );
}

export function Datasets() {
  const [configs, setConfigs] = useState<ConfigInfo[]>([]);
  const [collections, setCollections] = useState<Collection[]>([]);
  const [target, setTarget] = useState<Target | null>(null);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    Promise.all([api.configs(), api.collections()])
      .then(([cfgs, cols]) => {
        setConfigs(cfgs);
        setCollections(cols);
        const first = cols[0];
        setTarget(first ? { kind: "collection", id: first.collection_id } : { kind: "config", name: cfgs.find((c) => c.served)?.name ?? "" });
      })
      .catch(setError);
  }, []);

  const value = target ? (target.kind === "config" ? `config:${target.name}` : `collection:${target.id}`) : "";
  function choose(v: string) {
    const [kind, name] = v.split(/:(.*)/s) as [string, string];
    setTarget(kind === "config" ? { kind: "config", name } : { kind: "collection", id: name });
  }

  return (
    <div className="stack">
      <ErrorBox error={error} />
      <div className="row">
        <label>
          Dataset
          <select aria-label="Dataset" value={value} onChange={(e) => choose(e.target.value)}>
            <optgroup label="Collections">
              {collections.map((c) => (
                <option key={c.collection_id} value={`collection:${c.collection_id}`}>
                  {c.title} ({c.collection_id})
                </option>
              ))}
            </optgroup>
            <optgroup label="Benchmark questions">
              {configs.filter((c) => c.valid).map((c) => (
                <option key={c.name} value={`config:${c.name}`}>
                  {c.name}
                </option>
              ))}
            </optgroup>
          </select>
        </label>
      </div>
      <NewCollection
        onCreated={(c) => {
          setCollections((cur) => [...cur, c]);
          setTarget({ kind: "collection", id: c.collection_id });
        }}
      />
      {target?.kind === "collection" && <CollectionPanel key={target.id} collectionId={target.id} configs={configs} />}
      {target?.kind === "config" && configs.find((c) => c.name === target.name) && (
        <ConfigQuestions key={target.name} config={configs.find((c) => c.name === target.name)!} />
      )}
    </div>
  );
}
