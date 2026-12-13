"""Experiment configuration loaded from YAML into strict pydantic models.

Every field is required, so a config file is a complete record of a run.
"""

from pathlib import Path
from typing import Literal, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

Share = Field(ge=0.0, le=1.0)
RetrieverName = Literal["bm25", "dense", "hybrid", "rerank"]


class StrictModel(BaseModel):
    """Base model: unknown keys are errors and values cannot change after loading."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class PathsConfig(StrictModel):
    raw_dir: Path
    processed_dir: Path
    cache_dir: Path
    documents_csv: Path
    qrels_path: Path
    failure_causes_path: Path  # human-confirmed failure causes (JSON lines)
    results_dir: Path
    report_path: Path
    collections_dir: Path  # uploaded document collections, kept apart from raw_dir

    @model_validator(mode="after")
    def _collections_outside_raw(self) -> Self:
        if self.collections_dir.is_relative_to(self.raw_dir):
            raise ValueError("collections_dir must be outside raw_dir, which is read-only")
        return self


class DownloadConfig(StrictModel):
    timeout_s: float = Field(gt=0)
    max_size_mb: float = Field(gt=0)
    user_agent: str = Field(min_length=1)


class ExtractionConfig(StrictModel):
    extractor: Literal["pymupdf"]
    nfkc: bool


class QualityConfig(StrictModel):
    empty_max_chars: int = Field(ge=0)
    reversed_min_matches: int = Field(ge=1)
    reversed_max_share: float = Share
    broken_max_share: float = Share
    report_examples: int = Field(ge=0)


class CleaningConfig(StrictModel):
    remove_headers_footers: bool
    header_footer_min_page_share: float = Share
    header_footer_min_pages: int = Field(ge=2)
    header_footer_edge_lines: int = Field(ge=1)
    rejoin_hyphenated: bool


class ChunkingConfig(StrictModel):
    strategy: Literal["sentences", "articles"]  # articles: never cross a legal article
    target_words: int = Field(gt=0)
    overlap_words: int = Field(ge=0)
    max_sentence_words: int = Field(gt=0)
    min_article_words: int = Field(default=0, ge=0)  # articles: shorter ones join the next

    @model_validator(mode="after")
    def _overlap_smaller_than_target(self) -> Self:
        if self.overlap_words >= self.target_words:
            raise ValueError("overlap_words must be smaller than target_words")
        return self

    def tag(self) -> str:
        """Return a short name for these settings, used in the passages file name."""
        tag = f"{self.strategy}-{self.target_words}-{self.overlap_words}-{self.max_sentence_words}"
        if self.strategy == "articles":
            tag += f"-min{self.min_article_words}"
        return tag


class LabelsConfig(StrictModel):
    """How labels written on one chunking are scored on another."""

    chunking: ChunkingConfig  # the chunking the question labels refer to
    min_overlap: float = Field(gt=0.0, le=1.0)  # shared words / words of the shorter text


class LanguageConfig(StrictModel):
    mixed_min_share: float = Share
    min_words: int = Field(ge=0)


class NormalizationConfig(StrictModel):
    """Each Arabic normalization rule, switchable on its own."""

    alef: bool
    ta_marbuta: bool
    alef_maqsura: bool
    diacritics: bool
    tatweel: bool
    digits: bool
    lam_alef: bool  # repair the lam-alef order swapped by PDF extraction
    prefixes: bool  # strip the definite article and its light proclitics


class NormalizationOverride(BaseModel):
    """Partial normalization settings that replace the global ones for one system."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    alef: bool | None = None
    ta_marbuta: bool | None = None
    alef_maqsura: bool | None = None
    diacritics: bool | None = None
    tatweel: bool | None = None
    digits: bool | None = None
    lam_alef: bool | None = None
    prefixes: bool | None = None


class BM25Config(StrictModel):
    k1: float = Field(gt=0)
    b: float = Share


