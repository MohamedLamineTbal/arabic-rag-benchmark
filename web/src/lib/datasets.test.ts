import { filterPassages, questionBody, questionProblems, toggle } from "./datasets";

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
