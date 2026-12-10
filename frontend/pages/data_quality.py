"""Insights -> Data Quality: Completeness scores, missing-field KPIs, and flagged ads."""

from __future__ import annotations

from typing import Any

import flet as ft

from frontend.components.kpi_card import build_kpi_card
from frontend.components.status_badge import build_flag_pill
from frontend.components.ui_kit import (
    build_data_table,
    build_empty_state,
    build_error_state,
    build_loading_indicator,
    build_section_card,
    build_tag_chip,
    ghost_button,
    secondary_button,
    styled_dropdown,
    wrap_responsive_table,
)
from frontend.services.api_client import ApiClient, ApiClientError
from frontend.state.app_state import TAB_LISTINGS, AppState
from frontend.theme.tokens import (
    ACCENT_CYAN,
    ACCENT_PRIMARY,
    COLOR_ERROR,
    COLOR_INFO,
    COLOR_SUCCESS,
    COLOR_WARNING,
    TEXT_SECONDARY,
    format_int,
    show_toast,
)


class DataQualityPage:
    """Inspect ad completeness scores and filter flagged listings by missing or unclear fields."""

    def __init__(self, api: ApiClient, state: AppState) -> None:
        self.api = api
        self.state = state
        self.page: ft.Page | None = None

        self.flag_dd = styled_dropdown(
            "Filter by Issue",
            value="",
            options=[
                ft.dropdown.Option("", "All Flagged Ads"),
                ft.dropdown.Option("missing_price", "Missing Price"),
                ft.dropdown.Option("ambiguous_currency", "Unclear Currency"),
                ft.dropdown.Option("missing_location", "Missing Location"),
                ft.dropdown.Option("missing_category", "Missing Category"),
                ft.dropdown.Option("missing_attributes", "No Extra Specs"),
                ft.dropdown.Option("missing_title", "Missing Title"),
                ft.dropdown.Option("invalid_price", "Invalid Price"),
            ],
            width=210,
            on_select=self._on_refresh,
        )
        self.kpi_row = ft.ResponsiveRow(spacing=12, run_spacing=12)
        self.table = build_data_table(
            columns=[
                ft.DataColumn(ft.Text("Listing")),
                ft.DataColumn(ft.Text("Site")),
                ft.DataColumn(ft.Text("Category")),
                ft.DataColumn(ft.Text("Listed Price")),
                ft.DataColumn(ft.Text("Score"), numeric=True),
                ft.DataColumn(ft.Text("Issues")),
                ft.DataColumn(ft.Text("")),
            ],
            column_spacing=14,
            row_min_height=50,
            row_max_height=66,
        )
        self.table_host = ft.Container()
        self.empty_state_holder = build_empty_state(
            title="All listings look complete",
            description="No collected ads match the selected completeness issue.",
            icon=ft.Icons.VERIFIED_OUTLINED,
            action=secondary_button("View All Listings", on_click=lambda _e: self.state.navigate_to(TAB_LISTINGS)),
            height=190,
        )
        self.loading_indicator = build_loading_indicator("Checking completeness...", visible=False)
        self.error_slot = ft.Container(visible=False)
        self.root = self._build()

    def _build(self) -> ft.Control:
        toolbar = ft.ResponsiveRow(
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=12,
            run_spacing=10,
            controls=[
                ft.Text(
                    "See which ads are missing price, location, or category details — all ads are kept safely without dropping data.",
                    size=12.5,
                    color=TEXT_SECONDARY,
                    col={"xs": 12, "lg": 7},
                ),
                ft.Container(
                    col={"xs": 12, "lg": 5},
                    content=ft.Row(
                        wrap=True,
                        spacing=8,
                        run_spacing=8,
                        alignment=ft.MainAxisAlignment.END,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            self.loading_indicator,
                            self.flag_dd,
                            secondary_button("Refresh", icon=ft.Icons.REFRESH_ROUNDED, on_click=self._on_refresh),
                        ],
                    ),
                ),
            ],
        )
        self.apply_quality_data({"live_summary": {}, "flagged_listings": []})
        return ft.Column(
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            spacing=16,
            controls=[
                toolbar,
                self.error_slot,
                self.kpi_row,
                build_section_card(
                    title="Flagged Ads",
                    subtitle="Click any issue card above to filter this list, or open an ad to inspect its details",
                    content=self.table_host,
                ),
            ],
        )

    def _toggle_flag_filter(self, flag_key: str) -> None:
        self.flag_dd.value = "" if self.flag_dd.value == flag_key else flag_key
        if self.page:
            self.page.run_task(self.refresh)

    def _clear_flag_filter(self, _e: ft.ControlEvent) -> None:
        self.flag_dd.value = ""
        if self.page:
            self.page.run_task(self.refresh)

    def apply_quality_data(self, data: dict[str, Any]) -> None:
        summary = data.get("live_summary") or {}
        selected = self.flag_dd.value or ""
        col = {"xs": 12, "sm": 6, "lg": 3}
        self.kpi_row.controls = [
            build_kpi_card(
                "Avg Completeness",
                f"{float(summary.get('average_quality_score', 0.0)) * 100:.1f}%",
                f"{format_int(summary.get('valid_records', 0))} complete / {format_int(summary.get('total_records', 0))} total",
                ft.Icons.VERIFIED_ROUNDED,
                COLOR_SUCCESS,
                col=col,
            ),
            build_kpi_card(
                "Missing Price",
                format_int(summary.get("missing_price_count", 0)),
                "Click to filter",
                ft.Icons.MONEY_OFF_ROUNDED,
                COLOR_WARNING,
                selected=(selected == "missing_price"),
                on_click=lambda _e: self._toggle_flag_filter("missing_price"),
                col=col,
            ),
            build_kpi_card(
                "Unclear Currency",
                format_int(summary.get("ambiguous_currency_count", 0)),
                "Original currency kept",
                ft.Icons.CURRENCY_EXCHANGE_ROUNDED,
                COLOR_ERROR,
                selected=(selected == "ambiguous_currency"),
                on_click=lambda _e: self._toggle_flag_filter("ambiguous_currency"),
                col=col,
            ),
            build_kpi_card(
                "Missing Location",
                format_int(summary.get("missing_location_count", 0)),
                "Click to filter",
                ft.Icons.LOCATION_OFF_OUTLINED,
                COLOR_INFO,
                selected=(selected == "missing_location"),
                on_click=lambda _e: self._toggle_flag_filter("missing_location"),
                col=col,
            ),
            build_kpi_card(
                "Missing Category",
                format_int(summary.get("missing_category_count", 0)),
                "Click to filter",
                ft.Icons.CATEGORY_OUTLINED,
                ACCENT_PRIMARY,
                selected=(selected == "missing_category"),
                on_click=lambda _e: self._toggle_flag_filter("missing_category"),
                col=col,
            ),
            build_kpi_card(
                "No Extra Specs",
                format_int(summary.get("missing_attributes_count", 0)),
                "No specs listed in ad",
                ft.Icons.DATA_OBJECT_ROUNDED,
                ACCENT_CYAN,
                selected=(selected == "missing_attributes"),
                on_click=lambda _e: self._toggle_flag_filter("missing_attributes"),
                col=col,
            ),
            build_kpi_card(
                "Shared Across Keywords",
                format_int(summary.get("duplicate_associations_count", 0)),
                "Deduplicated shared ads",
                ft.Icons.LINK_ROUNDED,
                COLOR_SUCCESS,
                col=col,
            ),
            build_kpi_card(
                "Flagged Ads",
                format_int(summary.get("flagged_records", 0)),
                "Saved with metadata",
                ft.Icons.FLAG_OUTLINED,
                COLOR_WARNING,
                col=col,
            ),
        ]

        flagged = data.get("flagged_listings") or []
        if not flagged:
            self.table.rows = []
            if selected:
                self.table_host.content = build_empty_state(
                    title="No ads with this issue",
                    description="Clear the issue filter to see all flagged ads.",
                    icon=ft.Icons.VERIFIED_OUTLINED,
                    action=secondary_button("Clear Filter", on_click=self._clear_flag_filter),
                    height=180,
                )
            else:
                self.table_host.content = self.empty_state_holder
            return

        rows: list[ft.DataRow] = []
        for item in flagged:
            lid = int(item["id"])
            title = str(item.get("title") or item.get("external_id") or f"#{lid}")
            flags = [build_flag_pill(str(f)) for f in (item.get("quality_flags") or [])[:4]]
            rows.append(
                ft.DataRow(
                    cells=[
                        ft.DataCell(
                            ft.Text(title[:40] + ("…" if len(title) > 40 else ""), size=12, tooltip=title),
                            on_tap=lambda _e, target=lid: self._open_detail(target),
                        ),
                        ft.DataCell(build_tag_chip(str(item.get("source_code", "")), ACCENT_CYAN, mono=True)),
                        ft.DataCell(ft.Text(str(item.get("category") or "—"), size=11.5, color=TEXT_SECONDARY)),
                        ft.DataCell(ft.Text(str(item.get("price_raw") or "—"), size=11.5, color=TEXT_SECONDARY)),
                        ft.DataCell(ft.Text(f"{float(item.get('quality_score', 0)) * 100:.0f}%", size=12)),
                        ft.DataCell(ft.Row(spacing=4, tight=True, controls=flags)),
                        ft.DataCell(
                            ghost_button(
                                "Details",
                                icon=ft.Icons.VISIBILITY_OUTLINED,
                                on_click=lambda _e, target=lid: self._open_detail(target),
                            )
                        ),
                    ]
                )
            )
        self.table.rows = rows
        self.table_host.content = wrap_responsive_table(self.table, min_width=700)

    def _open_detail(self, listing_id: int) -> None:
        if self.state.on_open_listing:
            self.state.on_open_listing(listing_id)

    async def refresh(self) -> None:
        self.loading_indicator.visible = True
        if self.page:
            self.page.update()
        try:
            data = await self.api.get_data_quality(quality_flag=(self.flag_dd.value or "").strip() or None)
            self.error_slot.visible = False
            self.apply_quality_data(data)
        except ApiClientError as exc:
            self.error_slot.visible = True
            self.error_slot.content = build_error_state(
                "Could not load data quality", str(exc), on_retry=self._on_refresh
            )
            show_toast(self.page, str(exc), is_error=True)
        finally:
            self.loading_indicator.visible = False
            if self.page:
                self.page.update()

    async def _on_refresh(self, _e: ft.ControlEvent | None = None) -> None:
        await self.refresh()
