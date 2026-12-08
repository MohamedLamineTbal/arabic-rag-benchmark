"""Regenerate the small fixture PDFs used by the tests.

Run from the project root: `uv run python -m tests.fixtures.make_fixtures`.
The PDFs are committed, so tests do not depend on fonts installed on the machine.
The texts are invented for tests; they are not benchmark questions or documents.
"""

from pathlib import Path

import pymupdf

FONT = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
OUT = Path(__file__).parent / "pdfs"

AR_PAGES = [
    [
        "يحق للعامل الحصول على إجازة سنوية مدتها واحد وعشرون يوما مدفوعة الأجر.",
        "تزاد الإجازة إلى ثلاثين يوما إذا أمضى العامل خمس سنوات في الخدمة.",
    ],
    [
        "يجب على صاحب العمل دفع أجر العامل في موعده المحدد.",
        "تكون مدة فترة التجربة تسعين يوما ويجوز تمديدها باتفاق مكتوب.",
    ],
    [
        "تحمي الشركة البيانات الشخصية للعملاء ولا تشاركها مع أي جهة.",
        "يحق للعميل طلب نسخة من بياناته الشخصية في أي وقت.",
    ],
    [
        "يعمل الموظف ثماني ساعات في اليوم وثماني وأربعين ساعة في الأسبوع.",
        "تخفض ساعات العمل في شهر رمضان إلى ست ساعات في اليوم.",
    ],
]
EN_PAGES = [
    [
        "Employees are entitled to annual leave of twenty one days with full pay.",
        "The probation period lasts ninety days and may be extended by written evalu-",
        "ation agreement.",
    ],
    [
        "The company protects customer personal data and never sells it.",
        "Customers may request a copy of their personal data at any time.",
    ],
    [
        "Net profit for the year rose by sixteen percent compared with last year.",
        "The board recommends a cash dividend for shareholders.",
    ],
    [
        "Working hours are eight hours per day and forty eight hours per week.",
        "During Ramadan working hours are reduced to six hours per day.",
    ],
]
HEADER_AR = "شركة المثال - دليل الموظف"
HEADER_EN = "Example Co. - Employee Handbook"


def _write(path: Path, pages: list[list[str]], header: str, reverse_arabic: bool) -> None:
    """Write a PDF; Arabic lines are inserted reversed so extraction returns logical order."""
    doc = pymupdf.open()
    for number, lines in enumerate(pages, start=1):
        page = doc.new_page()
        rows = [header, *lines, str(number)]
        for row, text in enumerate(rows):
            stored = text[::-1] if reverse_arabic else text
            page.insert_text((50, 80 + 30 * row), stored, fontfile=str(FONT), fontname="dv")
    doc.subset_fonts()
    doc.save(path, garbage=4, deflate=True)


def main() -> None:
    """Write the three fixture PDFs."""
    OUT.mkdir(parents=True, exist_ok=True)
    _write(OUT / "fixture_ar.pdf", AR_PAGES, HEADER_AR, reverse_arabic=True)
    _write(OUT / "fixture_en.pdf", EN_PAGES, HEADER_EN, reverse_arabic=False)
    _write(OUT / "fixture_reversed_ar.pdf", AR_PAGES[:2], HEADER_AR, reverse_arabic=False)


if __name__ == "__main__":
    main()
