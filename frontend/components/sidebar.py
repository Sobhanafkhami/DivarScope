"""Collapsible 13-screen desktop navigation sidebar with live API health & Divar account indicator."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import flet as ft

from frontend.theme.tokens import (
    ACCENT_CYAN,
    ACCENT_PRIMARY,
    ACCENT_PRIMARY_LIGHT,
    BG_HOVER,
    BG_INPUT,
    BG_SIDEBAR,
    BORDER_SUBTLE,
    COLOR_ERROR,
    COLOR_SUCCESS,
    COLOR_WARNING,
    FONT_MONO,
    RADIUS_MD,
    RADIUS_PILL,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
)


@dataclass(frozen=True)
class NavItemSpec:
    index: int
    group: str
    label: str
    icon: ft.IconData
    selected_icon: ft.IconData


NAV_ITEMS: tuple[NavItemSpec, ...] = (
    NavItemSpec(0, "OVERVIEW", "Dashboard", ft.Icons.DASHBOARD_OUTLINED, ft.Icons.DASHBOARD_ROUNDED),
    NavItemSpec(1, "OVERVIEW", "Statistics & Analytics", ft.Icons.INSIGHTS_OUTLINED, ft.Icons.INSIGHTS_ROUNDED),
    NavItemSpec(2, "COLLECTION", "Keyword Manager", ft.Icons.KEY_OUTLINED, ft.Icons.KEY_ROUNDED),
    NavItemSpec(3, "COLLECTION", "Create Collection Job", ft.Icons.ADD_TASK_OUTLINED, ft.Icons.ADD_TASK_ROUNDED),
    NavItemSpec(4, "COLLECTION", "Crawler Monitor", ft.Icons.MONITOR_HEART_OUTLINED, ft.Icons.MONITOR_HEART_ROUNDED),
    NavItemSpec(5, "COLLECTION", "Source Management", ft.Icons.HUB_OUTLINED, ft.Icons.HUB_ROUNDED),
    NavItemSpec(6, "EXPLORE & DATA", "Listings Explorer", ft.Icons.TABLE_CHART_OUTLINED, ft.Icons.TABLE_CHART_ROUNDED),
    NavItemSpec(7, "EXPLORE & DATA", "Listing Details", ft.Icons.ARTICLE_OUTLINED, ft.Icons.ARTICLE_ROUNDED),
    NavItemSpec(8, "EXPLORE & DATA", "Historical Changes", ft.Icons.HISTORY_OUTLINED, ft.Icons.HISTORY_ROUNDED),
    NavItemSpec(9, "EXPLORE & DATA", "Data Quality", ft.Icons.FACT_CHECK_OUTLINED, ft.Icons.FACT_CHECK_ROUNDED),
    NavItemSpec(10, "EXPLORE & DATA", "Export Center", ft.Icons.DOWNLOAD_OUTLINED, ft.Icons.DOWNLOAD_ROUNDED),
    NavItemSpec(11, "ACCOUNT", "Divar Account", ft.Icons.ACCOUNT_CIRCLE_OUTLINED, ft.Icons.ACCOUNT_CIRCLE_ROUNDED),
    NavItemSpec(12, "SYSTEM", "Settings", ft.Icons.SETTINGS_OUTLINED, ft.Icons.SETTINGS_ROUNDED),
)


class NavigationSidebar:
    """Collapsible desktop navigation rail grouping all 13 screens."""

    EXPANDED_WIDTH = 244
    COLLAPSED_WIDTH = 72

    def __init__(
        self,
        on_select: Callable[[int], None],
        on_retry_health: Callable[[], None] | None = None,
        on_toggle_collapse: Callable[[bool], None] | None = None,
        backend_host: str = "127.0.0.1:8000",
    ) -> None:
        self.on_select = on_select
        self.on_retry_health = on_retry_health
        self.on_toggle_collapse = on_toggle_collapse
        self.backend_host = backend_host.replace("http://", "").replace("https://", "")

        self.active_index: int = 0
        self.collapsed: bool = False
        self.backend_online: bool | None = None
        self.worker_state: str = "idle"
        self.divar_authenticated: bool = False

        self._nav_host = ft.Column(spacing=3, expand=True, scroll=ft.ScrollMode.AUTO)
        self._header_host = ft.Container()
        self._footer_host = ft.Container()

        self.root = ft.Container(
            width=self.EXPANDED_WIDTH,
            bgcolor=BG_SIDEBAR,
            border=ft.Border.only(right=ft.BorderSide(1, BORDER_SUBTLE)),
            padding=ft.Padding.symmetric(horizontal=12, vertical=14),
            animate=ft.Animation(180, ft.AnimationCurve.EASE_OUT),
            content=ft.Column(
                expand=True,
                spacing=12,
                controls=[
                    self._header_host,
                    ft.Divider(height=1, color=BORDER_SUBTLE),
                    self._nav_host,
                    self._footer_host,
                ],
            ),
        )
        self._rebuild()

    def set_active(self, idx: int) -> None:
        self.active_index = idx
        self._rebuild_nav_items()

    def set_collapsed(self, collapsed: bool) -> None:
        if self.collapsed == collapsed:
            return
        self.collapsed = collapsed
        self.root.width = self.COLLAPSED_WIDTH if collapsed else self.EXPANDED_WIDTH
        self.root.padding = ft.Padding.symmetric(horizontal=10 if collapsed else 12, vertical=14)
        self._rebuild()

    def set_backend_status(self, online: bool | None) -> None:
        self.backend_online = online
        self._rebuild_footer()

    def set_worker_state(self, worker_state: str) -> None:
        self.worker_state = (worker_state or "idle").lower()
        self._rebuild_nav_items()
        self._rebuild_footer()

    def set_divar_authenticated(self, authenticated: bool) -> None:
        if self.divar_authenticated == bool(authenticated):
            return
        self.divar_authenticated = bool(authenticated)
        self._rebuild_nav_items()

    def set_backend_host(self, backend_url: str) -> None:
        self.backend_host = (backend_url or "").replace("http://", "").replace("https://", "").rstrip("/")
        self._rebuild_footer()

    def _handle_collapse_click(self, _e: ft.ControlEvent) -> None:
        new_val = not self.collapsed
        self.set_collapsed(new_val)
        if self.on_toggle_collapse is not None:
            self.on_toggle_collapse(new_val)

    def _rebuild(self) -> None:
        self._rebuild_header()
        self._rebuild_nav_items()
        self._rebuild_footer()

    def _rebuild_header(self) -> None:
        logo = ft.Container(
            width=34,
            height=34,
            border_radius=ft.BorderRadius.all(RADIUS_MD),
            bgcolor=ACCENT_PRIMARY,
            alignment=ft.Alignment.CENTER,
            content=ft.Icon(ft.Icons.TRAVEL_EXPLORE_ROUNDED, size=19, color=TEXT_PRIMARY),
        )
        toggle_btn = ft.IconButton(
            icon=ft.Icons.MENU_ROUNDED if self.collapsed else ft.Icons.MENU_OPEN_ROUNDED,
            icon_size=18,
            icon_color=TEXT_SECONDARY,
            tooltip="Expand sidebar" if self.collapsed else "Collapse sidebar",
            on_click=self._handle_collapse_click,
            style=ft.ButtonStyle(
                padding=ft.Padding.all(6),
                shape=ft.RoundedRectangleBorder(radius=RADIUS_MD),
                overlay_color=BG_HOVER,
            ),
        )
        if self.collapsed:
            self._header_host.content = ft.Column(
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=6,
                controls=[logo, toggle_btn],
            )
        else:
            self._header_host.content = ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Row(
                        spacing=10,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            logo,
                            ft.Column(
                                spacing=1,
                                controls=[
                                    ft.Text("DivarScope", size=15, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                                    ft.Text("Universal Crawler", size=11, color=TEXT_MUTED),
                                ],
                            ),
                        ],
                    ),
                    toggle_btn,
                ],
            )

    def _build_nav_tile(self, spec: NavItemSpec) -> ft.Container:
        selected = spec.index == self.active_index
        is_live_active = spec.index == 4 and self.worker_state in {"running", "paused"}
        is_account_connected = spec.index == 11 and self.divar_authenticated
        icon_color = ACCENT_PRIMARY_LIGHT if selected else TEXT_SECONDARY
        icon_name = spec.selected_icon if selected else spec.icon

        if is_live_active:
            live_dot: ft.Control | None = ft.Container(
                width=7,
                height=7,
                border_radius=ft.BorderRadius.all(RADIUS_PILL),
                bgcolor=ACCENT_CYAN if self.worker_state == "running" else COLOR_WARNING,
            )
        elif is_account_connected:
            live_dot = ft.Container(
                width=7,
                height=7,
                border_radius=ft.BorderRadius.all(RADIUS_PILL),
                bgcolor=COLOR_SUCCESS,
                tooltip="Divar account connected",
            )
        else:
            live_dot = None

        if self.collapsed:
            tile_content: ft.Control = ft.Stack(
                alignment=ft.Alignment.CENTER,
                controls=[
                    ft.Icon(icon_name, size=19, color=icon_color),
                    *([ft.Container(right=4, top=4, content=live_dot)] if live_dot else []),
                ],
            )
        else:
            row_controls: list[ft.Control] = [
                ft.Container(
                    width=3,
                    height=16,
                    border_radius=ft.BorderRadius.all(RADIUS_PILL),
                    bgcolor=ACCENT_PRIMARY if selected else "transparent",
                ),
                ft.Icon(icon_name, size=17, color=icon_color),
                ft.Text(
                    spec.label,
                    size=12.5,
                    weight=ft.FontWeight.W_600 if selected else ft.FontWeight.W_500,
                    color=TEXT_PRIMARY if selected else TEXT_SECONDARY,
                    expand=True,
                    max_lines=1,
                    overflow=ft.TextOverflow.ELLIPSIS,
                ),
            ]
            if live_dot:
                row_controls.append(live_dot)
            tile_content = ft.Row(
                spacing=9,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=row_controls,
            )

        tile = ft.Container(
            content=tile_content,
            bgcolor=ft.Colors.with_opacity(0.14, ACCENT_PRIMARY) if selected else "transparent",
            border=ft.Border.all(
                1, ft.Colors.with_opacity(0.32, ACCENT_PRIMARY) if selected else "transparent"
            ),
            border_radius=ft.BorderRadius.all(RADIUS_MD),
            padding=ft.Padding.symmetric(horizontal=10 if self.collapsed else 8, vertical=8),
            height=38,
            alignment=ft.Alignment.CENTER if self.collapsed else None,
            tooltip=spec.label if self.collapsed else None,
            ink=True,
            on_click=lambda _e, target=spec.index: self.on_select(target),
        )
        return tile

    def _rebuild_nav_items(self) -> None:
        controls: list[ft.Control] = []
        current_group = ""
        for item in NAV_ITEMS:
            if item.group != current_group:
                if current_group:
                    controls.append(ft.Container(height=6))
                current_group = item.group
                if not self.collapsed:
                    controls.append(
                        ft.Container(
                            padding=ft.Padding.only(left=10, bottom=3, top=2),
                            content=ft.Text(
                                current_group, size=10, weight=ft.FontWeight.W_600, color=TEXT_MUTED
                            ),
                        )
                    )
                else:
                    controls.append(ft.Divider(height=1, color=BORDER_SUBTLE))
            controls.append(self._build_nav_tile(item))
        self._nav_host.controls = controls

    def _rebuild_footer(self) -> None:
        if self.backend_online is True:
            dot_color, status_text = COLOR_SUCCESS, "API Online"
        elif self.backend_online is False:
            dot_color, status_text = COLOR_ERROR, "API Offline"
        else:
            dot_color, status_text = COLOR_WARNING, "Checking..."

        dot = ft.Container(
            width=8, height=8, border_radius=ft.BorderRadius.all(RADIUS_PILL), bgcolor=dot_color
        )
        if self.collapsed:
            self._footer_host.content = ft.Container(
                bgcolor=BG_INPUT,
                border=ft.Border.all(1, BORDER_SUBTLE),
                border_radius=ft.BorderRadius.all(RADIUS_MD),
                padding=ft.Padding.symmetric(vertical=9),
                alignment=ft.Alignment.CENTER,
                tooltip=f"{status_text} ({self.backend_host})",
                ink=True,
                on_click=(lambda _e: self.on_retry_health()) if self.on_retry_health else None,
                content=dot,
            )
            return

        retry_btn = ft.IconButton(
            icon=ft.Icons.REFRESH_ROUNDED,
            icon_size=15,
            icon_color=TEXT_SECONDARY,
            tooltip="Check API connection",
            on_click=(lambda _e: self.on_retry_health()) if self.on_retry_health else None,
        )
        self._footer_host.content = ft.Container(
            bgcolor=BG_INPUT,
            border=ft.Border.all(1, BORDER_SUBTLE),
            border_radius=ft.BorderRadius.all(RADIUS_MD),
            padding=ft.Padding.symmetric(horizontal=10, vertical=8),
            content=ft.Column(
                spacing=3,
                controls=[
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Row(
                                spacing=7,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                controls=[
                                    dot,
                                    ft.Text(
                                        status_text,
                                        size=12,
                                        weight=ft.FontWeight.W_600,
                                        color=TEXT_PRIMARY if self.backend_online is not False else COLOR_ERROR,
                                    ),
                                ],
                            ),
                            retry_btn,
                        ],
                    ),
                    ft.Text(
                        f"{self.backend_host} · {self.worker_state.upper()}",
                        size=10,
                        color=TEXT_MUTED,
                        font_family=FONT_MONO,
                        max_lines=1,
                        overflow=ft.TextOverflow.ELLIPSIS,
                    ),
                ],
            ),
        )
