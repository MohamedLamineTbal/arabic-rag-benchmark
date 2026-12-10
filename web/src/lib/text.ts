/** How passage text is shown: Arabic right to left, English left to right. */

export type Lang = "ar" | "en" | "mixed";

const ARABIC = /[؀-ۿݐ-ݿࢠ-ࣿﭐ-﷿ﹰ-﻿]/;

/** True when the text contains any Arabic letter. */
export function hasArabic(text: string): boolean {
  return ARABIC.test(text);
}

/**
 * The `dir` attribute for a passage. Arabic is right to left; mixed text lets the
 * browser pick from the first strong character, so an Arabic sentence with English
 * terms still reads right to left.
 */
export function textDir(lang: Lang | string | null | undefined, text = ""): "rtl" | "ltr" | "auto" {
  if (lang === "ar") return "rtl";
  if (lang === "en") return "ltr";
  if (lang === "mixed") return "auto";
  return hasArabic(text) ? "auto" : "ltr";
}

/** The `lang` attribute: Arabic text gets `ar` so the Arabic font and shaping apply. */
export function htmlLang(lang: Lang | string | null | undefined, text = ""): string | undefined {
  if (lang === "ar") return "ar";
  if (lang === "en") return "en";
  return hasArabic(text) ? "ar" : undefined;
}
