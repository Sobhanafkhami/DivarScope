"""Reusable Flet 1.1.4 UI component library for DivarScope desktop application."""

from __future__ import annotations

import inspect
from dataclasses import dataclass
from typing import Any, Callable

import flet as ft

from frontend.theme.tokens import (
    ACCENT_PRIMARY,
    ACCENT_PRIMARY_HOVER,
    ACCENT_PRIMARY_LIGHT,
    BG_ELEVATED,
    BG_HOVER,
    BG_INPUT,
    BG_SIDEBAR,
    BG_SURFACE,
    BORDER_DEFAULT,
    BORDER_STRONG,
    BORDER_SUBTLE,
    COLOR_ERROR,
    COLOR_INFO,
    COLOR_SUCCESS,
    COLOR_WARNING,
    FONT_MONO,
    RADIUS_LG,
    RADIUS_MD,
    RADIUS_PILL,
    RADIUS_SM,
    RADIUS_XL,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    card_container,
)


def page_title(text: str) -> ft.Text:
    return ft.Text(text, size=22, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY)


def page_subtitle(text: str) -> ft.Text:
    return ft.Text(text, size=13, color=TEXT_SECONDARY)


def section_title(text: str) -> ft.Text:
    return ft.Text(text, size=15, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY)


def mono_text(
    text: str,
    size: int = 12,
    color: str = TEXT_PRIMARY,
    selectable: bool = False,
    weight: ft.FontWeight | None = None,
) -> ft.Text:
    return ft.Text(
        text, size=size, color=color, font_family=FONT_MONO, selectable=selectable, weight=weight
    )


def build_page_header(
    title: str,
    subtitle: str = "",
    actions: list[ft.Control] | None = None,
    badge: ft.Control | None = None,
) -> ft.Container:
    title_controls: list[ft.Control] = [page_title(title)]
    if badge is not None:
        title_controls.append(badge)

    right_controls = actions or []
    left_col = ft.Column(
        spacing=4,
        col={"xs": 12, "lg": 6} if right_controls else 12,
        controls=[
            ft.Row(
                spacing=10,
                wrap=True,
                run_spacing=6,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=title_controls,
            ),
            *([page_subtitle(subtitle)] if subtitle else []),
        ],
    )
    row_controls: list[ft.Control] = [left_col]
    if right_controls:
        row_controls.append(
            ft.Container(
                col={"xs": 12, "lg": 6},
                content=ft.Row(
                    spacing=8,
                    run_spacing=8,
                    wrap=True,
                    alignment=ft.MainAxisAlignment.END,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=right_controls,
                ),
            )
        )
    header_row = ft.ResponsiveRow(
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        spacing=12,
        run_spacing=10,
        controls=row_controls,
    )
    return ft.Container(content=header_row, margin=ft.Margin.only(bottom=4))


def build_section_card(
    content: ft.Control,
    title: str | None = None,
    subtitle: str | None = None,
    header_right: ft.Control | None = None,
    padding: int = 18,
    expand: bool | int | None = None,
    col: dict | int | None = None,
    bgcolor: str = BG_SURFACE,
    border_color: str = BORDER_SUBTLE,
) -> ft.Container:
    resolved_expand = expand if expand else None
    if not title and not subtitle and header_right is None:
        return card_container(
            content,
            padding=padding,
            expand=resolved_expand,
            bgcolor=bgcolor,
            border_color=border_color,
            col=col,
        )

    header_left: list[ft.Control] = []
    if title:
        header_left.append(section_title(title))
    if subtitle:
        header_left.append(ft.Text(subtitle, size=12, color=TEXT_SECONDARY))

    if header_right is None:
        header_ctrl: ft.Control = ft.Column(spacing=2, controls=header_left)
    else:
        header_ctrl = ft.ResponsiveRow(
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=10,
            run_spacing=8,
            controls=[
                ft.Column(spacing=2, col={"xs": 12, "lg": 7}, controls=header_left),
                ft.Container(
                    col={"xs": 12, "lg": 5},
                    content=ft.Row(
                        wrap=True,
                        spacing=8,
                        run_spacing=8,
                        alignment=ft.MainAxisAlignment.END,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[header_right],
                    ),
                ),
            ],
        )
    return card_container(
        ft.Column(spacing=14, controls=[header_ctrl, content]),
        padding=padding,
        expand=resolved_expand,
        bgcolor=bgcolor,
        border_color=border_color,
        col=col,
    )


