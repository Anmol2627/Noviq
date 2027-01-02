"""IQR fences, row positions and read-only outlier reports."""

import json
from pathlib import Path
from random import Random

import pandas as pd
import pytest

from noviq.analytics.csv_loader import load_csv
from noviq.analytics.descriptive import get_statistics
from noviq.analytics.filtering import filter_data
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


def test_filtered_csv_reports_positions_in_current_table_and_preserves_data(
    tmp_path: Path,
) -> None:
    source = tmp_path / "deliveries.csv"
    content = (
        b"route,minutes\nB,unknown\nA,21\nA,\nA,4\nA,10\nA,14\n"
        b"B,42\nA,12\nA,3\nA,20\nA,11\nA,13\n"
    )
    source.write_bytes(content)
    frame = load_csv(source)
    original = frame.copy(deep=True)
    with pytest.raises(NumericColumnError):
        detect_outliers(frame, "minutes")

    route = filter_data(frame, "route", "eq", "A")
    before = route.copy(deep=True)
    report = detect_outliers(route, "minutes")
    summary = get_statistics(route, "minutes")
    for field in ("count", "missing_count", "row_count", "q1", "q3"):
        assert report[field] == summary[field]
    assert report["sample_row_positions"] == [0, 6]
    flagged = route.iloc[report["sample_row_positions"]]
    assert flagged.index.tolist() == [1, 8]
    assert flagged["minutes"].tolist() == ["21", "3"]
    pd.testing.assert_frame_equal(route, before)
    pd.testing.assert_frame_equal(frame, original)
    assert source.read_bytes() == content


def test_matches_pandas_linear_quantiles_on_seeded_samples() -> None:
    rng = Random(19)
    for size in range(1, 101):
        values = [
            rng.randint(-30, 30) if rng.random() > 0.2 else None for _ in range(size)
        ]
        series = pd.Series([1000, *values, -1000], dtype=float)
        q1, q3 = series.quantile([0.25, 0.75], interpolation="linear")
        margin = 1.5 * (q3 - q1)
        below = series < q1 - margin
        above = series > q3 + margin
        positions = series.index[below | above].tolist()

        report = detect_outliers(series.astype("string").to_frame("x"), "x")
        assert (report["q1"], report["q3"]) == (q1, q3)
        assert report["count"] == series.count()
        assert report["missing_count"] == series.isna().sum()
        assert report["below_count"] == below.sum()
        assert report["above_count"] == above.sum()
        assert report["outlier_count"] == len(positions)
        assert report["sample_row_positions"] == positions[:MAX_SAMPLE_ROWS]
