import { render, screen } from "@testing-library/react";
import { vi } from "vitest";
import type { RunMetrics } from "@/lib/api";
import { MetricsTable, metricNames, RunList, RunView } from "./RunView";

const metrics: RunMetrics = {
  n_answerable: 4,
  baseline: "bm25",
  confidence: 0.95,
  bootstrap_samples: 1000,
  systems: {
    bm25: {
      overall: { "recall@10": { mean: 0.5, low: 0.25, high: 0.75, n: 4 }, "mrr@10": { mean: 0.4, low: 0.1, high: 0.7, n: 4 } },
      per_category: {},
      latency_ms: { mean: 1.25, p95: 2.5 },
    },
    dense: {
      overall: { "recall@10": { mean: 0, low: 0, high: 0, n: 4 }, "mrr@10": { mean: 0, low: 0, high: 0, n: 4 } },
      per_category: {},
      latency_ms: { mean: 10, p95: 12 },
    },
  },
};

describe("MetricsTable", () => {
  it("lists every system with intervals, including a system that scored zero", () => {
    render(<MetricsTable metrics={metrics} />);
    expect(metricNames(metrics)).toEqual(["recall@10", "mrr@10"]);
    expect(screen.getByText("0.500 [0.250, 0.750]")).toBeInTheDocument();
    expect(screen.getAllByText("0.000 [0.000, 0.000]")).toHaveLength(2);
    expect(screen.getByText(/95% bootstrap intervals/)).toBeInTheDocument();
  });
});

describe("run pages", () => {
  const started_at = "2026-12-11T19:41:18+00:00";
  afterEach(() => vi.unstubAllGlobals());
  const answer = (body: unknown) => vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(body))));

  it("lists when each run started in a readable form, with the exact time on hover", async () => {
    answer([{ run_id: "r1", started_at, systems: ["bm25"], n_questions: 4, headline_metric: null, commit: null, dirty: false }]);
    render(<RunList />);
    expect(await screen.findByText("2026-12-11 19:41 UTC")).toHaveAttribute("title", started_at);
  });

  it("shows a run's start time and its summary as a page", async () => {
    answer({ run_id: "r1", run: { started_at }, files: [], metrics: null, config_yaml: null, summary_md: "## Overall" });
    render(<RunView runId="r1" />);
    expect(await screen.findByText("Started 2026-12-11 19:41 UTC")).toHaveAttribute("title", started_at);
    expect(screen.getByRole("heading", { name: "Overall" })).toBeInTheDocument();
  });
});
