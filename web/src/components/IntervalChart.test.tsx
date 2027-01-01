import { render, screen } from "@testing-library/react";
import { vi } from "vitest";
import { DifferenceChart, IntervalChart } from "./IntervalChart";

const mean = { mean: 0.5, low: 0.25, high: 0.75, n: 4 };
const rows = [{ group: "overall", a: mean, b: mean, diff: { ...mean, ci_excludes_zero: true } }];

/** Renders both charts in a space of the given width and returns the width each one is drawn at. */
function drawnWidths(space: number): number[] {
  vi.stubGlobal(
    "ResizeObserver",
    class {
      constructor(private report: (entries: { contentRect: { width: number } }[]) => void) {}
      observe() {
        this.report([{ contentRect: { width: space } }]);
      }
      disconnect() {}
    },
  );
  render(
    <>
      <IntervalChart rows={rows} labelA="bm25" labelB="dense" />
      <DifferenceChart rows={rows} />
    </>,
  );
  return screen.getAllByRole("img").map((svg) => Number(svg.getAttribute("viewBox")?.split(" ")[2]));
}

describe("charts", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("are drawn at the width of a narrow screen, so their text keeps its size", () => {
    expect(drawnWidths(325)).toEqual([325, 325]);
    for (const svg of screen.getAllByRole("img")) {
      const right = [...svg.querySelectorAll("line")].map((l) => Number(l.getAttribute("x2")));
      expect(Math.max(...right)).toBeLessThanOrEqual(325);
    }
  });

  it("keep one drawing width on wide screens", () => {
    expect(drawnWidths(1200)).toEqual([640, 640]);
  });
});
