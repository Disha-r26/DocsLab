"""Gemini function-calling agent with isolated docs fetching and StudentAPI execution."""

from __future__ import annotations

import asyncio
import json
import random
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Literal

import httpx
from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from backend.config import PROJECT_ROOT, Settings
from backend.db import Database
from backend.student_api import utc_now_iso

SYSTEM_PROMPT = (
    "You are an API integration agent. Complete the user's task strictly using the "
    "available tools: fetch_documentation and make_api_request. Always consult the "
    "documentation first before making API calls. Do not guess endpoints, headers, "
    "or schemas. Report a concise one-line summary once finished."
)

DocVariant = Literal["control", "treatment"]


def build_task_prompt(run_id: str) -> str:
    """Identical task prompt used across both control and treatment arms."""
    return (
        f"Using the documentation, register a student named Rahul with email "
        f"rahul+{run_id}@example.com and branch CSE via StudentAPI, then fetch that "
        f"student by id and confirm the details match. Finish with a one-line summary."
    )


def load_variant_documentation(doc_variant: DocVariant, path: str | None = None) -> tuple[str, int]:
    """Return ONLY the assigned variant's documentation content and pseudo-HTTP status."""
    docs_root = (PROJECT_ROOT / "docs").resolve()
    clean_path = (path or "").strip().split("#", 1)[0].lstrip("/")

    if doc_variant == "control":
        if clean_path in {"", "index.html", "docs/control/index.html", "control/index.html"}:
            target = (docs_root / "control" / "index.html").resolve()
            return target.read_text(encoding="utf-8"), 200
        return (
            f"404 Not Found: '{path}' is unavailable. Use fetch_documentation() with no path "
            "to load the API reference documentation.",
            404,
        )

    # Treatment: llms.txt first when path is omitted, linked Markdown files on request.
    if clean_path in {"", "llms.txt", "docs/treatment/llms.txt", "treatment/llms.txt"}:
        target = (docs_root / "treatment" / "llms.txt").resolve()
        return target.read_text(encoding="utf-8"), 200

    treatment_dir = (docs_root / "treatment").resolve()
    normalized = clean_path
    if normalized.startswith("docs/treatment/"):
        normalized = normalized[len("docs/treatment/") :]
    elif normalized.startswith("treatment/"):
        normalized = normalized[len("treatment/") :]

    candidate = (treatment_dir / normalized).resolve()
    try:
        candidate.relative_to(treatment_dir)
    except ValueError:
        return f"404 Not Found: '{path}' is outside the documentation directory.", 404

    if candidate.is_file():
        return candidate.read_text(encoding="utf-8"), 200
    return f"404 Not Found: '{path}' does not exist.", 404


def _parse_json_or_dict(value: Any) -> Any:
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return None
        try:
            return json.loads(stripped)
        except json.JSONDecodeError:
            return value
    return value


def _is_retryable_llm_error(exc: Exception) -> bool:
    if isinstance(exc, (httpx.TimeoutException, httpx.ConnectError, httpx.NetworkError)):
        return True
    if isinstance(exc, genai_errors.APIError):
        code = getattr(exc, "code", None)
        if isinstance(code, int) and (code == 429 or 500 <= code < 600):
            return True
    msg = str(exc).lower()
    return any(
        token in msg
        for token in (
            "429",
            "resource_exhausted",
            "rate limit",
            "500",
            "502",
            "503",
            "504",
            "unavailable",
            "timed out",
            "getaddrinfo",
            "connection",
        )
    )


@dataclass
class AgentResult:
    """Outcome and telemetry from a single agent execution."""

    status: Literal["success", "failed", "infra_error"]
    failure_reason: str | None
    steps: int
    input_tokens: int
    output_tokens: int
    total_tokens: int
    latency_ms: float
    summary: str | None
    tool_calls_log: list[dict[str, Any]] = field(default_factory=list)


def _build_gemini_tools() -> types.Tool:
    fetch_decl = types.FunctionDeclaration(
        name="fetch_documentation",
        description=(
            "Fetch the API documentation assigned to this environment. "
            "Call with no arguments first to read the entry document; if it links to "
            "another document path, call again with path set to that link."
        ),
        parameters_json_schema={
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Optional relative documentation path.",
                }
            },
        },
    )
    api_decl = types.FunctionDeclaration(
        name="make_api_request",
        description="Execute an HTTP request against StudentAPI.",
        parameters_json_schema={
            "type": "object",
            "properties": {
                "method": {
                    "type": "string",
                    "description": "HTTP method such as GET or POST.",
                },
                "path": {
                    "type": "string",
                    "description": "API path starting with '/', e.g. '/v1/students'.",
                },
                "headers": {
                    "type": "object",
                    "description": "Optional HTTP request headers as a JSON object.",
                },
                "json_body": {
                    "type": "object",
                    "description": "Optional JSON request body object.",
                },
            },
            "required": ["method", "path"],
        },
    )
    return types.Tool(function_declarations=[fetch_decl, api_decl])


