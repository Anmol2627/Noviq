"""Bounded JSON arguments for read-only analysis of one stored dataset."""

from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from noviq.analytics.aggregation import Operation
from noviq.analytics.cleaning import CleaningOperation
from noviq.analytics.filtering import FilterOperator
from noviq.analytics.profiling import (
    MAX_PREVIEW_COLUMNS,
    MAX_PREVIEW_ROWS,
    MAX_TEXT_LENGTH,
)
from noviq.analytics.tabular import MAX_COLUMNS

Column = Annotated[str, Field(min_length=1, max_length=256, pattern=r"\S")]
Text = Annotated[str, Field(max_length=1024)]


class Arguments(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)


class Condition(Arguments):
    column: Column
    operator: FilterOperator
    value: Text | int | float | None = None

    @model_validator(mode="after")
    def check_value(self) -> Self:
        if self.operator in ("is_missing", "not_missing"):
            if self.value is not None:
                raise ValueError("Missing checks take no value.")
        elif self.operator == "contains":
            if not isinstance(self.value, str) or not self.value:
                raise ValueError("Provide literal text to match.")
        elif self.value is None or (
            self.operator not in ("eq", "ne") and isinstance(self.value, str)
        ):
            raise ValueError("Provide a compatible comparison value.")
        return self


class Selection(Arguments):
    filters: list[Condition] = Field(default_factory=list, max_length=8)


class Preview(Selection):
    max_rows: int = Field(default=5, ge=1, le=MAX_PREVIEW_ROWS)
    max_columns: int = Field(default=10, ge=1, le=MAX_PREVIEW_COLUMNS)


class Measurement(Selection):
    column: Column


class Pair(Selection):
    x_column: Column
    y_column: Column


class DuplicateCheck(Selection):
    subset: (
        Annotated[list[Column], Field(min_length=1, max_length=MAX_COLUMNS)] | None
    ) = None


class Metric(Selection):
    operation: Operation = "count"
    value_column: Column | None = None

    @model_validator(mode="after")
    def require_measurement(self) -> Self:
        if self.operation != "count" and self.value_column is None:
            raise ValueError("Choose a measurement for numeric aggregation.")
        return self


class Grouping(Metric):
    group_by: list[Column] = Field(min_length=1, max_length=8)


class BarChart(Metric):
    category: Column


class CleaningProposal(Selection):
    operation: CleaningOperation
    column: Column | None = None
    replacement: Annotated[str, Field(max_length=MAX_TEXT_LENGTH)] | None = None
