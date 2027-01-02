import type { AskResponse } from "@/lib/api";
import { searchedNote } from "@/lib/labels";
import { PageLink } from "./PageLink";
import { PassageText } from "./PassageText";

/** The model's answer with the passages each claim cites; shown as written, never repaired. */
export function AnswerBox({ result }: { result: AskResponse }) {
  const { answer, passages } = result;
  const given = new Map(passages.map((h) => [h.passage.passage_id, h]));
  const cited = answer.claims.flatMap((c) => c.citations).filter((id, i, all) => all.indexOf(id) === i);
  return (
    <section className="card stack" aria-label="Answer">
      <div className="hit-meta">
        <strong>Answer</strong>
        <span>from the top {passages.length} passages of {result.system}</span>
        {answer.abstained && <span className="badge warn">no answer in the passages</span>}
      </div>
      {result.searched_lang && <p className="muted">{searchedNote(result.searched_lang)}</p>}
      {answer.abstained && answer.claims.length === 0 ? (
        <p className="muted">The model found no answer in these passages, so it did not guess.</p>
      ) : (
        <ul className="stack" style={{ margin: 0, paddingInlineStart: "1.2rem" }}>
          {answer.claims.map((claim, i) => (
            <li key={i}>
              <span dir="auto" lang={answer.lang}>
                {claim.text}
              </span>{" "}
              {claim.citations.map((id) => (
                <span key={id} className={`badge mono ${given.has(id) ? "" : "bad"}`} title={given.has(id) ? "cited passage" : "not one of the passages given"}>
                  {id}
                </span>
              ))}
            </li>
          ))}
        </ul>
      )}
      {answer.problems.length > 0 && (
        <div className="notice" role="note">
          Problems in the reply (kept as written): {answer.problems.join("; ")}
        </div>
      )}
      {cited.some((id) => given.has(id)) && (
        <details>
          <summary>Cited passages</summary>
          {cited
            .filter((id) => given.has(id))
            .map((id) => {
              const hit = given.get(id)!;
              return (
                <div key={id} className="hit">
                  <div className="hit-meta">
                    <span className="mono">{id}</span>
                    <span>{hit.passage.title ?? hit.passage.doc_id}</span>
                    <PageLink
                      docId={hit.passage.doc_id}
                      start={hit.passage.page_start}
                      end={hit.passage.page_end}
                      config={result.config}
                    />
                  </div>
                  <PassageText text={hit.passage.text} lang={hit.passage.lang} />
                </div>
              );
            })}
        </details>
      )}
      <p className="muted" style={{ margin: 0, fontSize: "0.8rem" }}>
        {answer.model} · prompt {answer.prompt_version} · {answer.input_tokens} in / {answer.output_tokens} out tokens
        {answer.cached ? " · from cache" : ""}
      </p>
    </section>
  );
}
