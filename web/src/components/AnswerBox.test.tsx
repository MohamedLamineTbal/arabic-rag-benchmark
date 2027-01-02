import { fireEvent, render, screen } from "@testing-library/react";
import type { AskResponse } from "@/lib/api";
import { AnswerBox } from "./AnswerBox";

const abstained: AskResponse = {
  config: "generation",
  query: "سعر السهم؟",
  system: "hybrid",
  passages: [],
  answer: {
    qid: "app",
    system: "hybrid",
    question: "سعر السهم؟",
    lang: "ar",
    context: [],
    abstained: true,
    claims: [],
    problems: [],
    model: "claude-test",
    prompt_version: "answer_v1",
    stop_reason: "end_turn",
    input_tokens: 3,
    output_tokens: 2,
    cached: false,
  },
};

describe("AnswerBox", () => {
  it("says when the model found no answer instead of guessing", () => {
    render(<AnswerBox result={abstained} />);
    expect(screen.getByText("no answer in the passages")).toBeInTheDocument();
    expect(screen.getByText(/did not guess/)).toBeInTheDocument();
    expect(screen.queryByRole("note")).toBeNull();
    expect(screen.queryByText(/Searched only/)).toBeNull();
  });

  it("links a cited passage to its pages", () => {
    const passage = { passage_id: "p1", doc_id: "law_ar", title: null, lang: "ar" as const, page_start: 4, page_end: 5, text: "نص", flags: [] };
    const answer = { ...abstained.answer, abstained: false, claims: [{ text: "جواب", citations: ["p1"] }] };
    render(<AnswerBox result={{ ...abstained, answer, passages: [{ rank: 1, score: 1, passage }] }} />);
    fireEvent.click(screen.getByText("Cited passages"));
    expect(screen.getByText("p. 4–5")).toHaveAttribute("href", "/datasets?config=generation&doc=law_ar&page=4");
  });

  it("says when the answer was written from one language's passages", () => {
    render(<AnswerBox result={{ ...abstained, searched_lang: "ar" }} />);
    expect(screen.getByText(/Searched only the Arabic passages/)).toBeInTheDocument();
  });
});
