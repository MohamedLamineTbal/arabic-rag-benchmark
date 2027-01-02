"""Request and response models of the HTTP API (they make its OpenAPI schema).

Requests name configs, runs, jobs and collections by name or id, never by file path.
"""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from arag.config import ChunkingConfig, RetrieverName, SystemConfig
from arag.datasets import Collection, DocumentUpload
from arag.documents import Document
from arag.eval.bootstrap import Interval
from arag.eval.qrels import Category, Question
from arag.generate.answer import Answer
from arag.passages import Passage

NAME_PATTERN = r"^[A-Za-z0-9_-]{1,64}$"
CATEGORY_HELP = (
    "The benchmark category of the question. `ar_to_en` and `en_to_ar` search only the "
    "passages in the answer's language, as the benchmark does; default: search all."
)
SEARCHED_LANG_HELP = "The only passage language searched (`ar` or `en`); null when all were."

SearchState = Literal["idle", "loading", "ready", "failed"]


class Request(BaseModel):
    """Base for request bodies: unknown fields are errors."""

    model_config = ConfigDict(extra="forbid")


class Health(BaseModel):
    status: Literal["ok"]
    version: str
    config: str = Field(description="Name of the config the API was started with.")
    search: SearchState = Field(
        description=(
            "Whether the served config's search models are loaded: `loading` while the "
            "start-up warm-up runs, `ready` once every system is built, `failed` if the "
            "warm-up failed (the first search then loads them), `idle` when no warm-up "
            "was started or the config or its passages changed since."
        )
    )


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
    generation: bool = Field(
        default=False, description="It has a `generation` section, so `/ask` can answer with it."
    )


class SearchRequest(Request):
    query: str = Field(min_length=1)
    config: str | None = Field(
        default=None, pattern=NAME_PATTERN, description="A config name; default: the served one."
    )
    systems: list[str] | None = Field(
        default=None, description="System names; default: the config's end-user system."
    )
    k: int | None = Field(default=None, gt=0, description="Passages per system.")
    category: Category | None = Field(default=None, description=CATEGORY_HELP)


class PassageOut(BaseModel):
    passage_id: str
    doc_id: str
    title: str | None
    lang: Literal["ar", "en", "mixed"]
    page_start: int
    page_end: int
    text: str
    display_text: str = Field(
        description="The text to show: `text` with the PDF lam-alef swap repaired when flagged."
    )
    flags: list[str] = Field(description="Extraction problems of the passage's pages.")


class Hit(BaseModel):
    rank: int
    score: float
    passage: PassageOut


class SearchResponse(BaseModel):
    config: str
    query: str
    k: int
    searched_lang: str | None = Field(description=SEARCHED_LANG_HELP)
    results: dict[str, list[Hit]] = Field(description="Passages per system, best first.")


class AskRequest(Request):
    query: str = Field(min_length=1)
    config: str | None = Field(
        default=None, pattern=NAME_PATTERN, description="A config name; default: the served one."
    )
    system: str | None = Field(
        default=None,
        description="The system whose passages the model reads; default: the end-user one.",
    )
    category: Category | None = Field(default=None, description=CATEGORY_HELP)


class AskResponse(BaseModel):
    config: str
    query: str
    system: str
    searched_lang: str | None = Field(description=SEARCHED_LANG_HELP)
    answer: Answer = Field(description="Claims citing passage ids, or an abstention, as written.")
    passages: list[Hit] = Field(description="The passages given to the model, best first.")


class RunSummary(BaseModel):
    run_id: str
    started_at: str | None
    command: str | None
    commit: str | None
    dirty: bool | None
    n_questions: int | None
    headline_metric: str | None
    headline_scores: dict[str, Interval | None] = Field(
        description="Each system's headline metric as metrics.json has it; None when it has none."
    )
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
    failures: list[dict[str, Any]] | None = Field(
        default=None,
        description="failures.jsonl as written, one record per miss; None for older runs.",
    )


class DifferenceOut(BaseModel):
    mean: float
    low: float
    high: float
    n: int
    ci_excludes_zero: bool


class RunComparison(BaseModel):
    """Two systems, from one run or two, on the same questions: difference is b minus a."""

    a: str
    system_a: str
    b: str
    system_b: str
    metric: str
    seed: int = Field(description="Seed of run a, used for every interval.")
    samples: int = Field(description="Bootstrap resamples of run a.")
    confidence: float
    paired: bool = Field(description="False when the sides scored different questions.")
    reason: str | None
    only_a: list[str]
    only_b: list[str]
    overall: DifferenceOut | None
    per_category: dict[str, DifferenceOut]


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


class CollectionCreate(Request):
    collection_id: str = Field(pattern=r"^[a-z0-9_]{1,64}$")
    title: str = Field(min_length=1)
    description: str = ""


class CollectionDetail(BaseModel):
    collection: Collection
    documents: list[Document]
    chunking: str = Field(description="The chunking of the config used to describe it.")
    ingested: bool = Field(description="Passages exist for that chunking.")
    outdated: bool = Field(description="Documents were added after those passages were made.")
    report_md: str | None = Field(description="The last ingestion report, as written.")


class IngestRequest(Request):
    config: str | None = Field(
        default=None,
        pattern=NAME_PATTERN,
        description="Config whose extraction, cleaning and chunking settings are used.",
    )


class IngestedDocument(BaseModel):
    doc_id: str
    pages: int
    passages: int
    words: int
    flag_counts: dict[str, int] = Field(description="Pages per extraction flag.")
    langs: dict[str, int] = Field(description="Passages per language.")


class IngestResult(BaseModel):
    collection_id: str
    config: str
    chunking: str
    passages: int
    documents: list[IngestedDocument]
    report_md: str


class StoredPassageOut(Passage):
    """A stored passage, with the text to show next to the extracted text."""

    display_text: str = Field(
        description="The text to show: `text` with the PDF lam-alef swap repaired when flagged."
    )


class Page(BaseModel):
    number: int
    text: str = Field(description="Text as extracted, before header and footer removal.")
    display_text: str = Field(
        description="The text to show: `text` with the PDF lam-alef swap repaired when flagged."
    )
    flags: list[str]
    stats: dict[str, int]


class Pages(BaseModel):
    collection_id: str
    doc_id: str
    pages: list[Page]


class Passages(BaseModel):
    collection_id: str
    chunking: str
    total: int
    passages: list[StoredPassageOut]


class ConfigPages(BaseModel):
    config: str
    doc_id: str
    pages: list[Page]


class ConfigPassages(BaseModel):
    config: str
    doc_id: str
    chunking: str
    total: int
    passages: list[StoredPassageOut]


class Questions(BaseModel):
    questions: list[Question]
    problems: list[str] = Field(description="Problems the validator finds in the file.")
    category_counts: dict[str, int]
    next_qid: str


class QuestionCreate(Request):
    """A question a person wrote, with the passages they marked as answering it."""

    qid: str | None = Field(default=None, description="Default: the next free q### id.")
    question: str = Field(min_length=1)
    category: Category
    relevant: list[str]
    notes: str = ""


class DocumentUploadForm(DocumentUpload):
    """The upload form's fields. The form also carries the file, so other fields are ignored."""

    model_config = ConfigDict(extra="ignore", frozen=True)
