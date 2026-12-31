import json
from pathlib import Path

import pytest
import yaml

from arag.app.logic import (
    SearchService,
    category_counts,
    list_runs,
    load_run,
    runnable_systems,
    save_question,
    suggest_qid,
)
from arag.config import Config, load_config
from arag.eval.crosslingual import target_corpus
from arag.generate.llm import GenerationError
from arag.ingest.pipeline import passages_path
from arag.passages import write_passages
from tests.conftest import PROJECT_ROOT, default_config_dict, write_config
from tests.generate.helpers import FakeGenerator
from tests.retrievers.helpers import FakeEncoder, FakeScorer, corpus

IDS = {"p1", "p2", "p3", "p4"}


@pytest.fixture
def service(tmp_config: Config) -> SearchService:
    write_passages(corpus(), passages_path(tmp_config))
    return SearchService(tmp_config, encoder=FakeEncoder(), scorer=FakeScorer())


def test_service_needs_ingested_passages(tmp_config: Config) -> None:
    with pytest.raises(FileNotFoundError, match="arag ingest"):
        SearchService(tmp_config)


def test_search_returns_rows_per_system(service: SearchService) -> None:
    systems = service.systems()
    results = service.search("إجازة سنوية", systems, 2)
    assert list(results) == systems
    assert results["bm25"][0].passage.passage_id == "p1"
    assert all(len(rows) <= 2 for rows in results.values())


def test_load_builds_every_system(service: SearchService) -> None:
    assert not service.loaded()
    service.search("إجازة سنوية", ["bm25"], 2)
    assert not service.loaded()
    service.load()
    assert service.loaded()


def test_search_blank_query_and_unknown_system(service: SearchService) -> None:
    assert service.search("  ", ["bm25"], 3) == {"bm25": []}
    with pytest.raises(ValueError, match="unknown"):
        service.search("x", ["nope"], 3)


def test_search_in_one_language_ranks_like_an_index_of_that_language(
    service: SearchService, tmp_config: Config
) -> None:
    query, systems = "annual leave إجازة سنوية", service.systems()
    whole = service.search(query, systems, 4)
    english = service.search(query, systems, 4, lang="en")
    assert {r.passage.lang for rows in english.values() for r in rows} == {"en"}

    write_passages(target_corpus(corpus(), "en"), passages_path(tmp_config))
    only_english = SearchService(tmp_config, encoder=FakeEncoder(), scorer=FakeScorer())
    assert english == only_english.search(query, systems, 4)
    assert service.search(query, systems, 4) == whole  # the whole-corpus index is kept


def test_search_in_a_language_without_passages(tmp_config: Config) -> None:
    write_passages(target_corpus(corpus(), "ar"), passages_path(tmp_config))
    service = SearchService(tmp_config, encoder=FakeEncoder(), scorer=FakeScorer())
    with pytest.raises(ValueError, match="no 'en' passages"):
        service.search("annual leave", ["bm25"], 2, lang="en")


def test_suggest_qid(tmp_path: Path) -> None:
    path = tmp_path / "q.jsonl"
    assert suggest_qid(path) == "q001"
    assert save_question(path, IDS, "q007", "سؤال", "simple_ar", ["p1"], "") == []
    assert suggest_qid(path) == "q008"


def test_save_question_appends_arabic_as_typed(tmp_path: Path) -> None:
    path = tmp_path / "qrels" / "q.jsonl"
    assert (
        save_question(path, IDS, " q001 ", " كم مدة الإجازة؟ ", "simple_ar", ["p1"], "م 109") == []
    )
    line = path.read_text(encoding="utf-8")
    assert "كم مدة الإجازة؟" in line
    assert json.loads(line) == {
        "qid": "q001",
        "question": "كم مدة الإجازة؟",
        "category": "simple_ar",
        "relevant": ["p1"],
        "notes": "م 109",
    }


def test_save_question_adds_missing_newline(tmp_path: Path) -> None:
    path = tmp_path / "q.jsonl"
    first = {"qid": "q001", "question": "a", "category": "simple_ar", "relevant": ["p1"]}
    path.write_text(json.dumps(first), encoding="utf-8")
    assert save_question(path, IDS, "q002", "b", "paraphrase", ["p2"], "") == []
    assert len(path.read_text(encoding="utf-8").splitlines()) == 2


@pytest.mark.parametrize(
    ("qid", "category", "relevant"),
    [
        ("q001", "simple_ar", ["missing"]),
        ("bad id", "simple_ar", ["p1"]),
        ("q002", "not_a_category", ["p1"]),
        ("q001", "paraphrase", ["p2"]),
    ],
)
def test_save_question_rejects_and_writes_nothing(
    tmp_path: Path, qid: str, category: str, relevant: list[str]
) -> None:
    path = tmp_path / "q.jsonl"
    assert save_question(path, IDS, "q001", "a", "simple_ar", ["p1"], "") == []
    before = path.read_bytes()
    assert save_question(path, IDS, qid, "b", category, relevant, "") != []
    assert path.read_bytes() == before


