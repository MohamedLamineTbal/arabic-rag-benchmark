import type { RunMetrics } from "./api";
import {
  answerLanguages,
  comparisonCsv,
  comparisonMarkdown,
  comparisonRows,
  csvCell,
  failuresByCause,
  failuresCsv,
  failuresMarkdown,
  verdict,
  type FailureRecord,
  type RunComparison,
} from "./reports";

const i = (mean: number, low: number, high: number, n: number) => ({ mean, low, high, n });

function metrics(system: string, overall: number, cats: Record<string, number>): RunMetrics {
  return {
    systems: {
      [system]: {
        overall: { "recall@5": i(overall, overall - 0.1, overall + 0.1, 4) },
        per_category: Object.fromEntries(Object.entries(cats).map(([c, v]) => [c, { "recall@5": i(v, v, v, 1) }])),
        latency_ms: { mean: 1, p95: 2 },
      },
    },
  };
}

const cmp: RunComparison = {
  a: "r1",
  system_a: "bm25",
  b: "r2",
  system_b: "dense",
  metric: "recall@5",
  seed: 42,
  samples: 1000,
  confidence: 0.95,
  paired: true,
  reason: null,
  only_a: [],
  only_b: [],
  overall: { mean: 0.123456789, low: 0.01, high: 0.3, n: 4, ci_excludes_zero: true },
  per_category: { simple_ar: { mean: 0, low: -0.5, high: 0.5, n: 2, ci_excludes_zero: false } },
};

describe("comparisonRows", () => {
  it("has overall first, then categories in the fixed order, including ones only one run has", () => {
    const rows = comparisonRows(
      metrics("bm25", 0.5, { ar_to_en: 0, simple_ar: 1 }),
      "bm25",
      metrics("dense", 0.6, { simple_ar: 1, no_answer: 0 }),
      "dense",
      "recall@5",
      cmp,
    );
    expect(rows.map((r) => r.group)).toEqual(["overall", "simple_ar", "ar_to_en", "no_answer"]);
    expect(rows[2]?.b).toBeUndefined();
    expect(rows[0]?.diff?.mean).toBe(0.123456789);
  });
});

describe("verdict", () => {
  it("only calls a winner when the interval excludes zero", () => {
    expect(verdict(cmp.overall ?? undefined)).toBe("B better");
    expect(verdict({ mean: -0.2, low: -0.3, high: -0.1, n: 3, ci_excludes_zero: true })).toBe("B worse");
    expect(verdict(cmp.per_category.simple_ar)).toBe("no difference shown");
    expect(verdict(undefined)).toBe("not computed");
  });
});

describe("exports", () => {
  const rows = comparisonRows(metrics("bm25", 0.5, { simple_ar: 1 }), "bm25", metrics("dense", 0.6, { simple_ar: 1 }), "dense", "recall@5", cmp);

  it("keeps full precision in CSV", () => {
    const csv = comparisonCsv(rows);
    expect(csv.split("\n")[0]).toContain("diff_mean");
    expect(csv).toContain("0.123456789");
  });

  it("explains the method and a missing pairing in Markdown", () => {
    const md = comparisonMarkdown(rows, { ...cmp, paired: false, reason: "different questions" }, "r1/bm25", "r2/dense", "recall@5");
    expect(md).toContain("paired bootstrap");
    expect(md).toContain("**No paired difference:** different questions");
    expect(md).toContain("| overall | 4 |");
  });

  it("escapes CSV cells with commas, quotes and new lines", () => {
    expect(csvCell('a,"b"\nc')).toBe('"a,""b""\nc"');
    expect(csvCell(null)).toBe("");
  });
});

const failure = (system: string, qid: string, confirmed: string, suggested: string): FailureRecord => ({
  system,
  qid,
  category: "simple_ar",
  question: "كم مدة الإجازة؟",
  confirmed_cause: confirmed,
  confirmed_note: "",
  suggested_cause: suggested,
  hints: { semantics: "question is en, answer is ar" },
  expected: [{ passage_id: "p1", doc_id: "d", lang: "ar", page_start: 3, page_end: 3, flags: ["reversed"], excerpt: "إجازة | سنوية" }],
  retrieved: [{ rank: 1, passage_id: "p9", doc_id: "d", lang: "en", page_start: 1, page_end: 1, flags: [], excerpt: "Annual leave" }],
});

describe("failures", () => {
  const records = [
    failure("bm25", "q1", "unconfirmed", "semantics"),
    failure("bm25", "q2", "normalization", "normalization"),
    failure("dense", "q1", "unconfirmed", "semantics"),
  ];

  it("groups every failure by cause, largest group first", () => {
    const groups = failuresByCause(records, "confirmed");
    expect(groups.map(([c, g]) => [c, g.length])).toEqual([
      ["unconfirmed", 2],
      ["normalization", 1],
    ]);
    expect(failuresByCause(records, "suggested").flatMap(([, g]) => g)).toHaveLength(3);
  });

  it("exports every failure", () => {
    expect(failuresCsv(records).trim().split("\n")).toHaveLength(4);
    const md = failuresMarkdown(records, "suggested", "r1");
    expect(md).toContain("3 failures; none left out.");
    expect(md).toContain("## semantics (2)");
    expect(md).toContain("إجازة \\| سنوية");
  });
});

describe("answerLanguages", () => {
  it("counts each answerable question once by the language of its answer", () => {
    const rows = [
      { system: "bm25", qid: "q1", relevant: "p1", relevant_langs: "ar" },
      { system: "dense", qid: "q1", relevant: "p1", relevant_langs: "ar" },
      { system: "bm25", qid: "q2", relevant: "p2", relevant_langs: "ar en" },
      { system: "bm25", qid: "q3", relevant: "", relevant_langs: "" },
    ];
    expect(answerLanguages(rows)).toEqual({ ar: 1, "ar en": 1 });
  });
});
