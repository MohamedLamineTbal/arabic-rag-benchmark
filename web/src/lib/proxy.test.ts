import { backendUrl, forwardHeaders } from "./proxy";

describe("backendUrl", () => {
  it("joins the base, the path and the query", () => {
    expect(backendUrl("http://api:8000/", ["runs", "abc"], "?limit=5")).toBe(
      "http://api:8000/runs/abc?limit=5",
    );
  });
  it("escapes path parts", () => {
    expect(backendUrl("http://api", ["runs", "a b"], "")).toBe("http://api/runs/a%20b");
  });
  it("returns null when no backend is configured", () => {
    expect(backendUrl(undefined, ["health"], "")).toBeNull();
    expect(backendUrl("", ["health"], "")).toBeNull();
  });
});

describe("forwardHeaders", () => {
  it("drops hop-by-hop headers and keeps the rest", () => {
    const out = forwardHeaders(new Headers({ host: "web", "content-type": "application/json" }));
    expect(out.get("host")).toBeNull();
    expect(out.get("content-type")).toBe("application/json");
  });
});
