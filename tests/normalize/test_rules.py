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
    repair_lam_alef,
    strip_article_prefix,
)
from arag.normalize.tokenize import tokenize

ALL_ON = NormalizationConfig(
    alef=True,
    ta_marbuta=True,
    alef_maqsura=True,
    diacritics=True,
    tatweel=True,
    digits=True,
    lam_alef=True,
    prefixes=True,
)
ALL_OFF = NormalizationConfig(
    alef=False,
    ta_marbuta=False,
    alef_maqsura=False,
    diacritics=False,
    tatweel=False,
    digits=False,
    lam_alef=False,
    prefixes=False,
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
        (repair_lam_alef, "األجر األساسي", "الأجر الأساسي"),
        (strip_article_prefix, "الإجازة السنوية", "إجازة سنوية"),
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


# Words as PyMuPDF extracted them from the flagged documents (docs/ingestion_report.md),
# with the spelling a reader sees in the PDF.
@pytest.mark.parametrize(
    ("swapped", "repaired"),
    [
        ("األجر", "الأجر"),  # article + hamza-above alef
        ("اإلدارة", "الإدارة"),  # article + hamza-below alef
        ("اآلتية", "الآتية"),  # article + madda alef
        ("االلتزام", "الالتزام"),  # article + bare alef
        ("باأللفاظ", "بالألفاظ"),  # proclitic ب
        ("واإلجراءات", "والإجراءات"),  # proclitic و
        ("ال يدخل", "لا يدخل"),  # the word لا
        ("إال أن", "إلا أن"),  # the word إلا
        ("وال يستغرق", "ولا يستغرق"),  # و + لا
    ],
)
def test_repair_lam_alef_fixes_extraction_swaps(swapped: str, repaired: str) -> None:
    assert repair_lam_alef(swapped) == repaired


@pytest.mark.parametrize(
    "text",
    [
        "الأجر والإجازة بالألفاظ",  # already correct
        "العمال",  # real word with ا then ل inside it
        "خالل",  # a swap inside a word: ambiguous, left alone
        "الالتزام",  # correct form of the repaired االلتزام
        "تأال",  # ال at the end of a longer word is not the word لا
    ],
)
def test_repair_lam_alef_leaves_correct_and_ambiguous_words(text: str) -> None:
    assert repair_lam_alef(text) == text


def test_repair_lam_alef_inside_a_sentence() -> None:
    text = "تقرير مجلس اإلدارة، ال يجوز تخفيض األجر."
    assert repair_lam_alef(text) == "تقرير مجلس الإدارة، لا يجوز تخفيض الأجر."


@pytest.mark.parametrize(
    ("word", "stem"),
    [
        ("الإجازة", "إجازة"),
        ("والأجر", "أجر"),
        ("فالعامل", "عامل"),
        ("بالنسبة", "نسبة"),
        ("كالآتي", "آتي"),
        ("للعامل", "عامل"),  # ل + ال is written لل
        ("وللعامل", "عامل"),
        ("فللموظف", "موظف"),
        ("اللغة", "لغة"),  # only the article goes, the word's own lam stays
        ("الـمـادة", "مـادة"),  # tatweel after the article goes with it
        ("الـى", "الـى"),  # one letter after the tatweel: kept
    ],
)
def test_strip_article_prefix(word: str, stem: str) -> None:
    assert strip_article_prefix(word) == stem


@pytest.mark.parametrize(
    "text",
    [
        "الى",  # one letter would remain
        "لله",  # one letter would remain
        "الـي",  # إلى stretched with tatweel: tatweel is not a letter
        "إجازة",  # no article
        "وكالة",  # و + كالة: no article
        "أجر",  # no article
        "Al Rajhi",  # Latin script
    ],
)
def test_strip_article_prefix_keeps_short_and_bare_words(text: str) -> None:
    assert strip_article_prefix(text) == text


def test_strip_article_prefix_only_at_word_start() -> None:
    assert strip_article_prefix("المادة (الأولى)، والعمل") == "مادة (أولى)، عمل"
    assert strip_article_prefix("مالالتزام") == "مالالتزام"


def test_lam_alef_repair_then_prefix_strip() -> None:
    only_new = ALL_OFF.model_copy(update={"lam_alef": True, "prefixes": True})
    assert normalize("األجر اإلضافي", only_new) == "أجر إضافي"


def test_new_rules_off_leave_swapped_text_visible() -> None:
    assert normalize("األجر الإجازة", ALL_OFF) == "األجر الإجازة"


def test_query_and_passage_match_after_repair() -> None:
    only_repair = ALL_OFF.model_copy(update={"lam_alef": True})
    query = tokenize(normalize("ما هو الأجر؟", only_repair))
    passage = tokenize(normalize("يستحق العامل األجر كاملا", only_repair))
    assert "الأجر" in set(query) & set(passage)
