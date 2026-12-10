"""Draw a sample of judge decisions for a person to label, without showing the verdict.

The sheet holds what the judge saw (question, claim and cited passages, or answer
and reference answer) and an empty `label`. The person fills in `label` (true or
false) and copies the rows into the human labels file; the judge's own verdict is
left out so it cannot sway the person. The sample is seeded and balanced across
metric and question language, and skips decisions that are already labelled.
"""

import random
from collections.abc import Sequence
from typing import Any

from arag.eval.judge import Judgment, answer_plain_text, claim_inputs
from arag.eval.qrels import Question
from arag.generate.answer import Answer
from arag.passages import Passage


def sample_decisions(
    judgments: Sequence[Judgment], labelled: set[str], n: int, seed: int
) -> list[Judgment]:
    """Pick up to `n` unlabelled judge decisions, taking turns across metric and language.

    Args:
        judgments: a run's decisions.
        labelled: decision ids that already have a human label.
        n: how many to pick.
        seed: the sampling seed.

    Returns:
        The picked decisions, each id once.
    """
    unique: dict[str, Judgment] = {}
    for j in judgments:
        if j.source == "judge" and j.verdict is not None and j.decision_id not in labelled:
            unique.setdefault(j.decision_id, j)
    strata: dict[tuple[str, str], list[Judgment]] = {}
    for j in sorted(unique.values(), key=lambda j: j.decision_id):
        strata.setdefault((j.metric, j.lang), []).append(j)
    rng = random.Random(seed)
    for members in strata.values():
        rng.shuffle(members)
    order = sorted(strata)
    picked: list[Judgment] = []
    while len(picked) < n and any(strata.values()):
        for key in order:
            if strata[key] and len(picked) < n:
                picked.append(strata[key].pop())
    return picked


def sheet_row(
    judgment: Judgment,
    answer: Answer,
    question: Question,
    passages: dict[str, Passage],
) -> dict[str, Any]:
    """Return one labelling row: what the judge saw, and an empty label.

    Raises:
        KeyError: when a cited passage is not in `passages` (re-chunked since the run).
    """
    row: dict[str, Any] = {
        "decision_id": judgment.decision_id,
        "metric": judgment.metric,
        "label": None,
        "note": "",
        "lang": judgment.lang,
        "qid": judgment.qid,
        "question": question.question,
    }
    if judgment.metric == "faithfulness" and judgment.claim_index is not None:
        claim, blocks = claim_inputs(answer, judgment.claim_index, passages)
        row["instruction"] = "label true if the passages support every fact in the claim"
        row["claim"] = claim
        row["passages"] = blocks
    else:
        row["instruction"] = "label true if the answer gives the facts of the reference answer"
        row["reference"] = question.answer
        row["answer"] = answer_plain_text(answer)
    return row


def labelling_sheet(
    picked: Sequence[Judgment],
    answers: Sequence[Answer],
    questions: dict[str, Question],
    passages: dict[str, Passage],
) -> list[dict[str, Any]]:
    """Return the sheet rows for the picked decisions, in the order picked."""
    by_key = {(a.system, a.qid): a for a in answers}
    return [sheet_row(j, by_key[(j.system, j.qid)], questions[j.qid], passages) for j in picked]
