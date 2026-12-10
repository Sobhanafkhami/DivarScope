"""Category-agnostic parser for Divar public JSON API and SSR HTML responses."""

from __future__ import annotations

import json
import re
from typing import Any, Optional

from bs4 import BeautifulSoup

from backend.app.crawler.adapters.base import (
    AccessRestrictedError,
    DiscoveredListingRef,
    EmptyResponseError,
    PaginationCursor,
    RawListingData,
    SearchPageResult,
)
from backend.app.utils.jalali import parse_divar_timestamps
from backend.app.utils.persian_text import normalize_persian_text

_PRELOADED_STATE_RE = re.compile(
    r"window\.__PRELOADED_STATE__\s*=\s*(\{.*?\})\s*;?\s*</script>", re.DOTALL
)
_TOKEN_FROM_URL_RE = re.compile(r"/v/(?:[^/]+/)?([A-Za-z0-9_-]{6,20})/?$")
_SUBTITLE_LOCATION_RE = re.compile(r"در\s+(.+)$")

# Common Persian price row titles across ALL classified categories
_PRIMARY_PRICE_KEYS = (
    "قیمت کل",
    "قیمت فروش",
    "قیمت",
    "قیمت پایه",
    "ودیعه",
    "اجاره ماهانه",
    "اجاره",
    "حقوق ماهانه",
    "حقوق",
    "دستمزد",
    "مبلغ",
)

_RENT_KEYS = ("ودیعه", "اجاره", "اجاره ماهانه")
_SALARY_KEYS = ("حقوق", "حقوق ماهانه", "دستمزد")

# Well-known Persian attribute labels -> canonical English snake_case keys (unknown labels preserved cleanly!)
PERSIAN_ATTRIBUTE_KEY_MAP: dict[str, str] = {
    "برند و مدل": "brand_model",
    "برند": "brand",
    "مدل": "model",
    "حافظه داخلی": "storage",
    "حافظه": "storage",
    "مقدار رم": "ram",
    "رم": "ram",
    "وضعیت": "condition",
    "رنگ": "color",
    "اصالت برند": "authenticity",
    "تعداد سیم کارت": "sim_slots",
    "متراژ": "area",
    "ساخت": "building_year",
    "سال ساخت": "year",
    "اتاق": "rooms",
    "طبقه": "floor",
    "تعداد کل طبقات ساختمان": "total_floors",
    "آسانسور": "elevator",
    "پارکینگ": "parking",
    "انباری": "storage_room",
    "بالکن": "balcony",
    "سند": "deed_type",
    "کارکرد": "mileage",
    "نوع سوخت": "fuel_type",
    "گیربکس": "gearbox",
    "وضعیت بدنه": "body_condition",
    "وضعیت شاسی ها": "chassis_condition",
    "وضعیت موتور": "engine_condition",
    "بیمه شخص ثالث": "insurance_months",
    "نوع همکاری": "employment_type",
    "سابقه کار": "experience_required",
    "ساعات کاری": "working_hours",
    "جنسیت": "gender",
    "بیمه": "insurance",
    "دورکاری": "remote_work",
    "جنس": "material",
    "تعداد نفرات": "seating_capacity",
    "گارانتی": "warranty",
    "امکان معاوضه": "exchangeable",
    "قیمت هر متر": "price_per_sqm",
    "ودیعه": "deposit",
    "اجاره ماهانه": "monthly_rent",
    "حقوق": "salary",
    "حقوق ماهانه": "monthly_salary",
}


