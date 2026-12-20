/**
 * Which words of a passage to highlight for a question. Display only: it does not
 * change what is retrieved or how it is scored. Words match after a light folding
 * (case, Arabic diacritics and tatweel, alef forms, alef maqsura, ta marbuta,
 * Arabic-Indic digits) and with common Arabic one-letter proclitics and the article
 * removed, so "الإجازة" in a question also marks "والاجازة" in a passage.
 */

const WORD = /[\p{L}\p{N}\p{M}]+/gu;

const STOPWORDS = new Set([
  // English
  "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does", "for", "from", "how", "in", "is", "it",
  "many", "much", "of", "on", "or", "the", "to", "was", "what", "when", "where", "which", "who", "why", "with",
  // Arabic (already folded)
  "في", "من", "علي", "الي", "عن", "ما", "ماذا", "كم", "هل", "ان", "او", "هو", "هي", "ذلك", "هذا", "هذه", "التي",
  "الذي", "مع", "كيف", "متي", "اين", "لماذا", "لا", "قد", "كل", "بعد", "قبل", "حسب",
]);

const PREFIXES = ["وال", "بال", "فال", "كال", "لل", "ال", "و", "ب", "ل", "ف", "ك"];

/** Fold a word so spelling variants compare equal. */
export function fold(word: string): string {
  return word
    .toLowerCase()
    .replace(/[\u064B-\u0652\u0670\u0640]/g, "")
    .replace(/[أإآٱ]/g, "ا")
    .replace(/ى/g, "ي")
    .replace(/ة/g, "ه")
    .replace(/[٠-٩]/g, (d) => String(d.charCodeAt(0) - 0x0660))
    .replace(/[۰-۹]/g, (d) => String(d.charCodeAt(0) - 0x06f0));
}

/** A folded word and its forms without a leading article or proclitic. */
function forms(folded: string): string[] {
  const out = [folded];
  for (const p of PREFIXES) {
    if (folded.startsWith(p) && folded.length - p.length >= 2) out.push(folded.slice(p.length));
  }
  return out;
}

/** The question's content words, folded: stopwords and one-letter words are left out. */
export function queryTerms(query: string): string[] {
  const terms = new Set<string>();
  for (const word of query.match(WORD) ?? []) {
    const f = fold(word);
    if (f.length < 2 || STOPWORDS.has(f)) continue;
    for (const form of forms(f)) if (form.length >= 2 && !STOPWORDS.has(form)) terms.add(form);
  }
  return [...terms];
}

export interface Segment {
  text: string;
  hit: boolean;
}

/** The text cut into runs, with `hit` on the words that match a term. Joining the runs gives the text back. */
export function highlight(text: string, terms: string[]): Segment[] {
  if (terms.length === 0) return [{ text, hit: false }];
  const wanted = new Set(terms);
  const out: Segment[] = [];
  let last = 0;
  for (const m of text.matchAll(WORD)) {
    const start = m.index ?? 0;
    if (!forms(fold(m[0])).some((f) => wanted.has(f))) continue;
    if (start > last) out.push({ text: text.slice(last, start), hit: false });
    out.push({ text: m[0], hit: true });
    last = start + m[0].length;
  }
  if (last < text.length) out.push({ text: text.slice(last), hit: false });
  return out;
}

/** Words in a text, as the passage preview counts them. */
export function wordCount(text: string): number {
  return (text.match(WORD) ?? []).length;
}

/**
 * Where a collapsed preview should start so that it shows the first matching word:
 * a few words before that word, or 0 when it is already near the start (or nothing matches).
 */
export function previewStart(text: string, terms: string[], wordsBefore = 8, nearStart = 20): number {
  if (terms.length === 0) return 0;
  const wanted = new Set(terms);
  const starts: number[] = [];
  for (const m of text.matchAll(WORD)) {
    starts.push(m.index ?? 0);
    if (forms(fold(m[0])).some((f) => wanted.has(f))) {
      const at = starts.length - 1;
      return at < nearStart ? 0 : (starts[at - wordsBefore] ?? 0);
    }
  }
  return 0;
}
