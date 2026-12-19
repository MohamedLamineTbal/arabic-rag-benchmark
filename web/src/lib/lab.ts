/** Experiment Lab form state: what the person chose, checked before it is sent. */

import type { Chunking, ConfigDetail, ConfigDraft, NormalizationOverride, RetrieverName, SystemConfig } from "./api";

export const NAME = /^[A-Za-z0-9_-]{1,64}$/;
export const SYSTEM_NAME = /^[a-z0-9_]+$/;
export const USES_EMBEDDINGS: RetrieverName[] = ["dense", "hybrid", "rerank"];

export interface LabForm {
  base: string;
  name: string;
  description: string;
  chunking: Chunking;
  systems: SystemConfig[];
  baseline: string;
  rerankFirstStage: "bm25" | "dense" | "hybrid" | null;
  rerankCandidates: number | null;
  labelsMinOverlap: string; // typed by the person; empty until they choose
}

/** The rules a method changes from the config's normalization; null means "as in the config". */
export function normalizationChanges(n: NormalizationOverride | undefined): NormalizationOverride {
  return Object.fromEntries(Object.entries(n ?? {}).filter(([, v]) => v !== null && v !== undefined));
}

/** A form that starts as an exact copy of the base config. */
export function formFromDetail(detail: ConfigDetail): LabForm {
  return {
    base: detail.name,
    name: "",
    description: "",
    chunking: { ...detail.chunking },
    systems: detail.systems.map((s) => ({ ...s })),
    baseline: detail.baseline,
    rerankFirstStage: detail.rerank?.first_stage ?? null,
    rerankCandidates: detail.rerank?.candidates ?? null,
    labelsMinOverlap: detail.labels.min_overlap === null ? "" : String(detail.labels.min_overlap),
  };
}

export function sameChunking(a: Chunking, b: Chunking): boolean {
  return (
    a.strategy === b.strategy &&
    a.target_words === b.target_words &&
    a.overlap_words === b.overlap_words &&
    a.max_sentence_words === b.max_sentence_words &&
    (a.strategy !== "articles" || a.min_article_words === b.min_article_words)
  );
}

/** True when labels must be mapped to this chunking by overlap (decision 009). */
export function needsLabelMapping(form: LabForm, detail: ConfigDetail): boolean {
  return !sameChunking(form.chunking, detail.labels.settings);
}

/** Everything wrong with the form, in words; empty when it can be saved. */
export function problems(form: LabForm, detail: ConfigDetail): string[] {
  const out: string[] = [];
  if (!NAME.test(form.name)) out.push("Config name: letters, digits, - and _ only (up to 64).");
  const names = form.systems.map((s) => s.name);
  if (form.systems.length === 0) out.push("Add at least one method.");
  for (const n of names) if (!SYSTEM_NAME.test(n)) out.push(`Method name "${n}": lowercase letters, digits and _ only.`);
  if (new Set(names).size !== names.length) out.push("Method names must be unique.");
  if (!names.includes(form.baseline)) out.push("The baseline must be one of the methods.");
  const c = form.chunking;
  if (!(c.target_words > 0)) out.push("Chunk size must be positive.");
  if (!(c.overlap_words >= 0 && c.overlap_words < c.target_words)) out.push("Overlap must be smaller than the chunk size.");
  if (form.systems.some((s) => s.retriever === "rerank") && detail.rerank === null) {
    out.push("The base config has no reranker; rerank methods cannot run.");
  }
  if (needsLabelMapping(form, detail)) {
    const v = Number(form.labelsMinOverlap);
    if (form.labelsMinOverlap.trim() === "" || !(v > 0 && v <= 1)) {
      out.push(
        `This chunking differs from the one the labels were written on (${detail.labels.chunking}): ` +
          "choose the word overlap that maps labels to it (between 0 and 1).",
      );
    }
  }
  return out;
}

/** The request body: only what differs is meaningful, but sending all of it is explicit. */
export function toDraft(form: LabForm, detail: ConfigDetail): ConfigDraft {
  const mapping = needsLabelMapping(form, detail);
  return {
    name: form.name,
    base: form.base,
    description: form.description,
    chunking: form.chunking,
    systems: form.systems.map((s) => {
      const out: SystemConfig = { name: s.name, retriever: s.retriever };
      const changes = normalizationChanges(s.normalization);
      if (Object.keys(changes).length) out.normalization = changes;
      if (USES_EMBEDDINGS.includes(s.retriever) && s.dense_model && s.dense_model !== "default") {
        out.dense_model = s.dense_model;
      }
      return out;
    }),
    baseline: form.baseline,
    rerank_first_stage: detail.rerank ? form.rerankFirstStage : null,
    rerank_candidates: detail.rerank ? form.rerankCandidates : null,
    labels_min_overlap: mapping ? Number(form.labelsMinOverlap) : null,
  };
}
