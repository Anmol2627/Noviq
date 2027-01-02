"""Missing-value report semantics and data preservation."""

import json

import pandas as pd
import pytest

from noviq.analytics.missing_values import check_missing_values


def test_distinguishes_missing_cells_from_affected_rows() -> None:
    frame = pd.DataFrame(
        {
            "salary": [None, 0, 100, None],
            "region": ["private", "NA", "NULL", " "],
            "department": [pd.NA, "sales", "sales", "sales"],
        },
        index=[10, 10, 30, 40],
    )
    before = frame.copy(deep=True)

    report = check_missing_values(frame)

    assert json.loads(json.dumps(report, allow_nan=False)) == {
        "row_count": 4,
        "rows_with_missing": 2,
        "missing_cell_count": 3,
        "columns": [
            {"name": "salary", "missing_count": 2, "missing_percentage": 50.0},
            {"name": "region", "missing_count": 0, "missing_percentage": 0.0},
            {"name": "department", "missing_count": 1, "missing_percentage": 25.0},
        ],
    }
    pd.testing.assert_frame_equal(frame, before)


def test_counts_missing_markers_across_dtypes_without_guessing_from_values() -> None:
    frame = pd.DataFrame(
        {
            "text": pd.Series(["", "NaN", pd.NA], dtype="string"),
            "score": [float("nan"), float("inf"), 0.0],
            "active": pd.Series([True, pd.NA, False], dtype="boolean"),
            "date": [pd.NaT, pd.NaT, pd.NaT],
        }
    )
    report = check_missing_values(frame)
    assert report["rows_with_missing"] == 3
    assert report["missing_cell_count"] == 6
    assert [item["missing_count"] for item in report["columns"]] == [1, 1, 1, 3]
    assert [item["missing_percentage"] for item in report["columns"]] == pytest.approx(
        [100 / 3, 100 / 3, 100 / 3, 100]
    )


def test_empty_filter_keeps_schema_and_undefined_percentages() -> None:
    frame = pd.DataFrame({"id": [1], "score": [None]}).iloc[:0]
    report = check_missing_values(frame)
    assert json.loads(json.dumps(report, allow_nan=False)) == {
        "row_count": 0,
        "rows_with_missing": 0,
        "missing_cell_count": 0,
        "columns": [
            {"name": "id", "missing_count": 0, "missing_percentage": None},
            {"name": "score", "missing_count": 0, "missing_percentage": None},
        ],
    }


@pytest.mark.parametrize("size", [0, 3])
def test_no_columns(size: int) -> None:
    assert check_missing_values(pd.DataFrame(index=range(size))) == {
        "row_count": size,
        "rows_with_missing": 0,
        "missing_cell_count": 0,
        "columns": [],
    }


def test_complete_table_includes_every_column_in_order() -> None:
    frame = pd.DataFrame([[0, False, "NA"]], columns=["b", "a", "b"])
    report = check_missing_values(frame)
    assert report["missing_cell_count"] == report["rows_with_missing"] == 0
    assert [item["name"] for item in report["columns"]] == ["b", "a", "b"]
    assert all(item["missing_percentage"] == 0 for item in report["columns"])
