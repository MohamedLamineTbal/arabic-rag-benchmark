import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { vi } from "vitest";
import type { RunDetail, RunMetrics, RunSummary } from "@/lib/api";
import type { FailureRecord, RunComparison } from "@/lib/reports";
import { Reports } from "./Reports";

// As in Next.js: useSearchParams follows history.replaceState.
vi.mock("next/navigation", async () => {
  const { useSyncExternalStore } = await import("react");
  const listeners = new Set<() => void>();
  const replace = window.history.replaceState.bind(window.history);
  window.history.replaceState = (...args) => {
    replace(...args);
    listeners.forEach((listener) => listener());
  };
  const subscribe = (listener: () => void) => {
    listeners.add(listener);
    return () => listeners.delete(listener);
  };
  return { useSearchParams: () => new URLSearchParams(useSyncExternalStore(subscribe, () => window.location.search)) };
});

const open = (search: string) => window.history.replaceState(null, "", `/reports${search}`);
const address = () => Object.fromEntries(new URLSearchParams(window.location.search));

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
      overall: { "recall@5": iv(0.667, 0, 1, 3), "mrr@10": iv(0.5, 0, 1, 3) },
      per_category: { simple_ar: { "recall@5": iv(1, 1, 1, 2) }, en_to_ar: { "recall@5": iv(0, 0, 0, 1) } },
      latency_ms: { mean: 1, p95: 1 },
    },
    dense: {
      overall: { "recall@5": iv(1, 1, 1, 3), "mrr@10": iv(1, 1, 1, 3) },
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
  beforeEach(() => open(""));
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
    function threeRuns(failures: FailureRecord[] = []) {
      const systems: Record<string, string[]> = { new: ["bm25", "dense"], old: ["bm25", "dense"], single: ["bm25"] };
      const list = Object.entries(systems).map(([run_id, names]) => ({ ...runs[0]!, run_id, systems: names }));
      const fetchMock = vi.fn(async (url: string) => {
        const json = (body: unknown) => new Response(JSON.stringify(body));
        if (url.endsWith("/runs")) return json(list);
        if (url.includes("/compare")) return json(comparison);
        if (url.endsWith("/failures")) return json({ run_id: url.split("/").at(-2), counts: null, failures_md: "", failures });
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
      open("?a=old");
      render(<Reports />);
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
      open("?a=single");
      render(<Reports />);
      expect(await sides()).toEqual(["single", "bm25", "new", "bm25"]);
    });

    const other: FailureRecord = { ...failure, system: "dense", qid: "t3", confirmed_cause: "chunking" };

    it("restores every choice from the address", async () => {
      threeRuns([failure, other]);
      open("?a=old&system_a=dense&b=new&system_b=bm25&metric=mrr@10&failure_system=dense&group_by=suggested");
      render(<Reports />);
      expect(await sides()).toEqual(["old", "dense", "new", "bm25"]);
      expect(screen.getByLabelText("Metric")).toHaveValue("mrr@10");
      expect(screen.getByLabelText("Failure system")).toHaveValue("dense");
      expect(screen.getByLabelText("Group failures by")).toHaveValue("suggested");
      expect(screen.getByText(/^1 failures/)).toBeInTheDocument();
      expect(screen.queryByText(/showing .* instead/)).not.toBeInTheDocument();
    });

    it("writes run A at once and every other choice when it is made, in one history entry", async () => {
      threeRuns([failure, other]);
      const entries = window.history.length;
      render(<Reports />);
      await sides();
      expect(address()).toEqual({ a: "new" });
      choose("System A", "dense");
      choose("Run B", "old");
      await sides();
      choose("System B", "dense");
      choose("Metric", "mrr@10");
      choose("Failure system", "bm25");
      choose("Group failures by", "suggested");
      const all = { a: "new", system_a: "dense", b: "old", system_b: "dense", metric: "mrr@10", failure_system: "bm25", group_by: "suggested" };
      expect(address()).toEqual(all);
      choose("Failure system", "");
      expect(address()).toEqual({ ...all, failure_system: undefined });
      expect(window.history.length).toBe(entries);
    });

    it("forgets a system that the newly chosen run does not have", async () => {
      threeRuns();
      open("?a=old&system_a=dense&b=new&system_b=dense&failure_system=dense");
      render(<Reports />);
      await sides();
      choose("Run A", "single");
      expect(await sides()).toEqual(["single", "bm25", "new", "dense"]);
      expect(address()).toEqual({ a: "single", b: "new", system_b: "dense" });
      expect(screen.queryByText(/showing .* instead/)).not.toBeInTheDocument();
    });

    it("goes back to the opening comparison when the menu opens the page again", async () => {
      threeRuns();
      open("?a=old&system_b=bm25");
      render(<Reports />);
      await sides();
      open("");
      await waitFor(() => expect(address()).toEqual({ a: "new" }));
      expect(await sides()).toEqual(["new", "bm25", "new", "dense"]);
    });

    it("says what it shows when the address names something the run does not have", async () => {
      threeRuns([failure]);
      open("?a=old&system_a=gone_a&system_b=gone_b&metric=recall@99&failure_system=gone_f");
      render(<Reports />);
      expect(await sides()).toEqual(["old", "bm25", "old", "dense"]);
      expect(screen.getByText("System A: run old has no gone_a; showing bm25 instead.")).toBeInTheDocument();
      expect(screen.getByText("System B: run old has no gone_b; showing dense instead.")).toBeInTheDocument();
      expect(screen.getByText("Metric: run old has no recall@99; showing recall@5 instead.")).toBeInTheDocument();
      expect(screen.getByText("No failures from gone_f in this run; showing all systems instead.")).toBeInTheDocument();
      expect(screen.getByText(/^1 failures/)).toBeInTheDocument();
    });

    it("names a run that does not exist instead of showing another one as chosen", async () => {
      threeRuns();
      const known = globalThis.fetch;
      vi.stubGlobal("fetch", vi.fn(async (url: string) =>
        url.includes("/runs/deleted") ? new Response(JSON.stringify({ detail: "no run 'deleted'" }), { status: 404 }) : known(url)));
      open("?a=deleted");
      render(<Reports />);
      expect(await screen.findByLabelText("Run A")).toHaveValue("deleted");
      expect(await screen.findByText(/no run 'deleted'/)).toBeInTheDocument();
      choose("Run A", "old");
      expect(await sides()).toEqual(["old", "bm25", "old", "dense"]);
      await waitFor(() => expect(screen.queryByText(/no run 'deleted'/)).not.toBeInTheDocument());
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
