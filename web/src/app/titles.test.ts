import type { Metadata } from "next";
import { metadata as datasets } from "./datasets/page";
import { metadata as lab } from "./lab/page";
import { metadata as layout } from "./layout";
import { metadata as playground } from "./page";
import { metadata as reports } from "./reports/page";
import { generateMetadata as runMetadata } from "./runs/[id]/page";
import { metadata as runs } from "./runs/page";

describe("browser tab titles", () => {
  it("names the page first, so open tabs can be told apart", async () => {
    const run: Metadata = await runMetadata({ params: Promise.resolve({ id: "20260101-120000_lab%20a" }) });
    expect(layout.title).toEqual({ default: "Arabic RAG Benchmark", template: "%s · Arabic RAG Benchmark" });
    expect(playground.title).toEqual({ absolute: "Playground · Arabic RAG Benchmark" });
    expect([lab, datasets, reports, runs, run].map((m) => m.title)).toEqual([
      "Experiment Lab",
      "Datasets",
      "Reports",
      "Runs",
      "20260101-120000_lab a",
    ]);
  });
});
