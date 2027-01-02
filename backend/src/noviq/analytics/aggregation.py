"""Read-only comparisons across observed groups of rows."""

import math
from typing import TypedDict

import pandas as pd
from pandas.api.types import is_bool, is_float, is_integer

MAX_GROUPS = 100

GroupKey = str | int | float | bool | None


class GroupResult(TypedDict):
    key: dict[str, GroupKey]
    row_count: int
    count: int
    missing_count: int
    value: int


class GroupReport(TypedDict):
    group_by: list[str]
    value_column: str | None
    operation: str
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


def group_and_aggregate(
    frame: pd.DataFrame,
    group_by: str | list[str],
    value_column: str | None = None,
) -> GroupReport:
    """Count rows or present values for each key, retaining missing keys."""
    names = [group_by] if isinstance(group_by, str) else group_by
    if not isinstance(names, list) or not names:
        raise ValueError("Choose one or more grouping columns.")
    keys = [_column(frame, name) for name in names]
    if len(set(names)) != len(names):
        raise ValueError("Select each grouping column only once.")

    # An omitted measurement means COUNT(*), including rows with missing keys.
    values = _column(frame, value_column) if value_column is not None else keys[0]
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
                "value": count,
            }
        )

    return {
        "group_by": names.copy(),
        "value_column": value_column,
        "operation": "count",
        "row_count": len(frame),
        "group_count": len(groups),
        "groups": groups,
    }
