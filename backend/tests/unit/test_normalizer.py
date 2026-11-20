"""Persian normalizer tests (M1)."""

from hr_assistant.core.persian_text import normalize_fa


def test_arabic_chars_to_persian() -> None:
    assert "ي" not in normalize_fa("ي")
    assert "ك" not in normalize_fa("كتاب")
    assert normalize_fa("كتاب") == "کتاب"


def test_digits_to_ascii() -> None:
    assert normalize_fa("۲۶ روز") == "26 روز"
    assert normalize_fa("٢٠") == "20"
    assert normalize_fa("۱۴۰۵") == "1405"


def test_zwnj_joining() -> None:
    out = normalize_fa("می شود")
    assert "می\u200cشود" in out  # ZWNJ-joined


def test_whitespace_collapsed() -> None:
    assert normalize_fa("سلام   \n\t دنیا") == "سلام دنیا"


def test_idempotent() -> None:
    sample = "ماده   ۳ — مرخصی  استحقاقی   سالانه ۲۶ روز  می باشد"
    once = normalize_fa(sample)
    assert normalize_fa(once) == once


def test_empty_and_none_like() -> None:
    assert normalize_fa("") == ""
    assert normalize_fa("   ") == ""
