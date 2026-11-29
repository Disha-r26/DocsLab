# StudentAPI Reference

StudentAPI provides REST endpoints under base path `/v1` to register students and retrieve student records.

## Authentication

Every request to `/v1/*` **must** include the API key header:

- **Header:** `X-API-Key: sk_demo_docslab`
- **Content-Type (for POST):** `application/json`

Requests missing `X-API-Key` or passing an incorrect key immediately fail with `401 Unauthorized` before request body validation runs.

---

## End-to-End Workflow: Create Then Fetch

1. **Create the student** via `POST /v1/students` with `X-API-Key: sk_demo_docslab`, `Content-Type: application/json`, and `{ "name", "email", "branch" }`.
2. **Read `data.id`** from the `201 Created` JSON response (for example, `"stu_a1b2c3d4e5f6"`).
3. **Fetch the student** via `GET /v1/students/{id}` (using the same `X-API-Key` header) and verify that `data.id`, `data.name`, `data.email`, and `data.branch` in the `200 OK` response match what you created.

---

## POST /v1/students

### Purpose
Creates and persists a new student record with a generated `stu_...` identifier.

### Required Fields
All fields are strict JSON strings; unknown or extra keys are rejected with `422`.

| Field | Type | Required | Rules |
| --- | --- | --- | --- |
| `name` | `string` | Yes | 1–120 characters after trimming leading/trailing whitespace; cannot be blank. |
| `email` | `string` | Yes | Valid email (`local@domain.tld`), 3–254 chars, no spaces, case-insensitively unique. |
| `branch` | `string` | Yes | Exact uppercase value from: `CSE`, `ECE`, `EEE`, `ME`, `CE`. |

### Exact Copy-Paste Request

**Method & Path:** `POST /v1/students`

**Headers:**
```json
{
  "X-API-Key": "sk_demo_docslab",
  "Content-Type": "application/json"
}
```

**JSON Body:**
```json
{
  "name": "Rahul",
  "email": "rahul+example@example.com",
  "branch": "CSE"
}
```

### Exact Expected Response (`201 Created`)

```json
{
  "data": {
    "id": "stu_a1b2c3d4e5f6",
    "name": "Rahul",
    "email": "rahul+example@example.com",
    "branch": "CSE",
    "created_at": "2026-11-28T14:00:00Z"
  }
}
```

### Common Errors & Fixes

| Status | `error.code` | Cause | Fix |
| --- | --- | --- | --- |
| `401` | `unauthorized` | Missing or wrong `X-API-Key` header. | Include header `"X-API-Key": "sk_demo_docslab"`. |
| `409` | `duplicate_email` | Another student already uses this email (case-insensitive). | Use a unique email address or retrieve the existing record if known. |
| `422` | `missing_field` | `name`, `email`, or `branch` is missing. | Provide all three required fields in the JSON body. |
| `422` | `extra_field` | An unrecognized key (e.g., `department`) was included. | Send only `name`, `email`, and `branch`. |
| `422` | `invalid_name` | `name` is blank or not a string. | Pass a non-empty string for `name`. |
| `422` | `invalid_email` | `email` lacks `@`, lacks a valid domain TLD, or contains whitespace. | Pass a valid email like `rahul+run_0001@example.com`. |
| `422` | `invalid_branch` | `branch` is lowercase or outside the allowed enum. | Use exact uppercase `CSE`, `ECE`, `EEE`, `ME`, or `CE`. |
| `422` | `empty_body` / `invalid_json` / `invalid_payload` | Empty body, syntax error, or non-object JSON (e.g., array). | Send a valid JSON object with `Content-Type: application/json`. |

---

## GET /v1/students/{id}

### Purpose
Retrieves a single student record by its `id`.

### Path Parameter & Headers
- **Path parameter:** `id` (`string`, required) — the `data.id` returned by `POST /v1/students`.
- **Header:** `X-API-Key: sk_demo_docslab` (required).

### Exact Copy-Paste Request

**Method & Path:** `GET /v1/students/stu_a1b2c3d4e5f6`

**Headers:**
```json
{
  "X-API-Key": "sk_demo_docslab"
}
```

### Exact Expected Response (`200 OK`)

```json
{
  "data": {
    "id": "stu_a1b2c3d4e5f6",
    "name": "Rahul",
    "email": "rahul+example@example.com",
    "branch": "CSE",
    "created_at": "2026-11-28T14:00:00Z"
  }
}
```

### Common Errors & Fixes

| Status | `error.code` | Cause | Fix |
| --- | --- | --- | --- |
| `401` | `unauthorized` | Missing or wrong `X-API-Key` header. | Include header `"X-API-Key": "sk_demo_docslab"`. |
| `404` | `not_found` | No student matches `{id}` (or wrong URL path). | Pass the exact `data.id` returned by `POST /v1/students` to `/v1/students/{id}`. |

---

## Error Response Format

All error responses (`401`, `404`, `409`, `422`) share this JSON shape:

```json
{
  "error": {
    "code": "invalid_branch",
    "message": "branch must be one of: CSE, ECE, EEE, ME, CE.",
    "field": "branch"
  }
}
```

- `code`: machine-readable error identifier (`string`).
- `message`: human-readable explanation (`string`).
- `field`: offending field or header name (`string`), or `null` for request-level errors.
