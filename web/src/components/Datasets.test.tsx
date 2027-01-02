import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { vi } from "vitest";
import type { CollectionDetail, ConfigInfo, Passages, Questions } from "@/lib/api";
import { Datasets } from "./Datasets";

vi.mock("next/navigation", () => import("@/test/navigation"));

const open = (search: string) => window.history.replaceState(null, "", `/datasets${search}`);
const address = () => Object.fromEntries(new URLSearchParams(window.location.search));

const configs: ConfigInfo[] = [
  {
    name: "default",
    served: true,
    valid: true,
    error: null,
    ingested: true,
    chunking: "sentences-300-50-400",
    baseline: "bm25",
    systems: [{ name: "bm25", retriever: "bm25", dense_model: null, available: true }],
  },
];

const detail: CollectionDetail = {
  collection: { collection_id: "hr", title: "HR policies", description: "", created_at: "2026-12-09" },
  documents: [
    {
      doc_id: "leave_ar",
      file: "leave_ar.pdf",
      type: "policy",
      lang: "ar",
      pair_id: null,
      publisher: "HR",
      title: "سياسة الإجازات",
      url: "https://example.org/leave.pdf",
      sha256: "a".repeat(64),
      notes: "",
      license: "CC-BY-4.0",
      date: "2026-01-31",
    },
  ],
  chunking: "sentences-300-50-400",
  ingested: true,
  outdated: false,
  report_md: "# Ingestion report",
};

const passages: Passages = {
  collection_id: "hr",
  chunking: "sentences-300-50-400",
  total: 2,
  passages: [
    { passage_id: "leave_ar-0000", doc_id: "leave_ar", lang: "ar", page_start: 1, page_end: 1, text: "يحق للعامل إجازة سنوية", flags: [] },
    { passage_id: "leave_ar-0001", doc_id: "leave_ar", lang: "ar", page_start: 2, page_end: 2, text: "ساعات العمل", flags: ["reversed"] },
  ],
};

const questions: Questions = { questions: [], problems: [], category_counts: {}, next_qid: "q001" };

function backend() {
  const posts: { url: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
      if (init?.method === "POST") {
        posts.push({ url, body: JSON.parse(String(init.body)) });
        return json({ qid: "q001", question: "x", category: "simple_ar", relevant: [], notes: "" }, 201);
      }
      if (url.endsWith("/configs")) return json(configs);
      if (url.endsWith("/collections")) return json([detail.collection]);
      if (url.includes("/passages")) return json(passages);
      if (url.includes("/questions")) return json(questions);
      if (url.includes("/collections/hr")) return json(detail);
      return json({ detail: "not found" }, 404);
    }),
  );
  return posts;
}

/** A benchmark of two documents; the second has three pages. `hold` delays the answer for one document. */
function benchmark({ ingested = true, hold }: { ingested?: boolean; hold?: { docId: string; until: Promise<void> } } = {}) {
  const urls: string[] = [];
  const doc = detail.documents[0]!;
  const documents = [
    { ...doc, doc_id: "law_ar", title: "نظام العمل", license: "", date: "" },
    { ...doc, doc_id: "report_en", title: "Board report", lang: "en" as const },
  ];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
      urls.push(url);
      const docId = /documents\/([^/]+)\//.exec(url)?.[1] ?? "";
      if (hold && docId === hold.docId) await hold.until;
      if (url.endsWith("/configs")) return json([{ ...configs[0], ingested }]);
      if (url.endsWith("/collections")) return json([]);
      if (url.includes("/configs/gone/")) return json({ detail: "no config 'gone'" }, 404);
      if (url.endsWith("/documents")) return json(documents);
      if (docId === "nope") return json({ detail: "no document 'nope' in config 'default'" }, 404);
      if (url.endsWith("/pages")) {
        const pages = [1, 2, 3].map((number) => ({ number, text: `${docId} text ${number}`, flags: [], stats: {} }));
        return json({ config: "default", doc_id: docId, pages });
      }
      if (url.endsWith("/passages")) {
        return json({ ...passages, config: "default", doc_id: docId, passages: [{ ...passages.passages[0], passage_id: `${docId}-0000` }] });
      }
      if (url.endsWith("/questions")) return json(questions);
      return json({ detail: "not found" }, 404);
    }),
  );
  return urls;
}

