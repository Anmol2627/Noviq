"""SQLite storage for one local workspace. Keep each original and metadata atomic."""

from dataclasses import asdict, dataclass
from pathlib import Path
from uuid import UUID

from sqlalchemy import (
    URL,
    Column,
    Integer,
    LargeBinary,
    MetaData,
    String,
    Table,
    Uuid,
    create_engine,
    func,
    select,
)
from sqlalchemy.pool import NullPool

MAX_DATASETS = 20
MAX_STORED_BYTES = 50 * 1024 * 1024


class WorkspaceFull(Exception):
    """A new upload would exceed the active workspace quota."""


@dataclass(frozen=True)
class Dataset:
    id: UUID
    format: str
    sheet: str | None
    byte_count: int
    row_count: int
    column_count: int


_schema = MetaData()
_datasets = Table(
    "datasets",
    _schema,
    Column("id", Uuid, primary_key=True),
    Column("format", String, nullable=False),
    Column("sheet", String),
    Column("byte_count", Integer, nullable=False),
    Column("row_count", Integer, nullable=False),
    Column("column_count", Integer, nullable=False),
    Column("original", LargeBinary, nullable=False),
)
_metadata = select(*[c for c in _datasets.c if c.name != "original"])


class DatasetStore:
    def __init__(self, database: Path) -> None:
        self.engine = create_engine(
            URL.create("sqlite", database=str(database)), poolclass=NullPool
        )
        _schema.create_all(self.engine)

    def insert(self, dataset: Dataset, original: bytes) -> None:
        with self.engine.begin() as connection:
            # Reserve the write lock before reading quotas, including across processes.
            connection.exec_driver_sql("BEGIN IMMEDIATE")
            count, used = connection.execute(
                select(func.count(), func.sum(_datasets.c.byte_count)).select_from(
                    _datasets
                )
            ).one()
            if count >= MAX_DATASETS or (used or 0) + len(original) > MAX_STORED_BYTES:
                raise WorkspaceFull
            connection.execute(
                _datasets.insert(), {**asdict(dataset), "original": original}
            )

    def list_datasets(self) -> list[Dataset]:
        with self.engine.connect() as connection:
            rows = connection.execute(_metadata.order_by(_datasets.c.id)).mappings()
            return [Dataset(**row) for row in rows]

    def get(self, dataset_id: UUID) -> Dataset | None:
        with self.engine.connect() as connection:
            row = (
                connection.execute(_metadata.where(_datasets.c.id == dataset_id))
                .mappings()
                .one_or_none()
            )
            return Dataset(**row) if row else None

    def source(self, dataset_id: UUID) -> tuple[str, str | None, bytes] | None:
        columns = _datasets.c
        with self.engine.connect() as connection:
            row = connection.execute(
                select(columns.format, columns.sheet, columns.original).where(
                    columns.id == dataset_id
                )
            ).one_or_none()
            return tuple(row) if row else None

    def delete(self, dataset_id: UUID) -> bool:
        with self.engine.begin() as connection:
            result = connection.execute(
                _datasets.delete().where(_datasets.c.id == dataset_id)
            )
            return result.rowcount == 1
