"""IQR fences, row positions and read-only outlier reports."""

import json

import pandas as pd
import pytest

from noviq.analytics.numeric import NumericColumnError
from noviq.analytics.outliers import MAX_SAMPLE_ROWS, detect_outliers


def test_strict_fences_and_positions_with_missing_values_and_repeated_labels() -> None:
    # Sorted measurements are 3, 4, 10, 11, 12, 13, 14, 20, 21.
    frame = pd.DataFrame(
        {"minutes": [21, None, 4, 10, 14, 12, 3, 20, 11, 13]},
        index=[7, 3, 5, 1, 7, 2, 7, 4, 5, 8],
        dtype="string",
    )
    before = frame.copy(deep=True)
    report = detect_outliers(frame, "minutes")
    assert json.loads(json.dumps(report, allow_nan=False)) == {
        "column": "minutes",
        "method": "iqr",
        "multiplier": 1.5,
        "row_count": 10,
        "count": 9,
        "missing_count": 1,
        "q1": 10,
        "q3": 14,
        "iqr": 4,
        "lower_fence": 4,
        "upper_fence": 20,
        "below_count": 1,
        "above_count": 1,
        "outlier_count": 2,
        "sample_row_positions": [0, 6],
        "sample_truncated": False,
    }
    pd.testing.assert_frame_equal(frame, before)


def test_decimal_measurements_on_fences_are_not_flagged() -> None:
    frame = pd.DataFrame({"x": ["0.05", "0.2", "0.25", "0.3", "0.45"]})
    report = detect_outliers(frame, "x")
    assert report["lower_fence"] == 0.05 and report["upper_fence"] == 0.45
    assert report["outlier_count"] == 0


@pytest.mark.parametrize("values", [[5], [5, 5], [5, 5, 5, 5, 5]])
def test_constant_data_has_no_flags(values: list[int]) -> None:
    report = detect_outliers(pd.DataFrame({"x": values}), "x")
    assert report["iqr"] == 0
    assert report["lower_fence"] == report["upper_fence"] == 5
    assert report["sample_row_positions"] == []
    assert report["outlier_count"] == 0


def test_zero_iqr_still_flags_departures_from_the_common_value() -> None:
    frame = pd.DataFrame({"x": [-1, 0, 0, 0, 0, 0, 1]})
    report = detect_outliers(frame, "x")
    assert report["iqr"] == 0
    assert report["sample_row_positions"] == [0, 6]


@pytest.mark.parametrize("extra", [0, 1, 20])
def test_sample_limit_does_not_limit_totals(extra: int) -> None:
    n = MAX_SAMPLE_ROWS + extra
    frame = pd.DataFrame({"x": [50] * n + [0] * (4 * n)})
    report = detect_outliers(frame, "x")
    assert report["above_count"] == report["outlier_count"] == n
    assert report["sample_row_positions"] == list(range(MAX_SAMPLE_ROWS))
    assert report["sample_truncated"] is (extra > 0)


@pytest.mark.parametrize("values", [[], [None, None]])
def test_no_measurements_cannot_define_fences(values: list[None]) -> None:
    with pytest.raises(NumericColumnError, match="no non-missing"):
        detect_outliers(pd.DataFrame({"x": values}), "x")


@pytest.mark.parametrize("column", ["x", " ", "unknown"])
def test_rejects_ambiguous_blank_or_unknown_columns(column: str) -> None:
    with pytest.raises(NumericColumnError):
        detect_outliers(pd.DataFrame(columns=["x", "x"]), column)


@pytest.mark.parametrize("invalid", ["private", "inf", "NaN", "9007199254740993"])
def test_no_partial_report_or_cell_disclosure(invalid: str) -> None:
    frame = pd.DataFrame({"x": ["2", invalid, None, "4"]})
    with pytest.raises(NumericColumnError, match="1 of 3") as error:
        detect_outliers(frame, "x")
    assert invalid not in str(error.value)


def test_finite_fences_even_when_variance_would_overflow() -> None:
    frame = pd.DataFrame({"x": [1e308] * 4 + [1.1e308]})
    report = detect_outliers(frame, "x")
    assert report["upper_fence"] == 1e308
    assert report["sample_row_positions"] == [4]
    json.dumps(report, allow_nan=False)


@pytest.mark.parametrize("values", [[-1e308, 1e308], [0, 5e-324]])
def test_unrepresentable_report_numbers_raise(values: list[float]) -> None:
    with pytest.raises(NumericColumnError, match="range"):
        detect_outliers(pd.DataFrame({"x": values}), "x")
