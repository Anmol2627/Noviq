"""Read a bounded, values-only table from one local XLSX worksheet."""

import math
import warnings
from collections.abc import Iterator
from contextlib import closing
from datetime import date, time
from io import BytesIO
from pathlib import Path
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile, ZipFile
from zlib import error as ZlibError

import pandas as pd
from openpyxl import load_workbook
from openpyxl.cell.read_only import EmptyCell, ReadOnlyCell
from openpyxl.utils.exceptions import InvalidFileException
from openpyxl.workbook import Workbook

from noviq.analytics import tabular
from noviq.analytics.tabular import DatasetValidationError, build_table, read_source

MAX_ARCHIVE_ENTRIES = 1_000
MAX_EXPANDED_BYTES = 32 * 1024 * 1024


def _check_archive(content: bytes) -> None:
    with ZipFile(BytesIO(content)) as archive:
        entries = archive.infolist()
        if len(entries) > MAX_ARCHIVE_ENTRIES:
            raise DatasetValidationError("Workbook contains too many archive entries.")
        if sum(item.file_size for item in entries) > MAX_EXPANDED_BYTES:
            raise DatasetValidationError("Workbook exceeds the expanded byte limit.")
        if any(
            item.flag_bits & 1 or item.filename.lower().endswith("vbaproject.bin")
            for item in entries
        ):
            raise DatasetValidationError(
                "Encrypted or macro-enabled workbooks are unsupported."
            )


def _cell_text(cell: ReadOnlyCell | EmptyCell) -> str | None:
    if cell.data_type in ("f", "e"):
        raise DatasetValidationError("Excel formulas and error cells are unsupported.")
    value = cell.value
    if value is None:
        return None
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (date, time)):
        return value.isoformat()
    if isinstance(value, float) and not math.isfinite(value):
        raise DatasetValidationError("Excel numbers must be finite.")
    if isinstance(value, (str, int, float)):
        return str(value)
    raise DatasetValidationError("Unsupported Excel cell type.")


def _records(rows: Iterator[tuple], width: int) -> Iterator[list[str | None]]:
    text_bytes = 0
    for number, row in enumerate(rows, start=1):
        # Charge sparse gaps against the limit before skipping blank rows.
        if number * width > tabular.MAX_DATA_CELLS:
            raise DatasetValidationError("Worksheet exceeds the data cell limit.")
        if len(row) > width and any(cell.value is not None for cell in row[width:]):
            raise DatasetValidationError("Worksheet has data beyond the header width.")
        values = [_cell_text(cell) for cell in row[:width]]
        if all(value is None for value in values):
            continue
        # A short shared string reference can occur in many rows.
        text_bytes += sum(len(value.encode("utf-8")) for value in values if value)
        if text_bytes > MAX_EXPANDED_BYTES:
            raise DatasetValidationError("Worksheet exceeds the decoded text limit.")
        yield values + [None] * (width - len(values))


def _worksheet_table(workbook: Workbook, sheet: str | None) -> pd.DataFrame:
    sheets = workbook.worksheets
    if sheet is None and len(sheets) != 1:
        raise DatasetValidationError("Choose a worksheet by name.")
    selected = next((ws for ws in sheets if sheet is None or ws.title == sheet), None)
    if selected is None:
        raise DatasetValidationError("Worksheet not found.")
    # Ignore potentially stale dimensions. Inspect the actual rows.
    selected.reset_dimensions()
    rows = selected.iter_rows()
    header: list[str] = []
    for cell in next(rows, ()):
        if cell.data_type in ("f", "e") or not isinstance(cell.value, str):
            raise DatasetValidationError(
                "Excel requires text headers in the first row."
            )
        header.append(cell.value)
    return build_table(header, _records(rows, len(header)))


def load_excel(path: str | Path, *, sheet: str | None = None) -> pd.DataFrame:
    """Read one worksheet by exact name, requiring a choice for multiple sheets."""
    content = read_source(path, ".xlsx")
    if sheet is not None and (not isinstance(sheet, str) or not sheet.strip()):
        raise DatasetValidationError("Choose a nonblank worksheet name.")
    try:
        _check_archive(content)
        with warnings.catch_warnings():
            # Parser warnings can include raw cell data or indicate a lossy conversion.
            warnings.simplefilter("error", UserWarning)
            workbook = load_workbook(
                BytesIO(content), read_only=True, data_only=False, keep_links=False
            )
            with closing(workbook):
                return _worksheet_table(workbook, sheet)
    except DatasetValidationError:
        raise
    except (
        BadZipFile,
        InvalidFileException,
        ParseError,
        OSError,
        EOFError,
        ZlibError,
        ValueError,
        KeyError,
        IndexError,
        TypeError,
        AttributeError,
        OverflowError,
        UserWarning,
        NotImplementedError,
    ):
        raise DatasetValidationError("Invalid or unsupported XLSX workbook.") from None
