"""Schema and preview contracts for local datasets."""

import json

import pandas as pd

from noviq.analytics.profiling import inspect_dataset


def test_inspection_preserves_order_and_reports_storage_types() -> None:
    frame = pd.DataFrame(
        {
            "region": pd.Series(["private", "EU"], dtype="string"),
            "id": pd.Series(["007", "009"], dtype="string"),
            "count": pd.Series([3, None], dtype="Int64"),
        }
    )
    before = frame.copy(deep=True)

    info = inspect_dataset(frame)

    assert info == {
        "row_count": 2,
        "column_count": 3,
        "columns": [
            {"name": "region", "dtype": "string"},
            {"name": "id", "dtype": "string"},
            {"name": "count", "dtype": "Int64"},
        ],
    }
    assert "private" not in json.dumps(info, allow_nan=False)
    pd.testing.assert_frame_equal(frame, before)


def test_inspection_preserves_schema_when_no_rows_match() -> None:
    frame = pd.DataFrame({"salary": pd.Series([], dtype="string")})
    assert inspect_dataset(frame) == {
        "row_count": 0,
        "column_count": 1,
        "columns": [{"name": "salary", "dtype": "string"}],
    }
