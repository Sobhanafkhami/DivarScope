"""Configurable keyword matching and relevance scoring without discarding valid search results."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Optional

from backend.app.crawler.search.normalizer import normalize_keyword
from backend.app.utils.persian_text import normalize_for_matching

VALID_MATCH_MODES = {"exact", "partial", "multi_token"}


@dataclass(frozen=True)
class KeywordMatchResult:
    """Non-destructive keyword relevance assessment for a collected listing."""

    matched: bool
    match_type: str  # exact | partial | multi_token | search_result
    matched_in: list[str] = field(default_factory=list)
    relevance_score: float = 0.0
    matched_tokens: list[str] = field(default_factory=list)


def _flatten_attributes_text(attributes: Optional[dict[str, Any]]) -> str:
    if not attributes:
        return ""
    parts: list[str] = []
    for k, v in attributes.items():
        if v is None:
            continue
        if isinstance(v, (dict, list)):
            parts.append(f"{k} {json.dumps(v, ensure_ascii=False)}")
        else:
            parts.append(f"{k} {v}")
    return " ".join(parts)


def _contains_exact_phrase(haystack: str, needle: str) -> bool:
    if not haystack or not needle:
        return False
    pattern = r"(?:^|\W)" + re.escape(needle) + r"(?:$|\W)"
    return bool(re.search(pattern, haystack))


def evaluate_keyword_match(
    keyword_original: str,
    *,
    match_mode: str = "partial",
    title: Optional[str] = None,
    description: Optional[str] = None,
    category: Optional[str] = None,
    subcategory: Optional[str] = None,
    attributes: Optional[dict[str, Any]] = None,
) -> KeywordMatchResult:
    """Compute keyword match type and relevance score across listing fields.

    Never aggressively discards upstream search results: if the listing appeared in
    search results without literal field overlap, returns match_type='search_result'.
    """
    mode = (match_mode or "partial").strip().lower()
    if mode not in VALID_MATCH_MODES:
        mode = "partial"

    kw = normalize_keyword(keyword_original)
    norm_kw = kw.normalized
    tokens = kw.tokens

    fields_norm = {
        "title": normalize_for_matching(title or ""),
        "description": normalize_for_matching(description or ""),
        "category": normalize_for_matching(f"{category or ''} {subcategory or ''}"),
        "attributes": normalize_for_matching(_flatten_attributes_text(attributes)),
    }
    combined = " ".join(v for v in fields_norm.values() if v)

    matched_in: list[str] = []
    matched_tokens: set[str] = set()
    score = 0.0

    weights = {"title": 0.55, "attributes": 0.20, "category": 0.15, "description": 0.25}
    exact_hit_any = False
    partial_hit_any = False

    for fname, ftext in fields_norm.items():
        if not ftext:
            continue
        if _contains_exact_phrase(ftext, norm_kw):
            exact_hit_any = True
            matched_in.append(fname)
            matched_tokens.update(tokens)
            score += weights[fname] * 1.0
        elif norm_kw in ftext:
            partial_hit_any = True
            matched_in.append(fname)
            matched_tokens.update(tokens)
            score += weights[fname] * 0.85
        else:
            field_toks = [t for t in tokens if t in ftext]
            if field_toks:
                matched_in.append(fname)
                matched_tokens.update(field_toks)
                ratio = len(field_toks) / max(1, len(tokens))
                score += weights[fname] * 0.7 * ratio

    all_tokens_present = bool(tokens) and all(t in combined for t in tokens)
    token_coverage = len(matched_tokens) / max(1, len(tokens))

    if exact_hit_any:
        detected_type = "exact"
        score = max(score, 0.90 if "title" in matched_in else 0.75)
    elif partial_hit_any:
        detected_type = "partial"
        score = max(score, 0.80 if "title" in matched_in else 0.65)
    elif all_tokens_present:
        detected_type = "multi_token"
        score = max(score, 0.72 if "title" in matched_in else 0.58)
    elif matched_tokens:
        detected_type = "partial"
        score = max(score, 0.35 + 0.30 * token_coverage)
    else:
        detected_type = "search_result"
        matched_in = ["search_result"]
        score = 0.25

    if mode == "exact":
        is_matched = exact_hit_any
    elif mode == "multi_token":
        is_matched = exact_hit_any or partial_hit_any or all_tokens_present
    else:
        is_matched = detected_type != "search_result"

    return KeywordMatchResult(
        matched=is_matched,
        match_type=detected_type,
        matched_in=matched_in,
        relevance_score=round(min(1.0, max(0.0, score)), 4),
        matched_tokens=sorted(matched_tokens),
    )
