"""Flagsmith SDK wrapper (remote evaluation + immediate event delivery) and Admin proxy."""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from typing import Any

import httpx
from flagsmith import EventProcessorConfig, Flagsmith

from backend.config import Settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class FlagEvaluation:
    """Result of evaluating a Flagsmith feature flag for an identifier."""

    flag_name: str
    variant: str
    value: str
    enabled: bool
    in_experiment: bool
    experiment_id: int | None
    exposure_recorded: bool


class FlagsmithService:
    """Thin wrapper around flagsmith>=6.3.0 with remote evaluation and Admin API proxy."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._client: Flagsmith | None = None
        self._lock = threading.Lock()
        self._admin_scheme: str | None = None

    def _get_client(self) -> Flagsmith:
        if not self.settings.flagsmith_environment_key:
            raise RuntimeError("FLAGSMITH_ENVIRONMENT_KEY is not configured in .env.")
        if self._client is None:
            kwargs: dict[str, Any] = {
                "environment_key": self.settings.flagsmith_environment_key,
                "enable_local_evaluation": False,  # Required: remote evaluation for experiment flags
                "enable_events": True,
                "event_processor_config": EventProcessorConfig(max_buffer_items=1),
            }
            # On self-hosted instances only, override SDK/events URLs; Cloud defaults work automatically.
            if self.settings.flagsmith_api_url and "api.flagsmith.com" not in self.settings.flagsmith_api_url:
                base = self.settings.flagsmith_api_url.rstrip("/")
                kwargs["api_url"] = f"{base}/"
                root_api = base[:-3] if base.endswith("/v1") else base
                kwargs["event_processor_config"] = EventProcessorConfig(
                    events_api_url=f"{root_api}/",
                    max_buffer_items=1,
                )
            self._client = Flagsmith(**kwargs)
        return self._client

    def evaluate_experiment(self, flag_name: str, identifier: str) -> FlagEvaluation:
        """Evaluate an experiment flag AND record the exposure for identifier."""
        with self._lock:
            client = self._get_client()
            flag = client.get_experiment_flag(flag_name, identifier=identifier)
            client.flush_events()

        value = str(getattr(flag, "value", None) or "control")
        variant = str(getattr(flag, "variant", None) or value)
        exp = getattr(flag, "experiment", None)
        in_experiment = bool(exp and getattr(exp, "in_experiment", False))
        experiment_id = int(exp.id) if exp and getattr(exp, "id", None) is not None else None
        enabled = bool(getattr(flag, "enabled", False))
        exposure_recorded = bool(enabled and in_experiment and getattr(flag, "variant", None) is not None)

        return FlagEvaluation(
            flag_name=flag_name,
            variant=variant,
            value=value,
            enabled=enabled,
            in_experiment=in_experiment,
            experiment_id=experiment_id,
            exposure_recorded=exposure_recorded,
        )

    def evaluate_plain(self, flag_name: str, identifier: str) -> FlagEvaluation:
        """Evaluate a flag WITHOUT recording an exposure (for rollout verification)."""
        client = self._get_client()
        flags = client.get_identity_flags(identifier)
        flag = flags.get_flag(flag_name)

        value = str(getattr(flag, "value", None) or "control")
        variant = str(getattr(flag, "variant", None) or value)
        exp = getattr(flag, "experiment", None)
        in_experiment = bool(exp and getattr(exp, "in_experiment", False))
        experiment_id = int(exp.id) if exp and getattr(exp, "id", None) is not None else None
        enabled = bool(getattr(flag, "enabled", False))

        return FlagEvaluation(
            flag_name=flag_name,
            variant=variant,
            value=value,
            enabled=enabled,
            in_experiment=in_experiment,
            experiment_id=experiment_id,
            exposure_recorded=False,
        )

    def track_metric_events(
        self,
        *,
        identifier: str,
        success: bool,
        steps: int,
        total_tokens: int,
    ) -> list[dict[str, Any]]:
        """Send conversion & numeric guardrail events using the identical run identifier."""
        sent: list[dict[str, Any]] = []
        with self._lock:
            client = self._get_client()
            if success:
                client.track_event("task_success", identifier=identifier)
                client.flush_events()
                sent.append({"event": "task_success", "identifier": identifier, "value": None})

            client.track_event("agent_steps", identifier=identifier, value=steps)
            client.flush_events()
            sent.append({"event": "agent_steps", "identifier": identifier, "value": steps})

            client.track_event("token_usage", identifier=identifier, value=total_tokens)
            client.flush_events()
            sent.append({"event": "token_usage", "identifier": identifier, "value": total_tokens})

        return sent

    def flush_and_close(self) -> None:
        if self._client is not None:
            self._client.flush_events()
            self._client.close()
            self._client = None

    def _admin_headers(self, scheme: str | None = None) -> dict[str, str]:
        raw = self.settings.flagsmith_admin_api_key.strip()
        if not raw:
            raise RuntimeError("FLAGSMITH_ADMIN_API_KEY is not configured in .env.")
        if any(raw.lower().startswith(p) for p in ("api-key ", "token ", "bearer ")):
            auth_header = raw
        else:
            chosen = scheme or self._admin_scheme or "Api-Key"
            auth_header = f"{chosen} {raw}"
        return {
            "Authorization": auth_header,
            "Content-Type": "application/json",
        }

    def _admin_base(self) -> str:
        return self.settings.flagsmith_api_url.rstrip("/")

    async def _admin_request(self, method: str, path: str, payload: dict[str, Any] | None = None) -> Any:
        url = f"{self._admin_base()}/{path.lstrip('/')}"
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.request(method, url, headers=self._admin_headers(), json=payload)
            if resp.status_code == 401 and self._admin_scheme is None and "master api key" in resp.text.lower():
                # Personal API tokens use DRF `Token <key>` whereas Organisation keys use `Api-Key <key>`.
                resp2 = await client.request(
                    method, url, headers=self._admin_headers("Token"), json=payload
                )
                if resp2.status_code < 400:
                    self._admin_scheme = "Token"
                    return resp2.json() if resp2.content else {}
                resp2.raise_for_status()
            resp.raise_for_status()
            return resp.json() if resp.content else {}

    async def admin_get(self, path: str) -> Any:
        return await self._admin_request("GET", path)

    async def admin_post(self, path: str, payload: dict[str, Any] | None = None) -> Any:
        return await self._admin_request("POST", path, payload=payload)
