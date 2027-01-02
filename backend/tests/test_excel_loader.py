"""Workbook selection, scalar values, archive limits and source integrity."""

from datetime import datetime, time
from pathlib import Path
from zipfile import ZipFile

import pandas as pd
import pytest
from openpyxl import Workbook

from noviq.analytics import excel_loader, tabular
from noviq.analytics.excel_loader import load_excel
from noviq.analytics.tabular import DatasetValidationError


def _save(path: Path, rows: list[list[object]]) -> bytes:
    workbook = Workbook()
    for row in rows:
        workbook.active.append(row)
    workbook.save(path)
    workbook.close()
    return path.read_bytes()


def test_preserves_text_and_missing_cells_and_formats_typed_values(
    tmp_path: Path,
) -> None:
    source = tmp_path / "orders.XLSX"
    content = _save(
        source,
        [
            ["code", "when", "paid", "amount", "region"],
            ["007", datetime(2025, 4, 2, 12, 30), True, 1.25, "NA"],
            [],
            ["007", time(9, 15), False, 0],
            ["東京", None, None, -2, "  EU  "],
        ],
    )
    expected = pd.DataFrame(
        {
            "code": ["007", "007", "東京"],
            "when": ["2025-04-02T12:30:00", "09:15:00", None],
            "paid": ["true", "false", None],
            "amount": ["1.25", "0", "-2"],
            "region": ["NA", None, "  EU  "],
        },
        dtype="string",
    )
    pd.testing.assert_frame_equal(load_excel(str(source)), expected)
    assert source.read_bytes() == content


def test_selects_one_sheet_by_exact_name_and_never_executes_formulas(
    tmp_path: Path,
) -> None:
    source = tmp_path / "sales.xlsx"
    workbook = Workbook()
    workbook.active.append(["amount"])
    workbook.active.append(["=1+1"])
    other = workbook.create_sheet("Sales")
    other.append(["amount"])
    other.append([25])
    workbook.save(source)
    workbook.close()
    with pytest.raises(DatasetValidationError, match="by name"):
        load_excel(source)
    with pytest.raises(DatasetValidationError, match="not found"):
        load_excel(source, sheet="sales")
    with pytest.raises(DatasetValidationError, match="formulas"):
        load_excel(source, sheet="Sheet")
    assert load_excel(source, sheet="Sales")["amount"].tolist() == ["25"]


@pytest.mark.parametrize("sheet", ["", " ", 0])
def test_rejects_invalid_sheet_names(tmp_path: Path, sheet: object) -> None:
    source = tmp_path / "sales.xlsx"
    _save(source, [["x"], [1]])
    with pytest.raises(DatasetValidationError, match="worksheet name"):
        load_excel(source, sheet=sheet)


@pytest.mark.parametrize(
    "rows",
    [
        [],
        [["column"]],
        [["column"], [None]],
        [[123], [456]],
        [["a", None, "c"], [1, 2, 3]],
        [["a", "a"], [1, 2]],
        [[" "], [1]],
        [["a"], [1, "private"]],
        [["=1+1"], [2]],
        [["a"], ["=private()"]],
        [["a"], ["#DIV/0!"]],
    ],
)
def test_rejects_invalid_sheets_without_echoing_content(
    tmp_path: Path, rows: list[list[object]]
) -> None:
    source = tmp_path / "invalid.xlsx"
    content = _save(source, rows)
    with pytest.raises(DatasetValidationError) as error:
        load_excel(source)
    assert "private" not in str(error.value)
    assert source.read_bytes() == content


def test_rejects_invalid_archives_and_macro_parts(tmp_path: Path) -> None:
    source = tmp_path / "invalid.xlsx"
    source.write_bytes(b"private")
    with pytest.raises(DatasetValidationError, match="Invalid"):
        load_excel(source)
    with ZipFile(source, "w") as archive:
        archive.writestr("xl/vbaProject.bin", b"")
    with pytest.raises(DatasetValidationError, match="macro"):
        load_excel(source)


def test_archive_limits_are_inclusive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "small.xlsx"
    _save(source, [["code"], ["007"]])
    with ZipFile(source) as archive:
        size = sum(entry.file_size for entry in archive.infolist())
        entries = len(archive.infolist())
    monkeypatch.setattr(excel_loader, "MAX_ARCHIVE_ENTRIES", entries)
    monkeypatch.setattr(excel_loader, "MAX_EXPANDED_BYTES", size)
    assert load_excel(source).shape == (1, 1)
    monkeypatch.setattr(excel_loader, "MAX_EXPANDED_BYTES", size - 1)
    with pytest.raises(DatasetValidationError, match="expanded"):
        load_excel(source)
    monkeypatch.setattr(excel_loader, "MAX_ARCHIVE_ENTRIES", entries - 1)
    with pytest.raises(DatasetValidationError, match="entries"):
        load_excel(source)


def test_sparse_rows_count_against_cell_budget(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "sparse.xlsx"
    _save(source, [["id"], [], [], ["007"]])
    monkeypatch.setattr(tabular, "MAX_DATA_CELLS", 2)
    with pytest.raises(DatasetValidationError, match="cell limit"):
        load_excel(source)
