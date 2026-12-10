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

# Cross-lingual categories, each paired with a same-language twin of this category.
CROSS_LINGUAL: tuple[str, ...] = ("ar_to_en", "en_to_ar")
TWIN_CATEGORY = "simple_ar"


class Question(BaseModel):
    """One benchmark question and the passages that answer it."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    qid: str = Field(pattern=r"^[A-Za-z0-9_-]+$")
    question: str = Field(min_length=1)
    category: Category
    relevant: list[str]
    notes: str = ""
    answer: str | None = None  # optional short reference answer, written by a person
    pair: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]+$")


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
    a reference answer, when given, is not blank and belongs to an answerable question;
    twin pairs are well formed (see `check_pairs`).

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
    return problems + check_pairs(questions)


def check_pairs(questions: list[Question]) -> list[str]:
    """Return every problem with the cross-lingual twin pairs.

    A pair links a cross-lingual question (`ar_to_en` or `en_to_ar`) to a
    `simple_ar` twin asking the same fact. Either side may name the other in
    `pair`; when both do, they must name each other. A question is in at most one pair.

    Args:
        questions: the parsed questions.

    Returns:
        The problems found (empty when every pair is valid).
    """
    problems = []
    by_id = {q.qid: q for q in questions}
    partners: dict[str, set[str]] = {}
    for q in questions:
        if q.pair is None:
            continue
        twin = by_id.get(q.pair)
        if q.pair == q.qid:
            problems.append(f"{q.qid}: pair names the question itself")
            continue
        if twin is None:
            problems.append(f"{q.qid}: pair {q.pair!r} is not a question in the file")
            continue
        if twin.pair is not None and twin.pair != q.qid:
            problems.append(
                f"{q.qid}: pair {q.pair!r} names {twin.pair!r} as its own pair; "
                "a pair must name each other"
            )
            continue
        if not _is_twin_pair(q.category, twin.category):
            problems.append(
                f"{q.qid}: pair {q.pair!r} is {q.category} with {twin.category}; a pair is "
                f"one of {list(CROSS_LINGUAL)} with a {TWIN_CATEGORY} twin"
            )
            continue
        partners.setdefault(q.qid, set()).add(twin.qid)
        partners.setdefault(twin.qid, set()).add(q.qid)
    for qid, names in partners.items():
        if len(names) > 1:
            problems.append(f"{qid}: in more than one pair {sorted(names)}")
    return problems


def _is_twin_pair(a: str, b: str) -> bool:
    return (a in CROSS_LINGUAL and b == TWIN_CATEGORY) or (
        a == TWIN_CATEGORY and b in CROSS_LINGUAL
    )


def twin_pairs(questions: list[Question]) -> dict[str, list[tuple[str, str]]]:
    """Return the (cross-lingual qid, twin qid) pairs per direction, in file order.

    Assumes `check_pairs` found no problem.

    Args:
        questions: the parsed, valid questions.

    Returns:
        For each cross-lingual category, its pairs ordered by the cross-lingual
        question's position in the file.
    """
    twin_of: dict[str, str] = {}
    for q in questions:
        if q.pair is None:
            continue
        if q.category in CROSS_LINGUAL:
            twin_of[q.qid] = q.pair
        else:
            twin_of[q.pair] = q.qid
    return {
        direction: [(q.qid, twin_of[q.qid]) for q in questions
                    if q.category == direction and q.qid in twin_of]
        for direction in CROSS_LINGUAL
    }  # fmt: skip
