# DocsLab — Hackathon Demo Script (2–3 Minutes)

## 1. Problem & Hypothesis (15 seconds)
- LLM agents increasingly integrate with APIs by reading documentation on the fly, yet most API docs are classic HTML reference tables built for human browsing.
- **Hypothesis:** Giving Gemini function-calling agents AI-friendly documentation (`llms.txt` index per `llmstxt.org` + Markdown with copy-paste requests, expected responses, error fixes, and an end-to-end workflow) improves StudentAPI task completion rate and reduces agent steps and token usage compared to classic HTML reference documentation.

## 2. Live Dashboard & Experimentation Setup (30 seconds)
- Open DocsLab (`http://127.0.0.1:8000` or Vite dev `http://127.0.0.1:5173`).
- Show **Docs Comparison** (`/docs`): side-by-side `docs/control/index.html` vs `docs/treatment/index.md` and `/api/docs/raw/llms.txt` — identical API facts, strictly different format.
- Show **Experiments** (`/experiments`): `"DocsLab A/A check"` (`docs_format_aa`) and `"AI Documentation Performance Experiment"` (`docs_format`), both 50/50 multivariate flags in Flagsmith Cloud (`Docsmith / Development`).

## 3. Live Run & Trace Comparison (45 seconds)
- Open **Transcripts & Runs** (`/transcripts`).
- Compare a **Control** trace vs a **Treatment** trace:
  - Control fetches `index.html`, parses terse HTML tables, and constructs `POST /v1/students` + `GET /v1/students/{id}`.
  - Treatment fetches `llms.txt` first (`llmstxt.org`), follows the link to `index.md`, and reads copy-paste headers/payloads + workflow.
  - Highlight the **Independent Verifier Reasoning** box computed purely from StudentAPI's SQLite `api_requests` log (`201` create followed by matching `200` fetch within `<=12` steps) — never trusting the agent's prose summary.

## 4. Flagsmith Exposures & Bayesian Results (45 seconds)
- Open **Results & Rollout** (`/results`) alongside Flagsmith Cloud (`app.flagsmith.com`):
  - Show how every run calls `get_experiment_flag("docs_format", identifier=run_id)` right before serving docs, and sends `task_success` (occurrence), `agent_steps` (mean), and `token_usage` (mean) with the identical `run_id`.
  - Show A/A sanity check results (confirming 50/50 split and no Sample Ratio Mismatch).
  - Show real experiment Bayesian readouts (enrolled identities, per-arm rates, lift, 95% credible interval, win probability, and pre-registered decision rule).

## 5. Honest Verdict & Rollout Check (15 seconds)
- Read the pre-registered verdict honestly (`>=50` exposures/arm, `>=95%` win probability, 95% CI excluding 0, no SRM).
- Explain rollout verification via plain flag evaluation (`get_identity_flags`, zero extra exposures) and note limitations (LLM-simulated traffic, single task, single Flash model).
