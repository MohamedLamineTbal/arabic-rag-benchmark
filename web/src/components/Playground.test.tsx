import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { vi } from "vitest";
import type { AskResponse, ConfigInfo, SearchResponse } from "@/lib/api";
import { Playground } from "./Playground";

const configs: ConfigInfo[] = [
  {
    name: "default",
    served: true,
    valid: true,
    error: null,
    ingested: true,
    chunking: "sentences-200-40-80",
    baseline: "bm25",
    systems: [
      { name: "bm25", retriever: "bm25", dense_model: null, available: true },
      { name: "dense", retriever: "dense", dense_model: null, available: false },
    ],
  },
];

const search: SearchResponse = {
  config: "default",
  query: "ما صافي الربح؟",
  k: 10,
  results: {
    bm25: [
      {
        rank: 1,
        score: 3.2,
        passage: { passage_id: "p1", doc_id: "d", title: null, lang: "ar", page_start: 1, page_end: 1, text: "صافي الربح ٥٠٠", flags: [] },
      },
    ],
  },
};

/** Stub fetch with a server whose /health answers `health()` (a thrown error means unreachable). */
function stubServer(health: () => string) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      if (url.endsWith("/health")) {
        const search = health();
        return new Response(JSON.stringify({ status: "ok", version: "0", config: "default", search }), { status: 200 });
      }
      if (url.endsWith("/configs")) return new Response(JSON.stringify(configs), { status: 200 });
      if (url.endsWith("/questions")) return new Response(JSON.stringify({ detail: "none" }), { status: 409 });
      return new Response(JSON.stringify(search), { status: 200 });
    }),
  );
}

/** The paragraph showing a passage; highlighting splits its text into several nodes. */
const passage = (text: string) => screen.findByText((_, el) => el?.tagName === "P" && el.textContent === text);