class DenseConfig(StrictModel):
    model: str = Field(min_length=1)
    revision: str = Field(pattern=r"^[0-9a-f]{40}$")  # model hub commit, for reproducibility
    query_prefix: str
    passage_prefix: str
    batch_size: int = Field(gt=0)
    device: str = Field(min_length=1)


class HybridConfig(StrictModel):
    rrf_k: int = Field(gt=0)
    members: list[Literal["bm25", "dense"]] = Field(min_length=2)


class RerankConfig(StrictModel):
    """A cross-encoder that reorders the top candidates of a first-stage retriever."""

    model: str = Field(min_length=1)
    revision: str = Field(pattern=r"^[0-9a-f]{40}$")  # model hub commit, for reproducibility
    first_stage: Literal["bm25", "dense", "hybrid"]
    candidates: int = Field(gt=0)  # how many first-stage hits are rescored
    max_length: int = Field(gt=0)  # tokens of query + passage the model reads
    batch_size: int = Field(gt=0)
    device: str = Field(min_length=1)


class QdrantConfig(StrictModel):
    """Where the Qdrant collection lives. Search is always exact (docs/decisions/011)."""

    url: str | None = None  # a running Qdrant server; None = embedded local mode
    path: Path | None = None  # local mode on disk; None (and no url) = in memory
    collection_prefix: str = Field(pattern=r"^[A-Za-z0-9_-]+$")
    upload_batch_size: int = Field(gt=0)
    timeout_s: int = Field(gt=0)

    @model_validator(mode="after")
    def _one_location(self) -> Self:
        if self.url is not None and self.path is not None:
            raise ValueError("set qdrant.url (a server) or qdrant.path (local mode), not both")
        return self


class VectorStoreConfig(StrictModel):
    """Where dense search runs: exact numpy search, or a Qdrant collection."""

    backend: Literal["numpy", "qdrant"]
    qdrant: QdrantConfig | None = None

    @model_validator(mode="after")
    def _qdrant_is_configured(self) -> Self:
        if self.backend == "qdrant" and self.qdrant is None:
            raise ValueError("vector_store.backend is qdrant but vector_store.qdrant is missing")
        return self


class RetrievalConfig(StrictModel):
    top_k: int = Field(gt=0)
    bm25: BM25Config
    dense: DenseConfig
    vector_store: VectorStoreConfig
    hybrid: HybridConfig
    rerank: RerankConfig | None = None
    dense_variants: dict[str, DenseConfig] = Field(default_factory=dict)  # other models


class SystemConfig(StrictModel):
    """One retrieval system to evaluate: a retriever plus optional normalization changes."""

    name: str = Field(pattern=r"^[a-z0-9_]+$")
    retriever: RetrieverName
    normalization: NormalizationOverride = NormalizationOverride()
    dense_model: str | None = None  # a key of retrieval.dense_variants; None = retrieval.dense


class FailuresConfig(StrictModel):
    """How misses are found and shown in the failure report."""

    k: int = Field(gt=0)  # a miss: no labelled passage in the top k
    low_coverage: float = Field(gt=0.0, le=1.0)  # shared-word share that hints at wording
    excerpt_words: int = Field(gt=0)  # passage words shown per passage


class EvaluationConfig(StrictModel):
    systems: list[SystemConfig] = Field(min_length=1)
    baseline: str
    ks: list[int] = Field(min_length=1)
    bootstrap_samples: int = Field(gt=0)
    confidence: float = Field(gt=0.0, lt=1.0)
    headline_metric: str = Field(pattern=r"^(recall|hit|mrr|ndcg)@[0-9]+$")
    labels: LabelsConfig | None = None  # None: labels refer to this config's chunking
    failures: FailuresConfig

    @model_validator(mode="after")
    def _check_systems(self) -> Self:
        names = [s.name for s in self.systems]
        if len(set(names)) != len(names):
            raise ValueError("system names must be unique")
        if self.baseline not in names:
            raise ValueError(f"baseline {self.baseline!r} is not one of the systems {names}")
        if any(k <= 0 for k in self.ks):
            raise ValueError("every k in ks must be positive")
        if int(self.headline_metric.split("@")[1]) not in self.ks:
            raise ValueError(f"headline_metric {self.headline_metric!r} uses a k not in ks")
        if self.failures.k not in self.ks:
            raise ValueError(f"failures.k {self.failures.k} is not in ks")
        return self


