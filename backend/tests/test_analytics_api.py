"""Compare the public analytics contract with direct calls on the same bytes."""

import json
import logging
from collections.abc import Iterator
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from noviq.analytics.aggregation import group_and_aggregate
from noviq.analytics.cleaning import preview_cleaning
from noviq.analytics.correlation import calculate_correlation
from noviq.analytics.csv_loader import load_csv
from noviq.analytics.descriptive import get_statistics
from noviq.analytics.duplicates import detect_duplicates
from noviq.analytics.filtering import filter_data
from noviq.analytics.missing_values import check_missing_values
from noviq.analytics.outliers import detect_outliers
from noviq.analytics.profiling import inspect_dataset, preview_dataset
from noviq.api.analysis_route import MAX_ARGUMENT_BYTES, MAX_RESULT_BYTES
from noviq.api.main import create_app
from noviq.api.requests import logger
from noviq.charts import create_chart
from noviq.storage import DatasetStore
from noviq.workspace import initialize

CSV = (
    b"id,region,units,sales\n"
    b"007,North,1,10\n7,North,2,20\n009,South,3,\n"
    b"010,South,4,40\n010,South,4,40\n011,North,5,50\n012,North,6,1000\n"
)
ACTIONS = {
    "schema",
    "preview",
    "statistics",
    "missing-values",
    "duplicates",
    "aggregate",
    "correlation",
    "outliers",
    "cleaning-preview",
    "bar-chart",
}


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    initialize(tmp_path)
    token = (tmp_path / "workspace.key").read_text()
    with TestClient(
        create_app(tmp_path), headers={"Authorization": f"Bearer {token}"}
    ) as client:
        yield client


def upload(client: TestClient, name: str, source: bytes) -> str:
    response = client.post("/datasets", files={"file": (name, source)})
    assert response.status_code == 201
    return f"/datasets/{response.json()['id']}/analytics"


@pytest.fixture
def base(client: TestClient) -> str:
    return upload(client, "example.csv", CSV)


def test_openapi_and_unauthorized_routes(client: TestClient, tmp_path: Path) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    prefix = "/datasets/{dataset_id}/analytics/"
    assert {p.removeprefix(prefix) for p in paths if p.startswith(prefix)} == ACTIONS
    for action in ACTIONS:
        method = "get" if action == "schema" else "post"
        op = paths[prefix + action][method]
        assert op["security"] == [{"WorkspaceKey": []}]
        assert "application/json" in op["responses"]["200"]["content"]
        if method == "post":
            assert op["requestBody"]["required"]
        target = prefix.replace("{dataset_id}", str(uuid4())) + action
        result = client.request(
            method, target, headers={"Authorization": "Bearer invalid"}, json={}
        )
        assert result.status_code == 401
    assert not (tmp_path / "datasets.sqlite3").exists()


@pytest.mark.parametrize("filtered", [False, True])
def test_all_results_match_python_and_preserve_source(
    client: TestClient,
    base: str,
    tmp_path: Path,
    filtered: bool,
) -> None:
    path = tmp_path / "local.csv"
    path.write_bytes(CSV)
    frame = load_csv(path)
    assert client.get(base + "/schema").json() == inspect_dataset(frame)
    filters = []
    if filtered:
        filters = [
            {"column": "units", "operator": "gte", "value": 2},
            {"column": "region", "operator": "eq", "value": "South"},
        ]
        frame = filter_data(
            filter_data(frame, "units", "gte", 2), "region", "eq", "South"
        )
    metric = {"value_column": "sales", "operation": "sum"}
    expected = {
        "preview": (
            {"max_rows": 2},
            {"row_count": len(frame), "preview": preview_dataset(frame, max_rows=2)},
        ),
        "statistics": ({"column": "sales"}, get_statistics(frame, "sales")),
        "missing-values": ({}, check_missing_values(frame)),
        "duplicates": ({"subset": ["id"]}, detect_duplicates(frame, subset=["id"])),
        "aggregate": (
            {"group_by": ["region"], **metric},
            group_and_aggregate(frame, "region", "sales", "sum"),
        ),
        "correlation": (
            {"x_column": "units", "y_column": "sales"},
            calculate_correlation(frame, "units", "sales"),
        ),
        "outliers": ({"column": "sales"}, detect_outliers(frame, "sales")),
        "cleaning-preview": (
            {"operation": "fill_missing", "column": "sales", "replacement": "0"},
            preview_cleaning(frame, "fill_missing", column="sales", replacement="0"),
        ),
        "bar-chart": (
            {"category": "region", **metric},
            json.loads(
                create_chart(frame, "region", "sales", operation="sum").to_json()
            ),
        ),
    }
    for action, (body, answer) in expected.items():
        response = client.post(f"{base}/{action}", json={"filters": filters, **body})
        assert response.status_code == 200, action
        assert response.headers["Cache-Control"] == "no-store"
        assert response.json() == answer, action
    proposal = expected["cleaning-preview"][1]
    assert proposal["applied"] is False
    assert proposal["sample"][0] == {
        "row_position": 0 if filtered else 2,
        "before": None,
        "after": "0",
    }
    if filtered:
        assert expected["correlation"][1]["undefined_reason"] == "constant_input"
    assert expected["bar-chart"][1]["data"][0]["x"] == (
        [80] if filtered else [1080, 80]
    )
    dataset_id = UUID(base.split("/")[2])
    assert DatasetStore(tmp_path / "datasets.sqlite3").source(dataset_id) == (
        "csv",
        None,
        CSV,
    )


