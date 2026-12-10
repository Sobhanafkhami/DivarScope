"""Screen 8: Historical Changes — Recent change stream and per-listing snapshot diff timeline."""

from __future__ import annotations

import json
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
    mono_text,
    secondary_button,
    styled_text_field,
)
from frontend.services.api_client import ApiClient, ApiClientError
from frontend.state.app_state import AppState
from frontend.theme.tokens import (
    ACCENT_CYAN,
    ACCENT_PRIMARY_LIGHT,
    BG_ELEVATED,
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


class HistoricalChangesPage:
    """Inspect append-only historical listing snapshots, price deltas, and attribute/status diffs."""

    def __init__(self, api: ApiClient, state: AppState) -> None:
        self.api = api
        self.state = state
        self.page: ft.Page | None = None

        self.listing_id_field = styled_text_field(
            "Inspect Listing ID", hint_text="Numeric ID", width=160, on_submit=self._on_inspect_id
        )
        self.recent_table = build_data_table(
            columns=[
                ft.DataColumn(ft.Text("Listing")),
                ft.DataColumn(ft.Text("Source")),
                ft.DataColumn(ft.Text("Ver")),
                ft.DataColumn(ft.Text("Changed Fields")),
                ft.DataColumn(ft.Text("Price")),
                ft.DataColumn(ft.Text("Status")),
                ft.DataColumn(ft.Text("Observed At")),
                ft.DataColumn(ft.Text("Action")),
            ],
            column_spacing=14,
        )
        self.recent_host = ft.Container()
        self.timeline_col = ft.Column(spacing=10)
        self.timeline_title = ft.Text("Select a listing to inspect its full version timeline.", size=12, color=TEXT_SECONDARY)
        self.loading_indicator = build_loading_indicator("Loading history...", visible=False)
        self.error_slot = ft.Container(visible=False)
        self.root = self._build()

    def _build(self) -> ft.Control:
        header = build_page_header(
            title="Historical Changes",
            subtitle="Append-only change tracking for price updates, title/description edits, attributes, and availability",
            actions=[
                self.loading_indicator,
                self.listing_id_field,
                secondary_button("Inspect Timeline", icon=ft.Icons.TIMELINE_ROUNDED, on_click=self._on_inspect_id),
                secondary_button("Refresh", icon=ft.Icons.REFRESH_ROUNDED, on_click=self._on_refresh),
            ],
        )

        timeline_card = build_section_card(
            title="Listing Snapshot Timeline",
            content=ft.Column(spacing=10, controls=[self.timeline_title, self.timeline_col]),
        )
        recent_card = build_section_card(
            title="Recent Meaningful Changes Across All Sources",
            subtitle="Snapshots recorded only when meaningful field changes occur",
            content=self.recent_host,
        )

        self.apply_recent_changes([])
        self.apply_timeline(None, [])

        return ft.Column(
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            spacing=18,
            controls=[header, self.error_slot, timeline_card, recent_card],
        )

    def apply_recent_changes(self, changes: list[dict[str, Any]]) -> None:
        if not changes:
            self.recent_table.rows = []
            self.recent_host.content = build_empty_state(
                title="No historical changes yet",
                description="Re-crawl previously seen advertisements to track price drops, edits, or status transitions.",
                icon=ft.Icons.HISTORY_ROUNDED,
                height=160,
            )
            return

        rows: list[ft.DataRow] = []
        for ch in changes:
            lid = int(ch["listing_id"])
            title = str(ch.get("title") or ch.get("external_id") or f"#{lid}")
            fields_chips = [build_tag_chip(str(f), COLOR_WARNING, mono=True) for f in (ch.get("changed_fields") or [])[:3]]
            rows.append(
                ft.DataRow(
                    cells=[
                        ft.DataCell(ft.Text(title[:36] + ("…" if len(title) > 36 else ""), size=12, tooltip=title)),
                        ft.DataCell(build_tag_chip(str(ch.get("source_code", "")), ACCENT_CYAN, mono=True)),
                        ft.DataCell(mono_text(f"v{ch.get('snapshot_version', 1)}", size=12)),
                        ft.DataCell(ft.Row(spacing=4, tight=True, controls=fields_chips)),
                        ft.DataCell(ft.Text(format_price(ch.get("price_amount")), size=12)),
                        ft.DataCell(build_status_badge(str(ch.get("status", "active")))),
                        ft.DataCell(ft.Text(format_timestamp(ch.get("observed_at")), size=11, color=TEXT_SECONDARY)),
                        ft.DataCell(
                            ghost_button("Timeline", icon=ft.Icons.TIMELINE_ROUNDED, on_click=lambda _e, target=lid: self._load_timeline_click(target))
                        ),
                    ]
                )
            )
        self.recent_table.rows = rows
        self.recent_host.content = ft.Row(scroll=ft.ScrollMode.AUTO, controls=[self.recent_table])

    def apply_timeline(self, listing_id: int | None, snapshots: list[dict[str, Any]]) -> None:
        if not listing_id or not snapshots:
            self.timeline_title.value = (
                f"No snapshots found for Listing #{listing_id}." if listing_id else "Select a listing from below or enter a Listing ID."
            )
            self.timeline_col.controls = []
            return

        self.timeline_title.value = f"Listing #{listing_id} — {len(snapshots)} immutable snapshot(s) recorded"
        cards: list[ft.Control] = []
        for snap in snapshots:
            ver = snap.get("snapshot_version", 1)
            changed = snap.get("changed_fields") or []
            summary = snap.get("change_summary") or {}
            diff_lines: list[ft.Control] = []
            if ver == 1:
                diff_lines.append(ft.Text("Initial observation recorded.", size=12, color=TEXT_SECONDARY))
            else:
                for field_name, delta_obj in summary.items():
                    if isinstance(delta_obj, dict) and "old" in delta_obj and "new" in delta_obj:
                        delta_extra = ""
                        if "delta" in delta_obj:
                            d = delta_obj["delta"]
                            sign = "+" if d > 0 else ""
                            delta_extra = f"  ({sign}{d:,})"
                        diff_lines.append(
                            mono_text(
                                f"• {field_name}: {delta_obj['old']}  →  {delta_obj['new']}{delta_extra}",
                                size=11,
                                color=COLOR_SUCCESS if field_name == "price_amount" and delta_obj.get("delta", 0) < 0 else COLOR_WARNING,
                            )
                        )
                    else:
                        diff_lines.append(
                            mono_text(f"• {field_name}: {json.dumps(delta_obj, ensure_ascii=False)}", size=11, color=ACCENT_PRIMARY_LIGHT)
                        )

            cards.append(
                ft.Container(
                    bgcolor=BG_ELEVATED,
                    border=ft.Border.all(1, BORDER_SUBTLE),
                    border_radius=ft.BorderRadius.all(RADIUS_MD),
                    padding=ft.Padding.all(12),
                    content=ft.Column(
                        spacing=6,
                        controls=[
                            ft.Row(
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                controls=[
                                    ft.Row(
                                        spacing=8,
                                        controls=[
                                            build_tag_chip(f"Snapshot v{ver}", ACCENT_CYAN, mono=True),
                                            build_status_badge(str(snap.get("status", "active"))),
                                            ft.Text(format_price(snap.get("price_amount"), snap.get("price_currency"), snap.get("price_raw")), size=13, weight=ft.FontWeight.W_600),
                                        ],
                                    ),
                                    ft.Text(format_timestamp(snap.get("observed_at")), size=11, color=TEXT_MUTED),
                                ],
                            ),
                            ft.Text(str(snap.get("title") or ""), size=12, color=TEXT_PRIMARY),
                            *diff_lines,
                        ],
                    ),
                )
            )
        self.timeline_col.controls = cards

    def _load_timeline_click(self, listing_id: int) -> None:
        self.state.selected_listing_id = listing_id
        self.listing_id_field.value = str(listing_id)
        if self.page:
            self.page.run_task(self.refresh)

    async def _on_inspect_id(self, _e: ft.ControlEvent) -> None:
        raw = (self.listing_id_field.value or "").strip()
        if not raw.isdigit():
            self.listing_id_field.error = "Numeric ID required"
            if self.page:
                self.page.update()
            return
        self.listing_id_field.error = None
        self.state.selected_listing_id = int(raw)
        await self.refresh()

    async def refresh(self) -> None:
        self.loading_indicator.visible = True
        if self.page:
            self.page.update()
        try:
            recent = await self.api.list_recent_changes(limit=50)
            self.apply_recent_changes(recent)
            if self.state.selected_listing_id is not None:
                self.listing_id_field.value = str(self.state.selected_listing_id)
                snaps = await self.api.get_listing_history(self.state.selected_listing_id)
                self.apply_timeline(self.state.selected_listing_id, snaps)
            self.error_slot.visible = False
        except ApiClientError as exc:
            self.error_slot.visible = True
            self.error_slot.content = build_error_state("Failed to load historical changes", str(exc), on_retry=self._on_refresh)
            show_toast(self.page, str(exc), is_error=True)
        finally:
            self.loading_indicator.visible = False
            if self.page:
                self.page.update()

    async def _on_refresh(self, _e: ft.ControlEvent) -> None:
        await self.refresh()