def test_save_question_refuses_when_file_already_broken(tmp_path: Path) -> None:
    path = tmp_path / "q.jsonl"
    path.write_text("not json\n", encoding="utf-8")
    problems = save_question(path, IDS, "q001", "a", "simple_ar", ["p1"], "")
    assert problems[0].startswith("fix the questions file first")
    assert path.read_text(encoding="utf-8") == "not json\n"


def test_category_counts(tmp_path: Path) -> None:
    path = tmp_path / "q.jsonl"
    assert set(category_counts(path).values()) == {0}
    save_question(path, IDS, "q001", "a", "ar_to_en", ["p3"], "")
    assert category_counts(path)["ar_to_en"] == 1


def test_list_and_load_runs(tmp_path: Path) -> None:
    assert list_runs(tmp_path / "none") == []
    for run_id in ("2026-01-01_a", "2026-02-01_b"):
        run = tmp_path / run_id
        run.mkdir()
        (run / "summary.md").write_text(f"# {run_id}", encoding="utf-8")
        (run / "per_query.csv").write_text("qid,mrr\nq001,1.0\n", encoding="utf-8")
    (tmp_path / "unfinished").mkdir()
    assert list_runs(tmp_path) == ["2026-02-01_b", "2026-01-01_a"]
    summary, header, rows = load_run(tmp_path, "2026-01-01_a")
    assert summary == "# 2026-01-01_a"
    assert header == ["qid", "mrr"]
    assert rows == [["q001", "1.0"]]
    with pytest.raises(ValueError, match="no run"):
        load_run(tmp_path, "../etc")


def test_user_system_is_configured_one(service: SearchService) -> None:
    assert service.cfg.app is not None
    assert service.user_system() == service.cfg.app.search_system


def test_user_system_falls_back_when_dense_missing(tmp_config: Config) -> None:
    write_passages(corpus(), passages_path(tmp_config))
    service = SearchService(tmp_config)
    service.systems = lambda: ["bm25"]  # type: ignore[method-assign]
    assert service.user_system() == "bm25"


def test_titles_come_from_documents_csv(tmp_config: Config) -> None:
    write_passages(corpus(), passages_path(tmp_config))
    csv_path = tmp_config.paths.documents_csv
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    csv_path.write_text(
        "doc_id,file,type,lang,pair_id,publisher,title,url,sha256,notes\n"
        f"d,d.pdf,law,ar,,Pub,Labor Law,https://example.org/d.pdf,{'0' * 64},\n",
        encoding="utf-8",
    )
    assert SearchService(tmp_config).titles == {"d": "Labor Law"}


def test_runnable_systems_without_model_libraries(
    tmp_config: Config, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("arag.app.logic.dense_installed", lambda: False)
    assert runnable_systems(tmp_config) == ["bm25"]
    assert runnable_systems(tmp_config, has_encoder=True) == ["bm25", "dense", "hybrid"]
    assert runnable_systems(tmp_config, True, True) == ["bm25", "dense", "hybrid", "hybrid_rerank"]


def _generation_config(tmp_path: Path) -> Config:
    data = default_config_dict()
    data["generation"] = yaml.safe_load(
        (PROJECT_ROOT / "configs" / "generation.yaml").read_text(encoding="utf-8")
    )["generation"]
    data["generation"]["prompt_file"] = str(PROJECT_ROOT / "prompts" / "answer_v1.yaml")
    cfg = load_config(write_config(tmp_path, data))
    write_passages(corpus(), passages_path(cfg))
    return cfg


def test_answer_needs_a_generation_section(service: SearchService) -> None:
    assert service.prompt is None
    assert service.answer("annual leave days", "bm25") == (None, [])


def test_answer_cites_the_searched_passages(tmp_path: Path) -> None:
    fake = FakeGenerator()
    service = SearchService(_generation_config(tmp_path), FakeEncoder(), FakeScorer(), fake)
    answer, rows = service.answer("annual leave days", "bm25")
    assert answer is not None
    assert answer.cited() == ["p3"]
    assert answer.context == [r.passage.passage_id for r in rows]
    assert service.answer("   ", "bm25") == (None, [])
    assert len(fake.requests) == 1


def test_answer_without_key_uses_only_the_cache(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    service = SearchService(_generation_config(tmp_path), FakeEncoder(), FakeScorer())
    with pytest.raises(GenerationError):
        service.answer("annual leave days", "bm25")
