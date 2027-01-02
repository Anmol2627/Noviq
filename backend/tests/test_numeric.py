"""Numeric selection and conversion policies."""

import pandas as pd
import pytest

from noviq.analytics.numeric import (
    NumericColumnError,
    numeric_column,
    numeric_series,
    numeric_values,
)


def test_numeric_series_preserves_positions_and_repeated_labels() -> None:
    raw = pd.Series([" 2 ", None, "-3e1"], index=[9, 5, 9], dtype="string", name="x")
    expected = pd.Series([2.0, None, -30.0], index=raw.index, dtype="Float64", name="x")
    pd.testing.assert_series_equal(numeric_series(raw), expected)
    pd.testing.assert_series_equal(numeric_column(raw.to_frame(), "x"), expected)
    assert numeric_values(raw.to_frame(), "x") == [2.0, -30.0]


def test_all_missing_series_retains_rows_for_comparisons() -> None:
    series = pd.Series([pd.NA, pd.NA], dtype="string")
    pd.testing.assert_series_equal(numeric_series(series), series.astype("Float64"))


def test_selects_exact_column_and_preserves_the_frame() -> None:
    frame = pd.DataFrame(
        {"id": ["007", "008", "009", "010"], "value": [" -2.5 ", None, "0", "+3e2"]},
        dtype="string",
    )
    before = frame.copy(deep=True)
    assert numeric_values(frame, "value") == [-2.5, 0.0, 300.0]
    pd.testing.assert_frame_equal(frame, before)


def test_native_numbers_and_missing_values() -> None:
    frame = pd.DataFrame({"value": [1.5, float("nan"), 1.5, -2]})
    assert numeric_values(frame, "value") == [1.5, 1.5, -2.0]


def test_bad_measurements_are_counted_without_exposing_values() -> None:
    frame = pd.DataFrame({"value": ["10", "private", None, "NA"]}, dtype="string")
    with pytest.raises(
        NumericColumnError, match="2 of 3 non-missing values. Missing: 1"
    ) as error:
        numeric_values(frame, "value")
    assert "private" not in str(error.value)


@pytest.mark.parametrize(
    "value",
    [
        " ",
        "1_000",
        "1,000",
        "$12",
        "2%",
        True,
        "NaN",
        "-Inf",
        float("inf"),
        "1e999",
        "1e-999",
        "0e999999999999999999999999",
        "9007199254740993",
    ],
)
def test_rejects_ambiguous_nonfinite_or_lossy_conversions(value: object) -> None:
    with pytest.raises(NumericColumnError, match="Invalid"):
        numeric_values(pd.DataFrame({"x": [value]}), "x")


def test_rejects_missing_or_ambiguous_column() -> None:
    frame = pd.DataFrame([[1, 2]], columns=["x", "x"])
    with pytest.raises(NumericColumnError, match="ambiguous"):
        numeric_values(frame, "x")
    with pytest.raises(NumericColumnError, match="not found"):
        numeric_values(frame, "X")
    with pytest.raises(NumericColumnError, match="nonblank"):
        numeric_values(frame, " ")


@pytest.mark.parametrize("values", [[], [None, pd.NA]])
def test_rejects_absent_measurements(values: list[object]) -> None:
    frame = pd.DataFrame({"x": values})
    aligned = numeric_column(frame, "x")
    assert len(aligned) == len(values)
    assert aligned.isna().all()
    with pytest.raises(NumericColumnError, match="no non-missing"):
        numeric_values(frame, "x")