class DivarParser:
    """Universal parser extracting dynamic attributes and common fields from Divar public data."""

    @staticmethod
    def extract_token_from_url(url: str) -> Optional[str]:
        if not url:
            return None
        match = _TOKEN_FROM_URL_RE.search(url.split("?")[0].rstrip("/"))
        return match.group(1) if match else None

    @staticmethod
    def extract_jsonld_blocks(html: str) -> list[Any]:
        soup = BeautifulSoup(html, "lxml")
        blocks: list[Any] = []
        for tag in soup.find_all("script", attrs={"type": "application/ld+json"}):
            raw = (tag.string or tag.get_text() or "").strip()
            if not raw:
                continue
            try:
                blocks.append(json.loads(raw))
            except json.JSONDecodeError:
                continue
        return blocks

    @staticmethod
    def extract_preloaded_state(html: str) -> dict[str, Any]:
        match = _PRELOADED_STATE_RE.search(html)
        if not match:
            return {}
        try:
            data = json.loads(match.group(1))
            return data if isinstance(data, dict) else {}
        except json.JSONDecodeError:
            return {}

    # ------------------------------------------------------------------
    # Public JSON API Parsing (api.divar.ir/v8/postlist/w/search & posts-v2)
    # ------------------------------------------------------------------

    def parse_search_api_response(
        self,
        data: dict[str, Any],
        *,
        page_number: int,
        page_url: str,
    ) -> SearchPageResult:
        """Parse POST /v8/postlist/w/search JSON into discovered listing references + cursor."""
        if not isinstance(data, dict):
            return SearchPageResult(
                page_number=page_number,
                page_url=page_url,
                refs=[],
                has_next_page=False,
                is_empty_shell=True,
            )

        refs_by_id: dict[str, DiscoveredListingRef] = {}
        list_widgets = data.get("list_widgets") or []
        for widget in list_widgets:
            if not isinstance(widget, dict):
                continue
            wt = str(widget.get("widget_type") or "")
            wdata = widget.get("data") or {}
            if not isinstance(wdata, dict):
                continue

            action_payload = (wdata.get("action") or {}).get("payload") or {}
            token = action_payload.get("token") or wdata.get("token")
            if not isinstance(token, str) or not token.strip():
                continue
            token = token.strip()
            if token in refs_by_id:
                continue

            web_info = action_payload.get("web_info") or {}
            title = wdata.get("title") or web_info.get("title")
            price_hint = wdata.get("middle_description_text") or wdata.get("top_description_text")
            bottom_text = wdata.get("bottom_description_text")
            city_hint = web_info.get("city_persian")
            district_hint = web_info.get("district_persian") or bottom_text
            img_url = wdata.get("image_url")
            if isinstance(img_url, dict):
                img_url = img_url.get("src") or img_url.get("url")

            refs_by_id[token] = DiscoveredListingRef(
                external_id=token,
                canonical_url=f"https://divar.ir/v/{token}",
                source_code="divar",
                title=str(title).strip() if title else None,
                price_raw=str(price_hint).strip() if price_hint else None,
                location=str(district_hint).strip() if district_hint else None,
                city=str(city_hint).strip() if city_hint else None,
                thumbnail_url=str(img_url).strip() if img_url else None,
                extra_hints={
                    "widget_type": wt,
                    "top_description": wdata.get("top_description_text"),
                    "middle_description": wdata.get("middle_description_text"),
                    "bottom_description": bottom_text,
                    "category_persian": web_info.get("category_slug_persian"),
                },
            )

        pagination = data.get("pagination") or {}
        has_next = bool(pagination.get("has_next_page", False))
        pag_data = pagination.get("data")
        next_cursor = None
        if has_next and isinstance(pag_data, dict):
            next_cursor = PaginationCursor(
                page_number=page_number + 1,
                cursor_token=str(pag_data.get("last_post_date") or pag_data.get("page") or ""),
                opaque_data={"pagination_data": pag_data},
            )

        return SearchPageResult(
            page_number=page_number,
            page_url=page_url,
            refs=list(refs_by_id.values()),
            has_next_page=has_next and bool(refs_by_id),
            next_cursor=next_cursor,
            request_status="200 OK",
            is_empty_shell=False,
        )

    def parse_detail_api_response(
        self,
        data: dict[str, Any],
        *,
        fallback_ref: Optional[DiscoveredListingRef] = None,
    ) -> RawListingData:
        """Parse GET /v8/posts-v2/web/{token} JSON into a category-agnostic RawListingData."""
        if not isinstance(data, dict) or not data:
            raise EmptyResponseError("Empty detail JSON returned by Divar API.")

        share = data.get("share") or {}
        seo = data.get("seo") or {}
        web_info = seo.get("web_info") or seo.get("webInfo") or {}
        city_obj = data.get("city") or {}
        webengage = data.get("webengage") or {}

        sections = self._sections_to_map(data.get("sections"))
        token = (
            str(data.get("token") or "").strip()
            or self.extract_token_from_url(str(share.get("web_url") or ""))
            or (fallback_ref.external_id if fallback_ref else "")
        )
        canonical_url = (
            str(share.get("web_url") or "").strip()
            or (f"https://divar.ir/v/{token}" if token else "")
            or (fallback_ref.canonical_url if fallback_ref else "")
        )

        # Category & Subcategory from BREADCRUMB + category field
        category, subcategory = self._extract_categories(
            sections=sections,
            webengage=webengage,
            raw_category=data.get("category"),
            web_info=web_info,
        )

        # Title, timestamps, location subtitle
        title = web_info.get("title") or share.get("title") or (fallback_ref.title if fallback_ref else None)
        published_at_raw: Optional[str] = None
        subtitle_location: Optional[str] = None
        for widget in sections.get("TITLE", []):
            wt, wdata = self._widget_type_and_data(widget)
            if wt == "LEGEND_TITLE_ROW":
                if not title and wdata.get("title"):
                    title = str(wdata["title"])
                if wdata.get("subtitle"):
                    subtitle_location = str(wdata["subtitle"])
            elif wt == "EXPANDABLE_SECTION":
                if not subtitle_location and wdata.get("title"):
                    subtitle_location = str(wdata["title"])
                for sub in wdata.get("widget_list") or []:
                    sdata = (sub.get("data") or {}) if isinstance(sub, dict) else {}
                    txt = sdata.get("text")
                    if isinstance(txt, str) and ("انتشار" in txt or "روز" in txt):
                        published_at_raw = txt
                        break

        published_at, updated_at = parse_divar_timestamps(published_at_raw)

        # City & Location (neighborhood / area)
        city = (
            web_info.get("city_persian")
            or (city_obj.get("name") if isinstance(city_obj, dict) else None)
            or (fallback_ref.city if fallback_ref else None)
        )
        location = web_info.get("district_persian") or (
            fallback_ref.location if fallback_ref else None
        )
        if not location and subtitle_location:
            m = _SUBTITLE_LOCATION_RE.search(subtitle_location)
            if m:
                location = m.group(1).strip()

        # Description
        description: Optional[str] = None
        desc_parts: list[str] = []
        for widget in sections.get("DESCRIPTION", []):
            wt, wdata = self._widget_type_and_data(widget)
            if wt == "DESCRIPTION_ROW" and wdata.get("text"):
                desc_parts.append(str(wdata["text"]).strip())
        if desc_parts:
            description = "\n".join(desc_parts)

        # Images
        images = self._extract_images(sections, fallback_ref=fallback_ref)

        # Dynamic attributes + price extraction across ALL categories
        attributes, price_raw, price_type_hint = self._extract_list_data_attributes(
            sections, fallback_ref=fallback_ref
        )

        # Tags section
        tags = self._extract_tags(sections)
        if tags:
            attributes["tags"] = tags

        # Coordinates (MAP section)
        latitude, longitude, geo_meta = self._extract_coordinates(sections)
        if geo_meta:
            attributes.setdefault("geo_precision", geo_meta.get("precision"))

        # Seller type (public business section)
        seller_type = self._extract_seller_type(sections)

        price_numeric_hint = None
        if isinstance(webengage.get("price"), (int, float)) and webengage["price"] > 0:
            price_numeric_hint = int(webengage["price"])

        # Preserve safe raw payload (explicitly excluding any private contact section)
        safe_raw = {
            k: v
            for k, v in data.items()
            if str(k).lower() not in {"contact", "contact_info", "phone"}
        }
        safe_raw["_parser"] = "divar_json_v2"

        return RawListingData(
            source_code="divar",
            external_id=token,
            canonical_url=canonical_url,
            title=str(title).strip() if title else None,
            description=description,
            price_raw=price_raw,
            price_numeric_hint=price_numeric_hint,
            price_type_hint=price_type_hint,
            category=category,
            subcategory=subcategory,
            city=str(city).strip() if city else None,
            location=str(location).strip() if location else None,
            latitude=latitude,
            longitude=longitude,
            published_at_raw=published_at_raw,
            published_at=published_at,
            updated_at=updated_at,
            images=images,
            attributes=attributes,
            seller_type=seller_type,
            status="active",
            raw_payload=safe_raw,
        )

    # ------------------------------------------------------------------
    # Public SSR HTML Parsing (divar.ir/s/{city}?q=... and /v/{token})
    # ------------------------------------------------------------------

    def parse_ssr_search_html(
        self, html: str, *, page_number: int, page_url: str
    ) -> SearchPageResult:
        """Parse Divar SSR search HTML (__PRELOADED_STATE__, JSON-LD, BeautifulSoup fallback)."""
        state = self.extract_preloaded_state(html)
        nb = state.get("nb", {}) if isinstance(state, dict) else {}

        if nb.get("hasSSRUnauthorizedError"):
            raise AccessRestrictedError(
                f"Divar SSR search returned hasSSRUnauthorizedError=true at {page_url}"
            )

        refs_by_id: dict[str, DiscoveredListingRef] = {}

        # 1. JSON-LD items (any schema.org @type)
        for block in self.extract_jsonld_blocks(html):
            items = block if isinstance(block, list) else [block]
            for item in items:
                if not isinstance(item, dict):
                    continue
                url = str(item.get("url") or "").strip()
                token = self.extract_token_from_url(url)
                if not token:
                    continue
                web_info = item.get("web_info") or {}
                offers = item.get("offers") if isinstance(item.get("offers"), dict) else {}
                price_str = None
                if offers.get("price") is not None:
                    curr = offers.get("priceCurrency") or "IRR"
                    price_str = f"{offers['price']} {curr}"
                refs_by_id[token] = DiscoveredListingRef(
                    external_id=token,
                    canonical_url=f"https://divar.ir/v/{token}",
                    source_code="divar",
                    title=item.get("name") or web_info.get("title"),
                    price_raw=price_str,
                    location=web_info.get("district_persian"),
                    city=web_info.get("city_persian"),
                )

        # 2. __PRELOADED_STATE__.nb.listWidgets
        list_widgets = nb.get("listWidgets") or []
        for widget in list_widgets:
            if not isinstance(widget, dict):
                continue
            _wt, wdata = self._widget_type_and_data(widget)
            tok = (
                wdata.get("token")
                or ((wdata.get("action") or {}).get("payload") or {}).get("token")
            )
            if isinstance(tok, str) and tok and tok not in refs_by_id:
                refs_by_id[tok] = DiscoveredListingRef(
                    external_id=tok,
                    canonical_url=f"https://divar.ir/v/{tok}",
                    source_code="divar",
                    title=wdata.get("title"),
                    price_raw=wdata.get("middle_description_text") or wdata.get("middleDescriptionText"),
                    location=wdata.get("bottom_description_text") or wdata.get("bottomDescriptionText"),
                )
            info = (
                (widget.get("actionLog") or {})
                .get("server_side_info", {})
                .get("info", {})
            )
            for t in info.get("tokens") or []:
                if isinstance(t, str) and t and t not in refs_by_id:
                    refs_by_id[t] = DiscoveredListingRef(
                        external_id=t,
                        canonical_url=f"https://divar.ir/v/{t}",
                        source_code="divar",
                    )

        # 3. BeautifulSoup fallback for <a href="/v/...">
        if not refs_by_id:
            soup = BeautifulSoup(html, "lxml")
            for a_tag in soup.find_all("a", href=True):
                href = str(a_tag["href"])
                if "/v/" not in href:
                    continue
                full_url = href if href.startswith("http") else f"https://divar.ir{href}"
                tok = self.extract_token_from_url(full_url)
                if tok and tok not in refs_by_id:
                    refs_by_id[tok] = DiscoveredListingRef(
                        external_id=tok,
                        canonical_url=f"https://divar.ir/v/{tok}",
                        source_code="divar",
                        title=a_tag.get_text(" ", strip=True) or None,
                    )

        seo_title = (nb.get("seoDetails") or {}).get("title")
        is_empty_shell = len(refs_by_id) == 0 and len(list_widgets) == 0 and seo_title is None
        pagination_has_more = bool((nb.get("pagination") or {}).get("hasMore", False))

        return SearchPageResult(
            page_number=page_number,
            page_url=page_url,
            refs=list(refs_by_id.values()),
            has_next_page=pagination_has_more and not is_empty_shell,
            next_cursor=PaginationCursor(page_number=page_number + 1) if pagination_has_more else None,
            request_status="200 OK",
            is_empty_shell=is_empty_shell,
        )

    def parse_ssr_detail_html(
        self,
        html: str,
        *,
        source_url: str,
        fallback_ref: Optional[DiscoveredListingRef] = None,
    ) -> RawListingData:
        """Parse Divar SSR detail HTML (__PRELOADED_STATE__.currentPost.post + any JSON-LD)."""
        state = self.extract_preloaded_state(html)
        cp = state.get("currentPost", {}) if isinstance(state, dict) else {}
        if cp.get("hasSSRUnauthorizedError"):
            raise AccessRestrictedError(
                f"Detail SSR returned hasSSRUnauthorizedError=true at {source_url}"
            )

        post = cp.get("post") or {}
        if isinstance(post, dict) and (post.get("token") or post.get("sections")):
            # Reuse the exact same generic section parser!
            record = self.parse_detail_api_response(post, fallback_ref=fallback_ref)
            if not record.canonical_url:
                record.canonical_url = source_url
            record.raw_payload["_parser"] = "divar_ssr_state"
            return record

        # Generic JSON-LD fallback (works for Product, Vehicle, Apartment, JobPosting, Service, etc.)
        jsonld_item = self._find_listing_jsonld(html)
        if jsonld_item is None:
            raise EmptyResponseError(f"Empty SSR shell without listing payload at {source_url}")

        token = (
            (fallback_ref.external_id if fallback_ref else None)
            or self.extract_token_from_url(str(jsonld_item.get("url") or source_url))
            or ""
        )
        web_info = jsonld_item.get("web_info") or {}
        offers = jsonld_item.get("offers") if isinstance(jsonld_item.get("offers"), dict) else {}
        geo = jsonld_item.get("geo") if isinstance(jsonld_item.get("geo"), dict) else {}

        price_raw = None
        price_hint = None
        if offers.get("price") is not None:
            try:
                price_hint = int(float(offers["price"]))
            except (TypeError, ValueError):
                pass
            curr = offers.get("priceCurrency") or "تومان"
            price_raw = f"{offers['price']} {curr}"

        imgs: list[dict[str, Any]] = []
        raw_img = jsonld_item.get("image")
        if isinstance(raw_img, str):
            imgs.append({"url": raw_img})
        elif isinstance(raw_img, list):
            for im in raw_img:
                if isinstance(im, str):
                    imgs.append({"url": im})
                elif isinstance(im, dict) and im.get("url"):
                    imgs.append({"url": str(im["url"])})

        attrs: dict[str, Any] = {}
        for k, v in jsonld_item.items():
            if k in {"@context", "@type", "name", "description", "url", "image", "offers", "geo", "web_info"}:
                continue
            if v is not None and v != "":
                attrs[k] = v

        return RawListingData(
            source_code="divar",
            external_id=token,
            canonical_url=f"https://divar.ir/v/{token}" if token else source_url,
            title=jsonld_item.get("name") or web_info.get("title"),
            description=jsonld_item.get("description"),
            price_raw=price_raw,
            price_numeric_hint=price_hint,
            category=str(jsonld_item.get("@type") or "").strip() or None,
            subcategory=web_info.get("category_slug_persian"),
            city=web_info.get("city_persian"),
            location=web_info.get("district_persian"),
            latitude=self._to_float(geo.get("latitude")),
            longitude=self._to_float(geo.get("longitude")),
            images=imgs,
            attributes=attrs,
            status="active",
            raw_payload={"jsonld": jsonld_item, "_parser": "divar_ssr_jsonld"},
        )

    # ------------------------------------------------------------------
    # Generic Section Extraction Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _sections_to_map(sections: Any) -> dict[str, list[dict[str, Any]]]:
        if isinstance(sections, dict):
            return {
                str(k): v if isinstance(v, list) else []
                for k, v in sections.items()
            }
        if isinstance(sections, list):
            out: dict[str, list[dict[str, Any]]] = {}
            for idx, sec in enumerate(sections):
                if not isinstance(sec, dict):
                    continue
                name = str(sec.get("section_name") or f"SECTION_{idx}")
                out[name] = list(sec.get("widgets") or [])
            return out
        return {}

    @staticmethod
    def _widget_type_and_data(widget: Any) -> tuple[str, dict[str, Any]]:
        if not isinstance(widget, dict):
            return "", {}
        dto = widget.get("dto")
        if isinstance(dto, dict):
            wt = str(widget.get("widgetType") or dto.get("widget_type") or "")
            data = dto.get("data") or {}
            return wt, data if isinstance(data, dict) else {}
        wt = str(widget.get("widgetType") or widget.get("widget_type") or "")
        data = widget.get("data") or {}
        return wt, data if isinstance(data, dict) else {}

    def _extract_categories(
        self,
        *,
        sections: dict[str, list[dict[str, Any]]],
        webengage: dict[str, Any],
        raw_category: Any,
        web_info: dict[str, Any],
    ) -> tuple[Optional[str], Optional[str]]:
        parent_titles: list[str] = []
        for widget in sections.get("BREADCRUMB", []):
            wt, wdata = self._widget_type_and_data(widget)
            if wt == "BREADCRUMB":
                for item in wdata.get("parent_items") or []:
                    if isinstance(item, dict) and item.get("title"):
                        parent_titles.append(normalize_persian_text(str(item["title"])))

        category: Optional[str] = None
        subcategory: Optional[str] = None
        if parent_titles:
            category = parent_titles[0]
            subcategory = parent_titles[-1] if len(parent_titles) > 1 else parent_titles[0]

        if not category:
            category = (
                webengage.get("cat_1")
                or (str(raw_category) if isinstance(raw_category, str) else None)
                or web_info.get("category_slug_persian")
            )
        if not subcategory:
            subcategory = (
                web_info.get("category_slug_persian")
                or webengage.get("cat_3")
                or webengage.get("cat_2")
                or (str(raw_category) if isinstance(raw_category, str) else None)
            )
        return (
            normalize_persian_text(str(category)) if category else None,
            normalize_persian_text(str(subcategory)) if subcategory else None,
        )

    def _extract_images(
        self,
        sections: dict[str, list[dict[str, Any]]],
        *,
        fallback_ref: Optional[DiscoveredListingRef] = None,
    ) -> list[dict[str, Any]]:
        images: list[dict[str, Any]] = []
        seen_urls: set[str] = set()
        for widget in sections.get("IMAGE", []):
            wt, wdata = self._widget_type_and_data(widget)
            if wt == "IMAGE_CAROUSEL":
                for item in wdata.get("items") or []:
                    if not isinstance(item, dict):
                        continue
                    img_obj = item.get("image") if isinstance(item.get("image"), dict) else item
                    url = img_obj.get("url") or img_obj.get("src")
                    if isinstance(url, str) and url.strip() and url not in seen_urls:
                        seen_urls.add(url)
                        entry: dict[str, Any] = {"url": url.strip()}
                        if img_obj.get("thumbnail_url"):
                            entry["thumbnail_url"] = str(img_obj["thumbnail_url"]).strip()
                        if img_obj.get("alt"):
                            entry["alt"] = str(img_obj["alt"]).strip()
                        images.append(entry)
        if not images and fallback_ref and fallback_ref.thumbnail_url:
            images.append({"url": fallback_ref.thumbnail_url, "thumbnail_url": fallback_ref.thumbnail_url})
        return images

    def _canonical_attr_key(self, persian_label: str, action_log: Optional[dict[str, Any]] = None) -> str:
        # 1. Check Divar's own machine field identifier when present
        if isinstance(action_log, dict):
            field_name = (
                action_log.get("server_side_info", {})
                .get("info", {})
                .get("field")
            )
            if isinstance(field_name, str) and field_name.strip():
                return field_name.strip().lower().replace("-", "_").replace(" ", "_")

        norm_label = normalize_persian_text(persian_label)
        if norm_label in PERSIAN_ATTRIBUTE_KEY_MAP:
            return PERSIAN_ATTRIBUTE_KEY_MAP[norm_label]
        # Clean fallback preserving any unseen attribute label without losing data
        cleaned = re.sub(r"\s+", "_", norm_label).strip("_")
        return cleaned or "attribute"

    def _extract_list_data_attributes(
        self,
        sections: dict[str, list[dict[str, Any]]],
        *,
        fallback_ref: Optional[DiscoveredListingRef] = None,
    ) -> tuple[dict[str, Any], Optional[str], Optional[str]]:
        attributes: dict[str, Any] = {}
        price_raw: Optional[str] = None
        price_type_hint: Optional[str] = None
        price_priority = 999

        def _maybe_capture_price(label_norm: str, val_str: str) -> None:
            nonlocal price_raw, price_type_hint, price_priority
            for idx, pkey in enumerate(_PRIMARY_PRICE_KEYS):
                if label_norm == pkey or (pkey in label_norm and "هر متر" not in label_norm):
                    if idx < price_priority:
                        price_raw = val_str
                        price_priority = idx
                        if any(rk in label_norm for rk in _RENT_KEYS):
                            price_type_hint = "rent"
                        elif any(sk in label_norm for sk in _SALARY_KEYS):
                            price_type_hint = "salary"
                        else:
                            price_type_hint = "sale"
                    break

        for widget in sections.get("LIST_DATA", []):
            wt, wdata = self._widget_type_and_data(widget)
            action_log = widget.get("action_log") or widget.get("actionLog")

            if wt == "GROUP_INFO_ROW":
                for item in wdata.get("items") or []:
                    if not isinstance(item, dict):
                        continue
                    raw_k = str(item.get("title") or "").strip()
                    raw_v = str(item.get("value") or "").strip()
                    if not raw_k or not raw_v:
                        continue
                    norm_k = normalize_persian_text(raw_k)
                    key = self._canonical_attr_key(norm_k)
                    attributes[key] = raw_v
                    _maybe_capture_price(norm_k, raw_v)

            elif wt == "UNEXPANDABLE_ROW":
                raw_k = str(wdata.get("title") or "").strip()
                raw_v = str(wdata.get("value") or "").strip()
                if not raw_k or not raw_v:
                    continue
                norm_k = normalize_persian_text(raw_k)
                _maybe_capture_price(norm_k, raw_v)
                key = self._canonical_attr_key(norm_k, action_log=action_log)
                if key not in {"price", "قیمت", "قیمت_کل"}:
                    attributes[key] = raw_v

            elif wt == "GROUP_FEATURE_ROW":
                for item in wdata.get("items") or []:
                    if not isinstance(item, dict):
                        continue
                    raw_k = str(item.get("title") or "").strip()
                    if not raw_k:
                        continue
                    avail = item.get("available")
                    if avail is None:
                        continue
                    key = self._canonical_attr_key(raw_k)
                    attributes[key] = bool(avail)

            elif wt == "FEATURE_ROW":
                ftitle = normalize_persian_text(str(wdata.get("title") or ""))
                if ftitle:
                    key = self._canonical_attr_key(ftitle.replace("ندارد", "").strip())
                    attributes[key] = "ندارد" not in ftitle

            elif wt == "EVALUATION_ROW" or wt == "SCORE_ROW":
                raw_k = str(wdata.get("title") or wdata.get("indicator_text") or "").strip()
                raw_v = str(wdata.get("value") or wdata.get("descriptive_score") or "").strip()
                if raw_k and raw_v:
                    attributes[self._canonical_attr_key(raw_k)] = raw_v

            elif wt == "SELECTOR_ROW":
                modal_widgets = (
                    (wdata.get("action") or {})
                    .get("payload", {})
                    .get("modal_page", {})
                    .get("widget_list", [])
                )
                for mw in modal_widgets:
                    mwt, mdata = self._widget_type_and_data(mw)
                    if mwt == "UNEXPANDABLE_ROW":
                        mk = str(mdata.get("title") or "").strip()
                        mv = str(mdata.get("value") or "").strip()
                        if mk and mv:
                            norm_mk = normalize_persian_text(mk)
                            attributes[self._canonical_attr_key(norm_mk)] = mv
                            _maybe_capture_price(norm_mk, mv)
                    elif mwt == "FEATURE_ROW":
                        ftitle = normalize_persian_text(str(mdata.get("title") or ""))
                        if ftitle:
                            is_missing = "ندارد" in ftitle
                            clean_label = ftitle.replace("ندارد", "").replace("دارد", "").strip()
                            if clean_label:
                                key = self._canonical_attr_key(clean_label)
                                attributes.setdefault(key, not is_missing)

        if not price_raw and fallback_ref and fallback_ref.price_raw:
            price_raw = fallback_ref.price_raw

        return attributes, price_raw, price_type_hint

    def _extract_tags(self, sections: dict[str, list[dict[str, Any]]]) -> list[str]:
        tags: list[str] = []
        for widget in sections.get("TAGS", []):
            _wt, wdata = self._widget_type_and_data(widget)
            for item in wdata.get("tags") or wdata.get("items") or []:
                if isinstance(item, str) and item.strip():
                    tags.append(normalize_persian_text(item))
                elif isinstance(item, dict) and item.get("title"):
                    tags.append(normalize_persian_text(str(item["title"])))
        return list(dict.fromkeys(tags))

    def _extract_coordinates(
        self, sections: dict[str, list[dict[str, Any]]]
    ) -> tuple[Optional[float], Optional[float], dict[str, Any]]:
        for widget in sections.get("MAP", []):
            wt, wdata = self._widget_type_and_data(widget)
            if wt == "MAP_ROW":
                loc = wdata.get("location") or {}
                loc_type = str(loc.get("type") or "").upper()
                if loc_type == "FUZZY":
                    fuzzy = loc.get("fuzzy_data") or {}
                    pt = fuzzy.get("point") or {}
                    return (
                        self._to_float(pt.get("latitude")),
                        self._to_float(pt.get("longitude")),
                        {"precision": "fuzzy", "radius_m": fuzzy.get("radius")},
                    )
                if loc_type == "EXACT":
                    pt = (loc.get("exact_data") or {}).get("point") or {}
                    return (
                        self._to_float(pt.get("latitude")),
                        self._to_float(pt.get("longitude")),
                        {"precision": "exact", "radius_m": 0},
                    )
        return None, None, {}

    def _extract_seller_type(self, sections: dict[str, list[dict[str, Any]]]) -> Optional[str]:
        biz_widgets = sections.get("BUSINESS_SECTION") or []
        for widget in biz_widgets:
            _wt, wdata = self._widget_type_and_data(widget)
            req_data = wdata.get("request_data") or {}
            btype = req_data.get("post_business_type") or wdata.get("business_type")
            if isinstance(btype, str) and btype.strip():
                return f"business:{btype.strip()}"
            if wdata.get("title"):
                return "business"
        return "personal"

    def _find_listing_jsonld(self, html: str) -> Optional[dict[str, Any]]:
        skip_types = {"BreadcrumbList", "WebSite", "Organization", "SearchAction"}
        for block in self.extract_jsonld_blocks(html):
            items = block if isinstance(block, list) else [block]
            for item in items:
                if isinstance(item, dict) and item.get("@type") not in skip_types:
                    return item
        return None

    @staticmethod
    def _to_float(val: Any) -> Optional[float]:
        if val is None or val == "":
            return None
        try:
            return float(val)
        except (TypeError, ValueError):
            return None
