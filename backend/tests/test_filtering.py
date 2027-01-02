"""Row alignment, comparisons and validation for read-only filtering."""

from itertools import product
from pathlib import Path

import pandas as pd
import pytest

from noviq.analytics.csv_loader import load_csv
from noviq.analytics.descriptive import get_statistics
from noviq.analytics.filtering import FilterOperator, filter_data
from noviq.analytics.missing_values import check_missing_values
from noviq.analytics.numeric import NumericColumnError


@pytest.mark.parametrize(
    ("operator", "expected_positions"),
    [
        ("eq", [2, 4]),
        ("ne", [0, 3]),
        ("gt", [3]),
        ("gte", [2, 3, 4]),
        ("lt", [0]),
        ("lte", [0, 2, 4]),
    ],
)
def test_numeric_filters_preserve_alignment_and_original_text(
    operator: FilterOperator, expected_positions: list[int]
) -> None:
    frame = pd.DataFrame(
        {"value": ["2", None, "010", "100", "1e1"], "id": list("ABCDE")},
        index=[8, 4, 8, 4, 1],
        dtype="string",
    )
    before = frame.copy(deep=True)
    result = filter_data(frame, "value", operator, 10)
    pd.testing.assert_frame_equal(result, before.iloc[expected_positions])
    result.iloc[0, 0] = "changed"
    pd.testing.assert_frame_equal(frame, before)


def test_text_and_number_have_different_equality_rules() -> None:
    frame = pd.DataFrame({"code": ["007", "7", "7 ", None]}, dtype="string")
    assert filter_data(frame, "code", "eq", "007").index.tolist() == [0]
    assert filter_data(frame, "code", "ne", "007").index.tolist() == [1, 2]
    assert filter_data(frame, "code", "eq", 7).index.tolist() == [0, 1, 2]


def test_contains_treats_punctuation_as_literal_case_sensitive_text() -> None:
    frame = pd.DataFrame({"note": [None, "abc", "a.*", "A.*", "[abc]"]})
    assert filter_data(frame, "note", "contains", "a.*").index.tolist() == [2]
    assert filter_data(frame, "note", "contains", "[").index.tolist() == [4]


def test_missing_checks_distinguish_real_gaps_from_text_and_zero() -> None:
    frame = pd.DataFrame({"x": [None, "NA", "", " ", 0, float("nan"), pd.NA]})
    assert filter_data(frame, "x", "is_missing").index.tolist() == [0, 5, 6]
    assert filter_data(frame, "x", "not_missing").index.tolist() == [1, 2, 3, 4]


def test_empty_and_all_missing_tables_preserve_schema() -> None:
    frame = pd.DataFrame({"x": [None, None], "id": ["A", "B"]}, dtype="string")
    empty = frame.iloc[:0]
    pd.testing.assert_frame_equal(filter_data(frame, "x", "ne", 0), empty)
    pd.testing.assert_frame_equal(filter_data(empty, "x", "gt", 0), empty)
    pd.testing.assert_frame_equal(filter_data(frame, "id", "eq", "C"), empty)


def test_numeric_filter_rejects_invalid_present_values_without_echoing_them() -> None:
    frame = pd.DataFrame({"x": ["2.5", "private", None]})
    with pytest.raises(NumericColumnError, match="1 of 2") as error:
        filter_data(frame, "x", "gt", 1.5)
    assert "private" not in str(error.value)


@pytest.mark.parametrize(
    ("operator", "value", "error"),
    [
        ("unknown", 42, ValueError),
        ("gt", "10", ValueError),
        ("eq", None, TypeError),
        ("gt", True, TypeError),
        ("eq", ["EU"], TypeError),
        ("lt", float("inf"), ValueError),
        ("gte", float("nan"), ValueError),
        ("eq", 9007199254740993, ValueError),
        ("contains", 7, ValueError),
        ("contains", "", ValueError),
        ("is_missing", 0, ValueError),
        ("not_missing", "", ValueError),
    ],
)
def test_bad_requests_fail_even_on_empty_tables(
    operator: FilterOperator, value: object, error: type[Exception]
) -> None:
    with pytest.raises(error):
        filter_data(pd.DataFrame(columns=["x"]), "x", operator, value)


def test_rejects_blank_unknown_and_ambiguous_names() -> None:
    frame = pd.DataFrame([["A", "B"]], columns=["id", "id"])
    for column in (" ", "ID", "id"):
        with pytest.raises(ValueError):
            filter_data(frame, column, "eq", "A")


def test_csv_filters_compose_with_missing_counts_and_statistics(tmp_path: Path) -> None:
    source = tmp_path / "staff.csv"
    content = (
        b"id,team,salary\n"
        b"001,Engineering,30000\n002,Sales,unknown\n003,Engineering,\n"
        b"004,Engineering,50000\n005,Sales,90000\n006,Engineering,70000\n"
    )
    source.write_bytes(content)
    frame = load_csv(source)
    before = frame.copy(deep=True)

    team = filter_data(frame, "team", "eq", "Engineering")
    summary = get_statistics(team, "salary")
    assert summary["mean"] == 50_000
    assert summary["count"] == 3
    assert (
        summary["missing_count"]
        == check_missing_values(team)["missing_cell_count"]
        == 1
    )

    eligible = filter_data(team, "salary", "gte", 50_000)
    assert eligible["id"].tolist() == ["004", "006"]
    assert get_statistics(eligible, "salary")["mean"] == 60_000
    assert filter_data(team, "salary", "is_missing")["id"].tolist() == ["003"]
    with pytest.raises(NumericColumnError):
        filter_data(frame, "salary", "gte", 50_000)
    pd.testing.assert_frame_equal(frame, before)
    assert source.read_bytes() == content


def test_numeric_selection_matches_python_for_every_missing_pattern() -> None:
    values = [-2.5, 0, 9, 10.5, 11, 100]
    for missing in product([False, True], repeat=len(values)):
        raw = [None if gap else str(x) for x, gap in zip(values, missing, strict=True)]
        frame = pd.DataFrame({"x": raw}, dtype="string", index=[1, 1, 4, 2, 1, 3])
        expected = [i for i, x in enumerate(values) if not missing[i] and x >= 10.5]
        actual = filter_data(frame, "x", "gte", 10.5)
        pd.testing.assert_frame_equal(actual, frame.iloc[expected])
