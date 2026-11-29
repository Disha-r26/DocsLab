"""FastAPI application factory and API/SPA entrypoint for DocsLab."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal

import httpx
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend.agent import load_variant_documentation
from backend.config import PROJECT_ROOT, Settings, get_settings
from backend.db import Database
from backend.experiment import ExperimentRunner
from backend.flagsmith_client import FlagsmithService
from backend.results_proxy import (
    fetch_experiment_bundle,
    refresh_flagsmith_results,
    verify_rollout_runs,
)
from backend.student_api import error_response
from backend.student_api import router as student_router
from backend.student_api import student_api_middleware


class StartExperimentRequest(BaseModel):
    runs: int = Field(ge=1, le=500)


class VerifyRolloutRequest(BaseModel):
    count: int = Field(default=2, ge=1, le=3)


def _mask_key(key: str) -> str:
    if not key:
        return ""
    if len(key) <= 8:
        return "***"
    return f"{key[:4]}...{key[-4:]}"


def create_app(
    *,
    settings: Settings | None = None,
    db: Database | None = None,
    flagsmith_service: FlagsmithService | None = None,
) -> FastAPI:
    """Build and configure the FastAPI application."""
    resolved_settings = settings or get_settings()
    resolved_db = db or Database(resolved_settings.resolved_database_path)
    resolved_fs = flagsmith_service or FlagsmithService(resolved_settings)
    runner = ExperimentRunner(
        db=resolved_db,
        settings=resolved_settings,
        flagsmith_service=resolved_fs,
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        try:
            yield
        finally:
            resolved_fs.flush_and_close()

    app = FastAPI(
        title="DocsLab",
        version="0.2.0",
        docs_url="/api/swagger",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    app.state.settings = resolved_settings
    app.state.db = resolved_db
    app.state.flagsmith = resolved_fs
    app.state.runner = runner

    app.middleware("http")(student_api_middleware)
    app.include_router(student_router)

    @app.exception_handler(404)
    async def not_found_handler(request: Request, exc: Exception) -> JSONResponse:
        if request.url.path.startswith("/v1"):
            return error_response(
                404,
                "not_found",
                f"Endpoint '{request.url.path}' not found.",
                field=None,
            )
        return JSONResponse(status_code=404, content={"detail": "Not Found"})

    @app.exception_handler(405)
    async def method_not_allowed_handler(request: Request, exc: Exception) -> JSONResponse:
        if request.url.path.startswith("/v1"):
            return error_response(
                405,
                "method_not_allowed",
                f"Method {request.method} is not allowed on '{request.url.path}'.",
                field=None,
            )
        return JSONResponse(status_code=405, content={"detail": "Method Not Allowed"})

    @app.get("/api/health")
    async def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "mock_llm": resolved_settings.mock_llm,
            "model": resolved_settings.llm_model,
        }

    @app.get("/api/overview")
    async def overview() -> dict[str, Any]:
        real_stats = resolved_db.get_local_stats(experiment_type="real")
        aa_stats = resolved_db.get_local_stats(experiment_type="aa")
        all_stats = resolved_db.get_local_stats(experiment_type=None)
        recent_runs = resolved_db.list_runs(include_mock=True, limit=20)
        batches = resolved_db.list_experiment_batches(limit=10)
        return {
            "real_stats": real_stats,
            "aa_stats": aa_stats,
            "all_stats": all_stats,
            "recent_runs": recent_runs,
            "batches": batches,
            "mock_llm": resolved_settings.mock_llm,
        }

    @app.get("/api/experiments")
    async def list_experiments() -> dict[str, Any]:
        batches = resolved_db.list_experiment_batches(limit=30)
        real_stats = resolved_db.get_local_stats(experiment_type="real")
        aa_stats = resolved_db.get_local_stats(experiment_type="aa")

        async def _flagsmith_status(exp_id: str, default_status: str) -> str:
            if not exp_id or not resolved_settings.flagsmith_admin_api_key or not resolved_settings.flagsmith_environment_key:
                return default_status
            try:
                data = await resolved_fs.admin_get(
                    f"environments/{resolved_settings.flagsmith_environment_key}/experiments/{exp_id}/"
                )
                return str(data.get("status", default_status))
            except Exception:
                return default_status

        aa_status = await _flagsmith_status(resolved_settings.flagsmith_aa_experiment_id, "running")
        real_status = await _flagsmith_status(resolved_settings.flagsmith_real_experiment_id, "created")

        return {
            "max_runs": resolved_settings.max_runs,
            "max_concurrency": resolved_settings.max_concurrency,
            "mock_llm": resolved_settings.mock_llm,
            "experiments": [
                {
                    "type": "aa",
                    "name": "DocsLab A/A check",
                    "flag_name": resolved_settings.flagsmith_aa_flag_name,
                    "flagsmith_experiment_id": resolved_settings.flagsmith_aa_experiment_id or None,
                    "status": aa_status,
                    "variants": [
                        {"key": "control", "allocation": 50, "serves": "control (HTML)"},
                        {"key": "treatment", "allocation": 50, "serves": "control (HTML)"},
                    ],
                    "run_count": aa_stats["total_runs"],
                    "local_stats": aa_stats,
                },
                {
                    "type": "real",
                    "name": "AI Documentation Performance Experiment",
                    "flag_name": resolved_settings.flagsmith_real_flag_name,
                    "flagsmith_experiment_id": resolved_settings.flagsmith_real_experiment_id or None,
                    "status": real_status,
                    "variants": [
                        {"key": "control", "allocation": 50, "serves": "control (HTML)"},
                        {"key": "treatment", "allocation": 50, "serves": "treatment (llms.txt + MD)"},
                    ],
                    "run_count": real_stats["total_runs"],
                    "local_stats": real_stats,
                },
            ],
            "batches": batches,
        }

    @app.post("/api/experiments/{experiment_type}/start")
    async def start_experiment_batch(
        experiment_type: Literal["aa", "real"],
        body: StartExperimentRequest,
        request: Request,
    ) -> dict[str, Any]:
        if body.runs > resolved_settings.max_runs:
            raise HTTPException(
                status_code=400,
                detail=f"Requested {body.runs} runs exceeds MAX_RUNS ({resolved_settings.max_runs}).",
            )
        if not resolved_settings.mock_llm and not resolved_settings.gemini_api_key:
            raise HTTPException(
                status_code=400,
                detail="GEMINI_API_KEY is not configured in .env (and MOCK_LLM is false).",
            )
        if not resolved_settings.mock_llm and not resolved_settings.flagsmith_environment_key:
            raise HTTPException(
                status_code=400,
                detail="FLAGSMITH_ENVIRONMENT_KEY is not configured in .env.",
            )

        # Prevent accidental real experiment runs before Flagsmith experiment is started
        if (
            experiment_type == "real"
            and not resolved_settings.mock_llm
            and resolved_settings.flagsmith_real_experiment_id
            and resolved_settings.flagsmith_admin_api_key
        ):
            try:
                exp_meta = await resolved_fs.admin_get(
                    f"environments/{resolved_settings.flagsmith_environment_key}/experiments/"
                    f"{resolved_settings.flagsmith_real_experiment_id}/"
                )
                if exp_meta.get("status") != "running":
                    raise HTTPException(
                        status_code=409,
                        detail=(
                            f"Real experiment (id={resolved_settings.flagsmith_real_experiment_id}) "
                            f"has status '{exp_meta.get('status')}' in Flagsmith. Start it in M7 first."
                        ),
                    )
            except HTTPException:
                raise
            except Exception:
                pass

        # Use in-process ASGI transport so runner hits StudentAPI reliably on any port
        internal_client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=request.app),
            base_url=resolved_settings.student_api_base_url,
            timeout=20.0,
        )
        batch = await runner.start_batch(
            experiment_type=experiment_type,
            runs=body.runs,
            http_client=internal_client,
        )
        return {"batch": batch}

    @app.get("/api/experiments/batches/{batch_id}")
    async def get_batch_progress(batch_id: str) -> dict[str, Any]:
        batch = resolved_db.get_experiment_batch(batch_id)
        if batch is None:
            raise HTTPException(status_code=404, detail=f"Batch '{batch_id}' not found.")
        all_runs = resolved_db.list_runs(include_mock=True, limit=500)
        batch_runs = [r for r in all_runs if r.get("batch_id") == batch_id]
        return {"batch": batch, "runs": batch_runs}

    @app.get("/api/runs")
    async def list_runs(
        experiment_type: str | None = Query(default=None),
        variant: str | None = Query(default=None),
        status: str | None = Query(default=None),
        include_mock: bool = Query(default=True),
        limit: int = Query(default=200, ge=1, le=500),
    ) -> dict[str, Any]:
        runs = resolved_db.list_runs(
            experiment_type=experiment_type or None,
            variant=variant or None,
            status=status or None,
            include_mock=include_mock,
            limit=limit,
        )
        return {"runs": runs, "count": len(runs)}

    @app.get("/api/runs/{run_id}")
    async def get_run_detail(run_id: str) -> dict[str, Any]:
        run = resolved_db.get_run(run_id, include_steps=True)
        if run is None:
            raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found.")
        return {"run": run}

    @app.get("/api/results/{experiment_type}")
    async def get_experiment_results(experiment_type: Literal["aa", "real"]) -> dict[str, Any]:
        return await fetch_experiment_bundle(
            experiment_type=experiment_type,
            settings=resolved_settings,
            flagsmith_service=resolved_fs,
            db=resolved_db,
        )

    @app.post("/api/results/{experiment_type}/refresh")
    async def trigger_results_refresh(experiment_type: Literal["aa", "real"]) -> dict[str, Any]:
        try:
            res = await refresh_flagsmith_results(
                experiment_type=experiment_type,
                settings=resolved_settings,
                flagsmith_service=resolved_fs,
            )
            return {"status": "refreshed", "response": res}
        except httpx.HTTPStatusError as exc:
            raise HTTPException(
                status_code=exc.response.status_code,
                detail=f"Flagsmith refresh returned {exc.response.status_code}: {exc.response.text}",
            ) from exc
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/rollout/verify")
    async def verify_rollout(body: VerifyRolloutRequest, request: Request) -> dict[str, Any]:
        internal_client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=request.app),
            base_url=resolved_settings.student_api_base_url,
            timeout=20.0,
        )
        try:
            runs = await verify_rollout_runs(
                count=body.count,
                db=resolved_db,
                settings=resolved_settings,
                flagsmith_service=resolved_fs,
                http_client=internal_client,
            )
        finally:
            await internal_client.aclose()
        return {"runs": runs}

    @app.get("/api/docs/comparison")
    async def docs_comparison() -> dict[str, str]:
        control_html, _ = load_variant_documentation("control", None)
        llms_txt, _ = load_variant_documentation("treatment", None)
        treatment_md, _ = load_variant_documentation("treatment", "index.md")
        return {
            "control_html": control_html,
            "treatment_md": treatment_md,
            "llms_txt": llms_txt,
        }

    @app.get("/api/docs/raw/llms.txt")
    async def raw_llms_txt() -> PlainTextResponse:
        text, _ = load_variant_documentation("treatment", None)
        return PlainTextResponse(text, media_type="text/plain; charset=utf-8")

    @app.get("/api/docs/raw/index.md")
    async def raw_treatment_md() -> PlainTextResponse:
        text, _ = load_variant_documentation("treatment", "index.md")
        return PlainTextResponse(text, media_type="text/markdown; charset=utf-8")

    @app.get("/api/docs/raw/control.html")
    async def raw_control_html() -> PlainTextResponse:
        text, _ = load_variant_documentation("control", None)
        return PlainTextResponse(text, media_type="text/html; charset=utf-8")

    @app.get("/api/settings")
    async def get_public_settings() -> dict[str, Any]:
        return {
            "flagsmith": {
                "project_id": resolved_settings.flagsmith_project_id or None,
                "api_url": resolved_settings.flagsmith_api_url,
                "dashboard_url": resolved_settings.flagsmith_dashboard_url,
                "environment_key_masked": _mask_key(resolved_settings.flagsmith_environment_key),
                "has_environment_key": bool(resolved_settings.flagsmith_environment_key),
                "has_admin_api_key": bool(resolved_settings.flagsmith_admin_api_key),
                "aa_flag_name": resolved_settings.flagsmith_aa_flag_name,
                "aa_experiment_id": resolved_settings.flagsmith_aa_experiment_id or None,
                "real_flag_name": resolved_settings.flagsmith_real_flag_name,
                "real_experiment_id": resolved_settings.flagsmith_real_experiment_id or None,
            },
            "llm": {
                "model": resolved_settings.llm_model,
                "temperature": resolved_settings.llm_temperature,
                "max_agent_steps": resolved_settings.max_agent_steps,
                "has_gemini_api_key": bool(resolved_settings.gemini_api_key),
                "mock_llm": resolved_settings.mock_llm,
            },
            "runner": {
                "max_runs": resolved_settings.max_runs,
                "max_concurrency": resolved_settings.max_concurrency,
                "student_api_base_url": resolved_settings.student_api_base_url,
                "database_path": str(resolved_settings.resolved_database_path),
            },
        }

    # Serve built Vite frontend in production (single container / single command)
    dist_dir = PROJECT_ROOT / "frontend" / "dist"
    if (dist_dir / "index.html").is_file():
        assets_dir = dist_dir / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")

        @app.get("/{full_path:path}")
        async def serve_spa(full_path: str) -> FileResponse:
            if full_path.startswith(("api/", "v1/")):
                raise HTTPException(status_code=404, detail="Not Found")
            candidate = (dist_dir / full_path).resolve()
            try:
                candidate.relative_to(dist_dir.resolve())
                if candidate.is_file():
                    return FileResponse(candidate)
            except ValueError:
                pass
            return FileResponse(dist_dir / "index.html")

    return app


app = create_app()
