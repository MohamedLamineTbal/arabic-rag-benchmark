"""Failure analysis: which answerable questions each system missed, and why.

A failure is an answerable question with no labelled passage in a system's top k.
Each failure gets automatic hints about its cause; a person confirms the cause in
a separate file (`paths.failure_causes_path`). This module only reads that file.
"""

import json
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from arag.config import NormalizationConfig
from arag.eval.metrics import Relevant, first_relevant_rank
from arag.eval.qrels import Question
from arag.ingest.lang import detect_lang
from arag.normalize.rules import normalize, normalize_digits
from arag.normalize.tokenize import tokenize
from arag.passages import Passage

Cause = Literal["extraction", "chunking", "normalization", "numbers_dates", "semantics"]
# Hint order: the first cause with a hint is the suggestion.
CAUSES: tuple[str, ...] = get_args(Cause)
NO_HINT = "no_hint"
# The reference for the normalization hint: the six character-level rules. Lam-alef
# repair and prefix stripping are experiments (docs/decisions/013), not part of it,
# so hints stay comparable with runs made before they existed.
ALL_RULES = NormalizationConfig(
    alef=True,
    ta_marbuta=True,
    alef_maqsura=True,
    diacritics=True,
    tatweel=True,
    digits=True,
    lam_alef=False,
    prefixes=False,
)
NUMBER = re.compile(r"\d+")


class FailureCause(BaseModel):
    """A cause confirmed by a person for one system's miss on one question."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    qid: str = Field(pattern=r"^[A-Za-z0-9_-]+$")
    system: str = Field(min_length=1)
    cause: Cause
    note: str = ""


def load_failure_causes(path: Path) -> tuple[dict[tuple[str, str], FailureCause], list[str]]:
    """Read human-confirmed causes, collecting every problem.

    Args:
        path: the JSON-lines file; a missing file means no cause is confirmed yet.

    Returns:
        Causes keyed by (qid, system), and the problems found (line-numbered).
    """
    causes: dict[tuple[str, str], FailureCause] = {}
    problems: list[str] = []
    if not path.is_file():
        return causes, problems
    with path.open(encoding="utf-8") as f:
        for number, line in enumerate(f, start=1):
            if not line.strip():
                continue
            try:
                cause = FailureCause.model_validate(json.loads(line))
            except (json.JSONDecodeError, ValidationError) as exc:
                problems.append(f"line {number}: {exc}")
                continue
            key = (cause.qid, cause.system)
            if key in causes:
                problems.append(f"line {number}: {cause.qid}/{cause.system} is listed twice")
            causes[key] = cause
    return causes, problems


def check_failure_causes(
    causes: dict[tuple[str, str], FailureCause], questions: list[Question]
) -> list[str]:
    """Return problems with confirmed causes: unknown or unanswerable questions."""
    by_id = {q.qid: q for q in questions}
    problems = []
    for qid, system in sorted(causes):
        if qid not in by_id:
            problems.append(f"{qid}/{system}: unknown qid")
        elif by_id[qid].category == "no_answer":
            problems.append(f"{qid}/{system}: no_answer questions cannot fail by cause")
    return problems


def word_coverage(question: str, passage: str, norm: NormalizationConfig) -> float:
    """Share of the question's distinct words found in the passage, after normalization."""
    q = set(tokenize(normalize(question, norm)))
    if not q:
        return 0.0
    return len(q & set(tokenize(normalize(passage, norm)))) / len(q)


def missing_numbers(question: str, passages: list[Passage]) -> list[str]:
    """Return the question's numbers (any digit script) that no passage contains."""
    text = " ".join(normalize_digits(p.text) for p in passages)
    found = set(NUMBER.findall(text))
    return [n for n in NUMBER.findall(normalize_digits(question)) if n not in found]


