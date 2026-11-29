"""Independent API-side task verifier reading StudentAPI's own SQLite request log."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from backend.db import Database


@dataclass(frozen=True)
class VerificationResult:
    """Ground-truth verification result computed solely from StudentAPI logs."""

    success: bool
    code: str
    reasoning: str
    student_id: str | None = None
    post_request_id: int | None = None
    get_request_id: int | None = None


def expected_email_for_run(run_id: str) -> str:
    """Canonical unique email required for a given run_id."""
    return f"rahul+{run_id}@example.com"


def _parse_data_payload(raw_json: str) -> dict[str, Any] | None:
    try:
        parsed = json.loads(raw_json)
    except json.JSONDecodeError:
        return None
    if not isinstance(parsed, dict):
        return None
    data = parsed.get("data")
    return data if isinstance(data, dict) else None


def verify_run(
    db: Database,
    *,
    run_id: str,
    steps: int,
    max_steps: int = 12,
    expected_name: str = "Rahul",
    expected_email: str | None = None,
    expected_branch: str = "CSE",
) -> VerificationResult:
    """Verify completion solely from StudentAPI's own request log.

    Success requires all three conditions:
      (a) A POST /v1/students logged with status 201 and matching name/email/branch.
      (b) A subsequent GET /v1/students/{that_id} logged with status 200 and matching data.
      (c) steps <= max_steps.
    """
    target_email = expected_email or expected_email_for_run(run_id)
    if steps > max_steps:
        return VerificationResult(
            success=False,
            code="step_limit",
            reasoning=f"Run used {steps} steps, exceeding hard limit of {max_steps}.",
        )

    logs = db.get_api_requests(run_id=run_id)
    if not logs:
        return VerificationResult(
            success=False,
            code="no_api_requests",
            reasoning="No HTTP requests attributed to this run_id were recorded by StudentAPI.",
        )

    post_candidates = [
        row
        for row in logs
        if row["method"] == "POST" and row["path"] == "/v1/students" and row["status_code"] == 201
    ]
    if not post_candidates:
        statuses = [f"{r['method']} {r['path']} -> {r['status_code']}" for r in logs]
        return VerificationResult(
            success=False,
            code="no_valid_create",
            reasoning=f"No POST /v1/students returned 201. Observed: {', '.join(statuses)}.",
        )

    mismatch_reasons: list[str] = []
    missing_get_candidate: tuple[int, str] | None = None

    for post_row in post_candidates:
        post_data = _parse_data_payload(post_row["response_body"])
        if not post_data:
            mismatch_reasons.append("201 response lacked a valid 'data' object")
            continue

        student_id = post_data.get("id")
        if not isinstance(student_id, str) or not student_id:
            mismatch_reasons.append("201 response lacked data.id")
            continue

        if (
            post_data.get("name") != expected_name
            or post_data.get("email") != target_email
            or post_data.get("branch") != expected_branch
        ):
            mismatch_reasons.append(
                f"Created record {post_data!r} did not match expected "
                f"(name={expected_name!r}, email={target_email!r}, branch={expected_branch!r})"
            )
            continue

        # Must have a LATER GET /v1/students/{student_id} returning 200 with matching data
        later_gets = [
            row
            for row in logs
            if row["id"] > post_row["id"]
            and row["method"] == "GET"
            and row["path"] == f"/v1/students/{student_id}"
            and row["status_code"] == 200
        ]
        if not later_gets:
            missing_get_candidate = (post_row["id"], student_id)
            continue

        for get_row in later_gets:
            get_data = _parse_data_payload(get_row["response_body"])
            if (
                get_data is not None
                and get_data.get("id") == student_id
                and get_data.get("name") == expected_name
                and get_data.get("email") == target_email
                and get_data.get("branch") == expected_branch
            ):
                return VerificationResult(
                    success=True,
                    code="verified",
                    reasoning=(
                        f"Verified POST /v1/students -> 201 (req #{post_row['id']}, id={student_id}) "
                        f"followed by GET /v1/students/{student_id} -> 200 (req #{get_row['id']}) "
                        f"with matching fields in {steps}/{max_steps} steps."
                    ),
                    student_id=student_id,
                    post_request_id=post_row["id"],
                    get_request_id=get_row["id"],
                )
            mismatch_reasons.append(
                f"GET /v1/students/{student_id} -> 200 body did not match created student"
            )

    if missing_get_candidate is not None:
        post_id, stu_id = missing_get_candidate
        return VerificationResult(
            success=False,
            code="missing_get_verification",
            reasoning=(
                f"POST /v1/students -> 201 succeeded (req #{post_id}, id={stu_id}), "
                f"but no subsequent GET /v1/students/{stu_id} -> 200 was logged."
            ),
            student_id=stu_id,
            post_request_id=post_id,
        )

    return VerificationResult(
        success=False,
        code="data_mismatch",
        reasoning="; ".join(mismatch_reasons) or "StudentAPI log verification failed.",
    )
