"""Screen 2: Keyword Manager — CRUD, enable/disable, recurring schedules, per-keyword stats."""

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
    danger_button,
    ghost_button,
    mono_text,
    open_confirm_dialog,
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
    BG_SURFACE,
    COLOR_SUCCESS,
    RADIUS_XL,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    format_int,
    format_timestamp,
    show_toast,
)


class KeywordManagerPage:
    """Manage user-defined keywords, matching modes, recurring schedules, and stats."""

    def __init__(self, api: ApiClient, state: AppState) -> None:
        self.api = api
        self.state = state
        self.page: ft.Page | None = None
        self._keywords: list[dict[str, Any]] = []

        self.search_field = styled_text_field(
            "Filter keywords",
            hint_text="e.g. iPhone, لپ تاپ, پراید...",
            prefix_icon=ft.Icons.SEARCH_ROUNDED,
            expand=True,
            on_submit=self._on_refresh,
        )
        self.kw_input = styled_text_field(
            "New Keyword",
            hint_text="iPhone 15 Pro Max / استخدام پایتون / دستگاه CNC",
            col={"xs": 12, "md": 5},
        )
        self.match_mode_dd = styled_dropdown(
            "Match Mode",
            value="partial",
            options=[
                ft.dropdown.Option("partial", "Partial Match"),
                ft.dropdown.Option("exact", "Exact Phrase"),
                ft.dropdown.Option("multi_token", "Multi-Token (All Words)"),
            ],
            col={"xs": 12, "sm": 6, "md": 2},
        )
        self.cities_input = styled_text_field(
            "Cities (optional)",
            value="tehran",
            hint_text="tehran, mashhad or all",
            col={"xs": 12, "sm": 6, "md": 2},
        )
        self.interval_input = styled_text_field(
            "Auto Interval (min)",
            value="",
            hint_text="e.g. 60 (blank=manual)",
            col={"xs": 12, "sm": 6, "md": 2},
        )
        self.add_btn = primary_button("Add Keyword", icon=ft.Icons.ADD_ROUNDED, on_click=self._on_add_keyword)
        self.loading_indicator = build_loading_indicator("Loading keywords...", visible=False)
        self.error_slot = ft.Container(visible=False)

        self.table = build_data_table(
            columns=[
                ft.DataColumn(ft.Text("Keyword")),
                ft.DataColumn(ft.Text("Normalized")),
                ft.DataColumn(ft.Text("Mode")),
                ft.DataColumn(ft.Text("Enabled")),
                ft.DataColumn(ft.Text("Schedule")),
                ft.DataColumn(ft.Text("Ads"), numeric=True),
                ft.DataColumn(ft.Text("Last Status")),
                ft.DataColumn(ft.Text("Last Success")),
                ft.DataColumn(ft.Text("Actions")),
            ],
            column_spacing=14,
        )
        self.table_host = ft.Container()
        self.root = self._build()

    def _build(self) -> ft.Control:
        header = build_page_header(
            title="Keyword Manager",
            subtitle="Add, edit, toggle, and schedule universal search keywords across any category",
            actions=[
                self.loading_indicator,
                secondary_button("Refresh", icon=ft.Icons.REFRESH_ROUNDED, on_click=self._on_refresh),
            ],
        )

        add_card = build_section_card(
            title="Add New Keyword",
            subtitle="Enter any product, job, vehicle, real-estate, or service keyword — no category selection required",
            content=ft.Column(
                spacing=12,
                controls=[
                    ft.ResponsiveRow(
                        spacing=12,
                        run_spacing=12,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            self.kw_input,
                            self.match_mode_dd,
                            self.cities_input,
                            self.interval_input,
                            ft.Container(col={"xs": 12, "md": 1}, content=self.add_btn),
                        ],
                    )
                ],
            ),
        )

        list_card = build_section_card(
            title="Configured Keywords",
            header_right=ft.Row(
                spacing=8,
                controls=[
                    ft.Container(width=260, content=self.search_field),
                    secondary_button("Search", on_click=self._on_refresh),
                ],
            ),
            content=self.table_host,
        )
        self.apply_keywords([])

        return ft.Column(
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            spacing=18,
            controls=[header, self.error_slot, add_card, list_card],
        )

    def build_create_payload(self) -> dict[str, Any]:
        kw = (self.kw_input.value or "").strip()
        cities = [c.strip() for c in (self.cities_input.value or "").split(",") if c.strip()]
        interval_raw = (self.interval_input.value or "").strip()
        sched_enabled = bool(interval_raw)
        interval_val = int(interval_raw) if interval_raw.isdigit() else None
        return {
            "original_keyword": kw,
            "match_mode": self.match_mode_dd.value or "partial",
            "is_enabled": True,
            "schedule_enabled": sched_enabled and interval_val is not None,
            "schedule_interval_minutes": interval_val,
            "cities": cities,
            "max_pages": 5,
        }

    def validate_create_form(self) -> bool:
        self.kw_input.error = None
        self.interval_input.error = None
        ok = True
        if not (self.kw_input.value or "").strip():
            self.kw_input.error = "Keyword is required"
            ok = False
        interval_raw = (self.interval_input.value or "").strip()
        if interval_raw:
            if not interval_raw.isdigit() or int(interval_raw) < 10:
                self.interval_input.error = "Min 10 min"
                ok = False
        return ok

    def apply_keywords(self, items: list[dict[str, Any]]) -> None:
        self._keywords = items
        if not items:
            self.table.rows = []
            self.table_host.content = build_empty_state(
                title="No keywords configured",
                description="Add a keyword above (e.g. 'iPhone 15 Pro Max' or 'پراید ۱۳۱') to begin.",
                icon=ft.Icons.KEY_OUTLINED,
                height=180,
            )
            return

        rows: list[ft.DataRow] = []
        for kw in items:
            kid = int(kw["id"])
            sched_txt = (
                f"Every {kw['schedule_interval_minutes']}m"
                if kw.get("schedule_enabled") and kw.get("schedule_interval_minutes")
                else "Manual"
            )
            enabled_sw = ft.Switch(
                value=bool(kw.get("is_enabled", True)),
                active_color=COLOR_SUCCESS,
                on_change=lambda e, kw_id=kid: self._trigger_toggle_enabled(kw_id, bool(e.control.value)),
            )
            rows.append(
                ft.DataRow(
                    cells=[
                        ft.DataCell(ft.Text(str(kw.get("original_keyword", "")), weight=ft.FontWeight.W_600)),
                        ft.DataCell(mono_text(str(kw.get("normalized_keyword", "")), size=11, color=TEXT_SECONDARY)),
                        ft.DataCell(build_tag_chip(str(kw.get("match_mode", "partial")), ACCENT_PRIMARY_LIGHT, mono=True)),
                        ft.DataCell(enabled_sw),
                        ft.DataCell(build_tag_chip(sched_txt, ACCENT_CYAN if kw.get("schedule_enabled") else TEXT_MUTED)),
                        ft.DataCell(ft.Text(format_int(kw.get("linked_listings_count", kw.get("saved_count", 0))))),
                        ft.DataCell(build_status_badge(str(kw.get("last_status") or "idle"))),
                        ft.DataCell(ft.Text(format_timestamp(kw.get("last_success_at"), "Never"), size=11, color=TEXT_SECONDARY)),
                        ft.DataCell(
                            ft.Row(
                                spacing=4,
                                tight=True,
                                controls=[
                                    ghost_button("Run", icon=ft.Icons.PLAY_ARROW_ROUNDED, on_click=lambda _e, kw_id=kid: self._trigger_run_now(kw_id)),
                                    ghost_button("Edit", icon=ft.Icons.EDIT_OUTLINED, on_click=lambda _e, item=kw: self._open_edit_dialog(item)),
                                    ghost_button("Delete", icon=ft.Icons.DELETE_OUTLINE_ROUNDED, color="#F87171", on_click=lambda _e, item=kw: self._confirm_delete(item)),
                                ],
                            )
                        ),
                    ]
                )
            )
        self.table.rows = rows
        self.table_host.content = ft.Row(scroll=ft.ScrollMode.AUTO, controls=[self.table])

    def _trigger_toggle_enabled(self, keyword_id: int, enabled: bool) -> None:
        if self.page is None:
            return
        async def _do() -> None:
            try:
                await self.api.update_keyword(keyword_id, {"is_enabled": enabled})
                show_toast(self.page, f"Keyword {'enabled' if enabled else 'disabled'}.")
                await self.refresh()
            except ApiClientError as exc:
                show_toast(self.page, str(exc), is_error=True)
        self.page.run_task(_do)

    def _trigger_run_now(self, keyword_id: int) -> None:
        if self.page is None:
            return
        async def _do() -> None:
            try:
                res = await self.api.start_crawler(
                    {"keyword_ids": [keyword_id], "all_enabled_sources": True}
                )
                self.state.selected_job_id = res.get("job_id")
                show_toast(self.page, f"Started collection job {res.get('job_id')}")
                if self.state.on_navigate:
                    self.state.on_navigate(4)
            except ApiClientError as exc:
                show_toast(self.page, str(exc), is_error=True)
        self.page.run_task(_do)

    def _open_edit_dialog(self, item: dict[str, Any]) -> None:
        if self.page is None:
            return
        kw_field = styled_text_field("Keyword", value=str(item.get("original_keyword", "")))
        mode_dd = styled_dropdown(
            "Match Mode",
            value=str(item.get("match_mode", "partial")),
            options=[
                ft.dropdown.Option("partial", "Partial Match"),
                ft.dropdown.Option("exact", "Exact Phrase"),
                ft.dropdown.Option("multi_token", "Multi-Token"),
            ],
        )
        sched_sw = ft.Switch(label="Enable Recurring Collection", value=bool(item.get("schedule_enabled", False)))
        interval_field = styled_text_field(
            "Interval (minutes, >=10)",
            value=str(item.get("schedule_interval_minutes") or 60),
        )
        cities_field = styled_text_field(
            "Cities (comma-separated)",
            value=", ".join(item.get("cities") or []),
        )

        def _save(_e: ft.ControlEvent) -> None:
            interval_txt = (interval_field.value or "").strip()
            interval_val = int(interval_txt) if interval_txt.isdigit() else 60
            payload = {
                "original_keyword": (kw_field.value or "").strip(),
                "match_mode": mode_dd.value or "partial",
                "schedule_enabled": bool(sched_sw.value),
                "schedule_interval_minutes": interval_val if sched_sw.value else None,
                "cities": [c.strip() for c in (cities_field.value or "").split(",") if c.strip()],
            }
            self.page.pop_dialog()  # type: ignore[union-attr]

            async def _do() -> None:
                try:
                    await self.api.update_keyword(int(item["id"]), payload)
                    show_toast(self.page, "Keyword updated.")
                    await self.refresh()
                except ApiClientError as exc:
                    show_toast(self.page, str(exc), is_error=True)

            self.page.run_task(_do)  # type: ignore[union-attr]

        dlg = ft.AlertDialog(
            modal=True,
            bgcolor=BG_SURFACE,
            shape=ft.RoundedRectangleBorder(radius=RADIUS_XL),
            title=ft.Text(f"Edit Keyword #{item['id']}", size=16, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
            content=ft.Container(
                width=460,
                content=ft.Column(
                    tight=True,
                    spacing=12,
                    controls=[kw_field, mode_dd, cities_field, sched_sw, interval_field],
                ),
            ),
            actions=[
                secondary_button("Cancel", on_click=lambda _e: self.page.pop_dialog()),  # type: ignore[union-attr]
                primary_button("Save Changes", on_click=_save),
            ],
        )
        self.page.show_dialog(dlg)

    def _confirm_delete(self, item: dict[str, Any]) -> None:
        async def _delete() -> None:
            try:
                await self.api.delete_keyword(int(item["id"]))
                show_toast(self.page, f"Deleted keyword '{item.get('original_keyword')}'.")
                await self.refresh()
            except ApiClientError as exc:
                show_toast(self.page, str(exc), is_error=True)

        open_confirm_dialog(
            self.page,
            title="Delete Keyword",
            message=f"Delete keyword '{item.get('original_keyword')}'? Existing collected listings will be preserved.",
            confirm_label="Delete",
            is_destructive=True,
            on_confirm=_delete,
        )

    async def _on_add_keyword(self, _e: ft.ControlEvent) -> None:
        if not self.validate_create_form():
            if self.page:
                self.page.update()
            return
        try:
            await self.api.create_keyword(self.build_create_payload())
            self.kw_input.value = ""
            self.interval_input.value = ""
            show_toast(self.page, "Keyword created.")
            await self.refresh()
        except ApiClientError as exc:
            show_toast(self.page, str(exc), is_error=True)

    async def refresh(self) -> None:
        self.loading_indicator.visible = True
        if self.page:
            self.page.update()
        try:
            items = await self.api.list_keywords(search=(self.search_field.value or "").strip() or None)
            self.error_slot.visible = False
            self.apply_keywords(items)
        except ApiClientError as exc:
            self.error_slot.visible = True
            self.error_slot.content = build_error_state("Failed to load keywords", str(exc), on_retry=self._on_refresh)
        finally:
            self.loading_indicator.visible = False
            if self.page:
                self.page.update()

    async def _on_refresh(self, _e: ft.ControlEvent) -> None:
        await self.refresh()
