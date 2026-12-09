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
from typing import Any

import yaml

from arag.api.drafts import apply_draft, describe_detail, labels_chunking, render_yaml
from arag.api.schemas import (
    NAME_PATTERN,
    ConfigDetail,
    ConfigDraft,
    ConfigInfo,
    EvaluationJob,
    FailureReport,
    Hit,
    PassageOut,
    QueryRows,
    RunDetail,
    RunSummary,
    SavedConfig,
    SearchResponse,
    SystemInfo,
)
from arag.app.logic import SearchService, list_runs, load_run, runnable_systems
from arag.config import Config, load_config
from arag.eval.runner import evaluate
from arag.ingest.pipeline import ingest_all, passages_path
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


class SearchPool:
    """One `SearchService` per config, rebuilt when the config or its passages change."""

    def __init__(
        self,
        registry: ConfigRegistry,
        default_k: int,
        encoder: Encoder | None = None,
        scorer: Scorer | None = None,
    ) -> None:
        """Create an empty pool; services are built on first search.

        Args:
            registry: the configs requests may name.
            default_k: passages per system when a search names no k.
            encoder: embedding model override (tests pass a fake).
            scorer: cross-encoder override (tests pass a fake).
        """
        self.registry = registry
        self.default_k = default_k
        self._encoder = encoder
        self._scorer = scorer
        self._services: dict[str, _CachedService] = {}
        self._lock = threading.Lock()

    def _cached(self, name: str) -> _CachedService:
        path = self.registry.path(name)
        cfg = load_config(path)
        passages = passages_path(cfg)
        if not passages.is_file():
            raise ConflictError(f"config {name!r} is not ingested; run `arag ingest` first")
        stamp = (path.stat().st_mtime_ns, passages.stat().st_mtime_ns)
        with self._lock:
            cached = self._services.get(name)
            if cached is None or cached.stamp != stamp:
                cached = _CachedService(stamp, SearchService(cfg, self._encoder, self._scorer))
                self._services[name] = cached
            return cached

    def search(
        self, query: str, config: str | None, systems: list[str] | None, k: int | None
    ) -> SearchResponse:
        """Search the query with each system of a config.

        Args:
            query: the question.
            config: a config name; None means the served one.
            systems: system names; None means the config's end-user system.
            k: passages per system; None means the API's default.

        Raises:
            NotFoundError: unknown config.
            ConflictError: the config is not ingested.
            ValueError: unknown or unavailable systems, or k above the config's top_k.
        """
        name = self.registry.resolve_name(config)
        cached = self._cached(name)
        service = cached.service
        top_k = service.cfg.retrieval.top_k
        wanted_k = self.default_k if k is None else k
        if wanted_k > top_k:
            raise ValueError(f"k must be at most retrieval.top_k ({top_k}) of {name!r}")
        chosen = systems if systems else [service.user_system()]
        with cached.lock:  # retrievers are built lazily and are not thread-safe
            rows = service.search(query, chosen, wanted_k)
        results = {
            system: [
                Hit(
                    rank=r.rank,
                    score=r.score,
                    passage=PassageOut(
                        **r.passage.model_dump(), title=service.titles.get(r.passage.doc_id)
                    ),
                )
                for r in found
            ]
            for system, found in rows.items()
        }
        return SearchResponse(config=name, query=query, k=wanted_k, results=results)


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
            summaries.append(
                RunSummary(
                    run_id=run_id,
                    started_at=run.get("started_at"),
                    command=run.get("command"),
                    commit=git.get("commit"),
                    dirty=git.get("dirty"),
                    n_questions=metrics.get("n_questions"),
                    headline_metric=metrics.get("headline_metric"),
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
        return FailureReport(
            run_id=run_id,
            counts=metrics.get("failures"),
            failures_md=path.read_text(encoding="utf-8"),
        )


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
            update = {"status": "failed", "error": f"{type(exc).__name__}: {exc}"}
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


@dataclass
class ApiState:
    """Everything the routes use, built once from the served config."""

    registry: ConfigRegistry
    served: Config
    search: SearchPool
    runs: RunStore
    jobs: EvaluationJobs


def build_state(
    config_path: Path,
    encoder: Encoder | None = None,
    scorer: Scorer | None = None,
    runner: Runner = evaluate,
) -> ApiState:
    """Load the served config and build the API's services.

    Args:
        config_path: the config the API is started with; it needs an `api` section.
        encoder: embedding model override (tests pass a fake).
        scorer: cross-encoder override (tests pass a fake).
        runner: evaluation function (tests pass one with fakes).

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
        search=SearchPool(registry, served.api.search_results, encoder, scorer),
        runs=RunStore(served.paths.results_dir),
        jobs=EvaluationJobs(registry, runner),
    )
