import { fold, highlight, previewStart, queryTerms, wordCount } from "./highlight";

const marked = (text: string, query: string) =>
  highlight(text, queryTerms(query))
    .filter((s) => s.hit)
    .map((s) => s.text);

describe("highlight", () => {
  it("folds Arabic spelling variants and digits", () => {
    expect(fold("الإجازة")).toBe("الاجازه");
    expect(fold("مُدَّة")).toBe("مده");
    expect(fold("على")).toBe("علي");
    expect(fold("٥٠٠")).toBe("500");
    expect(fold("Annual")).toBe("annual");
  });

  it("keeps the question's content words and drops stopwords", () => {
    expect(queryTerms("How many hours does an employee work?")).toEqual(["hours", "employee", "work"]);
    expect(queryTerms("كم مدة الإجازة؟")).toEqual(["مده", "الاجازه", "اجازه"]);
  });

  it("marks words across spelling variants and Arabic proclitics", () => {
    expect(marked("يحق للعامل والاجازة السنويه", "الإجازة السنوية للعامل")).toEqual(["للعامل", "والاجازة", "السنويه"]);
    expect(marked("Working hours are eight hours per day.", "how many HOURS")).toEqual(["hours", "hours"]);
    expect(marked("صافي الربح ٥٠٠", "ما صافي الربح 500؟")).toEqual(["صافي", "الربح", "٥٠٠"]);
  });

  it("gives the text back unchanged when joined", () => {
    const text = "يحق للعامل، الحصول على إجازة (21 يوماً).";
    expect(highlight(text, queryTerms("إجازة العامل")).map((s) => s.text).join("")).toBe(text);
    expect(highlight(text, [])).toEqual([{ text, hit: false }]);
  });

  it("counts words in Arabic and English", () => {
    expect(wordCount("يحق للعامل إجازة. Annual leave")).toBe(5);
  });

  it("starts a preview a few words before the first match when the match is far in", () => {
    const words = Array.from({ length: 40 }, (_, i) => `w${i}`);
    const text = [...words, "leave", "days"].join(" ");
    expect(text.slice(previewStart(text, queryTerms("annual leave")))).toBe(
      "w32 w33 w34 w35 w36 w37 w38 w39 leave days",
    );
    expect(previewStart("leave of 21 days " + words.join(" "), queryTerms("leave"))).toBe(0);
    expect(previewStart(text, queryTerms("salary"))).toBe(0);
  });
});
