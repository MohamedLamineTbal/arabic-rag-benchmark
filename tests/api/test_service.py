"""The API's service layer, tested without the optional `api` extra."""

import csv
import json
import os
import threading
from dataclasses import asdict
from pathlib import Path

import pytest
import yaml

from arag.api.service import (
    ConfigRegistry,
    ConflictError,
    EvaluationJobs,
    NotFoundError,
    RunStore,
    SearchPool,
    build_state,
    describe_configs,
)
from arag.config import Config, load_config
from arag.eval.qrels import Category
from arag.generate.llm import GenerationError
from arag.ingest.pipeline import passages_path
from arag.passages import Passage, write_passages
from tests.api.helpers import fake_runner, make_project
from tests.generate.helpers import FakeGenerator
from tests.retrievers.helpers import FakeEncoder, FakeScorer, corpus


@pytest.fixture
def served(tmp_path: Path) -> Path:
    return make_project(tmp_path)


@pytest.fixture
def registry(served: Path) -> ConfigRegistry:
    return ConfigRegistry(served)


def _pool(registry: ConfigRegistry, default_k: int = 2) -> SearchPool:
    return SearchPool(registry, default_k, FakeEncoder(), FakeScorer())


def test_registry_names_only_configs_next_to_the_served_one(served: Path) -> None:
    (served.parent / "other.yaml").write_text(served.read_text(encoding="utf-8"))
    (served.parent / "notes.txt").write_text("not a config")
    registry = ConfigRegistry(served)
    assert registry.names() == ["other", "test"]
    assert registry.path(None) == served.resolve()
    assert registry.path("other") == served.parent.resolve() / "other.yaml"
    assert registry.resolve_name(None) == "test"


@pytest.mark.parametrize("name", ["../test", "missing", "/etc/passwd", "test.yaml", ""])
def test_registry_refuses_paths_and_unknown_names(registry: ConfigRegistry, name: str) -> None:
    with pytest.raises(NotFoundError):
        registry.path(name)


def test_describe_configs(served: Path, registry: ConfigRegistry) -> None:
    data = yaml.safe_load(served.read_text(encoding="utf-8"))
    data["chunking"]["target_words"] = 99
    (served.parent / "small.yaml").write_text(yaml.safe_dump(data), encoding="utf-8")
    (served.parent / "broken.yaml").write_text("seed: not-a-number\n", encoding="utf-8")
    infos = {c.name: c for c in describe_configs(registry)}
    assert list(infos) == ["broken", "small", "test"]
    assert not infos["broken"].valid and infos["broken"].error
    assert infos["small"].valid and not infos["small"].ingested and not infos["small"].served
    test = infos["test"]
    assert test.served and test.ingested and test.baseline == "bm25"
    assert [s.name for s in test.systems] == ["bm25", "dense", "hybrid", "hybrid_rerank"]
    assert test.systems[0].available
    assert not test.generation


def test_describe_configs_marks_configs_that_can_answer(tmp_path: Path) -> None:
    (info,) = describe_configs(ConfigRegistry(make_project(tmp_path, generation=True)))
    assert info.generation


