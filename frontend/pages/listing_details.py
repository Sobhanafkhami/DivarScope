"""In-context Listing Inspector — Breadcrumb drill-down with Overview & Specs, Price & Edit History, and Raw Data."""

from __future__ import annotations

import json
from typing import Any, Callable

import flet as ft

from frontend.components.status_badge import build_flag_pill, build_status_badge
from frontend.components.ui_kit import (
    SegmentedTabSpec,
    SegmentedTabView,
    build_breadcrumb_bar,
    build_callout_banner,
    build_empty_state,
    build_error_state,
    build_loading_indicator,
    build_section_card,
    build_tag_chip,
    mono_text,
    primary_button,
    secondary_button,
)
from frontend.services.api_client import ApiClient, ApiClientError
from frontend.state.app_state import SETTINGS_DIVAR, TAB_SETTINGS, AppState
from frontend.theme.tokens import (
    ACCENT_CYAN,
    ACCENT_PRIMARY_LIGHT,
    BG_ELEVATED,
    BG_INPUT,
    BORDER_SUBTLE,
    COLOR_ERROR,
    COLOR_SUCCESS,
    COLOR_WARNING,
    RADIUS_MD,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    format_price,
    format_timestamp,
    show_toast,
)

_FIELD_DISPLAY_NAMES: dict[str, str] = {
    "price_amount": "Price",
    "price_raw": "Listed Price Text",
    "title": "Title",
    "description": "Description",
    "status": "Availability Status",
    "attributes": "Ad Specifications",
}


