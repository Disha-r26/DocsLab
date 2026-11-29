"""M4 verification script: run 3 real Gemini agent runs (control + treatment) without touching Flagsmith experiments.

Run from repo root:
  .\\.venv\\Scripts\\python.exe -m backend.scripts.m4_real_runs
"""

from __future__ import annotations

import asyncio
import json
import uuid

import httpx

from backend.agent import run_student_agent
from backend.config import get_settings
from backend.db import Database
from backend.student_api import utc_now_iso
from backend.verifier import verify_run


async def main() -> None:
    get_settings.cache_clear()
    settings = get_settings()
    if settings.mock_llm:
        raise SystemExit("MOCK_LLM must be false for M4 real runs.")
    if not settings.gemini_api_key:
        raise SystemExit("GEMINI_API_KEY is not set in .env.")

    db = Database(settings.resolved_database_path)
    tag = uuid.uuid4().hex[:5]
    specs = [
        (f"m4_{tag}_ctrl_01", "control"),
        (f"m4_{tag}_treat_01", "treatment"),
        (f"m4_{tag}_ctrl_02", "control"),
    ]

    async with httpx.AsyncClient(base_url=settings.student_api_base_url, timeout=20.0) as hc:
        for run_id, doc_variant in specs:
            db.create_run(
                run_id=run_id,
                batch_id=None,
                experiment_type="single",
                flag_name=None,
                model=settings.llm_model,
                is_mock=False,
                created_at=utc_now_iso(),
            )
            db.update_run(run_id, variant=doc_variant, served_docs=doc_variant, exposure_sent=False)

            agent_res = await run_student_agent(
                run_id=run_id,
                doc_variant=doc_variant,  # type: ignore[arg-type]
                settings=settings,
                db=db,
                http_client=hc,
            )

            if agent_res.status == "infra_error":
                final_status = "infra_error"
                failure_reason = agent_res.failure_reason
                verifier_reason = "Skipped verification due to LLM infrastructure error."
            else:
                ver = verify_run(
                    db,
                    run_id=run_id,
                    steps=agent_res.steps,
                    max_steps=settings.max_agent_steps,
                )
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

            full_run = db.get_run(run_id)
            print("=" * 72)
            print(
                f"RUN {run_id} | docs={doc_variant} | status={final_status} | "
                f"steps={agent_res.steps} | tokens={agent_res.total_tokens} | latency={agent_res.latency_ms}ms"
            )
            print(f"VERIFIER: {verifier_reason}")
            print(f"SUMMARY : {agent_res.summary}")
            for st in full_run["transcript_steps"]:
                print(
                    f"  step {st['step_number']}: {st['tool_name']}({json.dumps(st['tool_args'])}) "
                    f"-> status={st['response_status']} tok={st['total_tokens']}"
                )


if __name__ == "__main__":
    asyncio.run(main())
