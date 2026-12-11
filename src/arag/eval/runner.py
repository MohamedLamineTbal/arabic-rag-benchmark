"""Run an evaluation: every system on every question, saved to results/<run_id>/."""

import csv
import json
import logging
import shutil
import time
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

import numpy as np

from arag.config import Config
from arag.eval.agreement import judge_agreement, load_human_labels
from arag.eval.answer_eval import (
    judge_counts,
    score_answers,
    summarize_answer_scores,
    write_answer_scores,
)
from arag.eval.bootstrap import Interval, bootstrap_mean, excludes_zero, paired_bootstrap_diff
from arag.eval.crosslingual import (
    cross_lingual_gaps,
    off_corpus_labels,
    target_corpus,
    target_language,
)
from arag.eval.failures import (
    Failure,
    FailureCause,
    cause_counts,
    cause_hints,
    check_failure_causes,
    is_miss,
    load_failure_causes,
    render_failures,
    stale_causes,
    write_failure_records,
)
from arag.eval.judge import Judge, Judgment, write_judgments
from arag.eval.labels import map_relevance
from arag.eval.metrics import Relevant, as_groups, first_relevant_rank, query_metrics
from arag.eval.qrels import (
    CATEGORIES,
    CROSS_LINGUAL,
    Question,
    check_questions,
    load_questions,
    twin_pairs,
)
from arag.eval.report import render_summary
from arag.generate.answer import Answer
from arag.generate.llm import Generator, make_generator
from arag.generate.run import answer_counts, generate_run_answers, write_answers
from arag.ingest.extract import file_sha256
from arag.ingest.pipeline import passages_path
from arag.passages import Passage, read_passages
from arag.retrievers.base import Retriever
from arag.retrievers.dense import Encoder
from arag.retrievers.factory import build_retriever, shared_encoders, shared_scorer
from arag.retrievers.rerank import Scorer
from arag.runs import create_run_dir, make_run_id, seed_everything

logger = logging.getLogger(__name__)

TOP_SHOWN = 5


class QuestionsError(ValueError):
    """The questions file is missing or has problems; evaluation does not start."""


@dataclass
class QueryResult:
    """What one system returned for one question, and how it scored."""

    system: str
    question: Question
    ranked: list[str]
    latency_ms: float
    metrics: dict[str, float] = field(default_factory=dict)


def load_checked_questions(cfg: Config, passages: list[Passage]) -> list[Question]:
    """Load the questions and stop with every problem listed if any is found.

    Raises:
        QuestionsError: when the file is missing, empty or invalid.
    """
    path = cfg.paths.qrels_path
    if not path.is_file():
        raise QuestionsError(f"{path} does not exist; questions are written by a person")
    questions, problems = load_questions(path)
    problems += check_questions(questions, {p.passage_id for p in passages})
    if problems:
        raise QuestionsError("\n".join(problems))
    if not questions:
        raise QuestionsError(f"{path} has no questions")
    return questions


@dataclass
class Labels:
    """The relevance used for scoring, and the passages the labels refer to."""

    relevance: dict[str, Relevant]
    passages: dict[str, Passage]
    chunking: str
    mapped: bool
    unmapped: list[str] = field(default_factory=list)


def resolve_labels(cfg: Config, passages: list[Passage]) -> tuple[list[Question], Labels]:
    """Load the questions and the relevance to score them with.

    When the labels were written on another chunking (`evaluation.labels`), each
    labelled passage is mapped to the overlapping passages of this chunking.

    Raises:
        QuestionsError: when the questions file is missing or invalid.
        FileNotFoundError: when the labels' chunking has not been ingested.
    """
    settings = cfg.evaluation.labels
    if settings is None or settings.chunking == cfg.chunking:
        questions = load_checked_questions(cfg, passages)
        relevance: dict[str, Relevant] = {q.qid: set(q.relevant) for q in questions}
        by_id = {p.passage_id: p for p in passages}
        return questions, Labels(relevance, by_id, cfg.chunking.tag(), mapped=False)
    label_file = passages_path(cfg, settings.chunking)
    if not label_file.is_file():
        raise FileNotFoundError(
            f"{label_file} not found; the labels refer to that chunking, so ingest it "
            "first (e.g. `arag ingest -c configs/default.yaml`)"
        )
    label_passages = read_passages(label_file)
    questions = load_checked_questions(cfg, label_passages)
    groups, unmapped = map_relevance(questions, label_passages, passages, settings.min_overlap)
    if unmapped:
        logger.warning("%d labelled passages overlap no passage enough", len(unmapped))
    labels = Labels(
        {qid: g for qid, g in groups.items()},
        {p.passage_id: p for p in label_passages},
        settings.chunking.tag(),
        mapped=True,
        unmapped=unmapped,
    )
    return questions, labels


