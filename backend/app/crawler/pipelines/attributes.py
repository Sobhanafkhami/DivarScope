"""Dynamic JSONB attribute normalization without category hardcoding or value fabrication."""

from __future__ import annotations

import re
from typing import Any

from backend.app.utils.persian_text import normalize_persian_text

_TRUE_STRINGS = {"دارد", "بله", "هست", "yes", "true", "موجود"}
_FALSE_STRINGS = {"ندارد", "خیر", "نیست", "no", "false", "ناموجود"}
_PURE_INT_RE = re.compile(r"^\d{1,3}(?:,\d{3})*$")
_PURE_FLOAT_RE = re.compile(r"^\d+\.\d+$")


def normalize_attribute_value(value: Any) -> Any:
    """Clean a dynamic attribute value while preserving original semantics without fabrication."""
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value
    if isinstance(value, list):
        cleaned_list = [normalize_attribute_value(v) for v in value]
        return [v for v in cleaned_list if v is not None and v != ""]
    if isinstance(value, dict):
        return normalize_attributes(value)

    text = normalize_persian_text(str(value), preserve_newlines=False)
    if not text:
        return None

    lower = text.lower()
    if lower in _TRUE_STRINGS:
        return True
    if lower in _FALSE_STRINGS:
        return False

    if _PURE_INT_RE.match(text):
        try:
            return int(text.replace(",", ""))
        except ValueError:
            pass
    if _PURE_FLOAT_RE.match(text):
        try:
            return float(text)
        except ValueError:
            pass

    return text


def normalize_attributes(raw_attributes: dict[str, Any] | None) -> dict[str, Any]:
    """Normalize keys and values of a dynamic attribute dictionary, dropping empty entries only."""
    if not isinstance(raw_attributes, dict):
        return {}
    normalized: dict[str, Any] = {}
    for raw_k, raw_v in raw_attributes.items():
        clean_k = normalize_persian_text(str(raw_k), preserve_newlines=False)
        clean_k = re.sub(r"\s+", "_", clean_k).strip("_")
        if not clean_k:
            continue
        clean_v = normalize_attribute_value(raw_v)
        if clean_v is None or clean_v == "" or clean_v == [] or clean_v == {}:
            continue
        normalized[clean_k] = clean_v
    return normalized
