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


def detect_duplicates(frame: pd.DataFrame) -> DuplicateReport:
    """Compare full rows, ignoring index labels and preserving the source.

    Missing cells match other missing cells in the same position. The sample
    gives zero-based positions of matching rows, including first occurrences.
    """
    # Mixed missing markers in an object column can compare differently when
    # Pandas switches between single-column and multi-column matching.
    keys = frame.mask(frame.isna(), pd.NA)
    matches = keys.duplicated(keep=False)
    matching_rows = int(matches.sum())
    extras = int(keys.duplicated(keep="first").sum())
    positions = (i for i, matched in enumerate(matches) if matched)

    return {
        "row_count": len(frame),
        "compared_columns": [str(name) for name in keys.columns],
        # Removing the extra copies from the count leaves one per repeated group.
        "duplicate_group_count": matching_rows - extras,
        "rows_in_duplicate_groups": matching_rows,
        "extra_copy_count": extras,
        "sample_row_positions": list(islice(positions, MAX_SAMPLE_ROWS)),
        "sample_truncated": matching_rows > MAX_SAMPLE_ROWS,
    }
