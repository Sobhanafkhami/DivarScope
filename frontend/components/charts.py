"""Chart components backed by flet_charts for Dashboard and Analytics screens."""

from __future__ import annotations

import flet as ft
import flet_charts as fc

from frontend.components.ui_kit import build_empty_state, build_section_card
from frontend.theme.tokens import (
    ACCENT_CYAN,
    ACCENT_PRIMARY,
    BG_ELEVATED,
    BG_SURFACE,
    BORDER_DEFAULT,
    BORDER_SUBTLE,
    CHART_PALETTE,
    RADIUS_MD,
    RADIUS_SM,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    format_int,
)


def _empty_chart(
    title: str,
    note: str = "Run a keyword search to start seeing trends here.",
    subtitle: str | None = None,
    col: dict | int | None = None,
) -> ft.Container:
    return build_section_card(
        title=title,
        subtitle=subtitle,
        col=col,
        expand=True if col is None else None,
        content=build_empty_state(
            title="No chart data yet",
            description=note,
            icon=ft.Icons.BAR_CHART_ROUNDED,
            height=210,
        ),
    )


def build_bar_chart_card(
    title: str,
    labels: list[str],
    values: list[int],
    bar_color: str = ACCENT_PRIMARY,
    *,
    subtitle: str | None = None,
    tooltip_extras: list[str] | None = None,
    col: dict | int | None = None,
) -> ft.Container:
    if not labels or not values or all(v == 0 for v in values):
        return _empty_chart(title, subtitle=subtitle, col=col)

    max_y = max(values) * 1.22
    groups: list[fc.BarChartGroup] = []
    for idx, val in enumerate(values):
        extra = (
            f"\n{tooltip_extras[idx]}"
            if tooltip_extras and idx < len(tooltip_extras) and tooltip_extras[idx]
            else ""
        )
        groups.append(
            fc.BarChartGroup(
                x=idx,
                rods=[
                    fc.BarChartRod(
                        from_y=0,
                        to_y=val,
                        width=20,
                        color=bar_color,
                        bg_from_y=0,
                        bg_to_y=max_y,
                        bgcolor=ft.Colors.with_opacity(0.06, TEXT_SECONDARY),
                        border_radius=ft.BorderRadius.only(top_left=6, top_right=6),
                        tooltip=fc.BarChartRodTooltip(
                            text=f"{labels[idx]}\n{val:,} ads{extra}",
                            text_style=ft.TextStyle(color=TEXT_PRIMARY, size=11, weight=ft.FontWeight.W_500),
                        ),
                    )
                ],
            )
        )

    axis_labels = [
        fc.ChartAxisLabel(
            value=idx,
            label=ft.Container(
                padding=ft.Padding.only(top=6),
                content=ft.Text(
                    lbl[:10] + ("…" if len(lbl) > 10 else ""),
                    size=10,
                    color=TEXT_SECONDARY,
                    tooltip=lbl,
                ),
            ),
        )
        for idx, lbl in enumerate(labels)
    ]

    chart = fc.BarChart(
        groups=groups,
        max_y=max_y,
        interactive=True,
        tooltip=fc.BarChartTooltip(
            bgcolor=BG_ELEVATED,
            border_radius=ft.BorderRadius.all(RADIUS_MD),
            border_side=ft.BorderSide(1, BORDER_DEFAULT),
            fit_inside_horizontally=True,
            fit_inside_vertically=True,
        ),
        horizontal_grid_lines=fc.ChartGridLines(color=BORDER_SUBTLE, width=1, dash_pattern=[4, 4]),
        border=ft.Border.only(bottom=ft.BorderSide(1, BORDER_DEFAULT)),
        top_axis=fc.ChartAxis(show_labels=False),
        right_axis=fc.ChartAxis(show_labels=False),
        bottom_axis=fc.ChartAxis(labels=axis_labels, label_size=30),
        left_axis=fc.ChartAxis(label_size=38),
        expand=True,
    )
    return build_section_card(
        title=title,
        subtitle=subtitle,
        col=col,
        expand=True if col is None else None,
        content=ft.Container(content=chart, height=214, padding=ft.Padding.only(top=6, right=8)),
    )