def primary_button(
    label: str,
    icon: ft.IconData | None = None,
    on_click: Callable | None = None,
    disabled: bool = False,
    url: str | None = None,
    tooltip: str | None = None,
    expand: bool | int | None = None,
) -> ft.FilledButton:
    return ft.FilledButton(
        content=label,
        icon=icon,
        on_click=on_click,
        disabled=disabled,
        url=url,
        tooltip=tooltip,
        expand=expand if expand else None,
        style=ft.ButtonStyle(
            bgcolor={
                ft.ControlState.DEFAULT: ACCENT_PRIMARY,
                ft.ControlState.HOVERED: ACCENT_PRIMARY_HOVER,
                ft.ControlState.PRESSED: ACCENT_PRIMARY_HOVER,
                ft.ControlState.DISABLED: BORDER_SUBTLE,
            },
            color={ft.ControlState.DEFAULT: TEXT_PRIMARY, ft.ControlState.DISABLED: TEXT_MUTED},
            icon_color={ft.ControlState.DEFAULT: TEXT_PRIMARY, ft.ControlState.DISABLED: TEXT_MUTED},
            shape=ft.RoundedRectangleBorder(radius=RADIUS_MD),
            padding=ft.Padding.symmetric(horizontal=16, vertical=11),
            elevation=0,
            text_style=ft.TextStyle(size=13, weight=ft.FontWeight.W_600),
        ),
    )


def secondary_button(
    label: str,
    icon: ft.IconData | None = None,
    on_click: Callable | None = None,
    disabled: bool = False,
    url: str | None = None,
    tooltip: str | None = None,
    expand: bool | int | None = None,
) -> ft.OutlinedButton:
    return ft.OutlinedButton(
        content=label,
        icon=icon,
        on_click=on_click,
        disabled=disabled,
        url=url,
        tooltip=tooltip,
        expand=expand if expand else None,
        style=ft.ButtonStyle(
            bgcolor={
                ft.ControlState.DEFAULT: BG_SURFACE,
                ft.ControlState.HOVERED: BG_HOVER,
                ft.ControlState.DISABLED: "transparent",
            },
            color={ft.ControlState.DEFAULT: TEXT_PRIMARY, ft.ControlState.DISABLED: TEXT_MUTED},
            icon_color={
                ft.ControlState.DEFAULT: TEXT_SECONDARY,
                ft.ControlState.HOVERED: TEXT_PRIMARY,
                ft.ControlState.DISABLED: TEXT_MUTED,
            },
            side={
                ft.ControlState.DEFAULT: ft.BorderSide(1, BORDER_DEFAULT),
                ft.ControlState.HOVERED: ft.BorderSide(1, BORDER_STRONG),
                ft.ControlState.DISABLED: ft.BorderSide(1, BORDER_SUBTLE),
            },
            shape=ft.RoundedRectangleBorder(radius=RADIUS_MD),
            padding=ft.Padding.symmetric(horizontal=14, vertical=10),
            text_style=ft.TextStyle(size=13, weight=ft.FontWeight.W_500),
        ),
    )


def ghost_button(
    label: str,
    icon: ft.IconData | None = None,
    on_click: Callable | None = None,
    disabled: bool = False,
    url: str | None = None,
    tooltip: str | None = None,
    color: str = TEXT_SECONDARY,
) -> ft.TextButton:
    return ft.TextButton(
        content=label,
        icon=icon,
        on_click=on_click,
        disabled=disabled,
        url=url,
        tooltip=tooltip,
        style=ft.ButtonStyle(
            bgcolor={ft.ControlState.DEFAULT: "transparent", ft.ControlState.HOVERED: BG_HOVER},
            color={
                ft.ControlState.DEFAULT: color,
                ft.ControlState.HOVERED: TEXT_PRIMARY,
                ft.ControlState.DISABLED: TEXT_MUTED,
            },
            icon_color={
                ft.ControlState.DEFAULT: color,
                ft.ControlState.HOVERED: TEXT_PRIMARY,
                ft.ControlState.DISABLED: TEXT_MUTED,
            },
            shape=ft.RoundedRectangleBorder(radius=RADIUS_MD),
            padding=ft.Padding.symmetric(horizontal=10, vertical=8),
            text_style=ft.TextStyle(size=12, weight=ft.FontWeight.W_500),
        ),
    )


