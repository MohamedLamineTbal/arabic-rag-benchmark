"""End to end on the fixture PDFs: ingest, label, evaluate, check the run folder.

The questions below are test data for the pipeline, not benchmark questions:
the benchmark's questions are written by a person in data/qrels/questions.jsonl.
"""

import csv
import json
from pathlib import Path
from typing import Any

import pytest
import yaml
from typer.testing import CliRunner

from arag.cli import app
from arag.config import Config, load_config
from arag.eval.judge import read_judgments
from arag.eval.runner import QuestionsError, evaluate
from arag.generate.run import read_answers
from arag.ingest.pipeline import ingest_all
from arag.passages import Passage
from tests.conftest import PROJECT_ROOT, default_config_dict, write_config
from tests.generate.helpers import FakeGenerator
from tests.ingest.test_pipeline import install_fixture_documents
from tests.retrievers.helpers import FakeEncoder, FakeScorer


def _small_chunk_config(tmp_path: Path, systems: list[dict[str, Any]] | None = None) -> Path:
    data = default_config_dict()
    data["chunking"].update({"target_words": 14, "overlap_words": 0})
    data["language"]["min_words"] = 3
    data["evaluation"]["bootstrap_samples"] = 200
    if systems is not None:
        data["evaluation"]["systems"] = systems
        data.pop("app")
    return write_config(tmp_path, data)


def _passage_with(passages: list[Passage], phrase: str) -> str:
    return next(p.passage_id for p in passages if phrase in p.text)


def _write_questions(cfg: Config, passages: list[Passage]) -> None:
    leave_ar = _passage_with(passages, "إجازة سنوية")
    data_ar = _passage_with(passages, "البيانات الشخصية")
    rows = [
        {"qid": "t1", "question": "كم مدة الإجازة السنوية", "category": "simple_ar",
         "relevant": [leave_ar]},
        {"qid": "t2", "question": "اجازة سنوية", "category": "spelling_variant",
         "relevant": [leave_ar]},
        {"qid": "t3", "question": "annual leave days", "category": "en_to_ar",
         "relevant": [leave_ar]},
        {"qid": "t4", "question": "حماية البيانات الشخصية للعملاء", "category": "simple_ar",
         "relevant": [data_ar]},
        {"qid": "t5", "question": "سعر سهم الشركة في البورصة", "category": "no_answer",
         "relevant": []},
    ]  # fmt: skip
    cfg.paths.qrels_path.parent.mkdir(parents=True, exist_ok=True)
    cfg.paths.qrels_path.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8"
    )


