"""Descriptive statistics for a single selected measurement."""

import math
import statistics
from typing import TypedDict

import pandas as pd

from noviq.analytics.numeric import NumericColumnError, numeric_values


class NumericSummary(TypedDict):
    column: str
    row_count: int
    count: int
    missing_count: int
    mean: float
    minimum: float
    q1: float
    median: float
    q3: float
    maximum: float
    sample_variance: float | None
    sample_std_dev: float | None


def get_statistics(frame: pd.DataFrame, column: str) -> NumericSummary:
    """Summarize all present values using inclusive quartiles and sample variance.

    A single observation has well-defined quartiles but no sample variance.
    Invalid input or unrepresentable spread raises NumericColumnError.
    """
    values = numeric_values(frame, column)
    count = len(values)
    minimum, maximum = min(values), max(values)

    if minimum == maximum:
        q1 = median = q3 = minimum
        variance = 0.0 if count > 1 else None
    else:
        # Distinct observations must have positive variance, even at tiny scales.
        try:
            variance = statistics.variance(values)
        except OverflowError:
            raise NumericColumnError("Sample variance is too large.") from None
        if not math.isfinite(variance) or variance == 0:
            raise NumericColumnError("Sample variance is outside the supported range.")
        q1, median, q3 = statistics.quantiles(values, n=4, method="inclusive")

    return {
        "column": column,
        "row_count": len(frame),
        "count": count,
        "missing_count": len(frame) - count,
        "mean": statistics.mean(values),
        "minimum": minimum,
        "q1": q1,
        "median": median,
        "q3": q3,
        "maximum": maximum,
        "sample_variance": variance,
        "sample_std_dev": math.sqrt(variance) if variance is not None else None,
    }
