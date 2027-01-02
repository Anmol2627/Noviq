"""Grouped results, key handling and input validation."""

import json

import pandas as pd
import pytest

from noviq.analytics.aggregation import MAX_GROUPS, Operation, group_and_aggregate
from noviq.analytics.numeric import NumericColumnError


def test_row_counts_include_missing_keys_in_first_seen_order() -> None:
    frame = pd.DataFrame({"zone": ["West", None, "NA", "West", None]}, dtype="string")
    report = group_and_aggregate(frame, "zone")
    assert json.loads(json.dumps(report, allow_nan=False)) == {
        "group_by": ["zone"],
        "value_column": None,
        "operation": "count",
        "row_count": 5,
        "group_count": 3,
        "groups": [
            {
                "key": {"zone": "West"},
                "row_count": 2,
                "count": 2,
                "missing_count": 0,
                "value": 2,
            },
            {
                "key": {"zone": None},
                "row_count": 2,
                "count": 2,
                "missing_count": 0,
                "value": 2,
            },
            {
                "key": {"zone": "NA"},
                "row_count": 1,
                "count": 1,
                "missing_count": 0,
                "value": 1,
            },
        ],
    }


def test_count_present_text_by_multiple_keys_with_repeated_index() -> None:
    frame = pd.DataFrame(
        {
            "team": ["B", "A", "B", "B", "B"],
            "zone": ["EU", None, "EU", None, "EU"],
            "note": ["x", None, None, " ", "NA"],
        },
        index=[5, 5, 1, 5, 3],
        dtype="string",
    )
    before = frame.copy(deep=True)
    report = group_and_aggregate(frame, ["zone", "team"], "note")
    groups = report["groups"]
    assert [g["key"] for g in groups] == [
        {"zone": "EU", "team": "B"},
        {"zone": None, "team": "A"},
        {"zone": None, "team": "B"},
    ]
    assert [g["row_count"] for g in groups] == [3, 1, 1]
    assert [g["value"] for g in groups] == [2, 0, 1]
    assert [g["missing_count"] for g in groups] == [1, 1, 0]
    pd.testing.assert_frame_equal(frame, before)


def test_empty_table_and_unused_categories_have_no_phantom_groups() -> None:
    frame = pd.DataFrame({"k": pd.Categorical(["A"], categories=["B", "A"])})
    assert group_and_aggregate(frame, "k")["group_count"] == 1
    empty = group_and_aggregate(frame.iloc[:0], "k")
    assert empty["row_count"] == empty["group_count"] == 0
    assert empty["groups"] == []


@pytest.mark.parametrize("dtype", ["Int64", "Float64", "boolean"])
def test_nullable_keys_are_json_compatible(dtype: str) -> None:
    frame = pd.DataFrame({"k": pd.Series([1, None, 0], dtype=dtype)})
    report = group_and_aggregate(frame, "k")
    keys = [group["key"]["k"] for group in report["groups"]]
    assert keys == [1, None, 0]
    json.dumps(report, allow_nan=False)


@pytest.mark.parametrize("keys", [[], [" "], ["k", "k"], "unknown", ["k", "unknown"]])
def test_rejects_invalid_grouping_columns(keys: str | list[str]) -> None:
    with pytest.raises(ValueError):
        group_and_aggregate(pd.DataFrame(columns=["k"]), keys)


def test_rejects_ambiguous_or_unknown_measurements() -> None:
    frame = pd.DataFrame(columns=["k", "v", "v"])
    with pytest.raises(ValueError, match="ambiguous"):
        group_and_aggregate(frame, "k", "v")
    with pytest.raises(ValueError, match="not found"):
        group_and_aggregate(frame, "k", "unknown")


def test_group_limit_never_silently_truncates() -> None:
    frame = pd.DataFrame({"k": range(MAX_GROUPS + 1)})
    assert group_and_aggregate(frame.iloc[:-1], "k")["group_count"] == MAX_GROUPS
    with pytest.raises(ValueError, match="groups"):
        group_and_aggregate(frame, "k")


@pytest.mark.parametrize(
    ("operation", "expected"),
    [("sum", 15.0), ("mean", 5.0), ("median", 4.5), ("min", -2.0), ("max", 12.5)],
)
def test_measurements_keep_zero_and_missing_groups_distinct(
    operation: Operation, expected: float
) -> None:
    frame = pd.DataFrame(
        {
            "zone": ["B", None, "B", "A", "B", "B", None],
            "sales": ["12.5", None, "-2", "0", None, " 4.5 ", None],
        },
        index=[4, 4, 2, 9, 8, 8, 2],
        dtype="string",
    )
    before = frame.copy(deep=True)
    report = group_and_aggregate(frame, "zone", "sales", operation)
    assert report["operation"] == operation
    assert report["value_column"] == "sales"
    first, missing, zero = report["groups"]
    assert first == {
        "key": {"zone": "B"},
        "row_count": 4,
        "count": 3,
        "missing_count": 1,
        "value": expected,
    }
    assert missing == {
        "key": {"zone": None},
        "row_count": 2,
        "count": 0,
        "missing_count": 2,
        "value": None,
    }
    assert zero["count"] == 1 and zero["value"] == 0
    json.dumps(report, allow_nan=False)
    pd.testing.assert_frame_equal(frame, before)


def test_even_median_and_mean_avoid_overflow() -> None:
    frame = pd.DataFrame({"k": [1, 1, 2, 2], "v": [1e308, 1e308, 6.0, -2.0]})
    for operation in ("median", "mean"):
        report = group_and_aggregate(frame, "k", "v", operation)
        assert [g["value"] for g in report["groups"]] == [1e308, 2.0]
    with pytest.raises(NumericColumnError, match="sum"):
        group_and_aggregate(frame, "k", "v", "sum")


@pytest.mark.parametrize("invalid", ["private text", "NaN", "inf", "9007199254740993"])
def test_invalid_present_value_rejects_whole_numeric_report(invalid: str) -> None:
    frame = pd.DataFrame({"k": ["A", "B", "B"], "v": ["2", None, invalid]})
    with pytest.raises(NumericColumnError, match="1 of 2") as error:
        group_and_aggregate(frame, "k", "v", "mean")
    assert invalid not in str(error.value)


def test_requires_known_operation_and_measurement() -> None:
    frame = pd.DataFrame({"k": [1]})
    with pytest.raises(ValueError, match="operation"):
        group_and_aggregate(frame, "k", "k", "apply")
    with pytest.raises(ValueError, match="value column"):
        group_and_aggregate(frame, "k", operation="max")


def test_nonfinite_keys_cannot_enter_report() -> None:
    with pytest.raises(ValueError, match="finite"):
        group_and_aggregate(pd.DataFrame({"k": [float("inf")]}), "k")
