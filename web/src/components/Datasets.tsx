"use client";

import { useCallback, useEffect, useMemo, useState, type FormEvent, type ReactNode } from "react";
import { useAddress, writeAddress } from "@/lib/address";
import {
  api,
  type CollectionDetail,
  type ConfigInfo,
  type DocumentInfo,
  type DocumentUpload,
  type Collection,
  type IngestResult,
  type Lang,
  type Page,
  type Passages,
} from "@/lib/api";
import { filterPassages, uploadMissing } from "@/lib/datasets";
import { queryTerms } from "@/lib/highlight";
import { describeChunking } from "@/lib/labels";
import { ErrorBox } from "./ErrorBox";
import { Flags } from "./Flags";
import { Markdown } from "./Markdown";
import { PassageText } from "./PassageText";
import { QuestionWriter, type QuestionSource } from "./QuestionWriter";

/** What the page's address holds: one dataset (a config or a collection), a document and a page of it. */
type Choice = "config" | "collection" | "doc" | "page";
const writeChoices = writeAddress<Choice>;
const useChoices = useAddress<Choice>;

const TABS = ["documents", "pages", "chunks", "questions"] as const;
type Tab = (typeof TABS)[number];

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

function TabRow({ tab, onTab }: { tab: Tab; onTab: (t: Tab) => void }) {
  return (
    <div className="row" role="tablist">
      {TABS.map((t) => (
        <button key={t} type="button" role="tab" aria-selected={tab === t} className={tab === t ? "primary" : ""} onClick={() => onTab(t)}>
          {t}
        </button>
      ))}
    </div>
  );
}

/** A tab that loads when first opened, then is only hidden, so what a person typed in it is not lost. */
function KeptTab({ shown, children }: { shown: boolean; children: ReactNode }) {
  const [opened, setOpened] = useState(shown);
  if (shown && !opened) setOpened(true);
  return opened && <div hidden={!shown}>{children}</div>;
}

