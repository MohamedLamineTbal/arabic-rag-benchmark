import { htmlLang, textDir } from "@/lib/text";

/**
 * Passage text: Arabic right to left in an Arabic font. `display` is the text with the
 * PDF lam-alef swap repaired (from the API); when it differs from the extracted `text`,
 * the repaired text is shown and the extracted text stays one click away.
 */
export function PassageText({
  text,
  display,
  lang,
  className = "hit-text",
}: {
  text: string;
  display?: string;
  lang?: string;
  className?: string;
}) {
  const shown = display ?? text;
  return (
    <>
      <p className={className} dir={textDir(lang, shown)} lang={htmlLang(lang, shown)}>
        {shown}
      </p>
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
