"""What the HTTP API does, without FastAPI, so it is tested without the `api` extra.

Everything reuses the engine: configs are loaded with `load_config`, searches go
through the app's `SearchService`, runs are read as the runner wrote them and
evaluations call the runner. Requests name configs, runs and jobs; only configs
in the served config's folder can be used, and no file path comes from a request.
Nothing here writes questions or relevance labels.
"""

import importlib.metadata
import json
import logging
import re
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, BinaryIO

import yaml

from arag import datasets
from arag.api.drafts import apply_draft, describe_detail, labels_chunking, render_yaml
from arag.api.messages import failed_run_message
from arag.api.schemas import (
    NAME_PATTERN,
    AskResponse,
    CollectionDetail,
    ConfigDetail,
    ConfigDraft,
    ConfigInfo,
    ConfigPages,
    ConfigPassages,
    EvaluationJob,
    FailureReport,
    Hit,
    IngestedDocument,
    IngestResult,
    Page,
    Pages,
    PassageOut,
    Passages,
    QueryRows,
    QuestionCreate,
    Questions,
    RunComparison,
    RunDetail,
    RunSummary,
    SavedConfig,
    SearchResponse,
    SearchState,
    StoredPassageOut,
    SystemInfo,
)
from arag.app.logic import (
    ResultRow,
    SearchService,
    category_counts,
    list_runs,
    load_run,
    runnable_systems,
    save_question,
    suggest_qid,
)
from arag.config import Config, find_project_root, load_config
from arag.datasets import Collection, DocumentUpload
from arag.documents import Document, load_documents
from arag.eval.compare import compare, metric_values
from arag.eval.crosslingual import target_language
from arag.eval.qrels import Category, Question, check_questions, load_questions
from arag.eval.runner import evaluate
from arag.generate.llm import Generator
from arag.ingest.extract import file_sha256
from arag.ingest.pipeline import ingest_all, passages_path
from arag.normalize.display import display_text
from arag.passages import Passage, read_passages
from arag.retrievers.dense import Encoder
from arag.retrievers.rerank import Scorer

logger = logging.getLogger(__name__)

Runner = Callable[[Config, Path, str], Path]
Ingester = Callable[[Config], None]
NAME = re.compile(NAME_PATTERN)


class NotFoundError(LookupError):
    """A named config, run, file or job does not exist (HTTP 404)."""


class ConflictError(RuntimeError):
    """The request cannot be served in the current state (HTTP 409)."""


class QuestionProblemsError(ValueError):
    """The validator refused a question; nothing was written (HTTP 422)."""

    def __init__(self, problems: list[str]) -> None:
        """Args: problems: every problem the validator found."""
        super().__init__("\n".join(problems))
        self.problems = problems


def package_version() -> str:
    """Return the installed version of this package."""
    return importlib.metadata.version("arag")


def now_iso() -> str:
    """Return the local time as an ISO 8601 string, to the second."""
    return datetime.now().astimezone().isoformat(timespec="seconds")


