import type { Hit } from "@/lib/api";
import { changeLabel, evidence, rankChanges, type RankChange } from "@/lib/ranks";
import { Flags } from "./Flags";
import { PageLink } from "./PageLink";
import { PassageText } from "./PassageText";

function ChangeBadge({ change, reference }: { change: RankChange; reference: string }) {
  if (change.kind === "reference") return null;
  const tone = change.kind === "up" ? "good" : change.kind === "down" ? "bad" : "";
  const short =
    change.kind === "up" ? `↑${change.by}` : change.kind === "down" ? `↓${change.by}` : change.kind === "new" ? "new" : "=";
  return (
    <span className={`badge ${tone}`} title={changeLabel(change, reference)}>
      {short}
    </span>
  );
}

function EvidenceLine({ hits, relevant }: { hits: Hit[]; relevant: string[] }) {
  if (relevant.length === 0) return null;
  const e = evidence(hits, relevant);
  if (e.firstRank === null) {
    return (
      <p className="badge bad" data-testid="evidence">
        Correct passage not found
        {hits.length === 0 ? ": no passages returned" : ` in the top ${hits.length}`}
      </p>
    );
  }
  return (
    <p className="badge good" data-testid="evidence">
      Correct passage found at rank {e.firstRank} ({e.found.length} of {e.labelled} found)
    </p>
  );
}

export function ResultColumn({
  system,
  hits,
  reference,
  referenceHits,
  relevant,
  terms = [],
  config,
}: {
  system: string;
  hits: Hit[];
  reference: string;
  referenceHits: Hit[] | undefined;
  relevant: string[];
  terms?: string[];
  config?: string;
}) {
  const changes = rankChanges(hits, system === reference ? undefined : referenceHits);
  const wanted = new Set(relevant);
  return (
    <section className="card" aria-label={`Results of ${system}`}>
      <h2 style={{ margin: "0 0 0.5rem", fontSize: "1rem" }}>
        {system} {system === reference && <span className="badge">reference</span>}
      </h2>
      <EvidenceLine hits={hits} relevant={relevant} />
      {hits.length === 0 && <p className="muted">No passages returned.</p>}
      {hits.map((h, i) => {
        const isRelevant = wanted.has(h.passage.passage_id);
        return (
          <article key={h.passage.passage_id} className={`hit${isRelevant ? " relevant" : ""}`}>
            <div className="hit-meta">
              <strong>#{h.rank}</strong>
              <span className="mono" title="Retriever score">
                {h.score.toFixed(4)}
              </span>
              {changes[i] && <ChangeBadge change={changes[i]} reference={reference} />}
              {isRelevant && <span className="badge good">correct passage</span>}
              <span className="badge">{h.passage.lang}</span>
              <Flags flags={h.passage.flags} />
            </div>
            <div className="hit-meta">
              <span className="mono">{h.passage.passage_id}</span>
              <span>
                {h.passage.title ?? h.passage.doc_id},{" "}
                <PageLink docId={h.passage.doc_id} start={h.passage.page_start} end={h.passage.page_end} config={config} />
              </span>
            </div>
            <PassageText
              text={h.passage.text}
              display={h.passage.display_text}
              lang={h.passage.lang}
              terms={terms}
              collapsible
            />
          </article>
        );
      })}
    </section>
  );
}
