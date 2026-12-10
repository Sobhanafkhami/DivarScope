"""Screen 6: Listings Explorer — Universal category-agnostic search, filter, sort, and pagination."""

from __future__ import annotations

from typing import Any

import flet as ft

from frontend.components.status_badge import build_status_badge
from frontend.components.ui_kit import (
    build_data_table,
    build_empty_state,
    build_error_state,
    build_loading_indicator,
    build_page_header,
    build_section_card,
    build_tag_chip,
    ghost_button,
    primary_button,
    secondary_button,
    styled_dropdown,
    styled_text_field,
)
from frontend.services.api_client import ApiClient, ApiClientError
from frontend.state.app_state import AppState
from frontend.theme.tokens import (
    ACCENT_CYAN,
    ACCENT_PRIMARY_LIGHT,
    TEXT_MUTED,
    TEXT_SECONDARY,
    format_int,
    format_price,
    format_timestamp,
    show_toast,
)


class ListingsExplorerPage:
    """Category-agnostic listings table with keyword, source, category, location, and price filters."""

    def __init__(self, api: ApiClient, state: AppState) -> None:
        self.api = api
        self.state = state
        self.page: ft.Page | None = None

        self.current_page = 1
        self.total_pages = 1
        self.total_count = 0

        self.search_field = styled_text_field(
            "Search Ads",
            hint_text="Title, description, external ID...",
            prefix_icon=ft.Icons.SEARCH_ROUNDED,
            col={"xs": 12, "md": 4},
            on_submit=self._on_apply_filters,
        )
        self.keyword_dd = styled_dropdown(
            "Keyword", value="", options=[ft.dropdown.Option("", "All Keywords")], col={"xs": 12, "sm": 6, "md": 2}
        )
        self.source_dd = styled_dropdown(
            "Source", value="", options=[ft.dropdown.Option("", "All Sources")], col={"xs": 12, "sm": 6, "md": 2}
        )
        self.category_field = styled_text_field(
            "Category", hint_text="e.g. موبایل, خودرو...", col={"xs": 12, "sm": 6, "md": 2}
        )
        self.location_field = styled_text_field(
            "City / Location", hint_text="e.g. تهران, گیشا...", col={"xs": 12, "sm": 6, "md": 2}
        )
        self.min_price_field = styled_text_field("Min Price", hint_text="0", col={"xs": 6, "md": 2})
        self.max_price_field = styled_text_field("Max Price", hint_text="No max", col={"xs": 6, "md": 2})
        self.status_dd = styled_dropdown(
            "Status",
            value="",
            options=[
                ft.dropdown.Option("", "All Statuses"),
                ft.dropdown.Option("active", "Active"),
                ft.dropdown.Option("unavailable", "Unavailable"),
            ],
            col={"xs": 6, "md": 2},
        )
        self.sort_by_dd = styled_dropdown(
            "Sort By",
            value="last_seen_at",
            options=[
                ft.dropdown.Option("last_seen_at", "Last Seen"),
                ft.dropdown.Option("first_seen_at", "First Seen"),
                ft.dropdown.Option("published_at", "Published Date"),
                ft.dropdown.Option("price_amount", "Price"),
                ft.dropdown.Option("quality_score", "Quality Score"),
            ],
            col={"xs": 6, "md": 2},
        )
        self.sort_dir_dd = styled_dropdown(
            "Order",
            value="desc",
            options=[ft.dropdown.Option("desc", "Descending"), ft.dropdown.Option("asc", "Ascending")],
            col={"xs": 6, "md": 2},
        )

        self.table = build_data_table(
            columns=[
                ft.DataColumn(ft.Text("Title")),
                ft.DataColumn(ft.Text("Source")),
                ft.DataColumn(ft.Text("Category")),
                ft.DataColumn(ft.Text("Location")),
                ft.DataColumn(ft.Text("Price")),
                ft.DataColumn(ft.Text("Phone")),
                ft.DataColumn(ft.Text("Keywords")),
                ft.DataColumn(ft.Text("Attrs"), numeric=True),
                ft.DataColumn(ft.Text("Status")),
                ft.DataColumn(ft.Text("Last Seen")),
                ft.DataColumn(ft.Text("Actions")),
            ],
            column_spacing=12,
        )
        self.table_host = ft.Container()
        self.empty_state_holder = build_empty_state(
            title="No listings match your filters",
            description="Adjust your filters or run a keyword collection job.",
            icon=ft.Icons.SEARCH_OFF_ROUNDED,
            height=200,
        )
        self.page_info_text = ft.Text("Page 1 of 1 (0 results)", size=12, color=TEXT_SECONDARY)
        self.prev_btn = secondary_button("Previous", on_click=self._on_prev, disabled=True)
        self.next_btn = secondary_button("Next", on_click=self._on_next, disabled=True)
        self.loading_indicator = build_loading_indicator("Querying listings...", visible=False)
        self.error_slot = ft.Container(visible=False)
        self.root = self._build()

    def _build(self) -> ft.Control:
        header = build_page_header(
            title="Listings Explorer",
            subtitle="Search, filter, and inspect universal classified advertisements across all categories and sources",
            actions=[
                self.loading_indicator,
                secondary_button("Reset Filters", on_click=self._on_reset),
                primary_button("Apply Filters", icon=ft.Icons.FILTER_LIST_ROUNDED, on_click=self._on_apply_filters),
            ],
        )

        filters_card = build_section_card(
            content=ft.ResponsiveRow(
                spacing=10,
                run_spacing=10,
                controls=[
                    self.search_field,
                    self.keyword_dd,
                    self.source_dd,
                    self.category_field,
                    self.location_field,
                    self.min_price_field,
                    self.max_price_field,
                    self.status_dd,
                    self.sort_by_dd,
                    self.sort_dir_dd,
                ],
            )
        )

        footer = ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                self.page_info_text,
                ft.Row(spacing=8, controls=[self.prev_btn, self.next_btn]),
            ],
        )
        results_card = build_section_card(
            title="Collected Advertisements",
            content=ft.Column(spacing=12, controls=[self.table_host, footer]),
        )
        self.apply_listings({"total": 0, "total_pages": 1, "items": []})

        return ft.Column(
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            spacing=16,
            controls=[header, self.error_slot, filters_card, results_card],
        )

    def validate_filters(self) -> bool:
        self.min_price_field.error = None
        self.max_price_field.error = None
        min_p = None
        max_p = None
        if (self.min_price_field.value or "").strip():
            if not self.min_price_field.value.strip().isdigit():
                self.min_price_field.error = "Integer only"
                return False
            min_p = int(self.min_price_field.value.strip())
        if (self.max_price_field.value or "").strip():
            if not self.max_price_field.value.strip().isdigit():
                self.max_price_field.error = "Integer only"
                return False
            max_p = int(self.max_price_field.value.strip())
        if min_p is not None and max_p is not None and min_p > max_p:
            self.max_price_field.error = "Must be >= Min Price"
            return False
        return True

    def collect_query_params(self) -> dict[str, Any]:
        return {
            "search": (self.search_field.value or "").strip() or None,
            "keyword_id": int(self.keyword_dd.value) if (self.keyword_dd.value or "").isdigit() else None,
            "source_code": (self.source_dd.value or "").strip() or None,
            "category": (self.category_field.value or "").strip() or None,
            "location": (self.location_field.value or "").strip() or None,
            "status": (self.status_dd.value or "").strip() or None,
            "min_price": int(self.min_price_field.value.strip()) if (self.min_price_field.value or "").strip().isdigit() else None,
            "max_price": int(self.max_price_field.value.strip()) if (self.max_price_field.value or "").strip().isdigit() else None,
            "sort_by": self.sort_by_dd.value or "last_seen_at",
            "sort_dir": self.sort_dir_dd.value or "desc",
            "page": self.current_page,
            "page_size": 25,
        }

    def apply_filter_options(self, keywords: list[dict[str, Any]], sources: list[dict[str, Any]]) -> None:
        self.keyword_dd.options = [ft.dropdown.Option("", "All Keywords")] + [
            ft.dropdown.Option(str(k["id"]), str(k["original_keyword"])) for k in keywords
        ]
        self.source_dd.options = [ft.dropdown.Option("", "All Sources")] + [
            ft.dropdown.Option(str(s["code"]), str(s.get("display_name", s["code"]))) for s in sources
        ]

    def apply_listings(self, data: dict[str, Any]) -> None:
        items = data.get("items") or []
        self.total_count = int(data.get("total", 0) or 0)
        self.total_pages = max(1, int(data.get("total_pages", 1) or 1))
        self.page_info_text.value = f"Page {self.current_page} of {self.total_pages} ({format_int(self.total_count)} results)"
        self.prev_btn.disabled = self.current_page <= 1
        self.next_btn.disabled = self.current_page >= self.total_pages

        if not items:
            self.table.rows = []
            self.table_host.content = self.empty_state_holder
            return

        rows: list[ft.DataRow] = []
        for item in items:
            lid = int(item["id"])
            title_txt = str(item.get("title") or item.get("external_id") or "Untitled")
            cat_txt = " / ".join(x for x in (item.get("category"), item.get("subcategory")) if x) or "—"
            loc_txt = ", ".join(x for x in (item.get("city"), item.get("location")) if x) or "—"
            price_txt = format_price(
                item.get("price_amount"),
                item.get("price_currency"),
                item.get("price_raw"),
                item.get("price_type"),
            )
            kws = [str(k.get("original_keyword", "")) for k in (item.get("matched_keywords") or [])]
            kw_chips = [build_tag_chip(k, ACCENT_PRIMARY_LIGHT) for k in kws[:2]]
            if len(kws) > 2:
                kw_chips.append(build_tag_chip(f"+{len(kws) - 2}", TEXT_MUTED))

            phone = item.get("contact_phone")
            c_status = item.get("contact_status")
            if phone:
                phone_cell: ft.Control = build_tag_chip(str(phone), ACCENT_CYAN, mono=True)
            elif c_status:
                phone_cell = ft.Text(str(c_status), size=11, color=TEXT_MUTED)
            else:
                phone_cell = ft.Text("—", size=11, color=TEXT_MUTED)

            rows.append(
                ft.DataRow(
                    cells=[
                        ft.DataCell(ft.Text(title_txt[:42] + ("…" if len(title_txt) > 42 else ""), size=12, weight=ft.FontWeight.W_500, tooltip=title_txt)),
                        ft.DataCell(build_tag_chip(str(item.get("source_code", "")), ACCENT_CYAN, mono=True)),
                        ft.DataCell(ft.Text(cat_txt[:26] + ("…" if len(cat_txt) > 26 else ""), size=11, color=TEXT_SECONDARY, tooltip=cat_txt)),
                        ft.DataCell(ft.Text(loc_txt[:24], size=11, color=TEXT_SECONDARY)),
                        ft.DataCell(ft.Text(price_txt, size=12, weight=ft.FontWeight.W_600)),
                        ft.DataCell(phone_cell),
                        ft.DataCell(ft.Row(spacing=4, tight=True, controls=kw_chips or [ft.Text("—", color=TEXT_MUTED)])),
                        ft.DataCell(ft.Text(format_int(item.get("attributes_count", 0)), size=12)),
                        ft.DataCell(build_status_badge(str(item.get("status", "active")))),
                        ft.DataCell(ft.Text(format_timestamp(item.get("last_seen_at")), size=11, color=TEXT_SECONDARY)),
                        ft.DataCell(
                            ft.Row(
                                spacing=2,
                                tight=True,
                                controls=[
                                    ghost_button("Inspect", icon=ft.Icons.VISIBILITY_OUTLINED, on_click=lambda _e, target=lid: self._open_detail(target)),
                                    ghost_button("Open", icon=ft.Icons.OPEN_IN_NEW_ROUNDED, url=str(item.get("canonical_url") or "")),
                                ],
                            )
                        ),
                    ]
                )
            )
        self.table.rows = rows
        self.table_host.content = ft.Row(scroll=ft.ScrollMode.AUTO, controls=[self.table])

    def _open_detail(self, listing_id: int) -> None:
        self.state.selected_listing_id = listing_id
        if self.state.on_open_listing:
            self.state.on_open_listing(listing_id)

    async def _on_apply_filters(self, _e: ft.ControlEvent | None = None) -> None:
        if not self.validate_filters():
            if self.page:
                self.page.update()
            return
        self.current_page = 1
        await self.refresh()

    async def _on_reset(self, _e: ft.ControlEvent) -> None:
        self.search_field.value = ""
        self.keyword_dd.value = ""
        self.source_dd.value = ""
        self.category_field.value = ""
        self.location_field.value = ""
        self.min_price_field.value = ""
        self.max_price_field.value = ""
        self.status_dd.value = ""
        self.sort_by_dd.value = "last_seen_at"
        self.sort_dir_dd.value = "desc"
        self.current_page = 1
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
            self.error_slot.content = build_error_state("Failed to query listings", str(exc), on_retry=self._on_apply_filters)
            show_toast(self.page, str(exc), is_error=True)
        finally:
            self.loading_indicator.visible = False
            if self.page:
                self.page.update()
