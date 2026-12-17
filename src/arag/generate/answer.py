"""Answers written from retrieved passages: claims that cite passage ids, or an abstention.

The model returns JSON (`ANSWER_SCHEMA`): `abstain` and a list of claims, each with
the ids of the passages that state it. Nothing in the reply is repaired: a citation
to a passage that was not given, a claim without citations, or an abstention that
still makes claims is kept as written and listed in `problems`, so metrics can count it.
"""

import json
import logging
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from arag.config import LLMConfig
from arag.generate.llm import (
    NORMAL_STOP_REASONS,
    Generator,
    LLMRequest,
    LLMResponse,
    cached_complete,
)
from arag.generate.prompts import PromptFile, load_prompt
from arag.passages import Passage
from arag.text import script_counts

logger = logging.getLogger(__name__)

AnswerLang = Literal["ar", "en"]

ANSWER_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "abstain": {"type": "boolean"},
        "claims": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "citations": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["text", "citations"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["abstain", "claims"],
    "additionalProperties": False,
}

ANSWER_TEMPLATES = {
    "user": {"question", "passages", "language"},
    "passage": {"passage_id", "doc_id", "pages", "text"},
}
ANSWER_MESSAGES = ("abstained", "sources")


class Claim(BaseModel):
    """One sentence of the answer and the passages it cites."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    text: str
    citations: list[str]


class _Reply(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)  # "true" is not a boolean

    abstain: bool
    claims: list[Claim]


class Answer(BaseModel):
    """The answer one system's passages produced for one question, as the model gave it."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    qid: str
    system: str
    question: str
    lang: AnswerLang
    context: list[str]  # ids of the passages given to the model, best first
    abstained: bool
    claims: list[Claim]
    problems: list[str]  # what is wrong with the reply; never repaired
    model: str  # the model that served the reply
    prompt_version: str
    stop_reason: str | None
    input_tokens: int
    output_tokens: int
    cached: bool

    @property
    def answered(self) -> bool:
        """True when the model gave at least one claim and did not abstain."""
        return not self.abstained and bool(self.claims)

    def cited(self) -> list[str]:
        """Return every cited id once, in order of first citation (invalid ids included)."""
        return list(dict.fromkeys(pid for c in self.claims for pid in c.citations))


def answer_language(question: str) -> AnswerLang:
    """Return the language to answer in: Arabic unless the question has more Latin words."""
    arabic, latin = script_counts(question)
    return "en" if latin > arabic else "ar"


def load_answer_prompt(path: Path) -> PromptFile:
    """Load an answer prompt and check its templates, languages and messages.

    Raises:
        ValueError: when the file lacks a template field, a language or a message.
    """
    prompt = load_prompt(path).check_fields(ANSWER_TEMPLATES)
    missing = [lang for lang in ("ar", "en") if lang not in prompt.languages]
    missing += [m for m in ANSWER_MESSAGES if m not in prompt.messages]
    if missing:
        raise ValueError(f"prompt {prompt.version} lacks {missing}")
    return prompt


def _pages(p: Passage) -> str:
    if p.page_start == p.page_end:
        return f"page {p.page_start}"
    return f"pages {p.page_start}-{p.page_end}"


def answer_request(
    question: str, passages: list[Passage], prompt: PromptFile, settings: LLMConfig
) -> LLMRequest:
    """Build the request that asks for a cited answer from the given passages."""
    blocks = [
        prompt.templates["passage"].format(
            passage_id=p.passage_id, doc_id=p.doc_id, pages=_pages(p), text=p.text
        )
        for p in passages
    ]
    user = prompt.templates["user"].format(
        question=question,
        passages="\n".join(blocks).strip(),
        language=prompt.languages[answer_language(question)],
    )
    return LLMRequest(prompt.system, user, ANSWER_SCHEMA, settings.max_tokens, settings.effort)


def parse_reply(response: LLMResponse, context: list[str]) -> tuple[bool, list[Claim], list[str]]:
    """Read the model's JSON reply without changing it.

    Args:
        response: the reply.
        context: ids of the passages that were given.

    Returns:
        Whether it abstained, its claims, and the problems found.
    """
    problems = []
    if response.stop_reason not in NORMAL_STOP_REASONS:
        problems.append(f"stop_reason {response.stop_reason}")
    try:
        reply = _Reply.model_validate(json.loads(response.text))
    except (json.JSONDecodeError, ValidationError):
        problems.append("unparseable reply")
        return False, [], problems
    given = set(context)
    invalid = sorted({pid for c in reply.claims for pid in c.citations} - given)
    if invalid:
        problems.append(f"cites passages not given: {invalid}")
    if any(not c.citations for c in reply.claims):
        problems.append("claim without citation")
    if reply.abstain and reply.claims:
        problems.append("abstained but made claims")
    return reply.abstain, reply.claims, problems


def generate_answer(
    qid: str,
    system: str,
    question: str,
    passages: list[Passage],
    prompt: PromptFile,
    settings: LLMConfig,
    generator: Generator,
    cache_dir: Path,
) -> Answer:
    """Ask the model for a cited answer from the passages (cached on disk).

    Args:
        qid: the question id (free text for ad-hoc questions).
        system: the retrieval system that found the passages.
        question: the question as asked.
        passages: the passages to answer from, best first.
        prompt: the answer prompt.
        settings: model settings.
        generator: the language model.
        cache_dir: folder for cached replies.

    Returns:
        The answer, with any problems of the reply listed.
    """
    request = answer_request(question, passages, prompt, settings)
    response, cached = cached_complete(generator, request, cache_dir)
    context = [p.passage_id for p in passages]
    abstained, claims, problems = parse_reply(response, context)
    if problems:
        logger.info("%s/%s: %s", system, qid, "; ".join(problems))
    return Answer(
        qid=qid,
        system=system,
        question=question,
        lang=answer_language(question),
        context=context,
        abstained=abstained,
        claims=claims,
        problems=problems,
        model=response.model,
        prompt_version=prompt.version,
        stop_reason=response.stop_reason,
        input_tokens=response.input_tokens,
        output_tokens=response.output_tokens,
        cached=cached,
    )


def answer_text(answer: Answer, prompt: PromptFile) -> str:
    """Return the answer as plain text, with citations in brackets after each claim."""
    if answer.abstained:
        return prompt.messages["abstained"][answer.lang]
    if not answer.claims:
        return "No answer was produced: " + "; ".join(answer.problems)
    return "\n".join(f"{c.text} [{', '.join(c.citations)}]" for c in answer.claims)