def test_zero_matches_and_comparison_types(client: TestClient, base: str) -> None:
    for value, count in [("007", 1), (7, 2), ("unknown", 0)]:
        body = {"filters": [{"column": "id", "operator": "eq", "value": value}]}
        assert client.post(base + "/preview", json=body).json()["row_count"] == count
    missing = client.post(base + "/missing-values", json=body).json()
    assert missing["columns"][0]["missing_percentage"] is None
    assert (
        client.post(base + "/statistics", json={**body, "column": "sales"}).status_code
        == 422
    )
    assert client.post(base + "/preview", json={}).json()["row_count"] == 7


@pytest.mark.parametrize(
    ("action", "body"),
    [
        ("statistics", {"column": "private-column"}),
        ("statistics", {"column": "region"}),
        (
            "preview",
            {"filters": [{"column": "units", "operator": "gte", "value": True}]},
        ),
        (
            "preview",
            {
                "filters": [
                    {"column": "id", "operator": "eq", "value": 9007199254740993}
                ]
            },
        ),
        ("duplicates", {"subset": ["id", "id"]}),
        ("aggregate", {"group_by": ["region"], "operation": "sum"}),
        ("correlation", {"x_column": "units", "y_column": "units"}),
        ("outliers", {"column": "region"}),
        (
            "cleaning-preview",
            {"operation": "fill_missing", "column": "sales", "apply": True},
        ),
        (
            "cleaning-preview",
            {
                "operation": "trim_whitespace",
                "column": "sales",
                "replacement": "private",
            },
        ),
        ("bar-chart", {"category": "region", "path": "private-path"}),
    ],
)
def test_safe_rejections(
    client: TestClient, base: str, action: str, body: dict
) -> None:
    response = client.post(f"{base}/{action}", json=body)
    assert response.status_code == 422
    assert response.json() == {
        "error": "invalid_request",
        "request_id": response.headers["X-Request-ID"],
    }


@pytest.mark.parametrize(
    "raw",
    [
        b'{"filters":[],"filters":[]}',
        b"{",
        b'{"filters":[{"column":"id","operator":"eq","value":1.00000000000000001}]}',
        b'{"filters":[{"column":"id","operator":"eq","value":NaN}]}',
    ],
)
def test_strict_json(client: TestClient, base: str, raw: bytes) -> None:
    response = client.post(
        base + "/preview", content=raw, headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 422


def test_wire_limits(client: TestClient, base: str) -> None:
    headers = {"Content-Type": "application/json"}
    raw = b"{}" + b" " * (MAX_ARGUMENT_BYTES - 2)
    assert (
        client.post(base + "/preview", content=raw, headers=headers).status_code == 200
    )
    for content in (raw + b" ", iter([raw, b" "])):
        response = client.post(base + "/preview", content=content, headers=headers)
        assert response.status_code == 413
        assert response.json()["error"] == "request_too_large"
        assert response.json()["request_id"] == response.headers["X-Request-ID"]
    assert (
        client.post(
            base + "/preview", content=b"{}", headers={"Content-Type": "text/plain"}
        ).status_code
        == 415
    )
    large = upload(
        client, "large.json", json.dumps([{"key": "x" * MAX_RESULT_BYTES}]).encode()
    )
    rejected = client.post(large + "/aggregate", json={"group_by": ["key"]})
    assert rejected.status_code == 422
    assert rejected.json() == {
        "error": "result_too_large",
        "request_id": rejected.headers["X-Request-ID"],
    }
    assert client.post(large + "/preview", json={}).json()["preview"]["text_truncated"]


def test_redaction_and_deleted_dataset(
    client: TestClient, base: str, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger=logger.name)
    target = base + "/preview"
    body = {
        "filters": [{"column": "region", "operator": "eq", "value": "private-input"}]
    }
    response = client.post(target, json=body)
    assert response.status_code == 200
    assert response.headers["X-Request-ID"] in caplog.text
    assert "/datasets/{dataset_id}/analytics/preview" in caplog.text
    assert "private-input" not in caplog.text and base not in caplog.text
    assert client.delete(base.removesuffix("/analytics")).status_code == 204
    assert client.post(target, json=body).status_code == 404
    assert client.get(base + "/schema").status_code == 404
