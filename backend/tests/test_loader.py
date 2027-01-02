"""End-to-end comparisons across the supported local formats."""

import json
from pathlib import Path

import pandas as pd
import pytest
from openpyxl import Workbook

from noviq.analytics import tabular
from noviq.analytics.aggregation import group_and_aggregate
from noviq.analytics.cleaning import preview_cleaning
from noviq.analytics.descriptive import get_statistics
from noviq.analytics.filtering import filter_data
from noviq.analytics.loader import load_dataset
from noviq.analytics.tabular import DatasetValidationError
from noviq.charts import create_chart


def _datasets(folder: Path) -> list[Path]:
    csv, excel, records = [folder / f"sales.{ext}" for ext in ("CSV", "XLSX", "JSON")]
    csv.write_bytes(b"id,region,sales\n007,NA,10\n008,EU,\n009,EU,30\n010,NA,-5\n")
    rows = [
        {"id": "007", "region": "NA", "sales": 10},
        {"id": "008", "region": "EU", "sales": None},
        {"id": "009", "region": "EU", "sales": 30},
        {"id": "010", "region": "NA", "sales": -5},
    ]
    records.write_text(json.dumps(rows), encoding="utf-8")
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Sales"
    worksheet.append(list(rows[0]))
    for row in rows:
        worksheet.append(list(row.values()))
    workbook.save(excel)
    workbook.close()
    return [csv, excel, records]


def test_all_formats_produce_equivalent_analysis_and_charts(tmp_path: Path) -> None:
    expected = pd.DataFrame(
        {
            "id": ["007", "008", "009", "010"],
            "region": ["NA", "EU", "EU", "NA"],
            "sales": ["10", None, "30", "-5"],
        },
        dtype="string",
    )
    for source in _datasets(tmp_path):
        original = source.read_bytes()
        sheet = "Sales" if source.suffix == ".XLSX" else None
        frame = load_dataset(str(source), sheet=sheet)
        pd.testing.assert_frame_equal(frame, expected)
        assert get_statistics(frame, "sales")["mean"] == pytest.approx(35 / 3)
        assert filter_data(frame, "sales", "gt", 0)["id"].tolist() == ["007", "009"]
        preview = preview_cleaning(frame, "drop_missing", column="sales")
        assert preview["sample"] == [{"row_position": 1}]
        totals = group_and_aggregate(frame, "region", "sales", "sum")
        assert [g["value"] for g in totals["groups"]] == [5, 30]
        chart = create_chart(frame, "region", "sales", operation="sum")
        assert list(chart.layout.yaxis.ticktext) == ["NA", "EU"]
        assert list(chart.data[0].x) == [5, 30]
        pd.testing.assert_frame_equal(frame, expected)
        assert source.read_bytes() == original


@pytest.mark.parametrize("limit, maximum", [("MAX_COLUMNS", 3), ("MAX_DATA_CELLS", 12)])
def test_shared_shape_limits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, limit: str, maximum: int
) -> None:
    sources = _datasets(tmp_path)
    monkeypatch.setattr(tabular, limit, maximum)
    for path in sources:
        assert load_dataset(path).shape == (4, 3)
    monkeypatch.setattr(tabular, limit, maximum - 1)
    for path in sources:
        with pytest.raises(DatasetValidationError, match="limit"):
            load_dataset(path)


def test_file_limit_checked_before_parsing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for path in _datasets(tmp_path):
        size = path.stat().st_size
        monkeypatch.setattr(tabular, "MAX_FILE_BYTES", size)
        assert load_dataset(path).shape == (4, 3)
        monkeypatch.setattr(tabular, "MAX_FILE_BYTES", size - 1)
        with pytest.raises(DatasetValidationError, match="byte limit"):
            load_dataset(path)


@pytest.mark.parametrize("suffix", ["csv", "xlsx", "json"])
def test_missing_files_and_directories(tmp_path: Path, suffix: str) -> None:
    path = tmp_path / f"absent.{suffix}"
    with pytest.raises(FileNotFoundError):
        load_dataset(path)
    path.mkdir()
    with pytest.raises(DatasetValidationError, match="regular"):
        load_dataset(path)


def test_no_implicit_fallback_or_ignored_sheet_option(tmp_path: Path) -> None:
    for name in ("data.xls", "data.xlsm", "data.jsonl", "data", "data.csv.txt"):
        with pytest.raises(DatasetValidationError, match="Expected"):
            load_dataset(tmp_path / name)
    for name in ("data.csv", "data.json"):
        with pytest.raises(DatasetValidationError, match="worksheet"):
            load_dataset(tmp_path / name, sheet="Sales")
    path = tmp_path / "invalid.json"
    path.write_bytes(b"column\nprivate\n")
    with pytest.raises(DatasetValidationError, match="Invalid JSON"):
        load_dataset(path)
