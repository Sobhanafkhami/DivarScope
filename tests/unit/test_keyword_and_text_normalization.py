"""Unit tests for Persian/Arabic text normalization, keyword normalization, and relevance matching."""

from __future__ import annotations

import pytest

from backend.app.crawler.search.matcher import evaluate_keyword_match
from backend.app.crawler.search.normalizer import normalize_keyword
from backend.app.utils.jalali import jalali_to_gregorian, parse_divar_timestamps
from backend.app.utils.persian_text import normalize_for_matching, normalize_persian_text


def test_persian_arabic_yeh_kaf_digits_and_whitespace_normalization() -> None:
    raw = "  آيفون   ١٥   پرو  مكس  ي ك  ۱۲۳  "
    norm = normalize_persian_text(raw)
    assert norm == "آیفون 15 پرو مکس ی ک 123"

    match_key = normalize_for_matching("  آیفون ۱۵\u200cپرو  MAX  ")
    assert match_key == "ایفون 15 پرو max"


def test_keyword_normalizer_preserves_original_separately() -> None:
    nk = normalize_keyword("  iPhone 15 Pro Max  ")
    assert nk.original == "iPhone 15 Pro Max"
    assert nk.normalized == "iphone 15 pro max"
    assert nk.tokens == ("iphone", "15", "pro", "max")

    nk_fa = normalize_keyword("پرايد ۱۳۱")
    assert nk_fa.original == "پرايد ۱۳۱"
    assert nk_fa.normalized == "پراید 131"
    assert nk_fa.tokens == ("پراید", "131")

    with pytest.raises(ValueError):
        normalize_keyword("   ")


def test_keyword_matcher_modes_and_non_destructive_search_result() -> None:
    # Exact match in title (case-insensitive + Persian normalized)
    res_exact = evaluate_keyword_match(
        "iPhone 15 Pro",
        match_mode="exact",
        title="Apple iPhone 15 Pro 256GB Titanium",
    )
    assert res_exact.matched is True
    assert res_exact.match_type == "exact"
    assert "title" in res_exact.matched_in
    assert res_exact.relevance_score >= 0.90

    # Multi-token match spread across title and attributes
    res_multi = evaluate_keyword_match(
        "پراید سفید ۱۳۹۸",
        match_mode="multi_token",
        title="پراید ۱۳۱ SE بدون رنگ",
        attributes={"model": "۱۳۹۸", "color": "سفید"},
    )
    assert res_multi.matched is True
    assert res_multi.match_type == "multi_token"
    assert "title" in res_multi.matched_in
    assert "attributes" in res_multi.matched_in

    # Upstream search result without literal keyword tokens is NOT discarded
    res_fallback = evaluate_keyword_match(
        "گوشی اپل",
        match_mode="partial",
        title="موبایل ۲۵۶ گیگ در حد نو",
    )
    assert res_fallback.match_type == "search_result"
    assert res_fallback.matched_in == ["search_result"]
    assert res_fallback.relevance_score > 0.0


def test_jalali_conversion_and_divar_timestamps() -> None:
    assert jalali_to_gregorian(1405, 9, 6) == (2026, 11, 27)
    pub, upd = parse_divar_timestamps(
        "انتشار آگهی: ۳ آبان ۱۴۰۵، ۱۹:۱۹\nآخرین به‌روزرسانی: ۱۹ آذر ۱۴۰۵، ۱۲:۴۱"
    )
    assert pub is not None
    assert upd is not None
    assert upd > pub
