import pytest

from arag.config import NormalizationConfig
from arag.normalize.rules import (
    RULES,
    normalize,
    normalize_alef,
    normalize_alef_maqsura,
    normalize_digits,
    normalize_ta_marbuta,
    remove_diacritics,
    remove_tatweel,
)
from arag.normalize.tokenize import tokenize

ALL_ON = NormalizationConfig(
    alef=True, ta_marbuta=True, alef_maqsura=True, diacritics=True, tatweel=True, digits=True
)
ALL_OFF = NormalizationConfig(
    alef=False, ta_marbuta=False, alef_maqsura=False, diacritics=False, tatweel=False, digits=False
)


@pytest.mark.parametrize(
    ("rule", "before", "after"),
    [
        (normalize_alef, "أحمد إلى آخر ٱلله", "احمد الى اخر الله"),
        (normalize_ta_marbuta, "شركة المدينة", "شركه المدينه"),
        (normalize_alef_maqsura, "على مستشفى", "علي مستشفي"),
        (remove_diacritics, "العَمَلُ مُدَّةً", "العمل مدة"),
        (remove_tatweel, "مبــــــادئ", "مبادئ"),
        (normalize_digits, "المادة ٧٥ و۱۲", "المادة 75 و12"),
    ],
)
def test_each_rule(rule: object, before: str, after: str) -> None:
    assert callable(rule)
    assert rule(before) == after


@pytest.mark.parametrize("rule", list(RULES.values()))
def test_rules_leave_english_alone(rule: object) -> None:
    assert callable(rule)
    assert rule("Article 75 (b) applies.") == "Article 75 (b) applies."


def test_rules_match_config_fields() -> None:
    assert set(RULES) == set(NormalizationConfig.model_fields)


def test_all_rules_together() -> None:
    assert normalize("إجازَةٌ سَنَويّة مـدتها ٢١ يوماً حتى", ALL_ON) == "اجازه سنويه مدتها 21 يوما حتي"


def test_rules_off_change_nothing() -> None:
    text = "إجازَةٌ ٢١ حتى"
    assert normalize(text, ALL_OFF) == text


def test_one_rule_at_a_time() -> None:
    only_digits = ALL_OFF.model_copy(update={"digits": True})
    assert normalize("أجر ٢١", only_digits) == "أجر 21"


def test_tokenize_drops_punctuation_and_lowercases() -> None:
    assert tokenize("Article (75): الأجر، والإجازة.") == ["article", "75", "الأجر", "والإجازة"]


def test_tokenize_keeps_diacritics_inside_words() -> None:
    assert tokenize("العَمَلُ مُدَّةً") == ["العَمَلُ", "مُدَّةً"]
