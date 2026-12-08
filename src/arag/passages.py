"""The passage record shared by ingestion, retrieval and evaluation."""

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict


class Passage(BaseModel):
    """One retrievable unit of text, with where it came from and how trustworthy it is."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    passage_id: str
    doc_id: str
    lang: Literal["ar", "en", "mixed"]
    page_start: int
    page_end: int
    text: str
    flags: list[str]


def write_passages(passages: list[Passage], path: Path) -> None:
    """Write passages as UTF-8 JSON lines."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for p in passages:
            f.write(p.model_dump_json() + "\n")


def read_passages(path: Path) -> list[Passage]:
    """Read passages written by `write_passages`."""
    with path.open(encoding="utf-8") as f:
        return [Passage.model_validate_json(line) for line in f if line.strip()]
