"""Listings -> Recent Changes: Global stream of price drops, edits, and availability updates."""

from __future__ import annotations

from typing import Any, Callable

import flet as ft

from frontend.components.status_badge import build_status_badge
from frontend.components.ui_kit import (
    build_data_table,
    build_empty_state,
    build_error_state,
    build_loading_indicator,
    build_section_card,
    build_tag_chip,
    ghost_button,
    mono_text,
    primary_button,
    secondary_button,
    wrap_responsive_table,
)
from frontend.services.api_client import ApiClient, ApiClientError
from frontend.state.app_state import COLLECT_NEW_SEARCH, TAB_COLLECT, AppState
from frontend.theme.tokens import (
    ACCENT_CYAN,
    COLOR_WARNING,
    TEXT_MUTED,
    TEXT_SECONDARY,
    format_price,
    format_timestamp,
    show_toast,
)

_CHANGE_FIELD_LABELS: dict[str, str] = {
    "price_amount": "Price",
    "price_raw": "Price Text",
    "title": "Title",
    "description": "Description",
    "status": "Status",
    "attributes": "Specs",
}


class HistoricalChangesPage:
    """Recent meaningful listing updates feed; clicking any row opens the ad on its Price & Edit History tab."""

    def __init__(
        self,
        api: ApiClient,
        state: AppState,
        on_open_listing_history: Callable[[int], None] | None = None,
    ) -> None:
        self.api = api
        self.state = state
        self.on_open_listing_history = on_open_listing_history
        self.page: ft.Page | None = None

        self.recent_table = build_data_table(
            columns=[
                ft.DataColumn(ft.Text("Ad")),
                ft.DataColumn(ft.Text("Version")),
                ft.DataColumn(ft.Text("What Changed")),
                ft.DataColumn(ft.Text("Latest Price")),
                ft.DataColumn(ft.Text("Status")),
                ft.DataColumn(ft.Text("Detected")),
                ft.DataColumn(ft.Text("")),
            ],
            column_spacing=14,
            row_min_height=52,
            row_max_height=70,
        )
        self.recent_host = ft.Container()
        self.loading_indicator = build_loading_indicator("Loading changes...", visible=False)
        self.error_slot = ft.Container(visible=False)
        self.root = self._build()

    def _build(self) -> ft.Control:
        recent_card = build_section_card(
            title="Recent Price & Edit Changes",
            subtitle="Ads where price, title, description, specs, or availability changed on a re-crawl",
            header_right=ft.Row(
                spacing=8,
                controls=[
                    self.loading_indicator,
                    secondary_button("Refresh", icon=ft.Icons.REFRESH_ROUNDED, on_click=self._on_refresh),
                ],
            ),
            content=self.recent_host,
        )
        self.apply_recent_changes([])

        return ft.Column(
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            spacing=16,
            controls=[self.error_slot, recent_card],
        )

    def _open_history_item(self, listing_id: int) -> None:
        self.state.selected_listing_id = listing_id
        if self.on_open_listing_history is not None:
            self.on_open_listing_history(listing_id)
        elif self.state.on_open_history is not None:
            self.state.on_open_history(listing_id)

    def apply_recent_changes(self, changes: list[dict[str, Any]]) -> None:
        if not changes:
            self.recent_table.rows = []
            self.recent_host.content = build_empty_state(
                title="No price drops or edits detected yet",
                description="When you re-run a search and an ad changes price or details, the update appears here.",
                icon=ft.Icons.HISTORY_ROUNDED,
                action=primary_button(
                    "Run a Search",
                    icon=ft.Icons.SEARCH_ROUNDED,
                    on_click=lambda _e: self.state.navigate_to(TAB_COLLECT, COLLECT_NEW_SEARCH),
                ),
                height=200,
            )
            return

        rows: list[ft.DataRow] = []
        for ch in changes:
            lid = int(ch["listing_id"])
            title = str(ch.get("title") or ch.get("external_id") or f"#{lid}")
            src = str(ch.get("source_code", ""))
            fields_chips = [
                build_tag_chip(_CHANGE_FIELD_LABELS.get(str(f), str(f)), COLOR_WARNING)
                for f in (ch.get("changed_fields") or [])[:3]
            ]
            rows.append(
                ft.DataRow(
                    cells=[
                        ft.DataCell(
                            ft.Column(
                                spacing=3,
                                alignment=ft.MainAxisAlignment.CENTER,
                                controls=[
                                    ft.Text(
                                        title[:40] + ("…" if len(title) > 40 else ""),
                                        size=12.5,
                                        weight=ft.FontWeight.W_600,
                                        tooltip=title,
                                    ),
                                    build_tag_chip(src, ACCENT_CYAN, mono=True),
                                ],
                            ),
                            on_tap=lambda _e, target=lid: self._open_history_item(target),
                        ),
                        ft.DataCell(mono_text(f"v{ch.get('snapshot_version', 1)}", size=12)),
                        ft.DataCell(ft.Row(spacing=4, tight=True, controls=fields_chips or [ft.Text("Updated", size=11, color=TEXT_MUTED)])),
                        ft.DataCell(ft.Text(format_price(ch.get("price_amount")), size=12, weight=ft.FontWeight.W_600)),
                        ft.DataCell(build_status_badge(str(ch.get("status", "active")))),
                        ft.DataCell(ft.Text(format_timestamp(ch.get("observed_at")), size=11, color=TEXT_SECONDARY)),
                        ft.DataCell(
                            ghost_button(
                                "View History",
                                icon=ft.Icons.TIMELINE_ROUNDED,
                                on_click=lambda _e, target=lid: self._open_history_item(target),
                            )
                        ),
                    ]
                )
            )
        self.recent_table.rows = rows
        self.recent_host.content = wrap_responsive_table(self.recent_table, min_width=720)

    async def refresh(self) -> None:
        self.loading_indicator.visible = True
        if self.page:
            self.page.update()
        try:
            recent = await self.api.list_recent_changes(limit=50)
            self.apply_recent_changes(recent)
            self.error_slot.visible = False
        except ApiClientError as exc:
            self.error_slot.visible = True
            self.error_slot.content = build_error_state(
                "Could not load recent changes", str(exc), on_retry=self._on_refresh
            )
            show_toast(self.page, str(exc), is_error=True)
        finally:
            self.loading_indicator.visible = False
            if self.page:
                self.page.update()

    async def _on_refresh(self, _e: ft.ControlEvent) -> None:
        await self.refresh()
