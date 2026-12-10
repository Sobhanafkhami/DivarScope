"""Listings -> Browse & Filter: Decluttered explorer with progressive filter drawer, chips, and inline export."""

from __future__ import annotations

from typing import Any, Callable

import flet as ft

from frontend.components.status_badge import build_status_badge
from frontend.components.ui_kit import (
    build_data_table,
    build_empty_state,
    build_error_state,
    build_filter_chip,
    build_loading_indicator,
    build_section_card,
    build_tag_chip,
    ghost_button,
    primary_button,
    secondary_button,
    styled_dropdown,
    styled_text_field,
    wrap_responsive_table,
)
from frontend.services.api_client import ApiClient, ApiClientError
from frontend.state.app_state import COLLECT_NEW_SEARCH, TAB_COLLECT, AppState
from frontend.theme.tokens import (
    ACCENT_CYAN,
    ACCENT_PRIMARY_LIGHT,
    BG_ELEVATED,
    BORDER_SUBTLE,
    RADIUS_MD,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    format_int,
    format_price,
    format_timestamp,
    show_toast,
)

SORT_OPTIONS: list[tuple[str, str]] = [
    ("last_seen_at:desc", "Newest Seen"),
    ("last_seen_at:asc", "Oldest Seen"),
    ("published_at:desc", "Recently Published"),
    ("price_amount:asc", "Price: Low to High"),
    ("price_amount:desc", "Price: High to Low"),
    ("quality_score:desc", "Most Complete"),
]


