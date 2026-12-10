"""A small project for API tests: a served config, its passages, test questions.

The questions are test data for the pipeline, not benchmark questions.
"""

import json
from functools import partial
from pathlib import Path

import yaml

from arag.api.service import Runner
from arag.config import load_config
from arag.eval.runner import evaluate
from arag.ingest.pipeline import passages_path
from arag.passages import write_passages
from tests.conftest import PROJECT_ROOT, default_config_dict, write_config
from tests.retrievers.helpers import FakeEncoder, FakeScorer, corpus

QUESTIONS = [
    {"qid": "t1", "question": "إجازة سنوية", "category": "simple_ar", "relevant": ["p1"]},
    {"qid": "t2", "question": "annual leave", "category": "en_to_ar", "relevant": ["p1", "p3"]},
    {"qid": "t3", "question": "سعر السهم", "category": "no_answer", "relevant": []},
]


def make_project(
    folder: Path, ingest: bool = True, questions: bool = True, generation: bool = False
) -> Path:
    """Write a served config (configs/test.yaml) and, optionally, passages and questions.

    Args:
        generation: add the shipped `generation` section, for `/ask`.

    Returns:
        The served config's path.
    """
    data = default_config_dict()
    data["evaluation"]["bootstrap_samples"] = 100
    if generation:
        shipped = (PROJECT_ROOT / "configs" / "generation.yaml").read_text(encoding="utf-8")
        data["generation"] = yaml.safe_load(shipped)["generation"]
        data["generation"]["prompt_file"] = str(PROJECT_ROOT / "prompts" / "answer_v1.yaml")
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
