"""Human-written questions with relevance labels, and a validator for them.

Questions and labels are written by a person. This module only reads and
checks them; it never creates or changes them.
"""

import json
from pathlib import Path
from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, ValidationError

Category = Literal[
    "simple_ar",
    "ar_to_en",
    "en_to_ar",
    "mixed_lang",
    "spelling_variant",
    "paraphrase",
    "numbers_dates",
    "multi_passage",
    "no_answer",
]
CATEGORIES: tuple[str, ...] = get_args(Category)


class Question(BaseModel):
    """One benchmark question and the passages that answer it."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    qid: str = Field(pattern=r"^[A-Za-z0-9_-]+$")
    question: str = Field(min_length=1)
    category: Category
    relevant: list[str]
    notes: str = ""
    answer: str | None = None  # optional short reference answer, written by a person


def load_questions(path: Path) -> tuple[list[Question], list[str]]:
    """Read questions, collecting every problem instead of stopping at the first.

    Args:
        path: the JSON-lines questions file.

    Returns:
        The questions that parsed, and a list of problems (line-numbered).
    """
    questions: list[Question] = []
    problems: list[str] = []
    with path.open(encoding="utf-8") as f:
        for number, line in enumerate(f, start=1):
            if not line.strip():
                continue
            try:
                questions.append(Question.model_validate(json.loads(line)))
            except (json.JSONDecodeError, ValidationError) as exc:
                problems.append(f"line {number}: {exc}")
    return questions, problems


def check_questions(questions: list[Question], passage_ids: set[str]) -> list[str]:
    """Return every problem with the questions' ids and labels.

    Checks: unique ids; `no_answer` questions have no relevant passages and every
    other question has at least one; labels name existing passages, without repeats;
    a reference answer, when given, is not blank and belongs to an answerable question.

    Args:
        questions: the parsed questions.
        passage_ids: ids of the current passages.

    Returns:
        The problems found (empty when the file is valid).
    """
    problems = []
    seen: set[str] = set()
    for q in questions:
        if q.qid in seen:
            problems.append(f"{q.qid}: repeated qid")
        seen.add(q.qid)
        if q.category == "no_answer" and q.relevant:
            problems.append(f"{q.qid}: no_answer question lists relevant passages")
        if q.category != "no_answer" and not q.relevant:
            problems.append(f"{q.qid}: no relevant passages (use category no_answer)")
        if len(set(q.relevant)) != len(q.relevant):
            problems.append(f"{q.qid}: a relevant passage is listed twice")
        if q.answer is not None and not q.answer.strip():
            problems.append(f"{q.qid}: blank reference answer (leave the field out instead)")
        if q.answer is not None and q.category == "no_answer":
            problems.append(f"{q.qid}: no_answer question has a reference answer")
        unknown = sorted(set(q.relevant) - passage_ids)
        if unknown:
            problems.append(f"{q.qid}: unknown passage ids {unknown} (re-chunked?)")
    return problems
