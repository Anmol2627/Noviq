"""Local Plotly charts backed by Noviq's validated analytics."""

from html import escape

import pandas as pd
import plotly.graph_objects as go

from noviq.analytics.aggregation import Operation, group_and_aggregate

MAX_BARS = 20
MAX_LABEL_LENGTH = 40


def _label(value: object) -> str:
    """Keep dataset text out of markup and reject ambiguous display labels."""
    text = "(missing)" if value is None else str(value)
    if (
        not text.isprintable()
        or not text.strip()
        or text != text.strip()
        or len(text) > MAX_LABEL_LENGTH
    ):
        raise ValueError(
            f"Use printable labels of 1 to {MAX_LABEL_LENGTH} characters "
            "without surrounding whitespace."
        )
    return escape(text, quote=False)


def _display_value(value: float | None) -> str:
    if value is None:
        return "No data"
    return f"{value:,}".removesuffix(".0")


def create_chart(
    frame: pd.DataFrame,
    category: str,
    value_column: str | None = None,
    *,
    operation: Operation = "count",
) -> go.Figure:
    """Compare one aggregate per category in first-seen order.

    Return a figure without opening a browser or writing data to disk.
    Use the same operation and missing-value rules as group_and_aggregate.
    """
    if not isinstance(category, str):
        raise TypeError("Choose one category column.")
    report = group_and_aggregate(frame, category, value_column, operation)
    groups = report["groups"]
    if not 1 <= len(groups) <= MAX_BARS:
        raise ValueError(f"Select between 1 and {MAX_BARS} groups for a bar chart.")

    labels = [_label(group["key"][category]) for group in groups]
    if len(set(labels)) != len(labels):
        raise ValueError("Different categories have the same display label.")
    values = [group["value"] for group in groups]
    if all(value is None for value in values):
        raise ValueError("No measurements to plot.")

    dimension = _label(category)
    metric = "Row count"
    rows = report["row_count"]
    row_label = "1 row" if rows == 1 else f"{rows:,} rows"
    group_label = "1 group" if len(groups) == 1 else f"{len(groups)} groups"
    subtitle = f"Noviq  ·  {row_label}  ·  {group_label}"
    if value_column is not None:
        metric = f"{operation.capitalize()} of {_label(value_column)}"
        missing = sum(group["missing_count"] for group in groups)
        subtitle += f"  ·  {missing:,} missing"
    # Numeric positions keep dates and zero-padded identifiers in source order.
    positions = list(range(len(groups)))
    display = [_display_value(value) for value in values]
    details = [
        [label, text, group["count"], group["row_count"]]
        for label, text, group in zip(labels, display, groups, strict=True)
    ]
    bars = go.Bar(
        orientation="h",
        x=values,
        y=positions,
        name=metric,
        customdata=details,
        hovertemplate=(
            "<b>%{customdata[0]}</b> · %{customdata[1]}<br>"
            "%{customdata[2]} of %{customdata[3]} rows included<extra></extra>"
        ),
        marker_color=[
            "#C45332" if value is not None and value < 0 else "#087F79"
            for value in values
        ],
        marker_cornerradius=4,
    )
    figure = go.Figure(bars)
    height = max(340, 180 + 52 * len(groups))
    right_margin = max(125, 36 + 9 * max(map(len, display)))
    figure.update_layout(
        template="none",
        title={
            "text": f"<b>{metric} by {dimension}</b>",
            "x": 0.04,
            "xanchor": "left",
            "y": 1 - 24 / height,
            "yanchor": "top",
            "font_size": 23,
            "subtitle": {
                "text": subtitle,
                "font": {"size": 14, "color": "#53697B"},
            },
        },
        font={"family": "Segoe UI, Arial, sans-serif", "color": "#173247", "size": 14},
        height=height,
        margin={"l": 40, "r": right_margin, "t": 110, "b": 70},
        bargap=0.42,
        showlegend=False,
        xaxis={
            "title_text": metric,
            "rangemode": "tozero",
            "gridcolor": "#E2EBEF",
            "zerolinecolor": "#91A8B6",
            "tickformat": "~s",
        },
        yaxis={
            "title_text": dimension,
            "fixedrange": True,
            "tickvals": positions,
            "ticktext": labels,
            "range": [len(groups) - 0.5, -0.5],
            "automargin": True,
            "ticklabelstandoff": 10,
            "showgrid": False,
            "zeroline": False,
        },
    )
    # Keep labels visible even for a zero bar or a group without measurements.
    for position, value in enumerate(values):
        figure.add_annotation(
            xref="paper",
            x=1,
            xshift=14,
            xanchor="left",
            y=position,
            text=display[position],
            showarrow=False,
            font_color="#53697B" if value is None else "#173247",
        )
    return figure