def build_line_chart_card(
    title: str,
    points_data: list[dict],
    *,
    subtitle: str | None = None,
    col: dict | int | None = None,
) -> ft.Container:
    if not points_data:
        return _empty_chart(title, subtitle=subtitle, col=col)

    pts = [
        fc.LineChartDataPoint(
            x=idx,
            y=int(item["count"]),
            tooltip=fc.LineChartDataPointTooltip(
                text=f"{item['date']}\n{int(item['count']):,} listings",
                text_style=ft.TextStyle(color=TEXT_PRIMARY, size=11, weight=ft.FontWeight.W_500),
            ),
        )
        for idx, item in enumerate(points_data)
    ]
    max_val = max(int(item["count"]) for item in points_data)
    max_y = max(4.0, max_val * 1.25)

    x_labels = [
        fc.ChartAxisLabel(
            value=idx,
            label=ft.Container(
                padding=ft.Padding.only(top=6),
                content=ft.Text(str(item["date"])[-5:], size=10, color=TEXT_SECONDARY),
            ),
        )
        for idx, item in enumerate(points_data)
    ]

    chart = fc.LineChart(
        data_series=[
            fc.LineChartData(
                points=pts,
                stroke_width=2.5,
                curved=len(pts) > 2,
                prevent_curve_over_shooting=True,
                rounded_stroke_cap=True,
                color=ACCENT_CYAN,
                below_line_gradient=ft.LinearGradient(
                    begin=ft.Alignment.TOP_CENTER,
                    end=ft.Alignment.BOTTOM_CENTER,
                    colors=[
                        ft.Colors.with_opacity(0.22, ACCENT_CYAN),
                        ft.Colors.with_opacity(0.0, ACCENT_CYAN),
                    ],
                ),
                point=fc.ChartCirclePoint(
                    color=ACCENT_CYAN, radius=4, stroke_color=BG_SURFACE, stroke_width=2
                ),
            )
        ],
        tooltip=fc.LineChartTooltip(
            bgcolor=BG_ELEVATED,
            border_radius=ft.BorderRadius.all(RADIUS_MD),
            border_side=ft.BorderSide(1, BORDER_DEFAULT),
            fit_inside_horizontally=True,
            fit_inside_vertically=True,
        ),
        horizontal_grid_lines=fc.ChartGridLines(color=BORDER_SUBTLE, width=1, dash_pattern=[4, 4]),
        min_y=0,
        max_y=max_y,
        min_x=0,
        max_x=max(1, len(pts) - 1),
        border=ft.Border.only(bottom=ft.BorderSide(1, BORDER_DEFAULT)),
        top_axis=fc.ChartAxis(show_labels=False),
        right_axis=fc.ChartAxis(show_labels=False),
        bottom_axis=fc.ChartAxis(labels=x_labels, label_size=28),
        left_axis=fc.ChartAxis(label_size=38),
        expand=True,
    )
    return build_section_card(
        title=title,
        subtitle=subtitle,
        col=col,
        expand=True if col is None else None,
        content=ft.Container(content=chart, height=214, padding=ft.Padding.only(top=6, right=12)),
    )


def build_donut_chart_card(
    title: str,
    slices: list[tuple[str, int]],
    *,
    subtitle: str | None = None,
    center_label: str = "records",
    col: dict | int | None = None,
) -> ft.Container:
    total = sum(cnt for _lbl, cnt in slices)
    if total == 0:
        return _empty_chart(title, subtitle=subtitle, col=col)

    sections: list[fc.PieChartSection] = []
    legend_rows: list[ft.Control] = []
    for idx, (label, cnt) in enumerate(slices[:6]):
        color = CHART_PALETTE[idx % len(CHART_PALETTE)]
        pct = round((cnt / total) * 100) if total else 0
        if cnt > 0:
            sections.append(
                fc.PieChartSection(
                    value=cnt,
                    title=f"{pct}%" if pct >= 8 else "",
                    radius=24,
                    color=color,
                    title_style=ft.TextStyle(size=10, color=TEXT_PRIMARY, weight=ft.FontWeight.BOLD),
                )
            )
        legend_rows.append(
            ft.Container(
                padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                border_radius=ft.BorderRadius.all(RADIUS_MD),
                bgcolor=BG_ELEVATED,
                border=ft.Border.all(1, BORDER_SUBTLE),
                content=ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    spacing=10,
                    controls=[
                        ft.Row(
                            spacing=8,
                            expand=True,
                            controls=[
                                ft.Container(
                                    width=9,
                                    height=9,
                                    bgcolor=color,
                                    border_radius=ft.BorderRadius.all(RADIUS_SM),
                                ),
                                ft.Text(
                                    label,
                                    size=12,
                                    color=TEXT_PRIMARY,
                                    overflow=ft.TextOverflow.ELLIPSIS,
                                    max_lines=1,
                                    expand=True,
                                ),
                            ],
                        ),
                        ft.Text(f"{format_int(cnt)} ({pct}%)", size=11, color=TEXT_SECONDARY),
                    ],
                ),
            )
        )

    donut = ft.Container(
        width=148,
        height=148,
        content=ft.Stack(
            controls=[
                fc.PieChart(sections=sections, center_space_radius=35, sections_space=2),
                ft.Container(
                    alignment=ft.Alignment.CENTER,
                    content=ft.Column(
                        alignment=ft.MainAxisAlignment.CENTER,
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=1,
                        controls=[
                            ft.Text(format_int(total), size=17, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                            ft.Text(center_label, size=10, color=TEXT_MUTED),
                        ],
                    ),
                ),
            ]
        ),
    )

    return build_section_card(
        title=title,
        subtitle=subtitle,
        col=col,
        expand=True if col is None else None,
        content=ft.Container(
            min_height=214,
            alignment=ft.Alignment.CENTER,
            content=ft.ResponsiveRow(
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=14,
                run_spacing=12,
                controls=[
                    ft.Container(
                        col={"xs": 12, "sm": 5},
                        alignment=ft.Alignment.CENTER,
                        content=donut,
                    ),
                    ft.Column(
                        col={"xs": 12, "sm": 7},
                        spacing=6,
                        alignment=ft.MainAxisAlignment.CENTER,
                        scroll=ft.ScrollMode.AUTO,
                        controls=legend_rows,
                    ),
                ],
            ),
        ),
    )
