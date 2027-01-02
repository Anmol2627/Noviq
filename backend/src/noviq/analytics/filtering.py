"""Select rows using explicit conditions on a single column."""

import operator as ops
from typing import Literal

import pandas as pd

from noviq.analytics.numeric import numeric_series, parse_number

FilterOperator = Literal[
    "eq", "ne", "gt", "gte", "lt", "lte", "contains", "is_missing", "not_missing"
]

_COMPARISONS = {
    "eq": ops.eq,
    "ne": ops.ne,
    "gt": ops.gt,
    "gte": ops.ge,
    "lt": ops.lt,
    "lte": ops.le,
}


def filter_data(
    frame: pd.DataFrame,
    column: str,
    operator: FilterOperator,
    value: str | float | None = None,
) -> pd.DataFrame:
    """Return a copy of matching rows in source order with original index labels.

    Strings select case-sensitive text matching. Numbers select validated
    numeric comparisons. Missing cells never match ordinary comparisons.
    """
    if not isinstance(column, str) or not column.strip():
        raise ValueError("Choose a nonblank column name.")
    if column not in frame.columns:
        raise ValueError("Column not found.")
    series = frame[column]
    if series.ndim != 1:
        raise ValueError("Column name is ambiguous.")
    if not isinstance(operator, str):
        raise TypeError("Filter operator must be a string.")

    if operator in ("is_missing", "not_missing"):
        if value is not None:
            raise ValueError("Missing-value checks take no comparison value.")
        mask = series.isna() if operator == "is_missing" else series.notna()
    elif operator == "contains":
        if not isinstance(value, str) or not value:
            raise ValueError("contains requires a nonempty string.")
        mask = series.astype("string").str.contains(value, regex=False)
    elif operator in _COMPARISONS:
        compare = _COMPARISONS[operator]
        if isinstance(value, str):
            if operator not in ("eq", "ne"):
                raise ValueError("Ordered comparisons require a numeric value.")
            mask = compare(series.astype("string"), value)
        else:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise TypeError("Expected a text or numeric comparison value.")
            threshold = parse_number(value)
            if threshold is None:
                raise ValueError("Expected a finite, supported numeric value.")
            mask = compare(numeric_series(series), threshold)
    else:
        raise ValueError("Unsupported filter operator.")

    # Unknown comparisons, including "missing != value", must not select a row.
    return frame.loc[mask.fillna(False)].copy()
