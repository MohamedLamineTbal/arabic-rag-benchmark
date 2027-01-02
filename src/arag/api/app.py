"""FastAPI routes over `arag.api.service` (needs the optional `api` extra).

Routes are registered with `add_api_route` rather than decorators, so the module
type-checks under strict mypy whether or not FastAPI is installed. Each route only
translates HTTP to a service call; behaviour lives in the service layer.
"""

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any

from fastapi import FastAPI, Form, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from arag.api.messages import hide_local_paths
from arag.api.schemas import (
    AskRequest,
    AskResponse,
    CollectionCreate,
    CollectionDetail,
    ConfigDetail,
    ConfigDraft,
    ConfigInfo,
    ConfigPages,
    ConfigPassages,
    DocumentUploadForm,
    EvaluationJob,
    EvaluationRequest,
    FailureReport,
    Health,
    IngestRequest,
    IngestResult,
    Pages,
    Passages,
    QueryRows,
    QuestionCreate,
    Questions,
    RunComparison,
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
    QuestionProblemsError,
    Runner,
    add_question,
    build_state,
    config_documents,
    config_pages,
    config_passages,
    config_pdf,
    config_question_target,
    describe_configs,
    package_version,
    read_questions,
)
from arag.datasets import Collection
from arag.documents import Document
from arag.eval.qrels import Question
from arag.eval.runner import evaluate
from arag.generate.llm import GenerationError, Generator
from arag.retrievers.dense import Encoder
from arag.retrievers.rerank import Scorer

DESCRIPTION = (
    "Search, runs, evaluations and document collections of the Arabic RAG benchmark. "
    "Requests name configs, runs, jobs and collections, never file paths; only configs "
    "next to the served one can be used. Uploads go to collections, never to data/raw. "
    "Questions are only saved as a person submits them, through the same validator as "
    "the app; the API never generates questions or labels."
)
ERRORS: dict[type[Exception], int] = {
    NotFoundError: 404,
    ConflictError: 409,
    ValueError: 422,
    GenerationError: 503,  # no cached reply and the model cannot be called
}  # subclasses included


def _error_handler(status: int, root: Path) -> Callable[[Request, Exception], JSONResponse]:
    def handle(request: Request, exc: Exception) -> JSONResponse:
        detail = exc.problems if isinstance(exc, QuestionProblemsError) else str(exc)
        if isinstance(detail, str):
            detail = hide_local_paths(detail, root)
        return JSONResponse(status_code=status, content={"detail": detail})

    return handle


def add_routes(app: FastAPI, state: ApiState) -> None:
    """Register every route on `app`, served from `state`."""

    def health() -> Health:
        return Health(
            status="ok",
            version=package_version(),
            config=state.registry.served_name,
            search=state.search.state(),
        )

    def configs() -> list[ConfigInfo]:
        return describe_configs(state.registry)

    def config_detail(name: str) -> ConfigDetail:
        return state.registry.detail(name)

    def save_config(body: ConfigDraft) -> SavedConfig:
        return state.registry.save(body)

    def search(body: SearchRequest) -> SearchResponse:
        return state.search.search(body.query, body.config, body.systems, body.k, body.category)

    def ask(body: AskRequest) -> AskResponse:
        return state.search.ask(body.query, body.config, body.system, body.category)

    def runs() -> list[RunSummary]:
        return state.runs.list_all()

    def run(run_id: str) -> RunDetail:
        return state.runs.get(run_id)

    def run_queries(
        run_id: str, system: str | None = None, category: str | None = None
    ) -> QueryRows:
        return state.runs.queries(run_id, system, category)

    def compare_runs(a: str, system_a: str, b: str, system_b: str, metric: str) -> RunComparison:
        return state.runs.compare(a, system_a, b, system_b, metric)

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
        ("/ask", ask, "POST", "search", "Cited answer or abstention for a question"),
        ("/runs", runs, "GET", "runs", "Finished runs, newest first"),
        ("/runs/{run_id}", run, "GET", "runs", "A run's files as written"),
        ("/runs/{run_id}/queries", run_queries, "GET", "runs", "Per-query rows"),
        ("/runs/{run_id}/failures", run_failures, "GET", "runs", "Failure report"),
        ("/compare", compare_runs, "GET", "runs", "Paired difference of two systems"),
        ("/evaluations", start_evaluation, "POST", "evaluations", "Start an evaluation"),
        ("/evaluations", evaluations, "GET", "evaluations", "Evaluation jobs"),
        ("/evaluations/{job_id}", evaluation, "GET", "evaluations", "One evaluation job"),
    ]
    for path, endpoint, method, tag, summary in routes:
        status = 202 if endpoint is start_evaluation else 201 if endpoint is save_config else 200
        app.add_api_route(
            path, endpoint, methods=[method], tags=[tag], summary=summary, status_code=status
        )


