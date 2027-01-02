"""Read small, comma-separated datasets without guessing column types."""

import csv
from io import StringIO
from pathlib import Path

import pandas as pd

from noviq.analytics.tabular import (
    DatasetValidationError,
    build_table,
    decode_utf8,
    read_source,
)


class CsvValidationError(DatasetValidationError):
    """The file does not meet Noviq's CSV input requirements."""


def load_csv(path: str | Path) -> pd.DataFrame:
    """Load a caller-authorized local CSV as nullable text, preserving column order.

    Empty fields become missing values. Blank physical lines between records
    are ignored. Invalid input raises CsvValidationError. Filesystem errors
    such as FileNotFoundError propagate to the local caller.
    """
    try:
        text = decode_utf8(read_source(path, ".csv"))
        reader = csv.reader(StringIO(text, newline=""), strict=True)
        records = (record for record in reader if record)
        header = next(records, None)
        if header is None:
            raise DatasetValidationError("CSV is empty.")
        return build_table(
            header, ([value or None for value in row] for row in records)
        )
    except DatasetValidationError as error:
        raise CsvValidationError(str(error)) from None
    except csv.Error:
        raise CsvValidationError(
            "Invalid CSV syntax or field too long for the CSV parser."
        ) from None
