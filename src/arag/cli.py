"""Command-line entry point: `uv run arag ...`."""

import logging
from pathlib import Path
from typing import Annotated

import typer

from arag.config import Config, load_config
from arag.documents import load_documents
from arag.ingest.download import download_all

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
