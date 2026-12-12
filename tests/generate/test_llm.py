import json
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest

from arag.config import LLMConfig
from arag.generate.llm import (
    AnthropicGenerator,
    CacheOnlyGenerator,
    GenerationError,
    GroqGenerator,
    LLMRequest,
    cached_complete,
    make_generator,
    request_key,
)
from tests.generate.helpers import FakeGenerator

SETTINGS = LLMConfig(
    provider="anthropic",
    model="claude-opus-5-5",
    max_tokens=512,
    effort="low",
    timeout_s=30,
    max_retries=1,
)


def request(user: str = "Question: x") -> LLMRequest:
    return LLMRequest("system", user, {"type": "object"}, 512, "low")


def test_request_key_changes_with_model_and_every_field() -> None:
    base = request_key("m", request())
    assert request_key("m", request()) == base
    assert request_key("other", request()) != base
    assert request_key("m", request("Question: y")) != base
    assert request_key("m", LLMRequest("system", "Question: x", {}, 512, "low")) != base
    assert request_key("m", LLMRequest("system", "Question: x", {"type": "object"}, 1, "low")) != (
        base
    )
    assert request_key("m", LLMRequest("other", "Question: x", {"type": "object"}, 512, "low")) != (
        base
    )


def test_cached_complete_calls_the_model_once(tmp_path: Path) -> None:
    fake = FakeGenerator(lambda r: {"abstain": True, "claims": []})
    first, cached_first = cached_complete(fake, request(), tmp_path)
    second, cached_second = cached_complete(fake, request(), tmp_path)
    assert (cached_first, cached_second) == (False, True)
    assert first == second
    assert len(fake.requests) == 1
    stored = json.loads(next((tmp_path / "llm").iterdir()).read_text(encoding="utf-8"))
    assert stored["model"] == "fake-llm"
    assert stored["request"]["user"] == "Question: x"


def test_cache_is_kept_apart_per_model(tmp_path: Path) -> None:
    cached_complete(FakeGenerator(name="a"), request(), tmp_path)
    other = FakeGenerator(name="b")
    _, cached = cached_complete(other, request(), tmp_path)
    assert not cached
    assert len(other.requests) == 1


def test_cache_only_generator_explains_a_miss(tmp_path: Path) -> None:
    stand_in = CacheOnlyGenerator(SETTINGS, "no key")
    with pytest.raises(GenerationError, match="no key"):
        cached_complete(stand_in, request(), tmp_path)


def test_cache_only_generator_serves_cached_replies(tmp_path: Path) -> None:
    cached_complete(FakeGenerator(name=SETTINGS.model), request(), tmp_path)
    response, cached = cached_complete(CacheOnlyGenerator(SETTINGS, "no key"), request(), tmp_path)
    assert cached
    assert response.model == f"{SETTINGS.model}-served"


class _FakeMessages:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def create(self, **kwargs: Any) -> SimpleNamespace:  # noqa: ANN401 - fake SDK
        self.calls.append(kwargs)
        return SimpleNamespace(
            content=[
                SimpleNamespace(type="thinking", thinking=""),
                SimpleNamespace(type="text", text='{"abstain": true,'),
                SimpleNamespace(type="text", text=' "claims": []}'),
            ],
            model="claude-opus-5-5",
            stop_reason="end_turn",
            usage=SimpleNamespace(input_tokens=100, output_tokens=20),
        )


