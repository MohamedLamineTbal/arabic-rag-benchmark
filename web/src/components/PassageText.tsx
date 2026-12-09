import { htmlLang, textDir } from "@/lib/text";

/** Passage text as users saw it: Arabic right to left in an Arabic font. */
export function PassageText({ text, lang, className = "hit-text" }: { text: string; lang?: string; className?: string }) {
  return (
    <p className={className} dir={textDir(lang, text)} lang={htmlLang(lang, text)}>
      {text}
    </p>
  );
}
