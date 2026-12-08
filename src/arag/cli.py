"""Command-line entry point: `uv run arag ...`."""

import logging
from pathlib import Path
from typing import Annotated

import typer

from arag.config import Config, load_config
from arag.documents import load_documents
from arag.ingest.download import download_all
from arag.ingest.pipeline import ingest_all, passages_path
from arag.ingest.report import render_report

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
    except FileNotFoundError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from None
    cfg.paths.report_path.parent.mkdir(parents=True, exist_ok=True)
    cfg.paths.report_path.write_text(render_report(reports), encoding="utf-8")
    typer.echo(f"{len(passages)} passages -> {passages_path(cfg)}")
    typer.echo(f"report -> {cfg.paths.report_path}")