function DocumentsTable({ documents }: { documents: DocumentInfo[] }) {
  return (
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
          {documents.map((d) => (
            <tr key={d.doc_id}>
              <td className="mono">{d.doc_id}</td>
              <td dir="auto">{d.title}</td>
              <td>{d.lang}</td>
              <td>{d.publisher}</td>
              <td>{d.license || "–"}</td>
              <td>{d.date || "–"}</td>
              <td style={{ overflowWrap: "anywhere" }}>{d.url}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** The document in the address, or the first one. */
function useDocId(documents: DocumentInfo[]): string {
  return useChoices()("doc") || (documents[0]?.doc_id ?? "");
}

function DocumentPicker({ documents }: { documents: DocumentInfo[] }) {
  const docId = useDocId(documents);
  return (
    <label>
      Document
      <select aria-label="Document" value={docId} onChange={(e) => writeChoices({ doc: e.target.value, page: "" })}>
        {!documents.some((d) => d.doc_id === docId) && <option value={docId}>{docId}: not in this dataset</option>}
        {documents.map((d) => (
          <option key={d.doc_id} value={d.doc_id}>
            {d.doc_id}: {d.title}
          </option>
        ))}
      </select>
    </label>
  );
}

/** A document's pages; the page named in the address is scrolled to. `pdfUrl` adds a link to each page of the PDF. */
function PagesView({
  documents,
  load,
  pdfUrl,
}: {
  documents: DocumentInfo[];
  load: (docId: string) => Promise<{ doc_id: string; pages: Page[] }>;
  pdfUrl?: (docId: string) => string;
}) {
  const docId = useDocId(documents);
  const page = Number(useChoices()("page"));
  const [loaded, setLoaded] = useState<{ doc_id: string; pages: Page[] } | null>(null);
  const [error, setError] = useState<unknown>(null);
  const lang = documents.find((d) => d.doc_id === docId)?.lang;
  const pages = loaded?.doc_id === docId ? loaded.pages : null;
  useEffect(() => {
    if (!docId) return;
    let current = true; // a slower answer for an earlier document is dropped
    load(docId)
      .then((p) => {
        if (!current) return;
        setLoaded(p);
        setError(null);
      })
      .catch((err) => current && setError(err));
    return () => {
      current = false;
    };
  }, [docId, load]);
  useEffect(() => {
    if (pages && page) document.getElementById(`page-${page}`)?.scrollIntoView();
  }, [pages, page]);
  if (!documents.length) return <p className="muted">Upload a document first.</p>;
  return (
    <div className="stack">
      <DocumentPicker documents={documents} />
      <ErrorBox error={error} />
      <p className="muted">Text as extracted, before header and footer removal. Flagged pages are shown, never repaired.</p>
      {!pages && !error && <p className="muted">Loading pages…</p>}
      {pages && page > pages.length && (
        <p className="notice">
          This document has {pages.length} pages, so there is no page {page}.
        </p>
      )}
      {pages?.map((p) => (
        <article
          key={p.number}
          id={`page-${p.number}`}
          className="card"
          aria-label={`Page ${p.number}`}
          aria-current={p.number === page || undefined}
        >
          <div className="hit-meta">
            <strong>Page {p.number}</strong>
            <Flags flags={p.flags} />
            {p.flags.length === 0 && <span className="badge good">no flags</span>}
            <span className="mono">
              {Object.entries(p.stats)
                .map(([k, v]) => `${k}=${v}`)
                .join(" ")}
            </span>
            {pdfUrl && (
              <a href={`${pdfUrl(docId)}#page=${p.number}`} target="_blank" rel="noopener">
                Open the PDF at this page
              </a>
            )}
          </div>
          <PassageText text={p.text || "(no text extracted)"} display={p.display_text || undefined} lang={lang} />
        </article>
      ))}
    </div>
  );
}

type Chunks = Pick<Passages, "chunking" | "total" | "passages">;

function ChunksView({ load }: { load: () => Promise<Chunks> }) {
  const [data, setData] = useState<Chunks | null>(null);
  const [filter, setFilter] = useState("");
  const [flaggedOnly, setFlaggedOnly] = useState(false);
  const [error, setError] = useState<unknown>(null);
  useEffect(() => {
    load().then(setData).catch(setError);
  }, [load]);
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
  const [tab, setTab] = useState<Tab>(useChoices()("doc") ? "pages" : "documents");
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

  const loadPages = useCallback((docId: string) => api.pages(collectionId, docId, config), [collectionId, config]);
  const loadChunks = useCallback(() => api.passages(collectionId, { config }), [collectionId, config]);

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
      <TabRow tab={tab} onTab={setTab} />
      {tab === "documents" && (
        <div className="stack">
          <DocumentsTable documents={detail.documents} />
          {detail.documents.length === 0 && <p className="muted">No documents yet.</p>}
          <UploadForm collectionId={collectionId} onUploaded={onUploaded} />
          {detail.report_md && (
            <details>
              <summary>Last ingestion report</summary>
              <Markdown text={detail.report_md} />
            </details>
          )}
        </div>
      )}
      {tab === "pages" && <PagesView documents={detail.documents} load={loadPages} />}
      {tab === "chunks" &&
        (detail.ingested ? <ChunksView key={version} load={loadChunks} /> : <p className="notice">Ingest the collection first.</p>)}
      {tab === "questions" && !detail.ingested && (
        <p className="notice">Ingest the collection first: questions point at its chunks.</p>
      )}
      {detail.ingested && (
        <KeptTab shown={tab === "questions"}>
          <QuestionWriter key={`${config}-${version}`} source={source} />
        </KeptTab>
      )}
    </section>
  );
}

function ConfigQuestions({ name }: { name: string }) {
  const source: QuestionSource = useMemo(
    () => ({
      label: `the benchmark questions file of ${name}`,
      load: () => api.configQuestions(name),
      find: async (text) => {
        const res = await api.search({ query: text, config: name, k: 20 });
        const seen = new Map<string, (typeof res.results)[string][number]["passage"]>();
        for (const hits of Object.values(res.results)) for (const h of hits) seen.set(h.passage.passage_id, h.passage);
        return [...seen.values()];
      },
      save: (body) => api.saveConfigQuestion(name, body),
    }),
    [name],
  );
  return (
    <div className="stack">
      <p className="muted">Passages are found with the config&apos;s search; tick only the ones that answer the question.</p>
      <QuestionWriter source={source} />
    </div>
  );
}

/** One document's chunks at a time: the whole benchmark at once is too much for a page. */
function ConfigChunks({ name, documents }: { name: string; documents: DocumentInfo[] }) {
  const docId = useDocId(documents);
  const load = useCallback(() => api.configPassages(name, docId), [name, docId]);
  return (
    <div className="stack">
      <DocumentPicker documents={documents} />
      <ChunksView key={docId} load={load} />
    </div>
  );
}

/** The documents a config evaluates on. They are read-only: nothing here uploads or ingests. */
function BenchmarkPanel({ name, ingested }: { name: string; ingested: boolean }) {
  const [tab, setTab] = useState<Tab>(useChoices()("doc") ? "pages" : "documents");
  const [documents, setDocuments] = useState<DocumentInfo[] | null>(null);
  const [error, setError] = useState<unknown>(null);
  useEffect(() => {
    api.configDocuments(name).then(setDocuments).catch(setError);
  }, [name]);
  const loadPages = useCallback((docId: string) => api.configPages(name, docId), [name]);
  const pdfUrl = useCallback((docId: string) => api.configPdfUrl(name, docId), [name]);
  if (error) return <ErrorBox error={error} />;
  if (!documents) return <p className="muted">Loading documents…</p>;
  return (
    <section className="stack" aria-label={`Benchmark ${name}`}>
      <h2 style={{ margin: 0 }}>Benchmark ({name})</h2>
      <TabRow tab={tab} onTab={setTab} />
      {documents.length === 0 && tab !== "questions" && <p className="muted">This config lists no documents.</p>}
      {tab === "documents" && documents.length > 0 && <DocumentsTable documents={documents} />}
      {tab === "pages" && documents.length > 0 && <PagesView documents={documents} load={loadPages} pdfUrl={pdfUrl} />}
      {(tab === "chunks" || tab === "questions") && !ingested && (
        <p className="notice">
          Config {name} has no chunks yet. Make them with{" "}
          <code>uv run arag ingest -c configs/{name}.yaml</code>, then reload this page.
        </p>
      )}
      {tab === "chunks" && ingested && documents.length > 0 && <ConfigChunks name={name} documents={documents} />}
      {ingested && (
        <KeptTab shown={tab === "questions"}>
          <ConfigQuestions name={name} />
        </KeptTab>
      )}
    </section>
  );
}

export function Datasets() {
  const choice = useChoices();
  const config = choice("config");
  const collection = choice("collection");
  const doc = choice("doc");
  const [configs, setConfigs] = useState<ConfigInfo[]>([]);
  const [collections, setCollections] = useState<Collection[]>([]);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    Promise.all([api.configs(), api.collections()])
      .then(([cfgs, cols]) => {
        setConfigs(cfgs);
        setCollections(cols);
      })
      .catch(setError);
  }, []);

  // An address without a dataset gets one; a document alone is a benchmark document.
  useEffect(() => {
    if (!configs.length || config || collection) return;
    const first = collections[0];
    if (first && !doc) writeChoices({ collection: first.collection_id });
    else writeChoices({ config: configs.find((c) => c.served)?.name });
  }, [configs, collections, config, collection, doc]);

  function choose(value: string) {
    const [kind, name] = value.split(/:(.*)/s) as ["config" | "collection", string];
    writeChoices({ config: "", collection: "", doc: "", page: "", [kind]: name });
  }

  const selected = config ? `config:${config}` : `collection:${collection}`;
  const known = config ? configs.some((c) => c.name === config) : collections.some((c) => c.collection_id === collection);
  return (
    <div className="stack">
      <ErrorBox error={error} />
      <div className="row">
        <label>
          Dataset
          <select
            aria-label="Dataset"
            value={selected}
            onChange={(e) => choose(e.target.value)}
          >
            {!known && <option value={selected}>{config || collection || "…"}</option>}
            <optgroup label="Collections">
              {collections.map((c) => (
                <option key={c.collection_id} value={`collection:${c.collection_id}`}>
                  {c.title} ({c.collection_id})
                </option>
              ))}
            </optgroup>
            <optgroup label="Benchmark">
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
          choose(`collection:${c.collection_id}`);
        }}
      />
      {configs.length > 0 && config && (
        <BenchmarkPanel key={config} name={config} ingested={configs.find((c) => c.name === config)?.ingested ?? false} />
      )}
      {configs.length > 0 && !config && collection && (
        <CollectionPanel key={collection} collectionId={collection} configs={configs} />
      )}
    </div>
  );
}
