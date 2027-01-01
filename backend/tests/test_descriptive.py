"""Known answers for descriptive statistics and exceptional inputs."""

import json
import math

import pandas as pd
import pytest

from noviq.analytics.descriptive import get_statistics
from noviq.analytics.numeric import NumericColumnError


def test_skewed_data_with_duplicates_and_one_missing_value() -> None:
    frame = pd.DataFrame({"x": ["14", "4", None, "6", "2", "4"]}, dtype="string")
    before = frame.copy(deep=True)

    summary = get_statistics(frame, "x")

    # Squared deviations from 6 sum to 88. The sample divisor is 5 - 1.
    assert summary == {
        "column": "x",
        "row_count": 6,
        "count": 5,
        "missing_count": 1,
        "mean": 6,
        "minimum": 2,
        "q1": 4,
        "median": 4,
        "q3": 6,
        "maximum": 14,
        "sample_variance": 22,
        "sample_std_dev": pytest.approx(math.sqrt(22)),
    }
    pd.testing.assert_frame_equal(frame, before)


def test_even_sample_interpolates_quartiles() -> None:
    summary = get_statistics(pd.DataFrame({"x": [-2.5, 9.5, 1.5, 5.5]}), "x")
    assert summary["q1"] == 0.5
    assert summary["median"] == 3.5
    assert summary["q3"] == 6.5
    assert summary["sample_variance"] == pytest.approx(80 / 3)


def test_single_observation_has_undefined_sample_spread() -> None:
    frame = pd.DataFrame({"x": [None, "8"]}, dtype="string")
    summary = json.loads(json.dumps(get_statistics(frame, "x"), allow_nan=False))
    assert summary["count"] == 1
    assert summary["mean"] == summary["median"] == 8
    assert summary["q1"] == summary["q3"] == 8
    assert summary["sample_variance"] is None
    assert summary["sample_std_dev"] is None


def test_repeated_constant_has_zero_spread() -> None:
    summary = get_statistics(pd.DataFrame({"x": ["1e308", "1e308"]}), "x")
    assert summary["mean"] == summary["median"] == 1e308
    assert summary["sample_variance"] == summary["sample_std_dev"] == 0
    json.dumps(summary, allow_nan=False)


@pytest.mark.parametrize("magnitude", ["1e200", "1e-200"])
def test_unrepresentable_variance_fails_instead_of_returning_inf_or_zero(
    magnitude: str,
) -> None:
    with pytest.raises(NumericColumnError, match="variance"):
        get_statistics(pd.DataFrame({"x": ["0", magnitude]}), "x")


def test_invalid_values_prevent_partial_results() -> None:
    with pytest.raises(NumericColumnError, match="1 of 2"):
        get_statistics(pd.DataFrame({"x": ["12", "unknown", None]}), "x")
