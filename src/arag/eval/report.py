"""Render a run's metrics.json as a readable Markdown summary."""

from typing import Any


def _fmt(interval: dict[str, Any]) -> str:
    if interval["n"] == 0:
        return "n/a"
    return f"{interval['mean']:.3f} [{interval['low']:.3f}, {interval['high']:.3f}]"


def _verdict(diff: dict[str, Any]) -> str:
    if not diff["ci_excludes_zero"]:
        return "no difference shown"
    return "better" if diff["mean"] > 0 else "worse"


def render_summary(summary: dict[str, Any]) -> str:
    """Return the run summary as Markdown.

    Args:
        summary: the dict written to metrics.json.

    Returns:
        Markdown with overall, per-category and comparison tables.
    """
    systems: dict[str, Any] = summary["systems"]
    names = list(systems)
    headline = summary["headline_metric"]
    conf = int(summary["confidence"] * 100)
    lines = [
        f"# Run {summary.get('run_id', '')}",
        "",
        f"{summary['n_questions']} questions, {summary['n_answerable']} with an answer. "
        f"Values are means with {conf}% bootstrap confidence intervals "
        f"({summary['bootstrap_samples']} resamples). `no_answer` questions have no "
        "ranking metrics; their retrieved passages are in per_query.csv. "
        "`ar_to_en` and `en_to_ar` questions are searched only in the "
        "passages of the answer's language, plus mixed passages.",
        "",
        "## Overall",
        "",
        "| Metric | " + " | ".join(names) + " |",
        "|---|" + "---|" * len(names),
    ]
    metrics = list(systems[names[0]]["overall"])
    for m in metrics:
        lines.append(f"| {m} | " + " | ".join(_fmt(systems[n]["overall"][m]) for n in names) + " |")
    lines.append(
        "| latency ms (mean) | "
        + " | ".join(f"{systems[n]['latency_ms']['mean']:.1f}" for n in names)
        + " |"
    )

    lines += [
        "",
        f"## {headline} per category",
        "",
        "| Category | n | " + " | ".join(names) + " |",
        "|---|---:|" + "---|" * len(names),
    ]
    for cat, count in summary["category_counts"].items():
        if count == 0 or cat == "no_answer":
            continue
        cells = []
        for n in names:
            interval = systems[n]["per_category"].get(cat, {}).get(headline)
            cells.append(_fmt(interval) if interval else "n/a")
        lines.append(f"| {cat} | {count} | " + " | ".join(cells) + " |")

    comparisons: dict[str, Any] = summary["comparisons_vs_baseline"]
    if comparisons:
        lines += [
            "",
            f"## Compared with {summary['baseline']} (paired bootstrap)",
            "",
            "A system is called better or worse only when the whole confidence interval of "
            "the difference is above or below zero.",
            "",
            "| System | Metric | Difference | Verdict |",
            "|---|---|---|---|",
        ]
        for name, by_metric in comparisons.items():
            for m in [headline, *[x for x in by_metric if x != headline]]:
                if m in by_metric:
                    diff = by_metric[m]
                    lines.append(f"| {name} | {m} | {_fmt(diff)} | {_verdict(diff)} |")
    lines += _cross_lingual_lines(summary.get("cross_lingual_gap"), headline)
    if "generation" in summary:
        lines += _generation_lines(summary["generation"])
    return "\n".join(lines) + "\n"