def test_describe_configs_marks_systems_needing_models(
    registry: ConfigRegistry, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("arag.app.logic.dense_installed", lambda: False)
    (test,) = describe_configs(registry)
    assert {s.name: s.available for s in test.systems} == {
        "bm25": True,
        "dense": False,
        "hybrid": False,
        "hybrid_rerank": False,
    }


def test_search_defaults_to_the_end_user_system(registry: ConfigRegistry) -> None:
    response = _pool(registry).search("إجازة سنوية", None, None, None)
    assert response.config == "test" and response.k == 2
    assert list(response.results) == ["hybrid"]  # app.search_system
    assert len(response.results["hybrid"]) == 2


def test_search_returns_passages_with_pages_lang_flags_and_scores(
    registry: ConfigRegistry,
) -> None:
    response = _pool(registry).search("إجازة سنوية", "test", ["bm25", "dense"], 3)
    top = response.results["bm25"][0]
    assert top.rank == 1 and top.score > 0
    assert top.passage.model_dump() == {
        **corpus()[0].model_dump(),
        "title": None,  # no documents CSV in the test project
        "display_text": corpus()[0].text,  # not flagged: shown as extracted
    }
    assert len(response.results["dense"]) == 3


@pytest.mark.parametrize(
    ("category", "searched"), [("ar_to_en", "en"), ("en_to_ar", "ar"), ("simple_ar", None)]
)
def test_search_uses_the_passages_the_benchmark_searches_for_a_category(
    registry: ConfigRegistry, category: Category, searched: str | None
) -> None:
    pool = _pool(registry)
    query, systems = "annual leave إجازة سنوية", ["bm25", "dense"]
    response = pool.search(query, None, systems, 4, category)
    assert response.searched_lang == searched
    if searched is None:
        assert response == pool.search(query, None, systems, 4)
    else:
        hits = [h for found in response.results.values() for h in found]
        assert hits and {h.passage.lang for h in hits} == {searched}


def test_warm_up_builds_every_system_before_the_first_search(registry: ConfigRegistry) -> None:
    encoder = FakeEncoder()
    pool = SearchPool(registry, 2, encoder, FakeScorer())
    assert pool.state() == "idle"
    pool.warm()
    assert pool.state() == "ready" and pool.state("test") == "ready"
    before = encoder.calls
    pool.search("إجازة سنوية", None, ["dense"], 2)
    assert encoder.calls == before + 1  # only the query is encoded: passages were at warm-up


def test_warm_up_in_the_background(registry: ConfigRegistry) -> None:
    pool = _pool(registry)
    thread = pool.warm_in_background()
    assert pool.state() in ("loading", "ready")
    thread.join(timeout=30)
    assert pool.state() == "ready"


def test_state_is_loading_while_a_search_holds_the_models(registry: ConfigRegistry) -> None:
    pool = _pool(registry)
    pool.search("إجازة سنوية", None, ["bm25"], 2)  # build the cached service
    cached = pool._services["test"]
    with cached.lock:  # a search is running: the warm-up waits for it
        thread = pool.warm_in_background()
        assert pool.state() == "loading"
    thread.join(timeout=30)
    assert pool.state() == "ready"


def test_failed_warm_up_is_reported_not_raised(tmp_path: Path) -> None:
    pool = _pool(ConfigRegistry(make_project(tmp_path, ingest=False)))
    pool.warm()
    assert pool.state() == "failed"


def test_failed_warm_up_turns_ready_once_a_search_loads_the_models(served: Path) -> None:
    passages = passages_path(load_config(served))
    kept = passages.read_bytes()
    passages.unlink()
    pool = _pool(ConfigRegistry(served))
    pool.warm()
    assert pool.state() == "failed"
    passages.write_bytes(kept)
    pool.search("إجازة سنوية", None, ["bm25"], 2)
    assert pool.state() == "failed"  # dense and rerank are still not loaded
    pool.search("إجازة سنوية", None, pool._cached("test").service.systems(), 2)
    assert pool.state() == "ready"


def test_ready_turns_idle_when_the_passages_change(registry: ConfigRegistry, served: Path) -> None:
    pool = _pool(registry)
    pool.warm()
    assert pool.state() == "ready"
    passages = passages_path(load_config(served))
    stat = passages.stat()
    os.utime(passages, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000))
    assert pool.state() == "idle"  # the next search rebuilds the systems


def test_search_errors(registry: ConfigRegistry, tmp_path: Path) -> None:
    pool = _pool(registry)
    with pytest.raises(ValueError, match="top_k"):
        pool.search("x", None, ["bm25"], 10_000)
    with pytest.raises(ValueError, match="unknown"):
        pool.search("x", None, ["nope"], 1)
    with pytest.raises(NotFoundError):
        pool.search("x", "../../etc", None, 1)


def test_search_needs_ingestion(tmp_path: Path) -> None:
    pool = _pool(ConfigRegistry(make_project(tmp_path, ingest=False)))
    with pytest.raises(ConflictError, match="ingest"):
        pool.search("x", None, ["bm25"], 1)


def test_search_reloads_passages_after_ingestion(served: Path, registry: ConfigRegistry) -> None:
    pool = _pool(registry)
    assert pool.search("customer", None, ["bm25"], 1).results["bm25"][0].passage.doc_id == "d"
    cfg = load_config(served)
    new = Passage(
        passage_id="n1", doc_id="new", lang="en", page_start=2, page_end=2,
        text="customer data", flags=["broken"],
    )  # fmt: skip
    path = passages_path(cfg)
    write_passages([*corpus(), new], path)
    stat = path.stat()
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000))
    hits = pool.search("customer", None, ["bm25"], 5).results["bm25"]
    new_hit = next(h for h in hits if h.passage.passage_id == "n1")
    assert new_hit.passage.flags == ["broken"]


def _cfg(served: Path) -> Config:
    return load_config(served)


def _run(served: Path, name: str = "api") -> Path:
    return fake_runner()(_cfg(served), served, name)


def test_runs_empty(served: Path) -> None:
    store = RunStore(_cfg(served).paths.results_dir)
    assert store.list_all() == []
    with pytest.raises(NotFoundError):
        store.get("nope")


