"""Local FastAPI application and server-sent mission activity."""
import asyncio
from contextlib import asynccontextmanager, suppress
from datetime import datetime
import json
import logging
import os
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from application import mission_service as engine
from application.settings import load_settings
from sentinel.analysis import analyze
from agents.registry import AGENTS
from core.schemas import AgentConfig, EvidenceInput, FindingValidation, HumanDecision, MissionInput, Operation
from core.workflow import plan
from security.scope import EXCLUDED, LAB, scope
from security.authorization import evidence_denial
from sentinel.review import benchmark
from sentinel.models import ModelUnavailable, draft_note
from sentinel.knowledge import Knowledge
from infrastructure.reporting.pdf_generator import render_pdf
from infrastructure.storage.sqlite_store import Store


WEB = Path(__file__).resolve().parents[1] / "web"
TRANSITIONS = {
    "start": {"draft": "running"}, "pause": {"running": "paused"},
    "resume": {"paused": "running"},
    "stop": dict.fromkeys(("draft", "running", "paused"), "stopped"),
}


def create_app(path=None, *, run_worker=True):
    limits = load_settings()
    store = Store(Path(path or os.environ.get("SENTINEL_DB", "data/sentinel.db")))
    index = Knowledge.load(Path(os.environ.get("SENTINEL_KNOWLEDGE_DIR", "docs")))
    shareable_index = Knowledge.load(Path(os.environ.get("SENTINEL_SHAREABLE_KNOWLEDGE_DIR", "knowledge")))

    def step():
        with store.transaction() as db:
            keys = db.execute("SELECT id FROM missions WHERE json_extract(state,'$.status')='running'").fetchall()
        for (key,) in keys:
            with store.transaction() as db:
                original = store.load(db, key)
                if original["status"] != "running":
                    continue
                serial = db.execute("SELECT max(seq) FROM events WHERE mission=?", (key,)).fetchone()[0]
                task = engine.ready_task(original)
                settings = engine.config(db, task["agent"]) if task else None
            prepared = None
            if task:
                context = engine.review_context(original, task, settings, index)
                request = result = skill_calls = None
                if (original.get("model_analysis") and settings.provider != "deterministic"
                        and task["agent"] not in {"impact", "extent"}):
                    skill_calls = engine.run_agent_skills(task, context[0])
                    if all("error" not in call for call in skill_calls):
                        request = engine.model_context(original, task, context, shareable_index, settings, skill_calls)
                        result = analyze(settings, request)
                prepared = task["id"], settings, context, request, result, skill_calls
            with store.transaction() as db:
                current = db.execute("SELECT max(seq) FROM events WHERE mission=?", (key,)).fetchone()[0]
                if current != serial:
                    continue
                state = store.load(db, key)
                db.execute("SAVEPOINT mission_step")
                try:
                    engine.tick(db, state, prepared)
                except Exception:
                    logging.getLogger(__name__).error("Mission step failed for %s", state["id"])
                    db.execute("ROLLBACK TO mission_step")
                    state = original
                    state["status"] = "failed"
                    engine.event(db, state, "mission_failed", "Review stopped after an internal error")
                db.execute("RELEASE mission_step")
                store.save(db, state)

    async def worker():
        while True:
            try:
                await asyncio.to_thread(step)
            except Exception:
                logging.getLogger(__name__).error("Mission worker will retry")
            await asyncio.sleep(limits.poll_seconds)

    @asynccontextmanager
    async def lifespan(_app):
        task = asyncio.create_task(worker()) if run_worker else None
        yield
        if task:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

    app = FastAPI(title="SentinelAI", lifespan=lifespan)
    app.state.step = step
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])
    app.mount("/static", StaticFiles(directory=WEB), name="static")

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request, exc):
        return JSONResponse(status_code=422, content={"detail": [
            {key: issue[key] for key in ("loc", "msg", "type")} for issue in exc.errors()
        ]})

    @app.middleware("http")
    async def protect(request: Request, call_next):
        if request.method in {"POST", "PUT"}:
            origin = request.headers.get("origin")
            if origin and origin != f"{request.url.scheme}://{request.headers.get('host')}":
                return Response(status_code=403)
            if request.url.path.startswith("/api/") and request.method in {"POST", "PUT"}:
                length = request.headers.get("content-length")
                if length is None or not length.isdecimal():
                    return Response(status_code=411)
                if int(length) > 16384:
                    return Response(status_code=413)
                if int(length) and request.headers.get("content-type", "").split(";")[0] != "application/json":
                    return Response(status_code=415)
        response = await call_next(request)
        response.headers.update({
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
            "Content-Security-Policy": "default-src 'self'; style-src 'self'; script-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'",
        })
        return response

    def mission(db, key):
        state = store.load(db, key)
        if not state:
            raise HTTPException(404, "Mission not found")
        return state

    @app.get("/", include_in_schema=False)
    def home():
        return FileResponse(WEB / "index.html")

    @app.get("/api/policy")
    def policy():
        return dict(network=str(LAB), excluded=sorted(EXCLUDED), external_actions=False,
                    operation="review_prerecorded_impact")

    @app.get("/api/evaluation")
    def evaluation():
        return benchmark()

    @app.get("/api/knowledge")
    def knowledge():
        return dict(local_sources=sorted({r["source"] for r in index.chunks}), local_errors=index.errors,
                    shareable_sources=sorted({r["source"] for r in shareable_index.chunks}),
                    shareable_errors=shareable_index.errors)

    @app.get("/api/missions")
    def list_missions():
        with store.transaction() as db:
            return [{k: state[k] for k in ("id", "title", "demo", "status")}
                    for (raw,) in db.execute("SELECT state FROM missions ORDER BY rowid DESC")
                    for state in [json.loads(raw)]]

    @app.post("/api/missions", status_code=201)
    def create(data: MissionInput):
        with store.transaction() as db:
            state = engine.create(data)
            store.save(db, state)
            engine.event(db, state, "mission_created", "Draft and dependency plan created")
            return state

    @app.get("/api/missions/{key}")
    def read(key: str):
        with store.transaction() as db:
            return mission(db, key)

    @app.post("/api/missions/{key}/evidence", status_code=201)
    def ingest(key: str, data: EvidenceInput):
        with store.transaction() as db:
            state = mission(db, key)
            if state["status"] not in {"draft", "paused"} or len(state["evidence"]) >= limits.evidence_limit:
                raise HTTPException(409, f"Evidence is editable in draft or while paused, up to {limits.evidence_limit} records")
            denial = evidence_denial(data.asset, state.get("target"))
            if denial:
                engine.event(db, state, "policy_blocked", denial, policy=denial)
            else:
                entry = engine.evidence_record(data, "imported")
                if any(e["digest"] == entry["digest"] for e in state["evidence"]):
                    raise HTTPException(409, "Identical evidence is already in this mission")
                state["evidence"].append(entry)
                if state["status"] == "draft":
                    state["tasks"] = plan(state["evidence"])
                else:
                    engine.extend_plan(state, entry)
                    engine.event(db, state, "plan_extended", "Paused plan revised for new evidence", evidence=[entry["id"]])
                engine.event(db, state, "evidence_imported", "Evidence recorded as unverified", evidence=[entry["id"]])
                store.save(db, state)
                return entry
        raise HTTPException(403, denial)

    @app.post("/api/missions/{key}/control/{action}")
    def control(key: str, action: str):
        with store.transaction() as db:
            state = mission(db, key)
            status = TRANSITIONS.get(action, {}).get(state["status"])
            if not status:
                raise HTTPException(409, "Invalid mission transition")
            if status == "stopped":
                for approval in state["approvals"]:
                    if approval["status"] == "pending":
                        engine.resolve(db, state, approval, "expired", "Mission stopped")
                for task in state["tasks"]:
                    if task["status"] == "pending":
                        task["status"] = "blocked"
            state["status"] = status
            engine.event(db, state, f"mission_{status}", f"Mission status changed to {status}")
            store.save(db, state)
            return state

    @app.post("/api/missions/{key}/policy-check")
    def policy_check(key: str, data: Operation):
        with store.transaction() as db:
            state = mission(db, key)
            if not state["demo"] or not scope(data.asset):
                raise HTTPException(400, "This demonstration endpoint accepts denied synthetic scope checks only")
            if len(state["approvals"]) >= 100:
                raise HTTPException(409, "Mission approval limit reached")
            result = engine.propose(db, state, data, "orchestrator")
            store.save(db, state)
            return result

    @app.post("/api/missions/{key}/approvals/{approval_id}")
    def decide(key: str, approval_id: str, data: HumanDecision):
        with store.transaction() as db:
            state = mission(db, key)
            approval = next((a for a in state["approvals"] if a["id"] == approval_id), None)
            if not approval:
                raise HTTPException(404, "Approval not found")
            if approval["status"] != "pending" or state["status"] != "running":
                raise HTTPException(409, "Approval is unavailable")
            if engine.now() >= datetime.fromisoformat(approval["expires_at"]):
                raise HTTPException(409, "Approval has expired")
            envelope = approval["envelope"]
            if (engine.binding(envelope) != approval["binding"] or envelope["mission"] != key
                    or scope(Operation(**envelope["operation"]).asset)):
                raise HTTPException(409, "Proposal binding or scope is invalid")
            engine.resolve(db, state, approval, data.decision, data.reason)
            store.save(db, state)
            return approval

    @app.get("/api/agents")
    def agents():
        with store.transaction() as db:
            return {key: engine.config(db, key).model_dump(mode="json") for key in AGENTS}

    @app.post("/api/missions/{key}/findings/{finding_id}/validate")
    def validate_finding(key: str, finding_id: str, data: FindingValidation):
        with store.transaction() as db:
            state = mission(db, key)
            finding = next((f for f in state["findings"] if f["id"] == finding_id), None)
            if not finding:
                raise HTTPException(404, "Finding not found")
            if state["demo"] or finding["verification"] != "unverified" or state["status"] == "stopped":
                raise HTTPException(409, "This finding cannot be marked as operator validated")
            record = next((e for e in state["evidence"] if e["id"] == data.evidence_id), None)
            original = [e for e in state["evidence"] if e["id"] in finding["evidence_ids"]]
            if (not record or record["asset"] != finding["asset"] or record["provenance"] != "imported"
                    or record["id"] in finding["evidence_ids"] or record["kind"] not in {"configuration", "impact"}
                    or record["source"].casefold() in {e["source"].casefold() for e in original}):
                raise HTTPException(422, "Select a separately sourced configuration or impact record for this asset")
            if record["kind"] == "impact" and not any(
                a["status"] == "approved" and a["envelope"]["operation"]["evidence_id"] == record["id"]
                for a in state["approvals"]
            ):
                raise HTTPException(409, "Approve the offline impact review before validating with that record")
            finding.update(verification="operator-validated", validation_reason=data.reason,
                           validated_at=engine.now().isoformat(), validation_evidence=record["id"])
            engine.event(db, state, "finding_validated", data.reason, evidence=[*finding["evidence_ids"], record["id"]],
                         finding=finding_id)
            store.save(db, state)
            return finding

    @app.get("/api/skills")
    def skills():
        return {key: ", ".join(skill.name for skill in agent.skills) for key, agent in AGENTS.items()}

    @app.post("/api/agents/{key}/reset")
    def reset_agent(key: str):
        if key not in AGENTS:
            raise HTTPException(404, "Agent not found")
        with store.transaction() as db:
            db.execute("DELETE FROM configs WHERE agent=?", (key,))
            return engine.config(db, key)

    @app.post("/api/missions/{key}/decisions/{decision_id}/draft-note")
    def draft_decision_note(key: str, decision_id: str):
        from collections import Counter

        with store.transaction() as db:
            state = mission(db, key)
            card = next((entry for entry in state["decisions"] if entry["id"] == decision_id), None)
            if not card:
                raise HTTPException(404, "Decision not found")
            agent = AGENTS[card["agent"]]
            settings = engine.config(db, agent.id)
            counts = Counter(entry["kind"] for entry in card["inputs"])
        try:
            note = draft_note(settings, agent.name, dict(counts))
        except ModelUnavailable as error:
            raise HTTPException(503, str(error)) from None
        return {"note": note, "provider": settings.provider, "model": settings.model}

    @app.put("/api/agents/{key}")
    def configure(key: str, data: AgentConfig):
        if key not in AGENTS:
            raise HTTPException(404, "Agent not found")
        with store.transaction() as db:
            db.execute("INSERT INTO configs VALUES (?,?) ON CONFLICT(agent) DO UPDATE SET data=excluded.data",
                       (key, data.model_dump_json()))
        return data

    @app.get("/api/missions/{key}/events")
    def audit(key: str, after: int = 0):
        with store.transaction() as db:
            mission(db, key)
            return store.events(db, key, after)

    @app.get("/api/missions/{key}/stream")
    async def stream(key: str, request: Request):
        try:
            cursor = max(0, int(request.headers.get("last-event-id", "0")))
        except ValueError:
            raise HTTPException(400, "Invalid event cursor")
        await asyncio.to_thread(audit, key, cursor)

        async def activity():
            nonlocal cursor
            while not await request.is_disconnected():
                batch = await asyncio.to_thread(audit, key, cursor)
                for entry in batch:
                    cursor = entry["seq"]
                    yield f"id: {cursor}\ndata: {json.dumps(entry)}\n\n"
                if not batch:
                    yield ": keepalive\n\n"
                await asyncio.sleep(1)

        return StreamingResponse(activity(), media_type="text/event-stream")

    @app.get("/api/missions/{key}/report")
    def report(key: str):
        with store.transaction() as db:
            state = mission(db, key)
            events, after = [], 0
            while batch := store.events(db, key, after):
                events.extend(batch)
                after = batch[-1]["seq"]
            return dict(executive_summary=f"Offline evidence review. {len(state['findings'])} candidate finding(s).",
                        scope=policy(), methodology="Categorize artifacts, review provenance, gate impact review and preserve decisions.",
                        recommendations="Validate candidate findings against independent evidence.",
                        maturity="Deterministic local review. Verification requires sources outside this application.",
                        mission=state, audit=events)

    @app.get("/api/missions/{key}/report.pdf")
    def report_pdf(key: str):
        with store.transaction() as db:
            state = mission(db, key)
        return Response(render_pdf(state), media_type="application/pdf",
                        headers={"Content-Disposition": 'attachment; filename="sentinel-assessment.pdf"'})

    return app
