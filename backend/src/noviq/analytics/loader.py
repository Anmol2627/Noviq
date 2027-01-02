"""Single entry point for authorized local datasets."""

from pathlib import Path

import pandas as pd

from noviq.analytics.csv_loader import load_csv
from noviq.analytics.excel_loader import load_excel
from noviq.analytics.json_loader import load_json
from noviq.analytics.tabular import DatasetValidationError


def load_dataset(path: str | Path, *, sheet: str | None = None) -> pd.DataFrame:
    """Route a local file by extension without guessing or falling back."""
    source = Path(path)
    extension = source.suffix.lower()
    if extension == ".xlsx":
        return load_excel(source, sheet=sheet)
    if sheet is not None:
        raise DatasetValidationError("Only XLSX files accept a worksheet name.")
    if extension == ".csv":
        return load_csv(source)
    if extension == ".json":
        return load_json(source)
    raise DatasetValidationError("Expected a .csv, .xlsx or .json file.")
