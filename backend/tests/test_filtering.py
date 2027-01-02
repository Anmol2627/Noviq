"""Row alignment, comparisons and validation for read-only filtering."""

import pandas as pd
import pytest

from noviq.analytics.filtering import FilterOperator, filter_data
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