@pytest.fixture
def fake_sdk(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Install a stand-in `anthropic` module that records the client it builds."""
    built: dict[str, Any] = {}

    def client(**kwargs: Any) -> SimpleNamespace:  # noqa: ANN401 - fake SDK
        built["kwargs"] = kwargs
        built["messages"] = _FakeMessages()
        return SimpleNamespace(messages=built["messages"])

    module = ModuleType("anthropic")
    module.Anthropic = client  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "anthropic", module)
    return built


def test_anthropic_generator_sends_schema_and_effort(
    fake_sdk: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    generator = AnthropicGenerator(SETTINGS)
    response = generator.complete(request())
    assert fake_sdk["kwargs"] == {"api_key": "test-key", "timeout": 30, "max_retries": 1}
    call = fake_sdk["messages"].calls[0]
    assert call["model"] == "claude-opus-5-5"
    assert call["system"] == "system"
    assert call["messages"] == [{"role": "user", "content": "Question: x"}]
    assert call["output_config"] == {
        "effort": "low",
        "format": {"type": "json_schema", "schema": {"type": "object"}},
    }
    assert "temperature" not in call
    assert json.loads(response.text) == {"abstain": True, "claims": []}
    assert (response.input_tokens, response.output_tokens) == (100, 20)


def test_missing_key_falls_back_to_cache_only(
    fake_sdk: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(GenerationError, match="ANTHROPIC_API_KEY"):
        AnthropicGenerator(SETTINGS)
    assert isinstance(make_generator(SETTINGS), CacheOnlyGenerator)


def test_missing_extra_is_explained(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "anthropic", None)
    with pytest.raises(GenerationError, match="install-llm"):
        AnthropicGenerator(SETTINGS)


def test_make_generator_uses_the_api_when_it_can(
    fake_sdk: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    assert isinstance(make_generator(SETTINGS), AnthropicGenerator)


GROQ_SETTINGS = LLMConfig(
    provider="groq",
    model="model-test",
    max_tokens=512,
    effort="low",
    timeout_s=30,
    max_retries=1,
)


class _FakeCompletions:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def create(self, **kwargs: Any) -> SimpleNamespace:  # noqa: ANN401 - fake SDK
        self.calls.append(kwargs)
        message = SimpleNamespace(content=json.dumps({"abstain": True, "claims": []}))
        return SimpleNamespace(
            model="model-test-0001",
            choices=[SimpleNamespace(message=message, finish_reason="stop")],
            usage=SimpleNamespace(prompt_tokens=90, completion_tokens=15),
        )


@pytest.fixture
def fake_openai(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Install a stand-in `openai` module that records the client it builds."""
    built: dict[str, Any] = {}

    def client(**kwargs: Any) -> SimpleNamespace:  # noqa: ANN401 - fake SDK
        built["kwargs"] = kwargs
        built["completions"] = _FakeCompletions()
        return SimpleNamespace(chat=SimpleNamespace(completions=built["completions"]))

    module = ModuleType("openai")
    module.OpenAI = client  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "openai", module)
    return built


def test_groq_generator_sends_schema_to_the_groq_endpoint(
    fake_openai: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    response = GroqGenerator(GROQ_SETTINGS).complete(request())
    assert fake_openai["kwargs"] == {
        "api_key": "test-key",
        "base_url": "https://api.groq.com/openai/v1",
        "timeout": 30,
        "max_retries": 1,
    }
    call = fake_openai["completions"].calls[0]
    assert call["model"] == "model-test"
    assert call["max_tokens"] == 512
    assert call["messages"] == [
        {"role": "system", "content": "system"},
        {"role": "user", "content": "Question: x"},
    ]
    assert call["response_format"] == {
        "type": "json_schema",
        "json_schema": {"name": "reply", "schema": {"type": "object"}, "strict": True},
    }
    assert "temperature" not in call and "reasoning_effort" not in call
    assert json.loads(response.text) == {"abstain": True, "claims": []}
    assert response.model == "model-test-0001" and response.stop_reason == "stop"
    assert (response.input_tokens, response.output_tokens) == (90, 15)


def test_groq_missing_key_falls_back_to_cache_only(
    fake_openai: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(GenerationError, match="GROQ_API_KEY"):
        GroqGenerator(GROQ_SETTINGS)
    assert isinstance(make_generator(GROQ_SETTINGS), CacheOnlyGenerator)


def test_groq_missing_extra_is_explained(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "openai", None)
    with pytest.raises(GenerationError, match="install-llm"):
        GroqGenerator(GROQ_SETTINGS)


def test_make_generator_picks_the_configured_provider(
    fake_openai: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    assert isinstance(make_generator(GROQ_SETTINGS), GroqGenerator)
