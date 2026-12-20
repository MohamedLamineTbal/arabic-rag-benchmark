"use client";

import { useState } from "react";
import { highlight, previewStart, wordCount } from "@/lib/highlight";
import { htmlLang, textDir } from "@/lib/text";

/** Passages longer than this many words start as a short preview when `collapsible`. */
export const PREVIEW_WORDS = 60;

function Marked({ text, terms }: { text: string; terms: string[] }) {
  return (
    <>
      {highlight(text, terms).map((s, i) => (s.hit ? <mark key={i}>{s.text}</mark> : s.text))}
    </>
  );
}

/**
 * Passage text: Arabic right to left in an Arabic font. `display` is the text with the
 * PDF lam-alef swap repaired (from the API); when it differs from the extracted `text`,
 * the repaired text is shown and the extracted text stays one click away. `terms` are
 * highlighted; a `collapsible` long passage starts as a few lines with a button to expand.
 */
export function PassageText({
  text,
  display,
  lang,
  className = "hit-text",
  terms = [],
  collapsible = false,
}: {
  text: string;
  display?: string;
  lang?: string;
  className?: string;
  terms?: string[];
  collapsible?: boolean;
}) {
  const shown = display ?? text;
  const long = collapsible && wordCount(shown) > PREVIEW_WORDS;
  const [open, setOpen] = useState(false);
  const clamped = long && !open;
  // A collapsed preview starts just before the first matching word, so it shows why the passage matched.
  const from = clamped ? previewStart(shown, terms) : 0;
  return (
    <>
      <p
        className={`${className}${clamped ? " clamped" : ""}`}
        dir={textDir(lang, shown)}
        lang={htmlLang(lang, shown)}
      >
        {from > 0 && "… "}
        <Marked text={from > 0 ? shown.slice(from) : shown} terms={terms} />
      </p>
      {long && (
        <button type="button" className="link-button" aria-expanded={open} onClick={() => setOpen(!open)}>
          {open ? "Show less" : `Show full passage (${wordCount(shown)} words)`}
        </button>
      )}
      {shown !== text && (
        <details className="extracted-text">
          <summary>Arabic letters repaired for display · show the extracted text</summary>
          <p className={className} dir={textDir(lang, text)} lang={htmlLang(lang, text)}>
            {text}
          </p>
        </details>
      )}
    </>
  );
}
