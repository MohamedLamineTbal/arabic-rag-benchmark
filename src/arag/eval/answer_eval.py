"""Score every answer and aggregate like retrieval: intervals overall, per category and
paired comparisons with the first generation system.

A metric that does not apply to a question (None) is left out of that metric's mean
and of its paired comparison, and `n` in every interval says how many questions
it covers. Nothing is dropped from `answer_scores.csv`.
"""

import csv
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from arag.eval.answer_metrics import abstention_correct, citation_precision, citation_recall
from arag.eval.bootstrap import bootstrap_mean, excludes_zero, paired_bootstrap_diff
from arag.eval.judge import Judgment
from arag.eval.metrics import Relevant
from arag.eval.qrels import CATEGORIES, Question
from arag.generate.answer import Answer

RULE_METRICS = ("abstention_accuracy", "citation_precision", "citation_recall")
JUDGED_METRICS = ("faithfulness", "correctness")


@dataclass
class AnswerScore:
    """One system's answer to one question and its metric values (None: not applicable)."""

    system: str
    question: Question
    answer: Answer
    values: dict[str, float | None]


def faithfulness_score(judgments: list[Judgment]) -> float | None:
    """Share of an answer's judged claims that are supported; None when none was judged."""
    verdicts = [j.verdict for j in judgments if j.verdict is not None]
    return sum(verdicts) / len(verdicts) if verdicts else None


def score_answers(
    answers: dict[str, list[Answer]],
    questions: dict[str, Question],
    relevance: dict[str, Relevant],
    judgments: list[Judgment] | None,
) -> dict[str, list[AnswerScore]]:
    """Return every metric for every answer.

    Args:
        answers: answers per system.
        questions: questions by id.
        relevance: labelled passages per answerable question id.
        judgments: the judge's decisions, or None when no judge is configured
            (faithfulness and correctness are then left out).

    Returns:
        Scores per system, in answer order.
    """
    by_answer: dict[tuple[str, str, str], list[Judgment]] = {}
    for j in judgments or []:
        by_answer.setdefault((j.system, j.qid, j.metric), []).append(j)
    scores: dict[str, list[AnswerScore]] = {}
    for system, rows in answers.items():
        scored = []
        for a in rows:
            q = questions[a.qid]
            relevant = relevance.get(q.qid, set())
            values: dict[str, float | None] = {
                "abstention_accuracy": abstention_correct(a, q.category),
                "citation_precision": citation_precision(a, relevant, q.category),
                "citation_recall": citation_recall(a, relevant, q.category),
            }
            if judgments is not None:
                values["faithfulness"] = faithfulness_score(
                    by_answer.get((system, a.qid, "faithfulness"), [])
                )
                correct = by_answer.get((system, a.qid, "correctness"), [])
                verdict = correct[0].verdict if correct else None
                values["correctness"] = None if verdict is None else float(verdict)
            scored.append(AnswerScore(system, q, a, values))
        scores[system] = scored
    return scores


def summarize_answer_scores(
    scores: dict[str, list[AnswerScore]],
    baseline: str,
    samples: int,
    confidence: float,
    seed: int,
) -> dict[str, object]:
    """Aggregate answer scores into bootstrap intervals and paired comparisons.

    Every interval uses a generator freshly seeded with `seed`.

    Args:
        scores: per-answer scores per system.
        baseline: the system the others are compared with.
        samples: bootstrap resamples.
        confidence: e.g. 0.95.
        seed: the config's seed.

    Returns:
        A JSON-ready summary.
    """

    def interval(values: list[float]) -> dict[str, float | int]:
        return asdict(bootstrap_mean(values, samples, confidence, np.random.default_rng(seed)))

    def present(rows: list[AnswerScore], metric: str, category: str | None) -> list[float]:
        found = [r.values.get(metric) for r in rows if category in (None, r.question.category)]
        return [v for v in found if v is not None]

    used = {m for rows in scores.values() for r in rows for m in r.values}
    metrics = [m for m in (*RULE_METRICS, *JUDGED_METRICS) if m in used]
    systems: dict[str, object] = {}
    for name, rows in scores.items():
        per_category = {
            cat: {m: interval(present(rows, m, cat)) for m in metrics}
            for cat in CATEGORIES
            if any(r.question.category == cat for r in rows)
        }
        systems[name] = {
            "overall": {m: interval(present(rows, m, None)) for m in metrics},
            "per_category": per_category,
        }

    comparisons: dict[str, object] = {}
    base = {r.question.qid: r.values for r in scores[baseline]}
    for name, rows in scores.items():
        if name == baseline:
            continue
        by_metric = {}
        for m in metrics:
            ours: list[float] = []
            theirs: list[float] = []
            for r in rows:
                x, y = base[r.question.qid].get(m), r.values.get(m)
                if x is not None and y is not None:
                    ours.append(x)
                    theirs.append(y)
            diff = paired_bootstrap_diff(
                ours,
                theirs,
                samples,
                confidence,
                np.random.default_rng(seed),
            )
            by_metric[m] = {**asdict(diff), "ci_excludes_zero": excludes_zero(diff)}
        comparisons[name] = by_metric
    return {
        "metrics": metrics,
        "baseline": baseline,
        "systems": systems,
        "comparisons_vs_baseline": comparisons,
    }


def write_answer_scores(path: Path, scores: dict[str, list[AnswerScore]]) -> None:
    """Write one CSV row per system and question with every metric (blank: not applicable)."""
    metrics = list(dict.fromkeys(m for rows in scores.values() for r in rows for m in r.values))
    columns = ["system", "qid", "category", "lang", "abstained", "answered", "cited",
               "problems", *metrics]  # fmt: skip
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        for rows in scores.values():
            for r in rows:
                values = {m: "" if v is None else f"{v:.6f}" for m, v in r.values.items()}
                writer.writerow(
                    {
                        "system": r.system,
                        "qid": r.question.qid,
                        "category": r.question.category,
                        "lang": r.answer.lang,
                        "abstained": int(r.answer.abstained),
                        "answered": int(r.answer.answered),
                        "cited": " ".join(r.answer.cited()),
                        "problems": "; ".join(r.answer.problems),
                        **values,
                    }
                )


def judge_counts(judgments: list[Judgment]) -> dict[str, dict[str, int]]:
    """Count decisions per metric: by the judge, by rule, unreadable, and new calls."""
    counts: dict[str, dict[str, int]] = {}
    for j in judgments:
        c = counts.setdefault(j.metric, {"judge": 0, "rule": 0, "unreadable": 0, "new_calls": 0})
        c[j.source] += 1
        c["unreadable"] += j.verdict is None
        c["new_calls"] += j.source == "judge" and not j.cached
    return counts
