import pytest

from arag.ingest.lang import Lang, detect_lang

AR = "يعمل الموظف ثماني ساعات في اليوم "
EN = "employees work eight hours per day "


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (AR * 5, "ar"),
        (EN * 5, "en"),
        (AR * 4 + EN * 1, "mixed"),  # 6 of 30 words Latin: 20% >= 10%
        (AR * 10 + "SAR", "ar"),  # 1 of 61 words Latin: below 10%
        ("short", "ar"),  # too few words: document language
    ],
)
def test_detect_lang(text: str, expected: Lang) -> None:
    assert detect_lang(text, "ar", mixed_min_share=0.10, min_words=20) == expected
