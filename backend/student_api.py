"""StudentAPI (/v1) routes, strict validation, auth, and ground-truth request logging."""

from __future__ import annotations

import json
import re
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from backend.db import Database, DuplicateEmailError

VALID_BRANCHES = ("CSE", "ECE", "EEE", "ME", "CE")

_EMAIL_LOCAL_RE = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+$")
_EMAIL_LABEL_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?$")


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _validate_email_address(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError("email must be a string.")
    email = value.strip()
    if not email or len(email) > 254 or any(ch.isspace() for ch in email):
        raise ValueError("email must be a valid email address without whitespace.")
    if email.count("@") != 1:
        raise ValueError("email must contain exactly one '@' character.")
    local, domain = email.split("@", 1)
    if not (1 <= len(local) <= 64) or local.startswith(".") or local.endswith(".") or ".." in local:
        raise ValueError("email local part is invalid.")
    if not _EMAIL_LOCAL_RE.match(local):
        raise ValueError("email local part contains invalid characters.")
    if not (3 <= len(domain) <= 253) or "." not in domain:
        raise ValueError("email domain must include a valid TLD.")
    labels = domain.split(".")
    if any(not _EMAIL_LABEL_RE.match(lbl) for lbl in labels):
        raise ValueError("email domain contains invalid labels.")
    if len(labels[-1]) < 2 or not labels[-1].isalpha():
        raise ValueError("email top-level domain must be at least 2 alphabetic characters.")
    return email


class StudentCreate(BaseModel):
    """Input schema for POST /v1/students."""

    model_config = ConfigDict(extra="forbid", strict=True)

    name: str = Field(min_length=1, max_length=120)
    email: str = Field(min_length=3, max_length=254)
    branch: Literal["CSE", "ECE", "EEE", "ME", "CE"]

    @field_validator("name")
    @classmethod
    def check_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("name must not be blank.")
        return cleaned

    @field_validator("email")
    @classmethod
    def check_email(cls, value: str) -> str:
        return _validate_email_address(value)


def error_response(
    status_code: int,
    code: str,
    message: str,
    field: str | None = None,
) -> JSONResponse:
    """Return StudentAPI's canonical error payload."""
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "code": code,
                "message": message,
                "field": field,
            }
        },
    )


def _format_pydantic_error(exc: ValidationError) -> JSONResponse:
    first = exc.errors()[0]
    loc = [str(part) for part in first.get("loc", ()) if part != "__root__"]
    field = loc[-1] if loc else None
    err_type = first.get("type", "")
    msg = first.get("msg", "Validation error.")

    if err_type == "extra_forbidden":
        code = "extra_field"
    elif err_type == "missing":
        code = "missing_field"
    elif field == "email":
        code = "invalid_email"
    elif field == "branch":
        code = "invalid_branch"
        msg = "branch must be one of: CSE, ECE, EEE, ME, CE."
    elif field == "name":
        code = "invalid_name"
    else:
        code = "validation_error"

    return error_response(422, code, msg, field=field)


router = APIRouter(prefix="/v1", tags=["StudentAPI"])


@router.post("/students", status_code=201)
async def create_student(request: Request) -> Response:
    """Register a new student after validating JSON payload and fields."""
    raw_bytes = await request.body()
    if not raw_bytes:
        return error_response(422, "empty_body", "Request body is required.", field=None)

    try:
        payload = json.loads(raw_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return error_response(422, "invalid_json", "Request body must be valid JSON.", field=None)

    if not isinstance(payload, dict):
        return error_response(
            422,
            "invalid_payload",
            "Request body must be a JSON object.",
            field=None,
        )

    try:
        student_in = StudentCreate.model_validate(payload)
    except ValidationError as exc:
        return _format_pydantic_error(exc)

    db: Database = request.app.state.db
    student_id = f"stu_{uuid.uuid4().hex[:12]}"
    created_at = utc_now_iso()

    try:
        created = db.create_student(
            student_id=student_id,
            name=student_in.name,
            email=student_in.email,
            branch=student_in.branch,
            created_at=created_at,
        )
    except DuplicateEmailError:
        return error_response(
            409,
            "duplicate_email",
            "A student with this email already exists.",
            field="email",
        )

    return JSONResponse(status_code=201, content={"data": created})


@router.get("/students/{student_id}", status_code=200)
async def get_student(student_id: str, request: Request) -> Response:
    """Fetch a registered student by ID."""
    db: Database = request.app.state.db
    student = db.get_student(student_id)
    if student is None:
        return error_response(
            404,
            "not_found",
            f"Student '{student_id}' was not found.",
            field="id",
        )
    return JSONResponse(status_code=200, content={"data": student})


async def student_api_middleware(request: Request, call_next: Any) -> Response:
    """Enforce X-API-Key on /v1/* and persist every request/response to SQLite."""
    path = request.url.path
    if path != "/v1" and not path.startswith("/v1/"):
        return await call_next(request)

    started = time.perf_counter()
    raw_body = await request.body()
    body_text = raw_body.decode("utf-8", errors="replace") if raw_body else None

    # Allow downstream handlers to read the already-consumed body bytes cleanly.
    async def receive() -> dict[str, Any]:
        return {"type": "http.request", "body": raw_body, "more_body": False}

    request._receive = receive  # noqa: SLF001

    expected_key = request.app.state.settings.student_api_key
    provided_key = request.headers.get("x-api-key")
    run_id = request.headers.get("x-run-id")

    if not provided_key or provided_key != expected_key:
        response: Response = error_response(
            401,
            "unauthorized",
            "Missing or invalid X-API-Key header.",
            field="X-API-Key",
        )
        resp_body = response.body
    else:
        response = await call_next(request)
        chunks: list[bytes] = []
        async for chunk in response.body_iterator:
            chunks.append(chunk)
        resp_body = b"".join(chunks)
        headers = dict(response.headers)
        headers.pop("content-length", None)
        response = Response(
            content=resp_body,
            status_code=response.status_code,
            headers=headers,
            media_type=response.media_type,
        )

    latency_ms = round((time.perf_counter() - started) * 1000.0, 3)
    db: Database = request.app.state.db
    recorded_headers = {
        k: v
        for k, v in request.headers.items()
        if k.lower() != "x-run-id"
    }
    db.log_api_request(
        run_id=run_id,
        method=request.method,
        path=path,
        query=request.url.query or None,
        request_headers=recorded_headers,
        request_body=body_text,
        status_code=response.status_code,
        response_body=resp_body.decode("utf-8", errors="replace"),
        latency_ms=latency_ms,
        created_at=utc_now_iso(),
    )
    return response
