from pathlib import Path

import pytest

from arag.config import NormalizationConfig
from arag.eval.failures import (
    ALL_RULES,
    NO_HINT,
    Failure,
    FailureCause,
    cause_counts,
    cause_hints,
    check_failure_causes,
    failure_records,
    is_miss,
    load_failure_causes,
    missing_numbers,
    render_failures,
    stale_causes,
    word_coverage,
    write_failure_records,
)
from arag.eval.qrels import Question
from arag.passages import Passage

NO_RULES = NormalizationConfig(
    alef=False,
    ta_marbuta=False,
    alef_maqsura=False,
    diacritics=False,
    tatweel=False,
    digits=False,
    lam_alef=False,
    prefixes=False,
)


def _p(pid: str, text: str, lang: str = "ar", flags: list[str] | None = None) -> Passage:
    return Passage(
        passage_id=pid, doc_id="d", lang=lang, page_start=1, page_end=1, text=text,  # type: ignore[arg-type]
        flags=flags or [],
    )  # fmt: skip


def _q(text: str, category: str = "simple_ar", qid: str = "q1") -> Question:
    return Question(qid=qid, question=text, category=category, relevant=["p1"])  # type: ignore[arg-type]


def _hints(question: Question, expected: list[Passage], **kw: object) -> dict[str, str]:
    args: dict[str, object] = {
        "mapped": True, "norm": ALL_RULES, "low_coverage": 0.3, "mixed_min_share": 0.2,
    } | kw  # fmt: skip
    return cause_hints(question, expected, **args)  # type: ignore[arg-type]


def test_load_missing_file_means_nothing_confirmed(tmp_path: Path) -> None:
    assert load_failure_causes(tmp_path / "none.jsonl") == ({}, [])


def test_load_reports_bad_lines_and_repeats(tmp_path: Path) -> None:
    path = tmp_path / "causes.jsonl"
    path.write_text(
        '{"qid": "q1", "system": "bm25", "cause": "semantics"}\n'
        "\n"
        '{"qid": "q1", "system": "bm25", "cause": "chunking"}\n'
        '{"qid": "q2", "system": "bm25", "cause": "luck"}\n'
        "not json\n",
        encoding="utf-8",
    )
    causes, problems = load_failure_causes(path)
    assert set(causes) == {("q1", "bm25")}
    assert [p.split(":")[0] for p in problems] == ["line 3", "line 4", "line 5"]
    assert "listed twice" in problems[0]


def test_check_flags_unknown_and_no_answer_questions() -> None:
    causes = {
        ("q1", "bm25"): FailureCause(qid="q1", system="bm25", cause="semantics"),
        ("zz", "bm25"): FailureCause(qid="zz", system="bm25", cause="semantics"),
        ("na", "bm25"): FailureCause(qid="na", system="bm25", cause="semantics"),
    }
    questions = [_q("a"), Question(qid="na", question="b", category="no_answer", relevant=[])]
    problems = check_failure_causes(causes, questions)
    assert problems == [
        "na/bm25: no_answer questions cannot fail by cause",
        "zz/bm25: unknown qid",
    ]


def test_word_coverage_hand_example() -> None:
    # Question words {annual, leave, days, how}: annual and leave are in the passage.
    assert word_coverage("How annual leave days", "Annual leave is paid.", ALL_RULES) == 0.5
    assert word_coverage("...", "text", ALL_RULES) == 0.0


def test_word_coverage_depends_on_normalization() -> None:
    assert word_coverage("إجازة", "اجازه", NO_RULES) == 0.0
    assert word_coverage("إجازة", "اجازه", ALL_RULES) == 1.0


def test_missing_numbers_reads_both_digit_scripts() -> None:
    passage = _p("p1", "مدة التجربة ٩٠ يوما")
    assert missing_numbers("هل التجربة 90 يوما؟", [passage]) == []
    assert missing_numbers("هل التجربة 180 يوما؟", [passage]) == ["180"]


def test_hints_name_each_cause() -> None:
    expected = [_p("p1", "إجازة سنوية ٣٠ يوما", flags=["reversed"]), _p("p2", "other words")]
    hints = _hints(_q("اجازه سنويه 21 يوم", "numbers_dates"), expected, norm=NO_RULES)
    assert list(hints) == ["extraction", "chunking", "normalization", "numbers_dates"]
    assert "reversed" in hints["extraction"]
    assert "2 passages" in hints["chunking"]
    assert "off here: alef, ta_marbuta" in hints["normalization"]
    assert "lam_alef" not in hints["normalization"]
    assert "prefixes" not in hints["normalization"]
    assert hints["numbers_dates"].endswith("21")


def test_hints_for_unmapped_label_and_category() -> None:
    hints = _hints(_q("مدة التجربة", "numbers_dates"), [_p("p1", "مدة التجربة")], mapped=False)
    assert hints["chunking"].startswith("no chunk")
    assert hints["numbers_dates"] == "question category is numbers_dates"


