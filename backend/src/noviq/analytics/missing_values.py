"""Read-only missing-value counts for a complete DataFrame."""

from typing import TypedDict

import pandas as pd


class ColumnMissingness(TypedDict):
    name: str
    missing_count: int
    missing_percentage: float | None


class MissingValueReport(TypedDict):
    row_count: int
    rows_with_missing: int
    missing_cell_count: int
    columns: list[ColumnMissingness]


def check_missing_values(frame: pd.DataFrame) -> MissingValueReport:
    """Count Pandas missing markers without interpreting text or filling gaps.

    Each column uses all rows as its denominator. With no rows, percentages
    are undefined and serialize as JSON null. Column order is preserved.
    """
    row_count = len(frame)
    missing = frame.isna()
    counts = missing.sum(axis=0)

    columns: list[ColumnMissingness] = []
    for name, count in counts.items():
        missing_count = int(count)
        percentage = 100 * missing_count / row_count if row_count else None
        columns.append(
            {
                "name": str(name),
                "missing_count": missing_count,
                "missing_percentage": percentage,
            }
        )

    return {
        "row_count": row_count,
        "rows_with_missing": int(missing.any(axis=1).sum()),
        "missing_cell_count": int(counts.sum()),
        "columns": columns,
    }
