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
3. Select **Start** and open **Live Monitoring**. Use **Pause**, **Resume**, or **Stop** from Mission Control.
4. In **Human Validation**, decide on the bound impact review and enter a reason. Demo missions also allow synthetic checks of both excluded addresses.
5. Inspect the original inputs, policy and human outcomes in **Audit & Replay**. Follow evidence links via the record IDs in **Evidence Graph** and **Memory Explorer**.
6. In **Findings & Reporting**, download the branded PDF with the Reporting agent's synthesis or download JSON for the complete audit and decision record.
7. Run the fixed local checks in **Evaluation Lab**. **Agent Studio** shows the offline skill assigned to each role and saves independent settings. Weights affect later decisions. Review instructions are retained as documentation.

## Optional local and remote models

The mission engine always calls the role's registered offline skill. For an optional editorial note, select a role's provider, model identifier, temperature and token limit in **Agent Studio**, then click **Draft completeness note** on that role's card in **Audit & Replay**. The request sends the role and evidence category counts. Its output appears as a draft and does not affect findings, reports, approval or execution.

Use an OpenAI-compatible chat completions endpoint. Set its full URL in the server process environment as `SENTINEL_LOCAL_MODEL_URL` (loopback) or `SENTINEL_REMOTE_MODEL_URL` (HTTPS). Set the matching `SENTINEL_LOCAL_MODEL_KEY` or `SENTINEL_REMOTE_MODEL_KEY` if required. See `.env.example` for names. The server environment controls destinations and credentials. Each agent selects its provider family and model.

## Checks

```powershell
python -m unittest discover -s tests -v
python -m compileall -q sentinel tests run.py
node --check sentinel/web/app.js
```

The optional browser smoke test uses Python Playwright and installed Microsoft Edge. Run it from the repository root with `python -m tests.browser_smoke`. It starts a temporary local service on port 8765 and removes the database after the run. Set `SENTINEL_SMOKE_ARTIFACTS` to an existing directory to capture the dashboard.

## Implementation record

- [Architecture, API and agent fact sheets](docs/implementation.md)
- [Academic coverage and evaluation methodology](docs/academic-coverage.md)