def test_runs_read_as_written(served: Path) -> None:
    run_dir = _run(served)
    store = RunStore(_cfg(served).paths.results_dir)
    (summary,) = store.list_all()
    assert summary.run_id == run_dir.name
    assert summary.systems == ["bm25", "dense", "hybrid", "hybrid_rerank"]
    assert summary.n_questions == 3 and summary.headline_metric == "recall@5"

    written = json.loads((run_dir / "metrics.json").read_text(encoding="utf-8"))
    scores = summary.headline_scores
    assert list(scores) == summary.systems
    for system, score in scores.items():
        assert score is not None
        assert asdict(score) == written["systems"][system]["overall"]["recall@5"]

    detail = store.get(run_dir.name)
    assert detail.metrics == written
    assert detail.run == json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    assert detail.summary_md == (run_dir / "summary.md").read_text(encoding="utf-8")
    assert detail.config_yaml == served.read_text(encoding="utf-8")
    assert "per_query.csv" in detail.files

    rows = store.queries(run_dir.name)
    with (run_dir / "per_query.csv").open(encoding="utf-8", newline="") as f:
        assert rows.rows == list(csv.DictReader(f))
    assert len(rows.rows) == 12  # 4 systems x 3 questions, no_answer rows kept
    only = store.queries(run_dir.name, system="bm25", category="no_answer")
    assert [(r["system"], r["qid"]) for r in only.rows] == [("bm25", "t3")]

    failures = store.failures(run_dir.name)
    assert failures.failures_md == (run_dir / "failures.md").read_text(encoding="utf-8")
    assert detail.metrics is not None
    assert failures.counts == detail.metrics["failures"]


def test_run_list_keeps_runs_and_systems_without_a_score(served: Path) -> None:
    run_dir = _run(served)
    store = RunStore(run_dir.parent)
    path = run_dir / "metrics.json"
    metrics = json.loads(path.read_text(encoding="utf-8"))
    del metrics["systems"]["dense"]["overall"]["recall@5"]
    path.write_text(json.dumps(metrics), encoding="utf-8")
    (summary,) = store.list_all()
    assert summary.headline_scores["dense"] is None
    assert summary.headline_scores["bm25"] is not None

    path.unlink()
    (summary,) = store.list_all()
    assert summary.run_id == run_dir.name and summary.headline_scores == {}


def test_failure_records_and_older_runs_without_them(served: Path) -> None:
    run_dir = _run(served)
    store = RunStore(run_dir.parent)
    records = store.failures(run_dir.name).failures
    assert records is not None
    lines = (run_dir / "failures.jsonl").read_text(encoding="utf-8").splitlines()
    assert records == [json.loads(line) for line in lines]
    (run_dir / "failures.jsonl").unlink()  # runs made before failures.jsonl existed
    assert store.failures(run_dir.name).failures is None


def test_compare_inside_one_run_matches_metrics_json(served: Path) -> None:
    run_dir = _run(served)
    store = RunStore(run_dir.parent)
    metrics = json.loads((run_dir / "metrics.json").read_text(encoding="utf-8"))
    for system, by_metric in metrics["comparisons_vs_baseline"].items():
        result = store.compare(run_dir.name, metrics["baseline"], run_dir.name, system, "mrr@10")
        written = by_metric["mrr@10"]
        assert result.paired and result.overall is not None
        # per_query.csv keeps six decimals, so the recomputed interval may differ in the 7th
        assert result.overall.mean == pytest.approx(written["mean"], abs=1e-6)
        assert result.overall.low == pytest.approx(written["low"], abs=1e-6)
        assert result.overall.high == pytest.approx(written["high"], abs=1e-6)
        assert result.overall.ci_excludes_zero == written["ci_excludes_zero"]


def test_compare_two_runs_and_errors(served: Path) -> None:
    first, second = _run(served, "one"), _run(served, "two")
    store = RunStore(first.parent)
    result = store.compare(first.name, "bm25", second.name, "bm25", "recall@5")
    assert result.paired and result.overall is not None and result.overall.mean == 0.0
    assert result.seed == load_config(served).seed
    with pytest.raises(NotFoundError):
        store.compare(first.name, "bm25", "missing", "bm25", "recall@5")
    with pytest.raises(ValueError):
        store.compare(first.name, "nope", second.name, "bm25", "recall@5")
    run = json.loads((first / "run.json").read_text(encoding="utf-8"))
    del run["seed"]
    (first / "run.json").write_text(json.dumps(run), encoding="utf-8")
    with pytest.raises(ConflictError, match="seed"):
        store.compare(first.name, "bm25", second.name, "bm25", "recall@5")


def test_run_without_failure_report(served: Path) -> None:
    run_dir = _run(served)
    (run_dir / "failures.md").unlink()
    with pytest.raises(NotFoundError, match="failure report"):
        RunStore(run_dir.parent).failures(run_dir.name)


def test_evaluation_job_succeeds(registry: ConfigRegistry) -> None:
    jobs = EvaluationJobs(registry, fake_runner())
    job = jobs.start(None, "from_api")
    assert job.status == "running" and job.config == "test"
    done = jobs.wait(job.job_id, timeout=60)
    assert done.status == "succeeded", done.error
    assert done.run_id is not None and done.run_id.endswith("_from_api")
    assert done.finished_at is not None
    assert jobs.list_all() == [done]


