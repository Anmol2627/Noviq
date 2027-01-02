"""Duplicate counts, comparison rules and sample bounds."""

import json
from collections import Counter
from itertools import product
from pathlib import Path

import pandas as pd
import pytest

from noviq.analytics.csv_loader import load_csv
from noviq.analytics.duplicates import detect_duplicates, duplicate_masks


def test_extra_copy_mask_keeps_one_row_per_group_and_preserves_positions() -> None:
    frame = pd.DataFrame({"x": [None, "A", pd.NA, "A", "B", None]}, dtype=object)
    frame.index = [7, 7, 4, 2, 5, 1]
    matches, extras = duplicate_masks(frame)
    assert matches.tolist() == [True, True, True, True, False, True]
    assert extras.tolist() == [False, False, True, True, False, True]
    assert extras.index.equals(frame.index)


def test_zero_columns_still_produces_one_decision_per_row() -> None:
    matches, extras = duplicate_masks(pd.DataFrame(index=[4, 4, 2]))
    assert matches.tolist() == extras.tolist() == [False, False, False]


def test_interleaved_groups_ignore_index_labels_and_preserve_input() -> None:
    frame = pd.DataFrame(
        {"item": ["A", "B", "A", "A", "B", "A"], "price": [2, 5, 9, 2, 5, 2]},
        index=[10, 10, 40, 50, 60, 10],
    )
    before = frame.copy(deep=True)

    report = detect_duplicates(frame)

    assert json.loads(json.dumps(report, allow_nan=False)) == {
        "row_count": 6,
        "compared_columns": ["item", "price"],
        "duplicate_group_count": 2,
        "rows_in_duplicate_groups": 5,
        "extra_copy_count": 3,
        "sample_row_positions": [0, 1, 3, 4, 5],
        "sample_truncated": False,
    }
    pd.testing.assert_frame_equal(frame, before)


@pytest.mark.parametrize("with_second_column", [False, True])
def test_mixed_missing_markers_match_but_literal_text_stays_distinct(
    with_second_column: bool,
) -> None:
    values = [None, pd.NA, float("nan"), pd.NaT, "NA", "na", " NA", "", "NULL"]
    frame = pd.DataFrame({"value": pd.Series(values, dtype=object)})
    if with_second_column:
        frame["other"] = 1
    before = frame.copy(deep=True)

    report = detect_duplicates(frame)

    assert report["duplicate_group_count"] == 1
    assert report["extra_copy_count"] == 3
    assert report["sample_row_positions"] == [0, 1, 2, 3]
    pd.testing.assert_frame_equal(frame, before)


@pytest.mark.parametrize(
    "frame",
    [
        pd.DataFrame(),
        pd.DataFrame(index=range(3)),
        pd.DataFrame(columns=["id"]),
        pd.DataFrame({"id": ["007"]}),
        pd.DataFrame({"id": ["007", "7", "7 "]}),
    ],
)
def test_no_matches(frame: pd.DataFrame) -> None:
    report = detect_duplicates(frame)
    assert report["row_count"] == len(frame)
    assert report["compared_columns"] == list(frame.columns)
    assert report["rows_in_duplicate_groups"] == report["extra_copy_count"] == 0
    assert report["duplicate_group_count"] == 0
    assert report["sample_row_positions"] == []
    assert not report["sample_truncated"]


@pytest.mark.parametrize("size", [10, 11, 100])
def test_bounded_sample_does_not_limit_counts_or_expose_values(size: int) -> None:
    frame = pd.DataFrame({"code": ["private"] * size})
    report = detect_duplicates(frame)
    assert report["sample_row_positions"] == list(range(10))
    assert report["sample_truncated"] is (size > 10)
    assert report["duplicate_group_count"] == 1
    assert report["rows_in_duplicate_groups"] == size
    assert report["extra_copy_count"] == size - 1
    assert "private" not in json.dumps(report)


def test_selected_columns_can_repeat_even_when_full_rows_are_unique() -> None:
    frame = pd.DataFrame(
        {
            "order": ["A", "A", "B", "A"],
            "item": ["pen", "book", "pen", "pen"],
            "quantity": [2, 2, 3, 1],
        }
    )
    before = frame.copy(deep=True)
    assert detect_duplicates(frame)["rows_in_duplicate_groups"] == 0

    report = detect_duplicates(frame, subset=["item", "order"])

    assert report["compared_columns"] == ["item", "order"]
    assert report["sample_row_positions"] == [0, 3]
    assert report["duplicate_group_count"] == report["extra_copy_count"] == 1
    assert detect_duplicates(frame, subset=["order"])["extra_copy_count"] == 2
    pd.testing.assert_frame_equal(frame, before)


@pytest.mark.parametrize(
    ("subset", "message"),
    [
        ([], "nonblank"),
        ([" "], "nonblank"),
        ([None], "nonblank"),
        (["id", "id"], "only once"),
        (["ID"], "not found"),
        (["id", "unknown"], "not found"),
    ],
)
def test_invalid_keys_never_fall_back_to_full_row_matching(
    subset: list[str], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        detect_duplicates(pd.DataFrame(columns=["id"]), subset=subset)


def test_rejects_bare_string_and_ambiguous_column() -> None:
    frame = pd.DataFrame([["a", "b"]], columns=["id", "id"])
    with pytest.raises(TypeError, match="list"):
        detect_duplicates(frame, subset="id")
    with pytest.raises(ValueError, match="ambiguous"):
        detect_duplicates(frame, subset=["id"])


def test_csv_matching_preserves_codes_missing_fields_and_source(tmp_path: Path) -> None:
    source = tmp_path / "orders.csv"
    content = (
        b"order,item,price\n"
        b'007,"Pen, blue",\n007,"Pen, blue",""\n007,"Pen, blue",NA\n'
        b'7,"Pen, blue",\n007,"pen, blue",\n007,"Pen, blue ",\n'
    )
    source.write_bytes(content)
    frame = load_csv(source)
    before = frame.copy(deep=True)

    full = detect_duplicates(frame)
    by_item = detect_duplicates(frame, subset=["order", "item"])
    by_price = detect_duplicates(frame, subset=["price"])

    assert full["sample_row_positions"] == [0, 1]
    assert by_item["sample_row_positions"] == [0, 1, 2]
    assert by_price["sample_row_positions"] == [0, 1, 3, 4, 5]
    assert by_price["extra_copy_count"] == 4
    pd.testing.assert_frame_equal(frame, before)
    assert source.read_bytes() == content


def test_every_four_row_pattern_matches_independent_tuple_counts() -> None:
    choices = [("A", None), ("A", "NA"), ("B", None), ("B", "NA")]
    for rows in product(choices, repeat=4):
        frame = pd.DataFrame(rows, columns=["item", "code"], dtype="string")
        report = detect_duplicates(frame)
        frequencies = Counter(rows)
        positions = [i for i, row in enumerate(rows) if frequencies[row] > 1]

        assert report["duplicate_group_count"] == sum(
            count > 1 for count in frequencies.values()
        )
        assert report["extra_copy_count"] == len(rows) - len(frequencies)
        assert report["rows_in_duplicate_groups"] == len(positions)
        assert report["sample_row_positions"] == positions
