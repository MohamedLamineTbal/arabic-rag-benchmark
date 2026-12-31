/** Plain-language names for terms the API uses. The exact term stays available as a tooltip. */

import type { RetrieverName } from "./api";

export const RETRIEVER_LABEL: Record<RetrieverName, string> = {
  bm25: "keyword search (BM25)",
  dense: "semantic search (embeddings)",
  hybrid: "keyword + semantic (hybrid)",
  rerank: "reranked by a cross-encoder",
};

/** Says that only one language's passages were searched (cross-lingual questions, decision 020). */
export function searchedNote(lang: "ar" | "en"): string {
  const name = lang === "ar" ? "Arabic" : "English";
  const category = lang === "ar" ? "en_to_ar" : "ar_to_en";
  return `Searched only the ${name} passages, as the benchmark does for ${category} questions.`;
}

/** How a config is marked in pickers when the API server was started with it. */
export const SERVED = "server default";

/**
 * A chunking tag such as `sentences-300-50-400` or `articles-300-50-400-min20`, in words.
 * Tags in another form are returned unchanged.
 */
export function describeChunking(tag: string): string {
  const m = /^(sentences|articles)-(\d+)-(\d+)-(\d+)(?:-min(\d+))?$/.exec(tag);
  if (!m) return tag;
  const [, strategy, target, overlap] = m;
  const unit = strategy === "articles" ? "legal-article chunks" : "chunks";
  return `${unit} of about ${target} words, ${overlap} words of overlap`;
}
