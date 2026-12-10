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
