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

/** `hold` keeps saves waiting until it resolves. */
function backend(hold?: Promise<void>) {
  const posts: { url: string; body: unknown }[] = [];
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
    if (init?.method === "POST") {
      const body = JSON.parse(String(init.body));
      posts.push({ url, body });
      if (url.endsWith("/configs")) {
        await hold;
        return json({ name: body.name, base: "default", info: { ...info, name: body.name } }, 201);
      }
      return json(job, 202);
    }
    if (url.endsWith("/configs")) return json([info, { ...info, name: "other", served: false }]);
    if (url.includes("/configs/")) return json({ ...detail, name: url.split("/").at(-1) });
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

  it("runs a saved config only until the form is edited, then needs a new save", async () => {
    const posts = backend();
    render(<Lab />);
    const name = await screen.findByLabelText("Config name");
    fireEvent.change(name, { target: { value: "first" } });
    fireEvent.click(screen.getByRole("button", { name: "Save config" }));
    expect(await screen.findByText("Show the saved file")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Run first" })).toBeEnabled();

    fireEvent.change(screen.getByLabelText("Overlap words"), { target: { value: "20" } });
    expect(screen.getByRole("button", { name: "Run the saved config" })).toBeDisabled();
    expect(screen.getByTestId("run-saved-hint")).toBeInTheDocument();
    expect(screen.queryByText("Show the saved file")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Run default as it is" })).toBeEnabled();

    fireEvent.change(screen.getByLabelText("Label overlap"), { target: { value: "0.5" } });
    fireEvent.change(name, { target: { value: "second" } });
    fireEvent.click(screen.getByRole("button", { name: "Save config" }));
    const run = await screen.findByRole("button", { name: "Run second" });
    await waitFor(() => expect(run).toBeEnabled());
    fireEvent.click(run);
    await waitFor(() => expect(posts.at(-1)?.body).toEqual({ config: "second", name: "lab" }));
  });

  it("does not offer to run a config when the form was edited while it was being saved", async () => {
    let release = () => {};
    backend(new Promise<void>((resolve) => (release = resolve)));
    render(<Lab />);
    fireEvent.change(await screen.findByLabelText("Config name"), { target: { value: "first" } });
    const save = screen.getByRole("button", { name: "Save config" });
    fireEvent.click(save);
    expect(save).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Description (optional)"), { target: { value: "changed" } });
    release();
    await waitFor(() => expect(save).toBeEnabled());
    expect(screen.getByRole("button", { name: "Run the saved config" })).toBeDisabled();
  });
});

describe("choosing another base config", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  /** Open the Lab; `answer` is what the person replies when asked to discard changes. */
  async function openLab(answer: boolean) {
    backend();
    const ask = vi.spyOn(window, "confirm").mockReturnValue(answer);
    render(<Lab />);
    const base = await screen.findByLabelText("Base config");
    expect(base).toHaveValue("default");
    return { ask, base };
  }
  const chooseOther = (base: HTMLElement) => fireEvent.change(base, { target: { value: "other" } });
  const editSize = () => fireEvent.change(screen.getByLabelText("Words per chunk"), { target: { value: "150" } });

  it("keeps unsaved edits when the person does not want to discard them", async () => {
    const { ask, base } = await openLab(false);
    editSize();
    chooseOther(base);
    expect(ask).toHaveBeenCalledWith("Discard your unsaved changes?");
    expect(base).toHaveValue("default");
    expect(screen.getByLabelText("Words per chunk")).toHaveValue(150);
  });

  it("loads the other config when the person discards the edits", async () => {
    const { ask, base } = await openLab(true);
    editSize();
    chooseOther(base);
    await waitFor(() => expect(base).toHaveValue("other"));
    expect(screen.getByLabelText("Words per chunk")).toHaveValue(300);
    expect(ask).toHaveBeenCalledTimes(1);
  });

  it("does not ask when nothing would be lost: no edits, or edits just saved", async () => {
    const { ask, base } = await openLab(false);
    chooseOther(base);
    await waitFor(() => expect(base).toHaveValue("other"));

    fireEvent.change(screen.getByLabelText("Config name"), { target: { value: "small" } });
    fireEvent.click(screen.getByRole("button", { name: "Save config" }));
    await screen.findByText("Show the saved file");
    fireEvent.change(base, { target: { value: "default" } });
    await waitFor(() => expect(base).toHaveValue("default"));
    expect(ask).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Run the saved config" })).toBeDisabled();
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
