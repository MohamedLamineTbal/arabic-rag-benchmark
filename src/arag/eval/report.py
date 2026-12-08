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
        "ranking metrics; their retrieved passages are in per_query.csv.",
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
    return lines
