"""Answer-quality metrics that need no model: abstention and citations.

Each function scores one answer and returns None when the metric does not apply to
it, so averages never mix in questions a metric cannot judge. Relevance is the human
labels (a set of ids, or groups as in `arag.eval.metrics`). A citation to a passage
that is not labelled counts as not relevant: labels can miss passages that also hold
the answer, so citation precision is a lower bound.
"""

from arag.eval.metrics import Relevant, as_groups
from arag.generate.answer import Answer


def abstention_correct(answer: Answer, category: str) -> float:
    """1.0 when the answer abstains on a `no_answer` question or answers any other one.

    A reply with problems and no claims counts as neither answering nor abstaining,
    so it is wrong either way.
    """
    if category == "no_answer":
        return 1.0 if answer.abstained else 0.0
    return 1.0 if answer.answered else 0.0


def citation_precision(answer: Answer, relevant: Relevant, category: str) -> float | None:
    """Share of the cited passages that are labelled relevant.

    Applies to answerable questions whose answer cites at least one passage. Citations
    to passages that were not given count as not relevant.
    """
    cited = answer.cited()
    if category == "no_answer" or not answer.answered or not cited:
        return None
    labelled: set[str] = set().union(*as_groups(relevant))
    return sum(pid in labelled for pid in cited) / len(cited)


def citation_recall(answer: Answer, relevant: Relevant, category: str) -> float | None:
    """Share of the labelled passages the answer cites (0.0 when it does not answer).

    Applies to every answerable question. Only passages that were given can be cited,
    so recall is also capped by retrieval: a labelled passage outside the top k is
    a retrieval miss that shows here too.
    """
    groups = as_groups(relevant)
    if category == "no_answer" or not groups:
        return None
    if not answer.answered:
        return 0.0
    cited = set(answer.cited())
    return sum(bool(g & cited) for g in groups) / len(groups)