class ListingsExplorerPage:
    """Decluttered listings browser with collapsible secondary filters, active chips, and 6-column table."""

    def __init__(
        self,
        api: ApiClient,
        state: AppState,
        on_inspect_listing: Callable[[int], None] | None = None,
        on_open_export: Callable[[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]], None] | None = None,
    ) -> None:
        self.api = api
        self.state = state
        self.on_inspect_listing = on_inspect_listing
        self.on_open_export = on_open_export
        self.page: ft.Page | None = None

        self.current_page = 1
        self.total_pages = 1
        self.total_count = 0
        self.filters_expanded = False
        self._cached_keywords: list[dict[str, Any]] = []
        self._cached_sources: list[dict[str, Any]] = []

        # Primary top bar controls
        self.search_field = styled_text_field(
            "Search Ads",
            hint_text="Title, description, or ad ID...",
            prefix_icon=ft.Icons.SEARCH_ROUNDED,
            col={"xs": 12, "md": 6, "xl": 3},
            on_submit=self._on_apply_filters,
        )
        self.source_dd = styled_dropdown(
            "Source",
            value="",
            options=[ft.dropdown.Option("", "All Sources")],
            col={"xs": 12, "sm": 6, "md": 3, "xl": 2},
            on_select=self._on_apply_filters,
        )
        self.location_field = styled_text_field(
            "City / Area",
            hint_text="e.g. تهران, گیشا...",
            col={"xs": 12, "sm": 6, "md": 3, "xl": 2},
            on_submit=self._on_apply_filters,
        )
        self.sort_dd = styled_dropdown(
            "Sort",
            value="last_seen_at:desc",
            options=[ft.dropdown.Option(k, lbl) for k, lbl in SORT_OPTIONS],
            col={"xs": 12, "sm": 6, "md": 4, "xl": 2},
            on_select=self._on_apply_filters,
        )
        self.filters_toggle_btn = secondary_button(
            "Filters",
            icon=ft.Icons.TUNE_ROUNDED,
            on_click=self._toggle_secondary_filters,
        )
        self.export_btn = primary_button(
            "Export",
            icon=ft.Icons.DOWNLOAD_ROUNDED,
            on_click=self._handle_export_click,
        )

        # Collapsible secondary filters
        self.min_price_field = styled_text_field("Min Price", hint_text="0", col={"xs": 6, "sm": 4, "md": 2})
        self.max_price_field = styled_text_field("Max Price", hint_text="No max", col={"xs": 6, "sm": 4, "md": 2})
        self.category_field = styled_text_field(
            "Category", hint_text="e.g. موبایل, خودرو...", col={"xs": 12, "sm": 4, "md": 3}
        )
        self.keyword_dd = styled_dropdown(
            "Saved Keyword",
            value="",
            options=[ft.dropdown.Option("", "All Keywords")],
            col={"xs": 12, "sm": 6, "md": 3},
        )
        self.status_dd = styled_dropdown(
            "Status",
            value="",
            options=[
                ft.dropdown.Option("", "All Statuses"),
                ft.dropdown.Option("active", "Active"),
                ft.dropdown.Option("unavailable", "Unavailable"),
            ],
            col={"xs": 12, "sm": 6, "md": 2},
        )

        self.secondary_filters_panel = ft.Container(
            visible=False,
            bgcolor=BG_ELEVATED,
            border=ft.Border.all(1, BORDER_SUBTLE),
            border_radius=ft.BorderRadius.all(RADIUS_MD),
            padding=ft.Padding.all(12),
            content=ft.Column(
                spacing=10,
                controls=[
                    ft.ResponsiveRow(
                        spacing=10,
                        run_spacing=10,
                        controls=[
                            self.min_price_field,
                            self.max_price_field,
                            self.category_field,
                            self.keyword_dd,
                            self.status_dd,
                        ],
                    ),
                    ft.Row(
                        alignment=ft.MainAxisAlignment.END,
                        spacing=8,
                        controls=[
                            ghost_button("Clear All", on_click=self._on_reset),
                            primary_button("Apply Filters", icon=ft.Icons.CHECK_ROUNDED, on_click=self._on_apply_filters),
                        ],
                    ),
                ],
            ),
        )

        self.active_chips_row = ft.Row(wrap=True, spacing=6, run_spacing=6)
        self.active_chips_host = ft.Container(visible=False)

        self.table = build_data_table(
            columns=[
                ft.DataColumn(ft.Text("Listing")),
                ft.DataColumn(ft.Text("Location & Seen")),
                ft.DataColumn(ft.Text("Price")),
                ft.DataColumn(ft.Text("Seller Phone")),
                ft.DataColumn(ft.Text("Status")),
                ft.DataColumn(ft.Text("Actions")),
            ],
            column_spacing=14,
            row_min_height=58,
            row_max_height=78,
        )
        self.table_host = ft.Container()
        self.page_info_text = ft.Text("Page 1 of 1 (0 results)", size=12, color=TEXT_SECONDARY)
        self.prev_btn = secondary_button("Previous", on_click=self._on_prev, disabled=True)
        self.next_btn = secondary_button("Next", on_click=self._on_next, disabled=True)
        self.loading_indicator = build_loading_indicator("Loading ads...", visible=False)
        self.error_slot = ft.Container(visible=False)
        self.root = self._build()

    def _build(self) -> ft.Control:
        top_bar = build_section_card(
            padding=14,
            content=ft.Column(
                spacing=10,
                controls=[
                    ft.ResponsiveRow(
                        spacing=10,
                        run_spacing=10,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            self.search_field,
                            self.source_dd,
                            self.location_field,
                            self.sort_dd,
                            ft.Container(
                                col={"xs": 12, "sm": 6, "md": 8, "xl": 3},
                                content=ft.Row(
                                    spacing=8,
                                    run_spacing=8,
                                    wrap=True,
                                    alignment=ft.MainAxisAlignment.END,
                                    controls=[self.filters_toggle_btn, self.export_btn],
                                ),
                            ),
                        ],
                    ),
                    self.secondary_filters_panel,
                    self.active_chips_host,
                ],
            ),
        )

        footer = ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            wrap=True,
            run_spacing=8,
            controls=[
                self.page_info_text,
                ft.Row(spacing=8, controls=[self.prev_btn, self.next_btn]),
            ],
        )
        results_card = build_section_card(
            title="Collected Ads",
            subtitle="Click any listing row to inspect specifications, seller phone, and price history",
            header_right=self.loading_indicator,
            content=ft.Column(spacing=12, controls=[self.table_host, footer]),
        )
        self.apply_listings({"total": 0, "total_pages": 1, "items": []})

        return ft.Column(
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            spacing=16,
            controls=[self.error_slot, top_bar, results_card],
        )

    def _toggle_secondary_filters(self, _e: ft.ControlEvent | None = None) -> None:
        self.filters_expanded = not self.filters_expanded
        self.secondary_filters_panel.visible = self.filters_expanded
        if self.page:
            self.page.update()

    def active_secondary_filter_count(self) -> int:
        cnt = 0
        if (self.min_price_field.value or "").strip():
            cnt += 1
        if (self.max_price_field.value or "").strip():
            cnt += 1
        if (self.category_field.value or "").strip():
            cnt += 1
        if (self.keyword_dd.value or "").strip():
            cnt += 1
        if (self.status_dd.value or "").strip():
            cnt += 1
        return cnt

    def active_filter_count(self) -> int:
        cnt = self.active_secondary_filter_count()
        if (self.search_field.value or "").strip():
            cnt += 1
        if (self.source_dd.value or "").strip():
            cnt += 1
        if (self.location_field.value or "").strip():
            cnt += 1
        return cnt

    def _sync_filter_badges_and_chips(self) -> None:
        sec_cnt = self.active_secondary_filter_count()
        self.filters_toggle_btn.content = f"Filters ({sec_cnt} active)" if sec_cnt else "Filters"

        chips: list[ft.Control] = []
        if (self.search_field.value or "").strip():
            chips.append(build_filter_chip(f"Search: {self.search_field.value.strip()}", lambda _e: self._clear_single_filter("search")))
        if (self.source_dd.value or "").strip():
            chips.append(build_filter_chip(f"Source: {self.source_dd.value}", lambda _e: self._clear_single_filter("source")))
        if (self.location_field.value or "").strip():
            chips.append(build_filter_chip(f"City: {self.location_field.value.strip()}", lambda _e: self._clear_single_filter("location")))
        if (self.category_field.value or "").strip():
            chips.append(build_filter_chip(f"Category: {self.category_field.value.strip()}", lambda _e: self._clear_single_filter("category")))
        if (self.keyword_dd.value or "").strip():
            kw_label = next(
                (str(k.get("original_keyword")) for k in self._cached_keywords if str(k.get("id")) == str(self.keyword_dd.value)),
                f"Keyword #{self.keyword_dd.value}",
            )
            chips.append(build_filter_chip(f"Keyword: {kw_label}", lambda _e: self._clear_single_filter("keyword")))
        if (self.status_dd.value or "").strip():
            chips.append(build_filter_chip(f"Status: {self.status_dd.value}", lambda _e: self._clear_single_filter("status")))
        if (self.min_price_field.value or "").strip():
            chips.append(build_filter_chip(f"Min: {self.min_price_field.value.strip()}", lambda _e: self._clear_single_filter("min_price")))
        if (self.max_price_field.value or "").strip():
            chips.append(build_filter_chip(f"Max: {self.max_price_field.value.strip()}", lambda _e: self._clear_single_filter("max_price")))

        if chips:
            self.active_chips_row.controls = [
                *chips,
                ghost_button("Clear All", icon=ft.Icons.CLEAR_ALL_ROUNDED, on_click=self._on_reset),
            ]
            self.active_chips_host.content = self.active_chips_row
            self.active_chips_host.visible = True
        else:
            self.active_chips_row.controls = []
            self.active_chips_host.visible = False

    def _clear_single_filter(self, key: str) -> None:
        if key == "search":
            self.search_field.value = ""
        elif key == "source":
            self.source_dd.value = ""
        elif key == "location":
            self.location_field.value = ""
        elif key == "category":
            self.category_field.value = ""
        elif key == "keyword":
            self.keyword_dd.value = ""
        elif key == "status":
            self.status_dd.value = ""
        elif key == "min_price":
            self.min_price_field.value = ""
        elif key == "max_price":
            self.max_price_field.value = ""
        self.current_page = 1
        self._sync_filter_badges_and_chips()
        if self.page:
            self.page.run_task(self.refresh)

    def validate_filters(self) -> bool:
        self.min_price_field.error = None
        self.max_price_field.error = None
        min_p = None
        max_p = None
        if (self.min_price_field.value or "").strip():
            if not self.min_price_field.value.strip().isdigit():
                self.min_price_field.error = "Integer only"
                self.filters_expanded = True
                self.secondary_filters_panel.visible = True
                return False
            min_p = int(self.min_price_field.value.strip())
        if (self.max_price_field.value or "").strip():
            if not self.max_price_field.value.strip().isdigit():
                self.max_price_field.error = "Integer only"
                self.filters_expanded = True
                self.secondary_filters_panel.visible = True
                return False
            max_p = int(self.max_price_field.value.strip())
        if min_p is not None and max_p is not None and min_p > max_p:
            self.max_price_field.error = "Must be >= Min Price"
            self.filters_expanded = True
            self.secondary_filters_panel.visible = True
            return False
        return True

    def collect_query_params(self) -> dict[str, Any]:
        sort_raw = self.sort_dd.value or "last_seen_at:desc"
        sort_by, _, sort_dir = sort_raw.partition(":")
        return {
            "search": (self.search_field.value or "").strip() or None,
            "keyword_id": int(self.keyword_dd.value) if (self.keyword_dd.value or "").isdigit() else None,
            "source_code": (self.source_dd.value or "").strip() or None,
            "category": (self.category_field.value or "").strip() or None,
            "location": (self.location_field.value or "").strip() or None,
            "status": (self.status_dd.value or "").strip() or None,
            "min_price": int(self.min_price_field.value.strip()) if (self.min_price_field.value or "").strip().isdigit() else None,
            "max_price": int(self.max_price_field.value.strip()) if (self.max_price_field.value or "").strip().isdigit() else None,
            "sort_by": sort_by or "last_seen_at",
            "sort_dir": sort_dir or "desc",
            "page": self.current_page,
            "page_size": 25,
        }

    def get_active_export_filters(self) -> dict[str, Any]:
        params = self.collect_query_params()
        return {
            "search": params.get("search"),
            "keyword_id": params.get("keyword_id"),
            "source_code": params.get("source_code"),
            "category": params.get("category"),
            "location": params.get("location"),
            "status": params.get("status"),
            "min_price": params.get("min_price"),
            "max_price": params.get("max_price"),
        }

    def _handle_export_click(self, _e: ft.ControlEvent) -> None:
        if self.on_open_export is not None:
            self.on_open_export(
                self.get_active_export_filters(),
                self._cached_keywords,
                self._cached_sources,
            )

    def apply_filter_options(self, keywords: list[dict[str, Any]], sources: list[dict[str, Any]]) -> None:
        self._cached_keywords = list(keywords)
        self._cached_sources = list(sources)
        self.keyword_dd.options = [ft.dropdown.Option("", "All Keywords")] + [
            ft.dropdown.Option(str(k["id"]), str(k["original_keyword"])) for k in keywords
        ]
        self.source_dd.options = [ft.dropdown.Option("", "All Sources")] + [
            ft.dropdown.Option(str(s["code"]), str(s.get("display_name", s["code"]))) for s in sources
        ]

    def apply_listings(self, data: dict[str, Any]) -> None:
        self._sync_filter_badges_and_chips()
        items = data.get("items") or []
        self.total_count = int(data.get("total", 0) or 0)
        self.total_pages = max(1, int(data.get("total_pages", 1) or 1))
        self.page_info_text.value = f"Page {self.current_page} of {self.total_pages} ({format_int(self.total_count)} ads)"
        self.prev_btn.disabled = self.current_page <= 1
        self.next_btn.disabled = self.current_page >= self.total_pages

        if not items:
            self.table.rows = []
            has_filters = self.active_filter_count() > 0
            self.table_host.content = build_empty_state(
                title="No ads match your filters" if has_filters else "No ads collected yet",
                description=(
                    "Clear or adjust your filters to broaden the results."
                    if has_filters
                    else "Run a keyword search in Collect to start populating your listings."
                ),
                icon=ft.Icons.SEARCH_OFF_ROUNDED if has_filters else ft.Icons.INVENTORY_2_OUTLINED,
                action=(
                    secondary_button("Clear Filters", icon=ft.Icons.CLEAR_ALL_ROUNDED, on_click=self._on_reset)
                    if has_filters
                    else primary_button(
                        "Run Your First Search",
                        icon=ft.Icons.ROCKET_LAUNCH_ROUNDED,
                        on_click=lambda _e: self.state.navigate_to(TAB_COLLECT, COLLECT_NEW_SEARCH),
                    )
                ),
                height=210,
            )
            return

        rows: list[ft.DataRow] = []
        for item in items:
            lid = int(item["id"])
            title_txt = str(item.get("title") or item.get("external_id") or "Untitled")
            cat_txt = " / ".join(x for x in (item.get("category"), item.get("subcategory")) if x) or "General"
            loc_txt = ", ".join(x for x in (item.get("city"), item.get("location")) if x) or "—"
            price_txt = format_price(
                item.get("price_amount"),
                item.get("price_currency"),
                item.get("price_raw"),
                item.get("price_type"),
            )
            obs_count = int(item.get("observation_count", 1) or 1)
            kws = [str(k.get("original_keyword", "")) for k in (item.get("matched_keywords") or [])]

            meta_row_controls: list[ft.Control] = [
                build_tag_chip(str(item.get("source_code", "")), ACCENT_CYAN, mono=True),
                ft.Text(
                    cat_txt[:26] + ("…" if len(cat_txt) > 26 else ""),
                    size=11,
                    color=TEXT_SECONDARY,
                    tooltip=cat_txt,
                ),
            ]
            if kws:
                meta_row_controls.append(build_tag_chip(kws[0], ACCENT_PRIMARY_LIGHT))
                if len(kws) > 1:
                    meta_row_controls.append(ft.Text(f"+{len(kws) - 1}", size=10.5, color=TEXT_MUTED))

            phone = item.get("contact_phone")
            c_status = item.get("contact_status")
            if phone:
                phone_cell: ft.Control = build_tag_chip(str(phone), ACCENT_CYAN, mono=True)
            elif c_status:
                phone_cell = ft.Text(str(c_status).replace("_", " ").title(), size=11, color=TEXT_MUTED)
            else:
                phone_cell = ft.Text("—", size=11, color=TEXT_MUTED)

            price_controls: list[ft.Control] = [
                ft.Text(price_txt, size=12.5, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY),
            ]
            if obs_count > 1:
                price_controls.append(ft.Text(f"Seen {obs_count}×", size=10.5, color=TEXT_MUTED))

            status_controls: list[ft.Control] = [
                build_status_badge(str(item.get("status", "active"))),
                ft.Text(f"{format_int(item.get('attributes_count', 0))} specs", size=10.5, color=TEXT_MUTED),
            ]

            rows.append(
                ft.DataRow(
                    cells=[
                        ft.DataCell(
                            ft.Column(
                                spacing=4,
                                alignment=ft.MainAxisAlignment.CENTER,
                                controls=[
                                    ft.Text(
                                        title_txt[:46] + ("…" if len(title_txt) > 46 else ""),
                                        size=12.5,
                                        weight=ft.FontWeight.W_600,
                                        tooltip=title_txt,
                                    ),
                                    ft.Row(spacing=6, tight=True, controls=meta_row_controls),
                                ],
                            ),
                            on_tap=lambda _e, target=lid: self._open_detail(target),
                        ),
                        ft.DataCell(
                            ft.Column(
                                spacing=2,
                                alignment=ft.MainAxisAlignment.CENTER,
                                controls=[
                                    ft.Text(loc_txt[:26] + ("…" if len(loc_txt) > 26 else ""), size=12, color=TEXT_PRIMARY),
                                    ft.Text(format_timestamp(item.get("last_seen_at")), size=10.5, color=TEXT_MUTED),
                                ],
                            ),
                            on_tap=lambda _e, target=lid: self._open_detail(target),
                        ),
                        ft.DataCell(
                            ft.Column(
                                spacing=2,
                                alignment=ft.MainAxisAlignment.CENTER,
                                controls=price_controls,
                            ),
                            on_tap=lambda _e, target=lid: self._open_detail(target),
                        ),
                        ft.DataCell(phone_cell, on_tap=lambda _e, target=lid: self._open_detail(target)),
                        ft.DataCell(
                            ft.Column(
                                spacing=2,
                                alignment=ft.MainAxisAlignment.CENTER,
                                controls=status_controls,
                            ),
                            on_tap=lambda _e, target=lid: self._open_detail(target),
                        ),
                        ft.DataCell(
                            ft.Row(
                                spacing=2,
                                tight=True,
                                controls=[
                                    ghost_button("Details", icon=ft.Icons.VISIBILITY_OUTLINED, on_click=lambda _e, target=lid: self._open_detail(target)),
                                    ghost_button("Open", icon=ft.Icons.OPEN_IN_NEW_ROUNDED, url=str(item.get("canonical_url") or "")),
                                ],
                            )
                        ),
                    ]
                )
            )
        self.table.rows = rows
        self.table_host.content = wrap_responsive_table(self.table, min_width=760)

    def _open_detail(self, listing_id: int) -> None:
        self.state.selected_listing_id = listing_id
        if self.on_inspect_listing is not None:
            self.on_inspect_listing(listing_id)
        elif self.state.on_open_listing is not None:
            self.state.on_open_listing(listing_id)

    async def _on_apply_filters(self, _e: ft.ControlEvent | None = None) -> None:
        if not self.validate_filters():
            if self.page:
                self.page.update()
            return
        self.current_page = 1
        await self.refresh()

    async def _on_reset(self, _e: ft.ControlEvent | None = None) -> None:
        self.search_field.value = ""
        self.keyword_dd.value = ""
        self.source_dd.value = ""
        self.category_field.value = ""
        self.location_field.value = ""
        self.min_price_field.value = ""
        self.max_price_field.value = ""
        self.status_dd.value = ""
        self.sort_dd.value = "last_seen_at:desc"
        self.current_page = 1
        self._sync_filter_badges_and_chips()
        await self.refresh()

    async def _on_prev(self, _e: ft.ControlEvent) -> None:
        if self.current_page > 1:
            self.current_page -= 1
            await self.refresh()

    async def _on_next(self, _e: ft.ControlEvent) -> None:
        if self.current_page < self.total_pages:
            self.current_page += 1
            await self.refresh()

    async def refresh(self) -> None:
        self.loading_indicator.visible = True
        if self.page:
            self.page.update()
        try:
            keywords = await self.api.list_keywords()
            sources = await self.api.list_sources()
            self.apply_filter_options(keywords, sources)
            data = await self.api.list_listings(**self.collect_query_params())
            self.error_slot.visible = False
            self.apply_listings(data)
        except ApiClientError as exc:
            self.error_slot.visible = True
            self.error_slot.content = build_error_state(
                "Could not load listings", str(exc), on_retry=self._on_apply_filters
            )
            show_toast(self.page, str(exc), is_error=True)
        finally:
            self.loading_indicator.visible = False
            if self.page:
                self.page.update()
