"""Application configuration loaded from environment variables and .env."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


class Settings(BaseModel):
    """Runtime settings for DocsLab."""

    # Flagsmith
    flagsmith_environment_key: str = ""
    flagsmith_admin_api_key: str = ""
    flagsmith_project_id: str = ""
    flagsmith_api_url: str = "https://api.flagsmith.com/api/v1/"
    flagsmith_dashboard_url: str = "https://app.flagsmith.com"
    flagsmith_aa_flag_name: str = "docs_format_aa"
    flagsmith_aa_experiment_id: str = ""
    flagsmith_real_flag_name: str = "docs_format"
    flagsmith_real_experiment_id: str = ""

    # LLM
    gemini_api_key: str = ""
    llm_model: str = "gemini-3.1-flash-lite"
    llm_temperature: float = 0.2
    max_agent_steps: int = 12
    mock_llm: bool = False

    # StudentAPI & Runner
    student_api_key: str = "sk_demo_docslab"
    student_api_base_url: str = "http://127.0.0.1:8000"
    database_path: str = "data/docslab.db"
    max_runs: int = 200
    max_concurrency: int = 4
    port: int = 8000

    @property
    def resolved_database_path(self) -> Path:
        path = Path(self.database_path)
        if not path.is_absolute():
            path = PROJECT_ROOT / path
        return path


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Load settings from .env (if present) and process environment."""
    load_dotenv(PROJECT_ROOT / ".env", override=False)
    return Settings(
        flagsmith_environment_key=os.getenv("FLAGSMITH_ENVIRONMENT_KEY", ""),
        flagsmith_admin_api_key=os.getenv("FLAGSMITH_ADMIN_API_KEY", ""),
        flagsmith_project_id=os.getenv("FLAGSMITH_PROJECT_ID", ""),
        flagsmith_api_url=os.getenv("FLAGSMITH_API_URL", "https://api.flagsmith.com/api/v1/"),
        flagsmith_dashboard_url=os.getenv("FLAGSMITH_DASHBOARD_URL", "https://app.flagsmith.com"),
        flagsmith_aa_flag_name=os.getenv("FLAGSMITH_AA_FLAG_NAME", "docs_format_aa"),
        flagsmith_aa_experiment_id=os.getenv("FLAGSMITH_AA_EXPERIMENT_ID", ""),
        flagsmith_real_flag_name=os.getenv("FLAGSMITH_REAL_FLAG_NAME", "docs_format"),
        flagsmith_real_experiment_id=os.getenv("FLAGSMITH_REAL_EXPERIMENT_ID", ""),
        gemini_api_key=os.getenv("GEMINI_API_KEY", ""),
        llm_model=os.getenv("LLM_MODEL", "gemini-3.1-flash-lite"),
        llm_temperature=float(os.getenv("LLM_TEMPERATURE", "0.2")),
        max_agent_steps=int(os.getenv("MAX_AGENT_STEPS", "12")),
        mock_llm=_parse_bool(os.getenv("MOCK_LLM"), default=False),
        student_api_key=os.getenv("STUDENT_API_KEY", "sk_demo_docslab"),
        student_api_base_url=os.getenv("STUDENT_API_BASE_URL", "http://127.0.0.1:8000"),
        database_path=os.getenv("DATABASE_PATH", "data/docslab.db"),
        max_runs=int(os.getenv("MAX_RUNS", "200")),
        max_concurrency=int(os.getenv("MAX_CONCURRENCY", "4")),
        port=int(os.getenv("PORT", "8000")),
    )
