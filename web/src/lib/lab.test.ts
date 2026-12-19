import type { ConfigDetail } from "./api";
import { formFromDetail, needsLabelMapping, normalizationChanges, problems, toDraft } from "./lab";

const chunking = { strategy: "sentences" as const, target_words: 300, overlap_words: 50, max_sentence_words: 400, min_article_words: 0 };

const detail: ConfigDetail = {
  name: "default",
  yaml: "seed: 1\n",
  chunking,
  labels: { chunking: "sentences-300-50-400", settings: chunking, min_overlap: null },
  systems: [
    { name: "bm25", retriever: "bm25" },
    { name: "dense", retriever: "dense", dense_model: null },
  ],
  baseline: "bm25",
  dense_models: [{ key: "default", model: "intfloat/multilingual-e5-base", revision: "a".repeat(40) }],
  rerank: null,
  top_k: 100,
  ks: [1, 5, 10],
  headline_metric: "recall@10",
};

describe("lab form", () => {
  it("starts as a copy of the base config and needs only a name", () => {
    const form = formFromDetail(detail);
    expect(problems(form, detail)).toEqual([expect.stringContaining("Config name")]);
    expect(problems({ ...form, name: "lab_1" }, detail)).toEqual([]);
  });

  it("asks the person for the label overlap when the chunking changes, never defaults it", () => {
    const form = { ...formFromDetail(detail), name: "small", chunking: { ...chunking, target_words: 150, overlap_words: 30 } };
    expect(needsLabelMapping(form, detail)).toBe(true);
    expect(problems(form, detail).join()).toContain("word overlap");
    const chosen = { ...form, labelsMinOverlap: "0.5" };
    expect(problems(chosen, detail)).toEqual([]);
    expect(toDraft(chosen, detail).labels_min_overlap).toBe(0.5);
  });

  it("sends no overlap when the chunking is the labels' own", () => {
    expect(toDraft({ ...formFromDetail(detail), name: "x" }, detail).labels_min_overlap).toBeNull();
  });

  it("rejects bad methods, baselines and overlaps", () => {
    const form = {
      ...formFromDetail(detail),
      name: "x",
      systems: [{ name: "BM 25", retriever: "rerank" as const }, { name: "BM 25", retriever: "bm25" as const }],
      baseline: "dense",
      chunking: { ...chunking, overlap_words: 300 },
      labelsMinOverlap: "0.5",
    };
    const found = problems(form, detail).join("\n");
    expect(found).toContain("lowercase");
    expect(found).toContain("unique");
    expect(found).toContain("baseline");
    expect(found).toContain("Overlap must be smaller");
    expect(found).toContain("no reranker");
  });

  it("keeps the embedding model only for methods that use one", () => {
    const form = {
      ...formFromDetail(detail),
      name: "x",
      systems: [
        { name: "bm25", retriever: "bm25" as const, dense_model: "bge" },
        { name: "dense", retriever: "dense" as const, dense_model: "bge", normalization: { alef: false } },
      ],
    };
    expect(toDraft(form, detail).systems).toEqual([
      { name: "bm25", retriever: "bm25" },
      { name: "dense", retriever: "dense", dense_model: "bge", normalization: { alef: false } },
    ]);
  });

  it("treats null normalization fields as no change, as the API sends them", () => {
    const unset = { alef: null, ta_marbuta: null, alef_maqsura: null, diacritics: null, tatweel: null, digits: null, lam_alef: null, prefixes: null };
    expect(normalizationChanges(unset)).toEqual({});
    expect(normalizationChanges({ ...unset, alef: false, lam_alef: true })).toEqual({ alef: false, lam_alef: true });
    expect(normalizationChanges(undefined)).toEqual({});
    const form = {
      ...formFromDetail(detail),
      name: "x",
      systems: [
        { name: "bm25", retriever: "bm25" as const, normalization: unset },
        { name: "bm25_raw", retriever: "bm25" as const, normalization: { ...unset, diacritics: false } },
      ],
    };
    expect(toDraft(form, detail).systems).toEqual([
      { name: "bm25", retriever: "bm25" },
      { name: "bm25_raw", retriever: "bm25", normalization: { diacritics: false } },
    ]);
  });
});