def load_checked_causes(
    cfg: Config, questions: list[Question]
) -> dict[tuple[str, str], FailureCause]:
    """Load the human-confirmed failure causes, or raise QuestionsError if invalid."""
    causes, problems = load_failure_causes(cfg.paths.failure_causes_path)
    problems += check_failure_causes(causes, questions)
    if problems:
        path = cfg.paths.failure_causes_path
        raise QuestionsError(f"{path} is invalid:\n" + "\n".join(problems))
    return causes


def collect_failures(
    results: dict[str, list[QueryResult]],
    labels: Labels,
    passages: dict[str, Passage],
    cfg: Config,
    causes: dict[tuple[str, str], FailureCause],
) -> list[Failure]:
    """Return every system's misses on answerable questions, with cause hints."""
    settings = cfg.evaluation.failures
    norms = {s.name: cfg.normalization_for(s) for s in cfg.evaluation.systems}
    failures = []
    for system, rows in results.items():
        for r in rows:
            q = r.question
            relevant = labels.relevance.get(q.qid, set())
            if q.category == "no_answer" or not is_miss(r.ranked, relevant, settings.k):
                continue
            expected = [labels.passages[pid] for pid in q.relevant]
            hints = cause_hints(
                q,
                expected,
                all(as_groups(relevant)),
                norms[system],
                settings.low_coverage,
                cfg.language.mixed_min_share,
            )
            retrieved = [passages[pid] for pid in r.ranked[:TOP_SHOWN]]
            failures.append(
                Failure(system, q, expected, retrieved, hints, causes.get((q.qid, system)))
            )
    return failures


def run_system(
    name: str,
    retriever: Retriever,
    questions: list[Question],
    relevance: dict[str, Relevant],
    top_k: int,
    ks: list[int],
    targeted: Mapping[str, Retriever] | None = None,
) -> list[QueryResult]:
    """Search every question and score the answerable ones.

    Args:
        name: the system's name.
        retriever: the built retriever.
        questions: all questions, including no_answer ones.
        relevance: what counts as relevant, per answerable question id.
        top_k: how many passages to retrieve.
        ks: cut-offs to score.
        targeted: the same system indexed on one language's passages, by language;
            cross-lingual questions search the one for their answer's language.

    Returns:
        One result per question, in question order.
    """
    results = []
    for q in questions:
        lang = target_language(q.category)
        searcher = (targeted or {}).get(lang, retriever) if lang else retriever
        start = time.perf_counter()
        hits = searcher.search(q.question, top_k)
        latency = (time.perf_counter() - start) * 1000.0
        ranked = [h.passage_id for h in hits]
        scores = query_metrics(ranked, relevance[q.qid], ks) if q.relevant else {}
        results.append(QueryResult(name, q, ranked, latency, scores))
    return results


def _interval_dict(interval: Interval) -> dict[str, float | int]:
    return asdict(interval)


