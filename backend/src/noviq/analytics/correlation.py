"""Pearson correlation for two measurements taken on the same rows."""

import math
import statistics
from typing import Literal, TypedDict

import pandas as pd

from noviq.analytics.numeric import NumericColumnError, numeric_column

UndefinedReason = Literal["insufficient_pairs", "constant_input"]


class CorrelationReport(TypedDict):
    method: Literal["pearson"]
    x_column: str
    y_column: str
    row_count: int
    pair_count: int
    excluded_count: int
    coefficient: float | None
    undefined_reason: UndefinedReason | None


def _rescale(values: list[float]) -> list[float]:
    """Keep products in range without changing Pearson's r."""
    # Scale by a power of two before subtraction to handle opposite extremes.
    # Removing a common offset also protects small differences near a large mean.
    _, exponent = math.frexp(max(map(abs, values)))
    offset = math.ldexp(values[0], -exponent)
    return [math.ldexp(value, -exponent) - offset for value in values]


def calculate_correlation(
    frame: pd.DataFrame, x_column: str, y_column: str
) -> CorrelationReport:
    """Validate both columns and use only rows with two present measurements.

    Report an undefined coefficient for insufficient pairs or zero variation.
    Invalid present values raise NumericColumnError even in incomplete rows.
    """
    x = numeric_column(frame, x_column)
    if isinstance(y_column, str) and x_column == y_column:
        raise NumericColumnError("Choose two distinct measurement columns.")
    y = numeric_column(frame, y_column)

    complete = x.notna() & y.notna()
    xs = x[complete].tolist()
    ys = y[complete].tolist()
    coefficient = None
    reason: UndefinedReason | None = None
    if len(xs) < 2:
        reason = "insufficient_pairs"
    elif min(xs) == max(xs) or min(ys) == max(ys):
        reason = "constant_input"
    else:
        r = statistics.correlation(_rescale(xs), _rescale(ys))
        if not math.isfinite(r) or abs(r) > 1 + 1e-12:
            raise NumericColumnError("Correlation is outside the supported range.")
        # Roundoff can put a perfect correlation just outside [-1, 1].
        coefficient = max(-1.0, min(1.0, r))

    return {
        "method": "pearson",
        "x_column": x_column,
        "y_column": y_column,
        "row_count": len(frame),
        "pair_count": len(xs),
        "excluded_count": len(frame) - len(xs),
        "coefficient": coefficient,
        "undefined_reason": reason,
    }
