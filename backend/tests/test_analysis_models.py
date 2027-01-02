"""Validate the dashboard's JSON arguments without accessing a workspace."""

import pytest
from pydantic import ValidationError

from noviq.api.analysis_models import (
    BarChart,
    Condition,
    DuplicateCheck,
    Grouping,
    Measurement,
    Preview,
    Selection,
)


@pytest.mark.parametrize("value", ["007", 7, 7.5, ""])
def test_comparison_preserves_input_type(value: str | float) -> None:
    condition = Condition(column="id", operator="eq", value=value)
    assert condition.value == value
    assert type(condition.value) is type(value)


@pytest.mark.parametrize(
    ("operator", "value"),
    [
        ("eq", True),
        ("eq", float("inf")),
        ("eq", None),
        ("gt", "1"),
        ("contains", ""),
        ("contains", 12),
        ("eq", "x" * 1025),
        ("is_missing", 0),
        ("eval", "anything"),
    ],
)
def test_invalid_comparison(operator: str, value: object) -> None:
    with pytest.raises(ValidationError):
        Condition.model_validate({"column": "c", "operator": operator, "value": value})


@pytest.mark.parametrize(
    ("model", "body"),
    [
        (Preview, {"max_rows": "3"}),
        (Preview, {"max_columns": 21}),
        (Selection, {"path": "data.csv"}),
        (Selection, {"filters": [{"column": "x", "operator": "not_missing"}] * 9}),
        (Measurement, {"column": " "}),
        (Measurement, {"column": "x" * 257}),
        (DuplicateCheck, {"subset": []}),
        (Grouping, {"group_by": ["x"] * 9}),
        (Grouping, {"group_by": ["x"], "operation": "sum"}),
        (BarChart, {"category": "x", "operation": "unknown"}),
    ],
)
def test_reject_unbounded_or_ambiguous_arguments(model, body) -> None:
    with pytest.raises(ValidationError):
        model.model_validate(body)
