"""Schema and preview contracts for local datasets."""

import json
from pathlib import Path

import pandas as pd
import pytest

from noviq.analytics.csv_loader import load_csv
from noviq.analytics.profiling import inspect_dataset, preview_dataset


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


def test_preview_is_positional_and_json_safe() -> None:
    frame = pd.DataFrame(
        {"code": ["007", "NA", "hidden"], "salary": [30000.0, float("nan"), 0.0]},
        index=[12, 7, 2],
    )
    before = frame.copy(deep=True)

    result = preview_dataset(frame, max_rows=2)

    assert json.loads(json.dumps(result, allow_nan=False)) == {
        "columns": ["code", "salary"],
        "rows": [["007", "30000.0"], ["NA", None]],
        "rows_truncated": True,
        "columns_truncated": False,
        "text_truncated": False,
    }
    pd.testing.assert_frame_equal(frame, before)


def test_default_sample_and_maximum_bounds() -> None:
    frame = pd.DataFrame({f"c{i}": range(20) for i in range(20)})
    sample = preview_dataset(frame)
    assert len(sample["rows"]) == 5
    assert len(sample["columns"]) == 10
    assert sample["rows_truncated"] and sample["columns_truncated"]
    assert sample["rows"][-1][-1] == "4"

    full = preview_dataset(frame, max_rows=20, max_columns=20)
    assert len(full["rows"]) == len(full["columns"]) == 20
    assert not full["rows_truncated"] and not full["columns_truncated"]


def test_long_labels_cannot_overwrite_cells_or_modify_the_source() -> None:
    prefix = "x" * 100
    frame = pd.DataFrame({prefix + "1": [prefix], prefix + "2": ["界" * 101]})
    before = frame.copy(deep=True)

    sample = preview_dataset(frame)

    assert sample["columns"] == ["x" * 99 + "…"] * 2
    assert sample["rows"] == [[prefix, "界" * 99 + "…"]]
    assert sample["text_truncated"]
    pd.testing.assert_frame_equal(frame, before)


def test_empty_filtered_sample_keeps_selected_columns() -> None:
    frame = pd.DataFrame(columns=["id", "name"])
    sample = preview_dataset(frame, max_columns=1)
    assert sample["columns"] == ["id"]
    assert sample["rows"] == []
    assert sample["columns_truncated"] and not sample["rows_truncated"]


@pytest.mark.parametrize("parameter", ["max_rows", "max_columns"])
@pytest.mark.parametrize("value", [True, 1.5, "5", None])
def test_rejects_noninteger_limits(parameter: str, value: object) -> None:
    with pytest.raises(TypeError, match=parameter):
        preview_dataset(pd.DataFrame(), **{parameter: value})


@pytest.mark.parametrize("parameter", ["max_rows", "max_columns"])
@pytest.mark.parametrize("value", [-1, 0, 21])
def test_rejects_out_of_range_limits(parameter: str, value: int) -> None:
    with pytest.raises(ValueError, match=parameter):
        preview_dataset(pd.DataFrame(), **{parameter: value})


def test_csv_to_json_keeps_literal_codes_distinct_from_missing_data(
    tmp_path: Path,
) -> None:
    source = tmp_path / "employees.csv"
    content = (
        b"id,region,salary,note\n"
        b'007,NA,30000,"hidden, note"\n'
        b"008,EU,,hidden\n"
        b"009,EU,50000,hidden\n"
    )
    source.write_bytes(content)
    frame = load_csv(source)
    before = frame.copy(deep=True)

    info = inspect_dataset(frame)
    sample = preview_dataset(frame, max_rows=2, max_columns=3)

    assert info["row_count"] == 3 and info["column_count"] == 4
    assert info["columns"][2] == {"name": "salary", "dtype": "string"}
    assert json.loads(json.dumps(sample, allow_nan=False)) == {
        "columns": ["id", "region", "salary"],
        "rows": [["007", "NA", "30000"], ["008", "EU", None]],
        "rows_truncated": True,
        "columns_truncated": True,
        "text_truncated": False,
    }
    assert source.read_bytes() == content
    pd.testing.assert_frame_equal(frame, before)
