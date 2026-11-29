"""Tests for Flagsmith event ordering, identifier stability, A/A isolation, and mock exclusion."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.config import Settings
from backend.db import Database
from backend.experiment import execute_single_run
from backend.flagsmith_client import FlagEvaluation


class FakeFlagsmithService:
    """In-memory spy verifying exact exposure-before-agent-before-events order and identifier."""

    def __init__(self, forced_variant: str = "treatment") -> None:
        self.forced_variant = forced_variant
        self.call_log: list[tuple[str, str, dict]] = []

    def evaluate_experiment(self, flag_name: str, identifier: str) -> FlagEvaluation:
        self.call_log.append(("evaluate_experiment", identifier, {"flag": flag_name}))
        return FlagEvaluation(
            flag_name=flag_name,
            variant=self.forced_variant,
            value=self.forced_variant,
            enabled=True,
            in_experiment=True,
            experiment_id=999,
            exposure_recorded=True,
        )

    def evaluate_plain(self, flag_name: str, identifier: str) -> FlagEvaluation:
        self.call_log.append(("evaluate_plain", identifier, {"flag": flag_name}))
        return FlagEvaluation(
            flag_name=flag_name,
            variant=self.forced_variant,
            value=self.forced_variant,
            enabled=True,
            in_experiment=False,
            experiment_id=None,
            exposure_recorded=False,
        )

    def track_metric_events(
        self,
        *,
        identifier: str,
        success: bool,
        steps: int,
        total_tokens: int,
    ) -> list[dict]:
        sent = []
        if success:
            ev = {"event": "task_success", "identifier": identifier, "value": None}
            self.call_log.append(("track_event", identifier, ev))
            sent.append(ev)
        for name, val in [("agent_steps", steps), ("token_usage", total_tokens)]:
            ev = {"event": name, "identifier": identifier, "value": val}
            self.call_log.append(("track_event", identifier, ev))
            sent.append(ev)
        return sent

    def flush_and_close(self) -> None:
        return None


@pytest.mark.asyncio
async def test_event_ordering_identifier_stability_and_aa_docs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db = Database(tmp_path / "events.db")
    settings = Settings(
        database_path=str(tmp_path / "events.db"),
        student_api_key="sk_demo_docslab",
        gemini_api_key="fake_key",
        mock_llm=False,
    )
    fake_fs = FakeFlagsmithService(forced_variant="treatment")
    app = create_app(settings=settings, db=db, flagsmith_service=fake_fs)  # type: ignore[arg-type]

    observed_doc_variants: list[str] = []

    async def fake_run_agent(*, run_id: str, doc_variant: str, settings: Settings, db: Database, http_client=None, **_kwargs):
        observed_doc_variants.append(doc_variant)
        assert fake_fs.call_log[0][0] == "evaluate_experiment"
        assert fake_fs.call_log[0][1] == run_id
        # Perform valid StudentAPI create + fetch during agent execution
        r1 = await http_client.post(
            "/v1/students",
            headers={"X-API-Key": "sk_demo_docslab", "X-Run-Id": run_id},
            json={"name": "Rahul", "email": f"rahul+{run_id}@example.com", "branch": "CSE"},
        )
        sid = r1.json()["data"]["id"]
        await http_client.get(
            f"/v1/students/{sid}",
            headers={"X-API-Key": "sk_demo_docslab", "X-Run-Id": run_id},
        )
        from backend.agent import AgentResult

        return AgentResult(
            status="failed",
            failure_reason=None,
            steps=3,
            input_tokens=200,
            output_tokens=50,
            total_tokens=250,
            latency_ms=42.0,
            summary="Created and verified Rahul.",
        )

    monkeypatch.setattr("backend.experiment.run_student_agent", fake_run_agent)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as hc:
        # 1. A/A run: Flagsmith assigns treatment, but BOTH arms must serve control HTML docs!
        aa_run = await execute_single_run(
            db=db,
            settings=settings,
            flagsmith_service=fake_fs,  # type: ignore[arg-type]
            experiment_type="aa",
            http_client=hc,
        )

    assert aa_run["run_id"] == "aa_0001"
    assert aa_run["variant"] == "treatment"
    assert aa_run["served_docs"] == "control"
    assert observed_doc_variants == ["control"]
    assert aa_run["status"] == "success"
    assert aa_run["exposure_sent"] is True

    # Verify strict order & identical identifier across exposure + all 3 events
    assert [c[0] for c in fake_fs.call_log] == [
        "evaluate_experiment",
        "track_event",
        "track_event",
        "track_event",
    ]
    assert all(c[1] == "aa_0001" for c in fake_fs.call_log)
    assert [c[2]["event"] for c in fake_fs.call_log[1:]] == [
        "task_success",
        "agent_steps",
        "token_usage",
    ]


@pytest.mark.asyncio
async def test_mock_llm_sends_zero_flagsmith_events_and_is_excluded_from_stats(tmp_path: Path) -> None:
    db = Database(tmp_path / "mock.db")
    settings = Settings(
        database_path=str(tmp_path / "mock.db"),
        student_api_key="sk_demo_docslab",
        mock_llm=True,
    )
    fake_fs = FakeFlagsmithService(forced_variant="treatment")
    app = create_app(settings=settings, db=db, flagsmith_service=fake_fs)  # type: ignore[arg-type]

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as hc:
        mock_run = await execute_single_run(
            db=db,
            settings=settings,
            flagsmith_service=fake_fs,  # type: ignore[arg-type]
            experiment_type="real",
            http_client=hc,
        )

    assert mock_run["run_id"] == "mock_0001"
    assert mock_run["is_mock"] is True
    assert mock_run["status"] == "success"
    assert mock_run["exposure_sent"] is False
    assert mock_run["events_sent"] == []
    assert fake_fs.call_log == []  # ZERO calls to Flagsmith!

    client = TestClient(app)
    overview = client.get("/api/overview").json()
    assert overview["real_stats"]["total_runs"] == 0
    assert overview["real_stats"]["mock_runs_excluded"] == 1


def test_dashboard_api_endpoints_and_rollout_verify_no_exposure(tmp_path: Path) -> None:
    db = Database(tmp_path / "dash.db")
    settings = Settings(
        database_path=str(tmp_path / "dash.db"),
        student_api_key="sk_demo_docslab",
        gemini_api_key="super_secret_gemini_key_12345",
        flagsmith_environment_key="env_key_999999999",
        flagsmith_admin_api_key="super_secret_admin_key_99999",
        mock_llm=True,
    )
    fake_fs = FakeFlagsmithService(forced_variant="treatment")
    app = create_app(settings=settings, db=db, flagsmith_service=fake_fs)  # type: ignore[arg-type]
    client = TestClient(app)

    # Settings must NEVER expose raw secrets
    settings_resp = client.get("/api/settings")
    assert settings_resp.status_code == 200
    raw_text = settings_resp.text
    assert "super_secret_gemini_key_12345" not in raw_text
    assert "super_secret_admin_key_99999" not in raw_text
    assert settings_resp.json()["llm"]["has_gemini_api_key"] is True
    assert settings_resp.json()["flagsmith"]["has_admin_api_key"] is True

    # Docs comparison endpoint returns all three docs
    docs_resp = client.get("/api/docs/comparison")
    assert docs_resp.status_code == 200
    docs_json = docs_resp.json()
    assert "<h1>StudentAPI v1 Reference</h1>" in docs_json["control_html"]
    assert "# StudentAPI Reference" in docs_json["treatment_md"]
    assert docs_json["llms_txt"].startswith("# StudentAPI")

    # Verify rollout endpoint works and records ZERO exposures
    verify_resp = client.post("/api/rollout/verify", json={"count": 2})
    assert verify_resp.status_code == 200
    v_runs = verify_resp.json()["runs"]
    assert len(v_runs) == 2
    assert all(r["experiment_type"] == "verify_rollout" for r in v_runs)
    assert all(r["exposure_sent"] is False for r in v_runs)
