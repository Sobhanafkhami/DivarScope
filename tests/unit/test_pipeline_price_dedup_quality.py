"""Unit tests for universal pipeline: price, attributes, PII redaction, hashing, snapshots, and quality."""

from __future__ import annotations

from backend.app.crawler.adapters.base import RawListingData
from backend.app.crawler.pipelines.attributes import normalize_attributes
from backend.app.crawler.pipelines.dedup import compute_content_hash
from backend.app.crawler.pipelines.price import normalize_price
from backend.app.crawler.pipelines.processor import UniversalListingProcessor
from backend.app.crawler.pipelines.quality import evaluate_universal_quality
from backend.app.crawler.pipelines.sanitizer import sanitize_text
from backend.app.crawler.pipelines.snapshots import compute_listing_diff


def test_price_normalization_multi_currency_and_no_silent_guessing() -> None:
    p_toman = normalize_price("۸۹,۵۰۰,۰۰۰ تومان")
    assert p_toman.price_amount == 89_500_000
    assert p_toman.price_currency == "TOMAN"
    assert p_toman.price_type == "fixed"

    p_rial = normalize_price("500,000,000 ریال")
    assert p_rial.price_amount == 50_000_000
    assert p_rial.price_currency == "TOMAN"

    p_scale = normalize_price("18.5 میلیارد تومان")
    assert p_scale.price_amount == 18_500_000_000

    p_usd = normalize_price("$1,250 USD")
    assert p_usd.price_amount == 1250
    assert p_usd.price_currency == "USD"

    p_neg = normalize_price("توافقی")
    assert p_neg.price_amount is None
    assert p_neg.price_type == "negotiable"
    assert p_neg.flags == []

    p_free = normalize_price("رایگان")
    assert p_free.price_amount == 0
    assert p_free.price_type == "free"

    # Ambiguous currency lacking unit must NEVER be silently converted
    p_amb = normalize_price("8,500,000")
    assert p_amb.price_amount is None
    assert p_amb.price_currency == "UNKNOWN"
    assert "ambiguous_currency" in p_amb.flags


def test_dynamic_attributes_and_pii_sanitization() -> None:
    attrs = normalize_attributes(
        {
            "حافظه داخلی": "۲۵۶GB",
            "دورکاری": "دارد",
            "بیمه": "ندارد",
            "متراژ": "۱۲۰",
            "empty_field": "   ",
        }
    )
    assert attrs["حافظه_داخلی"] == "256GB"
    assert attrs["دورکاری"] is True
    assert attrs["بیمه"] is False
    assert attrs["متراژ"] == 120
    assert "empty_field" not in attrs

    clean, norm = sanitize_text("تماس با 09123456789 یا test@example.com")
    assert clean is not None and "09123456789" not in clean
    assert "[REDACTED_PHONE]" in clean
    assert "[REDACTED_EMAIL]" in clean
    assert norm is not None


def test_content_hash_and_snapshot_diff_detection() -> None:
    h1 = compute_content_hash(
        title="iPhone 15",
        description="Good",
        price_amount=89_500_000,
        price_raw="89,500,000 تومان",
        status="active",
        attributes={"storage": "256GB"},
    )
    h2 = compute_content_hash(
        title="iPhone 15",
        description="Good",
        price_amount=85_000_000,
        price_raw="85,000,000 تومان",
        status="active",
        attributes={"storage": "256GB"},
    )
    assert h1 != h2

    diff_same = compute_listing_diff(
        {"price_amount": 89_500_000, "title": "iPhone 15", "attributes": {"storage": "256GB"}},
        {"price_amount": 89_500_000, "title": "iPhone 15", "attributes": {"storage": "256GB"}},
    )
    assert diff_same.has_meaningful_change is False

    diff_changed = compute_listing_diff(
        {
            "price_amount": 89_500_000,
            "title": "iPhone 15",
            "status": "active",
            "attributes": {"storage": "256GB", "condition": "New"},
        },
        {
            "price_amount": 85_000_000,
            "title": "iPhone 15 Pro",
            "status": "active",
            "attributes": {"storage": "256GB", "condition": "Used"},
        },
    )
    assert diff_changed.has_meaningful_change is True
    assert "price_amount" in diff_changed.changed_fields
    assert "title" in diff_changed.changed_fields
    assert "attributes.condition" in diff_changed.changed_fields
    assert diff_changed.change_summary["price_amount"]["delta"] == -4_500_000


def test_universal_quality_and_end_to_end_processor() -> None:
    # A service ad with negotiable price and no fixed numeric price is still valid!
    q = evaluate_universal_quality(
        external_id="serv0001",
        canonical_url="https://divar.ir/v/serv0001",
        title="خدمات طراحی سایت",
        description="طراحی اختصاصی",
        price_amount=None,
        price_type="negotiable",
        city="تهران",
        location="جردن",
        category="خدمات",
        subcategory="رایانه",
        attributes={"پشتیبانی": "۱۲ ماه"},
    )
    assert q.is_valid is True
    assert q.quality_score == 1.0
    assert q.quality_flags == []

    # Structural failure invalidates cleanly
    q_bad = evaluate_universal_quality(
        external_id="",
        canonical_url="",
        title=None,
        description=None,
        price_amount=None,
        price_type="unknown",
        city=None,
        location=None,
        category=None,
        subcategory=None,
        attributes={},
    )
    assert q_bad.is_valid is False
    assert "missing_external_id" in q_bad.quality_flags

    processor = UniversalListingProcessor()
    raw = RawListingData(
        source_code="divar",
        external_id="elec0001",
        canonical_url="https://divar.ir/v/elec0001",
        title="آيفون ۱۵ پرو مكس",
        description="سالم، تماس 09121112233",
        price_raw="۸۹,۵۰۰,۰۰۰ تومان",
        category="کالای دیجیتال",
        subcategory="موبایل",
        city="تهران",
        location="گیشا",
        attributes={"حافظه": "۲۵۶GB", "گارانتی": "دارد"},
    )
    res = processor.process(raw, keyword_original="آیفون 15 پرو")
    assert res.is_valid is True
    assert res.listing_payload["price_amount"] == 89_500_000
    assert "09121112233" not in (res.listing_payload["description"] or "")
    assert res.listing_payload["attributes"]["گارانتی"] is True
    assert res.keyword_match is not None
    assert res.keyword_match.matched is True
