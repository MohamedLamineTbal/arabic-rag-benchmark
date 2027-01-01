import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { vi } from "vitest";
import type { RunDetail, RunMetrics, RunSummary } from "@/lib/api";
import type { FailureRecord, RunComparison } from "@/lib/reports";
import { Reports } from "./Reports";

const iv = (mean: number, low: number, high: number, n: number) => ({ mean, low, high, n });

const metrics: RunMetrics = {
  n_answerable: 3,
  baseline: "bm25",
  headline_metric: "recall@5",
  confidence: 0.95,
  bootstrap_samples: 1000,
  category_counts: { simple_ar: 2, en_to_ar: 1, no_answer: 1 },
  systems: {
    bm25: {
      overall: { "recall@5": iv(0.667, 0, 1, 3) },
      per_category: { simple_ar: { "recall@5": iv(1, 1, 1, 2) }, en_to_ar: { "recall@5": iv(0, 0, 0, 1) } },
      latency_ms: { mean: 1, p95: 1 },
    },
    dense: {
      overall: { "recall@5": iv(1, 1, 1, 3) },
      per_category: { simple_ar: { "recall@5": iv(1, 1, 1, 2) }, en_to_ar: { "recall@5": iv(1, 1, 1, 1) } },
      latency_ms: { mean: 5, p95: 6 },
    },
  },
};

const run: RunDetail = { run_id: "r1", run: { seed: 42 }, metrics, summary_md: "", config_yaml: null, files: [] };
const runs: RunSummary[] = [
  { run_id: "r1", started_at: null, command: null, commit: null, dirty: null, n_questions: 4, headline_metric: "recall@5", headline_scores: {}, baseline: "bm25", systems: ["bm25", "dense"] },
];

const comparison: RunComparison = {
  a: "r1",
  system_a: "bm25",
  b: "r1",
  system_b: "dense",
  metric: "recall@5",
  seed: 42,
  samples: 1000,
  confidence: 0.95,
  paired: true,
  reason: null,
  only_a: [],
  only_b: [],
  overall: { mean: 0.333, low: 0, high: 1, n: 3, ci_excludes_zero: false },
  per_category: {
    simple_ar: { mean: 0, low: 0, high: 0, n: 2, ci_excludes_zero: false },
    en_to_ar: { mean: 1, low: 1, high: 1, n: 1, ci_excludes_zero: true },
  },
};

const failure: FailureRecord = {
  system: "bm25",
  qid: "t2",
  category: "en_to_ar",
  question: "How many hours per week?",
  confirmed_cause: "unconfirmed",
  confirmed_note: "",
  suggested_cause: "semantics",
  hints: { semantics: "question is en, answer is ar" },
  expected: [{ passage_id: "p2", doc_id: "d", lang: "ar", page_start: 3, page_end: 3, flags: [], excerpt: "ثماني ساعات" }],
  retrieved: [{ rank: 1, passage_id: "p9", doc_id: "d", lang: "en", page_start: 1, page_end: 1, flags: [], excerpt: "Working hours" }],
};

function backend(compare: RunComparison, failures: FailureRecord[] = [failure]) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      const json = (body: unknown) => new Response(JSON.stringify(body));
      if (url.endsWith("/runs")) return json(runs);
      if (url.includes("/compare")) return json(compare);
      if (url.endsWith("/failures")) return json({ run_id: "r1", counts: null, failures_md: "", failures });
      if (url.includes("/queries")) return json({ run_id: "r1", columns: [], rows: [{ qid: "t1", relevant: "p1", relevant_langs: "ar" }] });
      return json(run);
    }),
  );
}

