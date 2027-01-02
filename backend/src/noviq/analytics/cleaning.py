"""Describe the impact of a proposed cleaning operation without applying it."""

from itertools import islice
from typing import Literal, TypedDict, get_args

import pandas as pd

from noviq.analytics.duplicates import duplicate_masks
from noviq.analytics.profiling import MAX_TEXT_LENGTH

MAX_SAMPLE_ROWS = 10
CleaningOperation = Literal[
    "drop_duplicates", "drop_missing", "fill_missing", "trim_whitespace"
]


class RowRemoval(TypedDict):
    row_position: int


class CellEdit(TypedDict):
    row_position: int
    before: str | None
    after: str


class CleaningPreview(TypedDict):
    operation: CleaningOperation
    column: str | None
    applied: Literal[False]
    row_count_before: int
    row_count_after: int
    affected_row_count: int
    sample: list[RowRemoval | CellEdit]
    sample_truncated: bool
    text_truncated: bool


def _select_column(frame: pd.DataFrame, column: str | None) -> pd.Series:
    if (
        not isinstance(column, str)
        or not column.strip()
        or len(column) > MAX_TEXT_LENGTH
    ):
        raise ValueError(
            f"Choose a nonblank column of at most {MAX_TEXT_LENGTH} characters."
        )
    if column not in frame.columns:
        raise ValueError("Column not found.")
    series = frame[column]
    if series.ndim != 1:
        raise ValueError("Column name is ambiguous.")
    return series


def _preview_edits(
    series: pd.Series, operation: CleaningOperation, replacement: str | None
) -> tuple[pd.Series, pd.Series]:
    if not pd.api.types.is_string_dtype(series.dtype) or not all(
        isinstance(value, str) for value in series.dropna()
    ):
        raise ValueError("Text edits require a text column.")
    text = series.astype("string")
    if operation == "fill_missing":
        if (
            not isinstance(replacement, str)
            or not replacement.strip()
            or len(replacement) > MAX_TEXT_LENGTH
        ):
            raise ValueError(
                f"Provide nonblank replacement text of at most {MAX_TEXT_LENGTH} characters."
            )
        return text.isna(), text.fillna(replacement)
    trimmed = text.str.strip()
    return text.ne(trimmed).fillna(False), trimmed


def preview_cleaning(
    frame: pd.DataFrame,
    operation: CleaningOperation,
    *,
    column: str | None = None,
    replacement: str | None = None,
) -> CleaningPreview:
    """Preview one operation on the current table. No changes are applied.

    Drop duplicates keeps the first full row. Other operations target one column.
    Positions are zero-based in the current frame, independent of index labels.
    """
    if not isinstance(operation, str) or operation not in get_args(CleaningOperation):
        raise ValueError("Unsupported cleaning operation.")
    if operation != "fill_missing" and replacement is not None:
        raise ValueError("Only fill_missing accepts a replacement.")

    proposed = None
    if operation == "drop_duplicates":
        if column is not None:
            raise ValueError("Duplicate removal compares full rows. Omit column.")
        _, affected = duplicate_masks(frame)
    else:
        series = _select_column(frame, column)
        if operation == "drop_missing":
            affected = series.isna()
        else:
            affected, proposed = _preview_edits(series, operation, replacement)

    count = int(affected.sum())
    positions = (i for i, changed in enumerate(affected) if changed)
    sample: list[RowRemoval | CellEdit] = []
    text_truncated = False

    def display(text: str) -> str:
        nonlocal text_truncated
        if len(text) > MAX_TEXT_LENGTH:
            text_truncated = True
            return text[: MAX_TEXT_LENGTH - 1] + "…"
        return text

    for pos in islice(positions, MAX_SAMPLE_ROWS):
        if proposed is None:
            sample.append({"row_position": pos})
        else:
            previous = series.iloc[pos]
            sample.append(
                {
                    "row_position": pos,
                    "before": None if pd.isna(previous) else display(previous),
                    "after": display(proposed.iloc[pos]),
                }
            )

    return {
        "operation": operation,
        "column": column,
        "applied": False,
        "row_count_before": len(frame),
        "row_count_after": len(frame) - count if proposed is None else len(frame),
        "affected_row_count": count,
        "sample": sample,
        "sample_truncated": count > len(sample),
        "text_truncated": text_truncated,
    }
