"""Read-only descriptions of local datasets."""

from typing import TypedDict

import pandas as pd

MAX_PREVIEW_ROWS = 20
MAX_PREVIEW_COLUMNS = 20
MAX_TEXT_LENGTH = 100


class ColumnInfo(TypedDict):
    name: str
    dtype: str


class DatasetInfo(TypedDict):
    row_count: int
    column_count: int
    columns: list[ColumnInfo]


class DatasetPreview(TypedDict):
    columns: list[str]
    rows: list[list[str | None]]
    rows_truncated: bool
    columns_truncated: bool
    text_truncated: bool


def inspect_dataset(frame: pd.DataFrame) -> DatasetInfo:
    """Report the stored schema in column order without returning cell values."""
    row_count, column_count = frame.shape
    return {
        "row_count": row_count,
        "column_count": column_count,
        "columns": [
            {"name": str(name), "dtype": str(dtype)}
            for name, dtype in frame.dtypes.items()
        ],
    }


def preview_dataset(
    frame: pd.DataFrame, *, max_rows: int = 5, max_columns: int = 10
) -> DatasetPreview:
    """Return a bounded display sample of scalar cells, omitting the index.

    Values are display strings or None. Use the original frame for calculations.
    """
    for name, value, limit in (
        ("max_rows", max_rows, MAX_PREVIEW_ROWS),
        ("max_columns", max_columns, MAX_PREVIEW_COLUMNS),
    ):
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"{name} must be an integer.")
        if not 1 <= value <= limit:
            raise ValueError(f"{name} must be between 1 and {limit}.")

    sample = frame.iloc[:max_rows, :max_columns]
    text_truncated = False

    def display(value: object) -> str:
        nonlocal text_truncated
        text = str(value)
        if len(text) > MAX_TEXT_LENGTH:
            text_truncated = True
            return text[: MAX_TEXT_LENGTH - 1] + "…"
        return text

    # Keep labels separate from values so shortened labels cannot overwrite cells.
    columns = [display(name) for name in sample.columns]
    rows = [
        [None if pd.isna(value) else display(value) for value in record]
        for record in sample.itertuples(index=False, name=None)
    ]
    return {
        "columns": columns,
        "rows": rows,
        "rows_truncated": len(frame) > max_rows,
        "columns_truncated": len(frame.columns) > max_columns,
        "text_truncated": text_truncated,
    }