class ConfigRegistry:
    """The configs a request may name: the YAML files next to the served config."""

    def __init__(self, served: Path) -> None:
        """Remember the served config and its folder.

        Args:
            served: the config the API was started with.
        """
        self.served = served.resolve()
        self.folder = self.served.parent
        self.served_name = self.served.stem

    def names(self) -> list[str]:
        """Return the names (file stems) of the configs in the folder, sorted."""
        return sorted(
            p.stem for p in self.folder.glob("*.yaml") if p.is_file() and NAME.match(p.stem)
        )

    def path(self, name: str | None) -> Path:
        """Return the file of a named config; None means the served one.

        Raises:
            NotFoundError: when no config of that name is in the folder.
        """
        if name is None:
            return self.served
        if not NAME.match(name) or name not in self.names():
            raise NotFoundError(f"no config {name!r}; choose one of {self.names()}")
        return self.folder / f"{name}.yaml"

    def load(self, name: str | None) -> Config:
        """Load and validate a named config.

        Raises:
            NotFoundError: when the config does not exist.
            ValueError: when it is invalid.
        """
        return load_config(self.path(name))

    def resolve_name(self, name: str | None) -> str:
        """Return the name a request means: the served config's name when None."""
        return self.served_name if name is None else name

    def detail(self, name: str) -> ConfigDetail:
        """Describe what the Experiment Lab may change in a named config.

        Raises:
            NotFoundError: unknown config.
            ValueError: invalid config.
        """
        path = self.path(name)
        return describe_detail(name, path.read_text(encoding="utf-8"), load_config(path))

    def save(self, draft: ConfigDraft) -> SavedConfig:
        """Write a new config next to the others: a copy of the base with the draft applied.

        The file is validated before it is written and never replaces an existing one.

        Raises:
            NotFoundError: unknown base config.
            ConflictError: a config of that name exists.
            ValueError: the result is not a valid config.
        """
        base_name = self.resolve_name(draft.base)
        base_path = self.path(draft.base)
        if draft.name in self.names():
            raise ConflictError(f"config {draft.name!r} exists; configs are never overwritten")
        base_raw = yaml.safe_load(base_path.read_text(encoding="utf-8"))
        data = apply_draft(base_raw, load_config(base_path), draft)
        Config.model_validate(data)  # raises ValueError with every problem
        target = self.folder / f"{draft.name}.yaml"
        try:
            with target.open("x", encoding="utf-8") as f:
                f.write(render_yaml(data, base_name, draft.description))
        except FileExistsError:
            raise ConflictError(f"config {draft.name!r} exists") from None
        return SavedConfig(
            name=draft.name, base=base_name, info=describe_config(draft.name, target, False)
        )


def describe_config(name: str, path: Path, served: bool) -> ConfigInfo:
    """Describe one config: valid or not, ingested or not, and its systems."""
    try:
        cfg = load_config(path)
    except (ValueError, OSError) as exc:
        return ConfigInfo(name=name, served=served, valid=False, error=str(exc), ingested=False)
    available = set(runnable_systems(cfg))
    return ConfigInfo(
        name=name,
        served=served,
        valid=True,
        ingested=passages_path(cfg).is_file(),
        chunking=cfg.chunking.tag(),
        baseline=cfg.evaluation.baseline,
        generation=cfg.generation is not None,
        systems=[
            SystemInfo(
                name=s.name,
                retriever=s.retriever,
                dense_model=s.dense_model,
                available=s.name in available,
            )
            for s in cfg.evaluation.systems
        ],
    )


def describe_configs(registry: ConfigRegistry) -> list[ConfigInfo]:
    """Describe every config next to the served one."""
    return [
        describe_config(name, registry.path(name), name == registry.served_name)
        for name in registry.names()
    ]


@dataclass
class _CachedService:
    stamp: tuple[int, int]
    service: SearchService
    lock: threading.Lock = field(default_factory=threading.Lock)


def _hit(row: ResultRow, titles: dict[str, str]) -> Hit:
    passage = PassageOut(
        **row.passage.model_dump(),
        title=titles.get(row.passage.doc_id),
        display_text=display_text(row.passage.text, row.passage.flags),
    )
    return Hit(rank=row.rank, score=row.score, passage=passage)


