import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { vi } from "vitest";
import type { ConfigDetail, ConfigInfo, EvaluationJob } from "@/lib/api";
import { JobStatusLine, Lab } from "./Lab";

const chunking = {
  strategy: "sentences" as const,
  target_words: 300,
  overlap_words: 50,
  max_sentence_words: 400,
  min_article_words: 0,
};

const info: ConfigInfo = {
  name: "default",
  served: true,
  valid: true,
  error: null,
  ingested: true,
  chunking: "sentences-300-50-400",
  baseline: "bm25",
  systems: [{ name: "bm25", retriever: "bm25", dense_model: null, available: true }],
};

const detail: ConfigDetail = {
  name: "default",
  yaml: "seed: 42\n",
  chunking,
  labels: { chunking: "sentences-300-50-400", settings: chunking, min_overlap: null },
  systems: [
    {
      name: "bm25",
      retriever: "bm25",
      // as GET /configs/{name} sends it: every rule unset means "as in the config"
      normalization: {
        alef: null,
        ta_marbuta: null,
        alef_maqsura: null,
        diacritics: null,
        tatweel: null,
        digits: null,
        lam_alef: null,
        prefixes: null,
      },
      dense_model: null,
    },
  ],
  baseline: "bm25",
  dense_models: [{ key: "default", model: "e5", revision: "a".repeat(40) }],
  rerank: null,
  top_k: 100,
  ks: [1, 5, 10],
  headline_metric: "recall@10",
};

const job: EvaluationJob = {
  job_id: "job-0001",
  config: "small",
  name: "lab",
  status: "running",
  stage: "ingesting",
  started_at: "2026-12-09T10:00:00+00:00",
  finished_at: null,
  run_id: null,
  error: null,
};

function backend() {
  const posts: { url: string; body: unknown }[] = [];
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
    if (init?.method === "POST") {
      posts.push({ url, body: JSON.parse(String(init.body)) });
      if (url.endsWith("/configs")) return json({ name: "small", base: "default", info: { ...info, name: "small" } }, 201);
      return json(job, 202);
    }
    if (url.endsWith("/configs")) return json([info]);
    if (url.includes("/configs/")) return json(detail);
    if (url.endsWith("/evaluations")) return json([]);
    return json({ detail: "not found" }, 404);
  });
  vi.stubGlobal("fetch", fetchMock);
  return posts;
}

describe("Lab", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("shows a method without normalization changes as unchanged", async () => {
    backend();
    render(<Lab />);
    await screen.findByLabelText("Words per chunk");
    const row = screen.getByRole("cell", { name: "–" }).closest("tr");
    expect(row).toHaveTextContent("–");
    expect(row).not.toHaveTextContent("null");
  });

  it("saves a new chunking only after the person picks the label overlap, then runs it", async () => {
    const posts = backend();
    render(<Lab />);
    const size = await screen.findByLabelText("Words per chunk");
    fireEvent.change(size, { target: { value: "150" } });
    fireEvent.change(screen.getByLabelText("Config name"), { target: { value: "small" } });

    expect(screen.getByTestId("run-saved-hint")).toHaveTextContent("save the config above first");
    const save = screen.getByRole("button", { name: "Save config" });
    expect(save).toBeDisabled();
    expect(screen.getByLabelText("Problems")).toHaveTextContent("word overlap");

    fireEvent.change(screen.getByLabelText("Label overlap"), { target: { value: "0.5" } });
    expect(save).toBeEnabled();
    fireEvent.click(save);
    await screen.findByText(/Saved/);
    expect(screen.queryByTestId("run-saved-hint")).toBeNull();
    expect(posts[0]?.body).toMatchObject({
      name: "small",
      base: "default",
      chunking: { target_words: 150 },
      labels_min_overlap: 0.5,
      systems: [{ name: "bm25", retriever: "bm25" }],
    });

    fireEvent.click(screen.getByRole("button", { name: "Run small" }));
    await waitFor(() => expect(posts[1]?.body).toEqual({ config: "small", name: "lab" }));
    expect(await screen.findByTestId("job")).toHaveTextContent("ingesting");
  });
});

describe("JobStatusLine", () => {
  it("links to the results of a finished run and shows errors", () => {
    const { rerender } = render(
      <JobStatusLine job={{ ...job, status: "succeeded", stage: "finished", run_id: "r1", finished_at: job.started_at }} />,
    );
    expect(screen.getByRole("link", { name: "Open results" })).toHaveAttribute("href", "/runs/r1");
    const error = "The run stopped while ingesting. The server log has the full error.\ndata/raw/x.pdf not found";
    rerender(<JobStatusLine job={{ ...job, status: "failed", error }} />);
    expect(screen.getByRole("alert")).toHaveTextContent("The run stopped while ingesting.");
    expect(screen.getByRole("alert")).toHaveTextContent("data/raw/x.pdf not found");
  });
});
