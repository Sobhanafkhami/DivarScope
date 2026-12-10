"""Text cleaning and automatic PII/phone-number redaction for listing descriptions."""

from __future__ import annotations

import html
import re
from typing import Optional

from backend.app.utils.persian_text import normalize_digits, normalize_persian_text

# Matches Iranian mobile numbers (09xxxxxxxxx, +989xxxxxxxxx, 00989xxxxxxxxx)
# and common landline formats (021xxxxxxxx, 031xxxxxxxx, etc.)
_PHONE_RE = re.compile(
    r"(?:(?:\+|00)?98[\s\-]?)?(?:0?9\d{2}|0[1-8]\d)(?:[\s\-]?\d){7,8}\b"
)
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")


def sanitize_text(
    raw_text: Optional[str], *, preserve_newlines: bool = True
) -> tuple[Optional[str], Optional[str]]:
    """Unescape HTML entities, redact personal phone numbers/emails, and normalize Persian text.

    Returns (cleaned_display_text, normalized_text).
    """
    if raw_text is None:
        return None, None

    unescaped = html.unescape(str(raw_text))
    digit_norm = normalize_digits(unescaped)
    redacted = _PHONE_RE.sub("[REDACTED_PHONE]", digit_norm)
    redacted = _EMAIL_RE.sub("[REDACTED_EMAIL]", redacted).strip()
    if not redacted:
        return None, None

    normalized = normalize_persian_text(redacted, preserve_newlines=preserve_newlines)
    return redacted, normalized
