"""Read a UTF-8 JSON array of flat records without inferring numeric types."""

import json
from pathlib import Path
from typing import Never

import pandas as pd

from noviq.analytics.tabular import (
    DatasetValidationError,
    build_table,
    decode_utf8,
    read_source,
)


def _invalid_number(token: str) -> Never:
    raise DatasetValidationError("Nonfinite JSON numbers are unsupported.")


def _check_text(text: str) -> None:
    # JSON escapes can introduce invalid Unicode or NUL after UTF-8 decoding.
    if "\x00" in text:
        raise DatasetValidationError("JSON text cannot contain null characters.")
    text.encode("utf-8")


def _record(pairs: list[tuple[str, object]]) -> dict[str, str | None]:
    record: dict[str, str | None] = {}
    for key, value in pairs:
        _check_text(key)
        if key in record:
            raise DatasetValidationError("JSON keys must be unique in every record.")
        if isinstance(value, str):
            _check_text(value)
            record[key] = value
        elif isinstance(value, bool):
            record[key] = "true" if value else "false"
        elif value is None:
            record[key] = None
        else:
            raise DatasetValidationError("Nested JSON values are unsupported.")
    return record


def load_json(path: str | Path) -> pd.DataFrame:
    """Preserve number tokens and explicit empty strings. Only null is missing."""
    text = decode_utf8(read_source(path, ".json"))
    try:
        records = json.loads(
            text,
            parse_int=str,
            parse_float=str,
            parse_constant=_invalid_number,
            object_pairs_hook=_record,
        )
    except (json.JSONDecodeError, UnicodeEncodeError, RecursionError):
        raise DatasetValidationError(
            "Invalid JSON syntax, encoding or nesting."
        ) from None

    if not isinstance(records, list) or not records or not isinstance(records[0], dict):
        raise DatasetValidationError("Expected a nonempty JSON array of records.")
    keys = records[0].keys()
    for number, record in enumerate(records, start=1):
        if not isinstance(record, dict) or record.keys() != keys:
            raise DatasetValidationError(
                f"JSON record {number} must have the same keys as the first."
            )
    return build_table(list(keys), ([row[key] for key in keys] for row in records))
