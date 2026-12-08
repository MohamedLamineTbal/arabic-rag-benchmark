"""Score labels written on one chunking against passages from another.

Questions list the passages that answer them, as ids from the chunking they were
labelled on. Another chunking makes other passages, so each labelled passage becomes
a group: the passages of the same document whose text overlaps it enough. A labelled
passage counts as found when any passage of its group is retrieved (see metrics).
"""

from collections import Counter

from arag.eval.qrels import Question
from arag.passages import Passage


def word_overlap(a: str, b: str) -> float:
    """Return the words two texts share, as a share of the shorter text's words.

    1.0 when one text contains the other; 0.0 when they share nothing or one is empty.
    """
    words_a, words_b = Counter(a.split()), Counter(b.split())
    shorter = min(sum(words_a.values()), sum(words_b.values()))
    if shorter == 0:
        return 0.0
    return sum((words_a & words_b).values()) / shorter


def map_relevance(
    questions: list[Question],
    label_passages: list[Passage],
    passages: list[Passage],
    min_overlap: float,
) -> tuple[dict[str, list[set[str]]], list[str]]:
    """Map each question's labelled passages onto the passages being evaluated.

    Args:
        questions: the questions, labelled with ids from `label_passages`.
        label_passages: the passages the labels refer to.
        passages: the passages being evaluated (another chunking).
        min_overlap: the least `word_overlap` for a passage to count.

    Returns:
        Relevance groups per answerable question id, and the labelled passages no
        passage overlaps enough (as "qid:passage_id"); those stay in the groups as
        empty sets, so they count as never found instead of being dropped.
    """
    by_id = {p.passage_id: p for p in label_passages}
    by_doc: dict[str, list[Passage]] = {}
    for p in passages:
        by_doc.setdefault(p.doc_id, []).append(p)
    cache: dict[str, set[str]] = {}

    def group(label_id: str) -> set[str]:
        if label_id not in cache:
            label = by_id[label_id]
            cache[label_id] = {
                p.passage_id
                for p in by_doc.get(label.doc_id, [])
                if word_overlap(label.text, p.text) >= min_overlap
            }
        return cache[label_id]

    relevance: dict[str, list[set[str]]] = {}
    unmapped: list[str] = []
    for q in questions:
        if not q.relevant:
            continue
        relevance[q.qid] = [group(pid) for pid in q.relevant]
        unmapped += [f"{q.qid}:{pid}" for pid in q.relevant if not group(pid)]
    return relevance, unmapped
