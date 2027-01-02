"""Cleaning previews must describe impact without altering source data."""

import json
from itertools import product
from pathlib import Path

import pandas as pd
import pytest

from noviq.analytics.cleaning import (
    MAX_SAMPLE_ROWS,
    CleaningOperation,
    preview_cleaning,
)
from noviq.analytics.csv_loader import load_csv
from noviq.analytics.duplicates import detect_duplicates
from noviq.analytics.filtering import filter_data
from noviq.analytics.profiling import MAX_TEXT_LENGTH


def test_duplicate_preview_counts_only_later_full_row_copies() -> None:
    frame = pd.DataFrame(
        {
            "id": ["007", "007", "007", "007", "7"],
            "note": [None, "private", pd.NA, None, None],
        },
        dtype=object,
        index=[3, 3, 2, 3, 1],
    )
    before = frame.copy(deep=True)
    report = preview_cleaning(frame, "drop_duplicates")
    assert json.loads(json.dumps(report, allow_nan=False)) == {
        "operation": "drop_duplicates",
        "column": None,
        "applied": False,
        "row_count_before": 5,
        "row_count_after": 3,
        "affected_row_count": 2,
        "sample": [{"row_position": 2}, {"row_position": 3}],
        "sample_truncated": False,
        "text_truncated": False,
    }
    pd.testing.assert_frame_equal(frame, before)


def test_missing_preview_targets_only_the_selected_column() -> None:
    frame = pd.DataFrame(
        {
            "x": [None, "NA", " ", "", "NULL"],
            "other": ["secret", None, None, None, None],
        }
    )
    report = preview_cleaning(frame, "drop_missing", column="x")
    assert report["row_count_after"] == 4
    assert report["sample"] == [{"row_position": 0}]
    assert "secret" not in json.dumps(report)


def test_fill_preserves_literal_text_and_all_rows() -> None:
    frame = pd.DataFrame(
        {"x": ["NA", None, "", " ", pd.NA]}, dtype="string", index=[3, 3, 2, 1, 3]
    )
    before = frame.copy(deep=True)
    report = preview_cleaning(frame, "fill_missing", column="x", replacement="007")
    assert report["row_count_before"] == report["row_count_after"] == 5
    assert report["affected_row_count"] == 2
    assert report["sample"] == [
        {"row_position": 1, "before": None, "after": "007"},
        {"row_position": 4, "before": None, "after": "007"},
    ]
    pd.testing.assert_frame_equal(frame, before)


def test_trim_preserves_internal_spaces_and_leaves_missing_cells_alone() -> None:
    frame = pd.DataFrame(
        {"name": ["\tA  B ", None, "   ", "ok", " 007", ""]}, dtype="string"
    )
    before = frame.copy(deep=True)
    report = preview_cleaning(frame, "trim_whitespace", column="name")
    assert report["affected_row_count"] == 3
    assert report["row_count_after"] == 6
    assert report["sample"] == [
        {"row_position": 0, "before": "\tA  B ", "after": "A  B"},
        {"row_position": 2, "before": "   ", "after": ""},
        {"row_position": 4, "before": " 007", "after": "007"},
    ]
    pd.testing.assert_frame_equal(frame, before)


@pytest.mark.parametrize("size", [0, 1, MAX_SAMPLE_ROWS, MAX_SAMPLE_ROWS + 1, 100])
def test_sample_bound_does_not_affect_counts(size: int) -> None:
    frame = pd.DataFrame({"x": [None] * size}, dtype="string")
    report = preview_cleaning(frame, "drop_missing", column="x")
    assert report["affected_row_count"] == size
    assert report["row_count_after"] == 0
    assert len(report["sample"]) == min(size, MAX_SAMPLE_ROWS)
    assert report["sample_truncated"] is (size > MAX_SAMPLE_ROWS)


def test_compare_full_text_before_shortening_sample() -> None:
    value = "a" * (MAX_TEXT_LENGTH + 1) + " "
    report = preview_cleaning(
        pd.DataFrame({"x": [value]}), "trim_whitespace", column="x"
    )
    assert report["affected_row_count"] == 1
    assert report["text_truncated"] and not report["sample_truncated"]
    edit = report["sample"][0]
    assert edit["before"] == edit["after"] == "a" * (MAX_TEXT_LENGTH - 1) + "…"


