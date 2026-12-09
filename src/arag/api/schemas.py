"""Request and response models of the HTTP API (they make its OpenAPI schema).

Requests name configs, runs and jobs by name or id, never by file path.
"""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from arag.config import ChunkingConfig, RetrieverName, SystemConfig

NAME_PATTERN = r"^[A-Za-z0-9_-]{1,64}$"


class Request(BaseModel):
    """Base for request bodies: unknown fields are errors."""

    model_config = ConfigDict(extra="forbid")


class Health(BaseModel):
    status: Literal["ok"]
    version: str
    config: str = Field(description="Name of the config the API was started with.")


class SystemInfo(BaseModel):
    name: str
    retriever: RetrieverName
    dense_model: str | None
    available: bool = Field(description="False when it needs a model library not installed.")


class ConfigInfo(BaseModel):
    name: str = Field(description="File name without .yaml; requests use this name.")
    served: bool
    valid: bool
    error: str | None = None
    ingested: bool = Field(description="Its passages file exists.")
    chunking: str | None = None
    baseline: str | None = None
    systems: list[SystemInfo] = []


class SearchRequest(Request):
    query: str = Field(min_length=1)
    config: str | None = Field(
        default=None, pattern=NAME_PATTERN, description="A config name; default: the served one."
    )
    systems: list[str] | None = Field(
        default=None, description="System names; default: the config's end-user system."
    )
    k: int | None = Field(default=None, gt=0, description="Passages per system.")


class PassageOut(BaseModel):
    passage_id: str
    doc_id: str
    title: str | None
    lang: Literal["ar", "en", "mixed"]
    page_start: int
    page_end: int
    text: str
    flags: list[str] = Field(description="Extraction problems of the passage's pages.")


class Hit(BaseModel):
    rank: int
    score: float
    passage: PassageOut


class SearchResponse(BaseModel):
    config: str
    query: str
    k: int
    results: dict[str, list[Hit]] = Field(description="Passages per system, best first.")


class RunSummary(BaseModel):
    run_id: str
    started_at: str | None
    command: str | None
    commit: str | None
    dirty: bool | None
    n_questions: int | None
    headline_metric: str | None
    baseline: str | None
    systems: list[str]


class RunDetail(BaseModel):
    run_id: str
    run: dict[str, Any] = Field(description="run.json as written.")
    metrics: dict[str, Any] | None = Field(description="metrics.json as written.")
    summary_md: str
    config_yaml: str | None = Field(description="The config the run used, as written.")
    files: list[str]


class QueryRows(BaseModel):
    run_id: str
    columns: list[str]
    rows: list[dict[str, str]] = Field(description="per_query.csv rows, values as written.")


class FailureReport(BaseModel):
    run_id: str
    counts: dict[str, Any] | None = Field(description="The failures section of metrics.json.")
    failures_md: str


class EvaluationRequest(Request):
    config: str | None = Field(
        default=None, pattern=NAME_PATTERN, description="A config name; default: the served one."
    )
    name: str = Field(pattern=NAME_PATTERN, description="Short run name used in the run id.")


class DenseModelInfo(BaseModel):
    key: str = Field(description="`default` (retrieval.dense) or a retrieval.dense_variants key.")
    model: str
    revision: str


class RerankInfo(BaseModel):
    model: str
    revision: str
    first_stage: Literal["bm25", "dense", "hybrid"]
    candidates: int


class LabelsInfo(BaseModel):
    chunking: str = Field(description="Tag of the chunking the question labels refer to.")
    settings: ChunkingConfig
    min_overlap: float | None = Field(
        description="Word overlap used to map labels to another chunking; None: not mapped."
    )


class ConfigDetail(BaseModel):
    """What the Experiment Lab can change in a config, and the config as written."""

    name: str
    yaml: str
    chunking: ChunkingConfig
    labels: LabelsInfo
    systems: list[SystemConfig]
    baseline: str
    dense_models: list[DenseModelInfo]
    rerank: RerankInfo | None
    top_k: int
    ks: list[int]
    headline_metric: str


class ConfigDraft(Request):
    """A new config: a copy of `base` with the lab's choices. Paths, questions and
    labels always come from the base config.
    """

    name: str = Field(pattern=NAME_PATTERN, description="New config name; never overwrites.")
    base: str | None = Field(
        default=None, pattern=NAME_PATTERN, description="Config to copy; default: the served one."
    )
    description: str = Field(default="", max_length=500, description="Written as a comment.")
    chunking: ChunkingConfig | None = Field(default=None, description="None: keep the base's.")
    systems: list[SystemConfig] | None = Field(default=None, description="None: keep the base's.")
    baseline: str | None = Field(default=None, description="None: keep the base's.")
    rerank_first_stage: Literal["bm25", "dense", "hybrid"] | None = None
    rerank_candidates: int | None = Field(default=None, gt=0)
    labels_min_overlap: float | None = Field(
        default=None,
        gt=0.0,
        le=1.0,
        description="Required when the chunking differs from the labels' chunking "
        "(decision 009); chosen by the person, never defaulted.",
    )


class SavedConfig(BaseModel):
    name: str
    base: str
    info: ConfigInfo


JobStatus = Literal["running", "succeeded", "failed"]
JobStage = Literal["ingesting", "evaluating", "finished"]


class EvaluationJob(BaseModel):
    model_config = ConfigDict(frozen=True)

    job_id: str
    config: str
    name: str
    status: JobStatus
    stage: JobStage = Field(
        default="evaluating", description="ingesting passages first, then evaluating."
    )
    started_at: str
    finished_at: str | None = None
    run_id: str | None = None
    error: str | None = None
