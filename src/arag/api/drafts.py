"""Configs saved from the Experiment Lab: a base config with the person's choices.

Only the experiment settings change (chunking, systems, baseline, reranker first
stage). Paths, the documents, the questions and their labels always come from the
base config. When the chunking differs from the one the labels were written on,
labels are mapped by word overlap (decision 009), and the person chooses the overlap.
"""

import copy
from typing import Any

import yaml

from arag.api.schemas import ConfigDetail, ConfigDraft, DenseModelInfo, LabelsInfo, RerankInfo
from arag.config import ChunkingConfig, Config


def labels_chunking(cfg: Config) -> ChunkingConfig:
    """Return the chunking the question labels refer to."""
    labels = cfg.evaluation.labels
    return cfg.chunking if labels is None else labels.chunking


def describe_detail(name: str, raw_yaml: str, cfg: Config) -> ConfigDetail:
    """Describe what the lab may change in a loaded config."""
    retrieval = cfg.retrieval
    dense = [
        DenseModelInfo(
            key="default", model=retrieval.dense.model, revision=retrieval.dense.revision
        )
    ]
    dense += [
        DenseModelInfo(key=key, model=d.model, revision=d.revision)
        for key, d in sorted(retrieval.dense_variants.items())
    ]
    rerank = retrieval.rerank
    labels = cfg.evaluation.labels
    chunking = labels_chunking(cfg)
    return ConfigDetail(
        name=name,
        yaml=raw_yaml,
        chunking=cfg.chunking,
        labels=LabelsInfo(
            chunking=chunking.tag(),
            settings=chunking,
            min_overlap=None if labels is None else labels.min_overlap,
        ),
        systems=list(cfg.evaluation.systems),
        baseline=cfg.evaluation.baseline,
        dense_models=dense,
        rerank=None
        if rerank is None
        else RerankInfo(
            model=rerank.model,
            revision=rerank.revision,
            first_stage=rerank.first_stage,
            candidates=rerank.candidates,
        ),
        top_k=retrieval.top_k,
        ks=list(cfg.evaluation.ks),
        headline_metric=cfg.evaluation.headline_metric,
    )


def apply_draft(base_raw: dict[str, Any], base: Config, draft: ConfigDraft) -> dict[str, Any]:
    """Return the base config's YAML data with the draft's choices applied.

    Raises:
        ValueError: when the chunking changes and no label overlap was chosen.
    """
    data = copy.deepcopy(base_raw)
    evaluation = data["evaluation"]
    if draft.chunking is not None:
        data["chunking"] = draft.chunking.model_dump()
        label_chunking = labels_chunking(base)
        if draft.chunking == label_chunking:
            evaluation.pop("labels", None)
        else:
            overlap = draft.labels_min_overlap
            if overlap is None:
                raise ValueError(
                    "the chunking differs from the one the labels were written on "
                    f"({label_chunking.tag()}); choose labels_min_overlap (decision 009)"
                )
            evaluation["labels"] = {"chunking": label_chunking.model_dump(), "min_overlap": overlap}
    if draft.systems is not None:
        evaluation["systems"] = [
            s.model_dump(exclude_defaults=True) | {"name": s.name, "retriever": s.retriever}
            for s in draft.systems
        ]
        names = [s.name for s in draft.systems]
        app = data.get("app")
        if isinstance(app, dict) and app.get("search_system") not in names:
            app["search_system"] = names[0]
        gen = data.get("generation")
        if isinstance(gen, dict):
            gen["systems"] = [s for s in gen.get("systems", []) if s in names] or names[:1]
    if draft.baseline is not None:
        evaluation["baseline"] = draft.baseline
    rerank = data["retrieval"].get("rerank")
    if isinstance(rerank, dict):
        if draft.rerank_first_stage is not None:
            rerank["first_stage"] = draft.rerank_first_stage
        if draft.rerank_candidates is not None:
            rerank["candidates"] = draft.rerank_candidates
    return data


def render_yaml(data: dict[str, Any], base: str, description: str) -> str:
    """Return the config file text, with a header saying where it came from."""
    lines = [f"# Saved from the Experiment Lab, based on {base}.yaml."]
    lines += [f"# {line}" for line in description.strip().splitlines() if line.strip()]
    body = yaml.safe_dump(data, allow_unicode=True, sort_keys=False)
    return "\n".join(lines) + "\n" + body