class LLMConfig(StrictModel):
    """A language model: Claude on the Anthropic Messages API (decision 015) or an open
    model on Groq's OpenAI-compatible API (decision 023).

    There is no temperature: replies are made repeatable by caching them on disk.
    `effort` is sent to Anthropic only; for Groq it is recorded but not sent.
    """

    provider: Literal["anthropic", "groq"]
    model: str = Field(min_length=1)
    max_tokens: int = Field(gt=0)  # reply limit, thinking included
    effort: Literal["low", "medium", "high", "xhigh", "max"]
    timeout_s: float = Field(gt=0)
    max_retries: int = Field(ge=0)


class JudgeConfig(StrictModel):
    """An LLM that judges faithfulness and correctness of answers (decision 016)."""

    llm: LLMConfig
    prompt_file: Path  # versioned judge prompt, relative to the project root
    labels_path: Path  # human labels of judge decisions, written by a person (#14)
    sample_size: int = Field(gt=0)  # decisions per labelling sheet (`arag judge-sample`)


class GenerationConfig(StrictModel):
    """Answers written from retrieved passages, with citations (decision 016)."""

    llm: LLMConfig
    prompt_file: Path  # versioned prompt, relative to the project root
    systems: list[str] = Field(
        min_length=1
    )  # retrieval systems feeding the prompt; first = baseline
    k: int = Field(gt=0)  # passages given to the model
    judge: JudgeConfig | None = None  # None: only metrics that need no model


class AppConfig(StrictModel):
    """Settings for the local interface (`arag app`)."""

    search_system: str
    results: int = Field(gt=0)
    preview_chars: int = Field(gt=0)


class ApiConfig(StrictModel):
    """Settings for the HTTP API (`arag serve`)."""

    host: str = Field(min_length=1)
    port: int = Field(gt=0, lt=65536)
    cors_origins: list[str]  # web frontends allowed to call the API from a browser
    search_results: int = Field(gt=0)  # passages per system when a search names no k
    warm_up: bool = True  # load the served config's search models when the server starts


