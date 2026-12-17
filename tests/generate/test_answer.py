import json
from pathlib import Path

import pytest

from arag.config import LLMConfig
from arag.generate.answer import (
    ANSWER_SCHEMA,
    answer_language,
    answer_request,
    answer_text,
    generate_answer,
    load_answer_prompt,
    parse_reply,
)
from arag.generate.llm import LLMResponse
from arag.generate.prompts import load_prompt, template_fields
from tests.conftest import PROJECT_ROOT
from tests.generate.helpers import FakeGenerator
from tests.retrievers.helpers import corpus

PROMPT_FILE = PROJECT_ROOT / "prompts" / "answer_v1.yaml"
SETTINGS = LLMConfig(
    provider="anthropic", model="m", max_tokens=256, effort="low", timeout_s=10, max_retries=0
)


def reply(text: object, stop_reason: str | None = "end_turn") -> LLMResponse:
    body = text if isinstance(text, str) else json.dumps(text)
    return LLMResponse(
        text=body, model="m", stop_reason=stop_reason, input_tokens=1, output_tokens=1
    )


def test_shipped_prompt_is_valid() -> None:
    prompt = load_answer_prompt(PROMPT_FILE)
    assert prompt.version == "answer-v1"
    assert set(prompt.messages["abstained"]) == {"ar", "en"}


def test_prompt_with_wrong_fields_is_rejected(tmp_path: Path) -> None:
    text = PROMPT_FILE.read_text(encoding="utf-8").replace("{language}", "{lang}")
    path = tmp_path / "p.yaml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match="template 'user' uses"):
        load_answer_prompt(path)


def test_prompt_without_a_message_is_rejected(tmp_path: Path) -> None:
    text = PROMPT_FILE.read_text(encoding="utf-8").split("messages:")[0]
    path = tmp_path / "p.yaml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match="lacks"):
        load_answer_prompt(path)


def test_prompt_message_must_cover_every_language(tmp_path: Path) -> None:
    path = tmp_path / "p.yaml"
    path.write_text(
        "version: v\nsystem: s\ntemplates: {}\nlanguages: {ar: Arabic, en: English}\n"
        "messages: {abstained: {en: none}}\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="no text for"):
        load_prompt(path)


def test_template_fields() -> None:
    assert template_fields("{a} and {b} {{literal}}") == {"a", "b"}


@pytest.mark.parametrize(
    ("question", "lang"),
    [
        ("كم مدة الإجازة السنوية؟", "ar"),
        ("How long is annual leave?", "en"),
        ("ما هو PDPL في نظام حماية البيانات الشخصية", "ar"),
        ("What does المادة 53 say about probation?", "en"),
    ],
)
def test_answer_language_follows_the_question(question: str, lang: str) -> None:
    assert answer_language(question) == lang


def test_request_holds_every_passage_with_its_id_and_language() -> None:
    prompt = load_answer_prompt(PROMPT_FILE)
    passages = corpus()
    req = answer_request("How long is annual leave?", passages, prompt, SETTINGS)
    for p in passages:
        assert f"[{p.passage_id}] (document d, page 1)" in req.user
        assert p.text in req.user
    assert req.user.rstrip().endswith("Answer in English.")
    assert req.system == prompt.system
    assert req.schema == ANSWER_SCHEMA
    assert (req.max_tokens, req.effort) == (256, "low")
    arabic = answer_request("كم مدة الإجازة؟", passages, prompt, SETTINGS)
    assert arabic.user.rstrip().endswith("Answer in Arabic.")


def test_request_shows_page_ranges() -> None:
    prompt = load_answer_prompt(PROMPT_FILE)
    p = corpus()[0].model_copy(update={"page_end": 3})
    assert "pages 1-3" in answer_request("q", [p], prompt, SETTINGS).user


def test_parse_valid_answer() -> None:
    claims = [{"text": "21 days", "citations": ["p1", "p3"]}]
    abstained, parsed, problems = parse_reply(
        reply({"abstain": False, "claims": claims}), ["p1", "p3"]
    )
    assert not abstained
    assert [c.citations for c in parsed] == [["p1", "p3"]]
    assert problems == []


def test_parse_keeps_problems_without_repairing() -> None:
    claims = [{"text": "a", "citations": ["p9"]}, {"text": "b", "citations": []}]
    abstained, parsed, problems = parse_reply(reply({"abstain": True, "claims": claims}), ["p1"])
    assert abstained
    assert [c.citations for c in parsed] == [["p9"], []]  # kept as written
    assert problems == [
        "cites passages not given: ['p9']",
        "claim without citation",
        "abstained but made claims",
    ]


@pytest.mark.parametrize(
    "text",
    ["not json", '{"abstain": "maybe"}', '{"claims": []}', '{"abstain": "true", "claims": []}'],
)
def test_unparseable_reply_is_a_problem_not_an_abstention(text: str) -> None:
    abstained, claims, problems = parse_reply(reply(text), ["p1"])
    assert (abstained, claims) == (False, [])
    assert problems == ["unparseable reply"]


@pytest.mark.parametrize("stop", ["max_tokens", "refusal", "length"])
def test_unusual_stop_reason_is_a_problem(stop: str) -> None:
    _, _, problems = parse_reply(reply("", stop_reason=stop), ["p1"])
    assert problems[0] == f"stop_reason {stop}"


@pytest.mark.parametrize("stop", ["end_turn", "stop", None])
def test_normal_finish_of_either_provider_is_not_a_problem(stop: str | None) -> None:
    # Anthropic ends with end_turn, OpenAI-compatible APIs such as Groq with stop.
    _, _, problems = parse_reply(reply('{"abstain": true, "claims": []}', stop_reason=stop), [])
    assert problems == []


def test_generate_answer_is_cached_and_records_provenance(tmp_path: Path) -> None:
    prompt = load_answer_prompt(PROMPT_FILE)
    fake = FakeGenerator()
    args = ("q1", "bm25", "annual leave days", corpus(), prompt, SETTINGS, fake, tmp_path)
    first = generate_answer(*args)
    second = generate_answer(*args)
    assert len(fake.requests) == 1
    assert (first.cached, second.cached) == (False, True)
    assert first.answered
    assert first.cited() == ["p3"]
    assert first.context == ["p1", "p2", "p3", "p4"]
    assert first.model == "fake-llm-served"
    assert first.prompt_version == "answer-v1"
    assert first.lang == "en"


def test_answer_text_in_the_question_language(tmp_path: Path) -> None:
    prompt = load_answer_prompt(PROMPT_FILE)
    fake = FakeGenerator()
    abstained = generate_answer(
        "q", "bm25", "سعر سهم الشركة", corpus(), prompt, SETTINGS, fake, tmp_path
    )
    assert abstained.abstained and not abstained.answered
    assert answer_text(abstained, prompt) == prompt.messages["abstained"]["ar"]
    answered = generate_answer(
        "q", "bm25", "annual leave days", corpus(), prompt, SETTINGS, fake, tmp_path
    )
    assert answer_text(answered, prompt) == "fact [p3]"
    broken = generate_answer(
        "q", "bm25", "x", corpus(), prompt, SETTINGS, FakeGenerator(lambda r: "oops"), tmp_path
    )
    assert answer_text(broken, prompt) == "No answer was produced: unparseable reply"
