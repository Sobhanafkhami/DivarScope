"""Keyword validation and Persian/Arabic/Latin normalization."""

from __future__ import annotations

import re
from dataclasses import dataclass

from backend.app.utils.persian_text import normalize_for_matching, normalize_persian_text

_TOKEN_SPLIT_RE = re.compile(r"[\s,،;|/\\\-_]+")


@dataclass(frozen=True)
class NormalizedKeyword:
    """Keeps original user keyword and normalized matching representation strictly separate."""

    original: str
    display_clean: str
    normalized: str
    tokens: tuple[str, ...]


def normalize_keyword(raw_keyword: str) -> NormalizedKeyword:
    """Validate and normalize a user-provided search keyword (Persian, Arabic, or English)."""
    if not raw_keyword or not str(raw_keyword).strip():
        raise ValueError("Keyword must be a non-empty string.")

    original = str(raw_keyword).strip()
    display_clean = normalize_persian_text(original, preserve_newlines=False)
    normalized = normalize_for_matching(original)
    if not normalized:
        raise ValueError("Keyword contains no searchable characters after normalization.")

    tokens = tuple(tok for tok in _TOKEN_SPLIT_RE.split(normalized) if tok)
    return NormalizedKeyword(
        original=original,
        display_clean=display_clean,
        normalized=normalized,
        tokens=tokens,
    )