def test_evaluation_job_reports_failures(tmp_path: Path) -> None:
    jobs = EvaluationJobs(ConfigRegistry(make_project(tmp_path, questions=False)), fake_runner())
    done = jobs.wait(jobs.start(None, "x").job_id, timeout=60)
    assert done.status == "failed" and done.error is not None
    assert done.error.startswith("The run stopped while evaluating.")
    assert "data/qrels/questions.jsonl does not exist" in done.error
    assert str(tmp_path) not in done.error  # no folder of the server's machine


def test_one_evaluation_at_a_time(registry: ConfigRegistry) -> None:
    release = threading.Event()

    def slow(cfg: Config, path: Path, name: str) -> Path:
        release.wait(10)
        return path.parent / f"run_{name}"

    jobs = EvaluationJobs(registry, slow)
    first = jobs.start(None, "a")
    with pytest.raises(ConflictError, match="one at a time"):
        jobs.start(None, "b")
    release.set()
    assert jobs.wait(first.job_id, 10).status == "succeeded"
    second = jobs.start(None, "b")
    assert jobs.wait(second.job_id, 10).run_id == "run_b"
    assert [j.job_id for j in jobs.list_all()] == ["job-0002", "job-0001"]


def test_evaluation_request_errors(registry: ConfigRegistry) -> None:
    jobs = EvaluationJobs(registry, fake_runner())
    with pytest.raises(ValueError, match="run name"):
        jobs.start(None, "../escape")
    with pytest.raises(NotFoundError):
        jobs.start("missing", "x")
    with pytest.raises(NotFoundError):
        jobs.get("job-9999")
    assert jobs.list_all() == []


def test_build_state_needs_api_section(served: Path) -> None:
    data = yaml.safe_load(served.read_text(encoding="utf-8"))
    del data["api"]
    served.write_text(yaml.safe_dump(data), encoding="utf-8")
    with pytest.raises(ValueError, match="api"):
        build_state(served)


def test_build_state(served: Path) -> None:
    state = build_state(served, FakeEncoder(), FakeScorer(), fake_runner())
    assert state.registry.served_name == "test"
    assert state.search.default_k == state.served.api.search_results  # type: ignore[union-attr]


def _ask_pool(folder: Path, generator: FakeGenerator | None) -> SearchPool:
    registry = ConfigRegistry(make_project(folder, generation=True))
    return SearchPool(registry, 2, FakeEncoder(), FakeScorer(), generator)


def test_ask_cites_the_passages_it_was_given(tmp_path: Path) -> None:
    fake = FakeGenerator()
    response = _ask_pool(tmp_path, fake).ask("annual leave days", None, "bm25")
    assert response.config == "test" and response.system == "bm25"
    assert response.answer.cited() == ["p3"]
    assert response.answer.context == [h.passage.passage_id for h in response.passages]
    assert [h.rank for h in response.passages] == list(range(1, len(response.passages) + 1))
    assert len(fake.requests) == 1


def test_ask_answers_a_cross_lingual_question_from_the_answers_language(tmp_path: Path) -> None:
    pool = _ask_pool(tmp_path, FakeGenerator())
    query = "annual leave إجازة سنوية"
    whole = pool.ask(query, None, "dense")
    assert whole.searched_lang is None
    assert {h.passage.lang for h in whole.passages} == {"ar", "en"}
    response = pool.ask(query, None, "dense", "ar_to_en")
    assert response.searched_lang == "en"
    assert {h.passage.lang for h in response.passages} == {"en"}
    assert response.answer.context == [h.passage.passage_id for h in response.passages]


def test_ask_abstention_is_returned_as_written(tmp_path: Path) -> None:
    response = _ask_pool(tmp_path, FakeGenerator()).ask("xyz qqq", None, None)
    assert response.answer.abstained and response.answer.claims == []
    assert response.system == "hybrid"  # the config's end-user system


def test_ask_needs_a_generation_section(registry: ConfigRegistry) -> None:
    with pytest.raises(ConflictError, match="generation"):
        SearchPool(registry, 2, FakeEncoder(), FakeScorer(), FakeGenerator()).ask("x", None, None)


@pytest.mark.parametrize(("query", "system"), [("   ", None), ("annual leave", "nope")])
def test_ask_refuses_blank_questions_and_unknown_systems(
    tmp_path: Path, query: str, system: str | None
) -> None:
    with pytest.raises(ValueError):
        _ask_pool(tmp_path, FakeGenerator()).ask(query, None, system)


def test_ask_without_key_and_cache_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(GenerationError):
        _ask_pool(tmp_path, None).ask("annual leave days", None, "bm25")
