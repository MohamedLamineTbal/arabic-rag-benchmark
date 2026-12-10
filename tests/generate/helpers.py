"""A fake language model for tests: no network, no key, deterministic replies."""

import json
import re
from collections.abc import Callable
from typing import Any

from arag.generate.llm import LLMRequest, LLMResponse
from arag.normalize.tokenize import tokenize

PASSAGE_ID = re.compile(r"^\[([^\]]+)\]", re.MULTILINE)
QUESTION = re.compile(r"^Question: (.*)$", re.MULTILINE)

Reply = Callable[[LLMRequest], dict[str, Any] | str]


def word_overlap_reply(request: LLMRequest) -> dict[str, Any]:
    """Answer from the first passage sharing two question words; abstain when none does."""
    question = QUESTION.search(request.user)
    words = set(tokenize(question.group(1))) if question else set()
    blocks = re.split(r"\n(?=\[)", request.user.split("Passages:", 1)[-1])
    for block in blocks:
        found = PASSAGE_ID.search(block.strip())
        if found and len(words & set(tokenize(block))) >= 2:
            return {"abstain": False, "claims": [{"text": "fact", "citations": [found.group(1)]}]}
    return {"abstain": True, "claims": []}


class FakeGenerator:
    """Replies with `reply(request)` and records every request it was sent."""

    def __init__(
        self,
        reply: Reply = word_overlap_reply,
        name: str = "fake-llm",
        stop_reason: str = "end_turn",
    ) -> None:
        self.name = name
        self.reply = reply
        self.stop_reason = stop_reason
        self.requests: list[LLMRequest] = []

    def complete(self, request: LLMRequest) -> LLMResponse:
        self.requests.append(request)
        reply = self.reply(request)
        text = reply if isinstance(reply, str) else json.dumps(reply, ensure_ascii=False)
        return LLMResponse(
            text=text,
            model=f"{self.name}-served",
            stop_reason=self.stop_reason,
            input_tokens=len(request.user),
            output_tokens=len(text),
        )
