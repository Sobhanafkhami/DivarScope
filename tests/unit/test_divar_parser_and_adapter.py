"""Unit & fixture tests for universal DivarParser (6 categories), SSR HTML, and robots.txt policy."""

from __future__ import annotations

from pathlib import Path

import pytest

from backend.app.crawler.adapters.base import AccessRestrictedError, RobotsDisallowedError, SearchRequest
from backend.app.crawler.adapters.divar import DivarSourceAdapter
from backend.app.crawler.parsers.divar_parser import DivarParser
from backend.app.crawler.policies.compliance import RobotsComplianceChecker, inspect_response_for_restriction
from tests.conftest import FIXTURES_DIR, build_divar_mock_client, load_divar_fixture_json


def test_divar_robots_policy_and_search_urls() -> None:
    robots_txt = (
        "User-agent: *\n"
        "Disallow: /my-divar/*\n"
        "Disallow: /new\n"
        "Disallow: /s/*/*?*q=*\n"
        "Disallow: /adminbot\n"
    )
    checker = RobotsComplianceChecker(
        user_agent="DivarScope/1.0",
        explicit_disallow_prefixes=("/my-divar", "/new", "/adminbot"),
        robots_text=robots_txt,
    )
    assert checker.is_allowed("https://divar.ir/s/tehran?q=iphone") is True
    assert checker.is_allowed("https://divar.ir/v/elec0001") is True
    assert checker.is_allowed("https://divar.ir/my-divar/profile") is False
    assert checker.is_allowed("https://divar.ir/new") is False
    assert checker.is_allowed("https://divar.ir/adminbot") is False
    assert checker.is_allowed("https://divar.ir/s/tehran/buy-apartment?q=test") is False

    adapter = DivarSourceAdapter(client=build_divar_mock_client())
    req = SearchRequest(keyword="آیفون ۱۵", normalized_keyword="ایفون 15", cities=["tehran"])
    ssr_url = adapter.build_ssr_search_url(req, page_number=2)
    assert ssr_url.startswith("https://divar.ir/s/tehran?")
    assert "page=1" in ssr_url

    api_payload = adapter.build_api_search_payload(req)
    assert api_payload["city_ids"] == ["1"]
    assert api_payload["search_data"]["query"] == "آیفون ۱۵"
    assert api_payload["search_data"]["form_data"]["data"]["category"]["str"]["value"] == "ROOT"

    # Multi-city / nationwide city resolution
    assert len(DivarSourceAdapter.resolve_city_ids(["all"])) >= 5
    assert DivarSourceAdapter.resolve_city_ids(["تهران", "اصفهان"]) == ["1", "4"]


def test_restriction_detection_blocks_http_and_captcha() -> None:
    with pytest.raises(AccessRestrictedError):
        inspect_response_for_restriction(429, "rate limited", "https://api.divar.ir/v8/postlist/w/search")
    with pytest.raises(AccessRestrictedError):
        inspect_response_for_restriction(403, "Forbidden", "https://divar.ir")
    with pytest.raises(AccessRestrictedError):
        inspect_response_for_restriction(200, "<html>cf-turnstile challenge</html>", "https://divar.ir")
    with pytest.raises(AccessRestrictedError):
        inspect_response_for_restriction(200, '{"hasSSRUnauthorizedError": true}', "https://divar.ir")


@pytest.mark.parametrize(
    ("fixture_name", "expected_cat", "expected_attr_key"),
    [
        ("detail_elec0001.json", "کالای دیجیتال", "storage"),
        ("detail_veh00001.json", "وسایل نقلیه", "mileage"),
        ("detail_real0001.json", "املاک", "area"),
        ("detail_job00001.json", "استخدام و کاریابی", "employment_type"),
        ("detail_furn0001.json", "خانه و آشپزخانه", "material"),
        ("detail_serv0001.json", "خدمات", "پشتیبانی_فنی"),
    ],
)
def test_universal_parser_handles_all_six_classified_categories(
    fixture_name: str, expected_cat: str, expected_attr_key: str
) -> None:
    parser = DivarParser()
    data = load_divar_fixture_json(fixture_name)
    raw = parser.parse_detail_api_response(data)

    assert raw.source_code == "divar"
    assert raw.external_id
    assert raw.canonical_url.startswith("https://divar.ir/v/")
    assert raw.title
    assert raw.category == expected_cat
    assert expected_attr_key in raw.attributes
    # Critical privacy rule: contact section must NEVER be preserved in raw_payload
    assert "contact" not in raw.raw_payload


def test_ssr_html_search_and_detail_parsing() -> None:
    parser = DivarParser()
    search_html = (FIXTURES_DIR / "ssr_search_iphone.html").read_text(encoding="utf-8")
    search_res = parser.parse_ssr_search_html(
        search_html, page_number=1, page_url="https://divar.ir/s/tehran?q=iphone"
    )
    assert len(search_res.refs) == 1
    assert search_res.refs[0].external_id == "ssrTok01"

    detail_html = (FIXTURES_DIR / "ssr_detail_ssrTok01.html").read_text(encoding="utf-8")
    raw = parser.parse_ssr_detail_html(detail_html, source_url="https://divar.ir/v/ssrTok01")
    assert raw.external_id == "ssrTok01"
    assert raw.attributes.get("brand") == "Apple"
    assert len(raw.images) == 1


@pytest.mark.asyncio
async def test_divar_adapter_search_pagination_and_detail_offline() -> None:
    client = build_divar_mock_client()
    adapter = DivarSourceAdapter(config={"min_delay_sec": 0.0}, client=client)
    try:
        req = SearchRequest(keyword="iPhone", normalized_keyword="iphone", cities=["tehran"], request_delay_sec=0.0)
        p1 = await adapter.search_keyword(req)
        assert len(p1.refs) == 3
        assert p1.has_next_page is True
        assert p1.next_cursor is not None

        p2 = await adapter.search_keyword(req, cursor=p1.next_cursor)
        assert len(p2.refs) == 3
        assert p2.has_next_page is False

        detail = await adapter.fetch_listing_detail(p1.refs[0], req)
        assert detail.external_id == "elec0001"
        assert detail.attributes["storage"] == "256GB"
        assert detail.seller_type == "business:premium-panel"

        # Verify explicit block on disallowed category+q URL
        with pytest.raises(RobotsDisallowedError):
            await adapter._check_robots_allowed("https://divar.ir/s/tehran/buy-apartment?q=test")
    finally:
        await adapter.close()
