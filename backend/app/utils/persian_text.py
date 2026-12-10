"""Core Persian/Arabic character normalization, numeral conversion, and keyword cleaning utilities."""

from __future__ import annotations

import re
import unicodedata

# Bidirectional control marks and zero-width noise (preserving ZWNJ U+200C separately)
_BIDI_CONTROL_RE = re.compile(r"[\u200e\u200f\u202a-\u202e\u2060\u2066-\u2069\ufeff\u200b\u200d]")
_ARABIC_DIACRITICS_RE = re.compile(r"[\u064b-\u065f\u0670\u0640]")
_MULTI_SPACE_RE = re.compile(r"[ \t\r\f\v\u00a0]+")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")

PERSIAN_TO_ASCII_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")
ARABIC_TO_ASCII_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")

CHAR_NORMALIZATION_MAP = str.maketrans(
    {
        "ي": "ی",
        "ى": "ی",
        "ئ": "ی",
        "ك": "ک",
        "ة": "ه",
        "ۀ": "ه",
        "ؤ": "و",
        "أ": "ا",
        "إ": "ا",
        "ٱ": "ا",
        "آ": "آ",
        "٬": ",",
        "٫": ".",
        "،": ",",
        "؛": ";",
    }
)


def normalize_digits(text: str) -> str:
    """Convert Persian and Arabic-Indic numerals to ASCII digits."""
    if not text:
        return ""
    return text.translate(PERSIAN_TO_ASCII_DIGITS).translate(ARABIC_TO_ASCII_DIGITS)


def strip_bidi_controls(text: str) -> str:
    """Remove invisible Unicode directional markers, BOM, and zero-width joiners."""
    if not text:
        return ""
    return _BIDI_CONTROL_RE.sub("", text)


def normalize_persian_text(text: str, *, preserve_newlines: bool = False) -> str:
    """Normalize Arabic/Persian Yeh/Kaf, diacritics, digits, ZWNJ, and whitespace."""
    if not text:
        return ""
    cleaned = unicodedata.normalize("NFC", text)
    cleaned = strip_bidi_controls(cleaned)
    cleaned = _ARABIC_DIACRITICS_RE.sub("", cleaned)
    cleaned = cleaned.translate(CHAR_NORMALIZATION_MAP)
    cleaned = normalize_digits(cleaned)
    cleaned = re.sub(r"\u200c+", "\u200c", cleaned)
    if preserve_newlines:
        lines = [_MULTI_SPACE_RE.sub(" ", line).strip() for line in cleaned.splitlines()]
        cleaned = "\n".join(lines)
        cleaned = _MULTI_NEWLINE_RE.sub("\n\n", cleaned).strip()
    else:
        cleaned = _MULTI_SPACE_RE.sub(" ", cleaned.replace("\n", " ")).strip()
    return cleaned


def normalize_for_matching(text: str) -> str:
    """Produce a case-folded, ZWNJ-spaced, Persian-normalized string for keyword matching."""
    if not text:
        return ""
    norm = normalize_persian_text(text, preserve_newlines=False)
    # Treat ZWNJ, hyphens, slashes, and underscores equivalently as spaces for robust matching
    norm = norm.replace("\u200c", " ")
    # Normalize Persian Alef-with-madda for looser search equivalence (e.g. آیفون vs ایفون)
    norm = norm.replace("آ", "ا")
    norm = norm.lower()
    norm = _MULTI_SPACE_RE.sub(" ", norm).strip()
    return norm
