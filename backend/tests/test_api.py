"""Verify the public API through HTTP requests, independently of a running server."""

import json
import logging
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from uuid import UUID

import pytest
from fastapi import HTTPException, Request
from fastapi.testclient import TestClient
from starlette.responses import StreamingResponse

from noviq import __version__
from noviq.api.main import app, create_app
from noviq.api.requests import logger


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as client:
        yield client


def test_health(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__}


def test_docs_describe_health(client: TestClient) -> None:
    docs = client.get("/docs")
    assert docs.status_code == 200
    assert "/openapi.json" in docs.text
    schema = client.get("/openapi.json").json()
    assert schema["info"]["version"] == __version__
    responses = schema["paths"]["/health"]["get"]["responses"]
    assert responses["200"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/Health"
    }
    assert responses["500"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/APIError"
    }


@pytest.fixture
def probe() -> Iterator[TestClient]:
    """Exercise failure modes without shipping test routes in the real app."""
    service = create_app()

    @service.post("/probe/{name}")
    async def probe_route(request: Request, name: str, data: dict[str, int]) -> str:
        if name == "fail":
            raise ValueError("private exception")
        if name == "reject":
            raise HTTPException(400, detail="private detail")
        return str(request.state.request_id)

    @service.get("/stream")
    async def stream() -> StreamingResponse:
        def chunks() -> Iterator[bytes]:
            yield b"started"
            raise ValueError("private stream error")

        return StreamingResponse(chunks())

    with TestClient(service) as client:
        yield client


@pytest.fixture
def events(caplog: pytest.LogCaptureFixture) -> pytest.LogCaptureFixture:
    caplog.set_level(logging.INFO, logger=logger.name)
    return caplog


@pytest.mark.parametrize(
    ("method", "path", "status", "code"),
    [
        ("GET", "/private?token=private", 404, "not_found"),
        ("POST", "/health", 405, "method_not_allowed"),
        ("POST", "/probe/private", 422, "invalid_request"),
        ("POST", "/probe/reject", 400, "http_error"),
        ("POST", "/probe/fail", 500, "internal_error"),
    ],
)
def test_safe_errors(
    probe: TestClient,
    events: pytest.LogCaptureFixture,
    method: str,
    path: str,
    status: int,
    code: str,
) -> None:
    response = probe.request(
        method,
        path,
        headers={"X-Request-ID": "private", "Authorization": "private"},
        json={"private": "private" if status == 422 else 1},
    )
    assert response.status_code == status
    request_id = response.headers["X-Request-ID"]
    assert UUID(request_id).version == 4
    assert response.json() == {"error": code, "request_id": request_id}
    if status == 405:
        assert "GET" in response.headers["Allow"]
    assert "private" not in events.text
    (event,) = [
        json.loads(record.message)
        for record in events.records
        if record.name == logger.name
    ]
    assert event["request_id"] == request_id
    assert event["status"] == status
    assert event["outcome"] == ("server_error" if status == 500 else "client_error")
    if status == 404:
        assert event["route"] is None


def test_concurrent_requests_keep_distinct_ids(
    probe: TestClient,
    events: pytest.LogCaptureFixture,
) -> None:
    def call(index: int) -> str:
        response = probe.post(
            f"/probe/private{index}?value=private", json={"private": index}
        )
        assert response.status_code == 200
        assert response.json() == response.headers["X-Request-ID"]
        return response.json()

    with ThreadPoolExecutor(max_workers=4) as pool:
        ids = set(pool.map(call, range(12)))
    records = [json.loads(r.message) for r in events.records if r.name == logger.name]
    assert len(ids) == len(records) == 12
    assert ids == {record["request_id"] for record in records}
    for record in records:
        assert record.pop("duration_ms") >= 0
        assert record.pop("request_id") in ids
        assert record == {
            "event": "http_request",
            "route": "/probe/{name}",
            "method": "POST",
            "status": 200,
            "outcome": "success",
        }


def test_stream_failure_keeps_sent_status_and_marks_failure(
    probe: TestClient,
    events: pytest.LogCaptureFixture,
) -> None:
    with pytest.raises(RuntimeError, match="Response interrupted"):
        probe.get("/stream")
    (event,) = [json.loads(r.message) for r in events.records if r.name == logger.name]
    assert event["status"] == 200
    assert event["outcome"] == "server_error"
    assert "private" not in events.text