describe("Reports", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("compares per category with intervals and only calls a winner when the interval excludes zero", async () => {
    backend(comparison);
    render(<Reports />);
    const table = await screen.findByRole("table", { name: "Comparison table" });
    await within(table).findByText("B better");
    const rows = within(table).getAllByRole("row") as HTMLTableRowElement[];
    expect(rows.map((r) => r.cells[0]?.textContent)).toEqual(["Group", "overall", "simple_ar", "en_to_ar"]);
    expect(within(rows[1]!).getByText("no difference shown")).toBeInTheDocument();
    expect(within(rows[3]!).getByText("B better")).toBeInTheDocument();
    expect(screen.getByText(/seed 42, 1000 resamples, 95% intervals/)).toBeInTheDocument();
    expect(screen.getByText("no_answer: 1")).toBeInTheDocument();
  });

  describe("opening comparison", () => {
    /** Three runs, newest first: two with two systems each, then one with a single system. */
    function threeRuns() {
      const systems: Record<string, string[]> = { new: ["bm25", "dense"], old: ["bm25", "dense"], single: ["bm25"] };
      const list = Object.entries(systems).map(([run_id, names]) => ({ ...runs[0]!, run_id, systems: names }));
      const fetchMock = vi.fn(async (url: string) => {
        const json = (body: unknown) => new Response(JSON.stringify(body));
        if (url.endsWith("/runs")) return json(list);
        if (url.includes("/compare")) return json(comparison);
        if (url.endsWith("/failures")) return json({ run_id: "new", counts: null, failures_md: "", failures: [] });
        if (url.includes("/queries")) return json({ run_id: "new", columns: [], rows: [] });
        const id = url.split("/").at(-1)!;
        const kept = Object.entries(metrics.systems ?? {}).filter(([name]) => systems[id]?.includes(name));
        return json({ ...run, run_id: id, metrics: { ...metrics, systems: Object.fromEntries(kept) } });
      });
      vi.stubGlobal("fetch", fetchMock);
    }

    /** The two sides on screen, once both runs are loaded. */
    async function sides() {
      await screen.findByRole("table", { name: "Comparison table" });
      return ["Run A", "System A", "Run B", "System B"].map((l) => (screen.getByLabelText(l) as HTMLSelectElement).value);
    }
    const choose = (label: string, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });

    it("compares the newest run's baseline with its next system", async () => {
      threeRuns();
      render(<Reports />);
      expect(await sides()).toEqual(["new", "bm25", "new", "dense"]);
    });

    it("lets run B follow run A until the person chooses run B", async () => {
      threeRuns();
      render(<Reports initialA="old" />);
      expect(await sides()).toEqual(["old", "bm25", "old", "dense"]);
      choose("Run A", "new");
      expect(await sides()).toEqual(["new", "bm25", "new", "dense"]);
      choose("Run B", "old");
      expect(await sides()).toEqual(["new", "bm25", "old", "bm25"]);
      choose("Run A", "single");
      expect(await sides()).toEqual(["single", "bm25", "old", "bm25"]);
    });

    it("compares a run that has one system with the newest other run", async () => {
      threeRuns();
      render(<Reports initialA="single" />);
      expect(await sides()).toEqual(["single", "bm25", "new", "bm25"]);
    });
  });

  it("lists every failure by cause with the Arabic evidence right to left", async () => {
    backend(comparison);
    render(<Reports />);
    expect(await screen.findByText("1 failures (no labelled passage in the top k); every one is listed.")).toBeInTheDocument();
    expect(screen.getByText("ثماني ساعات")).toHaveAttribute("dir", "rtl");
    fireEvent.change(screen.getByLabelText("Group failures by"), { target: { value: "suggested" } });
    expect(screen.getByText("semantics", { selector: "strong" })).toBeInTheDocument();
  });

  it("starts with every group closed and opens one failure's evidence at a time", async () => {
    const other = { ...failure, qid: "t3", question: "How many days?" };
    backend(comparison, [failure, other]);
    render(<Reports />);
    const group = await screen.findByText("semantics", { selector: "strong" });
    expect(screen.getByText("How many hours per week?")).not.toBeVisible();

    fireEvent.click(group);
    expect(screen.getByText("How many hours per week?")).toBeVisible();
    expect(screen.getByText("How many days?")).toBeVisible();
    const first = screen.getByRole("article", { name: "Failure bm25 t2" });
    const second = screen.getByRole("article", { name: "Failure bm25 t3" });
    expect(within(first).getByText("ثماني ساعات")).not.toBeVisible();

    fireEvent.click(within(first).getByText("How many hours per week?"));
    expect(within(first).getByText("ثماني ساعات")).toBeVisible();
    expect(within(second).getByText("ثماني ساعات")).not.toBeVisible();
  });

  it("groups by the automatic hint, and says so, only while no cause is confirmed", async () => {
    backend(comparison);
    render(<Reports />);
    const note = "No cause confirmed by a person yet; grouped by automatic hint.";
    expect(await screen.findByText(note)).toBeInTheDocument();
    expect(screen.getByLabelText("Group failures by")).toHaveValue("suggested");
    fireEvent.change(screen.getByLabelText("Group failures by"), { target: { value: "confirmed" } });
    expect(screen.getByText("unconfirmed", { selector: "strong" })).toBeInTheDocument();
    expect(screen.queryByText(note)).not.toBeInTheDocument();
    cleanup();

    backend(comparison, [failure, { ...failure, qid: "t3", confirmed_cause: "chunking" }]);
    render(<Reports />);
    expect(await screen.findByLabelText("Group failures by")).toHaveValue("confirmed");
    expect(screen.getByText("chunking", { selector: "strong" })).toBeInTheDocument();
    expect(screen.queryByText(note)).not.toBeInTheDocument();
    cleanup();

    backend(comparison, []);
    render(<Reports />);
    expect(await screen.findByText(/^0 failures/)).toBeInTheDocument();
    expect(screen.queryByText(note)).not.toBeInTheDocument();
  });

  it("says why no paired difference is shown", async () => {
    backend({ ...comparison, paired: false, reason: "the two sides scored different questions", overall: null, per_category: {} });
    render(<Reports />);
    expect(await screen.findByRole("status")).toHaveTextContent("different questions");
  });
});
