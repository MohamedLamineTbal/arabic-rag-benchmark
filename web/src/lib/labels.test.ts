import { describeChunking, RETRIEVER_LABEL } from "./labels";

describe("labels", () => {
  it("describes chunking tags in words and leaves other tags as they are", () => {
    expect(describeChunking("sentences-300-50-400")).toBe("chunks of about 300 words, 50 words of overlap");
    expect(describeChunking("articles-200-0-400-min20")).toBe(
      "legal-article chunks of about 200 words, 0 words of overlap",
    );
    expect(describeChunking("custom")).toBe("custom");
  });

  it("names every retriever", () => {
    expect(Object.keys(RETRIEVER_LABEL).sort()).toEqual(["bm25", "dense", "hybrid", "rerank"]);
  });
});
