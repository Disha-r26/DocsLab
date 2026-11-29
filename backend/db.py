"""SQLite persistence layer for StudentAPI, request logs, runs, transcripts, and experiments."""

from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator


class DuplicateEmailError(Exception):
    """Raised when creating a student with an already-registered email."""


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS students (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    branch TEXT NOT NULL CHECK (branch IN ('CSE', 'ECE', 'EEE', 'ME', 'CE')),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS api_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT,
    method TEXT NOT NULL,
    path TEXT NOT NULL,
    query TEXT,
    request_headers TEXT NOT NULL,
    request_body TEXT,
    status_code INTEGER NOT NULL,
    response_body TEXT NOT NULL,
    latency_ms REAL NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_api_requests_run_id
    ON api_requests (run_id, id);

CREATE TABLE IF NOT EXISTS experiments (
    batch_id TEXT PRIMARY KEY,
    experiment_type TEXT NOT NULL,
    flag_name TEXT NOT NULL,
    flagsmith_experiment_id TEXT,
    requested_runs INTEGER NOT NULL,
    completed_runs INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL,
    is_mock INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    finished_at TEXT
);

CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    batch_id TEXT,
    experiment_type TEXT NOT NULL,
    flag_name TEXT,
    variant TEXT,
    served_docs TEXT,
    model TEXT NOT NULL,
    status TEXT NOT NULL,
    failure_reason TEXT,
    verifier_reason TEXT,
    steps INTEGER NOT NULL DEFAULT 0,
    input_tokens INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    total_tokens INTEGER NOT NULL DEFAULT 0,
    latency_ms REAL NOT NULL DEFAULT 0,
    agent_summary TEXT,
    is_mock INTEGER NOT NULL DEFAULT 0,
    exposure_sent INTEGER NOT NULL DEFAULT 0,
    events_sent TEXT,
    created_at TEXT NOT NULL,
    finished_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_runs_batch_id
    ON runs (batch_id, created_at);

CREATE TABLE IF NOT EXISTS run_steps (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    step_number INTEGER NOT NULL,
    tool_name TEXT NOT NULL,
    tool_args TEXT NOT NULL,
    tool_response TEXT NOT NULL,
    response_status INTEGER,
    input_tokens INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    total_tokens INTEGER NOT NULL DEFAULT 0,
    latency_ms REAL NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_run_steps_run_id
    ON run_steps (run_id, step_number, id);
"""


class Database:
    """Thread-safe SQLite wrapper using WAL mode."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self.init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=15.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA busy_timeout=5000;")
            conn.execute("PRAGMA foreign_keys=ON;")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(SCHEMA_SQL)

    def create_student(
        self,
        *,
        student_id: str,
        name: str,
        email: str,
        branch: str,
        created_at: str,
    ) -> dict[str, Any]:
        with self._lock, self._connect() as conn:
            try:
                conn.execute(
                    """
                    INSERT INTO students (id, name, email, branch, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (student_id, name, email, branch, created_at),
                )
            except sqlite3.IntegrityError as exc:
                raise DuplicateEmailError("A student with this email already exists.") from exc
        return {
            "id": student_id,
            "name": name,
            "email": email,
            "branch": branch,
            "created_at": created_at,
        }

    def get_student(self, student_id: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT id, name, email, branch, created_at FROM students WHERE id = ?",
                (student_id,),
            ).fetchone()
        return dict(row) if row is not None else None

    def log_api_request(
        self,
        *,
        run_id: str | None,
        method: str,
        path: str,
        query: str | None,
        request_headers: dict[str, str],
        request_body: str | None,
        status_code: int,
        response_body: str,
        latency_ms: float,
        created_at: str,
    ) -> int:
        with self._lock, self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO api_requests (
                    run_id, method, path, query, request_headers,
                    request_body, status_code, response_body, latency_ms, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    method,
                    path,
                    query,
                    json.dumps(request_headers),
                    request_body,
                    status_code,
                    response_body,
                    latency_ms,
                    created_at,
                ),
            )
            return int(cursor.lastrowid)

    def get_api_requests(
        self,
        *,
        run_id: str | None = None,
        limit: int = 500,
    ) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            if run_id is not None:
                rows = conn.execute(
                    """
                    SELECT * FROM api_requests
                    WHERE run_id = ?
                    ORDER BY id ASC
                    LIMIT ?
                    """,
                    (run_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT * FROM api_requests
                    ORDER BY id DESC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
        result: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            item["request_headers"] = json.loads(item["request_headers"])
            result.append(item)
        return result

    def next_run_id(self, prefix: str) -> str:
        """Allocate the next unique sequential identifier like run_0001 or aa_0001."""
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT run_id FROM runs WHERE run_id LIKE ?",
                (f"{prefix}%",),
            ).fetchall()
        max_num = 0
        for row in rows:
            suffix = row["run_id"][len(prefix) :]
            if suffix.isdigit():
                max_num = max(max_num, int(suffix))
        return f"{prefix}{max_num + 1:04d}"

    def create_experiment_batch(
        self,
        *,
        batch_id: str,
        experiment_type: str,
        flag_name: str,
        flagsmith_experiment_id: str | None,
        requested_runs: int,
        is_mock: bool,
        created_at: str,
    ) -> dict[str, Any]:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO experiments (
                    batch_id, experiment_type, flag_name, flagsmith_experiment_id,
                    requested_runs, completed_runs, status, is_mock, created_at
                )
                VALUES (?, ?, ?, ?, ?, 0, 'running', ?, ?)
                """,
                (
                    batch_id,
                    experiment_type,
                    flag_name,
                    flagsmith_experiment_id,
                    requested_runs,
                    1 if is_mock else 0,
                    created_at,
                ),
            )
        return self.get_experiment_batch(batch_id) or {}

    def increment_experiment_batch_progress(self, batch_id: str) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "UPDATE experiments SET completed_runs = completed_runs + 1 WHERE batch_id = ?",
                (batch_id,),
            )

    def finish_experiment_batch(
        self,
        batch_id: str,
        *,
        status: str,
        finished_at: str,
    ) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "UPDATE experiments SET status = ?, finished_at = ? WHERE batch_id = ?",
                (status, finished_at, batch_id),
            )

    def get_experiment_batch(self, batch_id: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM experiments WHERE batch_id = ?",
                (batch_id,),
            ).fetchone()
        if row is None:
            return None
        item = dict(row)
        item["is_mock"] = bool(item["is_mock"])
        return item

    def list_experiment_batches(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM experiments ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        out = []
        for row in rows:
            item = dict(row)
            item["is_mock"] = bool(item["is_mock"])
            out.append(item)
        return out

    def create_run(
        self,
        *,
        run_id: str,
        batch_id: str | None,
        experiment_type: str,
        flag_name: str | None,
        model: str,
        is_mock: bool,
        created_at: str,
    ) -> dict[str, Any]:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO runs (
                    run_id, batch_id, experiment_type, flag_name, model,
                    status, is_mock, created_at
                )
                VALUES (?, ?, ?, ?, ?, 'running', ?, ?)
                """,
                (
                    run_id,
                    batch_id,
                    experiment_type,
                    flag_name,
                    model,
                    1 if is_mock else 0,
                    created_at,
                ),
            )
        return self.get_run(run_id, include_steps=False) or {}

    def update_run(self, run_id: str, **fields: Any) -> None:
        if not fields:
            return
        normalized: dict[str, Any] = {}
        for k, v in fields.items():
            if k in {"is_mock", "exposure_sent"} and isinstance(v, bool):
                normalized[k] = 1 if v else 0
            elif k == "events_sent" and not isinstance(v, str) and v is not None:
                normalized[k] = json.dumps(v)
            else:
                normalized[k] = v
        assignments = ", ".join(f"{k} = ?" for k in normalized)
        values = [*normalized.values(), run_id]
        with self._lock, self._connect() as conn:
            conn.execute(f"UPDATE runs SET {assignments} WHERE run_id = ?", values)

    def add_run_step(
        self,
        *,
        run_id: str,
        step_number: int,
        tool_name: str,
        tool_args: dict[str, Any],
        tool_response: str,
        response_status: int | None,
        input_tokens: int,
        output_tokens: int,
        total_tokens: int,
        latency_ms: float,
        created_at: str,
    ) -> int:
        with self._lock, self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO run_steps (
                    run_id, step_number, tool_name, tool_args, tool_response,
                    response_status, input_tokens, output_tokens, total_tokens,
                    latency_ms, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    step_number,
                    tool_name,
                    json.dumps(tool_args),
                    tool_response,
                    response_status,
                    input_tokens,
                    output_tokens,
                    total_tokens,
                    latency_ms,
                    created_at,
                ),
            )
            return int(cursor.lastrowid)

    def _deserialize_run(self, row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        item["is_mock"] = bool(item["is_mock"])
        item["exposure_sent"] = bool(item["exposure_sent"])
        if item.get("events_sent"):
            try:
                item["events_sent"] = json.loads(item["events_sent"])
            except json.JSONDecodeError:
                item["events_sent"] = []
        else:
            item["events_sent"] = []
        return item

    def get_run(self, run_id: str, *, include_steps: bool = True) -> dict[str, Any] | None:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
            if row is None:
                return None
            item = self._deserialize_run(row)
            if include_steps:
                step_rows = conn.execute(
                    "SELECT * FROM run_steps WHERE run_id = ? ORDER BY step_number ASC, id ASC",
                    (run_id,),
                ).fetchall()
                steps = []
                for sr in step_rows:
                    sd = dict(sr)
                    try:
                        sd["tool_args"] = json.loads(sd["tool_args"])
                    except json.JSONDecodeError:
                        pass
                    steps.append(sd)
                item["transcript_steps"] = steps
        if include_steps:
            item["api_requests"] = self.get_api_requests(run_id=run_id)
        return item

    def list_runs(
        self,
        *,
        experiment_type: str | None = None,
        variant: str | None = None,
        status: str | None = None,
        include_mock: bool = True,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if not include_mock:
            clauses.append("is_mock = 0")
        if experiment_type:
            clauses.append("experiment_type = ?")
            params.append(experiment_type)
        if variant:
            clauses.append("variant = ?")
            params.append(variant)
        if status:
            clauses.append("status = ?")
            params.append(status)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM runs {where_sql} ORDER BY created_at DESC, rowid DESC LIMIT ?",
                (*params, limit),
            ).fetchall()
        return [self._deserialize_run(r) for r in rows]

    def get_local_stats(self, *, experiment_type: str | None = None) -> dict[str, Any]:
        """Compute local database metrics strictly excluding MOCK_LLM runs (is_mock = 0)."""
        clauses = ["is_mock = 0"]
        params: list[Any] = []
        if experiment_type:
            clauses.append("experiment_type = ?")
            params.append(experiment_type)
        where_sql = " AND ".join(clauses)

        with self._lock, self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM runs WHERE {where_sql}",
                params,
            ).fetchall()
            mock_count_row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM runs WHERE is_mock = 1"
                + (" AND experiment_type = ?" if experiment_type else ""),
                ([experiment_type] if experiment_type else []),
            ).fetchone()

        runs = [self._deserialize_run(r) for r in rows]
        completed = [r for r in runs if r["status"] in {"success", "failed", "infra_error"}]
        successful = [r for r in runs if r["status"] == "success"]
        failed = [r for r in runs if r["status"] == "failed"]
        infra_errors = [r for r in runs if r["status"] == "infra_error"]
        non_infra = [r for r in runs if r["status"] in {"success", "failed"}]

        def _arm_stats(arm_name: str) -> dict[str, Any]:
            arm_runs = [r for r in runs if r.get("variant") == arm_name]
            arm_succ = [r for r in arm_runs if r["status"] == "success"]
            arm_fail = [r for r in arm_runs if r["status"] == "failed"]
            arm_infra = [r for r in arm_runs if r["status"] == "infra_error"]
            arm_eval = [r for r in arm_runs if r["status"] in {"success", "failed"}]
            denom = len(arm_eval)
            return {
                "variant": arm_name,
                "total": len(arm_runs),
                "successful": len(arm_succ),
                "failed": len(arm_fail),
                "infra_errors": len(arm_infra),
                "success_rate": round(len(arm_succ) / denom, 4) if denom else None,
                "avg_steps": round(sum(r["steps"] for r in arm_eval) / denom, 2) if denom else None,
                "avg_tokens": round(sum(r["total_tokens"] for r in arm_eval) / denom, 1)
                if denom
                else None,
            }

        denom_total = len(non_infra)
        return {
            "source": "from DocsLab database",
            "experiment_type": experiment_type or "all",
            "total_runs": len(runs),
            "completed_runs": len(completed),
            "successful": len(successful),
            "failed": len(failed),
            "infra_errors": len(infra_errors),
            "success_rate": round(len(successful) / denom_total, 4) if denom_total else None,
            "avg_steps": round(sum(r["steps"] for r in non_infra) / denom_total, 2)
            if denom_total
            else None,
            "avg_tokens": round(sum(r["total_tokens"] for r in non_infra) / denom_total, 1)
            if denom_total
            else None,
            "mock_runs_excluded": int(mock_count_row["cnt"]) if mock_count_row else 0,
            "arms": {
                "control": _arm_stats("control"),
                "treatment": _arm_stats("treatment"),
            },
        }
