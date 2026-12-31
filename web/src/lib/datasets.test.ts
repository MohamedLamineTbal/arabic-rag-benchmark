import type { DocumentUpload } from "./api";
import { filterPassages, questionBody, questionProblems, toggle, uploadMissing } from "./datasets";

const passages = [
  { passage_id: "a-0001", text: "يحق للعامل إجازة سنوية" },
  { passage_id: "b-0002", text: "Annual leave of 21 days" },
];

describe("filterPassages", () => {
  it("matches every typed word in the text or the id", () => {
    expect(filterPassages(passages, "إجازة").map((p) => p.passage_id)).toEqual(["a-0001"]);
    expect(filterPassages(passages, "annual 21").map((p) => p.passage_id)).toEqual(["b-0002"]);
    expect(filterPassages(passages, "b-0002")).toHaveLength(1);
    expect(filterPassages(passages, "  ")).toHaveLength(2);
  });

  it("finds a repaired word by the spelling shown and by the extracted one", () => {
    const swapped = [{ passage_id: "c-0003", text: "مدة اإلجازة", display_text: "مدة الإجازة" }];
    expect(filterPassages(swapped, "الإجازة")).toHaveLength(1);
    expect(filterPassages(swapped, "اإلجازة")).toHaveLength(1);
    expect(filterPassages(swapped, "الراتب")).toHaveLength(0);
  });
});

describe("questionProblems", () => {
  it("needs a question, a category and ticked passages", () => {
    expect(questionProblems({ question: "", category: "", relevant: [] })).toHaveLength(2);
    expect(questionProblems({ question: "x", category: "simple_ar", relevant: [] })[0]).toContain("Tick");
    expect(questionProblems({ question: "x", category: "simple_ar", relevant: ["a"] })).toEqual([]);
  });
  it("keeps no_answer questions without passages", () => {
    expect(questionProblems({ question: "x", category: "no_answer", relevant: [] })).toEqual([]);
    expect(questionProblems({ question: "x", category: "no_answer", relevant: ["a"] })[0]).toContain("untick");
  });
});

describe("questionBody", () => {
  it("sends what the person typed, trimmed, and an empty id as the server's next id", () => {
    expect(questionBody({ qid: " ", question: " ما مدة الإجازة؟ ", category: "simple_ar", relevant: ["a"], notes: "" })).toEqual({
      qid: null,
      question: "ما مدة الإجازة؟",
      category: "simple_ar",
      relevant: ["a"],
      notes: "",
    });
  });
  it("toggles ticks", () => {
    expect(toggle(["a"], "b")).toEqual(["a", "b"]);
    expect(toggle(["a", "b"], "a")).toEqual(["b"]);
  });
});

describe("uploadMissing", () => {
  const meta: DocumentUpload = {
    doc_id: "leave_ar",
    title: "سياسة الإجازات",
    lang: "ar",
    type: "policy",
    publisher: "HR",
    source: "https://example.org/leave.pdf",
    license: "CC-BY-4.0",
    date: "2026-01-31",
  };
  const pdf = new File(["%PDF"], "leave.pdf", { type: "application/pdf" });

  it("lists every required field still empty, in form order", () => {
    expect(uploadMissing({ ...meta, title: "", license: "  " }, null)).toEqual(["PDF file", "Title", "License"]);
  });

  it("needs nothing more when every required field is filled", () => {
    expect(uploadMissing(meta, pdf)).toEqual([]);
    expect(uploadMissing({ ...meta, pair_id: "", notes: "" }, pdf)).toEqual([]);
  });
});
