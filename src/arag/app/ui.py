"""The Gradio interface: Search, Write questions and Results tabs.

All behaviour lives in `arag.app.logic`; this module only lays out the screen.
"""

import re
from typing import Any, cast

import gradio as gr

from arag.app.logic import (
    SearchService,
    category_counts,
    list_runs,
    load_run,
    save_question,
    suggest_qid,
)
from arag.app.render import render_results
from arag.eval.qrels import CATEGORIES

PREVIEW_CHARS = 600
CANDIDATE_SNIPPET = 90
MAX_K = 20
SEPARATORS = re.compile(r"[\s,]+")


def build_app(service: SearchService) -> gr.Blocks:
    """Return the app's Blocks, ready to `.launch()`.

    Args:
        service: the search service over the current passages.

    Returns:
        The Gradio app.
    """
    cfg = service.cfg
    systems = service.systems()
    questions_path = cfg.paths.qrels_path
    passage_ids = set(service.by_id)

    def run_search(query: str, chosen: list[str], k: int) -> str:
        if not chosen:
            return "<p>Choose at least one system.</p>"
        results = service.search(query, chosen, int(k))
        columns = "".join(
            f'<div style="flex:1;min-width:280px">{render_results(name, rows, PREVIEW_CHARS)}</div>'
            for name, rows in results.items()
        )
        return f'<div style="display:flex;gap:12px;flex-wrap:wrap">{columns}</div>'

    def find_candidates(question: str, system: str, k: int) -> tuple[Any, str]:
        rows = service.search(question, [system], int(k))[system]
        choices = [
            (f"{r.passage.passage_id} · {r.passage.lang} · {r.passage.text[:CANDIDATE_SNIPPET]}",
             r.passage.passage_id)
            for r in rows
        ]  # fmt: skip
        preview = render_results(system, rows, PREVIEW_CHARS)
        return gr.update(choices=choices, value=[]), preview

    def counts_table() -> list[list[Any]]:
        return [[cat, n] for cat, n in category_counts(questions_path).items()]

    def save(
        qid: str, question: str, category: str, ticked: list[str], extra: str, notes: str
    ) -> tuple[str, str, list[list[Any]]]:
        relevant = list(dict.fromkeys([*ticked, *[x for x in SEPARATORS.split(extra) if x]]))
        problems = save_question(
            questions_path, passage_ids, qid, question, category, relevant, notes
        )
        if problems:
            return "❌ Not saved:\n\n" + "\n".join(f"- {p}" for p in problems), qid, counts_table()
        return f"✅ Saved {qid} to `{questions_path}`.", suggest_qid(questions_path), counts_table()

    def refresh_runs() -> Any:  # noqa: ANN401 - Gradio's update object
        runs = list_runs(cfg.paths.results_dir)
        return gr.update(choices=runs, value=runs[0] if runs else None)

    def show_run(run_id: str | None) -> tuple[str, Any]:
        if not run_id:
            return "No evaluation runs yet. Run `arag evaluate` first.", gr.update(visible=False)
        summary, header, rows = load_run(cfg.paths.results_dir, run_id)
        return summary, gr.update(value=rows, headers=header, visible=True)

    with gr.Blocks(title="Arabic RAG Benchmark") as app:
        gr.Markdown(
            f"# Arabic RAG Benchmark\n{len(service.passages)} passages · "
            f"systems: {', '.join(systems) or 'none'}"
        )
        with gr.Tab("Search"):
            query = gr.Textbox(label="Question (Arabic or English)", lines=2)
            with gr.Row():
                chosen = gr.CheckboxGroup(systems, value=systems, label="Systems")
                k = gr.Slider(1, MAX_K, value=5, step=1, label="Passages per system")
            search_button = gr.Button("Search", variant="primary")
            results = gr.HTML()
            search_button.click(run_search, [query, chosen, k], results)
            query.submit(run_search, [query, chosen, k], results)

        with gr.Tab("Write questions"):
            gr.Markdown(
                "Write the question **before** searching, then tick every passage that "
                "answers it. Use several systems so the labels are not biased toward one."
            )
            with gr.Row():
                qid = gr.Textbox(value=suggest_qid(questions_path), label="Question id")
                category = gr.Dropdown(list(CATEGORIES), value=CATEGORIES[0], label="Category")
            question = gr.Textbox(label="Question", lines=2)
            with gr.Row():
                candidate_system = gr.Dropdown(systems, value=systems[0], label="Search with")
                candidate_k = gr.Slider(1, MAX_K, value=10, step=1, label="Candidates")
                find_button = gr.Button("Find candidate passages")
            ticked = gr.CheckboxGroup([], label="Passages that answer the question")
            extra = gr.Textbox(label="Other passage ids (space or comma separated)")
            notes = gr.Textbox(label="Notes (article number, expected answer, …)")
            save_button = gr.Button("Save question", variant="primary")
            status = gr.Markdown()
            counts = gr.Dataframe(counts_table(), headers=["category", "questions"])
            preview = gr.HTML()
            find_button.click(
                find_candidates, [question, candidate_system, candidate_k], [ticked, preview]
            )
            save_button.click(
                save, [qid, question, category, ticked, extra, notes], [status, qid, counts]
            )

        with gr.Tab("Results"):
            runs = list_runs(cfg.paths.results_dir)
            with gr.Row():
                run_choice = gr.Dropdown(runs, value=runs[0] if runs else None, label="Run")
                refresh = gr.Button("Refresh")
            summary = gr.Markdown()
            table = gr.Dataframe(wrap=True)
            refresh.click(refresh_runs, None, run_choice)
            run_choice.change(show_run, run_choice, [summary, table])
            app.load(show_run, run_choice, [summary, table])
    return cast("gr.Blocks", app)