def danger_button(
    label: str,
    icon: ft.IconData | None = None,
    on_click: Callable | None = None,
    disabled: bool = False,
    tooltip: str | None = None,
) -> ft.OutlinedButton:
    return ft.OutlinedButton(
        content=label,
        icon=icon,
        on_click=on_click,
        disabled=disabled,
        tooltip=tooltip,
        style=ft.ButtonStyle(
            bgcolor={
                ft.ControlState.DEFAULT: ft.Colors.with_opacity(0.12, COLOR_ERROR),
                ft.ControlState.HOVERED: ft.Colors.with_opacity(0.22, COLOR_ERROR),
                ft.ControlState.DISABLED: "transparent",
            },
            color={ft.ControlState.DEFAULT: COLOR_ERROR, ft.ControlState.DISABLED: TEXT_MUTED},
            icon_color={ft.ControlState.DEFAULT: COLOR_ERROR, ft.ControlState.DISABLED: TEXT_MUTED},
            side={
                ft.ControlState.DEFAULT: ft.BorderSide(1, ft.Colors.with_opacity(0.35, COLOR_ERROR)),
                ft.ControlState.HOVERED: ft.BorderSide(1, ft.Colors.with_opacity(0.60, COLOR_ERROR)),
                ft.ControlState.DISABLED: ft.BorderSide(1, BORDER_SUBTLE),
            },
            shape=ft.RoundedRectangleBorder(radius=RADIUS_MD),
            padding=ft.Padding.symmetric(horizontal=14, vertical=10),
            text_style=ft.TextStyle(size=13, weight=ft.FontWeight.W_600),
        ),
    )


def set_button_loading(
    button: ft.FilledButton | ft.OutlinedButton | ft.TextButton,
    loading: bool,
    default_label: str,
    loading_label: str = "Working...",
) -> None:
    button.disabled = loading
    button.content = loading_label if loading else default_label


def styled_text_field(
    label: str,
    value: str | None = None,
    hint_text: str | None = None,
    helper: str | None = None,
    width: int | float | None = None,
    expand: bool | int | None = None,
    col: dict | int | None = None,
    prefix_icon: ft.IconData | None = None,
    multiline: bool = False,
    min_lines: int | None = None,
    max_lines: int | None = None,
    on_submit: Callable | None = None,
    on_change: Callable | None = None,
    read_only: bool = False,
    keyboard_type: ft.KeyboardType | None = None,
) -> ft.TextField:
    kwargs: dict[str, Any] = {
        "label": label,
        "value": value,
        "hint_text": hint_text,
        "helper": helper,
        "width": width,
        "expand": expand if expand else None,
        "prefix_icon": prefix_icon,
        "multiline": multiline,
        "min_lines": min_lines,
        "max_lines": max_lines,
        "on_submit": on_submit,
        "on_change": on_change,
        "read_only": read_only,
        "keyboard_type": keyboard_type,
        "dense": True,
        "filled": True,
        "fill_color": BG_INPUT,
        "bgcolor": BG_INPUT,
        "border": ft.OutlineInputBorder(border_radius=ft.BorderRadius.all(RADIUS_MD)),
        "border_color": BORDER_DEFAULT,
        "focused_border_color": ACCENT_PRIMARY,
        "border_width": 1,
        "focused_border_width": 1.5,
        "content_padding": ft.Padding.symmetric(horizontal=12, vertical=11),
        "text_size": 13,
        "text_style": ft.TextStyle(size=13, color=TEXT_PRIMARY),
        "label_style": ft.TextStyle(size=12, color=TEXT_SECONDARY),
        "hint_style": ft.TextStyle(size=12, color=TEXT_MUTED),
        "helper_style": ft.TextStyle(size=11, color=TEXT_MUTED),
        "error_style": ft.TextStyle(size=11, color=COLOR_ERROR),
        "cursor_color": ACCENT_PRIMARY_LIGHT,
    }
    if col is not None:
        kwargs["col"] = col
    return ft.TextField(**kwargs)


