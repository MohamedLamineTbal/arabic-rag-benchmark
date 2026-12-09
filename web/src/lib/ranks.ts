/** Side-by-side comparison helpers for the Retrieval Playground. */

import type { Hit } from "./api";

/** How a passage moved compared with the reference method. */
export type RankChange =
  | { kind: "reference" } // this is the reference column
  | { kind: "same" }
  | { kind: "up" | "down"; by: number; from: number }
  | { kind: "new" }; // not in the reference method's results

/** The change of each hit's rank against the reference method's hits (same k). */
export function rankChanges(hits: Hit[], reference: Hit[] | undefined): RankChange[] {
  if (reference === undefined) return hits.map(() => ({ kind: "reference" }));
  const refRank = new Map(reference.map((h) => [h.passage.passage_id, h.rank]));
  return hits.map((h) => {
    const from = refRank.get(h.passage.passage_id);
    if (from === undefined) return { kind: "new" };
    if (from === h.rank) return { kind: "same" };
    return from > h.rank ? { kind: "up", by: from - h.rank, from } : { kind: "down", by: h.rank - from, from };
  });
}

/** Short label for a rank change, e.g. "↑2 (was 5)". */
export function changeLabel(change: RankChange, referenceName: string): string {
  switch (change.kind) {
    case "reference":
      return "";
    case "same":
      return `= same rank as ${referenceName}`;
    case "new":
      return `new: not in ${referenceName}'s results`;
    case "up":
      return `↑${change.by} (rank ${change.from} in ${referenceName})`;
    case "down":
      return `↓${change.by} (rank ${change.from} in ${referenceName})`;
  }
}

/** Parse passage ids typed by a person: separated by spaces, commas or new lines. */
export function parseIds(text: string): string[] {
  return [...new Set(text.split(/[\s,]+/).filter(Boolean))];
}

/** Whether labelled evidence was retrieved, and at which rank. */
export interface Evidence {
  labelled: number; // how many labelled passages
  found: { id: string; rank: number }[]; // labelled passages in the results, best first
  firstRank: number | null;
}

export function evidence(hits: Hit[], relevant: string[]): Evidence {
  const wanted = new Set(relevant);
  const found = hits
    .filter((h) => wanted.has(h.passage.passage_id))
    .map((h) => ({ id: h.passage.passage_id, rank: h.rank }));
  return { labelled: wanted.size, found, firstRank: found[0]?.rank ?? null };
}
