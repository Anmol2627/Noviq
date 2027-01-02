"""HTTP contracts and workspace isolation for synthetic datasets."""

import logging
from collections.abc import Iterator
from io import BytesIO
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook

from noviq import storage
from noviq.analytics.tabular import MAX_FILE_BYTES
from noviq.api import datasets
from noviq.api.main import create_app
from noviq.api.requests import logger
from noviq.workspace import initialize

CSV = b"id,value\n007,private-data\n008,\n"


def headers(root: Path) -> dict[str, str]:
    return {"Authorization": "Bearer " + (root / "workspace.key").read_text()}


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    initialize(tmp_path)
    with TestClient(create_app(tmp_path), headers=headers(tmp_path)) as client:
        yield client


def test_contract(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    post = paths["/datasets"]["post"]
    form = post["requestBody"]["content"]["multipart/form-data"]["schema"]
    assert form["required"] == ["file"]
    assert form["properties"]["file"]["format"] == "binary"
    assert "security" not in paths["/health"]["get"]
    actions = [
        op
        for path, group in paths.items()
        if path
        in {"/datasets", "/datasets/{dataset_id}", "/datasets/{dataset_id}/preview"}
        for op in group.values()
    ]
    assert len(actions) == 5
    for action in actions:
        assert action["security"] == [{"WorkspaceKey": []}]
        assert "401" in action["responses"]
        assert action["responses"]["422"]["content"]["application/json"]["schema"][
            "$ref"
        ].endswith("/APIError")


def test_auth_before_parsing_or_lookup(tmp_path: Path) -> None:
    initialize(tmp_path)
    target = f"/datasets/{uuid4()}"
    with TestClient(create_app(tmp_path)) as client:
        for method, path in [
            ("POST", "/datasets"),
            ("GET", "/datasets"),
            ("GET", target),
            ("GET", target + "/preview"),
            ("DELETE", target),
        ]:
            response = client.request(method, path)
            assert response.status_code == 401
            assert response.headers["WWW-Authenticate"] == "Bearer"
            assert response.json() == {
                "error": "unauthorized",
                "request_id": response.headers["X-Request-ID"],
            }
    assert not (tmp_path / "datasets.sqlite3").exists()


def test_lifecycle_and_redaction(
    client: TestClient,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger=logger.name)
    response = client.post("/datasets", files={"file": ("private-name.CSV", CSV)})
    assert response.status_code == 201
    metadata = response.json()
    id = metadata["id"]
    assert UUID(id).version == 4
    assert metadata == {
        "id": id,
        "format": "csv",
        "sheet": None,
        "byte_count": len(CSV),
        "row_count": 2,
        "column_count": 2,
    }
    assert client.get("/datasets").json() == [metadata]
    path = f"/datasets/{id}"
    with TestClient(create_app(tmp_path), headers=headers(tmp_path)) as restarted:
        assert restarted.get(path).json() == metadata
        preview = restarted.get(path + "/preview")
        assert preview.headers["Cache-Control"] == "no-store"
        assert preview.json()["rows"] == [["007", "private-data"], ["008", None]]
    other = tmp_path / "other"
    initialize(other)
    assert client.get(path + "/preview", headers=headers(other)).status_code == 401
    assert client.delete(path, headers=headers(other)).status_code == 401
    with TestClient(create_app(other), headers=headers(other)) as isolated:
        assert isolated.get(path).status_code == 404
    deleted = client.delete(path)
    assert deleted.status_code == 204 and not deleted.content
    assert client.get(path).status_code == 404
    assert client.get(path + "/preview").status_code == 404
    assert client.delete(path).status_code == 404
    assert client.get("/datasets").json() == []
    logs = "".join(r.message for r in caplog.records if r.name == logger.name)
    assert "/datasets/{dataset_id}/preview" in logs
    for private in (
        "private-name",
        "private-data",
        id,
        (tmp_path / "workspace.key").read_text(),
    ):
        assert private not in logs


def test_json_preview_limits(client: TestClient) -> None:
    source = b'[{"a":"007","b":1},{"a":"008","b":null}]'
    response = client.post("/datasets", files={"file": ("sales.json", source)})
    path = "/datasets/" + response.json()["id"] + "/preview"
    result = client.get(path + "?max_rows=1&max_columns=1").json()
    assert result == {
        "columns": ["a"],
        "rows": [["007"]],
        "rows_truncated": True,
        "columns_truncated": True,
        "text_truncated": False,
    }
    for params in ("max_rows=0", "max_rows=21", "max_columns=21", "max_rows=private"):
        error = client.get(path + "?" + params)
        assert error.status_code == 422 and "private" not in error.text
    assert client.get("/datasets/invalid").status_code == 422


def test_workbook_selection_is_retained(client: TestClient) -> None:
    book = Workbook()
    sheet = book.create_sheet("Sales")
    sheet.append(["id"])
    sheet.append(["007"])
    buffer = BytesIO()
    book.save(buffer)
    book.close()
    files = {"file": ("book.xlsx", buffer.getvalue())}
    assert client.post("/datasets", files=files).status_code == 422
    response = client.post("/datasets", files=files, data={"sheet": "Sales"})
    assert response.status_code == 201
    assert response.json()["sheet"] == "Sales"
    path = "/datasets/" + response.json()["id"] + "/preview"
    assert client.get(path).json()["rows"] == [["007"]]


@pytest.mark.parametrize(
    ("name", "content", "status"),
    [
        ("private.txt", CSV, 415),
        ("private.csv", b"", 422),
        ("../private.csv", CSV, 422),
        ("private.csv", b"a,b\nprivate\n", 422),
        ("private.json", CSV, 422),
        ("private.xlsx", CSV, 422),
        ("private.csv", b"x" * (MAX_FILE_BYTES + 1), 413),
    ],
)
def test_invalid_upload(
    client: TestClient, name: str, content: bytes, status: int
) -> None:
    response = client.post("/datasets", files={"file": (name, content)})
    assert response.status_code == status
    assert "private" not in response.text
    assert response.json()["request_id"] == response.headers["X-Request-ID"]
    assert client.get("/datasets").json() == []


def test_malformed_uploads(client: TestClient) -> None:
    assert client.post("/datasets", json={}).status_code == 415
    files = [("file", ("a.csv", CSV)), ("file", ("b.csv", CSV))]
    assert client.post("/datasets", files=files).status_code == 422
    assert (
        client.post("/datasets", files=files[:1], data={"other": "1"}).status_code
        == 422
    )
    body = (
        b'--a\r\nContent-Disposition: form-data; name="file"; filename="a.csv"\r\n\r\n'
        + CSV
        + b"\r\n--a\r\n"
    )
    response = client.post(
        "/datasets",
        content=body,
        headers={"Content-Type": "multipart/form-data; boundary=a"},
    )
    assert response.status_code == 422
    assert client.get("/datasets").json() == []


def test_chunked_limit(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(datasets, "MAX_BODY_BYTES", 100)
    chunks = iter(
        [
            b'--a\r\nContent-Disposition: form-data; name="file"; filename="a.csv"\r\n\r\n',
            b"x" * 101,
        ]
    )
    response = client.post(
        "/datasets",
        content=chunks,
        headers={"Content-Type": "multipart/form-data; boundary=a"},
    )
    assert response.status_code == 413
    assert client.get("/datasets").json() == []


def test_file_at_limit_is_not_truncated(client: TestClient) -> None:
    block = b"x" * 65535 + b"\n"
    content = b"id\n" + block * 79 + block[3:]
    assert len(content) == MAX_FILE_BYTES
    response = client.post("/datasets", files={"file": ("large.csv", content)})
    assert response.status_code == 201
    assert response.json()["byte_count"] == MAX_FILE_BYTES
    assert response.json()["row_count"] == 80


def test_workspace_full(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(storage, "MAX_DATASETS", 1)
    files = {"file": ("a.csv", CSV)}
    assert client.post("/datasets", files=files).status_code == 201
    response = client.post("/datasets", files=files)
    assert response.status_code == 409 and response.json()["error"] == "workspace_full"
    assert len(client.get("/datasets").json()) == 1