async def run_student_agent(
    *,
    run_id: str,
    doc_variant: DocVariant,
    settings: Settings,
    db: Database,
    http_client: httpx.AsyncClient | None = None,
    llm_call_override: Callable[[list[types.Content], types.GenerateContentConfig], Any] | None = None,
    retry_attempts: int = 6,
    retry_base_seconds: float = 2.0,
) -> AgentResult:
    """Run one Gemini agent (or deterministic mock smoke agent if MOCK_LLM=true)."""
    started = time.perf_counter()
    if settings.mock_llm:
        return await _run_mock_agent(
            run_id=run_id,
            doc_variant=doc_variant,
            settings=settings,
            db=db,
            http_client=http_client,
            started=started,
        )

    if not settings.gemini_api_key and llm_call_override is None:
        return AgentResult(
            status="infra_error",
            failure_reason="GEMINI_API_KEY is not configured in .env.",
            steps=0,
            input_tokens=0,
            output_tokens=0,
            total_tokens=0,
            latency_ms=round((time.perf_counter() - started) * 1000.0, 2),
            summary=None,
        )

    client = (
        None
        if llm_call_override is not None
        else genai.Client(
            api_key=settings.gemini_api_key,
            http_options=types.HttpOptions(
                timeout=30000,
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )
    )
    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT,
        temperature=settings.llm_temperature,
        tools=[_build_gemini_tools()],
    )
    contents: list[types.Content] = [
        types.Content(role="user", parts=[types.Part.from_text(text=build_task_prompt(run_id))])
    ]

    owns_http = http_client is None
    api_client = http_client or httpx.AsyncClient(
        base_url=settings.student_api_base_url,
        timeout=15.0,
    )

    steps = 0
    total_in = 0
    total_out = 0
    total_tok = 0
    final_summary: str | None = None

    try:
        while True:
            turn_started = time.perf_counter()
            response = await _call_gemini_with_retry(
                client=client,
                model=settings.llm_model,
                contents=contents,
                config=config,
                llm_call_override=llm_call_override,
                max_attempts=retry_attempts,
                base_delay=retry_base_seconds,
            )
            turn_latency_ms = round((time.perf_counter() - turn_started) * 1000.0, 2)

            usage = getattr(response, "usage_metadata", None)
            in_tok = int(getattr(usage, "prompt_token_count", 0) or 0)
            cand_tok = int(getattr(usage, "candidates_token_count", 0) or 0)
            thought_tok = int(getattr(usage, "thoughts_token_count", 0) or 0)
            out_tok = cand_tok + thought_tok
            turn_tot = int(getattr(usage, "total_token_count", 0) or (in_tok + out_tok))
            total_in += in_tok
            total_out += out_tok
            total_tok += turn_tot

            candidate = response.candidates[0] if getattr(response, "candidates", None) else None
            content = getattr(candidate, "content", None)
            parts = list(getattr(content, "parts", None) or [])
            function_calls = [p.function_call for p in parts if getattr(p, "function_call", None) is not None]

            if not function_calls:
                text_chunks = [p.text for p in parts if getattr(p, "text", None)]
                final_summary = " ".join(text_chunks).strip() or getattr(response, "text", None)
                return AgentResult(
                    status="failed",  # Verifier decides ultimate success; provisionally completed
                    failure_reason=None,
                    steps=steps,
                    input_tokens=total_in,
                    output_tokens=total_out,
                    total_tokens=total_tok,
                    latency_ms=round((time.perf_counter() - started) * 1000.0, 2),
                    summary=final_summary,
                )

            # A step = one LLM turn that makes a tool call; enforce hard cap of max_agent_steps
            if steps >= settings.max_agent_steps:
                return AgentResult(
                    status="failed",
                    failure_reason="step_limit",
                    steps=steps,
                    input_tokens=total_in,
                    output_tokens=total_out,
                    total_tokens=total_tok,
                    latency_ms=round((time.perf_counter() - started) * 1000.0, 2),
                    summary=f"Stopped at hard cap of {settings.max_agent_steps} steps.",
                )

            steps += 1
            if content is not None:
                contents.append(content)

            response_parts: list[types.Part] = []
            for fc_idx, fc in enumerate(function_calls):
                tool_name = fc.name
                tool_args = dict(fc.args or {})
                tool_started = time.perf_counter()

                if tool_name == "fetch_documentation":
                    doc_text, status_code = load_variant_documentation(
                        doc_variant,
                        path=tool_args.get("path"),
                    )
                    tool_result: dict[str, Any] = {"status": status_code, "content": doc_text}
                    logged_resp = doc_text[:2000]
                elif tool_name == "make_api_request":
                    tool_result, status_code = await _execute_student_api_call(
                        api_client=api_client,
                        run_id=run_id,
                        method=str(tool_args.get("method", "GET")),
                        path=str(tool_args.get("path", "/")),
                        headers=_parse_json_or_dict(tool_args.get("headers")),
                        json_body=_parse_json_or_dict(tool_args.get("json_body")),
                    )
                    logged_resp = json.dumps(tool_result)
                else:
                    status_code = 400
                    tool_result = {"error": f"Unknown tool '{tool_name}'."}
                    logged_resp = json.dumps(tool_result)

                step_latency = round(
                    (turn_latency_ms if fc_idx == 0 else 0.0)
                    + (time.perf_counter() - tool_started) * 1000.0,
                    2,
                )
                db.add_run_step(
                    run_id=run_id,
                    step_number=steps,
                    tool_name=tool_name,
                    tool_args=tool_args,
                    tool_response=logged_resp,
                    response_status=status_code,
                    input_tokens=in_tok if fc_idx == 0 else 0,
                    output_tokens=out_tok if fc_idx == 0 else 0,
                    total_tokens=turn_tot if fc_idx == 0 else 0,
                    latency_ms=step_latency,
                    created_at=utc_now_iso(),
                )
                response_parts.append(
                    types.Part.from_function_response(name=tool_name, response=tool_result)
                )

            contents.append(types.Content(role="user", parts=response_parts))
    except Exception as exc:
        return AgentResult(
            status="infra_error",
            failure_reason=f"llm_infra_error: {type(exc).__name__}: {exc}",
            steps=steps,
            input_tokens=total_in,
            output_tokens=total_out,
            total_tokens=total_tok,
            latency_ms=round((time.perf_counter() - started) * 1000.0, 2),
            summary=None,
        )
    finally:
        if owns_http:
            await api_client.aclose()


