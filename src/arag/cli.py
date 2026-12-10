"""Command-line entry point: `uv run arag ...`."""

import importlib.util
import logging
from pathlib import Path
from typing import Annotated

import typer

from arag.config import Config, load_config
from arag.documents import load_documents
from arag.eval.failures import check_failure_causes, load_failure_causes
from arag.eval.qrels import check_questions, load_questions
from arag.eval.runner import QuestionsError, evaluate
from arag.generate.answer import answer_text, generate_answer, load_answer_prompt
from arag.generate.llm import GenerationError, Generator, make_generator
from arag.ingest.download import download_all
from arag.ingest.pipeline import ingest_all, passages_path
from arag.ingest.report import render_report
from arag.passages import Passage, read_passages
from arag.retrievers.factory import build_retriever, shared_encoders, shared_scorer

app = typer.Typer(no_args_is_help=True, add_completion=False)

ConfigOption = Annotated[
    Path,
    typer.Option("--config", "-c", exists=True, dir_okay=False, help="Experiment YAML."),
]


def _load(config: Path) -> Config:
    try:
        return load_config(config)
    except ValueError as exc:
        typer.echo(f"Invalid config {config}:\n{exc}", err=True)
        raise typer.Exit(code=2) from None


@app.callback()
def main(verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False) -> None:
    """Arabic/English enterprise retrieval benchmark."""
    logging.basicConfig(
        level=logging.INFO if verbose else logging.WARNING,
        format="%(levelname)s %(name)s: %(message)s",
    )


@app.command()
def check_config(config: ConfigOption) -> None:
    """Validate a config file."""
    _load(config)
    typer.echo(f"{config}: valid")


@app.command()
def download(config: ConfigOption) -> None:
    """Download the PDFs listed in the documents CSV. Existing files are never replaced."""
    cfg = _load(config)
    docs = load_documents(cfg.paths.documents_csv)
    results = download_all(docs, cfg.paths.raw_dir, cfg.download)
    for r in results:
        typer.echo(f"{r.status:<11} {r.file}  {r.detail}".rstrip())
    if any(r.status == "failed" for r in results):
        raise typer.Exit(code=1)


