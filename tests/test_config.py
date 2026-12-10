from pathlib import Path
from typing import Any

import pytest
import yaml
from pydantic import ValidationError

from arag.config import Config, SystemConfig, find_project_root, load_config
from tests.conftest import DEFAULT_CONFIG, default_config_dict, write_config


def test_default_config_is_valid() -> None:
    config = load_config(DEFAULT_CONFIG)
    assert config.evaluation.baseline == "bm25"


def test_relative_paths_resolve_against_project_root(tmp_path: Path) -> None:
    config = load_config(write_config(tmp_path, default_config_dict()))
    assert config.paths.raw_dir == tmp_path / "data" / "raw"


def test_unknown_key_is_rejected() -> None:
    data = default_config_dict()
    data["chunking"]["typo_words"] = 3
    with pytest.raises(ValidationError):
        Config.model_validate(data)


def test_overlap_must_be_smaller_than_target() -> None:
    data = default_config_dict()
    data["chunking"]["overlap_words"] = data["chunking"]["target_words"]
    with pytest.raises(ValidationError, match="overlap_words"):
        Config.model_validate(data)


def test_baseline_must_be_a_system() -> None:
    data = default_config_dict()
    data["evaluation"]["baseline"] = "missing"
    with pytest.raises(ValidationError, match="baseline"):
        Config.model_validate(data)


def test_duplicate_system_names_rejected() -> None:
    data = default_config_dict()
    data["evaluation"]["systems"].append({"name": "bm25", "retriever": "bm25"})
    with pytest.raises(ValidationError, match="unique"):
        Config.model_validate(data)


def test_top_k_must_cover_ks() -> None:
    data = default_config_dict()
    data["retrieval"]["top_k"] = 5
    with pytest.raises(ValidationError, match="top_k"):
        Config.model_validate(data)


def test_normalization_override_changes_only_named_rules() -> None:
    config = Config.model_validate(default_config_dict())
    system = SystemConfig.model_validate(
        {"name": "x", "retriever": "bm25", "normalization": {"alef": False}}
    )
    norm = config.normalization_for(system)
    assert norm.alef is False
    assert norm.ta_marbuta is True


def test_find_project_root_falls_back_to_folder(tmp_path: Path) -> None:
    assert find_project_root(tmp_path) == tmp_path


@pytest.mark.parametrize("path", sorted((DEFAULT_CONFIG.parent).glob("*.yaml")))
def test_every_shipped_config_is_valid(path: Path) -> None:
    load_config(path)


def test_app_search_system_must_be_a_system(tmp_path: Path) -> None:
    data = default_config_dict()
    data["app"]["search_system"] = "nope"
    with pytest.raises(ValueError, match="search_system"):
        load_config(write_config(tmp_path, data))


def test_app_section_is_optional(tmp_path: Path) -> None:
    data = default_config_dict()
    del data["app"]
    assert load_config(write_config(tmp_path, data)).app is None


def test_api_section_is_optional(tmp_path: Path) -> None:
    data = default_config_dict()
    del data["api"]
    assert load_config(write_config(tmp_path, data)).api is None


def test_api_search_results_fit_top_k(tmp_path: Path) -> None:
    data = default_config_dict()
    data["api"]["search_results"] = data["retrieval"]["top_k"] + 1
    with pytest.raises(ValueError, match="search_results"):
        load_config(write_config(tmp_path, data))


def test_dense_model_revision_must_be_a_commit(tmp_path: Path) -> None:
    data = default_config_dict()
    data["retrieval"]["dense"]["revision"] = "main"
    with pytest.raises(ValidationError):
        load_config(write_config(tmp_path, data))


def test_chunking_tag_names_every_setting() -> None:
    data = default_config_dict()
    chunking = Config.model_validate(data).chunking
    assert chunking.tag() == (
        f"sentences-{chunking.target_words}-{chunking.overlap_words}-{chunking.max_sentence_words}"
    )
    data["chunking"] |= {"strategy": "articles", "min_article_words": 25}
    assert Config.model_validate(data).chunking.tag().endswith("-min25")