describe("Datasets, benchmark documents", () => {
  const scrolledTo: string[] = [];
  beforeEach(() => {
    open("");
    scrolledTo.length = 0;
    Element.prototype.scrollIntoView = function (this: Element) {
      scrolledTo.push(this.id);
    };
  });
  afterEach(() => vi.unstubAllGlobals());

  it("opens on the benchmark's documents when there is no collection, without upload or ingest", async () => {
    benchmark();
    render(<Datasets />);
    const table = await screen.findByRole("table", { name: "Documents" });
    expect(within(table).getByText("نظام العمل")).toBeInTheDocument();
    expect(within(table).getAllByText("–")).toHaveLength(2); // no license or date recorded
    expect(address()).toEqual({ config: "default" });
    expect(screen.queryByRole("button", { name: "Ingest" })).toBeNull();
    expect(screen.queryByRole("form", { name: "Upload a PDF" })).toBeNull();
  });

  it("opens a linked document at its page, with a link to that page of the PDF", async () => {
    open("?doc=report_en&page=2"); // as in a link from Reports, which names no config
    benchmark();
    render(<Datasets />);
    const page = await screen.findByRole("article", { name: "Page 2" });
    expect(page).toHaveTextContent("report_en text 2");
    expect(page).toHaveAttribute("aria-current", "true");
    expect(scrolledTo.at(-1)).toBe("page-2");
    expect(within(page).getByRole("link", { name: "Open the PDF at this page" })).toHaveAttribute(
      "href",
      "/api/configs/default/documents/report_en/pdf#page=2",
    );
    expect(address()).toEqual({ config: "default", doc: "report_en", page: "2" });
  });

  it("keeps the chosen document in the address and for its chunks, loading one document at a time", async () => {
    open("?config=default&doc=report_en&page=2");
    const urls = benchmark();
    render(<Datasets />);
    fireEvent.change(await screen.findByLabelText("Document"), { target: { value: "law_ar" } });
    expect(await screen.findByText("law_ar text 1")).toBeInTheDocument();
    expect(screen.queryByText("report_en text 1")).toBeNull();
    expect(address()).toEqual({ config: "default", doc: "law_ar" });
    fireEvent.click(screen.getByRole("tab", { name: "chunks" }));
    expect(await screen.findByText("law_ar-0000")).toBeInTheDocument();
    expect(urls.filter((u) => u.endsWith("/passages"))).toEqual(["/api/configs/default/documents/law_ar/passages"]);
  });

  it("ignores a slow answer for a document that is no longer chosen", async () => {
    open("?config=default&doc=report_en");
    let release = () => {};
    benchmark({ hold: { docId: "report_en", until: new Promise((resolve) => (release = resolve)) } });
    render(<Datasets />);
    fireEvent.change(await screen.findByLabelText("Document"), { target: { value: "law_ar" } });
    await screen.findByText("law_ar text 1");
    release();
    await new Promise((resolve) => setTimeout(resolve, 20));
    expect(screen.getByText("law_ar text 1")).toBeInTheDocument();
  });

  it("says when the address names a page, document or config that does not exist", async () => {
    open("?config=default&doc=report_en&page=9");
    benchmark();
    const { unmount } = render(<Datasets />);
    expect(await screen.findByText(/has 3 pages, so there is no page 9/)).toBeInTheDocument();
    unmount();
    open("?config=default&doc=nope");
    const second = render(<Datasets />);
    expect(await screen.findByText(/no document 'nope'/)).toBeInTheDocument();
    expect(screen.getByLabelText("Document")).toHaveDisplayValue("nope: not in this dataset");
    second.unmount();
    open("?config=gone");
    render(<Datasets />);
    expect(await screen.findByText(/no config 'gone'/)).toBeInTheDocument();
    expect(screen.getByLabelText("Dataset")).toHaveDisplayValue("gone");
  });

  it("keeps a question being written while other tabs are open", async () => {
    benchmark();
    render(<Datasets />);
    fireEvent.click(await screen.findByRole("tab", { name: "questions" }));
    fireEvent.change(screen.getByLabelText("Question text"), { target: { value: "كم مدة الإجازة؟" } });
    fireEvent.click(screen.getByRole("tab", { name: "pages" }));
    expect(await screen.findByText("law_ar text 1")).toBeVisible();
    expect(screen.queryByRole("textbox", { name: "Question text" })).toBeNull(); // out of sight on the other tabs
    fireEvent.click(screen.getByRole("tab", { name: "questions" }));
    expect(screen.getByRole("textbox", { name: "Question text" })).toHaveValue("كم مدة الإجازة؟");
  });

  it("shows the pages of a config that is not ingested, and says how to make its chunks", async () => {
    benchmark({ ingested: false });
    render(<Datasets />);
    fireEvent.click(await screen.findByRole("tab", { name: "pages" }));
    expect(await screen.findByText("law_ar text 1")).toBeInTheDocument();
    for (const name of ["chunks", "questions"]) {
      fireEvent.click(screen.getByRole("tab", { name }));
      expect(screen.getByText("uv run arag ingest -c configs/default.yaml")).toBeInTheDocument();
    }
  });
});