def cause_hints(
    question: Question,
    expected: list[Passage],
    mapped: bool,
    norm: NormalizationConfig,
    low_coverage: float,
    mixed_min_share: float,
) -> dict[str, str]:
    """Return automatic hints about why a system missed a question, keyed by cause.

    Args:
        question: the missed question.
        expected: its labelled passages (original text).
        mapped: False when no labelled passage exists in the evaluated chunking.
        norm: the system's normalization rules.
        low_coverage: shared-word share below which the wording differs too much.
        mixed_min_share: minority-script share that makes text mixed.

    Returns:
        One explanation per cause with a hint, in the order of `CAUSES`.
    """
    hints: dict[str, str] = {}
    flags = sorted({f for p in expected for f in p.flags})
    if flags:
        hints["extraction"] = f"expected passage has extraction flags: {', '.join(flags)}"
    if not mapped:
        hints["chunking"] = "no chunk of this chunking overlaps the labelled passage"
    elif len(expected) > 1:
        hints["chunking"] = f"the answer is spread over {len(expected)} passages"
    best = max(expected, key=lambda p: word_coverage(question.question, p.text, ALL_RULES))
    with_system = word_coverage(question.question, best.text, norm)
    with_all = word_coverage(question.question, best.text, ALL_RULES)
    if with_all > with_system:
        reference = ALL_RULES.model_dump()
        off = [name for name, on in norm.model_dump().items() if reference[name] and not on]
        hints["normalization"] = (
            f"shared words rise from {with_system:.0%} to {with_all:.0%} with all rules on "
            f"(off here: {', '.join(off)})"
        )
    numbers = missing_numbers(question.question, expected)
    if numbers:
        hints["numbers_dates"] = f"numbers in the question not in the passage: {' '.join(numbers)}"
    elif question.category == "numbers_dates":
        hints["numbers_dates"] = "question category is numbers_dates"
    q_lang = detect_lang(question.question, "ar", mixed_min_share, 1)
    langs = {p.lang for p in expected}
    if q_lang not in langs and "mixed" not in langs | {q_lang}:
        hints["semantics"] = f"question is {q_lang}, answer is {'/'.join(sorted(langs))}"
    elif with_all < low_coverage:
        hints["semantics"] = f"only {with_all:.0%} of the question's words are in the passage"
    return {c: hints[c] for c in CAUSES if c in hints}


@dataclass(frozen=True)
class Failure:
    """One system's miss on one answerable question."""

    system: str
    question: Question
    expected: list[Passage]
    retrieved: list[Passage]
    hints: dict[str, str]
    confirmed: FailureCause | None

    @property
    def confirmed_cause(self) -> str:
        """The cause a person confirmed, or `unconfirmed`."""
        return self.confirmed.cause if self.confirmed else "unconfirmed"

    @property
    def suggested(self) -> str:
        """The first hinted cause, or `no_hint`."""
        return next(iter(self.hints), NO_HINT)


def is_miss(ranked: list[str], relevant: Relevant, k: int) -> bool:
    """Return True when no labelled passage is in the top k."""
    return first_relevant_rank(ranked[:k], relevant) is None


def stale_causes(
    failures: list[Failure], causes: dict[tuple[str, str], FailureCause], systems: list[str]
) -> list[FailureCause]:
    """Return confirmed causes for this run's systems whose question was not missed."""
    missed = {(f.question.qid, f.system) for f in failures}
    return [c for key, c in sorted(causes.items()) if c.system in systems and key not in missed]


def _excerpt(text: str, words: int) -> str:
    parts = text.split()
    return " ".join(parts[:words]) + (" …" if len(parts) > words else "")


