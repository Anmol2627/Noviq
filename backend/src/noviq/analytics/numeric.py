"""Validate measurements without modifying the source DataFrame."""

import math
from decimal import Decimal, InvalidOperation

import pandas as pd


class NumericColumnError(ValueError):
    """The requested column cannot be used for numeric analysis."""


def parse_number(raw: object) -> float | None:
    """Return a finite number or None for an unsupported or lossy conversion."""
    try:
        text = str(raw).strip()
        # Python accepts underscores in numeric literals. CSV separators are ambiguous.
        if "_" in text:
            return None
        number = float(text)
        if math.isfinite(number) and Decimal(str(number)) == Decimal(text):
            return number
    except (ValueError, InvalidOperation):
        return None
    return None


def numeric_series(series: pd.Series) -> pd.Series:
    """Validate present measurements while retaining each row and index label."""
    missing = series.isna()
    values = [
        None if absent else parse_number(raw)
        for raw, absent in zip(series, missing, strict=True)
    ]
    converted = pd.Series(values, index=series.index, name=series.name, dtype="Float64")
    invalid = int((converted.isna() & ~missing).sum())
    if invalid:
        raise NumericColumnError(
            f"Invalid or unsupported numeric entries: {invalid} of {series.count()} "
            f"non-missing values. Missing: {missing.sum()}."
        )
    return converted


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

    present = numeric_series(series).dropna()
    if present.empty:
        raise NumericColumnError("Column has no non-missing values.")
    return present.tolist()
