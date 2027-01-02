"""Read-only analytics on one authorized, optionally filtered dataset."""

import json
from collections.abc import Callable
from typing import TypedDict
from uuid import UUID

import pandas as pd
from fastapi import APIRouter, HTTPException
from pydantic import JsonValue

from noviq.analytics.aggregation import GroupReport, group_and_aggregate
from noviq.analytics.cleaning import CleaningPreview, preview_cleaning
from noviq.analytics.correlation import CorrelationReport, calculate_correlation
from noviq.analytics.descriptive import NumericSummary, get_statistics
from noviq.analytics.duplicates import DuplicateReport, detect_duplicates
from noviq.analytics.filtering import filter_data
from noviq.analytics.missing_values import MissingValueReport, check_missing_values
from noviq.analytics.outliers import OutlierReport, detect_outliers
from noviq.analytics.profiling import (
    DatasetInfo,
    DatasetPreview,
    inspect_dataset,
    preview_dataset,
)
from noviq.api import analysis_models as models
from noviq.api.analysis_route import AnalysisRoute
from noviq.api.datasets import Workspace
from noviq.api.requests import APIError
from noviq.charts import create_chart
from noviq.datasets import DatasetService

router = APIRouter(
    prefix="/datasets/{dataset_id}/analytics",
    tags=["Analytics"],
    route_class=AnalysisRoute,
    responses={code: {"model": APIError} for code in (401, 404, 413, 415, 422)},
)


class FilteredPreview(TypedDict):
    row_count: int
    preview: DatasetPreview


class PlotlyFigure(TypedDict):
    data: list[dict[str, JsonValue]]
    layout: dict[str, JsonValue]


def _calculate[T, **P](
    function: Callable[P, T], *args: P.args, **kwargs: P.kwargs
) -> T:
    """Map domain validation failures without returning column names or cell values."""
    try:
        return function(*args, **kwargs)
    except ValueError:
        raise HTTPException(422) from None


def _table(
    service: DatasetService, dataset_id: UUID, selection: models.Selection | None = None
) -> pd.DataFrame:
    frame = service.load(dataset_id)
    if frame is None:
        raise HTTPException(404)
    if selection:
        for rule in selection.filters:
            frame = _calculate(
                filter_data, frame, rule.column, rule.operator, rule.value
            )
    return frame


@router.get("/schema")
def schema(dataset_id: UUID, service: Workspace) -> DatasetInfo:
    """Describe the original table and its stored column types."""
    return inspect_dataset(_table(service, dataset_id))


@router.post("/preview")
def filtered_preview(
    dataset_id: UUID, service: Workspace, args: models.Preview
) -> FilteredPreview:
    """Count all matches and return a bounded sample in source order."""
    frame = _table(service, dataset_id, args)
    return {
        "row_count": len(frame),
        "preview": preview_dataset(
            frame, max_rows=args.max_rows, max_columns=args.max_columns
        ),
    }


@router.post("/statistics")
def statistics(
    dataset_id: UUID, service: Workspace, args: models.Measurement
) -> NumericSummary:
    return _calculate(get_statistics, _table(service, dataset_id, args), args.column)


@router.post("/missing-values")
def missing_values(
    dataset_id: UUID, service: Workspace, args: models.Selection
) -> MissingValueReport:
    return check_missing_values(_table(service, dataset_id, args))


@router.post("/duplicates")
def duplicates(
    dataset_id: UUID, service: Workspace, args: models.DuplicateCheck
) -> DuplicateReport:
    return _calculate(
        detect_duplicates, _table(service, dataset_id, args), subset=args.subset
    )


@router.post("/aggregate")
def aggregate(
    dataset_id: UUID, service: Workspace, args: models.Grouping
) -> GroupReport:
    return _calculate(
        group_and_aggregate,
        _table(service, dataset_id, args),
        args.group_by,
        args.value_column,
        args.operation,
    )


@router.post("/correlation")
def correlation(
    dataset_id: UUID, service: Workspace, args: models.Pair
) -> CorrelationReport:
    return _calculate(
        calculate_correlation,
        _table(service, dataset_id, args),
        args.x_column,
        args.y_column,
    )


@router.post("/outliers")
def outliers(
    dataset_id: UUID, service: Workspace, args: models.Measurement
) -> OutlierReport:
    return _calculate(detect_outliers, _table(service, dataset_id, args), args.column)


@router.post("/cleaning-preview")
def cleaning_preview(
    dataset_id: UUID, service: Workspace, args: models.CleaningProposal
) -> CleaningPreview:
    """Estimate the effect on the selection. Positions are relative to the filtered rows."""
    return _calculate(
        preview_cleaning,
        _table(service, dataset_id, args),
        args.operation,
        column=args.column,
        replacement=args.replacement,
    )


@router.post("/bar-chart")
def bar_chart(
    dataset_id: UUID, service: Workspace, args: models.BarChart
) -> PlotlyFigure:
    """Return a Plotly horizontal bar figure as JSON without writing an artifact."""
    figure = _calculate(
        create_chart,
        _table(service, dataset_id, args),
        args.category,
        args.value_column,
        operation=args.operation,
    )
    return json.loads(figure.to_json())
