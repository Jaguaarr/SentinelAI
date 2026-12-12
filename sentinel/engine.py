"""Mission state changes and approval execution within a database transaction."""
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
import hashlib
import json
from uuid import uuid4

from .domain import AGENTS, AgentConfig, AgentInput, DEMO, EvidenceInput, Operation, plan, scope
from .review import critique, retrieve
from .skills import run_skill


def now():
    return datetime.now(timezone.utc)


def uid():
    return uuid4().hex


def event(db, state, kind, description, **details):
    entry = dict(id=uid(), mission=state["id"], timestamp=now().isoformat(),
                 type=kind, description=description, **details)
    db.execute("INSERT INTO events(mission,data) VALUES (?,?)", (state["id"], json.dumps(entry)))


def evidence_record(data, provenance):
    content = data.model_dump(mode="json")
    return dict(**content, id=uid(), timestamp=now().isoformat(), provenance=provenance,
                verification="unverified", digest=binding(content))


def binding(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def create(data):
    evidence = [evidence_record(EvidenceInput(source="SentinelAI demo fixture", kind=kind,
                 asset=asset, observation=observation), "synthetic") for kind, asset, observation in DEMO] if data.demo else []
    return dict(**data.model_dump(mode="json"), id=uid(), status="draft", evidence=evidence, tasks=plan(evidence),
                decisions=[], approvals=[], memory=[], findings=[], created_at=now().isoformat())


def config(db, agent):
    row = db.execute("SELECT data FROM configs WHERE agent=?", (agent,)).fetchone()
    return AgentConfig.model_validate_json(row[0]) if row else AgentConfig(**AGENTS[agent].configuration())


def propose(db, state, operation, agent, task=None, decision=None):
    params = operation.model_dump(mode="json")
    evidence = next((e for e in state["evidence"] if e["id"] == operation.evidence_id), None)
    denial = scope(operation.asset)
    if not denial and (not evidence or evidence["asset"] != params["asset"] or evidence["kind"] != "impact"):
        denial = "Operation requires matching impact evidence"
    envelope = dict(operation=params, mission=state["id"], agent=agent, task=task,
                    policy=denial or "Allowed offline review")
    record = dict(id=uid(), envelope=envelope, binding=binding(envelope),
                  status="policy-blocked" if denial else "pending", reason=None,
                  decision_id=decision, expires_at=(now()+timedelta(minutes=30)).isoformat())
    state["approvals"].append(record)
    event(db, state, "policy_blocked" if denial else "approval_requested", envelope["policy"],
          agent=agent, task=task, approval=record["id"], evidence=[operation.evidence_id], policy=envelope["policy"])
    return record


def resolve(db, state, approval, status, reason):
    approval.update(status=status, reason=reason, resolved_at=now().isoformat())
    task_id = approval["envelope"]["task"]
    card = next((d for d in state["decisions"] if d["id"] == approval["decision_id"]), None)
    task = next((t for t in state["tasks"] if t["id"] == task_id), None)
    outcome = "Completed offline evidence review" if status == "approved" else "Review skipped"
    if task:
        task["status"] = "completed" if status == "approved" else "rejected"
    if card:
        card.update(human_decision=status, human_reason=reason, outcome=outcome,
                    approval_id=approval["id"])
        record = dict(id=uid(), mission=state["id"], agent=card["agent"], timestamp=now().isoformat(),
                      content=outcome, evidence_ids=card["evidence_ids"], type="episodic",
                      provenance=card["id"], verification="observed decision", confidence=card["confidence"])
        state["memory"].append(record)
        card["memory_updates"].append(record)
    event(db, state, "approval_resolved", outcome, task=task_id, agent=approval["envelope"]["agent"],
          approval=approval["id"], human_decision=status, reason=reason)


def tick(db, state):
    if state["status"] != "running":
        return
    for approval in state["approvals"]:
        if approval["status"] == "pending" and now() >= datetime.fromisoformat(approval["expires_at"]):
            resolve(db, state, approval, "expired", "Approval window elapsed")
    statuses = {t["id"]: t["status"] for t in state["tasks"]}
    terminal = {"completed", "rejected", "blocked", "failed"}
    task = next((t for t in state["tasks"] if t["status"] == "pending"
                 and all(statuses[d] in terminal for d in t["dependencies"])), None)
    if not task:
        if all(status in terminal for status in statuses.values()):
            state["status"] = "completed"
            event(db, state, "mission_completed", "Evidence review completed")
        return
    started = now()
    task.update(status="running", started_at=started.isoformat())
    agent = AGENTS[task["agent"]]
    inputs = tuple(e for e in state["evidence"] if e["id"] in task["evidence_ids"])
    memory = tuple(state["memory"][-3:])
    settings = config(db, agent.id)
    event(db, state, "task_started", task["description"], task=task["id"], agent=agent.id)
    output = asdict(agent.review(AgentInput(inputs, memory), settings))
    references = retrieve(state["objective"] + " " + agent.responsibility)
    feedback = critique(inputs)
    card = dict(**output, id=uid(), task=task["id"], agent=agent.id, timestamp=started.isoformat(),
                inputs=inputs, retrieved_memory=memory, memory_updates=[], policy="Local read-only analysis",
                human_decision=None, human_reason=None, outcome="Completed local review",
                explanation=task["rationale"], justification=task["acceptance"],
                limitations="Confidence is an evidence heuristic, not a probability or CVSS score.",
                alternatives="A supplied observation may represent incomplete or inaccurate context.",
                objective=state["objective"], configuration=settings.model_dump(mode="json"),
                course_references=references, critic_feedback=feedback, skill_call=run_skill(agent.id, inputs),
                execution_provider="deterministic")
    state["decisions"].append(card)
    if agent.id == "impact":
        record = propose(db, state, Operation(asset=inputs[0]["asset"], evidence_id=inputs[0]["id"]),
                         agent.id, task["id"], card["id"])
        blocked = record["status"] == "policy-blocked"
        card.update(policy=record["envelope"]["policy"], proposal=record["envelope"],
                    approval_id=record["id"],
                    outcome="Policy denied review" if blocked else "Awaiting simulated review approval")
        task["status"] = "blocked" if blocked else "awaiting approval"
        return
    memory_record = dict(id=uid(), mission=state["id"], agent=agent.id, timestamp=started.isoformat(),
                         content=output["observation"], evidence_ids=output["evidence_ids"],
                         type="working" if agent.id == "orchestrator" else "shared",
                         provenance=card["id"], verification="unverified", confidence=output["confidence"])
    state["memory"].append(memory_record)
    card["memory_updates"].append(memory_record)
    if agent.id == "vulns":
        for record in inputs:
            state["findings"].append(dict(id=uid(), title="Configuration observation", asset=record["asset"],
                description=record["observation"], severity="Unrated", verification="unverified", cve=None,
                cwe=None, cvss=None, evidence_ids=[record["id"]], decision=card["id"],
                remediation="Independently validate the observation before assigning a remediation owner."))
    task.update(status="completed", duration_ms=round((now()-started).total_seconds()*1000, 2))
    event(db, state, "task_completed", output["verification"], task=task["id"], agent=agent.id,
          evidence=output["evidence_ids"], decision=card["id"])
