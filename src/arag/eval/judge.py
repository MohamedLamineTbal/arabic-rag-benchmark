"""An LLM judge for faithfulness and correctness, through the same cached `Generator`.

Each judge decision is one verdict on one thing: a claim against the passages it
cites (faithfulness), or an answer against the person's reference answer
(correctness). Decisions that need no model are made by rule and marked so: a claim
that cites no given passage is unsupported, and an answer that does not answer an
answerable question is not correct. Every decision has a `decision_id` that depends
only on what was judged, not on the judge, so human labels of a decision (#14) stay
valid when the judge model or prompt changes.
"""

import hashlib
import json
import logging
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from arag.config import JudgeConfig
from arag.eval.qrels import Question
from arag.generate.answer import Answer
from arag.generate.llm import NORMAL_STOP_REASONS, Generator, LLMRequest, cached_complete
from arag.generate.prompts import PromptFile, load_prompt
from arag.passages import Passage

logger = logging.getLogger(__name__)

JudgeMetric = Literal["faithfulness", "correctness"]
JUDGE_METRICS: tuple[JudgeMetric, ...] = ("faithfulness", "correctness")

JUDGE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"reason": {"type": "string"}, "verdict": {"type": "boolean"}},
    "required": ["reason", "verdict"],
    "additionalProperties": False,
}
JUDGE_TEMPLATES = {
    "faithfulness": {"question", "claim", "passages"},
    "correctness": {"question", "reference", "answer"},
}


class Judgment(BaseModel):
    """One verdict, by the judge model or by rule."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    decision_id: str
    metric: JudgeMetric
    qid: str
    system: str
    lang: Literal["ar", "en"]  # the question's language
    claim_index: int | None  # faithfulness: which claim of the answer
    verdict: bool | None  # None: the judge's reply could not be read
    source: Literal["judge", "rule"]
    reason: str
    model: str | None  # the model that served the verdict (None for rules)
    prompt_version: str | None
    cached: bool


class _Verdict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)  # "yes" is not a verdict

    reason: str
    verdict: bool


def decision_id(metric: str, parts: list[str]) -> str:
    """Return an id that depends only on the metric and what is judged."""
    payload = json.dumps([metric, *parts], ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:20]


def load_judge_prompt(path: Path) -> PromptFile:
    """Load the judge prompt and check its templates."""
    return load_prompt(path).check_fields(JUDGE_TEMPLATES)


def claim_inputs(answer: Answer, index: int, passages: dict[str, Passage]) -> tuple[str, str]:
    """Return the claim text and its cited given passages as the judge sees them."""
    claim = answer.claims[index]
    cited = [pid for pid in dict.fromkeys(claim.citations) if pid in answer.context]
    blocks = "\n\n".join(f"[{pid}]\n{passages[pid].text}" for pid in cited)
    return claim.text, blocks


def answer_plain_text(answer: Answer) -> str:
    """Return the answer's claims as one text, without citation ids."""
    return " ".join(c.text for c in answer.claims)


class Judge:
    """Sends judge requests through a cached generator and reads the verdicts."""

    def __init__(self, settings: JudgeConfig, generator: Generator, cache_dir: Path) -> None:
        """Load the judge prompt.

        Args:
            settings: judge model and prompt file.
            generator: the language model.
            cache_dir: folder for cached replies.
        """
        self.settings = settings
        self.prompt = load_judge_prompt(settings.prompt_file)
        self._generator = generator
        self._cache_dir = cache_dir

    def _ask(self, template: str, **fields: str) -> tuple[bool | None, str, str, bool]:
        user = self.prompt.templates[template].format(**fields)
        llm = self.settings.llm
        request = LLMRequest(self.prompt.system, user, JUDGE_SCHEMA, llm.max_tokens, llm.effort)
        response, cached = cached_complete(self._generator, request, self._cache_dir)
        try:
            if response.stop_reason not in NORMAL_STOP_REASONS:
                raise ValueError(f"stop_reason {response.stop_reason}")
            reply = _Verdict.model_validate(json.loads(response.text))
        except (ValueError, ValidationError) as exc:  # JSONDecodeError is a ValueError
            logger.warning("Unreadable judge reply: %s", exc)
            return None, f"unreadable judge reply: {exc}", response.model, cached
        return reply.verdict, reply.reason, response.model, cached

    def faithfulness(
        self, answer: Answer, question: Question, passages: dict[str, Passage]
    ) -> list[Judgment]:
        """Judge every claim of the answer against the given passages it cites."""
        judgments = []
        for index in range(len(answer.claims)):
            claim, blocks = claim_inputs(answer, index, passages)
            did = decision_id("faithfulness", [question.question, claim, blocks])
            common: dict[str, Any] = {
                "decision_id": did,
                "metric": "faithfulness",
                "qid": answer.qid,
                "system": answer.system,
                "lang": answer.lang,
                "claim_index": index,
            }
            if not blocks:
                judgments.append(
                    Judgment(
                        **common,
                        verdict=False,
                        source="rule",
                        reason="cites no passage that was given",
                        model=None,
                        prompt_version=None,
                        cached=False,
                    )
                )
                continue
            verdict, reason, model, cached = self._ask(
                "faithfulness", question=question.question, claim=claim, passages=blocks
            )
            judgments.append(
                Judgment(
                    **common,
                    verdict=verdict,
                    source="judge",
                    reason=reason,
                    model=model,
                    prompt_version=self.prompt.version,
                    cached=cached,
                )
            )
        return judgments

    def correctness(self, answer: Answer, question: Question) -> Judgment | None:
        """Judge the answer against the reference answer, if the question has one."""
        if question.answer is None:
            return None
        text = answer_plain_text(answer)
        common: dict[str, Any] = {
            "decision_id": decision_id("correctness", [question.question, question.answer, text]),
            "metric": "correctness",
            "qid": answer.qid,
            "system": answer.system,
            "lang": answer.lang,
            "claim_index": None,
        }
        if not answer.answered:
            return Judgment(
                **common,
                verdict=False,
                source="rule",
                reason="did not answer",
                model=None,
                prompt_version=None,
                cached=False,
            )
        verdict, reason, model, cached = self._ask(
            "correctness", question=question.question, reference=question.answer, answer=text
        )
        return Judgment(
            **common,
            verdict=verdict,
            source="judge",
            reason=reason,
            model=model,
            prompt_version=self.prompt.version,
            cached=cached,
        )

    def judge_all(
        self,
        answers: dict[str, list[Answer]],
        questions: dict[str, Question],
        passages: dict[str, Passage],
    ) -> list[Judgment]:
        """Judge every answer of every system."""
        judgments: list[Judgment] = []
        for rows in answers.values():
            for answer in rows:
                question = questions[answer.qid]
                judgments += self.faithfulness(answer, question, passages)
                correct = self.correctness(answer, question)
                if correct is not None:
                    judgments.append(correct)
        return judgments


def write_judgments(path: Path, judgments: list[Judgment]) -> None:
    """Write every judgment as one JSON line."""
    with path.open("w", encoding="utf-8") as f:
        for j in judgments:
            f.write(j.model_dump_json() + "\n")


def read_judgments(path: Path) -> list[Judgment]:
    """Read judgments written by `write_judgments`."""
    with path.open(encoding="utf-8") as f:
        return [Judgment.model_validate_json(line) for line in f if line.strip()]
