/** Helpers for the Datasets page: finding passages to tick and checking a question. */

import type { Category, DocumentUpload, QuestionCreate, StoredPassage } from "./api";

/** Passages whose id, extracted text or shown text contains every word typed (case-insensitive). */
export function filterPassages<P extends Pick<StoredPassage, "passage_id" | "text" | "display_text">>(
  passages: P[],
  typed: string,
): P[] {
  const words = typed.toLowerCase().split(/\s+/).filter(Boolean);
  if (words.length === 0) return passages;
  return passages.filter((p) => {
    const hay = `${p.passage_id} ${p.text} ${p.display_text ?? ""}`.toLowerCase();
    return words.every((w) => hay.includes(w));
  });
}

export function toggle(ids: string[], id: string): string[] {
  return ids.includes(id) ? ids.filter((x) => x !== id) : [...ids, id];
}

/** What stops a question from being saved, before the server's validator sees it. */
export function questionProblems(q: { question: string; category: Category | ""; relevant: string[] }): string[] {
  const out: string[] = [];
  if (!q.question.trim()) out.push("Write the question.");
  if (!q.category) out.push("Choose a category.");
  if (q.category === "no_answer" && q.relevant.length > 0) out.push("A no_answer question has no answering passage: untick them.");
  if (q.category && q.category !== "no_answer" && q.relevant.length === 0) {
    out.push("Tick the passages that answer it (or choose no_answer).");
  }
  return out;
}

/** The request body: exactly what the person typed and ticked. */
export function questionBody(q: { qid: string; question: string; category: Category; relevant: string[]; notes: string }): QuestionCreate {
  return {
    qid: q.qid.trim() || null,
    question: q.question.trim(),
    category: q.category,
    relevant: q.relevant,
    notes: q.notes.trim(),
  };
}

/** The upload fields the server requires, in form order, with the names the form shows. */
export const REQUIRED_UPLOAD: [keyof DocumentUpload, string][] = [
  ["doc_id", "Document id"],
  ["title", "Title"],
  ["type", "Type"],
  ["publisher", "Publisher"],
  ["source", "Source"],
  ["license", "License"],
  ["date", "Date"],
];

/** What the upload form still needs before it can be sent, as the form names it. */
export function uploadMissing(meta: DocumentUpload, file: File | null): string[] {
  const missing = file ? [] : ["PDF file"];
  for (const [key, name] of REQUIRED_UPLOAD) if (!String(meta[key] ?? "").trim()) missing.push(name);
  return missing;
}
