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
      new Response(JSON.stringify(url.endsWith("/configs") ? configs : search), { status: 200 }),
    );
    vi.stubGlobal("fetch", fetchMock);
    render(<Playground initialRelevant="p1" />);

    const dense = await screen.findByRole("checkbox", { name: /dense/ });
    expect(dense).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Question"), { target: { value: "ما صافي الربح؟" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));

    expect(await screen.findByText("صافي الربح ٥٠٠")).toHaveAttribute("dir", "rtl");
    expect(screen.getByTestId("evidence")).toHaveTextContent("found at rank 1");
    const body = JSON.parse(String(fetchMock.mock.calls[1]?.[1]?.body));
    expect(body).toEqual({ query: "ما صافي الربح؟", config: "default", systems: ["bm25"], k: 10 });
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
