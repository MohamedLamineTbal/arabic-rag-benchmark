"""HTML for search results, with Arabic shown right to left."""

import html

from arag.app.logic import ResultRow
from arag.generate.answer import Answer
from arag.generate.prompts import PromptFile

FLAG_LABELS = {
    "swapped_lam_alef": "letters swapped in extraction",
    "reversed": "text reversed in extraction",
    "broken": "broken characters",
    "empty": "page almost empty",
}


def render_results(system: str, rows: list[ResultRow], preview_chars: int) -> str:
    """Return one system's results as HTML cards.

    Every piece of document text is escaped. Passages use `dir="auto"` so Arabic
    reads right to left and English left to right.

    Args:
        system: the system name, used as the heading.
        rows: the results, best first.
        preview_chars: how much of each passage to show.

    Returns:
        An HTML fragment.
    """
    parts = [f"<h3>{html.escape(system)}</h3>"]
    if not rows:
        parts.append("<p><em>No passages found.</em></p>")
    for row in rows:
        p = row.passage
        text = p.text if len(p.text) <= preview_chars else p.text[:preview_chars] + " …"
        flags = "".join(
            f'<span style="color:#b45309"> ⚠ {html.escape(FLAG_LABELS.get(f, f))}</span>'
            for f in p.flags
        )
        pages = f"p. {p.page_start}" + (f"–{p.page_end}" if p.page_end != p.page_start else "")
        parts.append(
            '<div style="border:1px solid rgba(128,128,128,0.3);border-radius:8px;'
            'padding:8px;margin:6px 0">'
            f"<div><b>#{row.rank}</b> <code>{html.escape(p.passage_id)}</code> · "
            f"{p.lang} · {pages} · score {row.score:.3f}{flags}</div>"
            f'<div dir="auto" style="margin-top:6px;line-height:1.7">{html.escape(text)}</div>'
            "</div>"
        )
    return "".join(parts)


def render_answers(rows: list[ResultRow], titles: dict[str, str], preview_chars: int) -> str:
    """Return search results for end users: document, page and text only.

    Args:
        rows: the results, best first.
        titles: document title per doc id; the doc id is shown when missing.
        preview_chars: how much of each passage to show.

    Returns:
        An HTML fragment.
    """
    if not rows:
        return "<p>No matching passages found. Try other words.</p>"
    parts = []
    for row in rows:
        p = row.passage
        text = p.text if len(p.text) <= preview_chars else p.text[:preview_chars] + " …"
        title = titles.get(p.doc_id, p.doc_id)
        pages = f"Page {p.page_start}" + (f"–{p.page_end}" if p.page_end != p.page_start else "")
        parts.append(
            '<div style="border:1px solid rgba(128,128,128,0.3);border-radius:10px;'
            'padding:12px 14px;margin:10px 0">'
            f'<div style="font-weight:600">{html.escape(title)}</div>'
            f'<div style="color:#71717a;font-size:0.9em">{pages}</div>'
            f'<div dir="auto" style="margin-top:8px;line-height:1.8">{html.escape(text)}</div>'
            "</div>"
        )
    return "".join(parts)


def render_generated_answer(
    answer: Answer, prompt: PromptFile, rows: list[ResultRow], titles: dict[str, str]
) -> str:
    """Return a generated answer as HTML: claims with numbered citations, then the sources.

    Args:
        answer: the answer.
        prompt: the answer prompt, for the abstention and "sources" wording.
        rows: the passages the answer was written from.
        titles: document title per doc id; the doc id is shown when missing.

    Returns:
        An HTML fragment, right to left for Arabic answers.
    """
    direction = "rtl" if answer.lang == "ar" else "ltr"
    box = (
        f'<div dir="{direction}" style="border:1px solid rgba(128,128,128,0.4);'
        'border-radius:10px;padding:12px 14px;margin:10px 0;line-height:1.8">'
    )
    if answer.abstained:
        return box + html.escape(prompt.messages["abstained"][answer.lang]) + "</div>"
    if not answer.claims:
        return box + html.escape("No answer: " + "; ".join(answer.problems)) + "</div>"
    by_id = {r.passage.passage_id: r.passage for r in rows}
    numbers = {pid: n for n, pid in enumerate(answer.cited(), start=1)}
    claims = " ".join(
        html.escape(c.text) + "".join(f"<sup>[{numbers[pid]}]</sup>" for pid in c.citations)
        for c in answer.claims
    )
    sources = []
    for pid, n in numbers.items():
        p = by_id.get(pid)
        if p is None:
            where = html.escape(f"{pid} (not one of the passages given)")
        else:
            pages = f"p. {p.page_start}" + (f"–{p.page_end}" if p.page_end != p.page_start else "")
            where = f"{html.escape(titles.get(p.doc_id, p.doc_id))}, {pages}"
        sources.append(f"<li>[{n}] {where}</li>")
    heading = html.escape(prompt.messages["sources"][answer.lang])
    return f"{box}<div>{claims}</div><div><b>{heading}</b><ul>{''.join(sources)}</ul></div></div>"
