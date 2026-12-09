import { render, screen } from "@testing-library/react";
import type { RunMetrics } from "@/lib/api";
import { MetricsTable, metricNames } from "./RunView";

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
