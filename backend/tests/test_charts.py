"""Check the plotted values, labels and bounds of grouped charts."""

import json
from html.parser import HTMLParser
from pathlib import Path

import pandas as pd
import pytest

from noviq.analytics.aggregation import Operation, group_and_aggregate
from noviq.analytics.csv_loader import load_csv
from noviq.analytics.filtering import filter_data
from noviq.analytics.numeric import NumericColumnError
from noviq.charts import MAX_BARS, MAX_LABEL_LENGTH, create_chart


def test_default_counts_preserve_category_order_and_literal_identifiers() -> None:
    frame = pd.DataFrame({"code": ["007", "7", None, "007", "NA"]}, dtype="string")
    before = frame.copy(deep=True)
    chart = create_chart(frame, "code")
    spec = json.loads(json.dumps(chart.to_plotly_json(), allow_nan=False))
    (bars,) = spec["data"]
    assert bars["type"] == "bar" and bars["orientation"] == "h"
    assert bars["x"] == [2, 1, 1, 1]
    layout = spec["layout"]
    assert layout["yaxis"]["tickvals"] == bars["y"] == [0, 1, 2, 3]
    assert layout["yaxis"]["ticktext"] == ["007", "7", "(missing)", "NA"]
    assert layout["yaxis"]["range"][0] > layout["yaxis"]["range"][1]
    assert layout["xaxis"]["title"]["text"] == "Row count"
    assert layout["yaxis"]["title"]["text"] == "code"
    assert layout["xaxis"]["rangemode"] == "tozero"
    pd.testing.assert_frame_equal(frame, before)


@pytest.mark.parametrize("operation", ["count", "sum", "mean", "median", "min", "max"])
def test_chart_agrees_with_analytics_and_includes_contributor_counts(
    operation: Operation,
) -> None:
    frame = pd.DataFrame(
        {
            "region": ["B", "A", "B", "C", "B", "D"],
            "sales": ["2", None, "8", "0", None, "-1"],
        },
        index=[4, 4, 2, 1, 1, 7],
        dtype="string",
    )
    report = group_and_aggregate(frame, "region", "sales", operation)
    chart = create_chart(frame, "region", "sales", operation=operation)
    (bars,) = chart.data
    assert list(bars.x) == [group["value"] for group in report["groups"]]
    assert list(chart.layout.yaxis.ticktext) == ["B", "A", "C", "D"]
    assert list(bars.customdata[0][2:]) == [2, 3]
    assert "2 missing" in chart.layout.title.subtitle.text
    assert chart.layout.xaxis.title.text == f"{operation.capitalize()} of sales"
    labels = [item.text for item in chart.layout.annotations]
    assert labels[1] == ("0" if operation == "count" else "No data")
    assert labels[2] == ("1" if operation == "count" else "0")
    if operation == "sum":
        assert labels == ["10", "No data", "0", "-1"]
    json.dumps(chart.to_plotly_json(), allow_nan=False)


def test_chart_limit_never_silently_drops_a_category() -> None:
    frame = pd.DataFrame({"k": range(MAX_BARS + 1)})
    assert len(create_chart(frame.iloc[:-1], "k").data[0].x) == MAX_BARS
    with pytest.raises(ValueError, match="groups"):
        create_chart(frame, "k")


def test_empty_or_unmeasured_chart_is_rejected_but_zero_counts_are_valid() -> None:
    frame = pd.DataFrame({"k": ["A", "B"], "v": [None, None]})
    with pytest.raises(ValueError, match="groups"):
        create_chart(frame.iloc[:0], "k")
    with pytest.raises(ValueError, match="No measurements"):
        create_chart(frame, "k", "v", operation="mean")
    assert list(create_chart(frame, "k", "v").data[0].x) == [0, 0]


@pytest.mark.parametrize(
    "label", ["", " A", "B ", "a\nb", "x" * (MAX_LABEL_LENGTH + 1)]
)
def test_rejects_unreadable_labels(label: str) -> None:
    with pytest.raises(ValueError, match="printable"):
        create_chart(pd.DataFrame({"k": [label]}), "k")


def test_rejects_colliding_display_labels() -> None:
    with pytest.raises(ValueError, match="same display label"):
        create_chart(pd.DataFrame({"k": [None, "(missing)"]}), "k")


def test_rejects_invalid_requests_and_bad_measurements() -> None:
    frame = pd.DataFrame({"k": ["A"], "v": ["private"]})
    with pytest.raises(TypeError, match="one category"):
        create_chart(frame, ["k", "v"])
    with pytest.raises(ValueError, match="not found"):
        create_chart(frame, "unknown")
    with pytest.raises(ValueError, match="operation"):
        create_chart(frame, "k", "v", operation="run")
    with pytest.raises(NumericColumnError) as error:
        create_chart(frame, "k", "v", operation="sum")
    assert "private" not in str(error.value)


def test_labels_are_literal_and_do_not_control_hover_formatting() -> None:
    frame = pd.DataFrame(
        {"<area>": ["<b>North</b>", "A & B", "%{x}"], "cost <tax>": [1, 2, 3]}
    )
    chart = create_chart(frame, "<area>", "cost <tax>", operation="mean")
    assert list(chart.layout.yaxis.ticktext) == [
        "&lt;b&gt;North&lt;/b&gt;",
        "A &amp; B",
        "%{x}",
    ]
    assert chart.layout.yaxis.title.text == "&lt;area&gt;"
    assert chart.layout.xaxis.title.text == "Mean of cost &lt;tax&gt;"
    assert "%{x}" not in chart.data[0].hovertemplate
    assert "<b>North</b>" not in chart.to_html(include_plotlyjs=False)


class _ScriptCheck(HTMLParser):
    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "script":
            assert "src" not in dict(attrs)


def test_filtered_csv_to_standalone_html_contains_only_chart_data(
    tmp_path: Path,
) -> None:
    source = tmp_path / "sales.csv"
    content = (
        b"month,region,net sales,note\nDec,North,4200,internal-only\n"
        b"Nov,Excluded,unknown,\nDec,South,5100,\nDec,West,3600,\n"
        b"Dec,North,2600,\nDec,Central,0,\nDec,Coastal,-850,\nDec,East,,\nDec,South,,\n"
    )
    source.write_bytes(content)
    frame = load_csv(source)
    before = frame.copy(deep=True)
    sales = filter_data(frame, "month", "eq", "Dec")
    chart = create_chart(sales, "region", "net sales", operation="sum")
    spec = json.loads(chart.to_json())
    assert spec["data"][0]["x"] == [6800, 5100, 3600, 0, -850, None]
    assert spec["layout"]["yaxis"]["ticktext"] == [
        "North",
        "South",
        "West",
        "Central",
        "Coastal",
        "East",
    ]
    assert spec["data"][0]["customdata"][1] == ["South", "5,100", 1, 2]
    assert "Excluded" not in chart.to_json()
    output = tmp_path / "sales.html"
    chart.write_html(output, include_plotlyjs=True, auto_open=False)
    html = output.read_text(encoding="utf-8")
    parser = _ScriptCheck()
    parser.feed(html)
    parser.close()
    assert "Plotly.newPlot" in html and "plotly.js v" in html.lower()
    assert "internal-only" not in html
    pd.testing.assert_frame_equal(frame, before)
    assert source.read_bytes() == content
