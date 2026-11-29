"""Tests for independent StudentAPI log verifier and agent execution/retries."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.agent import load_variant_documentation, run_student_agent
from backend.app import create_app
from backend.config import Settings
from backend.db import Database
from backend.verifier import verify_run


@pytest.fixture()
def env(tmp_path: Path):
    db_file = tmp_path / "verifier_test.db"
    settings = Settings(
        database_path=str(db_file),
        student_api_key="sk_demo_docslab",
        gemini_api_key="fake_key_for_unit_test",
        max_agent_steps=12,
    )
    db = Database(db_file)
    app = create_app(settings=settings, db=db)
    return app, db, settings


def test_verifier_succeeds_only_on_201_then_200_within_step_limit(env) -> None:
    app, db, _ = env
    client = TestClient(app)
    headers = {"X-API-Key": "sk_demo_docslab", "X-Run-Id": "run_0001"}

    post_r = client.post(
        "/v1/students",
        headers=headers,
        json={"name": "Rahul", "email": "rahul+run_0001@example.com", "branch": "CSE"},
    )
    assert post_r.status_code == 201
    sid = post_r.json()["data"]["id"]

    # Before GET, verifier must fail even though POST returned 201
    res_no_get = verify_run(db, run_id="run_0001", steps=2)
    assert not res_no_get.success
    assert res_no_get.code == "missing_get_verification"

    get_r = client.get(f"/v1/students/{sid}", headers=headers)
    assert get_r.status_code == 200

    res_ok = verify_run(db, run_id="run_0001", steps=3)
    assert res_ok.success
    assert res_ok.code == "verified"
    assert res_ok.student_id == sid

    # Exceeding step limit must fail even if POST and GET succeeded
    res_limit = verify_run(db, run_id="run_0001", steps=13)
    assert not res_limit.success
    assert res_limit.code == "step_limit"


def test_verifier_rejects_get_before_post_or_wrong_fields(env) -> None:
    app, db, _ = env
    client = TestClient(app)
    headers = {"X-API-Key": "sk_demo_docslab", "X-Run-Id": "run_0002"}

    # Register with wrong branch
    post_r = client.post(
        "/v1/students",
        headers=headers,
        json={"name": "Rahul", "email": "rahul+run_0002@example.com", "branch": "ECE"},
    )
    assert post_r.status_code == 201
    sid = post_r.json()["data"]["id"]
    client.get(f"/v1/students/{sid}", headers=headers)

    res = verify_run(db, run_id="run_0002", steps=2)
    assert not res.success
    assert res.code == "data_mismatch"


def test_docs_isolation_between_control_and_treatment() -> None:
    ctrl_entry, ctrl_status = load_variant_documentation("control", None)
    assert ctrl_status == 200
    assert "<h1>StudentAPI v1 Reference</h1>" in ctrl_entry

    _, leak_status = load_variant_documentation("control", "index.md")
    assert leak_status == 404

    treat_entry, treat_status = load_variant_documentation("treatment", None)
    assert treat_status == 200
    assert treat_entry.startswith("# StudentAPI")

    treat_md, md_status = load_variant_documentation("treatment", "index.md#authentication")
    assert md_status == 200
    assert "## End-to-End Workflow: Create Then Fetch" in treat_md

    _, escape_status = load_variant_documentation("treatment", "../control/index.html")
    assert escape_status == 404


@pytest.mark.asyncio
async def test_agent_retries_429_without_counting_steps_and_reports_infra_error(env) -> None:
    app, db, settings = env
    db.create_run(
        run_id="run_retry",
        batch_id=None,
        experiment_type="real",
        flag_name="docs_format",
        model=settings.llm_model,
        is_mock=False,
        created_at="2026-11-28T00:00:00Z",
    )

    attempts = 0

    def flaky_llm(_contents, _config):
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            raise RuntimeError("429 RESOURCE_EXHAUSTED rate limit")
        return SimpleNamespace(
            usage_metadata=SimpleNamespace(
                prompt_token_count=50,
                candidates_token_count=10,
                thoughts_token_count=0,
                total_token_count=60,
            ),
            candidates=[
                SimpleNamespace(
                    content=SimpleNamespace(
                        parts=[SimpleNamespace(function_call=None, text="Done.")]
                    )
                )
            ],
            text="Done.",
        )

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as hc:
        res = await run_student_agent(
            run_id="run_retry",
            doc_variant="control",
            settings=settings,
            db=db,
            http_client=hc,
            llm_call_override=flaky_llm,
            retry_attempts=4,
            retry_base_seconds=0.01,
        )
    assert attempts == 3
    assert res.steps == 0  # Retries did NOT count as agent steps!
    assert res.status == "failed"  # Completed turn without tool calls; verifier would fail it

    # Exhausted retries must record infra_error
    def always_503(_contents, _config):
        raise RuntimeError("503 Service Unavailable")

    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as hc:
        res_err = await run_student_agent(
            run_id="run_retry",
            doc_variant="control",
            settings=settings,
            db=db,
            http_client=hc,
            llm_call_override=always_503,
            retry_attempts=2,
            retry_base_seconds=0.01,
        )
    assert res_err.status == "infra_error"
    assert "503" in (res_err.failure_reason or "")
    assert res_err.steps == 0
