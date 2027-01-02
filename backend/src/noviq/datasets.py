"""Validate and reopen originals for an authorized local workspace."""

from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from uuid import UUID, uuid4

import pandas as pd

from noviq.analytics.loader import load_dataset
from noviq.analytics.tabular import MAX_FILE_BYTES, DatasetValidationError
from noviq.storage import Dataset, DatasetStore

FORMATS = {"csv", "xlsx", "json"}
_parser_lock = Lock()


class DatasetService:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.store = DatasetStore(root / "datasets.sqlite3")

    def _parse(self, format: str, sheet: str | None, content: bytes) -> pd.DataFrame:
        if format not in FORMATS or not 0 < len(content) <= MAX_FILE_BYTES:
            raise DatasetValidationError("Invalid format or file size.")
        if sheet is not None and (
            format != "xlsx" or not sheet.strip() or len(sheet) > 31
        ):
            raise DatasetValidationError("Invalid worksheet selection.")
        # The path-based loaders only see a generated file under our workspace.
        with _parser_lock, TemporaryDirectory(dir=self.root) as folder:
            path = Path(folder) / f"source.{format}"
            path.write_bytes(content)
            return load_dataset(path, sheet=sheet)

    def create(self, format: str, content: bytes, sheet: str | None = None) -> Dataset:
        frame = self._parse(format, sheet, content)
        rows, columns = frame.shape
        dataset = Dataset(uuid4(), format, sheet, len(content), rows, columns)
        self.store.insert(dataset, content)
        return dataset

    def load(self, dataset_id: UUID) -> pd.DataFrame | None:
        source = self.store.source(dataset_id)
        return self._parse(*source) if source else None