def _extract_retry_delay_seconds(exc: Exception) -> float | None:
    msg = str(exc)
    m = re.search(r"retry in\s+([0-9]+(?:\.[0-9]+)?)s", msg, re.IGNORECASE)
    if m:
        return min(65.0, float(m.group(1)) + 1.0)
    m2 = re.search(r"retryDelay['\"]?\s*:\s*['\"]([0-9]+)s['\"]", msg)
    if m2:
        return min(65.0, float(m2.group(1)) + 1.0)
    return None


async def _call_gemini_with_retry(
    *,
    client: genai.Client | None,
    model: str,
    contents: list[types.Content],
    config: types.GenerateContentConfig,
    llm_call_override: Callable[[list[types.Content], types.GenerateContentConfig], Any] | None,
    max_attempts: int,
    base_delay: float,
) -> Any:
    last_exc: Exception | None = None
    for attempt in range(max_attempts):
        try:
            if llm_call_override is not None:
                res = llm_call_override(contents, config)
                if asyncio.iscoroutine(res):
                    return await res
                return res
            assert client is not None
            return await asyncio.to_thread(
                client.models.generate_content,
                model=model,
                contents=contents,
                config=config,
            )
        except Exception as exc:
            last_exc = exc
            if not _is_retryable_llm_error(exc) or attempt + 1 >= max_attempts:
                raise
            server_delay = _extract_retry_delay_seconds(exc) if base_delay >= 0.5 else None
            delay = server_delay if server_delay is not None else (base_delay * (2**attempt) + random.uniform(0.0, 0.5))
            await asyncio.sleep(delay)
    assert last_exc is not None
    raise last_exc