def add_dataset_routes(app: FastAPI, state: ApiState) -> None:
    """Register the document, collection and question routes on `app` (decision 017)."""
    data = state.datasets

    def collections() -> list[Collection]:
        return data.list_all()

    def create_collection(body: CollectionCreate) -> Collection:
        return data.create(body.collection_id, body.title, body.description)

    def collection(collection_id: str, config: str | None = None) -> CollectionDetail:
        return data.get(collection_id, config)

    def upload(
        collection_id: str, file: UploadFile, meta: Annotated[DocumentUploadForm, Form()]
    ) -> Document:
        return data.upload(collection_id, meta, file.file)

    def ingest(collection_id: str, body: IngestRequest) -> IngestResult:
        return data.ingest(collection_id, body.config)

    def pages(collection_id: str, doc_id: str, config: str | None = None) -> Pages:
        return data.pages(collection_id, doc_id, config)

    def passages(
        collection_id: str,
        config: str | None = None,
        doc_id: str | None = None,
        offset: int = 0,
        limit: int | None = None,
    ) -> Passages:
        return data.passages(collection_id, config, doc_id, max(offset, 0), limit)

    def collection_questions(collection_id: str, config: str | None = None) -> Questions:
        return data.questions(collection_id, config)

    def save_collection_question(
        collection_id: str, body: QuestionCreate, config: str | None = None
    ) -> Question:
        return data.add_question(collection_id, config, body)

    def benchmark_documents(name: str) -> list[Document]:
        return config_documents(state.registry, name)

    def benchmark_pages(name: str, doc_id: str) -> ConfigPages:
        return config_pages(state.registry, name, doc_id)

    def benchmark_passages(name: str, doc_id: str) -> ConfigPassages:
        return config_passages(state.registry, name, doc_id)

    def benchmark_pdf(name: str, doc_id: str) -> FileResponse:
        pdf = config_pdf(state.registry, name, doc_id)
        return FileResponse(
            pdf, media_type="application/pdf", filename=pdf.name, content_disposition_type="inline"
        )

    def config_questions(name: str) -> Questions:
        return read_questions(*config_question_target(state.registry, name))

    def save_config_question(name: str, body: QuestionCreate) -> Question:
        return add_question(*config_question_target(state.registry, name), body)

    c = "/collections/{collection_id}"
    d = "/configs/{name}/documents"
    routes: list[tuple[str, Callable[..., Any], str, int, str]] = [
        ("/collections", collections, "GET", 200, "Document collections"),
        ("/collections", create_collection, "POST", 201, "Create an empty collection"),
        (c, collection, "GET", 200, "A collection: documents, ingestion state, report"),
        (f"{c}/documents", upload, "POST", 201, "Upload a PDF with its provenance"),
        (f"{c}/ingest", ingest, "POST", 200, "Ingest a collection with a config's settings"),
        (f"{c}/documents/{{doc_id}}/pages", pages, "GET", 200, "Pages and quality flags"),
        (f"{c}/passages", passages, "GET", 200, "Chunks of a collection"),
        (f"{c}/questions", collection_questions, "GET", 200, "A collection's questions"),
        (f"{c}/questions", save_collection_question, "POST", 201, "Save a person's question"),
        (d, benchmark_documents, "GET", 200, "The documents a config evaluates on"),
        (f"{d}/{{doc_id}}/pages", benchmark_pages, "GET", 200, "Pages and quality flags"),
        (f"{d}/{{doc_id}}/passages", benchmark_passages, "GET", 200, "Chunks of a document"),
        (f"{d}/{{doc_id}}/pdf", benchmark_pdf, "GET", 200, "The pinned PDF, read-only"),
        ("/configs/{name}/questions", config_questions, "GET", 200, "A config's questions"),
        ("/configs/{name}/questions", save_config_question, "POST", 201, "Save a question"),
    ]
    for path, endpoint, method, status, summary in routes:
        kind = "configs" if path.startswith(d) else "collections"
        tag = "questions" if "questions" in path else kind
        app.add_api_route(
            path, endpoint, methods=[method], tags=[tag], summary=summary, status_code=status
        )


def create_app(
    config_path: Path,
    encoder: Encoder | None = None,
    scorer: Scorer | None = None,
    runner: Runner = evaluate,
    generator: Generator | None = None,
) -> FastAPI:
    """Build the API for a config that has an `api` section.

    Args:
        config_path: the served config.
        encoder: embedding model override (tests pass a fake).
        scorer: cross-encoder override (tests pass a fake).
        runner: evaluation function (tests pass one with fakes).
        generator: language model override for `/ask` (tests pass a fake).

    Raises:
        ValueError: when the config is invalid or has no `api` section.
    """
    state = build_state(config_path, encoder, scorer, runner, generator)
    api = state.served.api
    assert api is not None  # checked by build_state

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if api.warm_up:  # in the background: the server answers while the models load
            state.search.warm_in_background()
        yield

    app = FastAPI(
        title="Arabic RAG Benchmark API",
        version=package_version(),
        description=DESCRIPTION,
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=api.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )
    for error, status in ERRORS.items():
        app.add_exception_handler(error, _error_handler(status, state.jobs.root))
    add_routes(app, state)
    add_dataset_routes(app, state)
    return app