describe("Playground", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.useRealTimers();
  });

  it("says the search models are loading until a search has loaded them", async () => {
    let state = "loading";
    stubServer(() => state);
    render(<Playground />);

    expect(await screen.findByRole("status")).toHaveTextContent("Loading the search models");
    state = "ready";
    fireEvent.change(screen.getByLabelText("Question"), { target: { value: "ما صافي الربح؟" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    expect(await passage("صافي الربح ٥٠٠")).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole("status")).not.toBeInTheDocument());
  });

  it("hides the loading notice once the server says the models are loaded", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let state = "loading";
    stubServer(() => state);
    render(<Playground />);

    expect(await screen.findByRole("status")).toHaveTextContent("Loading the search models");
    state = "ready";
    await vi.advanceTimersByTimeAsync(2000);
    await waitFor(() => expect(screen.queryByRole("status")).not.toBeInTheDocument());
  });

  it("keeps asking a server that is still starting", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let reachable = false;
    stubServer(() => {
      if (!reachable) throw new TypeError("Failed to fetch");
      return "loading";
    });
    render(<Playground />);

    await screen.findByLabelText("Question");
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    reachable = true;
    await vi.advanceTimersByTimeAsync(2000);
    expect(await screen.findByRole("status")).toHaveTextContent("Loading the search models");
  });

  it("says when the server could not load the search models", async () => {
    stubServer(() => "failed");
    render(<Playground />);

    expect(await screen.findByRole("status")).toHaveTextContent("could not be loaded");
  });

  it("searches the available methods and shows their passages", async () => {
    const fetchMock = vi.fn(async (url: string, _init?: RequestInit) =>
      url.endsWith("/questions")
        ? new Response(JSON.stringify({ detail: "not ingested" }), { status: 409 })
        : new Response(JSON.stringify(url.endsWith("/configs") ? configs : search), { status: 200 }),
    );
    vi.stubGlobal("fetch", fetchMock);
    render(<Playground initialRelevant="p1" />);

    const dense = await screen.findByRole("checkbox", { name: /dense/ });
    expect(dense).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Question"), { target: { value: "ما صافي الربح؟" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));

    const text = await passage("صافي الربح ٥٠٠");
    expect(text).toHaveAttribute("dir", "rtl");
    expect([...text.querySelectorAll("mark")].map((m) => m.textContent)).toEqual(["صافي", "الربح"]);
    expect(screen.getByTestId("evidence")).toHaveTextContent("found at rank 1");
    const post = fetchMock.mock.calls.find((c) => c[1]?.method === "POST");
    const body = JSON.parse(String(post?.[1]?.body));
    expect(body).toEqual({ query: "ما صافي الربح؟", config: "default", systems: ["bm25"], k: 10 });
  });

  it("fills the question and its labelled passages from a labelled question", async () => {
    const questions = {
      questions: [{ qid: "q001", question: "كم مدة الإجازة؟", category: "simple_ar", relevant: ["p1", "p2"], notes: "" }],
      problems: [],
      category_counts: { simple_ar: 1 },
      next_qid: "q002",
    };
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => new Response(JSON.stringify(url.endsWith("/questions") ? questions : configs))),
    );
    render(<Playground />);
    fireEvent.change(await screen.findByLabelText("Labelled question"), { target: { value: "q001" } });
    expect(screen.getByLabelText("Question")).toHaveValue("كم مدة الإجازة؟");
    expect(screen.getByLabelText(/Correct passage ids/)).toHaveValue("p1 p2");
  });

  describe("with a cross-lingual benchmark question", () => {
    const labelled = {
      questions: [
        { qid: "d002", question: "كم مدة الإجازة؟", category: "ar_to_en", relevant: ["p1"], notes: "" },
      ],
      problems: [],
      category_counts: { ar_to_en: 1 },
      next_qid: "q001",
    };
    const twoConfigs = [{ ...configs[0], generation: true }, { ...configs[0], name: "other", served: false }];

    /** A server that limits the search when it is sent the category, and records the bodies posted. */
    function stubCrossLingual() {
      const bodies: Record<string, unknown>[] = [];
      vi.stubGlobal(
        "fetch",
        vi.fn(async (url: string, init?: RequestInit) => {
          if (url.endsWith("/configs")) return new Response(JSON.stringify(twoConfigs));
          if (url.endsWith("/questions")) return new Response(JSON.stringify(labelled));
          if (init?.method !== "POST") return new Response(JSON.stringify({ search: "ready" }));
          const body = JSON.parse(String(init.body));
          bodies.push(body);
          if (url.endsWith("/ask")) return new Response(JSON.stringify({ detail: "no key" }), { status: 503 });
          return new Response(JSON.stringify({ ...search, searched_lang: body.category ? "en" : null }));
        }),
      );
      return bodies;
    }
    const pick = async () =>
      fireEvent.change(await screen.findByLabelText("Labelled question"), { target: { value: "d002" } });
    const runSearch = () => fireEvent.click(screen.getByRole("button", { name: "Search" }));
    const note = /Searched only the English passages/;

    it("sends its category and says which passages were searched", async () => {
      const bodies = stubCrossLingual();
      render(<Playground />);
      await pick();
      runSearch();
      expect(await screen.findByText(note)).toBeInTheDocument();
      fireEvent.click(screen.getByRole("button", { name: "Write an answer" }));
      await screen.findByText("no key");
      expect(bodies.map((b) => b.category)).toEqual(["ar_to_en", "ar_to_en"]);
    });

    it("searches every passage again once the question is edited, and can be picked again", async () => {
      const bodies = stubCrossLingual();
      render(<Playground />);
      await pick();
      runSearch();
      await screen.findByText(note);
      fireEvent.change(screen.getByLabelText("Question"), { target: { value: "سؤال آخر" } });
      expect(screen.getByLabelText("Labelled question")).toHaveValue("");
      runSearch();
      await waitFor(() => expect(screen.queryByText(note)).not.toBeInTheDocument());
      expect(bodies[1]).not.toHaveProperty("category");
      await pick();
      expect(screen.getByLabelText("Question")).toHaveValue("كم مدة الإجازة؟");
    });

    it("searches every passage again once the config is changed", async () => {
      const bodies = stubCrossLingual();
      render(<Playground />);
      await pick();
      fireEvent.change(screen.getByLabelText("Config"), { target: { value: "other" } });
      runSearch();
      await waitFor(() => expect(bodies).toHaveLength(1));
      expect(bodies[0]).not.toHaveProperty("category");
    });
  });

  describe("with results and an answer on screen", () => {
    const labelled = {
      questions: [
        { qid: "d001", question: "ما صافي الربح؟", category: "simple_ar", relevant: ["p1"], notes: "" },
        { qid: "d003", question: "كم مدة الإجازة؟", category: "simple_ar", relevant: ["p2"], notes: "" },
      ],
      problems: [],
      category_counts: { simple_ar: 2 },
      next_qid: "q001",
    };
    const answered = {
      system: "bm25",
      passages: [],
      answer: { claims: [], citations: [], problems: [], abstained: true, lang: "ar", model: "m", prompt_version: "v" },
    };
    const picker = () => screen.findByLabelText("Labelled question");
    const answerBox = () => screen.queryByRole("region", { name: "Answer" });

    /** Pick d001, search and write an answer; `hold` keeps later searches waiting until it resolves. */
    async function showResultsAndAnswer(hold?: Promise<void>) {
      let searches = 0;
      vi.stubGlobal(
        "fetch",
        vi.fn(async (url: string) => {
          if (url.endsWith("/configs")) return new Response(JSON.stringify([{ ...configs[0], generation: true }]));
          if (url.endsWith("/questions")) return new Response(JSON.stringify(labelled));
          if (url.endsWith("/ask")) return new Response(JSON.stringify(answered));
          if (url.endsWith("/search") && ++searches > 1) await hold;
          return new Response(JSON.stringify(search));
        }),
      );
      render(<Playground />);
      fireEvent.change(await picker(), { target: { value: "d001" } });
      fireEvent.click(screen.getByRole("button", { name: "Search" }));
      expect(await screen.findByTestId("evidence")).toHaveTextContent("found at rank 1");
      fireEvent.click(screen.getByRole("button", { name: "Write an answer" }));
      await waitFor(() => expect(answerBox()).toBeInTheDocument());
    }

    it("clears both when another benchmark question is picked", async () => {
      await showResultsAndAnswer();
      fireEvent.change(await picker(), { target: { value: "d003" } });
      expect(screen.queryByTestId("evidence")).not.toBeInTheDocument();
      expect(screen.queryByRole("region", { name: "Results of bm25" })).not.toBeInTheDocument();
      expect(answerBox()).not.toBeInTheDocument();
    });

    it("clears the answer when a new search starts, and picks no question until it ends", async () => {
      let release = () => {};
      await showResultsAndAnswer(new Promise<void>((resolve) => (release = resolve)));
      fireEvent.click(screen.getByRole("button", { name: "Search" }));
      expect(answerBox()).not.toBeInTheDocument();
      expect(await picker()).toBeDisabled();
      release();
      await waitFor(async () => expect(await picker()).toBeEnabled());
    });

    it("keeps the results while the question is edited", async () => {
      await showResultsAndAnswer();
      fireEvent.change(screen.getByLabelText("Question"), { target: { value: "ما صافي الربح في ٢٠٢٤؟" } });
      expect(screen.getByTestId("evidence")).toHaveTextContent("found at rank 1");
    });
  });

  describe("pressing Enter in the question", () => {
    /** Open the page with a question typed; `hold` keeps searches waiting until it resolves. */
    async function typeQuestion(text: string, hold?: Promise<void>) {
      const searches: string[] = [];
      vi.stubGlobal(
        "fetch",
        vi.fn(async (url: string, init?: RequestInit) => {
          if (url.endsWith("/configs")) return new Response(JSON.stringify(configs));
          if (url.endsWith("/questions")) return new Response(JSON.stringify({ detail: "none" }), { status: 409 });
          if (url.endsWith("/search")) {
            searches.push(JSON.parse(String(init?.body)).query);
            await hold;
          }
          return new Response(JSON.stringify(search));
        }),
      );
      render(<Playground />);
      await screen.findByRole("checkbox", { name: /bm25/ });
      const question = screen.getByLabelText("Question");
      fireEvent.change(question, { target: { value: text } });
      return { question, searches };
    }
    /** Press Enter; true when the browser would also add a new line. */
    const enter = (el: HTMLElement, more = {}) => fireEvent.keyDown(el, { key: "Enter", ...more });

    it("searches, as the button does", async () => {
      const { question, searches } = await typeQuestion("ما صافي الربح؟");
      expect(enter(question)).toBe(false);
      expect(await passage("صافي الربح ٥٠٠")).toBeInTheDocument();
      expect(searches).toEqual(["ما صافي الربح؟"]);
    });

    it("leaves Shift+Enter and Enter while composing a word to the text field", async () => {
      const { question, searches } = await typeQuestion("ما صافي الربح؟");
      expect(enter(question, { shiftKey: true })).toBe(true);
      expect(enter(question, { isComposing: true })).toBe(true);
      expect(searches).toEqual([]);
    });

    it("does nothing while the Search button is off", async () => {
      let release = () => {};
      const { question, searches } = await typeQuestion("  ", new Promise<void>((resolve) => (release = resolve)));
      const methods = screen.getByRole("checkbox", { name: /bm25/ });
      expect(enter(question)).toBe(false); // empty question
      fireEvent.change(question, { target: { value: "first" } });
      fireEvent.click(methods);
      enter(question); // no method selected
      expect(searches).toEqual([]);

      fireEvent.click(methods);
      enter(question);
      enter(question); // a search is running
      expect(searches).toEqual(["first"]);
      release();
      await waitFor(() => expect(screen.getByRole("button", { name: "Search" })).toBeEnabled());
      expect(searches).toEqual(["first"]);
    });
  });

  it("shows the backend's error", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response(JSON.stringify({ detail: "backend down" }), { status: 502 })),
    );
    render(<Playground />);
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("backend down"));
  });

  it("writes a cited answer when the config has a generation section", async () => {
    const withGeneration = [{ ...configs[0], generation: true }];
    const ask: AskResponse = {
      config: "default",
      query: "ما صافي الربح؟",
      system: "bm25",
      passages: search.results.bm25 ?? [],
      answer: {
        qid: "app",
        system: "bm25",
        question: "ما صافي الربح؟",
        lang: "ar",
        context: ["p1"],
        abstained: false,
        claims: [{ text: "صافي الربح ٥٠٠", citations: ["p1", "p9"] }],
        problems: ["cites p9, which was not given"],
        model: "claude-test",
        prompt_version: "answer_v1",
        stop_reason: "end_turn",
        input_tokens: 10,
        output_tokens: 5,
        cached: true,
      },
    };
    const fetchMock = vi.fn(async (url: string, _init?: RequestInit) =>
      new Response(JSON.stringify(url.endsWith("/ask") ? ask : url.endsWith("/configs") ? withGeneration : { questions: [] })),
    );
    vi.stubGlobal("fetch", fetchMock);
    render(<Playground />);
    fireEvent.change(await screen.findByLabelText("Question"), { target: { value: "ما صافي الربح؟" } });
    const write = await screen.findByRole("button", { name: "Write an answer" });
    expect(write).toHaveAttribute("title", expect.stringContaining("The config's answer model writes")); // names no provider
    fireEvent.click(write);

    const box = await screen.findByRole("region", { name: "Answer" });
    expect(box).toHaveTextContent("صافي الربح ٥٠٠");
    expect(screen.getByText("p9")).toHaveClass("bad");
    expect(screen.getByRole("note")).toHaveTextContent("cites p9");
    const post = fetchMock.mock.calls.find((c) => c[0].endsWith("/ask"));
    expect(JSON.parse(String(post?.[1]?.body))).toEqual({ query: "ما صافي الربح؟", config: "default", system: "bm25" });
  });

  it("points to a generation config when the chosen one cannot answer", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => new Response(JSON.stringify(url.endsWith("/configs") ? configs : { questions: [] }))),
    );
    render(<Playground />);
    expect(await screen.findByText(/config with an answer model/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Write an answer" })).toBeNull();
  });
});