def _generation_lines(gen: dict[str, Any]) -> list[str]:
    counts: dict[str, Any] = gen["counts"]
    lines = [
        "",
        "## Answers",
        "",
        f"Model {gen['model']} (served by {', '.join(gen['served_by']) or 'none'}), "
        f"effort {gen['effort']}, prompt {', '.join(gen['prompt_version'])}, "
        f"top {gen['k']} passages of each system. Every answer is in answers.jsonl.",
        "",
        "| System | Questions | Answered | Abstained | With problems | Cached | "
        "New input tokens | New output tokens |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, c in counts.items():
        lines.append(
            f"| {name} | {c['questions']} | {c['answered']} | {c['abstained']} | "
            f"{c['with_problems']} | {c['cached']} | {c['new_input_tokens']} | "
            f"{c['new_output_tokens']} |"
        )
    if "quality" in gen:
        lines += _quality_lines(gen["quality"], gen.get("judge"))
    return lines


QUALITY_NOTES = {
    "abstention_accuracy": "abstains on no_answer, answers the rest",
    "citation_precision": "cited passages that are labelled (answered questions with citations)",
    "citation_recall": "labelled passages cited (answerable questions; 0 when not answered)",
    "faithfulness": "claims supported by their cited passages (LLM judge)",
    "correctness": "agrees with the human reference answer (LLM judge; questions with one)",
}


def _quality_lines(quality: dict[str, Any], judge: dict[str, Any] | None) -> list[str]:
    systems: dict[str, Any] = quality["systems"]
    names = list(systems)
    metrics: list[str] = quality["metrics"]
    lines = [
        "",
        "## Answer quality",
        "",
        "Means with bootstrap intervals; `n` is the number of questions a metric applies to.",
        "",
        "| Metric | What it measures | " + " | ".join(names) + " |",
        "|---|---|" + "---|" * len(names),
    ]
    for m in metrics:
        cells = " | ".join(_fmt_n(systems[n]["overall"][m]) for n in names)
        lines.append(f"| {m} | {QUALITY_NOTES.get(m, '')} | {cells} |")
    if judge is not None:
        decisions = ", ".join(
            f"{metric}: {c['judge']} by the judge, {c['rule']} by rule, "
            f"{c['unreadable']} unreadable, {c['new_calls']} new calls"
            for metric, c in judge["decisions"].items()
        )
        lines += [
            "",
            f"Judge {judge['model']} (served by {', '.join(judge['served_by']) or 'none'}), "
            f"prompt {', '.join(judge['prompt_version']) or 'none'}. "
            f"Decisions: {decisions or 'none'}. Every decision is in judgments.jsonl.",
        ]
        if "agreement" in judge:
            lines += render_agreement(judge["agreement"])
    for name in names:
        lines += [
            "",
            f"### {name} per category",
            "",
            "| Category | " + " | ".join(metrics) + " |",
            "|---|" + "---|" * len(metrics),
        ]
        for cat, by_metric in systems[name]["per_category"].items():
            lines.append(f"| {cat} | " + " | ".join(_fmt_n(by_metric[m]) for m in metrics) + " |")
    comparisons: dict[str, Any] = quality["comparisons_vs_baseline"]
    if comparisons:
        lines += [
            "",
            f"### Answers compared with {quality['baseline']} (paired bootstrap)",
            "",
            "Pairs are the questions where the metric applies to both systems.",
            "",
            "| System | Metric | Difference | Verdict |",
            "|---|---|---|---|",
        ]
        for name, by_metric in comparisons.items():
            for m in metrics:
                diff = by_metric[m]
                lines.append(f"| {name} | {m} | {_fmt_n(diff)} | {_verdict(diff)} |")
    return lines


def _fmt_n(interval: dict[str, Any]) -> str:
    if interval["n"] == 0:
        return "n/a"
    return f"{_fmt(interval)} n={interval['n']}"


def render_agreement(agreement: dict[str, Any]) -> list[str]:
    """Return Markdown lines for the judge's agreement with human labels."""
    lines = [
        "",
        "### Judge agreement with human labels",
        "",
        f"{agreement['labels']} human labels, {agreement['labels_not_in_run']} of them for "
        "decisions not in this run. Percent agreement and Cohen's kappa with bootstrap "
        "intervals, over judge decisions a person labelled. Judged metrics are only as "
        "trustworthy as this agreement.",
        "",
        "| Metric | Language | Judge decisions | Labelled | Judge true | Human true | "
        "Agreement | Kappa |",
        "|---|---|---:|---:|---:|---:|---|---|",
    ]
    for metric, by in agreement["metrics"].items():
        rows = [("all", by["overall"]), *by["per_language"].items()]
        for lang, stats in rows:
            judged = by["judged"] if lang == "all" else ""
            lines.append(
                f"| {metric} | {lang} | {judged} | {stats['n']} | {stats['judge_true']} | "
                f"{stats['human_true']} | {_fmt_n(stats['percent_agreement'])} | "
                f"{_fmt_kappa(stats['kappa'])} |"
            )
    return lines


def _fmt_kappa(interval: dict[str, Any]) -> str:
    if interval["n"] == 0:
        return "n/a"
    if interval["mean"] != interval["mean"]:  # NaN: every verdict was the same
        return "undefined (one verdict only)"
    return _fmt(interval)


_DIRECTIONS = {"ar_to_en": "ar→en", "en_to_ar": "en→ar"}


def _cross_lingual_lines(gap: dict[str, Any] | None, headline: str) -> list[str]:
    """Return the cross-lingual gap section, or nothing when no question is cross-lingual."""
    if gap is None:
        return []
    pairs: dict[str, int] = gap["pairs"]
    unpaired: dict[str, int] = gap["unpaired"]
    if not any(pairs.values()) and not any(unpaired.values()):
        return []
    counts = ", ".join(
        f"{_DIRECTIONS[d]} {pairs[d]} ({unpaired[d]} unpaired, not compared)" for d in pairs
    )
    lines = [
        "",
        f"## Cross-lingual gap on twin pairs ({headline}, paired bootstrap)",
        "",
        "Each cross-lingual question is compared with its `simple_ar` twin asking the same "
        "fact. Gap = cross-lingual minus same-language; called better or worse only when "
        "the whole confidence interval of the gap is above or below zero.",
        "",
        f"Pairs: {counts}.",
    ]
    if not any(pairs.values()):
        return [*lines, "", "No twin pairs yet: no gap to report."]
    lines += [
        "",
        "| System | Direction | Pairs | Same-language | Cross-lingual | Gap | Verdict |",
        "|---|---|---:|---|---|---|---|",
    ]
    for name, by_direction in gap["systems"].items():
        for direction, entry in by_direction.items():
            gaps = entry["metrics"].get(headline)
            if gaps is None:
                continue
            lines.append(
                f"| {name} | {_DIRECTIONS[direction]} | {entry['n_pairs']} | "
                f"{_fmt(gaps['same_language'])} | {_fmt(gaps['cross_lingual'])} | "
                f"{_fmt(gaps['gap'])} | {_verdict(gaps['gap'])} |"
            )
    return lines
