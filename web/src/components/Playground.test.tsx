import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { vi } from "vitest";
import type { ConfigInfo, SearchResponse } from "@/lib/api";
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

describe("Playground", () => {
  afterEach(() => vi.unstubAllGlobals());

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

    expect(await screen.findByText("صافي الربح ٥٠٠")).toHaveAttribute("dir", "rtl");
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
    expect(screen.getByLabelText(/Labelled passage ids/)).toHaveValue("p1 p2");
  });

  it("shows the backend's error", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response(JSON.stringify({ detail: "backend down" }), { status: 502 })),
    );
    render(<Playground />);
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("backend down"));
  });
});