class SearchPool:
    """One `SearchService` per config, rebuilt when the config or its passages change."""

    def __init__(
        self,
        registry: ConfigRegistry,
        default_k: int,
        encoder: Encoder | None = None,
        scorer: Scorer | None = None,
        generator: Generator | None = None,
    ) -> None:
        """Create an empty pool; services are built on first search.

        Args:
            registry: the configs requests may name.
            default_k: passages per system when a search names no k.
            encoder: embedding model override (tests pass a fake).
            scorer: cross-encoder override (tests pass a fake).
            generator: language model override (tests pass a fake).
        """
        self.registry = registry
        self.default_k = default_k
        self._encoder = encoder
        self._scorer = scorer
        self._generator = generator
        self._services: dict[str, _CachedService] = {}
        self._lock = threading.Lock()
        self._loading: set[str] = set()  # configs whose models are being loaded
        self._failed: set[str] = set()  # configs whose last warm-up failed

    def _stamp(self, name: str) -> tuple[Config, tuple[int, int]]:
        path = self.registry.path(name)
        cfg = load_config(path)
        passages = passages_path(cfg)
        if not passages.is_file():
            raise ConflictError(f"config {name!r} is not ingested; run `arag ingest` first")
        return cfg, (path.stat().st_mtime_ns, passages.stat().st_mtime_ns)

    def _cached(self, name: str) -> _CachedService:
        cfg, stamp = self._stamp(name)
        with self._lock:
            cached = self._services.get(name)
            if cached is None or cached.stamp != stamp:
                cached = _CachedService(
                    stamp, SearchService(cfg, self._encoder, self._scorer, self._generator)
                )
                self._services[name] = cached
            return cached

    def state(self, config: str | None = None) -> SearchState:
        """Return whether a config's search models are loaded (None means the served one).

        `ready` is read from the loaded models themselves, so it turns back to `idle`
        when the config or its passages change and the next search must reload them.
        """
        name = self.registry.resolve_name(config)
        with self._lock:
            if name in self._loading:
                return "loading"
            cached = self._services.get(name)
            failed = name in self._failed
        try:
            fresh = cached is not None and cached.stamp == self._stamp(name)[1]
        except (ConflictError, OSError, ValueError):
            fresh = False
        if fresh and cached is not None and cached.service.loaded():
            return "ready"
        return "failed" if failed else "idle"

    def warm(self, config: str | None = None) -> None:
        """Load a config's passages and models, and build every system it can run.

        The first search otherwise does this and takes about a minute. Failures are
        logged and reported by `state`, not raised; the first search then loads them.

        Args:
            config: a config name; None means the served one.
        """
        name = self.registry.resolve_name(config)
        with self._lock:
            self._loading.add(name)
            self._failed.discard(name)
        try:
            cached = self._cached(name)
            with cached.lock:
                cached.service.load()
        except Exception:
            logger.exception("could not load the search models of %s", name)
            with self._lock:
                self._failed.add(name)
        else:
            logger.info("search models of %s are loaded", name)
        finally:
            with self._lock:
                self._loading.discard(name)

    def warm_in_background(self, config: str | None = None) -> threading.Thread:
        """Start `warm` in a daemon thread, so the server answers while models load.

        `state` reports `loading` from the moment this returns.

        Returns:
            The started thread (tests join it).
        """
        name = self.registry.resolve_name(config)
        with self._lock:
            self._loading.add(name)
        thread = threading.Thread(target=self.warm, args=(name,), name="warm-up", daemon=True)
        thread.start()
        return thread

    def search(
        self,
        query: str,
        config: str | None,
        systems: list[str] | None,
        k: int | None,
        category: Category | None = None,
    ) -> SearchResponse:
        """Search the query with each system of a config.

        Args:
            query: the question.
            config: a config name; None means the served one.
            systems: system names; None means the config's end-user system.
            k: passages per system; None means the API's default.
            category: the question's benchmark category; a cross-lingual one searches
                only the passages in the answer's language (decision 020).

        Raises:
            NotFoundError: unknown config.
            ConflictError: the config is not ingested.
            ValueError: unknown or unavailable systems, k above the config's top_k, or
                no passages in the answer's language.
        """
        lang = target_language(category) if category else None
        name = self.registry.resolve_name(config)
        cached = self._cached(name)
        service = cached.service
        top_k = service.cfg.retrieval.top_k
        wanted_k = self.default_k if k is None else k
        if wanted_k > top_k:
            raise ValueError(f"k must be at most retrieval.top_k ({top_k}) of {name!r}")
        chosen = systems if systems else [service.user_system()]
        with cached.lock:  # retrievers are built lazily and are not thread-safe
            rows = service.search(query, chosen, wanted_k, lang)
        results = {
            system: [_hit(r, service.titles) for r in found] for system, found in rows.items()
        }
        return SearchResponse(
            config=name, query=query, k=wanted_k, searched_lang=lang, results=results
        )

    def ask(
        self,
        query: str,
        config: str | None,
        system: str | None,
        category: Category | None = None,
    ) -> AskResponse:
        """Answer a question from one system's passages with the config's language model.

        Args:
            query: the question.
            config: a config name; None means the served one.
            system: a system name; None means the config's end-user system.
            category: the question's benchmark category, as in `search`.

        Raises:
            NotFoundError: unknown config.
            ConflictError: the config is not ingested or has no `generation` section.
            ValueError: unknown or unavailable system, a blank question, or no passages
                in the answer's language.
            GenerationError: the reply is not cached and the model cannot be called.
        """
        lang = target_language(category) if category else None
        name = self.registry.resolve_name(config)
        cached = self._cached(name)
        service = cached.service
        if service.cfg.generation is None:
            raise ConflictError(f"config {name!r} has no `generation` section")
        if not query.strip():
            raise ValueError("the question is blank")
        chosen = system or service.user_system()
        with cached.lock:
            answer, rows = service.answer(query, chosen, lang)
        assert answer is not None  # generation is configured and the query is not blank
        return AskResponse(
            config=name,
            query=query,
            system=chosen,
            searched_lang=lang,
            answer=answer,
            passages=[_hit(r, service.titles) for r in rows],
        )


