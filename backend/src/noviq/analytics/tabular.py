"""Shared input limits and nullable text contract for local dataset loaders."""

import stat
from collections.abc import Iterable
from pathlib import Path

import pandas as pd

MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_COLUMNS = 256
MAX_DATA_CELLS = 250_000


class DatasetValidationError(ValueError):
    """A local file cannot be represented as a supported Noviq table."""


def read_source(path: str | Path, extension: str) -> bytes:
    """Read one caller-authorized regular file, bounded before decoding."""
    source = Path(path)
    if source.suffix.lower() != extension:
        raise DatasetValidationError(f"Expected a file with a {extension} extension.")
    if not stat.S_ISREG(source.stat().st_mode):
        raise DatasetValidationError("Expected a regular file.")
    with source.open("rb") as stream:
        # Distinguish an exact fit from a truncated read.
        content = stream.read(MAX_FILE_BYTES + 1)
    if len(content) > MAX_FILE_BYTES:
        raise DatasetValidationError(f"File exceeds the {MAX_FILE_BYTES} byte limit.")
    return content


def decode_utf8(content: bytes) -> str:
    if b"\x00" in content:
        raise DatasetValidationError("File must not contain null bytes.")
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise DatasetValidationError("File must use UTF-8 encoding.") from None


def build_table(header: list[str], records: Iterable[list[str | None]]) -> pd.DataFrame:
    """Validate the complete rectangular table before returning any data."""
    if len(header) > MAX_COLUMNS:
        raise DatasetValidationError(f"Table exceeds the {MAX_COLUMNS} column limit.")
    if not header or any(not name.strip() for name in header):
        raise DatasetValidationError("Column names cannot be blank.")
    if len(set(header)) != len(header):
        raise DatasetValidationError("Column names must be unique.")

    rows: list[list[str | None]] = []
    for number, record in enumerate(records, start=2):
        if len(record) != len(header):
            raise DatasetValidationError(
                f"Record {number} expected {len(header)} fields, found {len(record)}."
            )
        if (len(rows) + 1) * len(header) > MAX_DATA_CELLS:
            raise DatasetValidationError(
                f"Table exceeds the {MAX_DATA_CELLS} data cell limit."
            )
        rows.append(record)

    if not rows:
        raise DatasetValidationError("Table contains a header but no data records.")
    return pd.DataFrame(rows, columns=header, dtype="string")
