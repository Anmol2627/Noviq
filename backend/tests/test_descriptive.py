"""Known answers for descriptive statistics and exceptional inputs."""

import json
import math
from decimal import Decimal
from pathlib import Path
from random import Random

import pandas as pd
import pytest

from noviq.analytics.csv_loader import load_csv
from noviq.analytics.descriptive import get_statistics, inclusive_quartiles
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


def test_quartiles_keep_decimal_precision_for_downstream_thresholds() -> None:
    assert inclusive_quartiles([0.1, 0.2, 0.3, 0.4]) == (
        Decimal("0.175"),
        Decimal("0.25"),
        Decimal("0.325"),
    )


def test_quartiles_do_not_require_representable_variance() -> None:
    q1, median, q3 = inclusive_quartiles([0, 1e308])
    assert (float(q1), float(median), float(q3)) == (2.5e307, 5e307, 7.5e307)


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


def test_csv_salary_summary_uses_all_rows_and_preserves_originals(
    tmp_path: Path,
) -> None:
    source = tmp_path / "employees.csv"
    content = b"id,region,salary\n007,NA,30000\n008,EU,\n009,EU,50000\n"
    source.write_bytes(content)
    frame = load_csv(source)
    before = frame.copy(deep=True)

    summary = json.loads(json.dumps(get_statistics(frame, "salary"), allow_nan=False))

    assert summary["column"] == "salary"
    assert summary["row_count"] == 3
    assert summary["count"] == 2
    assert summary["missing_count"] == 1
    assert summary["mean"] == summary["median"] == 40_000
    assert summary["q1"] == 35_000 and summary["q3"] == 45_000
    assert summary["sample_variance"] == 200_000_000
    assert summary["sample_std_dev"] == pytest.approx(14_142.13562373)
    pd.testing.assert_frame_equal(frame, before)
    assert source.read_bytes() == content


def test_statistics_match_pandas_on_seeded_samples() -> None:
    rng = Random(13)
    for size in range(2, 102):
        values = [rng.randint(-100_000, 100_000) / 100 for _ in range(size)]
        series = pd.Series(values)
        frame = pd.DataFrame({"x": [str(x) for x in values] + [None]}, dtype="string")
        result = get_statistics(frame, "x")

        expected = {
            "minimum": series.min(),
            "maximum": series.max(),
            "q1": series.quantile(0.25),
            "median": series.median(),
            "q3": series.quantile(0.75),
            "mean": series.mean(),
            "sample_variance": series.var(ddof=1),
            "sample_std_dev": series.std(ddof=1),
        }
        assert result["count"] == size and result["missing_count"] == 1
        for key, reference in expected.items():
            assert result[key] == pytest.approx(reference, rel=1e-12, abs=1e-10), (
                size,
                key,
            )
