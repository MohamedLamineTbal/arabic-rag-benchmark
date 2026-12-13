"""One interface for language-model calls, with every response cached on disk.

Answer generation and the LLM judge both send an `LLMRequest` through a `Generator`.
`cached_complete` keys each response by the model and a hash of the whole request
(prompt, output schema and settings), so a run that is repeated, or resumed after a
network error, never pays for the same call twice and gets the same text back.
"""

import hashlib
import json
import logging
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict

from arag.config import LLMConfig

logger = logging.getLogger(__name__)

API_KEY_VARIABLE = "ANTHROPIC_API_KEY"
# A reply that finished normally: Anthropic says end_turn, OpenAI-compatible APIs say stop.
NORMAL_STOP_REASONS = (None, "end_turn", "stop")
GROQ_API_KEY_VARIABLE = "GROQ_API_KEY"
GROQ_BASE_URL = "https://api.groq.com/openai/v1"  # Groq's OpenAI-compatible endpoint (023)


class GenerationError(RuntimeError):
    """The language model cannot be used: missing extra, missing key, or a bad setting."""


@dataclass(frozen=True)
class LLMRequest:
    """Everything that decides a model's reply, apart from the model itself."""

    system: str
    user: str
    schema: dict[str, Any]  # JSON schema the reply must follow
    max_tokens: int
    effort: str


class LLMResponse(BaseModel):
    """The reply text and what it cost; `model` is the model that actually served it."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    text: str
    model: str
    stop_reason: str | None
    input_tokens: int
    output_tokens: int


class Generator(Protocol):
    """A language model that answers one request."""

    name: str  # the model id; part of the cache key

    def complete(self, request: LLMRequest) -> LLMResponse:
        """Send the request and return the reply."""
        ...


def request_key(model: str, request: LLMRequest) -> str:
    """Return a key that changes whenever the model or any part of the request changes."""
    payload = json.dumps(
        {"model": model, **asdict(request)}, sort_keys=True, ensure_ascii=False
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:32]


def cached_complete(
    generator: Generator, request: LLMRequest, cache_dir: Path
) -> tuple[LLMResponse, bool]:
    """Return the reply for the request, calling the model only when it is not cached.

    Args:
        generator: the language model.
        request: the request.
        cache_dir: folder for cached replies (a `llm/` folder is used inside it).

    Returns:
        The reply, and True when it came from the cache.
    """
    path = cache_dir / "llm" / f"{request_key(generator.name, request)}.json"
    if path.is_file():
        stored = json.loads(path.read_text(encoding="utf-8"))
        return LLMResponse.model_validate(stored["response"]), True
    response = generator.complete(request)
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "model": generator.name,
        "request": asdict(request),
        "response": response.model_dump(),
    }
    path.write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
    return response, False


class AnthropicGenerator:
    """Claude through the Anthropic Messages API, with JSON replies (structured outputs).

    The key is read from the ANTHROPIC_API_KEY environment variable and never stored.
    """

    def __init__(self, settings: LLMConfig) -> None:
        """Create the API client.

        Args:
            settings: model id, timeout and retries.

        Raises:
            GenerationError: when the `llm` extra is not installed or the key is not set.
        """
        try:
            import anthropic
        except ImportError:
            raise GenerationError(
                "answer generation needs the 'llm' extra: run `make install-llm`"
            ) from None
        if not os.environ.get(API_KEY_VARIABLE):
            raise GenerationError(
                f"set the {API_KEY_VARIABLE} environment variable to call {settings.model}; "
                "cached answers are reused without it only when every call is cached"
            )
        self.name = settings.model
        self._client = anthropic.Anthropic(
            api_key=os.environ[API_KEY_VARIABLE],
            timeout=settings.timeout_s,
            max_retries=settings.max_retries,
        )

    def complete(self, request: LLMRequest) -> LLMResponse:
        """Send one Messages API request and return its text reply."""
        # Plain dicts stand for the SDK's typed parameters, which CI does not install.
        messages: Any = [{"role": "user", "content": request.user}]
        output_config: Any = {
            "effort": request.effort,
            "format": {"type": "json_schema", "schema": request.schema},
        }
        response = self._client.messages.create(
            model=self.name,
            max_tokens=request.max_tokens,
            system=request.system,
            messages=messages,
            output_config=output_config,
        )
        text = "".join(block.text for block in response.content if block.type == "text")
        return LLMResponse(
            text=text,
            model=response.model,
            stop_reason=response.stop_reason,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
        )


class GroqGenerator:
    """Open models on Groq through its OpenAI-compatible Chat Completions API, with JSON replies.

    The key is read from the GROQ_API_KEY environment variable and never stored. The
    request's `effort` is part of the cache key but is not sent: not every model on Groq
    accepts a reasoning effort (decision 023).
    """

    def __init__(self, settings: LLMConfig) -> None:
        """Create the API client.

        Args:
            settings: model id, timeout and retries.

        Raises:
            GenerationError: when the `llm` extra is not installed or the key is not set.
        """
        try:
            import openai
        except ImportError:
            raise GenerationError(
                "answer generation needs the 'llm' extra: run `make install-llm`"
            ) from None
        if not os.environ.get(GROQ_API_KEY_VARIABLE):
            raise GenerationError(
                f"set the {GROQ_API_KEY_VARIABLE} environment variable to call {settings.model}; "
                "cached answers are reused without it only when every call is cached"
            )
        self.name = settings.model
        self._client = openai.OpenAI(
            api_key=os.environ[GROQ_API_KEY_VARIABLE],
            base_url=GROQ_BASE_URL,
            timeout=settings.timeout_s,
            max_retries=settings.max_retries,
        )

    def complete(self, request: LLMRequest) -> LLMResponse:
        """Send one Chat Completions request and return its text reply."""
        # Plain dicts stand for the SDK's typed parameters, which CI does not install.
        messages: Any = [
            {"role": "system", "content": request.system},
            {"role": "user", "content": request.user},
        ]
        response_format: Any = {
            "type": "json_schema",
            "json_schema": {"name": "reply", "schema": request.schema, "strict": True},
        }
        response = self._client.chat.completions.create(
            model=self.name,
            max_tokens=request.max_tokens,
            messages=messages,
            response_format=response_format,
        )
        choice = response.choices[0]
        usage = response.usage
        return LLMResponse(
            text=choice.message.content or "",
            model=response.model,
            stop_reason=choice.finish_reason,
            input_tokens=usage.prompt_tokens if usage else 0,
            output_tokens=usage.completion_tokens if usage else 0,
        )


GENERATORS: dict[str, type[AnthropicGenerator] | type[GroqGenerator]] = {
    "anthropic": AnthropicGenerator,
    "groq": GroqGenerator,
}


class CacheOnlyGenerator:
    """Stands in for the model when no key is set: every request must already be cached."""

    def __init__(self, settings: LLMConfig, reason: str) -> None:
        """Remember why the real model is unavailable, to explain a cache miss."""
        self.name = settings.model
        self._reason = reason

    def complete(self, request: LLMRequest) -> LLMResponse:
        """Fail: the request was not in the cache."""
        raise GenerationError(
            f"a reply is not cached and the model cannot be called: {self._reason}"
        )


def make_generator(settings: LLMConfig) -> Generator:
    """Return the configured model, or a cache-only stand-in when it cannot be called.

    The stand-in lets cached runs be repeated without a key; any uncached request
    then stops with the reason.
    """
    try:
        return GENERATORS[settings.provider](settings)
    except GenerationError as exc:
        logger.warning("%s; only cached replies can be used", exc)
        return CacheOnlyGenerator(settings, str(exc))
