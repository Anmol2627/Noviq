"""Read small, comma-separated datasets without guessing column types."""

import csv
import stat
from io import StringIO
from pathlib import Path

import pandas as pd

MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_COLUMNS = 256
MAX_DATA_CELLS = 250_000


class CsvValidationError(ValueError):
    """The file does not meet Noviq's CSV input requirements."""


def load_csv(path: str | Path) -> pd.DataFrame:
    """Load a caller-authorized local CSV as nullable text, preserving column order.

    Empty fields become missing values. Blank physical lines between records
    are ignored. Invalid input raises CsvValidationError. Filesystem errors
    such as FileNotFoundError propagate to the local caller.
    """
    source = Path(path)
    if source.suffix.lower() != ".csv":
        raise CsvValidationError("Expected a file with a .csv extension.")
    if not stat.S_ISREG(source.stat().st_mode):
        raise CsvValidationError("Expected a regular file.")

    with source.open("rb") as stream:
        # One extra byte distinguishes a full but valid file from a truncated read.
        content = stream.read(MAX_FILE_BYTES + 1)
    if len(content) > MAX_FILE_BYTES:
        raise CsvValidationError(f"CSV exceeds the {MAX_FILE_BYTES} byte limit.")
    if b"\x00" in content:
        raise CsvValidationError("CSV must not contain null bytes.")

    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise CsvValidationError("CSV must use UTF-8 encoding.") from None

    try:
        return _parse_csv(text)
    except csv.Error:
        raise CsvValidationError(
            "Invalid CSV syntax or field too long for the CSV parser."
        ) from None


def _parse_csv(text: str) -> pd.DataFrame:
    reader = csv.reader(StringIO(text, newline=""), strict=True)
    records = (record for record in reader if record)
    header = next(records, None)
    if header is None:
        raise CsvValidationError("CSV is empty.")
    if len(header) > MAX_COLUMNS:
        raise CsvValidationError(f"CSV exceeds the {MAX_COLUMNS} column limit.")
    if any(not name.strip() for name in header):
        raise CsvValidationError("Column names cannot be blank.")
    if len(set(header)) != len(header):
        raise CsvValidationError("Column names must be unique.")

    rows: list[list[str | None]] = []
    for number, record in enumerate(records, start=2):
        if len(record) != len(header):
            raise CsvValidationError(
                f"Record {number} expected {len(header)} fields, found {len(record)}."
            )
        if (len(rows) + 1) * len(header) > MAX_DATA_CELLS:
            raise CsvValidationError(
                f"CSV exceeds the {MAX_DATA_CELLS} data cell limit."
            )
        rows.append([value if value != "" else None for value in record])

    if not rows:
        raise CsvValidationError("CSV contains a header but no data records.")
    return pd.DataFrame(rows, columns=header, dtype="string")