def summarize(results: dict[str, list[QueryResult]], cfg: Config) -> dict[str, object]:
    """Aggregate per-query results into intervals per system, category, comparison and pair.

    Every interval uses a generator freshly seeded from the config, so a number
    does not change when systems are added or reordered.

    Args:
        results: per-query results keyed by system name.
        cfg: the experiment config.

    Returns:
        A JSON-ready summary.
    """
    ev = cfg.evaluation

    def rng() -> np.random.Generator:
        return np.random.default_rng(cfg.seed)

    def interval(values: list[float]) -> dict[str, float | int]:
        return _interval_dict(bootstrap_mean(values, ev.bootstrap_samples, ev.confidence, rng()))

    systems: dict[str, object] = {}
    for name, rows in results.items():
        answerable = [r for r in rows if r.metrics]
        metric_names = list(answerable[0].metrics) if answerable else []
        per_category = {
            cat: {
                m: interval([r.metrics[m] for r in answerable if r.question.category == cat])
                for m in metric_names
            }
            for cat in CATEGORIES
            if any(r.question.category == cat for r in answerable)
        }
        latencies = [r.latency_ms for r in rows]
        systems[name] = {
            "overall": {m: interval([r.metrics[m] for r in answerable]) for m in metric_names},
            "per_category": per_category,
            "latency_ms": {
                "mean": float(np.mean(latencies)),
                "p95": float(np.percentile(latencies, 95)),
            },
        }

    comparisons: dict[str, object] = {}
    base = [r for r in results[ev.baseline] if r.metrics]
    for name, rows in results.items():
        if name == ev.baseline:
            continue
        other = [r for r in rows if r.metrics]
        by_metric = {}
        for m in base[0].metrics if base else []:
            diff = paired_bootstrap_diff(
                [r.metrics[m] for r in base],
                [r.metrics[m] for r in other],
                ev.bootstrap_samples,
                ev.confidence,
                rng(),
            )
            by_metric[m] = {**_interval_dict(diff), "ci_excludes_zero": excludes_zero(diff)}
        comparisons[name] = by_metric

    questions = next(iter(results.values()))
    pairs = twin_pairs([r.question for r in questions])
    paired = {qid for direction in pairs.values() for pair in direction for qid in pair}
    cross_lingual_gap = {
        "pairs": {d: len(p) for d, p in pairs.items()},
        "unpaired": {
            d: sum(
                1 for r in questions if r.question.category == d and r.question.qid not in paired
            )
            for d in CROSS_LINGUAL
        },
        "systems": {
            name: cross_lingual_gaps(
                {r.question.qid: r.metrics for r in rows if r.metrics},
                pairs,
                ev.bootstrap_samples,
                ev.confidence,
                cfg.seed,
            )
            for name, rows in results.items()
        },
    }
    return {
        "n_questions": len(questions),
        "n_answerable": sum(1 for r in questions if r.question.relevant),
        "category_counts": {
            cat: sum(1 for r in questions if r.question.category == cat) for cat in CATEGORIES
        },
        "baseline": ev.baseline,
        "headline_metric": ev.headline_metric,
        "confidence": ev.confidence,
        "bootstrap_samples": ev.bootstrap_samples,
        "systems": systems,
        "comparisons_vs_baseline": comparisons,
        "cross_lingual_gap": cross_lingual_gap,
    }


def write_per_query(
    path: Path,
    results: dict[str, list[QueryResult]],
    passages: dict[str, Passage],
    labels: Labels,
) -> None:
    """Write one CSV row per system and question, with what was retrieved and why it may fail.

    Rows are never dropped: no_answer questions and misses are kept. `relevant` lists the
    labelled passage ids, from the labels' chunking.
    """
    metric_names = sorted({m for rows in results.values() for r in rows for m in r.metrics})
    columns = [
        "system", "qid", "category", "question", "relevant", "first_relevant_rank",
        "top_hits", "top1_lang", "top1_flags", "relevant_langs", "relevant_flags",
        "latency_ms", *metric_names,
    ]  # fmt: skip
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        for rows in results.values():
            for r in rows:
                relevant = [labels.passages[pid] for pid in r.question.relevant]
                top1 = passages[r.ranked[0]] if r.ranked else None
                wanted = labels.relevance.get(r.question.qid, set())
                rank = first_relevant_rank(r.ranked, wanted)
                writer.writerow(
                    {
                        "system": r.system,
                        "qid": r.question.qid,
                        "category": r.question.category,
                        "question": r.question.question,
                        "relevant": " ".join(r.question.relevant),
                        "first_relevant_rank": "" if rank is None else rank,
                        "top_hits": " ".join(r.ranked[:TOP_SHOWN]),
                        "top1_lang": top1.lang if top1 else "",
                        "top1_flags": " ".join(top1.flags) if top1 else "",
                        "relevant_langs": " ".join(sorted({p.lang for p in relevant})),
                        "relevant_flags": " ".join(sorted({f for p in relevant for f in p.flags})),
                        "latency_ms": f"{r.latency_ms:.2f}",
                        **{m: f"{r.metrics[m]:.6f}" for m in r.metrics},
                    }
                )


