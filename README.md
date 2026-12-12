# Sentinel AI

Sentinel AI is a local, offline workspace for reviewing supplied security evidence. It runs a deterministic seven-role workflow, records human decisions on simulated impact reviews, and preserves the evidence and configuration behind each decision. The dashboard follows the supplied interface reference.

## Run locally

Use Python 3.11 or later. From the repository root in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

Open [Mission Control](http://127.0.0.1:8000). The API schema is available at [OpenAPI JSON](http://127.0.0.1:8000/openapi.json). Set `SENTINEL_DB` in the process environment to use a different file. The default is `data/sentinel.db`. The app runs locally with no API key or external service. Close the server before backing up the database file.

## Walk through a mission

1. Select **Load demo** to create a draft with synthetic evidence, or create a mission with your own review objective and an optional in-scope IPv4 address. When an address is specified, imports must match it.
2. Review the plan. In a draft, import JSON records one at a time with the evidence form. The linked example shows the four required fields. Supported categories are `asset`, `service`, `configuration`, `impact`, and `extent`. Use authorized, sanitized records.
3. Select **Start** in **Mission**. The plan and activity update over SSE. Pause to import another observation and extend the pending plan without erasing prior decisions.
4. Under **Review approvals**, decide on the bound impact review and enter a reason. Demo missions allow synthetic checks of both excluded addresses.
5. In **Results**, inspect Decision Replay, attest to a finding with a separately sourced record and rationale, or download the branded PDF and full JSON.
6. Select a role in **Agents** to change its configuration, inspect its decisions and see its mission memory. **Settings** displays scope, indexed sources and the fixed regression checks.

## Groq, local and remote models

The mission engine calls each role's registered offline skill. To enable structured model analysis for an eligible role, configure its provider, model, instructions and context limits in **Agents**. Create a new mission with **Enable model analysis** selected. Use a sanitized objective and sanitized evidence. Eligible providers receive the objective, selected observations, relevant memory and excerpts from the shareable knowledge directory. Impact and extent reviews remain local. Model responses are recorded as hypotheses. A timeout, provider error or invalid output is recorded as a failed task.

For Groq, set `GROQ_API_KEY` in the server environment. For another OpenAI-compatible Chat Completions endpoint with JSON mode, use `SENTINEL_LOCAL_MODEL_URL` (loopback) or `SENTINEL_REMOTE_MODEL_URL` (HTTPS) with its matching key from `.env.example`. The server environment controls destinations and credentials. Each agent selects its provider family and model. Set `SENTINEL_SHAREABLE_KNOWLEDGE_DIR` to a directory of references approved for transmission to that provider. By default, only the curated `knowledge/` directory is eligible for provider context. Academic files under `docs/` are indexed separately for local replay.

Run the small synthetic ablation with `python -m sentinel.evaluation --provider groq --model YOUR_MODEL_ID`. It makes 12 provider requests and reports failures, accuracy, unsupported claims, evidence completeness, traceability, latency and reported tokens. It requires working provider credentials.

## Checks

```powershell
python -m unittest discover -s tests -v
python -m compileall -q sentinel tests run.py
node --check presentation/web/app.js
```

The optional browser smoke test uses Python Playwright and installed Microsoft Edge. Run it from the repository root with `python -m tests.browser_smoke`. It starts a temporary local service on port 8765 and removes the database after the run. Set `SENTINEL_SMOKE_ARTIFACTS` to an existing directory to capture the dashboard.

## Implementation record

- [Architecture, API and agent fact sheets](docs/implementation.md)
- [Academic coverage and evaluation methodology](docs/academic-coverage.md)
- [Current coverage and academic submission structure](docs/completion-matrix.md)
- [Agent folders and how to modify a skill](docs/agent-skills.md)
