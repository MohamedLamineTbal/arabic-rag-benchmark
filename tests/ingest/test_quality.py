import pytest

from arag.config import QualityConfig
from arag.ingest.quality import (
    FLAG_BROKEN,
    FLAG_EMPTY,
    FLAG_REVERSED,
    FLAG_SWAPPED_LAM_ALEF,
    assess_page,
)

CFG = QualityConfig(
    empty_max_chars=20,
    reversed_min_matches=3,
    reversed_max_share=0.5,
    broken_max_share=0.15,
    report_examples=2,
)
GOOD_AR = "يعمل الموظف في الشركة من الصباح إلى المساء على مشروع التي هذه بين " * 2


def test_good_arabic_page_has_no_flags() -> None:
    assert assess_page(GOOD_AR, CFG).flags == ()


def test_empty_page() -> None:
    assert assess_page("  12 \n", CFG).flags == (FLAG_EMPTY,)


def test_reversed_page() -> None:
    reversed_text = " ".join(word[::-1] for word in GOOD_AR.split())
    assert FLAG_REVERSED in assess_page(reversed_text, CFG).flags


def test_too_few_common_words_cannot_be_judged_reversed() -> None:
    assert FLAG_REVERSED not in assess_page("يف نم " + "كلمة " * 30, CFG).flags


def test_presentation_forms_mark_page_broken() -> None:
    assert FLAG_BROKEN in assess_page("ﻳﺤﻖ ﻟﻠﻌﺎﻣﻞ ﺍﻟﺤﺼﻮﻝ ﻋﻠﻰ ﺇﺟﺎﺯﺓ", CFG).flags


@pytest.mark.parametrize(
    ("text", "flagged"),
    [
        ("األجر الفعلي واإلدارة " + GOOD_AR, True),  # swapped: الأجر, والإدارة
        ("الأجر الفعلي والإدارة " + GOOD_AR, False),
    ],
)
def test_swapped_lam_alef(text: str, flagged: bool) -> None:
    assert (FLAG_SWAPPED_LAM_ALEF in assess_page(text, CFG).flags) is flagged