def test_semantics_hint_for_language_gap_and_low_overlap() -> None:
    cross = _hints(_q("annual leave", "ar_to_en"), [_p("p1", "إجازة سنوية")])
    assert cross == {"semantics": "question is en, answer is ar"}
    reworded = _hints(_q("كم يوما يرتاح الموظف"), [_p("p1", "إجازة سنوية مدفوعة الأجر")])
    assert reworded == {"semantics": "only 0% of the question's words are in the passage"}


def test_no_hint_when_nothing_explains_the_miss() -> None:
    assert _hints(_q("إجازة سنوية"), [_p("p1", "إجازة سنوية")]) == {}


def test_is_miss_uses_the_top_k_only() -> None:
    assert is_miss(["a", "b", "c"], {"c"}, k=2)
    assert not is_miss(["a", "b", "c"], {"b"}, k=2)
    assert not is_miss(["a", "b"], [{"x", "b"}], k=2)
    assert is_miss(["a"], [set()], k=1)


def _failure(
    system: str, qid: str, category: str, cause: str | None, hints: dict[str, str]
) -> Failure:
    confirmed = FailureCause(qid=qid, system=system, cause=cause) if cause else None  # type: ignore[arg-type]
    return Failure(
        system, _q("سؤال", category, qid), [_p("p1", "نص متوقع " * 50, flags=["broken"])],
        [_p("p9", "نص آخر")], hints, confirmed,
    )  # fmt: skip


def test_counts_report_and_stale_causes() -> None:
    failures = [
        _failure("bm25", "q1", "simple_ar", "normalization", {"normalization": "x"}),
        _failure("bm25", "q2", "paraphrase", None, {}),
        _failure("dense", "q1", "simple_ar", None, {"semantics": "y"}),
    ]
    assert failures[1].suggested == NO_HINT
    assert cause_counts(failures) == {
        "bm25": {
            "confirmed": {"normalization": 1, "unconfirmed": 1},
            "suggested": {"normalization": 1, NO_HINT: 1},
        },
        "dense": {"confirmed": {"unconfirmed": 1}, "suggested": {"semantics": 1}},
    }
    causes = {
        ("q1", "bm25"): FailureCause(qid="q1", system="bm25", cause="normalization"),
        ("q3", "bm25"): FailureCause(qid="q3", system="bm25", cause="semantics"),
        ("q3", "other"): FailureCause(qid="q3", system="other", cause="semantics"),
    }
    stale = stale_causes(failures, causes, ["bm25", "dense"])
    assert [(c.qid, c.system) for c in stale] == [("q3", "bm25")]

    report = render_failures(failures, {"bm25": 4, "dense": 4}, 10, stale, excerpt_words=5)
    assert "no labelled passage in the top 10" in report
    assert "| bm25 | 4 | 2 |" in report
    assert "| bm25 | 0 | 0 | 1 | 0 | 0 | 1 |" in report  # confirmed per system
    assert "| simple_ar | 0 | 0 | 1 | 0 | 1 | 0 |" in report  # suggested per category
    assert "- q3 / bm25: semantics" in report
    assert report.count("### ") == 3  # every failure, none dropped
    assert "(ar, p.1, broken): نص متوقع نص متوقع نص …" in report


@pytest.mark.parametrize(("text", "shown"), [("a|b", "a\\|b"), ("a\nb", "a b")])
def test_report_keeps_tables_intact(text: str, shown: str) -> None:
    failure = _failure("bm25", "q1", "simple_ar", None, {"semantics": text})
    report = render_failures([failure], {"bm25": 1}, 10, [], excerpt_words=5)
    assert f"- semantics: {shown}\n" in report


def test_failure_records_keep_every_miss_with_its_passages(tmp_path: Path) -> None:
    expected = _p("p1", "إجازة سنوية مدتها واحد وعشرون يوما", flags=["reversed"])
    retrieved = [_p("p9", "ساعات العمل ثماني ساعات", lang="ar")]
    cause = FailureCause(qid="q2", system="bm25", cause="normalization", note="ال")
    failures = [
        Failure("dense", _q("سؤال", qid="q1"), [expected], retrieved, {}, None),
        Failure(
            "bm25", _q("الإجازة", qid="q2"), [expected], retrieved, {"normalization": "x"}, cause
        ),
    ]
    records = failure_records(failures, excerpt_words=2)
    assert [(r["system"], r["qid"]) for r in records] == [("bm25", "q2"), ("dense", "q1")]
    first = records[0]
    assert first["confirmed_cause"] == "normalization" and first["confirmed_note"] == "ال"
    assert first["suggested_cause"] == "normalization"
    assert first["expected"] == [
        {
            "passage_id": "p1", "doc_id": "d", "lang": "ar", "page_start": 1, "page_end": 1,
            "flags": ["reversed"], "excerpt": "إجازة سنوية …",
        }
    ]  # fmt: skip
    assert first["retrieved"][0]["rank"] == 1
    assert records[1]["confirmed_cause"] == "unconfirmed"
    assert records[1]["suggested_cause"] == NO_HINT

    path = tmp_path / "failures.jsonl"
    write_failure_records(path, failures, excerpt_words=2)
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2 and "إجازة" in lines[0]
