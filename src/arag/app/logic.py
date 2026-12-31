"""What the app does, without any user-interface code, so it can be tested on its own.

The question tab only saves what the person typed and ticked; nothing here writes
or changes questions or relevance labels by itself.
"""

import csv
import importlib.util
import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path

from arag.config import Config, SystemConfig
from arag.documents import load_documents
from arag.eval.crosslingual import target_corpus
from arag.eval.qrels import CATEGORIES, Question, check_questions, load_questions
from arag.generate.answer import Answer, generate_answer, load_answer_prompt
from arag.generate.llm import Generator, make_generator
from arag.generate.prompts import PromptFile
from arag.ingest.pipeline import passages_path
from arag.passages import Passage, read_passages
from arag.retrievers.base import Retriever
from arag.retrievers.dense import Encoder
from arag.retrievers.factory import (
    build_retriever,
    model_key,
    needs_model_extra,
    shared_encoders,
    shared_scorer,
    uses_dense,
    uses_rerank,
)
from arag.retrievers.rerank import Scorer

logger = logging.getLogger(__name__)

QID_NUMBER = re.compile(r"^q(\d+)$")


@dataclass(frozen=True)
class ResultRow:
    """One retrieved passage as the app shows it."""

    rank: int
    score: float
    passage: Passage


def dense_installed() -> bool:
    """True when the optional embedding libraries are installed."""
    return importlib.util.find_spec("sentence_transformers") is not None


def runnable_systems(cfg: Config, has_encoder: bool = False, has_scorer: bool = False) -> list[str]:
    """Return the names of the config's systems that can run here.

    A system that needs a model runs when the optional `dense` extra is installed,
    or when the model is passed in (tests pass fakes).

    Args:
        cfg: the experiment config.
        has_encoder: an embedding model is passed in.
        has_scorer: a cross-encoder is passed in.
    """
    installed = dense_installed()

    def can_run(system: SystemConfig) -> bool:
        if installed or not needs_model_extra(system, cfg):
            return True
        encoder_ok = has_encoder or not uses_dense(system, cfg)
        scorer_ok = has_scorer or not uses_rerank(system)
        return encoder_ok and scorer_ok

    return [s.name for s in cfg.evaluation.systems if can_run(s)]


class SearchService:
    """Builds each configured system once, on first use, and searches with it."""

    def __init__(
        self,
        cfg: Config,
        encoder: Encoder | None = None,
        scorer: Scorer | None = None,
        generator: Generator | None = None,
    ) -> None:
        """Load the passages; retrievers are built when first searched.

        Args:
            cfg: the experiment config.
            encoder: embedding model override (tests pass a fake).
            scorer: cross-encoder override (tests pass a fake).
            generator: language model override (tests pass a fake).

        Raises:
            FileNotFoundError: when ingestion has not been run.
        """
        path = passages_path(cfg)
        if not path.is_file():
            raise FileNotFoundError(f"{path} not found; run `arag ingest` first")
        self.cfg = cfg
        self.passages = read_passages(path)
        self.by_id = {p.passage_id: p for p in self.passages}
        csv_path = cfg.paths.documents_csv
        documents = load_documents(csv_path) if csv_path.is_file() else []
        self.titles = {d.doc_id: d.title for d in documents}
        self._encoder = encoder
        self._encoders: dict[str, Encoder] = {}
        self._scorer = scorer
        self._retrievers: dict[tuple[str, str | None], Retriever] = {}  # by system, language
        self._generator = generator
        gen = cfg.generation
        self.prompt: PromptFile | None = load_answer_prompt(gen.prompt_file) if gen else None

    def systems(self) -> list[str]:
        """Return the names of the systems that can run here."""
        return runnable_systems(self.cfg, self._encoder is not None, self._scorer is not None)

    def user_system(self) -> str:
        """Return the system end users search with: the configured one if it can run here."""
        available = self.systems()
        wanted = self.cfg.app.search_system if self.cfg.app else self.cfg.evaluation.baseline
        if wanted in available:
            return wanted
        logger.warning("%s cannot run here; searching with %s instead", wanted, available[0])
        return available[0]

    def _retriever(self, name: str, lang: str | None = None) -> Retriever:
        if (name, lang) not in self._retrievers:
            passages = self.passages if lang is None else target_corpus(self.passages, lang)
            if not passages:
                raise ValueError(f"no {lang!r} passages to search")
            system = next(s for s in self.cfg.evaluation.systems if s.name == name)
            needs_load = self._encoder is None and uses_dense(system, self.cfg)
            if needs_load and model_key(self.cfg.dense_for(system)) not in self._encoders:
                self._encoders.update(shared_encoders([system], self.cfg))
            if self._scorer is None and uses_rerank(system):
                self._scorer = shared_scorer([system], self.cfg)
            self._retrievers[name, lang] = build_retriever(
                system, passages, self.cfg, self._encoder or self._encoders, self._scorer
            )
        return self._retrievers[name, lang]

    def load(self) -> None:
        """Build every system that can run here, loading their models."""
        for name in self.systems():
            self._retriever(name)

    def loaded(self) -> bool:
        """Return whether every system that can run here is built."""
        return all((name, None) in self._retrievers for name in self.systems())

    def search(
        self, query: str, systems: list[str], k: int, lang: str | None = None
    ) -> dict[str, list[ResultRow]]:
        """Search the query with each named system.

        Args:
            query: the question.
            systems: system names from `systems()`.
            k: how many passages per system.
            lang: search only the passages in this language, as the benchmark does for
                cross-lingual questions (decision 020); None searches all of them.

        Returns:
            Rows per system, best first; empty lists for an empty query.

        Raises:
            ValueError: unknown or unavailable systems, or no passages in `lang`.
        """
        unknown = sorted(set(systems) - set(self.systems()))
        if unknown:
            raise ValueError(f"unknown or unavailable systems: {unknown}")
        if not query.strip():
            return {name: [] for name in systems}
        return {
            name: [
                ResultRow(h.rank, h.score, self.by_id[h.passage_id])
                for h in self._retriever(name, lang).search(query, k)
            ]
            for name in systems
        }

    def answer(
        self, query: str, system: str, lang: str | None = None
    ) -> tuple[Answer | None, list[ResultRow]]:
        """Answer from the system's top passages, when the config has a generation section.

        Args:
            query: the question.
            system: the system whose passages are given to the model.
            lang: answer from the passages in this language only; None uses all of them.

        Returns:
            The answer (None without generation or for an empty query), and the
            passages it was written from.

        Raises:
            GenerationError: when the reply is not cached and the model cannot be called.
        """
        gen = self.cfg.generation
        if gen is None or self.prompt is None or not query.strip():
            return None, []
        rows = self.search(query, [system], gen.k, lang)[system]
        if self._generator is None:
            self._generator = make_generator(gen.llm)
        answer = generate_answer(
            "app",
            system,
            query,
            [r.passage for r in rows],
            self.prompt,
            gen.llm,
            self._generator,
            self.cfg.paths.cache_dir,
        )
        return answer, rows


