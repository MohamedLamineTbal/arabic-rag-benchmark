"""A small project for API tests: a served config, its passages, test questions.

The questions are test data for the pipeline, not benchmark questions.
"""

import json
from functools import partial
from pathlib import Path

from arag.api.service import Runner
from arag.config import load_config
from arag.eval.runner import evaluate
from arag.ingest.pipeline import passages_path
from arag.passages import write_passages
from tests.conftest import default_config_dict, write_config
from tests.retrievers.helpers import FakeEncoder, FakeScorer, corpus

QUESTIONS = [
    {"qid": "t1", "question": "إجازة سنوية", "category": "simple_ar", "relevant": ["p1"]},
    {"qid": "t2", "question": "annual leave", "category": "en_to_ar", "relevant": ["p1", "p3"]},
    {"qid": "t3", "question": "سعر السهم", "category": "no_answer", "relevant": []},
]


def make_project(folder: Path, ingest: bool = True, questions: bool = True) -> Path:
    """Write a served config (configs/test.yaml) and, optionally, passages and questions.

    Returns:
        The served config's path.
    """
    data = default_config_dict()
    data["evaluation"]["bootstrap_samples"] = 100
    path = write_config(folder, data)
    cfg = load_config(path)
    if ingest:
        write_passages(corpus(), passages_path(cfg))
    if questions:
        cfg.paths.qrels_path.parent.mkdir(parents=True, exist_ok=True)
        cfg.paths.qrels_path.write_text(
            "".join(json.dumps(q, ensure_ascii=False) + "\n" for q in QUESTIONS),
            encoding="utf-8",
        )
    return path


def fake_runner() -> Runner:
    """Return the real evaluation runner with fake models."""
    return partial(evaluate, encoder=FakeEncoder(), scorer=FakeScorer())
