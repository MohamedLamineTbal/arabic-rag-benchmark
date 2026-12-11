"""Display text: the lam-alef repair is applied only to flagged text."""

from arag.normalize.display import display_text


def test_flagged_text_is_repaired_for_display() -> None:
    text = "مدة اإلجازة السنوية ثلاثون يوماً و ال تقل عن ذلك"
    assert display_text(text, ["swapped_lam_alef"]) == (
        "مدة الإجازة السنوية ثلاثون يوماً و لا تقل عن ذلك"
    )


def test_unflagged_text_is_shown_as_extracted() -> None:
    # Without the flag nothing changes, even text that looks swapped.
    text = "اإلجازة"
    assert display_text(text, []) == text
    assert display_text(text, ["broken"]) == text


def test_english_text_is_unchanged() -> None:
    assert display_text("Annual leave is 21 days", ["swapped_lam_alef"]) == (
        "Annual leave is 21 days"
    )
