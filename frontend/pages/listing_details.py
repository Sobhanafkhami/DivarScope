"""Screen 7: Listing Details — Dynamic category-agnostic advertisement inspector."""

from __future__ import annotations

import json
from typing import Any

import flet as ft

from frontend.components.status_badge import build_flag_pill, build_status_badge
from frontend.components.ui_kit import (
    build_empty_state,
    build_error_state,
    build_loading_indicator,
    build_page_header,
    build_section_card,
    build_tag_chip,
    mono_text,
    primary_button,
    secondary_button,
    styled_text_field,
)
from frontend.services.api_client import ApiClient, ApiClientError
from frontend.state.app_state import AppState
from frontend.theme.tokens import (
    ACCENT_CYAN,
    ACCENT_PRIMARY_LIGHT,
    BG_ELEVATED,
    BG_INPUT,
    BORDER_SUBTLE,
    COLOR_SUCCESS,
    RADIUS_MD,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    format_price,
    format_timestamp,
    show_toast,
)


class ListingDetailsPage:
    """Dynamic detail view rendering arbitrary JSONB attributes, matched keywords, images, and raw payload."""

    def __init__(self, api: ApiClient, state: AppState) -> None:
        self.api = api
        self.state = state
        self.page: ft.Page | None = None

        self.listing_id_field = styled_text_field(
            "Listing ID", hint_text="Enter numeric ID", width=160, on_submit=self._on_load_by_id
        )
        self.load_btn = secondary_button("Load", icon=ft.Icons.SEARCH_ROUNDED, on_click=self._on_load_by_id)
        self.fetch_phone_btn = secondary_button(
            "Fetch Seller Phone",
            icon=ft.Icons.PHONE_IN_TALK_OUTLINED,
            disabled=True,
            on_click=self._on_fetch_contact,
        )
        self.history_btn = primary_button(
            "View History",
            icon=ft.Icons.HISTORY_ROUNDED,
            disabled=True,
            on_click=self._on_open_history,
        )
        self.loading_indicator = build_loading_indicator("Loading listing...", visible=False)
        self.error_slot = ft.Container(visible=False)
        self.body_host = ft.Container()
        self.root = self._build()

    def _build(self) -> ft.Control:
        header = build_page_header(
            title="Listing Details",
            subtitle="Complete dynamic attributes, matched keywords, images, quality flags, and raw source payload",
            actions=[
                self.loading_indicator,
                self.listing_id_field,
                self.load_btn,
                self.fetch_phone_btn,
                self.history_btn,
            ],
        )
        self.apply_detail(None)
        return ft.Column(
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            spacing=18,
            controls=[header, self.error_slot, self.body_host],
        )

    def apply_detail(self, item: dict[str, Any] | None) -> None:
        if not item:
            self.history_btn.disabled = True
            self.fetch_phone_btn.disabled = True
            self.body_host.content = build_empty_state(
                title="No listing selected",
                description="Click 'Inspect' on any row in Listings Explorer or enter a Listing ID above.",
                icon=ft.Icons.ARTICLE_OUTLINED,
                height=260,
            )
            return

        lid = int(item["id"])
        self.state.selected_listing_id = lid
        self.listing_id_field.value = str(lid)
        self.history_btn.disabled = False
        self.fetch_phone_btn.disabled = (str(item.get("source_code", "")).lower() != "divar")

        price_str = format_price(
            item.get("price_amount"),
            item.get("price_currency"),
            item.get("price_raw"),
            item.get("price_type"),
        )
        cat_str = " / ".join(x for x in (item.get("category"), item.get("subcategory")) if x) or "Uncategorized"
        loc_str = ", ".join(x for x in (item.get("city"), item.get("location")) if x) or "—"

        summary_card = build_section_card(
            title=str(item.get("title") or item.get("external_id") or "Untitled"),
            subtitle=f"{cat_str}  ·  {loc_str}  ·  Seller: {item.get('seller_type') or 'Unknown'}",
            header_right=ft.Row(
                spacing=8,
                controls=[
                    build_tag_chip(str(item.get("source_code", "")), ACCENT_CYAN, mono=True),
                    build_status_badge(str(item.get("status", "active"))),
                    secondary_button("Open Source URL", icon=ft.Icons.OPEN_IN_NEW_ROUNDED, url=str(item.get("canonical_url") or "")),
                ],
            ),
            content=ft.Column(
                spacing=10,
                controls=[
                    ft.Row(
                        spacing=24,
                        wrap=True,
                        controls=[
                            ft.Text(f"Price: {price_str}", size=16, weight=ft.FontWeight.BOLD, color=COLOR_SUCCESS),
                            ft.Text(f"Raw Price: {item.get('price_raw') or '—'}", size=12, color=TEXT_SECONDARY),
                            mono_text(f"External ID: {item.get('external_id')}", size=12, color=TEXT_SECONDARY, selectable=True),
                            ft.Text(f"Quality Score: {item.get('quality_score', 1.0):.2f}", size=12, color=TEXT_PRIMARY),
                            ft.Text(f"Observations: {item.get('observation_count', 1)}", size=12, color=TEXT_SECONDARY),
                            ft.Text(f"Snapshots: {item.get('snapshots_count', 1)}", size=12, color=ACCENT_CYAN),
                        ],
                    ),
                    ft.Row(
                        spacing=20,
                        wrap=True,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Text("Seller Phone:", size=12, color=TEXT_SECONDARY, weight=ft.FontWeight.W_600),
                            (
                                mono_text(str(item.get("contact_phone")), size=13, color=COLOR_SUCCESS, selectable=True, weight=ft.FontWeight.BOLD)
                                if item.get("contact_phone")
                                else ft.Text(
                                    f"Not fetched ({item.get('contact_status') or 'click Fetch Seller Phone'})",
                                    size=12,
                                    color=TEXT_MUTED,
                                )
                            ),
                            *(
                                [ft.Text(f"Checked: {format_timestamp(item.get('contact_fetched_at'))}", size=11, color=TEXT_MUTED)]
                                if item.get("contact_fetched_at")
                                else []
                            ),
                        ],
                    ),
                    ft.Row(
                        spacing=20,
                        wrap=True,
                        controls=[
                            ft.Text(f"Published: {format_timestamp(item.get('published_at'))}", size=11, color=TEXT_MUTED),
                            ft.Text(f"First Seen: {format_timestamp(item.get('first_seen_at'))}", size=11, color=TEXT_MUTED),
                            ft.Text(f"Last Seen: {format_timestamp(item.get('last_seen_at'))}", size=11, color=TEXT_MUTED),
                            ft.Text(f"Last Updated: {format_timestamp(item.get('last_updated_at'))}", size=11, color=TEXT_MUTED),
                        ],
                    ),
                ],
            ),
        )

        # Dynamic Attributes Grid (supports ANY category without schema assumptions)
        attrs = item.get("attributes") or {}
        if attrs:
            attr_tiles: list[ft.Control] = []
            for k, v in attrs.items():
                val_str = json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else str(v)
                attr_tiles.append(
                    ft.Container(
                        col={"xs": 12, "sm": 6, "md": 4, "lg": 3},
                        bgcolor=BG_ELEVATED,
                        border=ft.Border.all(1, BORDER_SUBTLE),
                        border_radius=ft.BorderRadius.all(RADIUS_MD),
                        padding=ft.Padding.all(10),
                        content=ft.Column(
                            spacing=3,
                            controls=[
                                mono_text(str(k), size=11, color=ACCENT_PRIMARY_LIGHT),
                                ft.Text(val_str, size=13, color=TEXT_PRIMARY, weight=ft.FontWeight.W_500, selectable=True),
                            ],
                        ),
                    )
                )
            attrs_content: ft.Control = ft.ResponsiveRow(spacing=10, run_spacing=10, controls=attr_tiles)
        else:
            attrs_content = ft.Text("No dynamic attributes extracted for this advertisement.", size=12, color=TEXT_MUTED)

        attrs_card = build_section_card(
            title=f"Dynamic Attributes ({len(attrs)})",
            subtitle="Category-specific fields stored natively in PostgreSQL JSONB",
            content=attrs_content,
        )

        # Description & Matched Keywords & Quality Flags
        matched_kws = item.get("matched_keywords") or []
        kw_chips = [
            build_tag_chip(
                f"{k.get('original_keyword')} ({k.get('match_type')} · {float(k.get('relevance_score', 0)):.2f})",
                ACCENT_CYAN,
            )
            for k in matched_kws
        ]
        flag_chips = [build_flag_pill(str(f)) for f in (item.get("quality_flags") or [])]

        desc_card = build_section_card(
            title="Description, Keywords & Quality",
            content=ft.Column(
                spacing=12,
                controls=[
                    ft.Text(str(item.get("description") or "No description available."), size=13, color=TEXT_PRIMARY, selectable=True),
                    ft.Divider(height=1, color=BORDER_SUBTLE),
                    ft.Text("Matched Keywords:", size=12, color=TEXT_SECONDARY, weight=ft.FontWeight.W_600),
                    ft.Row(wrap=True, spacing=8, run_spacing=6, controls=kw_chips or [ft.Text("None", size=12, color=TEXT_MUTED)]),
                    ft.Text("Quality Flags:", size=12, color=TEXT_SECONDARY, weight=ft.FontWeight.W_600),
                    ft.Row(wrap=True, spacing=8, run_spacing=6, controls=flag_chips or [build_tag_chip("Clean — No Issues", COLOR_SUCCESS)]),
                ],
            ),
        )

        # Images & Raw Payload
        images = item.get("images") or []
        img_controls = [
            ft.Row(
                spacing=8,
                controls=[
                    ft.Icon(ft.Icons.IMAGE_OUTLINED, size=16, color=ACCENT_PRIMARY_LIGHT),
                    ft.Text(str(im.get("url") or im), size=11, color=TEXT_SECONDARY, expand=True, selectable=True),
                    secondary_button("View", url=str(im.get("url") or im)),
                ],
            )
            for im in images[:10]
        ]
        raw_pretty = json.dumps(item.get("raw_payload") or {}, ensure_ascii=False, indent=2)
        raw_card = build_section_card(
            title=f"Images ({len(images)}) & Preserved Raw Payload",
            subtitle="Original extracted source payload preserved separately from normalized fields",
            content=ft.Column(
                spacing=10,
                controls=[
                    *(img_controls or [ft.Text("No public images extracted.", size=12, color=TEXT_MUTED)]),
                    ft.Container(
                        bgcolor=BG_INPUT,
                        border=ft.Border.all(1, BORDER_SUBTLE),
                        border_radius=ft.BorderRadius.all(RADIUS_MD),
                        padding=ft.Padding.all(12),
                        height=220,
                        content=ft.Column(
                            scroll=ft.ScrollMode.AUTO,
                            controls=[mono_text(raw_pretty[:12000], size=11, color=TEXT_SECONDARY, selectable=True)],
                        ),
                    ),
                ],
            ),
        )

        self.body_host.content = ft.Column(spacing=16, controls=[summary_card, attrs_card, desc_card, raw_card])

    def _on_open_history(self, _e: ft.ControlEvent) -> None:
        if self.state.selected_listing_id and self.state.on_open_history:
            self.state.on_open_history(self.state.selected_listing_id)

    async def _on_fetch_contact(self, _e: ft.ControlEvent) -> None:
        lid = self.state.selected_listing_id
        if lid is None:
            return
        self.fetch_phone_btn.disabled = True
        self.loading_indicator.visible = True
        if self.page:
            self.page.update()
        try:
            res = await self.api.fetch_listing_contact(lid)
            phone = res.get("contact_phone")
            msg = res.get("message") or (f"Phone: {phone}" if phone else f"Status: {res.get('contact_status')}")
            show_toast(self.page, msg, is_error=not res.get("ok"))
            detail = await self.api.get_listing_detail(lid)
            self.apply_detail(detail)
        except ApiClientError as exc:
            show_toast(self.page, str(exc), is_error=True)
        finally:
            self.loading_indicator.visible = False
            self.fetch_phone_btn.disabled = False
            if self.page:
                self.page.update()

    async def _on_load_by_id(self, _e: ft.ControlEvent) -> None:
        raw = (self.listing_id_field.value or "").strip()
        if not raw.isdigit():
            self.listing_id_field.error = "Enter numeric ID"
            if self.page:
                self.page.update()
            return
        self.listing_id_field.error = None
        self.state.selected_listing_id = int(raw)
        await self.refresh()

    async def refresh(self) -> None:
        lid = self.state.selected_listing_id
        if lid is None:
            self.apply_detail(None)
            if self.page:
                self.page.update()
            return
        self.loading_indicator.visible = True
        if self.page:
            self.page.update()
        try:
            detail = await self.api.get_listing_detail(lid)
            self.error_slot.visible = False
            self.apply_detail(detail)
        except ApiClientError as exc:
            self.error_slot.visible = True
            self.error_slot.content = build_error_state("Failed to load listing details", str(exc))
            show_toast(self.page, str(exc), is_error=True)
        finally:
            self.loading_indicator.visible = False
            if self.page:
                self.page.update()