def _read_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else None


class RunStore:
    """Reads run folders exactly as the runner wrote them; never writes."""

    def __init__(self, results_dir: Path) -> None:
        """Args: results_dir: the folder holding every run."""
        self.results_dir = results_dir

    def _dir(self, run_id: str) -> Path:
        if run_id not in list_runs(self.results_dir):
            raise NotFoundError(f"no run {run_id!r}")
        return self.results_dir / run_id

    def list_all(self) -> list[RunSummary]:
        """Return every finished run (one with a summary), newest first."""
        summaries = []
        for run_id in list_runs(self.results_dir):
            run_dir = self.results_dir / run_id
            run = _read_json(run_dir / "run.json") or {}
            metrics = _read_json(run_dir / "metrics.json") or {}
            git = run.get("git") or {}
            systems = metrics.get("systems") or {}
            headline = metrics.get("headline_metric")
            summaries.append(
                RunSummary(
                    run_id=run_id,
                    started_at=run.get("started_at"),
                    command=run.get("command"),
                    commit=git.get("commit"),
                    dirty=git.get("dirty"),
                    n_questions=metrics.get("n_questions"),
                    headline_metric=headline,
                    headline_scores={
                        name: (scores.get("overall") or {}).get(headline)
                        for name, scores in systems.items()
                    },
                    baseline=metrics.get("baseline"),
                    systems=list(systems),
                )
            )
        return summaries

    def get(self, run_id: str) -> RunDetail:
        """Return a run's files as written.

        Raises:
            NotFoundError: unknown run.
        """
        run_dir = self._dir(run_id)
        config = run_dir / "config.yaml"
        return RunDetail(
            run_id=run_id,
            run=_read_json(run_dir / "run.json") or {},
            metrics=_read_json(run_dir / "metrics.json"),
            summary_md=(run_dir / "summary.md").read_text(encoding="utf-8"),
            config_yaml=config.read_text(encoding="utf-8") if config.is_file() else None,
            files=sorted(p.name for p in run_dir.iterdir() if p.is_file()),
        )

    def queries(
        self, run_id: str, system: str | None = None, category: str | None = None
    ) -> QueryRows:
        """Return per_query.csv rows with their values as written, optionally filtered.

        Raises:
            NotFoundError: unknown run.
        """
        self._dir(run_id)
        _, header, rows = load_run(self.results_dir, run_id)
        records = [dict(zip(header, row, strict=True)) for row in rows]
        if system is not None:
            records = [r for r in records if r.get("system") == system]
        if category is not None:
            records = [r for r in records if r.get("category") == category]
        return QueryRows(run_id=run_id, columns=header, rows=records)

    def failures(self, run_id: str) -> FailureReport:
        """Return a run's failure report as written.

        Raises:
            NotFoundError: unknown run, or a run made before failure reports existed.
        """
        path = self._dir(run_id) / "failures.md"
        if not path.is_file():
            raise NotFoundError(f"run {run_id!r} has no failure report")
        metrics = _read_json(path.parent / "metrics.json") or {}
        records = path.parent / "failures.jsonl"
        return FailureReport(
            run_id=run_id,
            counts=metrics.get("failures"),
            failures_md=path.read_text(encoding="utf-8"),
            failures=[
                json.loads(line)
                for line in records.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            if records.is_file()
            else None,
        )

    def compare(self, a: str, system_a: str, b: str, system_b: str, metric: str) -> RunComparison:
        """Compare system_a of run a with system_b of run b (b minus a), paired by question.

        Intervals use run a's seed, resamples and confidence.

        Raises:
            NotFoundError: unknown run.
            ConflictError: run a has no seed or bootstrap settings.
            ValueError: unknown system or metric.
        """
        self._dir(a)
        self._dir(b)
        run = _read_json(self.results_dir / a / "run.json") or {}
        metrics = _read_json(self.results_dir / a / "metrics.json") or {}
        seed, samples = run.get("seed"), metrics.get("bootstrap_samples")
        confidence = metrics.get("confidence")
        if not isinstance(seed, int) or not isinstance(samples, int) or confidence is None:
            raise ConflictError(f"run {a!r} has no seed or bootstrap settings to compare with")
        values = []
        for run_id, system in ((a, system_a), (b, system_b)):
            _, header, rows = load_run(self.results_dir, run_id)
            records = [dict(zip(header, row, strict=True)) for row in rows]
            values.append(metric_values(records, system, metric))
        result = compare(values[0], values[1], samples, float(confidence), seed)
        return RunComparison.model_validate(
            {
                "a": a, "system_a": system_a, "b": b, "system_b": system_b, "metric": metric,
                "seed": seed, "samples": samples, "confidence": confidence, **result.to_dict(),
            }
        )  # fmt: skip


def ingest_missing(cfg: Config) -> None:
    """Write the passages a run needs and that do not exist yet.

    That is the config's chunking and, when labels are mapped from another chunking,
    that one too. Only passages files are written: the committed ingestion report is
    left as it is.
    """
    needed = [cfg, cfg.model_copy(update={"chunking": labels_chunking(cfg)})]
    for one in needed:
        if not passages_path(one).is_file():
            logger.info("ingesting %s", one.chunking.tag())
            ingest_all(one)


class EvaluationJobs:
    """Evaluations started from the API, run in the background one at a time."""

    def __init__(
        self,
        registry: ConfigRegistry,
        runner: Runner = evaluate,
        ingester: Ingester = ingest_missing,
    ) -> None:
        """Args: registry: the configs requests may name. runner: runs one evaluation.
        ingester: writes missing passages before the run.
        """
        self.registry = registry
        self.root = find_project_root(registry.served)
        self.runner = runner
        self.ingester = ingester
        self._jobs: dict[str, EvaluationJob] = {}
        self._threads: dict[str, threading.Thread] = {}
        self._lock = threading.Lock()

    def start(self, config: str | None, name: str) -> EvaluationJob:
        """Start evaluating a config in the background.

        Args:
            config: a config name; None means the served one.
            name: the short run name.

        Raises:
            NotFoundError: unknown config.
            ValueError: invalid config or run name.
            ConflictError: an evaluation is already running.
        """
        if not NAME.match(name):
            raise ValueError(f"run name must match {NAME_PATTERN}")
        config_name = self.registry.resolve_name(config)
        path = self.registry.path(config)
        cfg = load_config(path)
        with self._lock:
            running = [j.job_id for j in self._jobs.values() if j.status == "running"]
            if running:
                raise ConflictError(f"evaluation {running[0]} is still running; one at a time")
            job = EvaluationJob(
                job_id=f"job-{len(self._jobs) + 1:04d}",
                config=config_name,
                name=name,
                status="running",
                started_at=now_iso(),
            )
            self._jobs[job.job_id] = job
            thread = threading.Thread(
                target=self._run, args=(job.job_id, cfg, path, name), daemon=True
            )
            self._threads[job.job_id] = thread
        thread.start()
        return job

    def _run(self, job_id: str, cfg: Config, path: Path, name: str) -> None:
        update: dict[str, Any]
        try:
            if not _ingested(cfg):
                self._set(job_id, {"stage": "ingesting"})
                self.ingester(cfg)
                self._set(job_id, {"stage": "evaluating"})
            run_dir = self.runner(cfg, path, name)
            update = {"status": "succeeded", "run_id": run_dir.name}
        except Exception as exc:  # any failure is reported on the job, never lost
            logger.exception("evaluation %s failed", job_id)
            message = failed_run_message(exc, self.get(job_id).stage, self.root)
            update = {"status": "failed", "error": message}
        self._set(job_id, {**update, "stage": "finished", "finished_at": now_iso()})

    def _set(self, job_id: str, update: dict[str, Any]) -> None:
        with self._lock:
            self._jobs[job_id] = self._jobs[job_id].model_copy(update=update)

    def list_all(self) -> list[EvaluationJob]:
        """Return every job, newest first."""
        with self._lock:
            return sorted(self._jobs.values(), key=lambda j: j.job_id, reverse=True)

    def get(self, job_id: str) -> EvaluationJob:
        """Return one job.

        Raises:
            NotFoundError: unknown job.
        """
        with self._lock:
            if job_id not in self._jobs:
                raise NotFoundError(f"no evaluation job {job_id!r}")
            return self._jobs[job_id]

    def wait(self, job_id: str, timeout: float | None = None) -> EvaluationJob:
        """Block until a job finishes (or the timeout passes) and return it."""
        thread = self._threads.get(job_id)
        if thread is not None:
            thread.join(timeout)
        return self.get(job_id)


def _ingested(cfg: Config) -> bool:
    labels = cfg.model_copy(update={"chunking": labels_chunking(cfg)})
    return passages_path(cfg).is_file() and passages_path(labels).is_file()


_questions_lock = threading.Lock()  # appends to one questions file never interleave


def read_questions(path: Path, passage_ids: set[str]) -> Questions:
    """Return a questions file with every problem the validator finds in it."""
    if not path.is_file():
        return Questions(
            questions=[], problems=[], category_counts=category_counts(path), next_qid="q001"
        )
    questions, problems = load_questions(path)
    problems += check_questions(questions, passage_ids)
    return Questions(
        questions=questions,
        problems=problems,
        category_counts=category_counts(path),
        next_qid=suggest_qid(path),
    )


def add_question(path: Path, passage_ids: set[str], body: QuestionCreate) -> Question:
    """Append a question a person wrote, through the app's validator.

    Raises:
        QuestionProblemsError: the question or the file is invalid; nothing is written.
    """
    with _questions_lock:
        qid = (body.qid or suggest_qid(path)).strip()
        problems = save_question(
            path, passage_ids, qid, body.question, body.category, body.relevant, body.notes
        )
        if problems:
            raise QuestionProblemsError(problems)
        questions, _ = load_questions(path)
    return next(q for q in questions if q.qid == qid)


def _page(view: datasets.PageView) -> Page:
    return Page(
        number=view.number,
        text=view.text,
        display_text=display_text(view.text, view.flags),
        flags=list(view.flags),
        stats=view.stats,
    )


def _stored_passage(passage: Passage) -> StoredPassageOut:
    return StoredPassageOut(
        **passage.model_dump(), display_text=display_text(passage.text, passage.flags)
    )


class DatasetService:
    """Collections, uploads, ingestion, inspection and questions.

    Collections live in the served config's `paths.collections_dir`; another config
    named in a request only provides extraction, cleaning and chunking settings.
    """

    def __init__(self, registry: ConfigRegistry, served: Config) -> None:
        """Args: registry: configs requests may name. served: the served config."""
        self.registry = registry
        self.served = served

    def _cfg(self, config: str | None) -> Config:
        cfg = self.registry.load(config)
        paths = cfg.paths.model_copy(update={"collections_dir": self.served.paths.collections_dir})
        return cfg.model_copy(update={"paths": paths})

    def _call[T](self, action: Callable[[], T]) -> T:
        try:
            return action()
        except FileExistsError as exc:
            raise ConflictError(str(exc)) from None
        except FileNotFoundError as exc:
            raise NotFoundError(str(exc)) from None

    def list_all(self) -> list[Collection]:
        """Return every collection."""
        return datasets.list_collections(self.served)

    def create(self, collection_id: str, title: str, description: str) -> Collection:
        """Create an empty collection (409 when it exists)."""
        return self._call(
            lambda: datasets.create_collection(
                self.served, collection_id, title, description, datetime.now().astimezone()
            )
        )

    def get(self, collection_id: str, config: str | None = None) -> CollectionDetail:
        """Describe a collection: documents, ingestion state, last report."""
        cfg = self._cfg(config)

        def detail() -> CollectionDetail:
            collection = datasets.load_collection(cfg, collection_id)
            local = datasets.collection_config(cfg, collection_id)
            return CollectionDetail(
                collection=collection,
                documents=datasets.collection_documents(cfg, collection_id),
                chunking=cfg.chunking.tag(),
                ingested=passages_path(local).is_file(),
                outdated=datasets.is_outdated(cfg, collection_id),
                report_md=datasets.report_text(cfg, collection_id),
            )

        return self._call(detail)

    def upload(self, collection_id: str, upload: DocumentUpload, stream: BinaryIO) -> Document:
        """Store an uploaded PDF, reading at most one byte more than the size limit."""
        limit = int(self.served.download.max_size_mb * 1024 * 1024)
        data = stream.read(limit + 1)
        return self._call(lambda: datasets.add_document(self.served, collection_id, upload, data))

    def ingest(self, collection_id: str, config: str | None) -> IngestResult:
        """Ingest a collection with a config's settings."""
        cfg = self._cfg(config)
        passages, reports, report = self._call(
            lambda: datasets.ingest_collection(cfg, collection_id)
        )
        return IngestResult(
            collection_id=collection_id,
            config=self.registry.resolve_name(config),
            chunking=cfg.chunking.tag(),
            passages=len(passages),
            documents=[
                IngestedDocument(
                    doc_id=r.doc.doc_id,
                    pages=r.pages,
                    passages=r.passages,
                    words=r.words,
                    flag_counts=dict(r.flag_counts),
                    langs=dict(r.langs),
                )
                for r in reports
            ],
            report_md=report,
        )

    def pages(self, collection_id: str, doc_id: str, config: str | None) -> Pages:
        """Return a document's pages as extracted, with their quality flags."""
        cfg = self._cfg(config)
        views = self._call(lambda: datasets.inspect_pages(cfg, collection_id, doc_id))
        return Pages(
            collection_id=collection_id,
            doc_id=doc_id,
            pages=[_page(v) for v in views],
        )

    def passages(
        self,
        collection_id: str,
        config: str | None,
        doc_id: str | None = None,
        offset: int = 0,
        limit: int | None = None,
    ) -> Passages:
        """Return a collection's chunks for a config's chunking (409 before ingestion)."""
        cfg = self._cfg(config)
        self._call(lambda: datasets.load_collection(cfg, collection_id))  # 404 when unknown
        try:
            found = datasets.collection_passages(cfg, collection_id)
        except FileNotFoundError as exc:
            raise ConflictError(str(exc)) from None
        if doc_id is not None:
            found = [p for p in found if p.doc_id == doc_id]
        end = None if limit is None else offset + limit
        return Passages(
            collection_id=collection_id,
            chunking=cfg.chunking.tag(),
            total=len(found),
            passages=[_stored_passage(p) for p in found[offset:end]],
        )

    def _question_target(self, collection_id: str, config: str | None) -> tuple[Path, set[str]]:
        cfg = self._cfg(config)
        page = self.passages(collection_id, config)
        path = datasets.collection_config(cfg, collection_id).paths.qrels_path
        return path, {p.passage_id for p in page.passages}

    def questions(self, collection_id: str, config: str | None) -> Questions:
        """Read a collection's questions, checked against its passages."""
        return read_questions(*self._question_target(collection_id, config))

    def add_question(
        self, collection_id: str, config: str | None, body: QuestionCreate
    ) -> Question:
        """Save a question a person wrote for a collection, through the validator."""
        path, ids = self._question_target(collection_id, config)
        return add_question(path, ids, body)


def _config_passages(cfg: Config, config: str) -> list[Passage]:
    path = passages_path(cfg)
    if not path.is_file():
        raise ConflictError(f"config {config!r} is not ingested; run `arag ingest` first")
    return read_passages(path)


def config_question_target(registry: ConfigRegistry, config: str) -> tuple[Path, set[str]]:
    """Return a config's questions file and the ids of its passages.

    Raises:
        NotFoundError: unknown config.
        ConflictError: the config is not ingested.
    """
    cfg = registry.load(config)
    return cfg.paths.qrels_path, {p.passage_id for p in _config_passages(cfg, config)}


def config_documents(registry: ConfigRegistry, config: str) -> list[Document]:
    """Return the documents a config evaluates on, in file order.

    Raises:
        NotFoundError: unknown config.
    """
    path = registry.load(config).paths.documents_csv
    return load_documents(path) if path.is_file() else []


def _config_document(registry: ConfigRegistry, config: str, doc_id: str) -> tuple[Config, Document]:
    for doc in config_documents(registry, config):
        if doc.doc_id == doc_id:
            return registry.load(config), doc
    raise NotFoundError(f"no document {doc_id!r} in config {config!r}")


def _pinned_pdf(cfg: Config, doc: Document) -> Path:
    pdf = cfg.paths.raw_dir / doc.file
    if not pdf.is_file():
        raise ConflictError(f"{doc.file} is not downloaded; run `arag download` first")
    if file_sha256(pdf) != doc.sha256:
        raise ConflictError(f"{doc.file} differs from the sha256 pinned in the documents CSV")
    return pdf


def config_pdf(registry: ConfigRegistry, config: str, doc_id: str) -> Path:
    """Return the PDF of a config's document, checked against its pinned SHA-256.

    Raises:
        NotFoundError: unknown config or document.
        ConflictError: the PDF is not downloaded, or is not the pinned one.
    """
    return _pinned_pdf(*_config_document(registry, config, doc_id))


def config_pages(registry: ConfigRegistry, config: str, doc_id: str) -> ConfigPages:
    """Return the pages of a config's document as extracted, with their quality flags.

    Raises:
        NotFoundError: unknown config or document.
        ConflictError: the PDF is not downloaded, or is not the pinned one.
    """
    cfg, doc = _config_document(registry, config, doc_id)
    _pinned_pdf(cfg, doc)
    return ConfigPages(
        config=config, doc_id=doc_id, pages=[_page(v) for v in datasets.page_views(cfg, doc)]
    )


def config_passages(registry: ConfigRegistry, config: str, doc_id: str) -> ConfigPassages:
    """Return the passages a config made of one document.

    Raises:
        NotFoundError: unknown config or document.
        ConflictError: the config is not ingested.
    """
    cfg, _ = _config_document(registry, config, doc_id)
    found = [p for p in _config_passages(cfg, config) if p.doc_id == doc_id]
    return ConfigPassages(
        config=config,
        doc_id=doc_id,
        chunking=cfg.chunking.tag(),
        total=len(found),
        passages=[_stored_passage(p) for p in found],
    )


@dataclass
class ApiState:
    """Everything the routes use, built once from the served config."""

    registry: ConfigRegistry
    served: Config
    search: SearchPool
    runs: RunStore
    jobs: EvaluationJobs
    datasets: DatasetService


def build_state(
    config_path: Path,
    encoder: Encoder | None = None,
    scorer: Scorer | None = None,
    runner: Runner = evaluate,
    generator: Generator | None = None,
) -> ApiState:
    """Load the served config and build the API's services.

    Args:
        config_path: the config the API is started with; it needs an `api` section.
        encoder: embedding model override (tests pass a fake).
        scorer: cross-encoder override (tests pass a fake).
        runner: evaluation function (tests pass one with fakes).
        generator: language model override for `/ask` (tests pass a fake).

    Raises:
        ValueError: when the config is invalid or has no `api` section.
    """
    registry = ConfigRegistry(config_path)
    served = registry.load(None)
    if served.api is None:
        raise ValueError(f"{config_path} has no `api` section")
    return ApiState(
        registry=registry,
        served=served,
        search=SearchPool(registry, served.api.search_results, encoder, scorer, generator),
        runs=RunStore(served.paths.results_dir),
        jobs=EvaluationJobs(registry, runner),
        datasets=DatasetService(registry, served),
    )
