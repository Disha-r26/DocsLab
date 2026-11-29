"""Experiment runner executing the exact Flagsmith exposure -> agent -> verifier -> events order."""

from __future__ import annotations

import asyncio
import random
import uuid
from typing import Any, Literal

import httpx

from backend.agent import DocVariant, run_student_agent
from backend.config import Settings
from backend.db import Database
from backend.flagsmith_client import FlagEvaluation, FlagsmithService
from backend.student_api import utc_now_iso
from backend.verifier import verify_run

ExperimentKind = Literal["aa", "real"]


def _resolve_doc_variant(experiment_type: ExperimentKind, evaluated_variant: str) -> DocVariant:
    """In A/A check, BOTH arms strictly receive traditional control docs."""
    if experiment_type == "aa":
        return "control"
    return "treatment" if evaluated_variant == "treatment" else "control"


async def execute_single_run(
    *,
    db: Database,
    settings: Settings,
    flagsmith_service: FlagsmithService | None,
    experiment_type: ExperimentKind,
    batch_id: str | None = None,
    run_id: str | None = None,
    http_client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    """Execute one run in strict order:
    1 create & persist run_id -> 2 get_experiment_flag (exposure) -> 3 resolve docs
    -> 4 run agent -> 5 verify from StudentAPI log -> 6 track events -> 7 persist row.
    """
    is_mock = settings.mock_llm
    prefix = "mock_" if is_mock else ("aa_" if experiment_type == "aa" else "run_")
    assigned_run_id = run_id or db.next_run_id(prefix)
    flag_name = (
        settings.flagsmith_aa_flag_name
        if experiment_type == "aa"
        else settings.flagsmith_real_flag_name
    )

    # Step 1: create and persist run_id
    db.create_run(
        run_id=assigned_run_id,
        batch_id=batch_id,
        experiment_type=experiment_type,
        flag_name=flag_name,
        model="mock-llm" if is_mock else settings.llm_model,
        is_mock=is_mock,
        created_at=utc_now_iso(),
    )

    # Step 2: evaluate Flagsmith experiment flag (and record exposure for real runs)
    exposure_sent = False
    if is_mock:
        variant = random.choice(["control", "treatment"])
        eval_res = FlagEvaluation(
            flag_name=flag_name,
            variant=variant,
            value=variant,
            enabled=True,
            in_experiment=False,
            experiment_id=None,
            exposure_recorded=False,
        )
    else:
        assert flagsmith_service is not None
        eval_res = await asyncio.to_thread(
            flagsmith_service.evaluate_experiment,
            flag_name,
            assigned_run_id,
        )
        variant = "treatment" if eval_res.variant == "treatment" else "control"
        exposure_sent = eval_res.exposure_recorded

    # Step 3: determine which docs variant to load (A/A always serves control docs)
    served_docs = _resolve_doc_variant(experiment_type, variant)
    db.update_run(
        assigned_run_id,
        variant=variant,
        served_docs=served_docs,
        exposure_sent=exposure_sent,
    )

    # Step 4: run Gemini (or mock) agent
    agent_res = await run_student_agent(
        run_id=assigned_run_id,
        doc_variant=served_docs,
        settings=settings,
        db=db,
        http_client=http_client,
    )

    # Step 5: independent verification from StudentAPI request log
    if agent_res.status == "infra_error":
        final_status = "infra_error"
        failure_reason = agent_res.failure_reason
        verifier_reason = "Skipped conversion verification due to LLM infrastructure error."
        verified_success = False
    else:
        verification = verify_run(
            db,
            run_id=assigned_run_id,
            steps=agent_res.steps,
            max_steps=settings.max_agent_steps,
        )
        verified_success = verification.success
        final_status = "success" if verified_success else "failed"
        failure_reason = (
            None if verified_success else (agent_res.failure_reason or verification.code)
        )
        verifier_reason = verification.reasoning

    # Step 6: track events with identical identifier (NEVER in MOCK_LLM mode)
    events_sent: list[dict[str, Any]] = []
    if not is_mock and flagsmith_service is not None:
        if final_status != "infra_error":
            events_sent = await asyncio.to_thread(
                flagsmith_service.track_metric_events,
                identifier=assigned_run_id,
                success=verified_success,
                steps=agent_res.steps,
                total_tokens=agent_res.total_tokens,
            )

    # Step 7: persist final run telemetry
    db.update_run(
        assigned_run_id,
        status=final_status,
        failure_reason=failure_reason,
        verifier_reason=verifier_reason,
        steps=agent_res.steps,
        input_tokens=agent_res.input_tokens,
        output_tokens=agent_res.output_tokens,
        total_tokens=agent_res.total_tokens,
        latency_ms=agent_res.latency_ms,
        agent_summary=agent_res.summary,
        events_sent=events_sent,
        finished_at=utc_now_iso(),
    )
    if batch_id is not None:
        db.increment_experiment_batch_progress(batch_id)

    return db.get_run(assigned_run_id) or {}


class ExperimentRunner:
    """Manages concurrent N-run experiment batches with asyncio.Semaphore."""

    def __init__(
        self,
        *,
        db: Database,
        settings: Settings,
        flagsmith_service: FlagsmithService,
    ) -> None:
        self.db = db
        self.settings = settings
        self.flagsmith_service = flagsmith_service
        self._active_tasks: dict[str, asyncio.Task[None]] = {}

    async def start_batch(
        self,
        *,
        experiment_type: ExperimentKind,
        runs: int,
        http_client: httpx.AsyncClient | None = None,
    ) -> dict[str, Any]:
        if runs < 1 or runs > self.settings.max_runs:
            raise ValueError(f"runs must be between 1 and MAX_RUNS ({self.settings.max_runs}).")

        flag_name = (
            self.settings.flagsmith_aa_flag_name
            if experiment_type == "aa"
            else self.settings.flagsmith_real_flag_name
        )
        exp_id = (
            self.settings.flagsmith_aa_experiment_id
            if experiment_type == "aa"
            else self.settings.flagsmith_real_experiment_id
        )
        batch_id = f"batch_{experiment_type}_{uuid.uuid4().hex[:8]}"
        batch = self.db.create_experiment_batch(
            batch_id=batch_id,
            experiment_type=experiment_type,
            flag_name=flag_name,
            flagsmith_experiment_id=exp_id or None,
            requested_runs=runs,
            is_mock=self.settings.mock_llm,
            created_at=utc_now_iso(),
        )

        # Pre-allocate sequential run_ids deterministically before launching concurrent workers
        prefix = "mock_" if self.settings.mock_llm else ("aa_" if experiment_type == "aa" else "run_")
        run_ids: list[str] = []
        base_id = self.db.next_run_id(prefix)
        start_num = int(base_id[len(prefix) :])
        for offset in range(runs):
            run_ids.append(f"{prefix}{start_num + offset:04d}")

        task = asyncio.create_task(
            self._run_batch_worker(
                batch_id=batch_id,
                experiment_type=experiment_type,
                run_ids=run_ids,
                http_client=http_client,
            )
        )
        self._active_tasks[batch_id] = task
        return batch

    async def _run_batch_worker(
        self,
        *,
        batch_id: str,
        experiment_type: ExperimentKind,
        run_ids: list[str],
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        semaphore = asyncio.Semaphore(max(1, self.settings.max_concurrency))
        owns_client = http_client is None
        client = http_client or httpx.AsyncClient(
            base_url=self.settings.student_api_base_url,
            timeout=20.0,
        )

        async def _worker(rid: str) -> None:
            async with semaphore:
                await execute_single_run(
                    db=self.db,
                    settings=self.settings,
                    flagsmith_service=self.flagsmith_service,
                    experiment_type=experiment_type,
                    batch_id=batch_id,
                    run_id=rid,
                    http_client=client,
                )

        try:
            await asyncio.gather(*(_worker(rid) for rid in run_ids))
            self.db.finish_experiment_batch(
                batch_id,
                status="completed",
                finished_at=utc_now_iso(),
            )
        except Exception:
            self.db.finish_experiment_batch(
                batch_id,
                status="failed",
                finished_at=utc_now_iso(),
            )
            raise
        finally:
            if owns_client:
                await client.aclose()
            self._active_tasks.pop(batch_id, None)