class Config(StrictModel):
    seed: int
    paths: PathsConfig
    download: DownloadConfig
    extraction: ExtractionConfig
    quality: QualityConfig
    cleaning: CleaningConfig
    chunking: ChunkingConfig
    language: LanguageConfig
    normalization: NormalizationConfig
    retrieval: RetrievalConfig
    evaluation: EvaluationConfig
    generation: GenerationConfig | None = None  # None: retrieval only, no answers
    app: AppConfig | None = None
    api: ApiConfig | None = None

    @model_validator(mode="after")
    def _generation_systems_exist(self) -> Self:
        gen = self.generation
        if gen is None:
            return self
        names = [s.name for s in self.evaluation.systems]
        unknown = [s for s in gen.systems if s not in names]
        if unknown:
            raise ValueError(f"generation.systems {unknown} are not among the systems {names}")
        if len(set(gen.systems)) != len(gen.systems):
            raise ValueError("generation.systems must be unique")
        if gen.k > self.retrieval.top_k:
            raise ValueError("generation.k must not exceed retrieval.top_k")
        return self

    @model_validator(mode="after")
    def _top_k_covers_ks(self) -> Self:
        if max(self.evaluation.ks) > self.retrieval.top_k:
            raise ValueError("retrieval.top_k must be at least the largest k in evaluation.ks")
        return self

    @model_validator(mode="after")
    def _dense_models_exist(self) -> Self:
        variants = self.retrieval.dense_variants
        for system in self.evaluation.systems:
            if system.dense_model is not None and system.dense_model not in variants:
                raise ValueError(
                    f"system {system.name!r} uses dense_model {system.dense_model!r}, "
                    f"which is not in retrieval.dense_variants {sorted(variants)}"
                )
        return self

    def dense_for(self, system: SystemConfig) -> DenseConfig:
        """Return the embedding model settings the system uses."""
        if system.dense_model is None:
            return self.retrieval.dense
        return self.retrieval.dense_variants[system.dense_model]

    @model_validator(mode="after")
    def _rerank_is_configured(self) -> Self:
        uses_rerank = any(s.retriever == "rerank" for s in self.evaluation.systems)
        if uses_rerank and self.retrieval.rerank is None:
            raise ValueError("a system uses the rerank retriever but retrieval.rerank is missing")
        rerank = self.retrieval.rerank
        if rerank is not None and rerank.candidates < max(self.evaluation.ks):
            raise ValueError("retrieval.rerank.candidates must be at least the largest k in ks")
        return self

    @model_validator(mode="after")
    def _app_system_exists(self) -> Self:
        names = [s.name for s in self.evaluation.systems]
        if self.app is not None and self.app.search_system not in names:
            raise ValueError(f"app.search_system {self.app.search_system!r} is not one of {names}")
        return self

    @model_validator(mode="after")
    def _api_results_fit_top_k(self) -> Self:
        if self.api is not None and self.api.search_results > self.retrieval.top_k:
            raise ValueError("api.search_results must be at most retrieval.top_k")
        return self

    def normalization_for(self, system: SystemConfig) -> NormalizationConfig:
        """Return the global normalization settings with the system's overrides applied."""
        changes = system.normalization.model_dump(exclude_none=True)
        return self.normalization.model_copy(update=changes)


def find_project_root(start: Path) -> Path:
    """Return the nearest folder at or above `start` that holds a pyproject.toml.

    Args:
        start: a file or folder inside the project.

    Returns:
        The project root, or `start`'s folder if no pyproject.toml is found.
    """
    folder = start if start.is_dir() else start.parent
    for candidate in [folder, *folder.parents]:
        if (candidate / "pyproject.toml").is_file():
            return candidate
    return folder


def _resolve_paths(paths: PathsConfig, root: Path) -> PathsConfig:
    resolved = {
        name: value if value.is_absolute() else root / value
        for name, value in paths.model_dump().items()
    }
    return PathsConfig.model_validate(resolved)


def _resolve_store(retrieval: RetrievalConfig, root: Path) -> RetrievalConfig:
    qdrant = retrieval.vector_store.qdrant
    if qdrant is None or qdrant.path is None or qdrant.path.is_absolute():
        return retrieval
    store = retrieval.vector_store.model_copy(
        update={"qdrant": qdrant.model_copy(update={"path": root / qdrant.path})}
    )
    return retrieval.model_copy(update={"vector_store": store})


def load_config(path: Path) -> Config:
    """Load and validate a YAML config.

    Relative paths are resolved against the project root that holds the config,
    so commands behave the same from any working directory.

    Args:
        path: the YAML file.

    Returns:
        The validated config with absolute paths.
    """
    with path.open(encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    config = Config.model_validate(raw)
    root = find_project_root(path.resolve())
    update: dict[str, object] = {
        "paths": _resolve_paths(config.paths, root),
        "retrieval": _resolve_store(config.retrieval, root),
    }
    gen = config.generation
    if gen is not None:
        changes: dict[str, object] = {"prompt_file": root / gen.prompt_file}
        if gen.judge is not None:
            changes["judge"] = gen.judge.model_copy(
                update={
                    "prompt_file": root / gen.judge.prompt_file,
                    "labels_path": root / gen.judge.labels_path,
                }
            )
        update["generation"] = gen.model_copy(update=changes)
    return config.model_copy(update=update)
