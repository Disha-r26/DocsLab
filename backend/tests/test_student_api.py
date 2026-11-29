"""M1 tests for StudentAPI (/v1) and SQLite request log persistence."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.config import Settings
from backend.db import Database


@pytest.fixture()
def app_and_db(tmp_path: Path):
    db_file = tmp_path / "test_docslab.db"
    settings = Settings(database_path=str(db_file), student_api_key="sk_demo_docslab")
    db = Database(db_file)
    app = create_app(settings=settings, db=db)
    return app, db, db_file


def test_auth_required_and_runs_before_validation(app_and_db) -> None:
    app, db, _ = app_and_db
    client = TestClient(app)

    r1 = client.post(
        "/v1/students",
        headers={"X-Run-Id": "run_auth_1"},
        content="not-json",
    )
    assert r1.status_code == 401
    assert r1.json()["error"]["code"] == "unauthorized"

    r2 = client.post(
        "/v1/students",
        headers={"X-API-Key": "wrong_key", "X-Run-Id": "run_auth_1"},
        json={"name": "Rahul", "email": "rahul@example.com", "branch": "CSE"},
    )
    assert r2.status_code == 401
    assert r2.json()["error"]["code"] == "unauthorized"

    logs = db.get_api_requests(run_id="run_auth_1")
    assert len(logs) == 2
    assert [row["status_code"] for row in logs] == [401, 401]


def test_create_and_fetch_student_happy_path_and_persistence(app_and_db) -> None:
    app, db, db_file = app_and_db
    client = TestClient(app)
    headers = {"X-API-Key": "sk_demo_docslab", "X-Run-Id": "run_0001"}

    create_resp = client.post(
        "/v1/students",
        headers=headers,
        json={
            "name": "Rahul",
            "email": "rahul+run_0001@example.com",
            "branch": "CSE",
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.json()["data"]
    assert created["id"].startswith("stu_")
    assert created["name"] == "Rahul"
    assert created["email"] == "rahul+run_0001@example.com"
    assert created["branch"] == "CSE"
    assert created["created_at"]

    fetch_resp = client.get(
        f"/v1/students/{created['id']}",
        headers=headers,
    )
    assert fetch_resp.status_code == 200
    assert fetch_resp.json()["data"] == created

    # Verify SQLite persistence with a brand-new app/db instance
    fresh_db = Database(db_file)
    fresh_app = create_app(
        settings=Settings(database_path=str(db_file), student_api_key="sk_demo_docslab"),
        db=fresh_db,
    )
    fresh_client = TestClient(fresh_app)
    persisted_resp = fresh_client.get(
        f"/v1/students/{created['id']}",
        headers={"X-API-Key": "sk_demo_docslab"},
    )
    assert persisted_resp.status_code == 200
    assert persisted_resp.json()["data"] == created

    logs = fresh_db.get_api_requests(run_id="run_0001")
    assert len(logs) == 2
    assert logs[0]["method"] == "POST"
    assert logs[0]["path"] == "/v1/students"
    assert logs[0]["status_code"] == 201
    assert logs[1]["method"] == "GET"
    assert logs[1]["path"] == f"/v1/students/{created['id']}"
    assert logs[1]["status_code"] == 200
    assert "x-run-id" not in {k.lower() for k in logs[0]["request_headers"]}


def test_all_valid_branches(app_and_db) -> None:
    app, _, _ = app_and_db
    client = TestClient(app)
    headers = {"X-API-Key": "sk_demo_docslab"}

    for idx, branch in enumerate(("CSE", "ECE", "EEE", "ME", "CE")):
        resp = client.post(
            "/v1/students",
            headers=headers,
            json={
                "name": f"Student {idx}",
                "email": f"s{idx}@example.com",
                "branch": branch,
            },
        )
        assert resp.status_code == 201
        assert resp.json()["data"]["branch"] == branch


def test_duplicate_email_returns_409(app_and_db) -> None:
    app, _, _ = app_and_db
    client = TestClient(app)
    headers = {"X-API-Key": "sk_demo_docslab"}

    r1 = client.post(
        "/v1/students",
        headers=headers,
        json={"name": "Rahul", "email": "rahul+dup@example.com", "branch": "CSE"},
    )
    assert r1.status_code == 201

    r2 = client.post(
        "/v1/students",
        headers=headers,
        json={"name": "Rahul Two", "email": "RAHUL+dup@example.com", "branch": "ECE"},
    )
    assert r2.status_code == 409
    err = r2.json()["error"]
    assert err["code"] == "duplicate_email"
    assert err["field"] == "email"
    assert err["message"]


@pytest.mark.parametrize(
    ("raw_body", "expected_field"),
    [
        ("", None),
        ("{bad json", None),
        ("[]", None),
        (json.dumps({"email": "a@example.com", "branch": "CSE"}), "name"),
        (json.dumps({"name": "   ", "email": "a@example.com", "branch": "CSE"}), "name"),
        (json.dumps({"name": "Rahul", "email": "not-an-email", "branch": "CSE"}), "email"),
        (json.dumps({"name": "Rahul", "email": "rahul@localhost", "branch": "CSE"}), "email"),
        (json.dumps({"name": "Rahul", "email": "a@example.com", "branch": "CS"}), "branch"),
        (json.dumps({"name": "Rahul", "email": "a@example.com", "branch": "cse"}), "branch"),
        (
            json.dumps(
                {
                    "name": "Rahul",
                    "email": "a@example.com",
                    "branch": "CSE",
                    "department": "CSE",
                }
            ),
            "department",
        ),
    ],
)
def test_validation_errors_422_shape(app_and_db, raw_body: str, expected_field: str | None) -> None:
    app, _, _ = app_and_db
    client = TestClient(app)
    resp = client.post(
        "/v1/students",
        headers={"X-API-Key": "sk_demo_docslab", "Content-Type": "application/json"},
        content=raw_body,
    )
    assert resp.status_code == 422
    body = resp.json()
    assert set(body.keys()) == {"error"}
    assert set(body["error"].keys()) == {"code", "message", "field"}
    assert isinstance(body["error"]["code"], str) and body["error"]["code"]
    assert isinstance(body["error"]["message"], str) and body["error"]["message"]
    assert body["error"]["field"] == expected_field


def test_get_student_not_found_404(app_and_db) -> None:
    app, db, _ = app_and_db
    client = TestClient(app)
    resp = client.get(
        "/v1/students/stu_doesnotexist",
        headers={"X-API-Key": "sk_demo_docslab", "X-Run-Id": "run_404"},
    )
    assert resp.status_code == 404
    err = resp.json()["error"]
    assert err["code"] == "not_found"
    assert err["field"] == "id"

    logs = db.get_api_requests(run_id="run_404")
    assert len(logs) == 1
    assert logs[0]["status_code"] == 404
