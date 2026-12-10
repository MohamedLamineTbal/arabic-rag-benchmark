"""Agreement between the LLM judge and human labels of the same decisions (#14).

A person labels a sample of judge decisions in `data/qrels/judge_labels.jsonl`, one
line per decision: its `decision_id`, the metric and a true/false `label`. Labels are
written by a person only. This module reads and checks them, and measures how often
the judge agrees: percent agreement and Cohen's kappa, overall and per question
language, with bootstrap intervals.
"""

import json
from collections.abc import Callable, Sequence
from dataclasses import asdict
from pathlib import Path

import numpy as np
from pydantic import BaseModel, ConfigDict, ValidationError

from arag.eval.bootstrap import FloatArray, bootstrap_pairs
from arag.eval.judge import JudgeMetric, Judgment

LANGS = ("ar", "en")
Statistic = Callable[[FloatArray, FloatArray], float]


class HumanLabel(BaseModel):
    """A person's verdict on one judge decision.

    Other fields (the question, claim and passages of a labelling sheet row) are
    allowed and ignored, so a filled-in sheet row can be copied as it is.
    """

    model_config = ConfigDict(extra="ignore", frozen=True, strict=True)

    decision_id: str
    metric: JudgeMetric
    label: bool
    note: str = ""


def load_human_labels(path: Path) -> tuple[list[HumanLabel], list[str]]:
    """Read human labels, collecting every problem (a missing file has no labels).

    Returns:
        The labels that parsed, and a list of problems (line-numbered).
    """
    if not path.is_file():
        return [], []
    labels: list[HumanLabel] = []
    problems: list[str] = []
    with path.open(encoding="utf-8") as f:
        for number, line in enumerate(f, start=1):
            if not line.strip():
                continue
            try:
                labels.append(HumanLabel.model_validate(json.loads(line)))
            except (json.JSONDecodeError, ValidationError) as exc:
                problems.append(f"line {number}: {exc}")
    seen: set[str] = set()
    for label in labels:
        if label.decision_id in seen:
            problems.append(f"{label.decision_id}: labelled twice")
        seen.add(label.decision_id)
    return labels, problems


def percent_agreement(a: FloatArray, b: FloatArray) -> float:
    """Share of items where both raters gave the same verdict."""
    return float(np.mean(a == b))


def cohen_kappa(a: FloatArray, b: FloatArray) -> float:
    """Cohen's kappa for two raters' binary verdicts (1.0 / 0.0).

    Returns NaN when chance agreement is 1 (both raters always gave the same single
    verdict), where kappa is undefined.
    """
    observed = float(np.mean(a == b))
    pa, pb = float(np.mean(a)), float(np.mean(b))
    expected = pa * pb + (1.0 - pa) * (1.0 - pb)
    if expected >= 1.0:
        return float("nan")
    return (observed - expected) / (1.0 - expected)


def _stats(
    pairs: list[tuple[bool, bool]], samples: int, confidence: float, seed: int
) -> dict[str, object]:
    judge = [float(j) for j, _ in pairs]
    human = [float(h) for _, h in pairs]

    def interval(stat: Statistic) -> dict[str, float | int]:
        rng = np.random.default_rng(seed)
        return asdict(bootstrap_pairs(judge, human, stat, samples, confidence, rng))

    return {
        "n": len(pairs),
        "judge_true": int(sum(judge)),
        "human_true": int(sum(human)),
        "percent_agreement": interval(percent_agreement),
        "kappa": interval(cohen_kappa),
    }


def judge_agreement(
    judgments: Sequence[Judgment],
    labels: Sequence[HumanLabel],
    samples: int,
    confidence: float,
    seed: int,
) -> dict[str, object]:
    """Compare the judge's verdicts with human labels, per metric, overall and per language.

    Only decisions made by the judge with a readable verdict are compared; rule
    decisions need no agreement check. A decision that appears more than once in a
    run (the same claim and passages under two systems) counts once.

    Args:
        judgments: the run's decisions.
        labels: the human labels.
        samples: bootstrap resamples.
        confidence: e.g. 0.95.
        seed: the config's seed.

    Returns:
        A JSON-ready summary, with how many labels match no decision of this run.
    """
    human = {label.decision_id: label for label in labels}
    judged: dict[str, Judgment] = {}
    for j in judgments:
        if j.source == "judge" and j.verdict is not None:
            judged.setdefault(j.decision_id, j)
    metrics: dict[str, object] = {}
    for metric in ("faithfulness", "correctness"):
        matched = [
            (j, human[did])
            for did, j in judged.items()
            if did in human and j.metric == metric and human[did].metric == metric
        ]
        pairs = [(bool(j.verdict), h.label) for j, h in matched]
        metrics[metric] = {
            "judged": sum(j.metric == metric for j in judged.values()),
            "overall": _stats(pairs, samples, confidence, seed),
            "per_language": {
                lang: _stats(
                    [(bool(j.verdict), h.label) for j, h in matched if j.lang == lang],
                    samples,
                    confidence,
                    seed,
                )
                for lang in LANGS
            },
        }
    return {
        "metrics": metrics,
        "labels": len(labels),
        "labels_not_in_run": sum(did not in judged for did in human),
    }