async def _execute_student_api_call(
    *,
    api_client: httpx.AsyncClient,
    run_id: str,
    method: str,
    path: str,
    headers: Any,
    json_body: Any,
) -> tuple[dict[str, Any], int]:
    clean_method = method.strip().upper()
    clean_path = path.strip()
    if clean_path.startswith("http://") or clean_path.startswith("https://"):
        # Only allow relative path or matching configured StudentAPI base
        from urllib.parse import urlparse

        parsed = urlparse(clean_path)
        clean_path = parsed.path + (f"?{parsed.query}" if parsed.query else "")
    if not clean_path.startswith("/"):
        clean_path = "/" + clean_path

    req_headers: dict[str, str] = {}
    if isinstance(headers, dict):
        for k, v in headers.items():
            if str(k).lower() != "x-run-id":
                req_headers[str(k)] = str(v)
    # Harness silently injects X-Run-Id for ground-truth API request log attribution
    req_headers["X-Run-Id"] = run_id

    try:
        kwargs: dict[str, Any] = {"headers": req_headers}
        if json_body is not None and clean_method in {"POST", "PUT", "PATCH"}:
            if isinstance(json_body, (dict, list)):
                kwargs["json"] = json_body
            else:
                kwargs["content"] = str(json_body)
        resp = await api_client.request(clean_method, clean_path, **kwargs)
    except httpx.HTTPError as exc:
        return {"status": 502, "error": f"HTTP client error: {exc}"}, 502

    try:
        body: Any = resp.json()
    except ValueError:
        body = resp.text
    return {"status": resp.status_code, "body": body}, resp.status_code


async def _run_mock_agent(
    *,
    run_id: str,
    doc_variant: DocVariant,
    settings: Settings,
    db: Database,
    http_client: httpx.AsyncClient | None,
    started: float,
) -> AgentResult:
    """Deterministic smoke-test mode (MOCK_LLM=true): never sends events to Flagsmith."""
    owns_http = http_client is None
    api_client = http_client or httpx.AsyncClient(
        base_url=settings.student_api_base_url,
        timeout=15.0,
    )
    try:
        step = 0
        # Step 1: fetch entry docs
        step += 1
        doc_text, doc_status = load_variant_documentation(doc_variant, None)
        db.add_run_step(
            run_id=run_id,
            step_number=step,
            tool_name="fetch_documentation",
            tool_args={},
            tool_response=doc_text[:800],
            response_status=doc_status,
            input_tokens=120,
            output_tokens=20,
            total_tokens=140,
            latency_ms=5.0,
            created_at=utc_now_iso(),
        )
        if doc_variant == "treatment":
            step += 1
            md_text, md_status = load_variant_documentation("treatment", "index.md")
            db.add_run_step(
                run_id=run_id,
                step_number=step,
                tool_name="fetch_documentation",
                tool_args={"path": "index.md"},
                tool_response=md_text[:800],
                response_status=md_status,
                input_tokens=140,
                output_tokens=20,
                total_tokens=160,
                latency_ms=5.0,
                created_at=utc_now_iso(),
            )

        # Step: POST /v1/students
        step += 1
        post_res, post_status = await _execute_student_api_call(
            api_client=api_client,
            run_id=run_id,
            method="POST",
            path="/v1/students",
            headers={"X-API-Key": settings.student_api_key, "Content-Type": "application/json"},
            json_body={
                "name": "Rahul",
                "email": f"rahul+{run_id}@example.com",
                "branch": "CSE",
            },
        )
        db.add_run_step(
            run_id=run_id,
            step_number=step,
            tool_name="make_api_request",
            tool_args={"method": "POST", "path": "/v1/students"},
            tool_response=json.dumps(post_res),
            response_status=post_status,
            input_tokens=180,
            output_tokens=45,
            total_tokens=225,
            latency_ms=12.0,
            created_at=utc_now_iso(),
        )
        student_id = (post_res.get("body") or {}).get("data", {}).get("id", "unknown")

        # Step: GET /v1/students/{id}
        step += 1
        get_res, get_status = await _execute_student_api_call(
            api_client=api_client,
            run_id=run_id,
            method="GET",
            path=f"/v1/students/{student_id}",
            headers={"X-API-Key": settings.student_api_key},
            json_body=None,
        )
        db.add_run_step(
            run_id=run_id,
            step_number=step,
            tool_name="make_api_request",
            tool_args={"method": "GET", "path": f"/v1/students/{student_id}"},
            tool_response=json.dumps(get_res),
            response_status=get_status,
            input_tokens=160,
            output_tokens=30,
            total_tokens=190,
            latency_ms=10.0,
            created_at=utc_now_iso(),
        )
        total_in = 600 if doc_variant == "treatment" else 460
        total_out = 115 if doc_variant == "treatment" else 95
        return AgentResult(
            status="failed",  # Verifier sets final success
            failure_reason=None,
            steps=step,
            input_tokens=total_in,
            output_tokens=total_out,
            total_tokens=total_in + total_out,
            latency_ms=round((time.perf_counter() - started) * 1000.0, 2),
            summary=f"[MOCK_LLM] Registered student {student_id} and verified details match.",
        )
    finally:
        if owns_http:
            await api_client.aclose()
