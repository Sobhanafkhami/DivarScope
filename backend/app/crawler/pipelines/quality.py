"""Domain-independent data quality validation and scoring for classified advertisements."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

# Structural defects that make a listing fundamentally unusable
BLOCKING_QUALITY_FLAGS = frozenset(
    {
        "missing_external_id",
        "missing_canonical_url",
        "empty_content",
        "invalid_price",
    }
)

_FLAG_PENALTIES: dict[str, float] = {
    "missing_external_id": 0.60,
    "missing_canonical_url": 0.40,
    "empty_content": 0.50,
    "invalid_price": 0.25,
    "missing_title": 0.20,
    "missing_description": 0.08,
    "missing_price": 0.10,
    "ambiguous_currency": 0.12,
    "missing_location": 0.10,
    "missing_category": 0.08,
    "missing_attributes": 0.05,
}


@dataclass
class QualityAssessment:
    """Universal non-destructive quality evaluation result."""

    quality_score: float
    quality_flags: list[str] = field(default_factory=list)
    is_valid: bool = True


def evaluate_universal_quality(
    *,
    external_id: Optional[str],
    canonical_url: Optional[str],
    title: Optional[str],
    description: Optional[str],
    price_amount: Optional[int],
    price_type: Optional[str],
    city: Optional[str],
    location: Optional[str],
    category: Optional[str],
    subcategory: Optional[str],
    attributes: dict[str, Any],
    initial_flags: Optional[list[str]] = None,
) -> QualityAssessment:
    """Evaluate listing completeness and structural validity without category assumptions.

    Missing optional fields reduce quality_score gracefully but do NOT invalidate an
    otherwise useful advertisement (e.g., a service ad with negotiable price).
    """
    flags: list[str] = list(initial_flags or [])

    if not external_id or not str(external_id).strip():
        flags.append("missing_external_id")
    if not canonical_url or not str(canonical_url).strip():
        flags.append("missing_canonical_url")

    has_title = bool(title and str(title).strip())
    has_desc = bool(description and str(description).strip())
    if not has_title and not has_desc:
        flags.append("empty_content")
    else:
        if not has_title:
            flags.append("missing_title")
        if not has_desc:
            flags.append("missing_description")

    if price_amount is None and price_type not in {"negotiable", "free"}:
        if "missing_price" not in flags and "ambiguous_currency" not in flags and "invalid_price" not in flags:
            flags.append("missing_price")

    if not city and not location:
        flags.append("missing_location")
    if not category and not subcategory:
        flags.append("missing_category")
    if not attributes:
        flags.append("missing_attributes")

    deduped_flags = list(dict.fromkeys(flags))
    penalty = sum(_FLAG_PENALTIES.get(f, 0.05) for f in deduped_flags)
    score = round(max(0.0, min(1.0, 1.0 - penalty)), 4)
    is_valid = not bool(set(deduped_flags) & BLOCKING_QUALITY_FLAGS)

    return QualityAssessment(
        quality_score=score,
        quality_flags=deduped_flags,
        is_valid=is_valid,
    )
