import { render, screen } from "@testing-library/react";
import type { Hit } from "@/lib/api";
import { ResultColumn } from "./ResultColumn";

function hit(id: string, rank: number, lang: "ar" | "en", text: string, flags: string[] = []): Hit {
  return {
    rank,
    score: 2.5 / rank,
    passage: { passage_id: id, doc_id: "doc", title: "Board report", lang, page_start: 3, page_end: 3, text, flags },
  };
}

const bm25 = [hit("p1", 1, "ar", "صافي الربح"), hit("p2", 2, "en", "Net profit")];
const dense = [hit("p2", 1, "en", "Net profit"), hit("p3", 2, "ar", "الإيرادات", ["reversed"])];

describe("ResultColumn", () => {
  it("shows Arabic passages right to left and English left to right", () => {
    render(<ResultColumn system="bm25" hits={bm25} reference="bm25" referenceHits={bm25} relevant={[]} />);
    expect(screen.getByText("صافي الربح")).toHaveAttribute("dir", "rtl");
    expect(screen.getByText("صافي الربح")).toHaveAttribute("lang", "ar");
    expect(screen.getByText("Net profit")).toHaveAttribute("dir", "ltr");
  });

  it("shows rank changes against the reference and extraction flags", () => {
    render(<ResultColumn system="dense" hits={dense} reference="bm25" referenceHits={bm25} relevant={[]} />);
    expect(screen.getByText("↑1")).toBeInTheDocument();
    expect(screen.getByText("new")).toBeInTheDocument();
    expect(screen.getByText("reversed")).toBeInTheDocument();
  });

  it("says whether the labelled evidence was retrieved", () => {
    const { rerender } = render(
      <ResultColumn system="dense" hits={dense} reference="bm25" referenceHits={bm25} relevant={["p3"]} />,
    );
    expect(screen.getByTestId("evidence")).toHaveTextContent("found at rank 2");
    rerender(<ResultColumn system="bm25" hits={bm25} reference="bm25" referenceHits={bm25} relevant={["p3"]} />);
    expect(screen.getByTestId("evidence")).toHaveTextContent("not retrieved in the top 2");
  });
});
