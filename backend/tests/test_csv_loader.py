"""Executable examples of Noviq's local CSV input contract."""

from pathlib import Path

import pandas as pd
import pytest

from noviq.analytics import csv_loader
from noviq.analytics.csv_loader import CsvValidationError, load_csv


def test_preserves_text_missing_fields_and_source(tmp_path: Path) -> None:
    source = tmp_path / "employees.CSV"
    content = (
        "\ufeffid,region,salary\r\n007,NA,30000\r\n008,東京,\r\n009,NULL,50000\r\n"
    ).encode()
    source.write_bytes(content)

    frame = load_csv(source)

    expected = pd.DataFrame(
        {
            "id": ["007", "008", "009"],
            "region": ["NA", "東京", "NULL"],
            "salary": ["30000", pd.NA, "50000"],
        },
        dtype="string",
    )
    pd.testing.assert_frame_equal(frame, expected)
    assert source.read_bytes() == content


def test_quotes_newlines_and_empty_records(tmp_path: Path) -> None:
    source = tmp_path / "notes.csv"
    source.write_bytes(
        b'\nname,note\n\n"Doe, Jane","first\nsecond ""line"""\n,\n  ,=2+2\n'
    )

    frame = load_csv(str(source))

    assert frame.shape == (3, 2)
    assert frame.iloc[0].tolist() == ["Doe, Jane", 'first\nsecond "line"']
    assert frame.iloc[1].isna().all()
    assert frame.iloc[2].tolist() == ["  ", "=2+2"]


def test_single_column_preserves_duplicates(tmp_path: Path) -> None:
    source = tmp_path / "codes.csv"
    source.write_bytes(b"code\n001\n001\n")
    assert load_csv(source)["code"].tolist() == ["001", "001"]


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"", "empty"),
        (b"\n\r\n", "empty"),
        (b"id,salary\n\n", "no data"),
        (b"id,  \n1,2", "blank"),
        (b",salary\n1,2", "blank"),
        (b"id,id\n1,2", "unique"),
        (b"id,salary\n007", "Record 2 expected 2 fields, found 1"),
        (b"id,salary\n007,100,private", "Record 2 expected 2 fields, found 3"),
        (b'id,note\n1,"a\nb"\n2,private,3', "Record 3"),
        (b'id,note\n1,"private', "Invalid CSV"),
        (b'id,note\n1,"private"suffix', "Invalid CSV"),
        (b"id\n\xff", "UTF-8"),
        (b"id\nprivate\x00", "null bytes"),
    ],
)
def test_rejects_invalid_input_without_echoing_cells(
    tmp_path: Path, content: bytes, message: str
) -> None:
    source = tmp_path / "data.csv"
    source.write_bytes(content)

    with pytest.raises(CsvValidationError, match=message) as error:
        load_csv(source)

    assert "private" not in str(error.value)
    assert source.read_bytes() == content


def test_distinguishes_file_errors(tmp_path: Path) -> None:
    with pytest.raises(CsvValidationError, match="extension"):
        load_csv(tmp_path / "data.xlsx")
    with pytest.raises(FileNotFoundError):
        load_csv(tmp_path / "missing.csv")
    directory = tmp_path / "folder.csv"
    directory.mkdir()
    with pytest.raises(CsvValidationError, match="regular file"):
        load_csv(directory)


@pytest.mark.parametrize(
    ("setting", "limit", "oversized", "message"),
    [
        ("MAX_FILE_BYTES", 8, b"a,b\n1,23\n", "byte limit"),
        ("MAX_COLUMNS", 2, b"a,b,c\n1,2,3\n", "column limit"),
        ("MAX_DATA_CELLS", 2, b"a,b\n1,2\n3,4\n", "data cell limit"),
    ],
)
def test_accepts_boundary_and_rejects_excess(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    setting: str,
    limit: int,
    oversized: bytes,
    message: str,
) -> None:
    monkeypatch.setattr(csv_loader, setting, limit)
    source = tmp_path / "small.csv"
    source.write_bytes(b"a,b\n1,2\n")
    assert load_csv(source).shape == (1, 2)

    source.write_bytes(oversized)
    with pytest.raises(CsvValidationError, match=message):
        load_csv(source)
