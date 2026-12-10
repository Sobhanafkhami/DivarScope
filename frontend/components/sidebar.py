"""Collapsible 5-hub desktop navigation sidebar with live API, crawl, and Divar status card."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import flet as ft

from frontend.theme.tokens import (
    ACCENT_CYAN,
    ACCENT_PRIMARY,
    ACCENT_PRIMARY_LIGHT,
    BG_ELEVATED,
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
    RADIUS_SM,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    humanize_worker_state,
)


@dataclass(frozen=True)
class NavItemSpec:
    index: int
    group: str
    label: str
    icon: ft.IconData
    selected_icon: ft.IconData


NAV_ITEMS: tuple[NavItemSpec, ...] = (
    NavItemSpec(0, "WORKSPACE", "Home", ft.Icons.HOME_OUTLINED, ft.Icons.HOME_ROUNDED),
    NavItemSpec(1, "WORKSPACE", "Collect", ft.Icons.TRAVEL_EXPLORE_OUTLINED, ft.Icons.TRAVEL_EXPLORE_ROUNDED),
    NavItemSpec(2, "WORKSPACE", "Listings", ft.Icons.VIEW_LIST_OUTLINED, ft.Icons.VIEW_LIST_ROUNDED),
    NavItemSpec(3, "WORKSPACE", "Insights", ft.Icons.INSIGHTS_OUTLINED, ft.Icons.INSIGHTS_ROUNDED),
    NavItemSpec(4, "SYSTEM", "Connections & Settings", ft.Icons.TUNE_OUTLINED, ft.Icons.TUNE_ROUNDED),
)


class NavigationSidebar:
    """Collapsible desktop navigation rail grouping the 5 primary DivarScope hubs."""

    EXPANDED_WIDTH = 240
    COLLAPSED_WIDTH = 72

    def __init__(
        self,
        on_select: Callable[[int], None],
        on_retry_health: Callable[[], None] | None = None,
        on_toggle_collapse: Callable[[bool], None] | None = None,
        on_toggle_fullscreen: Callable[[], None] | None = None,
        on_open_crawl_status: Callable[[], None] | None = None,
        on_open_divar_account: Callable[[], None] | None = None,
        backend_host: str = "127.0.0.1:8000",
    ) -> None:
        self.on_select = on_select
        self.on_retry_health = on_retry_health
        self.on_toggle_collapse = on_toggle_collapse
        self.on_toggle_fullscreen = on_toggle_fullscreen
        self.on_open_crawl_status = on_open_crawl_status
        self.on_open_divar_account = on_open_divar_account
        self.backend_host = backend_host.replace("http://", "").replace("https://", "")

        self.active_index: int = 0
        self.collapsed: bool = False
        self.is_fullscreen: bool = False
        self.backend_online: bool | None = None
        self.worker_state: str = "idle"
        self.divar_authenticated: bool = False

        self._nav_host = ft.Column(spacing=4, expand=True, scroll=ft.ScrollMode.AUTO)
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
        self._rebuild_footer()

    def set_backend_host(self, backend_url: str) -> None:
        self.backend_host = (backend_url or "").replace("http://", "").replace("https://", "").rstrip("/")
        self._rebuild_footer()

    def set_fullscreen(self, is_fullscreen: bool) -> None:
        if self.is_fullscreen == bool(is_fullscreen):
            return
        self.is_fullscreen = bool(is_fullscreen)
        self._rebuild_header()

    def _handle_collapse_click(self, _e: ft.ControlEvent) -> None:
        new_val = not self.collapsed
        self.set_collapsed(new_val)
        if self.on_toggle_collapse is not None:
            self.on_toggle_collapse(new_val)

    def _handle_fullscreen_click(self, _e: ft.ControlEvent) -> None:
        if self.on_toggle_fullscreen is not None:
            self.on_toggle_fullscreen()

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
        fullscreen_btn = ft.IconButton(
            icon=ft.Icons.FULLSCREEN_EXIT_ROUNDED if self.is_fullscreen else ft.Icons.FULLSCREEN_ROUNDED,
            icon_size=17,
            icon_color=TEXT_SECONDARY,
            tooltip="Exit Full Screen (F11)" if self.is_fullscreen else "Full Screen (F11)",
            on_click=self._handle_fullscreen_click,
            style=ft.ButtonStyle(
                padding=ft.Padding.all(5),
                shape=ft.RoundedRectangleBorder(radius=RADIUS_MD),
                overlay_color=BG_HOVER,
            ),
        )
        toggle_btn = ft.IconButton(
            icon=ft.Icons.MENU_ROUNDED if self.collapsed else ft.Icons.MENU_OPEN_ROUNDED,
            icon_size=18,
            icon_color=TEXT_SECONDARY,
            tooltip="Expand sidebar" if self.collapsed else "Collapse sidebar",
            on_click=self._handle_collapse_click,
            style=ft.ButtonStyle(
                padding=ft.Padding.all(5),
                shape=ft.RoundedRectangleBorder(radius=RADIUS_MD),
                overlay_color=BG_HOVER,
            ),
        )
        if self.collapsed:
            self._header_host.content = ft.Column(
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=4,
                controls=[logo, toggle_btn, fullscreen_btn],
            )
        else:
            self._header_host.content = ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Row(
                        spacing=9,
                        expand=True,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            logo,
                            ft.Column(
                                spacing=1,
                                expand=True,
                                controls=[
                                    ft.Text("DivarScope", size=14.5, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                                    ft.Text("Ad Explorer", size=10.5, color=TEXT_MUTED, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                                ],
                            ),
                        ],
                    ),
                    ft.Row(spacing=0, tight=True, controls=[fullscreen_btn, toggle_btn]),
                ],
            )

    def _build_nav_tile(self, spec: NavItemSpec) -> ft.Container:
        selected = spec.index == self.active_index
        is_live_active = spec.index == 1 and self.worker_state in {"running", "paused"}
        is_account_connected = spec.index == 4 and self.divar_authenticated
        icon_color = ACCENT_PRIMARY_LIGHT if selected else TEXT_SECONDARY
        icon_name = spec.selected_icon if selected else spec.icon

        if is_live_active:
            live_dot: ft.Control | None = ft.Container(
                width=7,
                height=7,
                border_radius=ft.BorderRadius.all(RADIUS_PILL),
                bgcolor=ACCENT_CYAN if self.worker_state == "running" else COLOR_WARNING,
                tooltip=f"Crawler: {humanize_worker_state(self.worker_state)}",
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
                    ft.Icon(icon_name, size=20, color=icon_color),
                    *([ft.Container(right=4, top=4, content=live_dot)] if live_dot else []),
                ],
            )
        else:
            row_controls: list[ft.Control] = [
                ft.Container(
                    width=3,
                    height=18,
                    border_radius=ft.BorderRadius.all(RADIUS_PILL),
                    bgcolor=ACCENT_PRIMARY if selected else "transparent",
                ),
                ft.Icon(icon_name, size=18, color=icon_color),
                ft.Text(
                    spec.label,
                    size=13,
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
                spacing=10,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=row_controls,
            )

        return ft.Container(
            content=tile_content,
            bgcolor=ft.Colors.with_opacity(0.14, ACCENT_PRIMARY) if selected else "transparent",
            border=ft.Border.all(
                1, ft.Colors.with_opacity(0.32, ACCENT_PRIMARY) if selected else "transparent"
            ),
            border_radius=ft.BorderRadius.all(RADIUS_MD),
            padding=ft.Padding.symmetric(horizontal=10 if self.collapsed else 8, vertical=9),
            height=42,
            alignment=ft.Alignment.CENTER if self.collapsed else None,
            tooltip=spec.label if self.collapsed else None,
            ink=True,
            on_click=lambda _e, target=spec.index: self.on_select(target),
        )

    def _rebuild_nav_items(self) -> None:
        controls: list[ft.Control] = []
        current_group = ""
        for item in NAV_ITEMS:
            if item.group != current_group:
                if current_group:
                    controls.append(ft.Container(height=8))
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

    def _mini_status_pill(
        self,
        label: str,
        color: str,
        *,
        on_click: Callable | None = None,
        tooltip: str | None = None,
    ) -> ft.Container:
        return ft.Container(
            bgcolor=ft.Colors.with_opacity(0.12, color),
            border=ft.Border.all(1, ft.Colors.with_opacity(0.28, color)),
            border_radius=ft.BorderRadius.all(RADIUS_SM),
            padding=ft.Padding.symmetric(horizontal=7, vertical=3),
            ink=on_click is not None,
            on_click=(lambda _e: on_click()) if on_click else None,
            tooltip=tooltip,
            content=ft.Row(
                spacing=5,
                tight=True,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Container(
                        width=6,
                        height=6,
                        border_radius=ft.BorderRadius.all(RADIUS_PILL),
                        bgcolor=color,
                    ),
                    ft.Text(label, size=10.5, weight=ft.FontWeight.W_600, color=color),
                ],
            ),
        )

    def _rebuild_footer(self) -> None:
        if self.backend_online is True:
            api_color, api_text = COLOR_SUCCESS, "API Online"
        elif self.backend_online is False:
            api_color, api_text = COLOR_ERROR, "API Offline"
        else:
            api_color, api_text = COLOR_WARNING, "Checking..."

        crawl_color = (
            ACCENT_CYAN
            if self.worker_state == "running"
            else (COLOR_WARNING if self.worker_state in {"paused", "stopping"} else TEXT_MUTED)
        )
        crawl_label = humanize_worker_state(self.worker_state)

        divar_color = COLOR_SUCCESS if self.divar_authenticated else TEXT_MUTED
        divar_label = "Divar: On" if self.divar_authenticated else "Divar: Off"

        if self.collapsed:
            self._footer_host.content = ft.Container(
                bgcolor=BG_INPUT,
                border=ft.Border.all(1, BORDER_SUBTLE),
                border_radius=ft.BorderRadius.all(RADIUS_MD),
                padding=ft.Padding.symmetric(vertical=9),
                alignment=ft.Alignment.CENTER,
                tooltip=f"{api_text} ({self.backend_host}) · Crawl: {crawl_label} · {divar_label}",
                ink=True,
                on_click=(lambda _e: self.on_retry_health()) if self.on_retry_health else None,
                content=ft.Column(
                    spacing=5,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Container(width=8, height=8, border_radius=ft.BorderRadius.all(RADIUS_PILL), bgcolor=api_color),
                        ft.Container(width=7, height=7, border_radius=ft.BorderRadius.all(RADIUS_PILL), bgcolor=crawl_color),
                        ft.Container(width=7, height=7, border_radius=ft.BorderRadius.all(RADIUS_PILL), bgcolor=divar_color),
                    ],
                ),
            )
            return

        retry_btn = ft.IconButton(
            icon=ft.Icons.REFRESH_ROUNDED,
            icon_size=15,
            icon_color=TEXT_SECONDARY,
            tooltip="Check server connection",
            on_click=(lambda _e: self.on_retry_health()) if self.on_retry_health else None,
        )
        self._footer_host.content = ft.Container(
            bgcolor=BG_INPUT,
            border=ft.Border.all(1, BORDER_SUBTLE),
            border_radius=ft.BorderRadius.all(RADIUS_MD),
            padding=ft.Padding.symmetric(horizontal=10, vertical=8),
            content=ft.Column(
                spacing=6,
                controls=[
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Row(
                                spacing=7,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                controls=[
                                    ft.Container(
                                        width=8,
                                        height=8,
                                        border_radius=ft.BorderRadius.all(RADIUS_PILL),
                                        bgcolor=api_color,
                                    ),
                                    ft.Text(
                                        api_text,
                                        size=12,
                                        weight=ft.FontWeight.W_600,
                                        color=TEXT_PRIMARY if self.backend_online is not False else COLOR_ERROR,
                                    ),
                                ],
                            ),
                            retry_btn,
                        ],
                    ),
                    ft.Row(
                        spacing=6,
                        wrap=True,
                        controls=[
                            self._mini_status_pill(
                                crawl_label,
                                crawl_color,
                                on_click=self.on_open_crawl_status,
                                tooltip="View live crawler status",
                            ),
                            self._mini_status_pill(
                                divar_label,
                                divar_color,
                                on_click=self.on_open_divar_account,
                                tooltip="Manage Divar account connection",
                            ),
                        ],
                    ),
                    ft.Text(
                        self.backend_host,
                        size=10,
                        color=TEXT_MUTED,
                        font_family=FONT_MONO,
                        max_lines=1,
                        overflow=ft.TextOverflow.ELLIPSIS,
                    ),
                ],
            ),
        )
