"""Read-only descriptions of local datasets."""

from typing import TypedDict

import pandas as pd


class ColumnInfo(TypedDict):
    name: str
    dtype: str


class DatasetInfo(TypedDict):
    row_count: int
    column_count: int
    columns: list[ColumnInfo]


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
