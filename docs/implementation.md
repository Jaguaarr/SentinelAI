# Implementation

## Architecture

```mermaid
flowchart LR
  UI[Local web control center] --> API[FastAPI typed API]
  API --> DB[(SQLite)]
  DB --> O[Orchestrator and mission worker]
  O --> A[Six evidence-review specialists]
  A --> C[Independent evidence critic and course index]
  A --> P[Deterministic scope gate]
  P --> H[Bound human approval]
  H --> DB
  O --> DB
  DB --> SSE[Server-sent audit events]
  SSE --> UI
```

The project started from the source documents and reference image. P0 established typed contracts, transactional mission state, task routing, independent policy, approvals and live monitoring. P1 added captured decision inputs, replay, evidence provenance, memory and local reference retrieval. P2 added relationship inspection, reporting, and an executable verification benchmark.

FastAPI and browser-native JavaScript serve one same-origin application. SQLite and a single background scheduler avoid external infrastructure and allow an offline demo. A mission builds its dependency graph from evidence categories and assets. Related records are ordered by review role. Reporting depends on the terminal task from each branch and can synthesize a mission after rejected or expired reviews. The scheduler advances at most one task per running mission per tick. Submitted objectives are retained for review and reference retrieval. Task decomposition follows evidence category and asset rather than free-form model interpretation.

## Database

| Table | Columns | Semantics |
| --- | --- | --- |
| missions | id, state | JSON snapshot with tasks, evidence records, proposals, decisions, memory and findings |
| events | seq, mission, data | Append-only application event log, indexed by mission and sequence |
| configs | agent, data | Validated independent agent settings |

Task transitions and their events commit in one transaction. An unsuccessful worker step rolls back its changes and records a mission failure. A repository-local database is created on demand. The log is append-only through the application and can be altered by anyone who controls the database file.

## API routes

| Route | Purpose |
| --- | --- |
| GET /api/policy | Locked scope and supported operation |
| GET /api/agents and PUT /api/agents/{agent} | Read and edit deterministic agent configuration |
| GET and POST /api/missions | List missions and create drafts |
| GET /api/missions/{id} | Read state and captured records |
| POST /api/missions/{id}/evidence | Import one typed unverified record in draft |
| POST /api/missions/{id}/control/{action} | Start, pause, resume or stop |
| POST /api/missions/{id}/policy-check | Record a denied scope check on a synthetic mission |
| POST /api/missions/{id}/approvals/{approval} | Approve or reject a pending bound proposal with a reason |
| GET /api/missions/{id}/events?after=0 | Read audit events by cursor |
| GET /api/missions/{id}/stream | Stream audit events with Last-Event-ID support |
| GET /api/missions/{id}/report | Export state, decisions and complete audit |
| GET /api/missions/{id}/report.pdf | Download a branded summary with the Reporting agent's synthesis |
| GET /api/skills | List the fixed skill assigned to each role |
| POST /api/missions/{id}/decisions/{decision}/draft-note | Draft an optional completeness note using the configured provider |
| GET /api/evaluation | Run the fixed verification benchmark |

## Seven agent fact sheets

All mission tasks use deterministic policy and typed, read-only evidence skills. When model analysis is enabled for a mission and configured for an eligible role, the provider receives the role's instructions, bounded observations and relevant context. Pydantic parses the response and the independent verifier checks cited IDs. Model execution occurs outside the SQLite write transaction. An intervening mission event invalidates the result. The orchestrator can prioritize ready analytical work while dependencies and governance remain enforced outside the model.

| Role | Responsibility and supplied data | Tools, context and handoff |
| --- | --- | --- |
| Orchestrator | Review scope and route evidence by category and asset | Dependency planner, mission objective and working memory |
| Reconnaissance | Review supplied asset observations | Typed artifact selection and sourced records |
| Service Analysis | Review supplied service inventory | Typed service records and prior mission context |
| Vulnerability Analysis | Record candidate configuration findings | Missing-evidence checks, unsupported-CVE critic and evidence IDs |
| Impact Assessment | Review prerecorded impact evidence | Exact bound proposal, scope gate and human decision |
| Extent Assessment | Review supplied observations about compromise extent | Scoped records and interpretation limits |
| Reporting | Synthesize candidate findings and unresolved questions | Report builder, audit records and provenance |

Perception validates record type and scope. Routing selects the agent. Review records the observation, rationale, evidence IDs, confidence components and limits. Independent checks flag missing evidence and unsupported CVE references. Human validation precedes resolution of an offline impact proposal. Replay reads the original input, retrieved context, policy, decision and persisted outcome. It exposes the captured decision record.

## Governance

The only proposed operation is `review_prerecorded_impact`. A proposal binds the mission, agent, task, policy and evidence parameters with a reproducible digest. Resolution requires a running mission, a matching pending record, a valid scope and a nonempty reason. Expired and policy-blocked proposals are terminal. Stop expires outstanding proposals and blocks pending tasks. Scope admits hosts in `192.168.56.0/24` with explicit exclusions for `192.168.56.1` and `192.168.56.150`. Scope checks operate on values only.

The UI escapes evidence text and the web service uses same-origin mutation checks and a restrictive content security policy. The server binds to loopback and assumes one trusted local operator. It has no user authentication, role separation, database encryption, automatic credential redaction or external sharing. Keep imported records sanitized and restrict access to the workspace. The schedule bounds work through the evidence cap and a one-pass graph. Approval expiry is checked before resolution and during running mission steps.

## Verification record

- Fourteen tests passed from a clean Python environment. Provider transport uses mocks. Tests cover the Groq request contract, rejection of invented citations, interruption during a request, plan extension, service discrepancies, operator corroboration, retrieval and the ablation scorer.
- Edge passed the loopback smoke test for the four-section interface, evidence upload, live progress, policy denial, approval, structured replay, a deterministic draft note, JSON and PDF downloads, and mobile viewport overflow.
- Python compilation and the browser JavaScript syntax check passed. The frontend serves browser-native assets and has no bundling step.
- The fixed benchmark passed five embedded checks. Starlette emitted a dependency deprecation warning for its HTTPX test client.
