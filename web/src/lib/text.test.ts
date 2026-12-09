import { hasArabic, htmlLang, textDir } from "./text";

describe("textDir", () => {
  it("shows Arabic passages right to left", () => {
    expect(textDir("ar", "صافي الربح")).toBe("rtl");
  });
  it("shows English passages left to right", () => {
    expect(textDir("en", "Net profit")).toBe("ltr");
  });
  it("lets the browser decide for mixed passages", () => {
    expect(textDir("mixed", "صافي الربح net profit")).toBe("auto");
  });
  it("falls back on the text when the language is unknown", () => {
    expect(textDir(undefined, "الربح")).toBe("auto");
    expect(textDir(undefined, "profit")).toBe("ltr");
  });
});

describe("htmlLang", () => {
  it("marks Arabic text so the Arabic font applies", () => {
    expect(htmlLang("ar")).toBe("ar");
    expect(htmlLang("mixed", "تقرير report")).toBe("ar");
    expect(htmlLang("mixed", "report")).toBeUndefined();
  });
});

describe("hasArabic", () => {
  it("detects Arabic letters and presentation forms", () => {
    expect(hasArabic("abc")).toBe(false);
    expect(hasArabic("ﻻ")).toBe(true);
  });
});