def styled_dropdown(
    label: str,
    value: str | None,
    options: list[ft.dropdown.Option],
    width: int | float | None = None,
    expand: bool | int | None = None,
    col: dict | int | None = None,
    on_select: Callable | None = None,
    menu_height: int | float | None = 340,
    helper_text: str | None = None,
    enable_filter: bool = False,
) -> ft.Dropdown:
    kwargs: dict[str, Any] = {
        "label": label,
        "value": value,
        "options": options,
        "width": width,
        "expand": expand if expand else None,
        "on_select": on_select,
        "menu_height": menu_height,
        "helper_text": helper_text,
        "enable_filter": enable_filter,
        "dense": True,
        "filled": True,
        "fill_color": BG_INPUT,
        "bgcolor": BG_INPUT,
        "border": ft.OutlineInputBorder(border_radius=ft.BorderRadius.all(RADIUS_MD)),
        "border_color": BORDER_DEFAULT,
        "focused_border_color": ACCENT_PRIMARY,
        "border_width": 1,
        "focused_border_width": 1.5,
        "content_padding": ft.Padding.symmetric(horizontal=12, vertical=10),
        "text_size": 13,
        "text_style": ft.TextStyle(size=13, color=TEXT_PRIMARY),
        "label_style": ft.TextStyle(size=12, color=TEXT_SECONDARY),
        "helper_style": ft.TextStyle(size=11, color=TEXT_MUTED),
        "menu_style": ft.MenuStyle(
            bgcolor=BG_ELEVATED,
            side=ft.BorderSide(1, BORDER_DEFAULT),
            shape=ft.RoundedRectangleBorder(radius=RADIUS_LG),
            elevation=6,
        ),
    }
    if col is not None:
        kwargs["col"] = col
        kwargs["expanded_insets"] = ft.Padding.zero()
    return ft.Dropdown(**kwargs)


def styled_checkbox(
    label: str,
    value: bool = False,
    disabled: bool = False,
    on_change: Callable | None = None,
) -> ft.Checkbox:
    return ft.Checkbox(
        label=label,
        value=value,
        disabled=disabled,
        on_change=on_change,
        active_color=ACCENT_PRIMARY,
        check_color=TEXT_PRIMARY,
        border_side=ft.BorderSide(1.5, BORDER_STRONG),
        shape=ft.RoundedRectangleBorder(radius=4),
        label_style=ft.TextStyle(size=12, color=TEXT_MUTED if disabled else TEXT_PRIMARY),
    )


_VARIANT_STYLES: dict[str, tuple[str, ft.IconData]] = {
    "info": (COLOR_INFO, ft.Icons.INFO_OUTLINE_ROUNDED),
    "success": (COLOR_SUCCESS, ft.Icons.CHECK_CIRCLE_OUTLINE_ROUNDED),
    "warning": (COLOR_WARNING, ft.Icons.WARNING_AMBER_ROUNDED),
    "error": (COLOR_ERROR, ft.Icons.ERROR_OUTLINE_ROUNDED),
}


def build_callout_banner(
    message: str,
    title: str | None = None,
    variant: str = "info",
    icon: ft.IconData | None = None,
    action: ft.Control | None = None,
) -> ft.Container:
    accent, default_icon = _VARIANT_STYLES.get(variant, _VARIANT_STYLES["info"])
    text_controls: list[ft.Control] = []
    if title:
        text_controls.append(ft.Text(title, size=13, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY))
    text_controls.append(ft.Text(message, size=12, color=TEXT_SECONDARY))

    main_col = ft.Row(
        spacing=12,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        col={"xs": 12, "lg": 8} if action is not None else 12,
        controls=[
            ft.Container(
                width=32,
                height=32,
                border_radius=ft.BorderRadius.all(RADIUS_MD),
                bgcolor=ft.Colors.with_opacity(0.14, accent),
                alignment=ft.Alignment.CENTER,
                content=ft.Icon(icon or default_icon, size=18, color=accent),
            ),
            ft.Column(spacing=2, expand=True, controls=text_controls),
        ],
    )
    row_controls: list[ft.Control] = [main_col]
    if action is not None:
        row_controls.append(
            ft.Container(
                col={"xs": 12, "lg": 4},
                content=ft.Row(
                    wrap=True,
                    spacing=8,
                    run_spacing=8,
                    alignment=ft.MainAxisAlignment.END,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[action],
                ),
            )
        )

    return ft.Container(
        bgcolor=ft.Colors.with_opacity(0.08, accent),
        border=ft.Border.all(1, ft.Colors.with_opacity(0.28, accent)),
        border_radius=ft.BorderRadius.all(RADIUS_LG),
        padding=ft.Padding.symmetric(horizontal=14, vertical=12),
        content=ft.ResponsiveRow(
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=10,
            run_spacing=8,
            controls=row_controls,
        ),
    )


