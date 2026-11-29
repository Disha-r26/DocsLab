# DocsLab

DocsLab is a live Flagsmith Experimentation system built for **Toggle Wars — Track 01 ("Test Something Real")**. It measures whether AI-friendly API documentation (`llms.txt` + structured Markdown with copy-paste requests, expected responses, error fixes, and workflow steps) helps Gemini function-calling agents complete an API integration task more reliably, in fewer steps, and with fewer tokens than traditional HTML reference documentation.

## Hypothesis

Agents given AI-friendly docs (`docs/treatment/llms.txt` + `docs/treatment/index.md`) complete the StudentAPI registration-and-verification task at a higher rate (`task_success`), in fewer tool-calling turns (`agent_steps`), and with lower token consumption (`token_usage`) than agents given classic HTML reference docs (`docs/control/index.html`) containing the identical API facts.

- **Experiment unit:** One agent execution.
- **Identifier:** `run_id` (unique, stable, e.g., `run_0001`, `aa_0001`).

## Architecture

```mermaid
flowchart LR
    Runner[Experiment Runner<br/>backend/experiment.py] -->|1. get_experiment_flag / exposure| FS[Flagsmith Cloud<br/>docs_format / docs_format_aa]
    FS -->|2. control or treatment| Docs[(Variant Docs<br/>HTML vs llms.txt + MD)]
    Docs -->|3. fetch_documentation| Agent[Gemini Agent<br/>google-genai]
    Agent -->|4. make_api_request + silent X-Run-Id| API[StudentAPI /v1/students]
    API -->|5. HTTP log| SQLite[(SQLite WAL<br/>api_requests + runs + steps)]
    SQLite -->|6. Independent log check| Verifier[Verifier<br/>backend/verifier.py]
    Verifier -->|7. track_event: task_success / agent_steps / token_usage| FS
    Proxy[Backend Results Proxy<br/>FLAGSMITH_ADMIN_API_KEY] -->|Bayesian results| UI[React + Recharts Dashboard]
    SQLite --> UI
```

## How Flagsmith Is Used

Flagsmith is the control plane for the entire experiment—delete Flagsmith and the experiment cannot run:
1. **Multivariate Flags (`docs_format` & `docs_format_aa`):** Both flags are multivariate from creation (`control` default value + keyed `treatment` variation) with 50/50 allocation across 100% rollout in `Docsmith / Development`.
2. **Exposure Tracking:** Every run calls `client.get_experiment_flag(flag_name, identifier=run_id)` right before loading docs, using remote evaluation (`enable_local_evaluation=False`) and `EventProcessorConfig(max_buffer_items=1)` with synchronous per-event flushing so zero events drop.
3. **Conversion & Guardrail Events:** After independent SQLite verification, the harness sends `task_success` (occurrence, `up`, on verified success only), `agent_steps` (mean, `down`), and `token_usage` (mean, `down`) using the identical `run_id`.
4. **A/A Sanity Separation:** `docs_format_aa` (`"DocsLab A/A check"`) uses `aa_` run IDs and serves traditional HTML docs to both arms to verify randomization and event delivery before starting the real experiment (`docs_format`).
5. **Bayesian Analysis & Rollout Check:** The backend Results proxy queries Flagsmith's `/experiments/{id}/results/` endpoint server-side, evaluates the pre-registered decision rule, and provides a plain-evaluation (`get_identity_flags`, zero exposure) post-rollout verification workflow.

## Environment Variables

See [`.env.example`](.env.example):

- `FLAGSMITH_ENVIRONMENT_KEY`: Environment SDK key (`Development`).
- `FLAGSMITH_ADMIN_API_KEY`: Server-side only key for Results proxy (never exposed to browser).
- `FLAGSMITH_PROJECT_ID`: Flagsmith project ID (`56962`).
- `FLAGSMITH_API_URL`: Management API base (`https://api.flagsmith.com/api/v1/`).
- `FLAGSMITH_DASHBOARD_URL`: Dashboard URL (`https://app.flagsmith.com`).
- `FLAGSMITH_AA_FLAG_NAME`: `docs_format_aa`
- `FLAGSMITH_AA_EXPERIMENT_ID`: Flagsmith experiment ID for A/A check.
- `FLAGSMITH_REAL_FLAG_NAME`: `docs_format`
- `FLAGSMITH_REAL_EXPERIMENT_ID`: Flagsmith experiment ID for real A/B test.
- `GEMINI_API_KEY`: Google Gemini API key (`google-genai`).
- `LLM_MODEL`: Flash-tier model ID (`gemini-3.1-flash-lite` — see `.env.example`).
- `LLM_TEMPERATURE`: `0.2`
- `MAX_AGENT_STEPS`: `12`
- `MOCK_LLM`: `false` (`true` allowed only for local smoke tests; sends zero Flagsmith events and is excluded from all stats/charts).
- `STUDENT_API_KEY`: `sk_demo_docslab`
- `STUDENT_API_BASE_URL`: `http://127.0.0.1:8000`
- `DATABASE_PATH`: `data/docslab.db`
- `MAX_RUNS`: `200`
- `MAX_CONCURRENCY`: `2` (or `4` on Paid tier)
- `PORT`: `8000`

## Run Commands

### Windows PowerShell

```powershell
# 1. Backend venv & dependencies
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt

# 2. Build frontend (for single-server mode)
Set-Location frontend
npm install
npm run build
Set-Location ..

# 3. Copy .env.example to .env and fill keys locally
Copy-Item .env.example .env

# 4. Run backend + built frontend (single process)
.\.venv\Scripts\python.exe -m uvicorn backend.app:app --host 127.0.0.1 --port 8000

# Optional: run Vite dev server with hot reload (in frontend/)
npm run dev -- --host 127.0.0.1 --port 5173

# 5. Run tests
.\.venv\Scripts\python.exe -m pytest -v
```

### Linux / macOS

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt

(cd frontend && npm ci && npm run build)
cp .env.example .env  # fill credentials locally

.venv/bin/python -m uvicorn backend.app:app --host 0.0.0.0 --port 8000
.venv/bin/python -m pytest -v
```

### Docker

```bash
docker build -t docslab .
docker run --rm -p 8000:8000 --env-file .env docslab
```

## Real Results & Interpretation

*(To be updated with actual `n`, Flagsmith Bayesian readouts, and honest interpretation after A/A sanity check and M7 real experiment runs complete.)*

## Limitations

- **LLM-simulated agent traffic:** Agents execute a scripted single-task benchmark rather than organic developer production traffic.
- **Single API & single task:** Evaluates one two-step workflow (`POST /v1/students` + `GET /v1/students/{id}`) on StudentAPI.
- **Single model & temperature:** Results reflect the configured Gemini Flash-tier model (`LLM_MODEL`) at `temperature=0.2` and may differ across larger reasoning models or other providers.
