import json
from pathlib import Path

import pytest

from arag.config import JudgeConfig, LLMConfig
from arag.eval.judge import (
    Judge,
    claim_inputs,
    decision_id,
    load_judge_prompt,
    read_judgments,
    write_judgments,
)
from arag.eval.qrels import Question
from arag.generate.llm import LLMRequest
from tests.conftest import PROJECT_ROOT
from tests.eval.test_answer_metrics import answer
from tests.generate.helpers import FakeGenerator
from tests.retrievers.helpers import corpus

JUDGE = JudgeConfig(
    llm=LLMConfig(
        provider="anthropic",
        model="judge",
        max_tokens=128,
        effort="low",
        timeout_s=5,
        max_retries=0,
    ),
    prompt_file=PROJECT_ROOT / "prompts" / "judge_v1.yaml",
    labels_path=Path("unused.jsonl"),
    sample_size=10,
)
PASSAGES = {p.passage_id: p for p in corpus()}


def supported_when_days(request: LLMRequest) -> dict[str, object]:
    """Fake judge: true when the judged text mentions days, false otherwise."""
    return {"reason": "fake", "verdict": "days" in request.user.split("Claim:")[-1]}


def question(answer_text: str | None = None, category: str = "simple_ar") -> Question:
    relevant = [] if category == "no_answer" else ["p1"]
    return Question(
        qid="q", question="How long is leave?", category=category, relevant=relevant,
        answer=answer_text,
    )  # fmt: skip


def test_shipped_judge_prompt_is_valid() -> None:
    assert load_judge_prompt(JUDGE.prompt_file).version == "judge-v1"


def test_decision_id_depends_only_on_what_is_judged() -> None:
    assert decision_id("faithfulness", ["a", "b"]) == decision_id("faithfulness", ["a", "b"])
    assert decision_id("faithfulness", ["a", "b"]) != decision_id("correctness", ["a", "b"])
    assert decision_id("faithfulness", ["a", "b"]) != decision_id("faithfulness", ["a", "c"])


def test_claim_inputs_show_only_given_cited_passages() -> None:
    a = answer([["p3", "p9", "p3"]], context=["p1", "p3"])
    claim, blocks = claim_inputs(a, 0, PASSAGES)
    assert claim == "c0"
    assert blocks == f"[p3]\n{PASSAGES['p3'].text}"


def test_faithfulness_judges_each_claim(tmp_path: Path) -> None:
    fake = FakeGenerator(supported_when_days, name="judge")
    judge = Judge(JUDGE, fake, tmp_path)
    a = answer([["p3"], ["p1"], ["p9"]]).model_copy(
        update={
            "claims": [
                answer([["p3"]]).claims[0].model_copy(update={"text": "21 days"}),
                answer([["p1"]]).claims[0].model_copy(update={"text": "paid"}),
                answer([["p9"]]).claims[0].model_copy(update={"text": "made up"}),
            ]
        }
    )
    judgments = judge.faithfulness(a, question(), PASSAGES)
    assert [j.verdict for j in judgments] == [True, False, False]
    assert [j.source for j in judgments] == ["judge", "judge", "rule"]
    assert judgments[2].reason == "cites no passage that was given"
    assert len(fake.requests) == 2  # the rule decision needs no call
    assert "21 days" in fake.requests[0].user
    assert PASSAGES["p3"].text in fake.requests[0].user
    assert judgments[0].model == "judge-served"
    assert judgments[0].prompt_version == "judge-v1"
    assert [j.claim_index for j in judgments] == [0, 1, 2]


def test_correctness_needs_a_reference_and_an_answer(tmp_path: Path) -> None:
    fake = FakeGenerator(lambda r: {"reason": "same", "verdict": True}, name="judge")
    judge = Judge(JUDGE, fake, tmp_path)
    answered = answer([["p3"]])
    assert judge.correctness(answered, question()) is None
    verdict = judge.correctness(answered, question("21 days"))
    assert verdict is not None and verdict.verdict is True and verdict.source == "judge"
    assert "Reference answer (written by a person): 21 days" in fake.requests[0].user
    abstained = judge.correctness(answer(abstained=True), question("21 days"))
    assert abstained is not None
    assert (abstained.verdict, abstained.source) == (False, "rule")
    assert len(fake.requests) == 1


@pytest.mark.parametrize("reply", ["not json", json.dumps({"verdict": "yes", "reason": "r"})])
def test_unreadable_judge_reply_has_no_verdict(tmp_path: Path, reply: str) -> None:
    judge = Judge(JUDGE, FakeGenerator(lambda r: reply, name="judge"), tmp_path)
    j = judge.correctness(answer([["p3"]]), question("21 days"))
    assert j is not None
    assert j.verdict is None
    assert j.reason.startswith("unreadable judge reply")


def test_cut_off_judge_reply_has_no_verdict(tmp_path: Path) -> None:
    fake = FakeGenerator(lambda r: {"reason": "r", "verdict": True}, stop_reason="max_tokens")
    j = Judge(JUDGE, fake, tmp_path).correctness(answer([["p3"]]), question("21 days"))
    assert j is not None and j.verdict is None


def test_judge_all_and_round_trip(tmp_path: Path) -> None:
    judge = Judge(JUDGE, FakeGenerator(supported_when_days, name="judge"), tmp_path)
    dense = answer(abstained=True).model_copy(update={"system": "dense"})
    answers = {"bm25": [answer([["p3"], ["p1"]])], "dense": [dense]}
    judgments = judge.judge_all(answers, {"q": question("21 days")}, PASSAGES)
    assert [(j.system, j.metric) for j in judgments] == [
        ("bm25", "faithfulness"),
        ("bm25", "faithfulness"),
        ("bm25", "correctness"),
        ("dense", "correctness"),
    ]
    path = tmp_path / "judgments.jsonl"
    write_judgments(path, judgments)
    assert read_judgments(path) == judgments
