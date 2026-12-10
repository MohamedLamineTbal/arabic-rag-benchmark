import type { Hit } from "./api";
import { changeLabel, evidence, parseIds, rankChanges } from "./ranks";

function hit(id: string, rank: number): Hit {
  return {
    rank,
    score: 1 / rank,
    passage: { passage_id: id, doc_id: "d", title: null, lang: "ar", page_start: 1, page_end: 1, text: "", flags: [] },
  };
}

describe("rankChanges", () => {
  const ref = [hit("a", 1), hit("b", 2), hit("c", 3)];

  it("marks the reference column", () => {
    expect(rankChanges(ref, undefined)).toEqual([{ kind: "reference" }, { kind: "reference" }, { kind: "reference" }]);
  });

  it("finds moves up, down, unchanged and new passages", () => {
    const other = [hit("c", 1), hit("b", 2), hit("a", 3), hit("z", 4)];
    expect(rankChanges(other, ref)).toEqual([
      { kind: "up", by: 2, from: 3 },
      { kind: "same" },
      { kind: "down", by: 2, from: 1 },
      { kind: "new" },
    ]);
  });

  it("labels changes for people", () => {
    expect(changeLabel({ kind: "up", by: 2, from: 3 }, "bm25")).toBe("↑2 (rank 3 in bm25)");
    expect(changeLabel({ kind: "new" }, "bm25")).toBe("new: not in bm25's results");
  });
});

describe("evidence", () => {
  it("reports the first rank of a labelled passage", () => {
    const e = evidence([hit("a", 1), hit("b", 2), hit("c", 3)], ["c", "b"]);
    expect(e.firstRank).toBe(2);
    expect(e.found.map((f) => f.id)).toEqual(["b", "c"]);
    expect(e.labelled).toBe(2);
  });

  it("reports a miss", () => {
    expect(evidence([hit("a", 1)], ["x"]).firstRank).toBeNull();
  });
});

describe("parseIds", () => {
  it("splits on spaces, commas and lines and drops repeats", () => {
    expect(parseIds("a, b\nc  a")).toEqual(["a", "b", "c"]);
  });
});