def test_label_overlap_must_be_a_share() -> None:
    data = default_config_dict()
    data["evaluation"]["labels"] = {"chunking": dict(data["chunking"]), "min_overlap": 1.5}
    with pytest.raises(ValidationError, match="min_overlap"):
        Config.model_validate(data)


@pytest.mark.parametrize("folder", ["data/raw", "data/raw/uploads"])
def test_collections_must_be_outside_raw(tmp_path: Path, folder: str) -> None:
    data = default_config_dict()
    data["paths"]["collections_dir"] = folder
    with pytest.raises(ValueError, match="collections_dir"):
        load_config(write_config(tmp_path, data))


def _with_generation(**changes: object) -> dict[str, Any]:
    data = default_config_dict()
    generation = yaml.safe_load(
        (DEFAULT_CONFIG.parent / "generation.yaml").read_text(encoding="utf-8")
    )["generation"]
    generation.update(changes)
    data["generation"] = generation
    return data


def test_generation_section_is_optional_and_resolves_the_prompt(tmp_path: Path) -> None:
    assert load_config(DEFAULT_CONFIG).generation is None
    config = load_config(write_config(tmp_path, _with_generation()))
    assert config.generation is not None
    assert config.generation.prompt_file == tmp_path / "prompts" / "answer_v1.yaml"
    assert config.generation.judge is not None
    assert config.generation.judge.prompt_file == tmp_path / "prompts" / "judge_v1.yaml"
    assert config.generation.judge.labels_path == tmp_path / "data" / "qrels" / "judge_labels.jsonl"


def test_judge_is_optional(tmp_path: Path) -> None:
    config = load_config(write_config(tmp_path, _with_generation(judge=None)))
    assert config.generation is not None
    assert config.generation.judge is None


def test_generation_prompt_path_may_be_absolute(tmp_path: Path) -> None:
    config = load_config(write_config(tmp_path, _with_generation(prompt_file="/abs/p.yaml")))
    assert config.generation is not None
    assert config.generation.prompt_file == Path("/abs/p.yaml")


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"systems": ["nope"]}, "not among the systems"),
        ({"systems": ["bm25", "bm25"]}, "unique"),
        ({"k": 1000}, "generation.k"),
    ],
)
def test_generation_settings_are_checked(
    tmp_path: Path, changes: dict[str, object], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        load_config(write_config(tmp_path, _with_generation(**changes)))


def test_generation_has_no_temperature(tmp_path: Path) -> None:
    data = _with_generation()
    data["generation"]["llm"]["temperature"] = 0.0
    with pytest.raises(ValidationError, match="temperature"):
        load_config(write_config(tmp_path, data))


def test_shipped_configs_search_with_exact_numpy() -> None:
    cfg = Config.model_validate(default_config_dict())
    assert cfg.retrieval.vector_store.backend == "numpy"


def test_qdrant_backend_needs_its_section() -> None:
    data = default_config_dict()
    data["retrieval"]["vector_store"] = {"backend": "qdrant"}
    with pytest.raises(ValidationError, match=r"vector_store\.qdrant is missing"):
        Config.model_validate(data)


def test_qdrant_takes_a_url_or_a_path_not_both() -> None:
    data = default_config_dict()
    qdrant = data["retrieval"]["vector_store"]["qdrant"]
    qdrant.update({"url": "http://localhost:6333", "path": "data/processed/qdrant"})
    with pytest.raises(ValidationError, match="not both"):
        Config.model_validate(data)


def test_relative_qdrant_path_resolves_against_project_root(tmp_path: Path) -> None:
    data = default_config_dict()
    data["retrieval"]["vector_store"]["qdrant"]["path"] = "data/processed/qdrant"
    qdrant = load_config(write_config(tmp_path, data)).retrieval.vector_store.qdrant
    assert qdrant is not None
    assert qdrant.path == tmp_path / "data" / "processed" / "qdrant"


def test_absolute_qdrant_path_is_kept(tmp_path: Path) -> None:
    data = default_config_dict()
    data["retrieval"]["vector_store"]["qdrant"]["path"] = str(tmp_path / "store")
    qdrant = load_config(write_config(tmp_path, data)).retrieval.vector_store.qdrant
    assert qdrant is not None
    assert qdrant.path == tmp_path / "store"