def suggest_qid(questions_path: Path) -> str:
    """Return the next free id of the form q001, q002, ... for the questions file."""
    numbers = [0]
    if questions_path.is_file():
        questions, _ = load_questions(questions_path)
        for q in questions:
            match = QID_NUMBER.match(q.qid)
            if match:
                numbers.append(int(match.group(1)))
    return f"q{max(numbers) + 1:03d}"


def save_question(
    questions_path: Path,
    passage_ids: set[str],
    qid: str,
    question: str,
    category: str,
    relevant: list[str],
    notes: str,
) -> list[str]:
    """Append one question the person wrote, if it and the whole file stay valid.

    Nothing is written when there is any problem.

    Args:
        questions_path: the questions JSONL file (created if missing).
        passage_ids: ids of the current passages.
        qid: the question id.
        question: the question text, as typed.
        category: one of the fixed categories.
        relevant: passage ids the person marked as answering it.
        notes: optional notes.

    Returns:
        The problems found; empty when the question was saved.
    """
    try:
        new = Question.model_validate(
            {
                "qid": qid.strip(),
                "question": question.strip(),
                "category": category,
                "relevant": relevant,
                "notes": notes.strip(),
            }
        )
    except ValueError as exc:
        return [str(exc)]
    existing: list[Question] = []
    if questions_path.is_file():
        existing, problems = load_questions(questions_path)
        if problems:
            return ["fix the questions file first:", *problems]
    problems = check_questions([*existing, new], passage_ids)
    if problems:
        return problems
    questions_path.parent.mkdir(parents=True, exist_ok=True)
    needs_newline = (
        questions_path.is_file()
        and questions_path.stat().st_size > 0
        and not questions_path.read_bytes().endswith(b"\n")
    )
    with questions_path.open("a", encoding="utf-8") as f:
        if needs_newline:
            f.write("\n")
        f.write(json.dumps(new.model_dump(exclude_none=True), ensure_ascii=False) + "\n")
    return []


def category_counts(questions_path: Path) -> dict[str, int]:
    """Return how many questions each category has so far."""
    counts = dict.fromkeys(CATEGORIES, 0)
    if questions_path.is_file():
        for q in load_questions(questions_path)[0]:
            counts[q.category] += 1
    return counts


def list_runs(results_dir: Path) -> list[str]:
    """Return run ids that have a summary, newest first."""
    if not results_dir.is_dir():
        return []
    runs = [p.name for p in results_dir.iterdir() if (p / "summary.md").is_file()]
    return sorted(runs, reverse=True)


def load_run(results_dir: Path, run_id: str) -> tuple[str, list[str], list[list[str]]]:
    """Return a run's summary Markdown and its per-query table (header, rows).

    Raises:
        ValueError: when `run_id` is not a run folder in `results_dir`.
    """
    if run_id not in list_runs(results_dir):
        raise ValueError(f"no run {run_id!r} in {results_dir}")
    run_dir = results_dir / run_id
    summary = (run_dir / "summary.md").read_text(encoding="utf-8")
    with (run_dir / "per_query.csv").open(encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        header = next(reader, [])
        rows = list(reader)
    return summary, header, rows
