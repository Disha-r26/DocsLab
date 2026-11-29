"""Server-side Flagsmith Admin proxy, Bayesian verdict logic, and rollout verification."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from backend.agent import run_student_agent
from backend.config import Settings
from backend.db import Database
from backend.experiment import ExperimentKind
from backend.flagsmith_client import FlagsmithService
from backend.student_api import utc_now_iso
from backend.verifier import verify_run

REFRESH_COOLDOWN_SECONDS = 300


def _parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None


def _evaluate_decision_rule(
    *,
    primary_metric_payload: dict[str, Any] | None,
    srm_p_value: float | None,
) -> dict[str, Any]:
    """Apply pre-registered decision criteria:
    - >= 50 exposures per arm (control and treatment)
    - Win probability >= 95%
    - 95% credible interval excludes 0
    - No SRM warning (srm_p_value is None or >= 0.01)
    """
    reasons: list[str] = []
    if not primary_metric_payload:
        return {
            "winner": None,
            "conclusive": False,
            "headline": "Inconclusive experiment. More runs are needed.",
            "reasons": ["No primary metric (task_success) results payload available yet."],
            "srm_warning": False,
        }

    variants = primary_metric_payload.get("variants") or {}
    ctrl_n = int((variants.get("control") or {}).get("n") or 0)
    treat_n = int((variants.get("treatment") or {}).get("n") or 0)
    if ctrl_n < 50 or treat_n < 50:
        reasons.append(
            f"Minimum 50 exposures per arm not reached (control={ctrl_n}, treatment={treat_n})."
        )

    srm_warning = srm_p_value is not None and srm_p_value < 0.01
    if srm_warning:
        reasons.append(f"Sample Ratio Mismatch detected (srm_p_value={srm_p_value:.4f} < 0.01).")

    inference = (primary_metric_payload.get("inference") or {}).get("treatment")
    win_prob: float | None = None
    ci_low: float | None = None
    ci_high: float | None = None
    if isinstance(inference, dict):
        # Support both proportion (0..1) and percentage (0..100) conventions safely
        raw_wp = inference.get("win_probability") or inference.get("chance_to_be_best")
        if raw_wp is not None:
            win_prob = float(raw_wp)
        ci = inference.get("credible_interval") or inference.get("ci_95") or {}
        if isinstance(ci, dict):
            ci_low = ci.get("lower") if ci.get("lower") is not None else ci.get("low")
            ci_high = ci.get("upper") if ci.get("upper") is not None else ci.get("high")
        elif isinstance(ci, (list, tuple)) and len(ci) >= 2:
            ci_low, ci_high = ci[0], ci[1]

        wp_pct = win_prob * 100.0 if (win_prob is not None and win_prob <= 1.0) else win_prob
        if wp_pct is None or wp_pct < 95.0:
            reasons.append(
                f"Win probability is below 95% ({wp_pct:.1f}%)." if wp_pct is not None else "Win probability not computed yet."
            )
        if ci_low is None or ci_high is None:
            reasons.append("95% credible interval is not available yet.")
        elif float(ci_low) <= 0.0 <= float(ci_high):
            reasons.append(f"95% credible interval crosses 0 ([{ci_low}, {ci_high}]).")
    else:
        reasons.append("Flagsmith Bayesian inference is still collecting data (requires >=50 identities and >=5 conversions per arm).")

    conclusive = len(reasons) == 0
    winner = None
    if conclusive and isinstance(inference, dict):
        winner = "treatment" if (ci_low or 0) > 0 else "control"

    return {
        "winner": winner,
        "conclusive": conclusive,
        "headline": (
            f"Conclusive winner: {winner}"
            if conclusive
            else "Inconclusive experiment. More runs are needed."
        ),
        "reasons": reasons,
        "srm_warning": srm_warning,
    }


async def fetch_experiment_bundle(
    *,
    experiment_type: ExperimentKind,
    settings: Settings,
    flagsmith_service: FlagsmithService,
    db: Database,
) -> dict[str, Any]:
    """Fetch Flagsmith experiment metadata + Bayesian results + local DB stats."""
    exp_id = (
        settings.flagsmith_aa_experiment_id
        if experiment_type == "aa"
        else settings.flagsmith_real_experiment_id
    )
    flag_name = (
        settings.flagsmith_aa_flag_name
        if experiment_type == "aa"
        else settings.flagsmith_real_flag_name
    )
    local_stats = db.get_local_stats(experiment_type=experiment_type)

    dashboard_url = None
    if settings.flagsmith_project_id and settings.flagsmith_environment_key and exp_id:
        base = settings.flagsmith_dashboard_url.rstrip("/")
        dashboard_url = (
            f"{base}/project/{settings.flagsmith_project_id}"
            f"/environment/{settings.flagsmith_environment_key}/experiments/{exp_id}"
        )

    if not exp_id:
        return {
            "experiment_type": experiment_type,
            "experiment_id": None,
            "flag_name": flag_name,
            "flagsmith_configured": False,
            "flagsmith_error": "Experiment ID not set in .env.",
            "dashboard_url": dashboard_url,
            "experiment": None,
            "flagsmith_results": None,
            "decision": _evaluate_decision_rule(primary_metric_payload=None, srm_p_value=None),
            "local_stats": local_stats,
        }

    if not settings.flagsmith_admin_api_key or not settings.flagsmith_environment_key:
        return {
            "experiment_type": experiment_type,
            "experiment_id": exp_id,
            "flag_name": flag_name,
            "flagsmith_configured": False,
            "flagsmith_error": (
                "FLAGSMITH_ADMIN_API_KEY is required in .env for server-side Flagsmith Results proxy."
            ),
            "dashboard_url": dashboard_url,
            "experiment": None,
            "flagsmith_results": None,
            "decision": _evaluate_decision_rule(primary_metric_payload=None, srm_p_value=None),
            "local_stats": local_stats,
        }

    env_key = settings.flagsmith_environment_key
    try:
        exp_detail = await flagsmith_service.admin_get(
            f"environments/{env_key}/experiments/{exp_id}/"
        )
        raw_results = await flagsmith_service.admin_get(
            f"environments/{env_key}/experiments/{exp_id}/results/"
        )
    except Exception as exc:
        return {
            "experiment_type": experiment_type,
            "experiment_id": exp_id,
            "flag_name": flag_name,
            "flagsmith_configured": True,
            "flagsmith_error": f"Flagsmith Admin API error: {exc}",
            "dashboard_url": dashboard_url,
            "experiment": None,
            "flagsmith_results": None,
            "decision": _evaluate_decision_rule(primary_metric_payload=None, srm_p_value=None),
            "local_stats": local_stats,
        }

    results_block = (raw_results or {}).get("results") or {}
    payload = results_block.get("payload") or {}
    metrics_map = {m["metric"]: m for m in (exp_detail.get("metrics") or [])}

    enriched_metrics: list[dict[str, Any]] = []
    primary_payload: dict[str, Any] | None = None
    for mp in payload.get("metrics") or []:
        mid = mp.get("metric_id")
        meta = metrics_map.get(mid, {})
        enriched = {
            **mp,
            "metric_name": meta.get("metric_name", f"metric_{mid}"),
            "aggregation": meta.get("aggregation"),
            "direction": meta.get("direction"),
            "expected_direction": meta.get("expected_direction"),
        }
        enriched_metrics.append(enriched)
        if meta.get("metric_name") == "task_success":
            primary_payload = enriched

    refresh_requested_at = _parse_iso(results_block.get("refresh_requested_at"))
    cooldown_remaining = 0
    if refresh_requested_at is not None:
        elapsed = (datetime.now(timezone.utc) - refresh_requested_at).total_seconds()
        if elapsed < REFRESH_COOLDOWN_SECONDS:
            cooldown_remaining = int(REFRESH_COOLDOWN_SECONDS - elapsed)

    srm_p_value = payload.get("srm_p_value")
    decision = _evaluate_decision_rule(
        primary_metric_payload=primary_payload,
        srm_p_value=srm_p_value,
    )

    return {
        "experiment_type": experiment_type,
        "experiment_id": exp_id,
        "flag_name": flag_name,
        "flagsmith_configured": True,
        "flagsmith_error": None,
        "dashboard_url": dashboard_url,
        "experiment": exp_detail,
        "flagsmith_results": {
            "as_of": results_block.get("as_of"),
            "refresh_requested_at": results_block.get("refresh_requested_at"),
            "last_error_at": results_block.get("last_error_at"),
            "is_final": results_block.get("is_final", False),
            "srm_p_value": srm_p_value,
            "exposures_timeseries": payload.get("exposures_timeseries"),
            "metrics": enriched_metrics,
            "refresh_cooldown_seconds": cooldown_remaining,
            "raw": raw_results,
        },
        "decision": decision,
        "local_stats": local_stats,
    }


async def refresh_flagsmith_results(
    *,
    experiment_type: ExperimentKind,
    settings: Settings,
    flagsmith_service: FlagsmithService,
) -> dict[str, Any]:
    exp_id = (
        settings.flagsmith_aa_experiment_id
        if experiment_type == "aa"
        else settings.flagsmith_real_experiment_id
    )
    if not exp_id:
        raise ValueError("Experiment ID not configured.")
    env_key = settings.flagsmith_environment_key
    return await flagsmith_service.admin_post(
        f"environments/{env_key}/experiments/{exp_id}/results/refresh/"
    )


async def verify_rollout_runs(
    *,
    count: int,
    db: Database,
    settings: Settings,
    flagsmith_service: FlagsmithService,
    http_client: Any = None,
) -> list[dict[str, Any]]:
    """Run 1-3 agents using plain flag evaluation (NO exposure recorded) to verify rollout."""
    if not (1 <= count <= 3):
        raise ValueError("count must be between 1 and 3.")

    results: list[dict[str, Any]] = []
    for _ in range(count):
        run_id = db.next_run_id("verify_")
        flag_name = settings.flagsmith_real_flag_name
        db.create_run(
            run_id=run_id,
            batch_id=None,
            experiment_type="verify_rollout",
            flag_name=flag_name,
            model="mock-llm" if settings.mock_llm else settings.llm_model,
            is_mock=settings.mock_llm,
            created_at=utc_now_iso(),
        )
        if settings.mock_llm:
            variant = "treatment"
        else:
            eval_res = flagsmith_service.evaluate_plain(flag_name, identifier=run_id)
            variant = "treatment" if eval_res.value == "treatment" or eval_res.variant == "treatment" else "control"

        db.update_run(run_id, variant=variant, served_docs=variant, exposure_sent=False)
        agent_res = await run_student_agent(
            run_id=run_id,
            doc_variant="treatment" if variant == "treatment" else "control",
            settings=settings,
            db=db,
            http_client=http_client,
        )
        if agent_res.status == "infra_error":
            final_status = "infra_error"
            failure_reason = agent_res.failure_reason
            verifier_reason = "Skipped verification due to LLM infrastructure error."
        else:
            ver = verify_run(db, run_id=run_id, steps=agent_res.steps, max_steps=settings.max_agent_steps)
            final_status = "success" if ver.success else "failed"
            failure_reason = None if ver.success else (agent_res.failure_reason or ver.code)
            verifier_reason = ver.reasoning

        db.update_run(
            run_id,
            status=final_status,
            failure_reason=failure_reason,
            verifier_reason=verifier_reason,
            steps=agent_res.steps,
            input_tokens=agent_res.input_tokens,
            output_tokens=agent_res.output_tokens,
            total_tokens=agent_res.total_tokens,
            latency_ms=agent_res.latency_ms,
            agent_summary=agent_res.summary,
            events_sent=[],
            finished_at=utc_now_iso(),
        )
        results.append(db.get_run(run_id) or {})
    return results