def test_full_pipeline_writes_a_complete_run(tmp_path: Path) -> None:
    config_path = _small_chunk_config(tmp_path)
    cfg = load_config(config_path)
    install_fixture_documents(cfg)
    passages, _ = ingest_all(cfg)
    _write_questions(cfg, passages)
    cfg.paths.failure_causes_path.write_text(
        json.dumps(
            {"qid": "t1", "system": "bm25", "cause": "normalization",
             "note": "the article ال is not stripped"},
            ensure_ascii=False,
        ) + "\n",
        encoding="utf-8",
    )  # fmt: skip

    run_dir = evaluate(cfg, config_path, "e2e", encoder=FakeEncoder(), scorer=FakeScorer())

    assert {p.name for p in run_dir.iterdir()} == {
        "run.json", "config.yaml", "metrics.json", "per_query.csv", "summary.md", "failures.md",
        "failures.jsonl",
    }  # fmt: skip
    assert (run_dir / "config.yaml").read_bytes() == config_path.read_bytes()
    metrics = json.loads((run_dir / "metrics.json").read_text(encoding="utf-8"))
    assert metrics["n_questions"] == 5
    assert metrics["n_answerable"] == 4
    assert set(metrics["systems"]) == {"bm25", "dense", "hybrid", "hybrid_rerank"}
    assert set(metrics["comparisons_vs_baseline"]) == {"dense", "hybrid", "hybrid_rerank"}
    bm25 = metrics["systems"]["bm25"]
    assert set(bm25["per_category"]) == {"simple_ar", "spelling_variant", "en_to_ar"}

    with (run_dir / "per_query.csv").open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    bm25_rank = {r["qid"]: r["first_relevant_rank"] for r in rows if r["system"] == "bm25"}
    # Known BM25 failure kept on purpose: the question writes الإجازة السنوية with the
    # article "ال", the passage إجازة سنوية without it, and there is no Arabic stemming.
    assert bm25_rank["t1"] == ""
    assert bm25_rank["t2"] == bm25_rank["t4"] == "1"
    # t3 is English, answered in Arabic: it searches only Arabic passages, where BM25
    # shares no word with it.
    assert bm25_rank["t3"] == ""
    assert bm25["overall"]["hit@10"]["mean"] == 0.5
    assert len(rows) == 4 * 5  # every system, every question, no_answer included
    no_answer = [r for r in rows if r["category"] == "no_answer"]
    assert all(r["recall@5"] == "" for r in no_answer)
    assert "Overall" in (run_dir / "summary.md").read_text(encoding="utf-8")

    # bm25 misses t1 and t3 in the top 10; only t1's cause was confirmed by a person.
    assert metrics["failures"]["counts"]["bm25"]["confirmed"] == {
        "normalization": 1, "unconfirmed": 1
    }  # fmt: skip
    assert metrics["failures"]["confirmed_but_found"] == []
    report = (run_dir / "failures.md").read_text(encoding="utf-8")
    assert "### bm25 · t1 · simple_ar" in report
    assert "normalization the article ال is not stripped" in report
    records = [
        json.loads(line)
        for line in (run_dir / "failures.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    missed = sum(int(c) for c in metrics["failures"]["counts"]["bm25"]["confirmed"].values())
    assert len([r for r in records if r["system"] == "bm25"]) == missed
    t1 = next(r for r in records if (r["system"], r["qid"]) == ("bm25", "t1"))
    assert t1["confirmed_cause"] == "normalization" and t1["category"] == "simple_ar"
    assert t1["retrieved"][0]["rank"] == 1 and t1["expected"]


def test_runs_are_never_overwritten(tmp_path: Path) -> None:
    config_path = _small_chunk_config(tmp_path, [{"name": "bm25", "retriever": "bm25"}])
    cfg = load_config(config_path)
    install_fixture_documents(cfg)
    passages, _ = ingest_all(cfg)
    _write_questions(cfg, passages)
    first = evaluate(cfg, config_path, "same")
    second = evaluate(cfg, config_path, "same2")
    assert first != second
    assert first.exists()


def test_invalid_questions_stop_the_run(tmp_path: Path) -> None:
    config_path = _small_chunk_config(tmp_path, [{"name": "bm25", "retriever": "bm25"}])
    cfg = load_config(config_path)
    install_fixture_documents(cfg)
    ingest_all(cfg)
    cfg.paths.qrels_path.parent.mkdir(parents=True, exist_ok=True)
    cfg.paths.qrels_path.write_text(
        '{"qid": "x", "question": "q", "category": "simple_ar", "relevant": ["missing"]}\n',
        encoding="utf-8",
    )
    with pytest.raises(QuestionsError, match="unknown passage ids"):
        evaluate(cfg, config_path, "bad")
    assert not cfg.paths.results_dir.exists() or not any(cfg.paths.results_dir.iterdir())


def test_cli_from_download_folder_to_results(tmp_path: Path) -> None:
    systems = [
        {"name": "bm25", "retriever": "bm25"},
        {"name": "bm25_no_alef", "retriever": "bm25", "normalization": {"alef": False}},
    ]
    config_path = _small_chunk_config(tmp_path, systems)
    cfg = load_config(config_path)
    install_fixture_documents(cfg)
    runner = CliRunner()
    c = ["--config", str(config_path)]

    assert runner.invoke(app, ["ingest", *c]).exit_code == 0
    passages, _ = ingest_all(cfg)
    _write_questions(cfg, passages)
    result = runner.invoke(app, ["validate-questions", *c])
    assert result.exit_code == 0, result.output
    assert "5 questions, 0 confirmed failure causes: valid" in result.output

    result = runner.invoke(app, ["search", *c, "الإجازة السنوية", "--k", "2"])
    assert result.exit_code == 0
    assert "#1 " in result.output

    result = runner.invoke(app, ["evaluate", *c, "--name", "cli"])
    assert result.exit_code == 0, result.output
    assert "bm25_no_alef" in result.output
    assert "results ->" in result.output


def test_labels_carry_over_to_another_chunking(tmp_path: Path) -> None:
    """Questions labelled on 14-word chunks are scored on 8-word chunks by text overlap."""
    bm25_only = [{"name": "bm25", "retriever": "bm25"}]
    label_cfg = load_config(_small_chunk_config(tmp_path, bm25_only))
    install_fixture_documents(label_cfg)
    label_passages, _ = ingest_all(label_cfg)
    _write_questions(label_cfg, label_passages)

    data = yaml.safe_load(_small_chunk_config(tmp_path, bm25_only).read_text(encoding="utf-8"))
    data["evaluation"]["labels"] = {"chunking": dict(data["chunking"]), "min_overlap": 0.5}
    data["chunking"].update({"target_words": 8})
    config_path = write_config(tmp_path, data)
    cfg = load_config(config_path)
    passages, _ = ingest_all(cfg)
    assert {p.passage_id for p in passages} != {p.passage_id for p in label_passages}

    run_dir = evaluate(cfg, config_path, "rechunked")
    metrics = json.loads((run_dir / "metrics.json").read_text(encoding="utf-8"))
    labels = metrics["labels"]
    assert labels["mapped_by_overlap"] is True
    assert labels["chunking"] != labels["evaluated_chunking"]
    assert labels["unmapped"] == []
    bm25 = metrics["systems"]["bm25"]["overall"]
    assert bm25["hit@10"]["mean"] > 0  # labelled answers are still found on new chunks
    with (run_dir / "per_query.csv").open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 5
    assert rows[0]["relevant"] in {p.passage_id for p in label_passages}


def test_missing_label_chunking_stops_the_run(tmp_path: Path) -> None:
    data = default_config_dict()
    data["evaluation"]["systems"] = [{"name": "bm25", "retriever": "bm25"}]
    data["evaluation"]["baseline"] = "bm25"
    data.pop("app")
    data["evaluation"]["labels"] = {"chunking": dict(data["chunking"]), "min_overlap": 0.5}
    data["chunking"].update({"target_words": 100})
    config_path = write_config(tmp_path, data)
    cfg = load_config(config_path)
    install_fixture_documents(cfg)
    ingest_all(cfg)
    with pytest.raises(FileNotFoundError, match="labels refer to that chunking"):
        evaluate(cfg, config_path, "x")


def test_invalid_failure_causes_stop_the_run(tmp_path: Path) -> None:
    config_path = _small_chunk_config(tmp_path, [{"name": "bm25", "retriever": "bm25"}])
    cfg = load_config(config_path)
    install_fixture_documents(cfg)
    passages, _ = ingest_all(cfg)
    _write_questions(cfg, passages)
    cfg.paths.failure_causes_path.write_text(
        '{"qid": "t5", "system": "bm25", "cause": "semantics"}\n', encoding="utf-8"
    )
    with pytest.raises(QuestionsError, match="no_answer"):
        evaluate(cfg, config_path, "bad")


def _generation_config(tmp_path: Path, judge: bool = False) -> Path:
    data = yaml.safe_load(
        _small_chunk_config(tmp_path, [{"name": "bm25", "retriever": "bm25"}]).read_text(
            encoding="utf-8"
        )
    )
    data["generation"] = yaml.safe_load(
        (PROJECT_ROOT / "configs" / "generation.yaml").read_text(encoding="utf-8")
    )["generation"]
    data["generation"]["systems"] = ["bm25"]
    data["generation"]["prompt_file"] = str(PROJECT_ROOT / "prompts" / "answer_v1.yaml")
    if judge:
        prompt = str(PROJECT_ROOT / "prompts" / "judge_v1.yaml")
        data["generation"]["judge"]["prompt_file"] = prompt
    else:
        data["generation"].pop("judge")
    return write_config(tmp_path, data)


def test_run_with_generation_writes_cited_answers(tmp_path: Path) -> None:
    config_path = _generation_config(tmp_path)
    cfg = load_config(config_path)
    install_fixture_documents(cfg)
    passages, _ = ingest_all(cfg)
    _write_questions(cfg, passages)
    fake = FakeGenerator()

    run_dir = evaluate(cfg, config_path, "gen", generator=fake)

    answers = read_answers(run_dir / "answers.jsonl")
    assert [a.qid for a in answers] == ["t1", "t2", "t3", "t4", "t5"]
    assert len(fake.requests) == 5  # no_answer questions are asked too
    by_qid = {a.qid: a for a in answers}
    assert by_qid["t5"].abstained
    assert by_qid["t4"].answered
    assert all(len(a.context) <= 5 for a in answers)  # generation.k
    metrics = json.loads((run_dir / "metrics.json").read_text(encoding="utf-8"))
    gen = metrics["generation"]
    assert gen["model"] == "openai/gpt-oss-120b"  # the model id in configs/generation.yaml
    assert gen["served_by"] == ["fake-llm-served"]
    assert gen["prompt_version"] == ["answer-v1"]
    assert gen["counts"]["bm25"]["questions"] == 5
    assert "## Answers" in (run_dir / "summary.md").read_text(encoding="utf-8")

    # A second run reuses every cached reply.
    again = evaluate(cfg, config_path, "gen2", generator=fake)
    assert len(fake.requests) == 5
    assert all(a.cached for a in read_answers(again / "answers.jsonl"))


def test_cli_ask_answers_with_sources(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config_path = _generation_config(tmp_path)
    cfg = load_config(config_path)
    install_fixture_documents(cfg)
    ingest_all(cfg)
    fake = FakeGenerator()
    monkeypatch.setattr("arag.cli.make_generator", lambda settings: fake)
    runner = CliRunner()

    result = runner.invoke(app, ["ask", "--config", str(config_path), "annual leave days"])
    assert result.exit_code == 0, result.output
    assert "fact [" in result.output
    assert "Sources:" in result.output
    assert "fake-llm-served · prompt answer-v1 · system bm25" in result.output

    result = runner.invoke(app, ["ask", "--config", str(config_path), "سعر سهم الشركة"])
    assert "لا تتضمن الوثائق إجابة" in result.output

    result = runner.invoke(app, ["ask", "--config", str(config_path), "x", "--system", "nope"])
    assert result.exit_code == 1
    assert "unknown system" in result.output


def test_cli_ask_needs_a_generation_section(tmp_path: Path) -> None:
    config_path = _small_chunk_config(tmp_path, [{"name": "bm25", "retriever": "bm25"}])
    result = CliRunner().invoke(app, ["ask", "--config", str(config_path), "q"])
    assert result.exit_code == 1
    assert "no `generation` section" in result.output


def test_run_with_judge_reports_answer_quality(tmp_path: Path) -> None:
    config_path = _generation_config(tmp_path, judge=True)
    cfg = load_config(config_path)
    install_fixture_documents(cfg)
    passages, _ = ingest_all(cfg)
    _write_questions(cfg, passages)
    rows = [json.loads(line) for line in cfg.paths.qrels_path.read_text("utf-8").splitlines()]
    rows[3]["answer"] = "البيانات الشخصية محمية"  # test data: a reference answer for t4
    cfg.paths.qrels_path.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8"
    )
    judge = FakeGenerator(lambda r: {"reason": "fake", "verdict": True}, name="judge")

    run_dir = evaluate(cfg, config_path, "judged", generator=FakeGenerator(), judge=judge)

    assert {"answers.jsonl", "answer_scores.csv", "judgments.jsonl"} <= {
        p.name for p in run_dir.iterdir()
    }
    metrics = json.loads((run_dir / "metrics.json").read_text(encoding="utf-8"))
    quality = metrics["generation"]["quality"]
    assert quality["metrics"] == [
        "abstention_accuracy", "citation_precision", "citation_recall", "faithfulness",
        "correctness",
    ]  # fmt: skip
    overall = quality["systems"]["bm25"]["overall"]
    assert overall["abstention_accuracy"]["n"] == 5
    assert overall["correctness"]["n"] == 1  # only t4 has a reference answer
    no_answer = quality["systems"]["bm25"]["per_category"]["no_answer"]
    assert no_answer["abstention_accuracy"]["mean"] == 1.0  # t5 abstained
    decisions = metrics["generation"]["judge"]["decisions"]
    assert decisions["correctness"]["judge"] + decisions["correctness"]["rule"] == 1
    summary = (run_dir / "summary.md").read_text(encoding="utf-8")
    assert "## Answer quality" in summary
    assert "### bm25 per category" in summary
    judged = read_judgments(run_dir / "judgments.jsonl")
    assert {j.metric for j in judged} == {"faithfulness", "correctness"}
    agreement = metrics["generation"]["judge"]["agreement"]
    assert agreement["labels"] == 0  # reported even before anyone has labelled
    assert "### Judge agreement with human labels" in summary


def test_judge_labelling_round_trip(tmp_path: Path) -> None:
    """Sample decisions, label them as a person would, and measure agreement."""
    config_path = _generation_config(tmp_path, judge=True)
    cfg = load_config(config_path)
    install_fixture_documents(cfg)
    passages, _ = ingest_all(cfg)
    _write_questions(cfg, passages)
    judge = FakeGenerator(lambda r: {"reason": "fake", "verdict": True}, name="judge")
    run_dir = evaluate(cfg, config_path, "judged", generator=FakeGenerator(), judge=judge)
    runner = CliRunner()
    c = ["--config", str(config_path), "--run", run_dir.name]

    result = runner.invoke(app, ["judge-sample", *c])
    assert result.exit_code == 0, result.output
    sheet = cfg.paths.processed_dir / "judge_samples" / f"{run_dir.name}.jsonl"
    rows = [json.loads(line) for line in sheet.read_text(encoding="utf-8").splitlines()]
    assert rows and all(r["label"] is None and "verdict" not in r for r in rows)
    assert runner.invoke(app, ["judge-sample", *c]).exit_code == 1  # never overwritten

    assert cfg.generation is not None and cfg.generation.judge is not None
    labels_path = cfg.generation.judge.labels_path
    filled = [{**r, "label": i % 2 == 0} for i, r in enumerate(rows)]  # stands in for a person
    labels_path.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in filled), encoding="utf-8"
    )
    assert (
        "human labels of judge decisions: valid"
        in runner.invoke(app, ["validate-questions", "--config", str(config_path)]).output
    )

    result = runner.invoke(app, ["judge-agreement", *c])
    assert result.exit_code == 0, result.output
    assert f"{len(rows)} human labels, 0 of them for decisions not in this run" in result.output

    again = evaluate(cfg, config_path, "judged2", generator=FakeGenerator(), judge=judge)
    metrics = json.loads((again / "metrics.json").read_text(encoding="utf-8"))
    faith = metrics["generation"]["judge"]["agreement"]["metrics"]["faithfulness"]
    assert faith["overall"]["n"] == sum(r["metric"] == "faithfulness" for r in rows)

    labels_path.write_text('{"decision_id": "x", "metric": "faithfulness"}\n', encoding="utf-8")
    with pytest.raises(QuestionsError, match="is invalid"):
        evaluate(cfg, config_path, "bad", generator=FakeGenerator(), judge=judge)
    assert runner.invoke(app, ["judge-agreement", *c]).exit_code == 1


