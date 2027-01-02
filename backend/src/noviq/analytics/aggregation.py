"""Read-only comparisons across observed groups of rows."""

import math
import statistics
from typing import Literal, TypedDict, get_args

import pandas as pd
from pandas.api.types import is_bool, is_float, is_integer

from noviq.analytics.numeric import NumericColumnError, numeric_series

MAX_GROUPS = 100

GroupKey = str | int | float | bool | None
Operation = Literal["count", "sum", "mean", "median", "min", "max"]


class GroupResult(TypedDict):
    key: dict[str, GroupKey]
    row_count: int
    count: int
    missing_count: int
    value: int | float | None


class GroupReport(TypedDict):
    group_by: list[str]
    value_column: str | None
    operation: Operation
    row_count: int
    group_count: int
    groups: list[GroupResult]


def _column(frame: pd.DataFrame, name: str) -> pd.Series:
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Choose a nonblank column name.")
    if name not in frame.columns:
        raise ValueError("Column not found.")
    series = frame[name]
    if series.ndim != 1:
        raise ValueError("Column name is ambiguous.")
    return series


def _json_key(value: object) -> GroupKey:
    """Represent nullable and NumPy scalars without merging labels into text."""
    if pd.isna(value):
        return None
    if isinstance(value, str):
        return value
    if is_bool(value):
        return bool(value)
    if is_integer(value):
        return int(value)
    if is_float(value) and math.isfinite(value):
        return float(value)
    raise ValueError("Group keys must be text, finite numbers, booleans or missing.")


def _numeric_result(group: pd.Series, operation: Operation) -> float | None:
    values = group.dropna().tolist()
    if not values:
        return None

    if operation == "sum":
        try:
            return math.fsum(values)
        except OverflowError:
            raise NumericColumnError(
                "Group sum is outside the supported range."
            ) from None
    if operation == "mean":
        return statistics.mean(values)
    if operation == "median":
        # Averaging the middle pair this way avoids overflow for two large values.
        values.sort()
        n = len(values)
        return statistics.mean(values[(n - 1) // 2 : n // 2 + 1])
    if operation == "min":
        return min(values)
    if operation == "max":
        return max(values)
    raise ValueError("Unsupported numeric operation.")


def group_and_aggregate(
    frame: pd.DataFrame,
    group_by: str | list[str],
    value_column: str | None = None,
    operation: Operation = "count",
) -> GroupReport:
    """Summarize each observed key, including missing keys, in first-seen order.

    Count all rows by default or present values when given a measurement.
    Numeric operations require a measurement and return None for empty samples.
    """
    if operation not in get_args(Operation):
        raise ValueError("Unsupported aggregation operation.")
    if operation != "count" and value_column is None:
        raise ValueError("Choose a value column for numeric aggregation.")
    names = [group_by] if isinstance(group_by, str) else group_by
    if not isinstance(names, list) or not names:
        raise ValueError("Choose one or more grouping columns.")
    keys = [_column(frame, name) for name in names]
    if len(set(names)) != len(names):
        raise ValueError("Select each grouping column only once.")

    # An omitted measurement means COUNT(*), including rows with missing keys.
    values = _column(frame, value_column) if value_column is not None else keys[0]
    if operation != "count":
        values = numeric_series(values)
    grouped = values.groupby(keys, sort=False, dropna=False, observed=True)
    if grouped.ngroups > MAX_GROUPS:
        raise ValueError(f"More than {MAX_GROUPS} groups. Filter or use fewer keys.")

    groups: list[GroupResult] = []
    for labels, group in grouped:
        count = len(group) if value_column is None else int(group.count())
        groups.append(
            {
                "key": dict(zip(names, map(_json_key, labels), strict=True)),
                "row_count": len(group),
                "count": count,
                "missing_count": len(group) - count,
                "value": count
                if operation == "count"
                else _numeric_result(group, operation),
            }
        )

    return {
        "group_by": names.copy(),
        "value_column": value_column,
        "operation": operation,
        "row_count": len(frame),
        "group_count": len(groups),
        "groups": groups,
    }