@pytest.mark.parametrize("replacement", [None, "", " ", 0, "x" * (MAX_TEXT_LENGTH + 1)])
def test_replacement_required_even_for_an_empty_input(replacement: object) -> None:
    with pytest.raises(ValueError, match="replacement"):
        preview_cleaning(
            pd.DataFrame(columns=["x"]),
            "fill_missing",
            column="x",
            replacement=replacement,
        )


@pytest.mark.parametrize("operation", ["trim_whitespace", "fill_missing"])
def test_text_edits_reject_mixed_values_without_echoing_cells(
    operation: CleaningOperation,
) -> None:
    frame = pd.DataFrame({"x": ["secret", None, 42]}, dtype=object)
    with pytest.raises(ValueError, match="text column") as error:
        preview_cleaning(
            frame,
            operation,
            column="x",
            replacement="none" if operation == "fill_missing" else None,
        )
    assert "secret" not in str(error.value)


def test_invalid_options_do_not_fall_back_to_another_operation() -> None:
    frame = pd.DataFrame(columns=["x", "x"])
    with pytest.raises(ValueError, match="Unsupported"):
        preview_cleaning(frame, "execute")
    with pytest.raises(ValueError, match="full rows"):
        preview_cleaning(frame, "drop_duplicates", column="x")
    with pytest.raises(ValueError, match="replacement"):
        preview_cleaning(frame, "drop_missing", column="x", replacement="a")
    for column in (None, " ", "unknown", "x", "x" * (MAX_TEXT_LENGTH + 1)):
        with pytest.raises(ValueError):
            preview_cleaning(frame, "drop_missing", column=column)


def test_filtered_csv_previews_are_independent_and_preserve_both_tables(
    tmp_path: Path,
) -> None:
    source = tmp_path / "contacts.csv"
    content = (
        b"id,team,city,note\n001,A, Pune ,private\n002,B,,hidden\n"
        b"003,A,,private\n001,A, Pune ,private\n004,A,NA,private\n"
    )
    source.write_bytes(content)
    frame = load_csv(source)
    original = frame.copy(deep=True)
    team = filter_data(frame, "team", "eq", "A")
    before = team.copy(deep=True)
    duplicates = preview_cleaning(team, "drop_duplicates")
    missing = preview_cleaning(team, "drop_missing", column="city")
    fill = preview_cleaning(team, "fill_missing", column="city", replacement="Unknown")
    trim = preview_cleaning(team, "trim_whitespace", column="city")
    assert duplicates["sample"] == [{"row_position": 2}]
    assert (
        duplicates["affected_row_count"] == detect_duplicates(team)["extra_copy_count"]
    )
    assert missing["sample"] == [{"row_position": 1}]
    assert fill["sample"] == [{"row_position": 1, "before": None, "after": "Unknown"}]
    assert [item["row_position"] for item in trim["sample"]] == [0, 2]
    for report in (duplicates, missing, fill, trim):
        assert not report["applied"]
        assert report["row_count_before"] == 4
        assert "private" not in json.dumps(report, allow_nan=False)
    pd.testing.assert_frame_equal(team, before)
    pd.testing.assert_frame_equal(frame, original)
    assert source.read_bytes() == content


def test_previews_match_transformations_on_disposable_tables() -> None:
    for values in product([None, "NA", " A ", "A"], repeat=3):
        frame = pd.DataFrame({"x": values}, dtype="string")
        before = frame.copy(deep=True)
        for operation, result in (
            ("drop_duplicates", before.drop_duplicates()),
            ("drop_missing", before.dropna(subset=["x"])),
        ):
            column = None if operation == "drop_duplicates" else "x"
            report = preview_cleaning(frame, operation, column=column)
            removed = before.index.difference(result.index).tolist()
            assert report["row_count_after"] == len(result)
            assert report["affected_row_count"] == len(removed)
            assert [row["row_position"] for row in report["sample"]] == removed

        for operation, result in (
            ("trim_whitespace", before["x"].str.strip()),
            ("fill_missing", before["x"].fillna("Unknown")),
        ):
            replacement = "Unknown" if operation == "fill_missing" else None
            report = preview_cleaning(
                frame, operation, column="x", replacement=replacement
            )
            projected = before["x"].copy()
            for edit in report["sample"]:
                projected.iloc[edit["row_position"]] = edit["after"]
            pd.testing.assert_series_equal(projected, result)
            assert report["affected_row_count"] == len(report["sample"])
            assert report["row_count_after"] == len(before)
        pd.testing.assert_frame_equal(frame, before)
