"""Validate measurements without modifying the source DataFrame."""

import math
from decimal import Decimal, InvalidOperation

import pandas as pd


class NumericColumnError(ValueError):
    """The requested column cannot be used for numeric analysis."""


def numeric_values(frame: pd.DataFrame, column: str) -> list[float]:
    """Return finite measurements in row order, excluding only missing cells.

    Reject the whole selection if conversion would silently discard a present
    value or change its decimal representation on a float round trip.
    """
    if not isinstance(column, str) or not column.strip():
        raise NumericColumnError("Choose a nonblank column name.")
    if column not in frame.columns:
        raise NumericColumnError("Column not found.")
    series = frame[column]
    if not isinstance(series, pd.Series):
        raise NumericColumnError("Column name is ambiguous.")

    present = series.dropna()
    if present.empty:
        raise NumericColumnError("Column has no non-missing values.")

    values: list[float] = []
    for raw in present:
        text = str(raw).strip()
        # Python accepts underscores in numeric literals. CSV separators are ambiguous.
        if "_" in text:
            continue
        try:
            number = float(text)
            if math.isfinite(number) and Decimal(str(number)) == Decimal(text):
                values.append(number)
        except (ValueError, InvalidOperation):
            continue

    invalid = len(present) - len(values)
    if invalid:
        raise NumericColumnError(
            f"Invalid or unsupported numeric entries: {invalid} of {len(present)} "
            f"non-missing values. Missing: {len(series) - len(present)}."
        )
    return values