@app.command()
def ingest(config: ConfigOption) -> None:
    """Extract, check, clean and chunk the PDFs into passages; write the ingestion report."""
    cfg = _load(config)
    try:
        passages, reports = ingest_all(cfg)
    except (FileNotFoundError, ValueError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from None
    cfg.paths.report_path.parent.mkdir(parents=True, exist_ok=True)
    cfg.paths.report_path.write_text(render_report(reports), encoding="utf-8")
    typer.echo(f"{len(passages)} passages -> {passages_path(cfg)}")
    typer.echo(f"report -> {cfg.paths.report_path}")


def _passages(cfg: Config) -> list[Passage]:
    path = passages_path(cfg)
    if not path.is_file():
        typer.echo(f"{path} not found; run `arag ingest` first", err=True)
        raise typer.Exit(code=1)
    return read_passages(path)


@app.command()
def validate_questions(config: ConfigOption) -> None:
    """Check the human-written questions file against the current passages."""
    cfg = _load(config)
    path = cfg.paths.qrels_path
    if not path.is_file():
        typer.echo(f"{path} does not exist yet", err=True)
        raise typer.Exit(code=1)
    questions, problems = load_questions(path)
    problems += check_questions(questions, {p.passage_id for p in _passages(cfg)})
    causes, cause_problems = load_failure_causes(cfg.paths.failure_causes_path)
    problems += [f"failure causes: {p}" for p in cause_problems]
    problems += [f"failure causes: {p}" for p in check_failure_causes(causes, questions)]
    for problem in problems:
        typer.echo(problem)
    if problems:
        raise typer.Exit(code=1)
    typer.echo(f"{len(questions)} questions, {len(causes)} confirmed failure causes: valid")


@app.command()
def search(
    config: ConfigOption,
    query: Annotated[str, typer.Argument(help="The question to search for.")],
    system: Annotated[str, typer.Option(help="A system name from the config.")] = "bm25",
    k: Annotated[int, typer.Option(help="How many passages to show.")] = 5,
) -> None:
    """Show the passages a system retrieves, to help a person write and label questions."""
    cfg = _load(config)
    chosen = next((s for s in cfg.evaluation.systems if s.name == system), None)
    if chosen is None:
        names = [s.name for s in cfg.evaluation.systems]
        typer.echo(f"unknown system {system!r}; choose one of {names}", err=True)
        raise typer.Exit(code=2)
    passages = _passages(cfg)
    by_id = {p.passage_id: p for p in passages}
    encoders = shared_encoders([chosen], cfg)
    retriever = build_retriever(chosen, passages, cfg, encoders, shared_scorer([chosen], cfg))
    for hit in retriever.search(query, k):
        p = by_id[hit.passage_id]
        flags = f" flags={','.join(p.flags)}" if p.flags else ""
        typer.echo(f"\n#{hit.rank} {p.passage_id} score={hit.score:.3f} lang={p.lang}{flags}")
        typer.echo(f"   pages {p.page_start}-{p.page_end}: {p.text[:300]}")


@app.command()
def show(
    config: ConfigOption,
    passage_id: Annotated[str, typer.Argument(help="A passage id, e.g. pdpl_en-0003.")],
) -> None:
    """Print one passage in full."""
    cfg = _load(config)
    found = next((p for p in _passages(cfg) if p.passage_id == passage_id), None)
    if found is None:
        typer.echo(f"no passage {passage_id!r}", err=True)
        raise typer.Exit(code=1)
    typer.echo(found.model_dump_json(indent=2))


def _ask(cfg: Config, query: str, system: str | None, generator: Generator | None = None) -> str:
    """Return the cited answer and its sources as text."""
    gen = cfg.generation
    if gen is None:
        raise GenerationError(
            "the config has no `generation` section (see configs/generation.yaml)"
        )
    name = system or gen.systems[0]
    chosen = next((s for s in cfg.evaluation.systems if s.name == name), None)
    if chosen is None:
        raise GenerationError(f"unknown system {name!r}")
    passages = _passages(cfg)
    by_id = {p.passage_id: p for p in passages}
    retriever = build_retriever(
        chosen, passages, cfg, shared_encoders([chosen], cfg), shared_scorer([chosen], cfg)
    )
    context = [by_id[h.passage_id] for h in retriever.search(query, gen.k)]
    prompt = load_answer_prompt(gen.prompt_file)
    llm = generator if generator is not None else make_generator(gen.llm)
    answer = generate_answer("ask", name, query, context, prompt, gen.llm, llm, cfg.paths.cache_dir)
    lines = [answer_text(answer, prompt), "", prompt.messages["sources"][answer.lang] + ":"]
    for pid in answer.cited():
        p = by_id.get(pid)
        where = f"{p.doc_id}, pages {p.page_start}-{p.page_end}" if p else "not a given passage"
        lines.append(f"  [{pid}] {where}")
    lines.append(f"\n{answer.model} · prompt {answer.prompt_version} · system {name}")
    lines += [f"problem: {x}" for x in answer.problems]
    return "\n".join(lines)


@app.command()
def ask(
    config: ConfigOption,
    query: Annotated[str, typer.Argument(help="The question, in Arabic or English.")],
    system: Annotated[
        str | None, typer.Option(help="Retrieval system; default: first generation system.")
    ] = None,
) -> None:
    """Answer a question from the retrieved passages, citing passage ids, or abstain."""
    cfg = _load(config)
    try:
        typer.echo(_ask(cfg, query, system))
    except (GenerationError, ValueError) as exc:
        typer.echo(f"Cannot answer: {exc}", err=True)
        raise typer.Exit(code=1) from None


@app.command(name="evaluate")
def evaluate_command(
    config: ConfigOption,
    name: Annotated[str, typer.Option(help="Short run name used in the run id.")] = "run",
) -> None:
    """Evaluate every configured system and write results/<run_id>/."""
    cfg = _load(config)
    try:
        run_dir = evaluate(cfg, config, name)
    except (QuestionsError, FileNotFoundError, GenerationError) as exc:
        typer.echo(f"Cannot evaluate:\n{exc}", err=True)
        raise typer.Exit(code=1) from None
    typer.echo((run_dir / "summary.md").read_text(encoding="utf-8"))
    typer.echo(f"results -> {run_dir}")


@app.command(name="app")
def app_command(
    config: ConfigOption,
    port: Annotated[int, typer.Option(help="Port to serve on.")] = 7860,
    share: Annotated[bool, typer.Option(help="Create a temporary public link.")] = False,
) -> None:
    """Open the web interface: search, write questions and browse results."""
    cfg = _load(config)
    if importlib.util.find_spec("gradio") is None:
        typer.echo("The app needs the 'app' extra: run `make install-app`.", err=True)
        raise typer.Exit(code=1)
    from arag.app.logic import SearchService
    from arag.app.ui import build_app

    try:
        service = SearchService(cfg)
    except FileNotFoundError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from None
    build_app(service).launch(server_port=port, share=share, footer_links=[])
