from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import URL

from backend.app.main import create_app


@pytest.fixture
def client(tmp_path) -> Iterator[TestClient]:
    database_url = URL.create("sqlite", database=str(tmp_path / "test_cases.db"))
    with TestClient(
        create_app(
            database_url,
            evidence_root=tmp_path / "evidence",
            max_upload_bytes=1024,
        )
    ) as test_client:
        yield test_client


def test_health_endpoint(client: TestClient):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_case_create_list_get_and_delete(client: TestClient):
    create_response = client.post(
        "/api/cases",
        json={
            "name": "  Incident Alpha  ",
            "description": "Synthetic test case",
            "status": "in_progress",
        },
    )

    assert create_response.status_code == 201
    created_case = create_response.json()
    assert created_case["name"] == "Incident Alpha"
    assert created_case["description"] == "Synthetic test case"
    assert created_case["status"] == "in_progress"
    assert created_case["case_id"]
    assert created_case["created_at"]
    assert created_case["updated_at"]

    list_response = client.get("/api/cases")
    assert list_response.status_code == 200
    assert [case["case_id"] for case in list_response.json()] == [created_case["case_id"]]

    get_response = client.get(f"/api/cases/{created_case['case_id']}")
    assert get_response.status_code == 200
    assert get_response.json() == created_case

    delete_response = client.delete(f"/api/cases/{created_case['case_id']}")
    assert delete_response.status_code == 204
    assert delete_response.content == b""

    missing_response = client.get(f"/api/cases/{created_case['case_id']}")
    assert missing_response.status_code == 404
    assert missing_response.json() == {"detail": "Case not found."}

    repeated_delete_response = client.delete(f"/api/cases/{created_case['case_id']}")
    assert repeated_delete_response.status_code == 404


def test_case_creation_validates_required_fields(client: TestClient):
    response = client.post("/api/cases", json={"name": "   "})

    assert response.status_code == 422
    assert client.get("/api/cases").json() == []


def test_cors_allows_only_the_local_frontend_origin(client: TestClient):
    preflight = client.options(
        "/api/cases",
        headers={
            "Origin": "http://127.0.0.1:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )

    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == "http://127.0.0.1:5173"
    assert "content-type" in preflight.headers["access-control-allow-headers"].lower()

    disallowed = client.get("/api/cases", headers={"Origin": "http://localhost:5173"})
    assert "access-control-allow-origin" not in disallowed.headers
