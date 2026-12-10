"""Collect -> Live Activity: Real-time crawler progress, pause/resume/stop, tasks, and activity log."""

from __future__ import annotations

import asyncio
from typing import Any, Callable, Optional

import flet as ft

from frontend.components.kpi_card import build_kpi_card
from frontend.components.status_badge import build_status_badge
from frontend.components.ui_kit import (
    build_data_table,
    build_empty_state,
    build_error_state,
    build_section_card,
    build_tag_chip,
    danger_button,
    mono_text,
    open_confirm_dialog,
    primary_button,
    secondary_button,
    wrap_responsive_table,
)
from frontend.services.api_client import ApiClient, ApiClientError
from frontend.state.app_state import COLLECT_NEW_SEARCH, TAB_COLLECT, AppState
from frontend.theme.tokens import (
    ACCENT_CYAN,
    ACCENT_PRIMARY,
    BG_INPUT,
    BORDER_SUBTLE,
    COLOR_ERROR,
    COLOR_INFO,
    COLOR_SUCCESS,
    COLOR_WARNING,
    RADIUS_MD,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    format_int,
    format_timestamp,
    humanize_worker_state,
    show_toast,
)


class CrawlerMonitorPage:
    """Real-time monitoring and control center for background searches and recurring schedules."""

    def __init__(
        self,
        api: ApiClient,
        state: AppState,
        on_start_new_search: Callable[[], None] | None = None,
        on_worker_update: Callable[[str], None] | None = None,
    ) -> None:
        self.api = api
        self.state = state
        self.on_start_new_search = on_start_new_search
        self.on_worker_update = on_worker_update
        self.page: ft.Page | None = None

        self._polling = False
        self._poll_task: Optional[asyncio.Task] = None
        self._all_logs: list[dict[str, Any]] = []
        self._log_level_filter: str = "ALL"
        self._current_job_id: Optional[str] = None

        self.status_holder = ft.Row(spacing=8, tight=True)
        self.pause_btn = secondary_button("Pause", icon=ft.Icons.PAUSE_ROUNDED, on_click=self._on_pause, disabled=True)
        self.resume_btn = primary_button("Resume", icon=ft.Icons.PLAY_ARROW_ROUNDED, on_click=self._on_resume, disabled=True)
        self.stop_btn = danger_button("Stop", icon=ft.Icons.STOP_ROUNDED, on_click=self._on_stop, disabled=True)
        self.sched_btn = secondary_button(
            "Auto-Repeat: Off (0)",
            icon=ft.Icons.SCHEDULE_ROUNDED,
            tooltip="Automatically run saved keywords on their schedule",
            on_click=self._on_toggle_scheduler,
        )
        self._scheduler_running = False

        self.progress_bar = ft.ProgressBar(value=0.0, color=ACCENT_CYAN, bgcolor=BORDER_SUBTLE, height=8)
        self.job_meta_text = ft.Text("No active search running.", size=12, color=TEXT_SECONDARY)
        self.kpi_row = ft.ResponsiveRow(spacing=12, run_spacing=12)

        self.tasks_table = build_data_table(
            columns=[
                ft.DataColumn(ft.Text("Site")),
                ft.DataColumn(ft.Text("Keyword")),
                ft.DataColumn(ft.Text("Status")),
                ft.DataColumn(ft.Text("Pages"), numeric=True),
                ft.DataColumn(ft.Text("Found"), numeric=True),
                ft.DataColumn(ft.Text("Saved"), numeric=True),
                ft.DataColumn(ft.Text("Duplicates"), numeric=True),
                ft.DataColumn(ft.Text("Errors"), numeric=True),
            ],
            column_spacing=14,
            row_min_height=46,
            row_max_height=58,
        )
        self.tasks_host = ft.Container()

        self.jobs_table = build_data_table(
            columns=[
                ft.DataColumn(ft.Text("Run")),
                ft.DataColumn(ft.Text("Sites")),
                ft.DataColumn(ft.Text("Status")),
                ft.DataColumn(ft.Text("Pages"), numeric=True),
                ft.DataColumn(ft.Text("Saved"), numeric=True),
                ft.DataColumn(ft.Text("Errors"), numeric=True),
                ft.DataColumn(ft.Text("Started")),
            ],
            column_spacing=14,
            row_min_height=48,
            row_max_height=60,
        )
        self.jobs_host = ft.Container()

        self.log_list = ft.Column(spacing=4, scroll=ft.ScrollMode.AUTO, height=220)
        self.error_slot = ft.Container(visible=False)
        self.root = self._build()

    def _go_new_search(self, _e: ft.ControlEvent | None = None) -> None:
        if self.on_start_new_search is not None:
            self.on_start_new_search()
        else:
            self.state.navigate_to(TAB_COLLECT, COLLECT_NEW_SEARCH)

    def _build(self) -> ft.Control:
        toolbar = build_section_card(
            padding=14,
            content=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                wrap=True,
                spacing=12,
                controls=[
                    ft.Row(
                        spacing=10,
                        tight=True,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Text("Crawler Status:", size=13, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY),
                            self.status_holder,
                        ],
                    ),
                    ft.Row(
                        spacing=8,
                        wrap=True,
                        controls=[
                            self.sched_btn,
                            self.pause_btn,
                            self.resume_btn,
                            self.stop_btn,
                            secondary_button("Refresh", icon=ft.Icons.REFRESH_ROUNDED, on_click=self._on_refresh),
                        ],
                    ),
                ],
            ),
        )

        progress_card = build_section_card(
            title="Current / Latest Search Run",
            content=ft.Column(
                spacing=10,
                controls=[
                    self.job_meta_text,
                    self.progress_bar,
                    self.kpi_row,
                ],
            ),
        )

        tasks_card = build_section_card(
            title="Search Tasks",
            subtitle="Progress per site and keyword (an error in one task never stops the others)",
            content=self.tasks_host,
        )

        log_filters = ft.Row(
            spacing=6,
            run_spacing=6,
            wrap=True,
            controls=[
                secondary_button(lvl, on_click=lambda _e, lv=lvl: self._set_log_filter(lv))
                for lvl in ("ALL", "INFO", "WARNING", "ERROR")
            ],
        )
        logs_card = build_section_card(
            title="Activity Log",
            header_right=log_filters,
            content=ft.Container(
                bgcolor=BG_INPUT,
                border=ft.Border.all(1, BORDER_SUBTLE),
                border_radius=ft.BorderRadius.all(RADIUS_MD),
                padding=ft.Padding.all(10),
                content=self.log_list,
            ),
        )

        history_card = build_section_card(
            title="Recent Runs",
            subtitle="Previous manual and scheduled searches",
            content=self.jobs_host,
        )

        self.apply_status({"is_running": False, "worker_state": "idle", "scheduler": {"is_running": False}})
        self.apply_jobs([])

        return ft.Column(
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            spacing=16,
            controls=[self.error_slot, toolbar, progress_card, tasks_card, logs_card, history_card],
        )

    def start_polling(self) -> None:
        if self._polling or self.page is None or not hasattr(self.page, "run_task"):
            return
        self._polling = True
        self._poll_task = self.page.run_task(self._poll_loop)

    def stop_polling(self) -> None:
        self._polling = False
        if self._poll_task is not None and not self._poll_task.done():
            self._poll_task.cancel()
        self._poll_task = None

    async def _poll_loop(self) -> None:
        try:
            while self._polling:
                await self.refresh(silent=True)
                await asyncio.sleep(2.5)
        except asyncio.CancelledError:
            return

    def _set_log_filter(self, level: str) -> None:
        self._log_level_filter = level
        self._render_logs()
        if self.page:
            self.page.update()

    def _render_logs(self) -> None:
        filtered = [
            log
            for log in self._all_logs
            if self._log_level_filter == "ALL" or str(log.get("level", "")).upper() == self._log_level_filter
        ]
        if not filtered:
            self.log_list.controls = [ft.Text("No activity events yet.", size=12, color=TEXT_MUTED)]
            return

        lvl_colors = {"INFO": COLOR_INFO, "WARNING": COLOR_WARNING, "ERROR": COLOR_ERROR}
        controls: list[ft.Control] = []
        for entry in filtered[:120]:
            lvl = str(entry.get("level", "INFO")).upper()
            src = entry.get("source_code") or "system"
            ts = format_timestamp(entry.get("timestamp"))
            controls.append(
                ft.Row(
                    spacing=8,
                    vertical_alignment=ft.CrossAxisAlignment.START,
                    controls=[
                        mono_text(ts, size=11, color=TEXT_MUTED),
                        build_tag_chip(lvl, lvl_colors.get(lvl, TEXT_SECONDARY), mono=True),
                        build_tag_chip(str(src), ACCENT_CYAN, mono=True),
                        ft.Text(
                            f"{entry.get('message', '')}",
                            size=12,
                            color=TEXT_PRIMARY,
                            expand=True,
                        ),
                    ],
                )
            )
        self.log_list.controls = controls

    def apply_status(self, data: dict[str, Any]) -> None:
        worker_state = str(data.get("worker_state", "idle") or "idle")
        is_running = bool(data.get("is_running", False))
        self.state.active_worker_state = worker_state
        self.status_holder.controls = [build_status_badge(worker_state)]
        if self.on_worker_update is not None:
            self.on_worker_update(worker_state)

        sched = data.get("scheduler") or {}
        self._scheduler_running = bool(sched.get("is_running", False))
        kw_count = int(sched.get("scheduled_keywords_count", 0) or 0)
        self.sched_btn.content = (
            f"Auto-Repeat: On ({kw_count})"
            if self._scheduler_running
            else f"Auto-Repeat: Off ({kw_count})"
        )

        active_jobs = data.get("active_jobs") or []
        job = active_jobs[-1] if active_jobs else data.get("latest_job")
        self._current_job_id = job.get("job_id") if isinstance(job, dict) else None

        self.pause_btn.disabled = not (is_running and worker_state == "running")
        self.resume_btn.disabled = not (is_running and worker_state == "paused")
        self.stop_btn.disabled = not is_running

        col = {"xs": 6, "sm": 4, "lg": 4, "xl": 2}
        if not job:
            self.job_meta_text.value = "Ready to collect — start a search from the New Search tab."
            self.progress_bar.value = 0.0
            self.kpi_row.controls = [
                build_kpi_card("Pages", "0", icon=ft.Icons.PAGES_OUTLINED, compact=True, col=col),
                build_kpi_card("Found", "0", icon=ft.Icons.SEARCH_ROUNDED, compact=True, col=col),
                build_kpi_card("Saved", "0", icon=ft.Icons.SAVE_ALT_ROUNDED, accent=COLOR_SUCCESS, compact=True, col=col),
                build_kpi_card("Updated", "0", icon=ft.Icons.UPDATE_ROUNDED, accent=ACCENT_CYAN, compact=True, col=col),
                build_kpi_card("Duplicates", "0", icon=ft.Icons.CONTENT_COPY_ROUNDED, accent=COLOR_WARNING, compact=True, col=col),
                build_kpi_card("Errors", "0", icon=ft.Icons.ERROR_OUTLINE_ROUNDED, accent=COLOR_ERROR, compact=True, col=col),
            ]
            self.tasks_host.content = build_empty_state(
                "No active tasks",
                "Start a search to follow progress per site and keyword here.",
                icon=ft.Icons.TRACK_CHANGES_OUTLINED,
                action=primary_button("New Search", icon=ft.Icons.SEARCH_ROUNDED, on_click=self._go_new_search),
                height=160,
            )
        else:
            pct = float(job.get("progress_percent", 0.0) or 0.0)
            self.progress_bar.value = max(0.0, min(1.0, pct / 100.0))
            active_src = job.get("active_source") or "—"
            active_kw = job.get("active_keyword") or "—"
            last_ok = format_timestamp(job.get("last_successful_request_at"), "—")
            self.job_meta_text.value = (
                f"Run: {job.get('name') or job.get('job_id')}  ·  Status: {humanize_worker_state(str(job.get('status', '')))}  ·  "
                f"Site: {active_src}  ·  Keyword: {active_kw}  ·  Last update: {last_ok}"
            )
            self.kpi_row.controls = [
                build_kpi_card("Pages", format_int(job.get("pages_processed", 0)), icon=ft.Icons.PAGES_OUTLINED, compact=True, col=col),
                build_kpi_card("Found", format_int(job.get("listings_discovered", 0)), icon=ft.Icons.SEARCH_ROUNDED, accent=ACCENT_PRIMARY, compact=True, col=col),
                build_kpi_card("Saved", format_int(job.get("listings_saved", 0)), icon=ft.Icons.SAVE_ALT_ROUNDED, accent=COLOR_SUCCESS, compact=True, col=col),
                build_kpi_card("Updated", format_int(job.get("listings_updated", 0)), icon=ft.Icons.UPDATE_ROUNDED, accent=ACCENT_CYAN, compact=True, col=col),
                build_kpi_card("Duplicates", format_int(job.get("duplicates_count", 0)), icon=ft.Icons.CONTENT_COPY_ROUNDED, accent=COLOR_WARNING, compact=True, col=col),
                build_kpi_card("Errors", format_int(job.get("error_count", 0)), icon=ft.Icons.ERROR_OUTLINE_ROUNDED, accent=COLOR_ERROR, compact=True, col=col),
            ]
            tasks = job.get("tasks") or []
            if not tasks:
                self.tasks_host.content = build_empty_state(
                    "No tasks yet",
                    "Task breakdown will appear once the search begins.",
                    height=130,
                )
            else:
                self.tasks_table.rows = [
                    ft.DataRow(
                        cells=[
                            ft.DataCell(build_tag_chip(str(t.get("source_code", "")), ACCENT_CYAN, mono=True)),
                            ft.DataCell(ft.Text(str(t.get("keyword_text") or f"Keyword #{t.get('keyword_id')}"), size=12)),
                            ft.DataCell(build_status_badge(str(t.get("status", "pending")))),
                            ft.DataCell(ft.Text(format_int(t.get("pages_processed", 0)))),
                            ft.DataCell(ft.Text(format_int(t.get("listings_discovered", 0)))),
                            ft.DataCell(ft.Text(format_int(t.get("listings_saved", 0)))),
                            ft.DataCell(ft.Text(format_int(t.get("duplicates_count", 0)))),
                            ft.DataCell(ft.Text(format_int(t.get("error_count", 0)))),
                        ]
                    )
                    for t in tasks
                ]
                self.tasks_host.content = wrap_responsive_table(self.tasks_table, min_width=700)

        self._all_logs = list(data.get("recent_logs") or [])
        self._render_logs()

    def apply_jobs(self, jobs: list[dict[str, Any]]) -> None:
        if not jobs:
            self.jobs_table.rows = []
            self.jobs_host.content = build_empty_state(
                "No searches run yet",
                "Your completed and active search runs will show up here.",
                icon=ft.Icons.HISTORY_ROUNDED,
                action=primary_button("Run Your First Search", icon=ft.Icons.SEARCH_ROUNDED, on_click=self._go_new_search),
                height=160,
            )
            return
        self.jobs_table.rows = [
            ft.DataRow(
                cells=[
                    ft.DataCell(
                        ft.Column(
                            spacing=2,
                            alignment=ft.MainAxisAlignment.CENTER,
                            controls=[
                                ft.Text(str(j.get("name") or "Keyword Search"), size=12, weight=ft.FontWeight.W_600),
                                ft.Text(str(j.get("job_id", "")), size=10.5, color=TEXT_MUTED),
                            ],
                        )
                    ),
                    ft.DataCell(ft.Text(", ".join(j.get("source_ids") or []), size=11, color=TEXT_SECONDARY)),
                    ft.DataCell(build_status_badge(str(j.get("status", "")))),
                    ft.DataCell(ft.Text(format_int(j.get("pages_processed", 0)))),
                    ft.DataCell(ft.Text(format_int(j.get("listings_saved", 0)))),
                    ft.DataCell(ft.Text(format_int(j.get("error_count", 0)))),
                    ft.DataCell(ft.Text(format_timestamp(j.get("started_at")), size=11, color=TEXT_SECONDARY)),
                ]
            )
            for j in jobs
        ]
        self.jobs_host.content = wrap_responsive_table(self.jobs_table, min_width=700)

    async def _on_pause(self, _e: ft.ControlEvent) -> None:
        try:
            await self.api.pause_crawler(self._current_job_id)
            show_toast(self.page, "Search paused.")
            await self.refresh()
        except ApiClientError as exc:
            show_toast(self.page, str(exc), is_error=True)

    async def _on_resume(self, _e: ft.ControlEvent) -> None:
        try:
            await self.api.resume_crawler(self._current_job_id)
            show_toast(self.page, "Search resumed.")
            await self.refresh()
        except ApiClientError as exc:
            show_toast(self.page, str(exc), is_error=True)

    def _on_stop(self, _e: ft.ControlEvent) -> None:
        async def _do_stop() -> None:
            try:
                await self.api.stop_crawler(self._current_job_id)
                show_toast(self.page, "Stop requested — finishing current request.")
                await self.refresh()
            except ApiClientError as exc:
                show_toast(self.page, str(exc), is_error=True)

        open_confirm_dialog(
            self.page,
            title="Stop Active Search?",
            message="Stop the running search cleanly after the current request finishes?",
            confirm_label="Stop Search",
            is_destructive=True,
            on_confirm=_do_stop,
        )

    async def _on_toggle_scheduler(self, _e: ft.ControlEvent) -> None:
        try:
            if self._scheduler_running:
                await self.api.stop_scheduler()
                show_toast(self.page, "Auto-repeat schedule paused.")
            else:
                await self.api.start_scheduler()
                show_toast(self.page, "Auto-repeat schedule started.")
            await self.refresh()
        except ApiClientError as exc:
            show_toast(self.page, str(exc), is_error=True)

    async def refresh(self, *, silent: bool = False) -> None:
        try:
            status_data = await self.api.get_crawler_status()
            jobs_list = await self.api.list_jobs(limit=20)
            self.error_slot.visible = False
            self.apply_status(status_data)
            self.apply_jobs(jobs_list)
            if self.state.on_status_change:
                self.state.on_status_change()
        except ApiClientError as exc:
            if not silent:
                self.error_slot.visible = True
                self.error_slot.content = build_error_state(
                    "Could not load live activity", str(exc), on_retry=self._on_refresh
                )
        finally:
            if self.page:
                self.page.update()

    async def _on_refresh(self, _e: ft.ControlEvent) -> None:
        await self.refresh()