def _flags(p: Passage) -> str:
    return ", " + " ".join(p.flags) if p.flags else ""


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def _table(header: list[str], rows: list[list[str]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    return lines + ["| " + " | ".join(row) + " |" for row in rows]


def cause_counts(failures: list[Failure]) -> dict[str, dict[str, dict[str, int]]]:
    """Count confirmed and suggested causes per system.

    Returns:
        {system: {"confirmed": {cause: n, "unconfirmed": n}, "suggested": {cause: n}}}
    """
    out: dict[str, dict[str, dict[str, int]]] = {}
    for f in failures:
        entry = out.setdefault(f.system, {"confirmed": {}, "suggested": {}})
        confirmed = f.confirmed_cause
        entry["confirmed"][confirmed] = entry["confirmed"].get(confirmed, 0) + 1
        entry["suggested"][f.suggested] = entry["suggested"].get(f.suggested, 0) + 1
    return out


def _cause_table(
    failures: list[Failure], systems: list[str], by_system: bool, confirmed: bool, names: list[str]
) -> list[str]:
    """Return a Markdown section counting causes per system or per question category."""
    group = "system" if by_system else "category"
    kind = "Confirmed causes" if confirmed else "Suggested causes (automatic, unconfirmed)"
    counts: Counter[tuple[str, str]] = Counter()
    for f in failures:
        key = f.system if by_system else f.question.category
        counts[key, f.confirmed_cause if confirmed else f.suggested] += 1
    keys = systems if by_system else sorted({f.question.category for f in failures})
    rows = [[k, *(str(counts[k, c]) for c in names)] for k in keys]
    return ["", f"## {kind} per {group}", "", *_table([group, *names], rows)]


def _passage_record(p: Passage, excerpt_words: int, rank: int | None = None) -> dict[str, object]:
    record: dict[str, object] = {
        "passage_id": p.passage_id,
        "doc_id": p.doc_id,
        "lang": p.lang,
        "page_start": p.page_start,
        "page_end": p.page_end,
        "flags": list(p.flags),
        "excerpt": _excerpt(p.text, excerpt_words),
    }
    return record if rank is None else {"rank": rank, **record}


def failure_records(failures: list[Failure], excerpt_words: int) -> list[dict[str, object]]:
    """Return every failure as a JSON-ready record, in the order of the Markdown report.

    The same content as failures.md, for tools that group or filter failures; none is
    dropped.
    """
    records: list[dict[str, object]] = []
    for f in sorted(failures, key=lambda f: (f.system, f.question.qid)):
        q = f.question
        records.append(
            {
                "system": f.system,
                "qid": q.qid,
                "category": q.category,
                "question": q.question,
                "confirmed_cause": f.confirmed_cause,
                "confirmed_note": f.confirmed.note if f.confirmed else "",
                "suggested_cause": f.suggested,
                "hints": dict(f.hints),
                "expected": [_passage_record(p, excerpt_words) for p in f.expected],
                "retrieved": [
                    _passage_record(p, excerpt_words, rank)
                    for rank, p in enumerate(f.retrieved, start=1)
                ],
            }
        )
    return records


def write_failure_records(path: Path, failures: list[Failure], excerpt_words: int) -> None:
    """Write `failure_records` as JSON lines (UTF-8, Arabic kept readable)."""
    with path.open("w", encoding="utf-8") as f:
        for record in failure_records(failures, excerpt_words):
            f.write(json.dumps(record, ensure_ascii=False) + "\n")


def render_failures(
    failures: list[Failure],
    answerable: dict[str, int],
    k: int,
    stale: list[FailureCause],
    excerpt_words: int,
) -> str:
    """Render the failure report as Markdown: counts first, then every failure.

    Args:
        failures: every miss of every system, none dropped.
        answerable: number of answerable questions per system.
        k: the cut-off that defines a miss.
        stale: confirmed causes whose question this run did not miss.
        excerpt_words: words of passage text shown per passage.

    Returns:
        The report text.
    """
    systems = list(answerable)
    lines = [
        "# Failure analysis",
        "",
        f"A failure is an answerable question with no labelled passage in the top {k}.",
        "Confirmed causes come from a person; suggested causes are automatic hints only.",
        "",
        "## Misses per system",
        "",
    ]
    lines += _table(
        ["system", "answerable", "missed"],
        [[s, str(answerable[s]), str(sum(f.system == s for f in failures))] for s in systems],
    )
    confirmed_names = [*CAUSES, "unconfirmed"]
    suggested_names = [*CAUSES, NO_HINT]
    for by_system in (True, False):
        lines += _cause_table(failures, systems, by_system, confirmed=True, names=confirmed_names)
    for by_system in (True, False):
        lines += _cause_table(failures, systems, by_system, confirmed=False, names=suggested_names)
    if stale:
        lines += ["", "## Confirmed causes for questions this run found", ""]
        lines += [f"- {c.qid} / {c.system}: {c.cause}" for c in stale]
    lines += ["", "## Every failure", ""]
    for f in sorted(failures, key=lambda f: (f.system, f.question.qid)):
        q = f.question
        confirmed = (
            f"{f.confirmed.cause} {f.confirmed.note}".strip() if f.confirmed else "not confirmed"
        )
        lines += [
            f"### {f.system} · {q.qid} · {q.category}",
            "",
            f"**Question:** {q.question}",
            "",
            f"**Confirmed cause:** {confirmed}",
            "",
            f"**Suggested cause:** {f.suggested}",
            "",
        ]
        lines += [f"- {cause}: {_cell(text)}" for cause, text in f.hints.items()]
        lines += ["", "**Expected:**", ""]
        lines += [
            f"- `{p.passage_id}` ({p.lang}, p.{p.page_start}{_flags(p)}): "
            f"{_cell(_excerpt(p.text, excerpt_words))}"
            for p in f.expected
        ]
        lines += ["", "**Retrieved instead:**", ""]
        lines += [
            f"{rank}. `{p.passage_id}` ({p.lang}): {_cell(_excerpt(p.text, excerpt_words))}"
            for rank, p in enumerate(f.retrieved, start=1)
        ]
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"
