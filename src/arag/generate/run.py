"""Generate answers for every question in a run, and save and count them."""

import logging
from collections.abc import Sequence
from pathlib import Path

from arag.config import Config
from arag.eval.qrels import Question
from arag.generate.answer import Answer, generate_answer, load_answer_prompt
from arag.generate.llm import Generator
from arag.passages import Passage

logger = logging.getLogger(__name__)


def generate_run_answers(
    cfg: Config,
    questions: list[Question],
    ranked: dict[str, dict[str, list[str]]],
    passages: dict[str, Passage],
    generator: Generator,
) -> dict[str, list[Answer]]:
    """Answer every question from each generation system's top-k passages.

    `no_answer` questions are answered too: abstaining on them is what is measured.

    Args:
        cfg: the config; its `generation` section must be set.
        questions: all questions, in file order.
        ranked: retrieved passage ids per system and question id.
        passages: every passage by id.
        generator: the language model.

    Returns:
        Answers per generation system, in question order.
    """
    gen = cfg.generation
    if gen is None:
        raise ValueError("the config has no generation section")
    prompt = load_answer_prompt(gen.prompt_file)
    answers: dict[str, list[Answer]] = {}
    for system in gen.systems:
        rows = []
        for q in questions:
            context = [passages[pid] for pid in ranked[system][q.qid][: gen.k]]
            rows.append(
                generate_answer(
                    q.qid,
                    system,
                    q.question,
                    context,
                    prompt,
                    gen.llm,
                    generator,
                    cfg.paths.cache_dir,
                )
            )
        new_calls = sum(not a.cached for a in rows)
        logger.info("Answered %d questions with %s (%d new calls)", len(rows), system, new_calls)
        answers[system] = rows
    return answers


def answer_counts(answers: Sequence[Answer]) -> dict[str, int]:
    """Count answered, abstained and problem replies, and tokens (new calls apart)."""
    fresh = [a for a in answers if not a.cached]
    return {
        "questions": len(answers),
        "answered": sum(a.answered for a in answers),
        "abstained": sum(a.abstained for a in answers),
        "with_problems": sum(bool(a.problems) for a in answers),
        "cached": len(answers) - len(fresh),
        "input_tokens": sum(a.input_tokens for a in answers),
        "output_tokens": sum(a.output_tokens for a in answers),
        "new_input_tokens": sum(a.input_tokens for a in fresh),
        "new_output_tokens": sum(a.output_tokens for a in fresh),
    }


def write_answers(path: Path, answers: dict[str, list[Answer]]) -> None:
    """Write every answer as one JSON line, systems in order."""
    with path.open("w", encoding="utf-8") as f:
        for rows in answers.values():
            for a in rows:
                f.write(a.model_dump_json() + "\n")


def read_answers(path: Path) -> list[Answer]:
    """Read answers written by `write_answers`."""
    with path.open(encoding="utf-8") as f:
        return [Answer.model_validate_json(line) for line in f if line.strip()]
