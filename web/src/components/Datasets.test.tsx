import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { vi } from "vitest";
import type { CollectionDetail, ConfigInfo, Passages, Questions } from "@/lib/api";
import { Datasets } from "./Datasets";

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

describe("Datasets", () => {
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
