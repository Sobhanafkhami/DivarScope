"""End-to-end modular universal classified-ads processing pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional

from backend.app.crawler.adapters.base import RawListingData
from backend.app.crawler.pipelines.attributes import normalize_attributes
from backend.app.crawler.pipelines.dedup import compute_content_hash
from backend.app.crawler.pipelines.price import normalize_price
from backend.app.crawler.pipelines.quality import evaluate_universal_quality
from backend.app.crawler.pipelines.sanitizer import sanitize_text
from backend.app.crawler.search.matcher import KeywordMatchResult, evaluate_keyword_match
from backend.app.utils.jalali import parse_divar_timestamps, parse_jalali_datetime
from backend.app.utils.persian_text import normalize_for_matching, normalize_persian_text


@dataclass
class ProcessedListingResult:
    """Normalized, validated, hashed listing payload ready for database persistence."""

    listing_payload: dict[str, Any]
    keyword_match: Optional[KeywordMatchResult] = None
    quality_flags: list[str] = field(default_factory=list)
    quality_score: float = 1.0
    is_valid: bool = True


class UniversalListingProcessor:
    """Executes all modular normalization, cleaning, matching, hashing, and quality stages.

    A failure in any optional field never invalidates an otherwise useful advertisement.
    """

    def process(
        self,
        raw: RawListingData,
        *,
        keyword_original: Optional[str] = None,
        match_mode: str = "partial",
    ) -> ProcessedListingResult:
        # 1. Text & PII Sanitization (Title & Description)
        clean_title, norm_title_display = sanitize_text(raw.title, preserve_newlines=False)
        clean_desc, norm_desc = sanitize_text(raw.description, preserve_newlines=True)
        norm_title_search = normalize_for_matching(norm_title_display or "") or None

        # 2. Category & Location Normalization
        category = normalize_persian_text(raw.category) if raw.category else None
        subcategory = normalize_persian_text(raw.subcategory) if raw.subcategory else None
        city = normalize_persian_text(raw.city) if raw.city else None
        location = normalize_persian_text(raw.location) if raw.location else None

        # 3. Price Normalization (raw & normalized strictly separate)
        price_res = normalize_price(
            raw.price_raw,
            price_numeric_hint=raw.price_numeric_hint,
            price_currency_hint=raw.price_currency_hint,
            price_type_hint=raw.price_type_hint,
        )

        # 4. Date Normalization
        published_at: Optional[datetime] = raw.published_at
        updated_at: Optional[datetime] = raw.updated_at
        if published_at is None and raw.published_at_raw:
            pub_parsed, upd_parsed = parse_divar_timestamps(raw.published_at_raw)
            published_at = pub_parsed or parse_jalali_datetime(raw.published_at_raw)
            if updated_at is None:
                updated_at = upd_parsed

        # 5. Dynamic Attribute Normalization
        norm_attributes = normalize_attributes(raw.attributes)

        # 6. Content Hash for Deduplication & Historical Diffs
        status = (raw.status or "active").strip().lower()
        content_hash = compute_content_hash(
            title=norm_title_display or clean_title,
            description=norm_desc or clean_desc,
            price_amount=price_res.price_amount,
            price_raw=price_res.price_raw,
            status=status,
            attributes=norm_attributes,
        )

        # 7. Domain-Independent Quality Validation
        qual = evaluate_universal_quality(
            external_id=raw.external_id,
            canonical_url=raw.canonical_url,
            title=norm_title_display or clean_title,
            description=clean_desc,
            price_amount=price_res.price_amount,
            price_type=price_res.price_type,
            city=city,
            location=location,
            category=category,
            subcategory=subcategory,
            attributes=norm_attributes,
            initial_flags=price_res.flags,
        )

        # 8. Keyword Matching & Relevance Scoring (non-destructive)
        kw_match: Optional[KeywordMatchResult] = None
        if keyword_original:
            kw_match = evaluate_keyword_match(
                keyword_original,
                match_mode=match_mode,
                title=norm_title_display or clean_title,
                description=norm_desc or clean_desc,
                category=category,
                subcategory=subcategory,
                attributes=norm_attributes,
            )

        payload: dict[str, Any] = {
            "external_id": str(raw.external_id or "").strip(),
            "canonical_url": str(raw.canonical_url or "").strip(),
            "title": norm_title_display or clean_title,
            "normalized_title": norm_title_search,
            "description": clean_desc,
            "normalized_description": norm_desc,
            "category": category or None,
            "subcategory": subcategory or None,
            "city": city or None,
            "location": location or None,
            "latitude": raw.latitude,
            "longitude": raw.longitude,
            "price_amount": price_res.price_amount,
            "price_raw": price_res.price_raw,
            "price_currency": price_res.price_currency,
            "price_type": price_res.price_type,
            "seller_type": raw.seller_type,
            "attributes": norm_attributes,
            "images": list(raw.images or []),
            "published_at": published_at,
            "updated_at": updated_at,
            "status": status,
            "raw_payload": dict(raw.raw_payload or {}),
            "content_hash": content_hash,
            "quality_score": qual.quality_score,
            "quality_flags": qual.quality_flags,
            "is_valid": qual.is_valid,
        }

        return ProcessedListingResult(
            listing_payload=payload,
            keyword_match=kw_match,
            quality_flags=qual.quality_flags,
            quality_score=qual.quality_score,
            is_valid=qual.is_valid,
        )
