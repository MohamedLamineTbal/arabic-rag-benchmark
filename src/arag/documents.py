"""The list of source documents (data/documents.csv)."""

import csv
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Document(BaseModel):
    """One source PDF and where it comes from."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    doc_id: str = Field(pattern=r"^[a-z0-9_]+$")
    file: str
    type: str
    lang: Literal["ar", "en", "mixed"]
    pair_id: str | None
    publisher: str
    title: str
    url: str
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    notes: str
    license: str = ""  # optional in data/documents.csv; required for uploads
    date: str = Field(default="", pattern=r"^(\d{4}-\d{2}-\d{2})?$")  # publication date

    @field_validator("pair_id", mode="before")
    @classmethod
    def _empty_pair_is_none(cls, value: object) -> object:
        return None if value == "" else value

    @field_validator("file")
    @classmethod
    def _safe_pdf_name(cls, value: str) -> str:
        if Path(value).name != value or not value.endswith(".pdf") or value.startswith("."):
            raise ValueError(f"file must be a plain .pdf file name, got {value!r}")
        return value


def load_documents(path: Path) -> list[Document]:
    """Read and validate the documents CSV.

    Args:
        path: the CSV file.

    Returns:
        The documents, in file order.

    Raises:
        ValueError: when doc ids or file names repeat.
    """
    with path.open(encoding="utf-8", newline="") as f:
        docs = [Document.model_validate(row) for row in csv.DictReader(f)]
    for field in ("doc_id", "file"):
        values = [getattr(d, field) for d in docs]
        repeated = sorted({v for v in values if values.count(v) > 1})
        if repeated:
            raise ValueError(f"repeated {field} in {path}: {repeated}")
    return docs


def write_documents(docs: list[Document], path: Path) -> None:
    """Write documents in the CSV format `load_documents` reads.

    Args:
        docs: the documents, in the order to write.
        path: the CSV file, replaced.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(Document.model_fields))
        writer.writeheader()
        for doc in docs:
            writer.writerow({**doc.model_dump(), "pair_id": doc.pair_id or ""})
