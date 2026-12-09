"""FastAPI routes over `arag.api.service` (needs the optional `api` extra).

Routes are registered with `add_api_route` rather than decorators, so the module
type-checks under strict mypy whether or not FastAPI is installed. Each route only
translates HTTP to a service call; behaviour lives in the service layer.
"""

from collections.abc import Callable
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from arag.api.schemas import (
    ConfigDetail,
    ConfigDraft,
    ConfigInfo,
    EvaluationJob,
    EvaluationRequest,
    FailureReport,
    Health,
    QueryRows,
    RunDetail,
    RunSummary,
    SavedConfig,
    SearchRequest,
    SearchResponse,
)
from arag.api.service import (
    ApiState,
    ConflictError,
    NotFoundError,
    Runner,
    build_state,
    describe_configs,
    package_version,
)
from arag.eval.runner import evaluate
from arag.retrievers.dense import Encoder
from arag.retrievers.rerank import Scorer

DESCRIPTION = (
    "Search, runs and evaluations of the Arabic RAG benchmark. Requests name configs, "
    "runs and jobs; only configs next to the served one can be used. No route writes "
    "questions or relevance labels."
)
ERRORS = {NotFoundError: 404, ConflictError: 409, ValueError: 422}


def _error_handler(status: int) -> Callable[[Request, Exception], JSONResponse]:
    def handle(request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(status_code=status, content={"detail": str(exc)})

    return handle


def add_routes(app: FastAPI, state: ApiState) -> None:
    """Register every route on `app`, served from `state`."""

    def health() -> Health:
        return Health(status="ok", version=package_version(), config=state.registry.served_name)

    def configs() -> list[ConfigInfo]:
        return describe_configs(state.registry)

    def config_detail(name: str) -> ConfigDetail:
        return state.registry.detail(name)

    def save_config(body: ConfigDraft) -> SavedConfig:
        return state.registry.save(body)

    def search(body: SearchRequest) -> SearchResponse:
        return state.search.search(body.query, body.config, body.systems, body.k)

    def runs() -> list[RunSummary]:
        return state.runs.list_all()

    def run(run_id: str) -> RunDetail:
        return state.runs.get(run_id)

    def run_queries(
        run_id: str, system: str | None = None, category: str | None = None
    ) -> QueryRows:
        return state.runs.queries(run_id, system, category)

    def run_failures(run_id: str) -> FailureReport:
        return state.runs.failures(run_id)

    def start_evaluation(body: EvaluationRequest) -> EvaluationJob:
        return state.jobs.start(body.config, body.name)

    def evaluations() -> list[EvaluationJob]:
        return state.jobs.list_all()

    def evaluation(job_id: str) -> EvaluationJob:
        return state.jobs.get(job_id)

    routes: list[tuple[str, Callable[..., Any], str, str, str]] = [
        ("/health", health, "GET", "meta", "Liveness and version"),
        ("/configs", configs, "GET", "configs", "Configs next to the served one"),
        ("/configs/{name}", config_detail, "GET", "configs", "What the lab may change"),
        ("/configs", save_config, "POST", "configs", "Save a new config from a base"),
        ("/search", search, "POST", "search", "Passages per system for a question"),
        ("/runs", runs, "GET", "runs", "Finished runs, newest first"),
        ("/runs/{run_id}", run, "GET", "runs", "A run's files as written"),
        ("/runs/{run_id}/queries", run_queries, "GET", "runs", "Per-query rows"),
        ("/runs/{run_id}/failures", run_failures, "GET", "runs", "Failure report"),
        ("/evaluations", start_evaluation, "POST", "evaluations", "Start an evaluation"),
        ("/evaluations", evaluations, "GET", "evaluations", "Evaluation jobs"),
        ("/evaluations/{job_id}", evaluation, "GET", "evaluations", "One evaluation job"),
    ]
    for path, endpoint, method, tag, summary in routes:
        status = 202 if endpoint is start_evaluation else 201 if endpoint is save_config else 200
        app.add_api_route(
            path, endpoint, methods=[method], tags=[tag], summary=summary, status_code=status
        )


def create_app(
    config_path: Path,
    encoder: Encoder | None = None,
    scorer: Scorer | None = None,
    runner: Runner = evaluate,
) -> FastAPI:
    """Build the API for a config that has an `api` section.

    Args:
        config_path: the served config.
        encoder: embedding model override (tests pass a fake).
        scorer: cross-encoder override (tests pass a fake).
        runner: evaluation function (tests pass one with fakes).

    Raises:
        ValueError: when the config is invalid or has no `api` section.
    """
    state = build_state(config_path, encoder, scorer, runner)
    api = state.served.api
    assert api is not None  # checked by build_state
    app = FastAPI(
        title="Arabic RAG Benchmark API", version=package_version(), description=DESCRIPTION
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=api.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )
    for error, status in ERRORS.items():
        app.add_exception_handler(error, _error_handler(status))
    add_routes(app, state)
    return app
