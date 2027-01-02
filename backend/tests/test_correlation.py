"""Known answers, complete pairs and undefined Pearson coefficients."""

import json
from pathlib import Path
from random import Random

import pandas as pd
import pytest

from noviq.analytics.correlation import calculate_correlation
from noviq.analytics.csv_loader import load_csv
from noviq.analytics.filtering import filter_data
from noviq.analytics.numeric import NumericColumnError


def test_missing_positions_stay_aligned_even_with_repeated_labels() -> None:
    frame = pd.DataFrame(
        {
            "hours": ["1", None, "2", "8", "3", None],
            "score": ["10", "90", "30", None, "20", None],
        },
        index=[4, 4, 1, 2, 4, 1],
        dtype="string",
    )
    before = frame.copy(deep=True)
    report = calculate_correlation(frame, "hours", "score")
    # Centered pairs are (-1, -10), (0, 10), (1, 0). r = 10 / sqrt(2 * 200).
    assert json.loads(json.dumps(report, allow_nan=False)) == {
        "method": "pearson",
        "x_column": "hours",
        "y_column": "score",
        "row_count": 6,
        "pair_count": 3,
        "excluded_count": 3,
        "coefficient": 0.5,
        "undefined_reason": None,
    }
    pd.testing.assert_frame_equal(frame, before)


@pytest.mark.parametrize(
    ("ys", "expected"), [([3, 5, 7], 1.0), ([8, 6, 4], -1.0), ([1, 0, 1], 0.0)]
)
def test_direction_and_zero_linear_association(ys: list[int], expected: float) -> None:
    frame = pd.DataFrame({"x": [-1, 0, 1], "y": ys})
    for left, right in [("x", "y"), ("y", "x")]:
        report = calculate_correlation(frame, left, right)
        assert report["coefficient"] == pytest.approx(expected)
        assert report["undefined_reason"] is None


@pytest.mark.parametrize(
    ("xs", "ys", "count", "reason"),
    [
        ([], [], 0, "insufficient_pairs"),
        ([None, None], [2, 3], 0, "insufficient_pairs"),
        ([1, None], [None, 3], 0, "insufficient_pairs"),
        ([1, None], [2, 3], 1, "insufficient_pairs"),
        ([1, 1, 2], [2, 3, None], 2, "constant_input"),
        ([1, 2], [0, 0], 2, "constant_input"),
        ([1, 1], [2, 2], 2, "constant_input"),
    ],
)
def test_undefined_results_explain_why(
    xs: list[int | None], ys: list[int | None], count: int, reason: str
) -> None:
    report = calculate_correlation(pd.DataFrame({"x": xs, "y": ys}), "x", "y")
    assert report["coefficient"] is None and report["undefined_reason"] == reason
    assert report["pair_count"] == count
    assert report["excluded_count"] == len(xs) - count
    json.dumps(report, allow_nan=False)


@pytest.mark.parametrize("invalid", ["private", "inf", "NaN", "9007199254740993"])
def test_validates_present_values_before_removing_incomplete_pairs(
    invalid: str,
) -> None:
    frame = pd.DataFrame({"x": [1, None, 3], "y": ["2", invalid, "4"]})
    with pytest.raises(NumericColumnError, match="1 of 3") as error:
        calculate_correlation(frame, "x", "y")
    assert invalid not in str(error.value)


@pytest.mark.parametrize(
    ("left", "right"), [("x", "x"), ("x", " "), ("unknown", "x"), ("x", "y")]
)
def test_two_distinct_unambiguous_columns_required(left: str, right: str) -> None:
    frame = pd.DataFrame(columns=["x", "y", "y"])
    with pytest.raises(NumericColumnError):
        calculate_correlation(frame, left, right)


@pytest.mark.parametrize(
    "xs",
    [
        ["-1e308", "0", "1e308"],
        ["-1e-300", "0", "1e-300"],
        ["10000000000000000", "10000000000000002", "10000000000000004"],
    ],
)
def test_extreme_scales_preserve_linear_association(xs: list[str]) -> None:
    frame = pd.DataFrame({"x": xs, "y": [30, 20, 10]})
    assert calculate_correlation(frame, "x", "y")["coefficient"] == pytest.approx(-1)


def test_two_distinct_pairs_suffice_and_report_the_small_sample() -> None:
    frame = pd.DataFrame({"x": [1, 4, None], "y": [6, 2, 3]})
    report = calculate_correlation(frame, "x", "y")
    assert report["pair_count"] == 2
    assert report["coefficient"] == pytest.approx(-1)


def test_filtered_csv_limits_validation_and_preserves_inputs(tmp_path: Path) -> None:
    source = tmp_path / "employees.csv"
    content = (
        b"team,years,salary\nA,1,40000\nB,3,unknown\nA,2,30000\nA,,65000\n"
        b"A,3,50000\nA,4,70000\nA,6,\nA,5,60000\n"
    )
    source.write_bytes(content)
    frame = load_csv(source)
    before = frame.copy(deep=True)
    with pytest.raises(NumericColumnError):
        calculate_correlation(frame, "years", "salary")

    team = filter_data(frame, "team", "eq", "A")
    report = calculate_correlation(team, "years", "salary")
    assert report["row_count"] == 7
    assert report["pair_count"] == 5
    assert report["excluded_count"] == 2
    assert report["coefficient"] == pytest.approx(0.8)
    pd.testing.assert_frame_equal(frame, before)
    assert source.read_bytes() == content


def test_pearson_matches_pandas_on_seeded_samples_with_gaps() -> None:
    rng = Random(18)
    for size in range(3, 103):
        # Keep two distinct pairs so the reference coefficient always exists.
        rows = [(1, 4), (2, 3)] + [
            (
                rng.randint(-100, 100) if rng.random() > 0.2 else None,
                rng.randint(-100, 100) if rng.random() > 0.3 else None,
            )
            for _ in range(size - 2)
        ]
        reference = pd.DataFrame(rows, columns=["x", "y"], dtype=float)
        expected = reference["x"].corr(reference["y"])
        report = calculate_correlation(reference.astype("string"), "x", "y")
        assert report["pair_count"] == len(reference.dropna())
        assert report["pair_count"] + report["excluded_count"] == size
        assert report["coefficient"] == pytest.approx(expected, abs=1e-12)