def test_judge_commands_need_a_judged_run(tmp_path: Path) -> None:
    runner = CliRunner()
    plain = _small_chunk_config(tmp_path, [{"name": "bm25", "retriever": "bm25"}])
    result = runner.invoke(app, ["judge-sample", "--config", str(plain), "--run", "x"])
    assert result.exit_code == 2
    judged = _generation_config(tmp_path, judge=True)
    result = runner.invoke(app, ["judge-agreement", "--config", str(judged), "--run", "nope"])
    assert result.exit_code == 1
    assert "no judgments.jsonl" in result.output


def test_cross_lingual_gap_on_twin_pairs(tmp_path: Path) -> None:
    """Twin pairs are compared per direction; the gap is cross-lingual minus twin."""
    config_path = _small_chunk_config(tmp_path, [{"name": "bm25", "retriever": "bm25"}])
    cfg = load_config(config_path)
    install_fixture_documents(cfg)
    passages, _ = ingest_all(cfg)
    probation_ar = _passage_with(passages, "فترة التجربة")
    probation_en = _passage_with(passages, "probation period")
    data_ar = _passage_with(passages, "البيانات الشخصية للعملاء")
    ramadan_ar = _passage_with(passages, "شهر رمضان")
    rows = [
        {"qid": "s1", "question": "مدة فترة التجربة", "category": "simple_ar",
         "relevant": [probation_ar]},
        {"qid": "x1", "question": "مدة فترة التجربة", "category": "ar_to_en",
         "relevant": [probation_en], "pair": "s1"},
        {"qid": "s2", "question": "البيانات الشخصية للعملاء", "category": "simple_ar",
         "relevant": [data_ar], "pair": "x2"},
        {"qid": "x2", "question": "customer personal data", "category": "en_to_ar",
         "relevant": [data_ar], "pair": "s2"},
        {"qid": "x3", "question": "working hours in Ramadan", "category": "en_to_ar",
         "relevant": [ramadan_ar]},
    ]  # fmt: skip
    cfg.paths.qrels_path.parent.mkdir(parents=True, exist_ok=True)
    cfg.paths.qrels_path.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8"
    )

    run_dir = evaluate(cfg, config_path, "gap")

    metrics = json.loads((run_dir / "metrics.json").read_text(encoding="utf-8"))
    gap = metrics["cross_lingual_gap"]
    assert gap["pairs"] == {"ar_to_en": 1, "en_to_ar": 1}
    assert gap["unpaired"] == {"ar_to_en": 0, "en_to_ar": 1}
    with (run_dir / "per_query.csv").open(encoding="utf-8") as f:
        hit = {r["qid"]: float(r["hit@10"]) for r in csv.DictReader(f)}
    bm25 = gap["systems"]["bm25"]
    for direction, cross, twin in [("ar_to_en", "x1", "s1"), ("en_to_ar", "x2", "s2")]:
        result = bm25[direction]["metrics"]["hit@10"]
        assert bm25[direction]["n_pairs"] == 1
        assert result["same_language"]["mean"] == hit[twin]
        assert result["cross_lingual"]["mean"] == hit[cross]
        assert result["gap"]["mean"] == hit[cross] - hit[twin]
    # BM25 shares no words across languages: both twins found, both cross-lingual missed.
    assert hit == {"s1": 1.0, "x1": 0.0, "s2": 1.0, "x2": 0.0, "x3": 0.0}
    summary = (run_dir / "summary.md").read_text(encoding="utf-8")
    assert "Pairs: ar→en 1 (0 unpaired, not compared), en→ar 1 (1 unpaired" in summary
    assert "| bm25 | en→ar | 1 | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] " in summary


def test_a_pair_naming_no_question_stops_the_run(tmp_path: Path) -> None:
    config_path = _small_chunk_config(tmp_path, [{"name": "bm25", "retriever": "bm25"}])
    cfg = load_config(config_path)
    install_fixture_documents(cfg)
    passages, _ = ingest_all(cfg)
    row = {"qid": "x1", "question": "annual leave", "category": "en_to_ar",
           "relevant": [_passage_with(passages, "إجازة سنوية")], "pair": "s9"}  # fmt: skip
    cfg.paths.qrels_path.parent.mkdir(parents=True, exist_ok=True)
    cfg.paths.qrels_path.write_text(json.dumps(row, ensure_ascii=False) + "\n", encoding="utf-8")
    with pytest.raises(QuestionsError, match="pair 's9' is not a question in the file"):
        evaluate(cfg, config_path, "bad")