def build_empty_state(
    title: str,
    description: str,
    icon: ft.IconData = ft.Icons.INBOX_OUTLINED,
    action: ft.Control | None = None,
    height: int | None = 200,
) -> ft.Container:
    controls: list[ft.Control] = [
        ft.Container(
            width=44,
            height=44,
            border_radius=ft.BorderRadius.all(RADIUS_PILL),
            bgcolor=BG_ELEVATED,
            border=ft.Border.all(1, BORDER_SUBTLE),
            alignment=ft.Alignment.CENTER,
            content=ft.Icon(icon, size=22, color=TEXT_MUTED),
        ),
        ft.Text(title, size=14, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY, text_align=ft.TextAlign.CENTER),
        ft.Text(description, size=12, color=TEXT_MUTED, text_align=ft.TextAlign.CENTER),
    ]
    if action is not None:
        controls.append(ft.Container(margin=ft.Margin.only(top=4), content=action))

    return ft.Container(
        height=height,
        alignment=ft.Alignment.CENTER,
        padding=ft.Padding.all(16),
        content=ft.Column(
            alignment=ft.MainAxisAlignment.CENTER,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=6,
            controls=controls,
        ),
    )


def build_error_state(
    title: str, message: str, on_retry: Callable | None = None
) -> ft.Container:
    action = (
        secondary_button("Retry", icon=ft.Icons.REFRESH_ROUNDED, on_click=on_retry)
        if on_retry is not None
        else None
    )
    return build_callout_banner(message=message, title=title, variant="error", action=action)


def build_loading_indicator(label: str = "Loading...", visible: bool = False) -> ft.Row:
    return ft.Row(
        spacing=8,
        tight=True,
        visible=visible,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        controls=[
            ft.ProgressRing(width=14, height=14, stroke_width=2, color=ACCENT_PRIMARY_LIGHT),
            ft.Text(label, size=12, color=TEXT_SECONDARY),
        ],
    )


def build_tag_chip(
    label: str,
    color: str = TEXT_SECONDARY,
    mono: bool = False,
    tooltip: str | None = None,
) -> ft.Container:
    return ft.Container(
        bgcolor=ft.Colors.with_opacity(0.12, color),
        border=ft.Border.all(1, ft.Colors.with_opacity(0.28, color)),
        border_radius=ft.BorderRadius.all(RADIUS_SM),
        padding=ft.Padding.symmetric(horizontal=8, vertical=3),
        tooltip=tooltip,
        content=ft.Text(
            label,
            size=11,
            color=color,
            font_family=FONT_MONO if mono else None,
            weight=ft.FontWeight.W_500,
        ),
    )


def build_data_table(
    columns: list[ft.DataColumn],
    column_spacing: int = 18,
    row_min_height: int = 52,
    row_max_height: int = 74,
) -> ft.DataTable:
    return ft.DataTable(
        columns=columns,
        rows=[],
        column_spacing=column_spacing,
        horizontal_margin=14,
        heading_row_color=BG_ELEVATED,
        heading_row_height=42,
        data_row_min_height=row_min_height,
        data_row_max_height=row_max_height,
        divider_thickness=0.8,
        horizontal_lines=ft.BorderSide(1, BORDER_SUBTLE),
        heading_text_style=ft.TextStyle(size=11, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY),
        data_text_style=ft.TextStyle(size=12, color=TEXT_PRIMARY),
        data_row_color={ft.ControlState.HOVERED: BG_HOVER, ft.ControlState.DEFAULT: "transparent"},
        border=ft.Border.all(1, BORDER_SUBTLE),
        border_radius=ft.BorderRadius.all(RADIUS_MD),
    )


def wrap_responsive_table(table: ft.DataTable, *, min_width: int = 680) -> ft.Container:
    """Stretch DataTable to full card width on large monitors while scrolling horizontally when narrow."""
    table.width = float(min_width)
    scroll_row = ft.Row(scroll=ft.ScrollMode.AUTO, controls=[table])

    def _on_size_change(e: ft.LayoutSizeChangeEvent) -> None:
        if e.width and e.width > 0:
            target = max(float(min_width), float(e.width) - 2.0)
            if abs(float(table.width or 0) - target) > 4.0:
                table.width = target
                _safe_update_control(table)

    return ft.Container(content=scroll_row, on_size_change=_on_size_change)


def responsive_dialog_width(page: ft.Page | None, preferred: int = 480, minimum: int = 300) -> int:
    """Compute a safe modal dialog width inside current viewport bounds."""
    win_w = getattr(page, "width", None)
    if not win_w:
        return preferred
    return max(minimum, min(preferred, int(win_w) - 80))


def responsive_dialog_height(page: ft.Page | None, preferred: int = 520, minimum: int = 320) -> int:
    """Compute a safe modal dialog height inside current viewport bounds."""
    win_h = getattr(page, "height", None)
    if not win_h:
        return preferred
    return max(minimum, min(preferred, int(win_h) - 180))