def generation_summary(cfg: Config, answers: dict[str, list[Answer]]) -> dict[str, object]:
    """Return the generation settings and answer counts per system, for metrics.json."""
    gen = cfg.generation
    if gen is None:
        raise ValueError("the config has no generation section")
    served = sorted({a.model for rows in answers.values() for a in rows})
    versions = sorted({a.prompt_version for rows in answers.values() for a in rows})
    return {
        "model": gen.llm.model,
        "served_by": served,
        "effort": gen.llm.effort,
        "prompt_version": versions,
        "k": gen.k,
        "systems": list(gen.systems),
        "baseline": gen.systems[0],
        "counts": {s: answer_counts(rows) for s, rows in answers.items()},
    }


def evaluate(
    cfg: Config,
    config_path: Path,
    name: str,
    encoder: Encoder | None = None,
    scorer: Scorer | None = None,
    generator: Generator | None = None,
    judge: Generator | None = None,
) -> Path:
    """Evaluate every configured system and write the run folder.

    Args:
        cfg: the loaded config.
        config_path: the YAML file, copied into the run folder unchanged.
        name: a short name for the run id.
        encoder: embedding model override (tests pass a fake).
        scorer: cross-encoder override (tests pass a fake).
        generator: language model override (tests pass a fake); used only when the
            config has a `generation` section.
        judge: judge model override (tests pass a fake); used only when the config
            has a `generation.judge` section.

    Returns:
        The run folder with run.json, config.yaml, metrics.json, per_query.csv,
        summary.md and failures.md; with generation also answers.jsonl and
        answer_scores.csv, and judgments.jsonl when a judge is configured.

    Raises:
        QuestionsError: when the questions or failure-causes file is missing or invalid.
        FileNotFoundError: when ingestion has not been run, for this chunking or the
            labels' chunking.
    """
    seed_everything(cfg.seed)
    passages_file = passages_path(cfg)
    if not passages_file.is_file():
        raise FileNotFoundError(f"{passages_file} not found; run `arag ingest` first")
    passages = read_passages(passages_file)
    questions, labels = resolve_labels(cfg, passages)
    causes = load_checked_causes(cfg, questions)
    langs = {p.passage_id: p.lang for p in passages}
    off_corpus = off_corpus_labels(
        (
            (q.qid, q.category, sorted(set().union(*as_groups(labels.relevance.get(q.qid, set())))))
            for q in questions
        ),
        langs,
    )
    if off_corpus:
        raise QuestionsError(
            "cross-lingual labels outside their search corpus:\n" + "\n".join(off_corpus)
        )
    targets = sorted({lang for q in questions if (lang := target_language(q.category))})

    # Models are loaded before any timing; a passed encoder (tests) serves every system.
    encoders = encoder if encoder is not None else shared_encoders(cfg.evaluation.systems, cfg)
    if scorer is None:
        scorer = shared_scorer(cfg.evaluation.systems, cfg)
    results: dict[str, list[QueryResult]] = {}
    index_seconds: dict[str, float] = {}
    for system in cfg.evaluation.systems:
        start = time.perf_counter()
        retriever = build_retriever(system, passages, cfg, encoders, scorer)
        targeted = {
            lang: build_retriever(system, target_corpus(passages, lang), cfg, encoders, scorer)
            for lang in targets
        }
        index_seconds[system.name] = time.perf_counter() - start
        logger.info("Built %s in %.1fs", system.name, index_seconds[system.name])
        results[system.name] = run_system(
            system.name,
            retriever,
            questions,
            labels.relevance,
            cfg.retrieval.top_k,
            cfg.evaluation.ks,
            targeted,
        )
    by_id = {p.passage_id: p for p in passages}
    answers: dict[str, list[Answer]] = {}
    if cfg.generation is not None:
        ranked = {s: {r.question.qid: r.ranked for r in rows} for s, rows in results.items()}
        llm = generator if generator is not None else make_generator(cfg.generation.llm)
        answers = generate_run_answers(cfg, questions, ranked, by_id, llm)
    judgments: list[Judgment] | None = None
    if cfg.generation is not None and cfg.generation.judge is not None:
        settings = cfg.generation.judge
        human_labels, problems = load_human_labels(settings.labels_path)
        if problems:
            raise QuestionsError(f"{settings.labels_path} is invalid:\n" + "\n".join(problems))
        judge_llm = judge if judge is not None else make_generator(settings.llm)
        judgments = Judge(settings, judge_llm, cfg.paths.cache_dir).judge_all(
            answers, {q.qid: q for q in questions}, by_id
        )

    run_id = make_run_id(name, datetime.now())
    run_dir = create_run_dir(cfg.paths.results_dir, run_id, cfg.seed, f"evaluate {config_path}")
    shutil.copyfile(config_path, run_dir / "config.yaml")
    summary = summarize(results, cfg)
    summary["run_id"] = run_id
    summary["index_seconds"] = index_seconds
    summary["labels"] = {
        "chunking": labels.chunking,
        "evaluated_chunking": cfg.chunking.tag(),
        "mapped_by_overlap": labels.mapped,
        "min_overlap": cfg.evaluation.labels.min_overlap if cfg.evaluation.labels else None,
        "unmapped": labels.unmapped,
    }
    summary["inputs_sha256"] = {
        "passages": file_sha256(passages_file),
        "questions": file_sha256(cfg.paths.qrels_path),
    }
    if cfg.generation is not None:
        gen_summary = generation_summary(cfg, answers)
        scores = score_answers(answers, {q.qid: q for q in questions}, labels.relevance, judgments)
        gen_summary["quality"] = summarize_answer_scores(
            scores,
            cfg.generation.systems[0],
            cfg.evaluation.bootstrap_samples,
            cfg.evaluation.confidence,
            cfg.seed,
        )
        if judgments is not None and cfg.generation.judge is not None:
            gen_summary["judge"] = {
                "model": cfg.generation.judge.llm.model,
                "served_by": sorted({j.model for j in judgments if j.model}),
                "prompt_version": sorted({j.prompt_version for j in judgments if j.prompt_version}),
                "decisions": judge_counts(judgments),
                "agreement": judge_agreement(
                    judgments,
                    human_labels,
                    cfg.evaluation.bootstrap_samples,
                    cfg.evaluation.confidence,
                    cfg.seed,
                ),
            }
        summary["generation"] = gen_summary
    failures = collect_failures(results, labels, by_id, cfg, causes)
    systems = list(results)
    stale = stale_causes(failures, causes, systems)
    summary["failures"] = {
        "k": cfg.evaluation.failures.k,
        "counts": cause_counts(failures),
        "confirmed_but_found": [f"{c.qid}:{c.system}" for c in stale],
    }
    (run_dir / "metrics.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    write_per_query(run_dir / "per_query.csv", results, by_id, labels)
    if answers:
        write_answers(run_dir / "answers.jsonl", answers)
        write_answer_scores(run_dir / "answer_scores.csv", scores)
    if judgments is not None:
        write_judgments(run_dir / "judgments.jsonl", judgments)
    answerable = {
        s: sum(r.question.category != "no_answer" for r in rows) for s, rows in results.items()
    }
    (run_dir / "failures.md").write_text(
        render_failures(
            failures,
            answerable,
            cfg.evaluation.failures.k,
            stale,
            cfg.evaluation.failures.excerpt_words,
        ),
        encoding="utf-8",
    )
    write_failure_records(
        run_dir / "failures.jsonl", failures, cfg.evaluation.failures.excerpt_words
    )
    (run_dir / "summary.md").write_text(render_summary(summary), encoding="utf-8")
    return run_dir
