"""Shared Persian text normalizer (AGENTS.md: "one shared util; use it everywhere").

Pipeline (F1 ingest, query path, synthetic data, minutes parsing — all call this):

1. hazm Normalizer — fixes Arabic chars to Persian (ي->ی, ك->ک), ZWNJ joining
   ("می شود" -> "می‌شود"), diacritics, spacing.
2. Manual passes — Persian (۰-۹) and Arabic (٠-٩) digits -> ASCII, tatweel
   removal, whitespace collapse.

Output is storage/search-normalized text (ASCII digits); display formatting
( Jalali dates, Persian digits) is a separate presentation concern.
"""

from __future__ import annotations

import functools
import re
import unicodedata

from hazm import Normalizer

_DIGIT_MAP = {
    "۰": "0",
    "۱": "1",
    "۲": "2",
    "۳": "3",
    "۴": "4",
    "۵": "5",
    "۶": "6",
    "۷": "7",
    "۸": "8",
    "۹": "9",
    "٠": "0",
    "١": "1",
    "٢": "2",
    "٣": "3",
    "٤": "4",
    "٥": "5",
    "٦": "6",
    "٧": "7",
    "٨": "8",
    "٩": "9",
}
_DIGIT_TABLE = str.maketrans(_DIGIT_MAP)
_TATWEEL = "\u0640"
_WS = re.compile(r"\s+")


@functools.lru_cache(maxsize=1)
def _hazm_normalizer() -> Normalizer:
    return Normalizer()


def normalize_fa(text: str) -> str:
    """Normalize Persian text for storage, embedding, and lexical matching.

    Idempotent: normalize_fa(normalize_fa(x)) == normalize_fa(x).
    """
    if not text:
        return ""
    out = _hazm_normalizer().normalize(text)
    out = out.translate(_DIGIT_TABLE)
    out = out.replace(_TATWEEL, "")
    out = unicodedata.normalize("NFC", out)
    out = _WS.sub(" ", out).strip()
    return out
