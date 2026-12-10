import { api, ApiError, errorDetail, request } from "./api";

function fakeFetch(status: number, body: unknown) {
  const calls: { url: string; init: RequestInit }[] = [];
  const fetcher = (async (url: string, init: RequestInit) => {
    calls.push({ url, init });
    return new Response(typeof body === "string" ? body : JSON.stringify(body), { status });
  }) as unknown as typeof fetch;
  return { fetcher, calls };
}

describe("request", () => {
  it("calls the proxied backend path and parses JSON", async () => {
    const { fetcher, calls } = fakeFetch(200, { status: "ok", version: "0.1", config: "default" });
    const health = await api.health(fetcher);
    expect(health.config).toBe("default");
    expect(calls[0]?.url).toBe("/api/health");
  });

  it("sends search requests as JSON", async () => {
    const { fetcher, calls } = fakeFetch(200, { config: "default", query: "q", k: 5, results: {} });
    await api.search({ query: "q", systems: ["bm25"], k: 5 }, fetcher);
    expect(calls[0]?.init.method).toBe("POST");
    expect(JSON.parse(String(calls[0]?.init.body))).toEqual({ query: "q", systems: ["bm25"], k: 5 });
    expect((calls[0]?.init.headers as Record<string, string>)["Content-Type"]).toBe("application/json");
  });

  it("puts filters in the query string and escapes ids", async () => {
    const { fetcher, calls } = fakeFetch(200, { run_id: "a b", columns: [], rows: [] });
    await api.queries("a b", { system: "bm25" }, fetcher);
    expect(calls[0]?.url).toBe("/api/runs/a%20b/queries?system=bm25");
  });

  it("raises the backend's message on errors", async () => {
    const { fetcher } = fakeFetch(409, { detail: "config 'x' is not ingested" });
    await expect(request("/search", {}, fetcher)).rejects.toEqual(
      new ApiError(409, "config 'x' is not ingested"),
    );
  });
});

describe("errorDetail", () => {
  it("joins FastAPI validation errors", () => {
    const body = { detail: [{ loc: ["body", "query"], msg: "too short" }] };
    expect(errorDetail(body, "x")).toBe("body.query: too short");
  });
  it("falls back when the body has no detail", () => {
    expect(errorDetail("oops", "Bad Gateway")).toBe("Bad Gateway");
  });
});

describe("dataset calls", () => {
  it("uploads a PDF as multipart with its provenance and leaves the content type to the browser", async () => {
    const { fetcher, calls } = fakeFetch(201, { doc_id: "d1" });
    const meta = {
      doc_id: "d1",
      title: "T",
      lang: "ar" as const,
      type: "policy",
      publisher: "P",
      source: "https://example.org/d1.pdf",
      license: "CC-BY-4.0",
      date: "2026-01-31",
      notes: "",
    };
    await api.upload("hr", meta, new Blob(["%PDF-1.7"]), fetcher);
    const body = calls[0]?.init.body as FormData;
    expect(calls[0]?.url).toBe("/api/collections/hr/documents");
    expect(body.get("license")).toBe("CC-BY-4.0");
    expect(body.get("notes")).toBeNull();
    expect(body.get("file")).toBeInstanceOf(Blob);
    expect(calls[0]?.init.headers).toBeUndefined();
  });

  it("names the config whose settings are used", async () => {
    const { fetcher, calls } = fakeFetch(200, { pages: [] });
    await api.pages("hr", "d1", "default", fetcher);
    expect(calls[0]?.url).toBe("/api/collections/hr/documents/d1/pages?config=default");
  });

  it("shows every problem the question validator lists", async () => {
    const { fetcher } = fakeFetch(422, { detail: ["q001: unknown passage x", "q001: duplicate id"] });
    await expect(
      api.saveConfigQuestion("default", { question: "q", category: "simple_ar", relevant: ["x"] }, fetcher),
    ).rejects.toEqual(new ApiError(422, "q001: unknown passage x; q001: duplicate id"));
  });
});
