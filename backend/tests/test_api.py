"""Verify the public API through HTTP requests, independently of a running server."""

import pytest
from fastapi.testclient import TestClient

from noviq import __version__
from noviq.api.main import app


@pytest.fixture
def client():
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
