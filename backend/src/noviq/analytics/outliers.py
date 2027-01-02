"""Read-only screening for potential outliers in a single measurement."""

import math
from decimal import Decimal
from typing import Literal, TypedDict

import pandas as pd

from noviq.analytics.descriptive import inclusive_quartiles
from noviq.analytics.numeric import NumericColumnError, numeric_column

IQR_MULTIPLIER = Decimal("1.5")
MAX_SAMPLE_ROWS = 10


class OutlierReport(TypedDict):
    column: str
    method: Literal["iqr"]
    multiplier: float
    row_count: int
    count: int
    missing_count: int
    q1: float
    q3: float
    iqr: float
    lower_fence: float
    upper_fence: float
    below_count: int
    above_count: int
    outlier_count: int
    sample_row_positions: list[int]
    sample_truncated: bool


def _report_number(value: Decimal) -> float:
    """Avoid emitting infinity or silently rounding a nonzero result to zero."""
    number = float(value)
    if not math.isfinite(number) or (number == 0 and value != 0):
        raise NumericColumnError("IQR calculation is outside the supported range.")
    return number


def detect_outliers(frame: pd.DataFrame, column: str) -> OutlierReport:
    """Flag measurements strictly outside the 1.5 IQR fences without editing rows.

    Only present values contribute to quartiles. Sample positions are zero-based
    in the input frame, including gaps and independent of index labels.
    """
    series = numeric_column(frame, column)
    present = series.dropna().tolist()
    q1, _, q3 = inclusive_quartiles(present)
    iqr = q3 - q1
    lower = q1 - IQR_MULTIPLIER * iqr
    upper = q3 + IQR_MULTIPLIER * iqr

    below = above = 0
    positions: list[int] = []
    for position, value in enumerate(series):
        if pd.isna(value):
            continue
        measurement = Decimal(str(value))
        if measurement < lower:
            below += 1
        elif measurement > upper:
            above += 1
        else:
            continue
        if len(positions) < MAX_SAMPLE_ROWS:
            positions.append(position)

    return {
        "column": column,
        "method": "iqr",
        "multiplier": float(IQR_MULTIPLIER),
        "row_count": len(frame),
        "count": len(present),
        "missing_count": len(frame) - len(present),
        "q1": _report_number(q1),
        "q3": _report_number(q3),
        "iqr": _report_number(iqr),
        "lower_fence": _report_number(lower),
        "upper_fence": _report_number(upper),
        "below_count": below,
        "above_count": above,
        "outlier_count": below + above,
        "sample_row_positions": positions,
        "sample_truncated": below + above > len(positions),
    }