describe("Datasets", () => {
  beforeEach(() => open(""));
  afterEach(() => vi.unstubAllGlobals());

  it("shows a collection's documents with their provenance and asks for source, license and date", async () => {
    backend();
    render(<Datasets />);
    expect(await screen.findByText("سياسة الإجازات")).toHaveAttribute("dir", "auto");
    expect(screen.getByText("CC-BY-4.0")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Upload" })).toBeDisabled();
    expect(screen.getByTestId("upload-missing")).toHaveTextContent(
      "To upload, fill in: PDF file, Document id, Title, Type, Publisher, Source, License, Date.",
    );
    fireEvent.change(screen.getByLabelText("Document id"), { target: { value: "leave_en" } });
    expect(screen.getByTestId("upload-missing")).not.toHaveTextContent("Document id");
    expect(screen.getByLabelText("License")).toBeRequired();
    expect(screen.queryByTestId("ingest-hint")).toBeNull();
  });

  it("says why a new collection cannot be created or ingested yet", async () => {
    backend();
    render(<Datasets />);
    await screen.findByText("سياسة الإجازات");
    expect(screen.getByRole("button", { name: "Create collection" })).toBeDisabled();
    expect(screen.getByTestId("collection-missing")).toHaveTextContent("Collection id, Title");
    fireEvent.change(screen.getByLabelText("Collection id"), { target: { value: "finance" } });
    expect(screen.getByTestId("collection-missing")).toHaveTextContent("fill in: Title.");
  });

  it("warns after an upload that the new document is not processed, until the next ingest", async () => {
    let outdated = false;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        const json = (body: unknown) => new Response(JSON.stringify(body));
        if (init?.method === "POST") {
          outdated = url.endsWith("/documents");
          return json(outdated ? detail.documents[0] : { passages: 2, documents: detail.documents });
        }
        if (url.endsWith("/configs")) return json(configs);
        if (url.endsWith("/collections")) return json([detail.collection]);
        return json({ ...detail, outdated });
      }),
    );
    render(<Datasets />);
    fireEvent.click(await screen.findByRole("button", { name: "Ingest" }));
    expect(await screen.findByText(/^Ingested 2 passages/)).toBeInTheDocument();
    expect(screen.queryByText(/new documents not processed yet/)).not.toBeInTheDocument();

    const file = new File(["%PDF-"], "leave_en.pdf", { type: "application/pdf" });
    fireEvent.change(screen.getByLabelText("PDF file"), { target: { files: [file] } });
    const typed = {
      "Document id": "leave_en",
      "Document title": "Leave",
      "Document type": "policy",
      Publisher: "HR",
      Source: "https://example.org",
      License: "CC-BY-4.0",
      Date: "2026-01-31",
    };
    for (const [label, value] of Object.entries(typed)) {
      fireEvent.change(screen.getByLabelText(label), { target: { value } });
    }
    expect(screen.getByRole("button", { name: "Upload" })).toBeEnabled();
    // submitted directly: jsdom's own check of a required file input does not see a file set by a test
    fireEvent.submit(screen.getByRole("form", { name: "Upload a PDF" }));
    expect(await screen.findByText("new documents not processed yet: press Ingest")).toHaveClass("warn");
    expect(screen.queryByText(/^Ingested 2 passages/)).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Ingest" }));
    await waitFor(() => expect(screen.queryByText(/new documents not processed yet/)).not.toBeInTheDocument());
  });

  it("shows chunks with their flags", async () => {
    backend();
    render(<Datasets />);
    fireEvent.click(await screen.findByRole("tab", { name: "chunks" }));
    expect(await screen.findByText("ساعات العمل")).toHaveAttribute("dir", "rtl");
    expect(screen.getByText("reversed")).toBeInTheDocument();
  });

  it("keeps a collection's question and its ticked passages while other tabs are open", async () => {
    backend();
    render(<Datasets />);
    fireEvent.click(await screen.findByRole("tab", { name: "questions" }));
    fireEvent.change(screen.getByLabelText("Question text"), { target: { value: "إجازة" } });
    fireEvent.click(screen.getByRole("button", { name: "Find" }));
    fireEvent.click(await screen.findByLabelText("Answers: leave_ar-0000"));
    fireEvent.click(screen.getByRole("tab", { name: "chunks" }));
    await screen.findByLabelText("Filter chunks");
    fireEvent.click(screen.getByRole("tab", { name: "questions" }));
    expect(screen.getByRole("textbox", { name: "Question text" })).toHaveValue("إجازة");
    expect(screen.getByRole("checkbox", { name: "Answers: leave_ar-0000" })).toBeChecked();
  });

  it("saves exactly the question the person typed and the passages they ticked", async () => {
    const posts = backend();
    render(<Datasets />);
    fireEvent.click(await screen.findByRole("tab", { name: "questions" }));
    await waitFor(() => expect(screen.getByLabelText("Question id")).toHaveValue("q001"));
    fireEvent.change(screen.getByLabelText("Question text"), { target: { value: "كم مدة الإجازة السنوية؟" } });
    fireEvent.change(screen.getByLabelText("Category"), { target: { value: "simple_ar" } });
    fireEvent.change(screen.getByLabelText("Find passages"), { target: { value: "إجازة" } });
    fireEvent.click(screen.getByRole("button", { name: "Find" }));
    const save = screen.getByRole("button", { name: "Save question" });
    expect(save).toBeDisabled();
    fireEvent.click(await screen.findByLabelText("Answers: leave_ar-0000"));
    expect(screen.queryByLabelText("Answers: leave_ar-0001")).toBeNull();
    fireEvent.click(save);
    await waitFor(() => expect(posts).toHaveLength(1));
    expect(posts[0]?.url).toBe("/api/collections/hr/questions?config=default");
    expect(posts[0]?.body).toEqual({
      qid: "q001",
      question: "كم مدة الإجازة السنوية؟",
      category: "simple_ar",
      relevant: ["leave_ar-0000"],
      notes: "",
    });
    expect(await screen.findByText("Saved q001.")).toBeInTheDocument();
  });
});
