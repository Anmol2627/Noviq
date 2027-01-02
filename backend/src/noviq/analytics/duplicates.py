"""Read-only duplicate detection for tabular data."""

from itertools import islice
from typing import TypedDict

import pandas as pd

MAX_SAMPLE_ROWS = 10


class DuplicateReport(TypedDict):
    row_count: int
    compared_columns: list[str]
    duplicate_group_count: int
    rows_in_duplicate_groups: int
    extra_copy_count: int
    sample_row_positions: list[int]
    sample_truncated: bool


def _select_columns(frame: pd.DataFrame, subset: list[str]) -> pd.DataFrame:
    if not isinstance(subset, list):
        raise TypeError("subset must be a list of column names.")
    if not subset or any(
        not isinstance(name, str) or not name.strip() for name in subset
    ):
        raise ValueError("Select one or more nonblank column names.")
    if len(set(subset)) != len(subset):
        raise ValueError("Select each column only once.")
    if any(name not in frame.columns for name in subset):
        raise ValueError("A selected column was not found.")

    selected = frame.loc[:, subset]
    if not selected.columns.is_unique:
        raise ValueError("A selected column name is ambiguous.")
    return selected


def duplicate_masks(frame: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """Mark all repeated rows and just the copies after each first occurrence."""
    if not len(frame.columns):
        empty = pd.Series(False, index=frame.index, dtype=bool)
        return empty, empty.copy()
    # Mixed missing markers must compare consistently for one or many columns.
    keys = frame.mask(frame.isna(), pd.NA)
    return keys.duplicated(keep=False), keys.duplicated(keep="first")


def detect_duplicates(
    frame: pd.DataFrame, *, subset: list[str] | None = None
) -> DuplicateReport:
    """Compare all columns or an explicit selection without modifying the frame.

    Ignore index labels. Missing cells match other missing cells in the same
    position. The sample gives zero-based positions of matching rows, including
    first occurrences. A repeated key alone does not prove a duplicate record.
    """
    selected = frame if subset is None else _select_columns(frame, subset)
    matches, extra_copies = duplicate_masks(selected)
    matching_rows = int(matches.sum())
    extras = int(extra_copies.sum())
    positions = (i for i, matched in enumerate(matches) if matched)

    return {
        "row_count": len(frame),
        "compared_columns": [str(name) for name in selected.columns],
        # Removing the extra copies from the count leaves one per repeated group.
        "duplicate_group_count": matching_rows - extras,
        "rows_in_duplicate_groups": matching_rows,
        "extra_copy_count": extras,
        "sample_row_positions": list(islice(positions, MAX_SAMPLE_ROWS)),
        "sample_truncated": matching_rows > MAX_SAMPLE_ROWS,
    }