def build_selectable_chip(
    label: str,
    selected: bool = False,
    on_click: Callable | None = None,
    *,
    icon: ft.IconData | None = None,
    accent: str = ACCENT_PRIMARY,
    tooltip: str | None = None,
) -> ft.Container:
    """Create a clickable pill chip with clear selected/unselected visual state."""
    controls: list[ft.Control] = []
    if icon is not None:
        controls.append(
            ft.Icon(icon, size=14, color=TEXT_PRIMARY if selected else TEXT_SECONDARY)
        )
    elif selected:
        controls.append(ft.Icon(ft.Icons.CHECK_ROUNDED, size=14, color=ACCENT_PRIMARY_LIGHT))
    controls.append(
        ft.Text(
            label,
            size=12,
            weight=ft.FontWeight.W_600 if selected else ft.FontWeight.W_500,
            color=TEXT_PRIMARY if selected else TEXT_SECONDARY,
        )
    )
    return ft.Container(
        bgcolor=ft.Colors.with_opacity(0.18, accent) if selected else BG_INPUT,
        border=ft.Border.all(
            1.5 if selected else 1,
            accent if selected else BORDER_DEFAULT,
        ),
        border_radius=ft.BorderRadius.all(RADIUS_PILL),
        padding=ft.Padding.symmetric(horizontal=12, vertical=7),
        tooltip=tooltip,
        ink=True,
        on_click=on_click,
        content=ft.Row(
            spacing=6,
            tight=True,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=controls,
        ),
    )


def build_filter_chip(label: str, on_remove: Callable | None = None) -> ft.Container:
    """Create a compact removable active-filter pill."""
    return ft.Container(
        bgcolor=ft.Colors.with_opacity(0.14, ACCENT_PRIMARY),
        border=ft.Border.all(1, ft.Colors.with_opacity(0.35, ACCENT_PRIMARY)),
        border_radius=ft.BorderRadius.all(RADIUS_PILL),
        padding=ft.Padding.only(left=10, right=6, top=4, bottom=4),
        ink=True,
        on_click=on_remove,
        tooltip="Click to remove filter",
        content=ft.Row(
            spacing=5,
            tight=True,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Text(label, size=11.5, color=TEXT_PRIMARY, weight=ft.FontWeight.W_500),
                ft.Icon(ft.Icons.CLOSE_ROUNDED, size=14, color=TEXT_SECONDARY),
            ],
        ),
    )


def build_breadcrumb_bar(
    back_label: str,
    trail: str,
    on_back: Callable | None = None,
    actions: list[ft.Control] | None = None,
) -> ft.Container:
    """Responsive top breadcrumb bar for in-context drill-down views."""
    left = ft.Row(
        spacing=10,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        col={"xs": 12, "lg": 6} if actions else 12,
        controls=[
            secondary_button(back_label, icon=ft.Icons.ARROW_BACK_ROUNDED, on_click=on_back),
            ft.Text("/", size=13, color=TEXT_MUTED),
            ft.Text(
                trail,
                size=13,
                weight=ft.FontWeight.W_600,
                color=TEXT_PRIMARY,
                overflow=ft.TextOverflow.ELLIPSIS,
                max_lines=1,
                expand=True,
            ),
        ],
    )
    row_controls: list[ft.Control] = [left]
    if actions:
        row_controls.append(
            ft.Container(
                col={"xs": 12, "lg": 6},
                content=ft.Row(
                    spacing=8,
                    run_spacing=8,
                    wrap=True,
                    alignment=ft.MainAxisAlignment.END,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=actions,
                ),
            )
        )
    return ft.Container(
        bgcolor=BG_SURFACE,
        border=ft.Border.all(1, BORDER_SUBTLE),
        border_radius=ft.BorderRadius.all(RADIUS_LG),
        padding=ft.Padding.symmetric(horizontal=14, vertical=10),
        content=ft.ResponsiveRow(
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=10,
            run_spacing=8,
            controls=row_controls,
        ),
    )