class ListingDetailsPage:
    """In-context listing inspector with Overview & Specs, Price & Edit History, and Raw Data tabs."""

    def __init__(
        self,
        api: ApiClient,
        state: AppState,
        on_back: Callable[[], None] | None = None,
    ) -> None:
        self.api = api
        self.state = state
        self.on_back = on_back
        self.page: ft.Page | None = None

        self._current_item: dict[str, Any] | None = None
        self._current_snapshots: list[dict[str, Any]] = []

        self.fetch_phone_btn = primary_button(
            "Get Seller Phone",
            icon=ft.Icons.PHONE_IN_TALK_OUTLINED,
            disabled=True,
            on_click=self._on_fetch_contact,
        )
        self.open_url_btn = secondary_button(
            "Open Original Ad",
            icon=ft.Icons.OPEN_IN_NEW_ROUNDED,
            disabled=True,
        )
        self.refresh_btn = secondary_button(
            "Refresh",
            icon=ft.Icons.REFRESH_ROUNDED,
            on_click=self._on_refresh,
        )
        self.loading_indicator = build_loading_indicator("Loading ad details...", visible=False)
        self.error_slot = ft.Container(visible=False)

        self.breadcrumb_host = ft.Container()
        self.overview_host = ft.Container()
        self.history_host = ft.Container()
        self.raw_host = ft.Container()

        self.tabs = SegmentedTabView(
            tabs=[
                SegmentedTabSpec("Overview & Specs", icon=ft.Icons.ARTICLE_OUTLINED),
                SegmentedTabSpec("Price & Edit History", icon=ft.Icons.HISTORY_ROUNDED),
                SegmentedTabSpec("Raw Data", icon=ft.Icons.DATA_OBJECT_ROUNDED),
            ],
            panels=[
                self.overview_host,
                self.history_host,
                self.raw_host,
            ],
        )
        self.body_host = ft.Container()
        self.root = self._build()

    def _handle_back(self, _e: ft.ControlEvent | None = None) -> None:
        if self.on_back is not None:
            self.on_back()

    def _build(self) -> ft.Control:
        self.apply_detail(None)
        return ft.Column(
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            spacing=16,
            controls=[self.breadcrumb_host, self.error_slot, self.body_host],
        )

    def set_inspector_tab(self, idx: int) -> None:
        self.tabs.set_tab(idx, trigger_callback=False)

    def _render_history_tab(self, item: dict[str, Any], snapshots: list[dict[str, Any]]) -> ft.Control:
        if not snapshots:
            return build_section_card(
                title="Price & Edit History",
                subtitle="Tracked changes over time whenever this ad is seen again",
                content=build_empty_state(
                    title="Initial observation only",
                    description="No price drops or edits have been detected yet. Re-run a search later to track changes.",
                    icon=ft.Icons.TIMELINE_ROUNDED,
                    height=180,
                ),
            )

        self.tabs.set_tab_badge(1, badge_text=str(len(snapshots)))
        cards: list[ft.Control] = []
        for snap in snapshots:
            ver = int(snap.get("snapshot_version", 1) or 1)
            summary = snap.get("change_summary") or {}
            diff_lines: list[ft.Control] = []
            if ver == 1:
                diff_lines.append(
                    ft.Text("First discovered and saved.", size=12, color=TEXT_SECONDARY)
                )
            else:
                for field_name, delta_obj in summary.items():
                    label = _FIELD_DISPLAY_NAMES.get(field_name, field_name.replace("_", " ").title())
                    if isinstance(delta_obj, dict) and "old" in delta_obj and "new" in delta_obj:
                        delta_extra = ""
                        color = COLOR_WARNING
                        if "delta" in delta_obj and isinstance(delta_obj["delta"], (int, float)):
                            d = delta_obj["delta"]
                            sign = "+" if d > 0 else ""
                            delta_extra = f" ({sign}{d:,})"
                            color = COLOR_SUCCESS if d < 0 else COLOR_ERROR
                        diff_lines.append(
                            ft.Text(
                                f"• {label}: {delta_obj['old']}  →  {delta_obj['new']}{delta_extra}",
                                size=12,
                                color=color,
                                weight=ft.FontWeight.W_500,
                            )
                        )
                    else:
                        diff_lines.append(
                            mono_text(
                                f"• {label}: {json.dumps(delta_obj, ensure_ascii=False)}",
                                size=11,
                                color=ACCENT_PRIMARY_LIGHT,
                            )
                        )

            cards.append(
                ft.Container(
                    bgcolor=BG_ELEVATED,
                    border=ft.Border.all(1, BORDER_SUBTLE),
                    border_radius=ft.BorderRadius.all(RADIUS_MD),
                    padding=ft.Padding.all(14),
                    content=ft.Column(
                        spacing=8,
                        controls=[
                            ft.Row(
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                wrap=True,
                                controls=[
                                    ft.Row(
                                        spacing=8,
                                        controls=[
                                            build_tag_chip(f"Version {ver}", ACCENT_CYAN, mono=True),
                                            build_status_badge(str(snap.get("status", "active"))),
                                            ft.Text(
                                                format_price(
                                                    snap.get("price_amount"),
                                                    snap.get("price_currency"),
                                                    snap.get("price_raw"),
                                                ),
                                                size=13,
                                                weight=ft.FontWeight.BOLD,
                                                color=TEXT_PRIMARY,
                                            ),
                                        ],
                                    ),
                                    ft.Text(
                                        format_timestamp(snap.get("observed_at")),
                                        size=11.5,
                                        color=TEXT_MUTED,
                                    ),
                                ],
                            ),
                            ft.Text(str(snap.get("title") or item.get("title") or ""), size=12.5, color=TEXT_PRIMARY),
                            *diff_lines,
                        ],
                    ),
                )
            )
        return build_section_card(
            title=f"Price & Edit History ({len(snapshots)} saved version{'s' if len(snapshots) != 1 else ''})",
            subtitle="Changes are recorded automatically whenever price, title, details, or availability change",
            content=ft.Column(spacing=10, controls=cards),
        )

    def _render_raw_tab(self, item: dict[str, Any]) -> ft.Control:
        raw_pretty = json.dumps(item.get("raw_payload") or {}, ensure_ascii=False, indent=2)
        meta_row = ft.Row(
            spacing=18,
            wrap=True,
            controls=[
                mono_text(f"Internal ID: {item.get('id')}", size=11.5, color=TEXT_SECONDARY, selectable=True),
                mono_text(f"External Ad ID: {item.get('external_id')}", size=11.5, color=TEXT_SECONDARY, selectable=True),
                mono_text(f"Seen {item.get('observation_count', 1)}x", size=11.5, color=TEXT_SECONDARY),
                mono_text(
                    f"Completeness: {float(item.get('quality_score', 1.0)) * 100:.0f}%",
                    size=11.5,
                    color=ACCENT_CYAN,
                ),
            ],
        )
        return build_section_card(
            title="Original Source Data",
            subtitle="Original listing data as received from the source site",
            content=ft.Column(
                spacing=12,
                controls=[
                    meta_row,
                    ft.Container(
                        bgcolor=BG_INPUT,
                        border=ft.Border.all(1, BORDER_SUBTLE),
                        border_radius=ft.BorderRadius.all(RADIUS_MD),
                        padding=ft.Padding.all(12),
                        height=280,
                        content=ft.Column(
                            scroll=ft.ScrollMode.AUTO,
                            controls=[
                                mono_text(
                                    raw_pretty[:15000] or "{}",
                                    size=11.5,
                                    color=TEXT_SECONDARY,
                                    selectable=True,
                                )
                            ],
                        ),
                    ),
                ],
            ),
        )

    def apply_detail(
        self, item: dict[str, Any] | None, snapshots: list[dict[str, Any]] | None = None
    ) -> None:
        self._current_item = item
        if snapshots is not None:
            self._current_snapshots = snapshots

        if not item:
            self.fetch_phone_btn.disabled = True
            self.open_url_btn.disabled = True
            self.open_url_btn.url = None
            self.tabs.set_tab_badge(1, badge_text=None)
            self.breadcrumb_host.content = build_breadcrumb_bar(
                "Back to Listings",
                "Select an Ad",
                on_back=self._handle_back,
                actions=[self.loading_indicator],
            )
            self.body_host.content = build_empty_state(
                title="No listing selected",
                description="Pick any listing from the table to inspect its specs, seller phone, and price history.",
                icon=ft.Icons.ARTICLE_OUTLINED,
                action=secondary_button("Back to Listings", icon=ft.Icons.ARROW_BACK_ROUNDED, on_click=self._handle_back),
                height=260,
            )
            return

        lid = int(item["id"])
        self.state.selected_listing_id = lid
        title_str = str(item.get("title") or item.get("external_id") or f"Listing #{lid}")
        is_divar = str(item.get("source_code", "")).lower() == "divar"
        self.fetch_phone_btn.disabled = not is_divar
        canonical_url = str(item.get("canonical_url") or "")
        self.open_url_btn.disabled = not bool(canonical_url)
        self.open_url_btn.url = canonical_url or None

        self.breadcrumb_host.content = build_breadcrumb_bar(
            "Back to Listings",
            title_str,
            on_back=self._handle_back,
            actions=[
                self.loading_indicator,
                self.fetch_phone_btn,
                self.open_url_btn,
                self.refresh_btn,
            ],
        )

        price_str = format_price(
            item.get("price_amount"),
            item.get("price_currency"),
            item.get("price_raw"),
            item.get("price_type"),
        )
        cat_str = " / ".join(x for x in (item.get("category"), item.get("subcategory")) if x) or "Uncategorized"
        loc_str = ", ".join(x for x in (item.get("city"), item.get("location")) if x) or "Location not specified"

        phone = item.get("contact_phone")
        c_status = item.get("contact_status")
        phone_controls: list[ft.Control] = [
            ft.Icon(ft.Icons.PHONE_ROUNDED, size=16, color=COLOR_SUCCESS if phone else TEXT_MUTED),
            ft.Text("Seller Phone:", size=12.5, color=TEXT_SECONDARY, weight=ft.FontWeight.W_600),
        ]
        if phone:
            phone_controls.append(
                mono_text(str(phone), size=14, color=COLOR_SUCCESS, selectable=True, weight=ft.FontWeight.BOLD)
            )
        else:
            status_note = (
                f"Unavailable ({c_status})"
                if c_status
                else ("Click 'Get Seller Phone' above" if is_divar else "Only available for Divar ads")
            )
            phone_controls.append(ft.Text(status_note, size=12.5, color=TEXT_MUTED))
            if is_divar and not self.state.divar_authenticated:
                phone_controls.append(
                    secondary_button(
                        "Connect Divar Account",
                        icon=ft.Icons.ACCOUNT_CIRCLE_OUTLINED,
                        on_click=lambda _e: self.state.navigate_to(TAB_SETTINGS, SETTINGS_DIVAR),
                    )
                )
        if item.get("contact_fetched_at"):
            phone_controls.append(
                ft.Text(f"Checked {format_timestamp(item.get('contact_fetched_at'))}", size=11, color=TEXT_MUTED)
            )

        summary_card = build_section_card(
            title=title_str,
            subtitle=f"{cat_str}  ·  {loc_str}  ·  Seller: {item.get('seller_type') or 'Standard'}",
            header_right=ft.Row(
                spacing=8,
                controls=[
                    build_tag_chip(str(item.get("source_code", "")), ACCENT_CYAN, mono=True),
                    build_status_badge(str(item.get("status", "active"))),
                ],
            ),
            content=ft.Column(
                spacing=12,
                controls=[
                    ft.Row(
                        spacing=24,
                        wrap=True,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Text(price_str, size=20, weight=ft.FontWeight.BOLD, color=COLOR_SUCCESS),
                            *(
                                [ft.Text(f"Original price text: {item.get('price_raw')}", size=12, color=TEXT_SECONDARY)]
                                if item.get("price_raw")
                                else []
                            ),
                            ft.Text(f"Seen {item.get('observation_count', 1)} time(s)", size=12, color=TEXT_SECONDARY),
                            ft.Text(
                                f"{len(self._current_snapshots) or item.get('snapshots_count', 1)} saved version(s)",
                                size=12,
                                color=ACCENT_CYAN,
                            ),
                        ],
                    ),
                    ft.Container(
                        bgcolor=BG_ELEVATED,
                        border=ft.Border.all(1, BORDER_SUBTLE),
                        border_radius=ft.BorderRadius.all(RADIUS_MD),
                        padding=ft.Padding.symmetric(horizontal=12, vertical=10),
                        content=ft.Row(
                            spacing=10,
                            wrap=True,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            controls=phone_controls,
                        ),
                    ),
                    ft.Row(
                        spacing=18,
                        wrap=True,
                        controls=[
                            ft.Text(f"Published: {format_timestamp(item.get('published_at'))}", size=11.5, color=TEXT_MUTED),
                            ft.Text(f"First Seen: {format_timestamp(item.get('first_seen_at'))}", size=11.5, color=TEXT_MUTED),
                            ft.Text(f"Last Seen: {format_timestamp(item.get('last_seen_at'))}", size=11.5, color=TEXT_MUTED),
                            ft.Text(f"Last Edit: {format_timestamp(item.get('last_updated_at'))}", size=11.5, color=TEXT_MUTED),
                        ],
                    ),
                ],
            ),
        )

        # Ad Specifications Grid
        attrs = item.get("attributes") or {}
        if attrs:
            attr_tiles = [
                ft.Container(
                    col={"xs": 12, "sm": 6, "md": 4, "lg": 3, "xxl": 2},
                    bgcolor=BG_ELEVATED,
                    border=ft.Border.all(1, BORDER_SUBTLE),
                    border_radius=ft.BorderRadius.all(RADIUS_MD),
                    padding=ft.Padding.all(11),
                    content=ft.Column(
                        spacing=3,
                        controls=[
                            ft.Text(str(k).replace("_", " ").title(), size=11, color=TEXT_SECONDARY),
                            ft.Text(
                                json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else str(v),
                                size=13,
                                color=TEXT_PRIMARY,
                                weight=ft.FontWeight.W_600,
                                selectable=True,
                            ),
                        ],
                    ),
                )
                for k, v in attrs.items()
            ]
            attrs_content: ft.Control = ft.ResponsiveRow(spacing=10, run_spacing=10, controls=attr_tiles)
        else:
            attrs_content = ft.Text("No extra specifications were listed on this ad.", size=12, color=TEXT_MUTED)

        attrs_card = build_section_card(
            title=f"Ad Specifications ({len(attrs)})",
            subtitle="Category-specific details extracted automatically from the ad",
            content=attrs_content,
        )

        matched_kws = item.get("matched_keywords") or []
        kw_chips = [
            build_tag_chip(
                f"{k.get('original_keyword')} ({k.get('match_type')})",
                ACCENT_CYAN,
            )
            for k in matched_kws
        ]
        flag_chips = [build_flag_pill(str(f)) for f in (item.get("quality_flags") or [])]

        desc_card = build_section_card(
            title="Description & Match Details",
            content=ft.Column(
                spacing=12,
                controls=[
                    ft.Text(
                        str(item.get("description") or "No description provided."),
                        size=13,
                        color=TEXT_PRIMARY,
                        selectable=True,
                    ),
                    ft.Divider(height=1, color=BORDER_SUBTLE),
                    ft.Text("Matched Keywords", size=12, color=TEXT_SECONDARY, weight=ft.FontWeight.W_600),
                    ft.Row(wrap=True, spacing=8, run_spacing=6, controls=kw_chips or [ft.Text("None", size=12, color=TEXT_MUTED)]),
                    ft.Text("Completeness Checks", size=12, color=TEXT_SECONDARY, weight=ft.FontWeight.W_600),
                    ft.Row(
                        wrap=True,
                        spacing=8,
                        run_spacing=6,
                        controls=flag_chips or [build_tag_chip("Complete — No Missing Fields", COLOR_SUCCESS)],
                    ),
                ],
            ),
        )

        images = item.get("images") or []
        img_controls = [
            ft.Row(
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Icon(ft.Icons.IMAGE_OUTLINED, size=16, color=ACCENT_PRIMARY_LIGHT),
                    ft.Text(
                        str(im.get("url") or im),
                        size=11.5,
                        color=TEXT_SECONDARY,
                        expand=True,
                        max_lines=1,
                        overflow=ft.TextOverflow.ELLIPSIS,
                        selectable=True,
                    ),
                    secondary_button("Open Image", url=str(im.get("url") or im)),
                ],
            )
            for im in images[:10]
        ]
        images_card = build_section_card(
            title=f"Ad Photos ({len(images)})",
            content=ft.Column(
                spacing=8,
                controls=img_controls or [ft.Text("No photos attached to this ad.", size=12, color=TEXT_MUTED)],
            ),
        )

        self.overview_host.content = ft.Column(
            spacing=16,
            controls=[summary_card, attrs_card, desc_card, images_card],
        )
        self.history_host.content = self._render_history_tab(item, self._current_snapshots)
        self.raw_host.content = self._render_raw_tab(item)
        self.body_host.content = self.tabs.root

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
            await self.refresh()
        except ApiClientError as exc:
            show_toast(self.page, str(exc), is_error=True)
        finally:
            self.loading_indicator.visible = False
            self.fetch_phone_btn.disabled = False
            if self.page:
                self.page.update()

    async def refresh(self) -> None:
        lid = self.state.selected_listing_id
        if lid is None:
            self.apply_detail(None, [])
            if self.page:
                self.page.update()
            return
        self.loading_indicator.visible = True
        if self.page:
            self.page.update()
        try:
            detail = await self.api.get_listing_detail(lid)
            try:
                snaps = await self.api.get_listing_history(lid)
            except ApiClientError:
                snaps = []
            self.error_slot.visible = False
            self.apply_detail(detail, snaps)
        except ApiClientError as exc:
            self.error_slot.visible = True
            self.error_slot.content = build_error_state(
                "Could not load listing details", str(exc), on_retry=self._on_refresh
            )
            show_toast(self.page, str(exc), is_error=True)
        finally:
            self.loading_indicator.visible = False
            if self.page:
                self.page.update()

    async def _on_refresh(self, _e: ft.ControlEvent | None = None) -> None:
        await self.refresh()