class CollapsibleSection:
    """Progressive-disclosure collapsible card section."""

    def __init__(
        self,
        title: str,
        content: ft.Control,
        *,
        subtitle: str | None = None,
        initially_expanded: bool = False,
        badge_text: str | None = None,
    ) -> None:
        self.expanded = initially_expanded
        self._body = ft.Container(
            visible=initially_expanded,
            padding=ft.Padding.only(top=12),
            content=content,
        )
        self._toggle_icon = ft.Icon(
            ft.Icons.EXPAND_LESS_ROUNDED if initially_expanded else ft.Icons.EXPAND_MORE_ROUNDED,
            size=20,
            color=TEXT_SECONDARY,
        )
        self._toggle_label = ft.Text(
            "Hide" if initially_expanded else "Show",
            size=12,
            weight=ft.FontWeight.W_500,
            color=TEXT_SECONDARY,
        )
        header_left: list[ft.Control] = [
            ft.Row(
                spacing=8,
                tight=True,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    section_title(title),
                    *([build_tag_chip(badge_text, ACCENT_PRIMARY_LIGHT)] if badge_text else []),
                ],
            )
        ]
        if subtitle:
            header_left.append(ft.Text(subtitle, size=12, color=TEXT_SECONDARY))

        header = ft.Container(
            ink=True,
            border_radius=ft.BorderRadius.all(RADIUS_MD),
            padding=ft.Padding.symmetric(horizontal=4, vertical=2),
            on_click=self.toggle,
            content=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Column(spacing=2, expand=True, controls=header_left),
                    ft.Row(
                        spacing=4,
                        tight=True,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[self._toggle_label, self._toggle_icon],
                    ),
                ],
            ),
        )
        self.root = card_container(
            ft.Column(spacing=0, controls=[header, self._body]),
            padding=16,
        )

    def set_expanded(self, expanded: bool) -> None:
        self.expanded = bool(expanded)
        self._body.visible = self.expanded
        self._toggle_icon.name = (
            ft.Icons.EXPAND_LESS_ROUNDED if self.expanded else ft.Icons.EXPAND_MORE_ROUNDED
        )
        self._toggle_label.value = "Hide" if self.expanded else "Show"
        _safe_update_control(self.root)

    def toggle(self, _e: ft.ControlEvent | None = None) -> None:
        self.set_expanded(not self.expanded)


@dataclass
class SegmentedTabSpec:
    label: str
    icon: ft.IconData | None = None
    dot_color: str | None = None
    badge_text: str | None = None


class SegmentedTabView:
    """Headless-safe segmented tab bar + single active content host."""

    def __init__(
        self,
        tabs: list[SegmentedTabSpec],
        panels: list[ft.Control],
        *,
        initial_index: int = 0,
        on_change: Callable[[int], None] | None = None,
        trailing: ft.Control | None = None,
    ) -> None:
        self.tabs = list(tabs)
        self.panels = list(panels)
        self.selected_index = initial_index if 0 <= initial_index < len(panels) else 0
        self.on_change = on_change
        self._trailing = trailing

        self._bar_row = ft.Row(spacing=4, tight=True, wrap=True, run_spacing=4)
        self.content_host = ft.Container(expand=True, content=self.panels[self.selected_index])
        self._bar_shell = ft.Container(
            bgcolor=BG_SIDEBAR,
            border=ft.Border.all(1, BORDER_SUBTLE),
            border_radius=ft.BorderRadius.all(RADIUS_LG),
            padding=ft.Padding.all(4),
            content=self._bar_row,
        )
        if self._trailing is not None:
            self.header_bar: ft.Control = ft.ResponsiveRow(
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=10,
                run_spacing=8,
                controls=[
                    ft.Row(
                        col={"xs": 12, "md": 8},
                        wrap=True,
                        controls=[self._bar_shell],
                    ),
                    ft.Row(
                        col={"xs": 12, "md": 4},
                        wrap=True,
                        spacing=8,
                        alignment=ft.MainAxisAlignment.END,
                        controls=[self._trailing],
                    ),
                ],
            )
        else:
            self.header_bar = ft.Row(
                wrap=True,
                spacing=10,
                run_spacing=8,
                controls=[self._bar_shell],
            )
        self.root = ft.Column(
            expand=True,
            spacing=16,
            controls=[self.header_bar, self.content_host],
        )
        self._rebuild_tabs()

    def _rebuild_tabs(self) -> None:
        pills: list[ft.Control] = []
        for idx, spec in enumerate(self.tabs):
            active = idx == self.selected_index
            row_items: list[ft.Control] = []
            if spec.icon is not None:
                row_items.append(
                    ft.Icon(
                        spec.icon,
                        size=15,
                        color=ACCENT_PRIMARY_LIGHT if active else TEXT_SECONDARY,
                    )
                )
            row_items.append(
                ft.Text(
                    spec.label,
                    size=12.5,
                    weight=ft.FontWeight.W_600 if active else ft.FontWeight.W_500,
                    color=TEXT_PRIMARY if active else TEXT_SECONDARY,
                )
            )
            if spec.dot_color:
                row_items.append(
                    ft.Container(
                        width=7,
                        height=7,
                        border_radius=ft.BorderRadius.all(RADIUS_PILL),
                        bgcolor=spec.dot_color,
                    )
                )
            if spec.badge_text:
                row_items.append(
                    ft.Container(
                        bgcolor=ft.Colors.with_opacity(0.18, ACCENT_PRIMARY),
                        border_radius=ft.BorderRadius.all(RADIUS_PILL),
                        padding=ft.Padding.symmetric(horizontal=6, vertical=1),
                        content=ft.Text(spec.badge_text, size=10, weight=ft.FontWeight.W_600, color=ACCENT_PRIMARY_LIGHT),
                    )
                )
            pills.append(
                ft.Container(
                    bgcolor=ft.Colors.with_opacity(0.18, ACCENT_PRIMARY) if active else "transparent",
                    border=ft.Border.all(
                        1,
                        ft.Colors.with_opacity(0.38, ACCENT_PRIMARY) if active else "transparent",
                    ),
                    border_radius=ft.BorderRadius.all(RADIUS_MD),
                    padding=ft.Padding.symmetric(horizontal=14, vertical=8),
                    ink=True,
                    on_click=lambda _e, target=idx: self.set_tab(target),
                    content=ft.Row(
                        spacing=7,
                        tight=True,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=row_items,
                    ),
                )
            )
        self._bar_row.controls = pills

    def set_tab(self, idx: int, *, trigger_callback: bool = True) -> None:
        if not (0 <= idx < len(self.panels)):
            return
        self.selected_index = idx
        self.content_host.content = self.panels[idx]
        self._rebuild_tabs()
        if trigger_callback and self.on_change is not None:
            self.on_change(idx)
        _safe_update_control(self.root)

    def set_tab_badge(
        self, idx: int, *, dot_color: str | None = None, badge_text: str | None = None
    ) -> None:
        if not (0 <= idx < len(self.tabs)):
            return
        self.tabs[idx].dot_color = dot_color
        self.tabs[idx].badge_text = badge_text
        self._rebuild_tabs()


def _safe_update_control(ctrl: ft.Control) -> None:
    """Safely update a control's page if it has already been mounted onto a Page."""
    try:
        pg = ctrl.page
    except RuntimeError:
        return
    if pg is not None:
        pg.update()


def open_confirm_dialog(
    page: ft.Page | None,
    title: str,
    message: str,
    confirm_label: str = "Confirm",
    cancel_label: str = "Cancel",
    is_destructive: bool = False,
    on_confirm: Callable | None = None,
) -> None:
    if page is None:
        return
    accent = COLOR_ERROR if is_destructive else ACCENT_PRIMARY
    icon_name = ft.Icons.WARNING_AMBER_ROUNDED if is_destructive else ft.Icons.HELP_OUTLINE_ROUNDED

    def _handle_cancel(_e: ft.ControlEvent) -> None:
        page.pop_dialog()

    def _handle_confirm(_e: ft.ControlEvent) -> None:
        page.pop_dialog()
        if on_confirm is None:
            return
        if inspect.iscoroutinefunction(on_confirm):
            if hasattr(page, "run_task"):
                page.run_task(on_confirm)
        else:
            res = on_confirm()
            if inspect.isawaitable(res) and hasattr(page, "run_task"):
                async def _await_res() -> None:
                    await res

                page.run_task(_await_res)

    confirm_btn = (
        danger_button(confirm_label, on_click=_handle_confirm)
        if is_destructive
        else primary_button(confirm_label, on_click=_handle_confirm)
    )
    dialog = ft.AlertDialog(
        modal=True,
        scrollable=True,
        bgcolor=BG_SURFACE,
        shape=ft.RoundedRectangleBorder(radius=RADIUS_XL),
        title=ft.Row(
            spacing=10,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Container(
                    width=34,
                    height=34,
                    border_radius=ft.BorderRadius.all(RADIUS_MD),
                    bgcolor=ft.Colors.with_opacity(0.14, accent),
                    alignment=ft.Alignment.CENTER,
                    content=ft.Icon(icon_name, size=18, color=accent),
                ),
                ft.Text(title, size=16, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY, expand=True),
            ],
        ),
        content=ft.Container(
            width=responsive_dialog_width(page, preferred=440),
            padding=ft.Padding.only(top=4),
            content=ft.Text(message, size=13, color=TEXT_SECONDARY),
        ),
        actions_padding=ft.Padding.only(left=20, right=20, bottom=16),
        actions=[ghost_button(cancel_label, on_click=_handle_cancel), confirm_btn],
    )
    page.show_dialog(dialog)
