"""Mission state changes and approval execution within a database transaction."""
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
import hashlib
import json
from uuid import uuid4

from .domain import AGENTS, AgentConfig, AgentInput, DEMO, EvidenceInput, Operation, plan, scope
from .review import critique
from .knowledge import related_memory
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
    content = data.model_dump(mode="json", exclude_none=True)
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


TERMINAL = {"completed", "rejected", "blocked", "failed"}


def ready_task(state):
    statuses = {t["id"]: t["status"] for t in state["tasks"]}
    return next((t for t in state["tasks"] if t["status"] == "pending"
                 and all(statuses[d] in TERMINAL for d in t["dependencies"])), None)


def review_context(state, task, settings, index):
    inputs = tuple(e for e in state["evidence"] if e["id"] in task["evidence_ids"])
    memory = related_memory(state, task, settings.memory_limit)
    query = state["objective"] + " " + task["description"] + " " + " ".join(e["observation"] for e in inputs)
    references = index.search(query, settings.reference_limit)
    return inputs, memory, references


def extend_plan(state, entry):
    tasks = state["tasks"]
    root = next(task for task in tasks if task["agent"] == "orchestrator")
    report = next((task for task in reversed(tasks) if task["agent"] == "report"), None)
    specialist = plan([entry])[1]
    specialist["id"] = f"T-{len(tasks)+1:03}"
    prior = [task["id"] for task in tasks if task["agent"] not in {"orchestrator", "report"}
             and any(e["asset"] == entry["asset"] and e["id"] in task["evidence_ids"] for e in state["evidence"])]
    specialist["dependencies"] = [root["id"], *prior[-1:]]
    tasks.append(specialist)
    if report["status"] == "pending":
        report["dependencies"].append(specialist["id"])
        report["evidence_ids"].append(entry["id"])
    else:
        replacement = plan(state["evidence"])[-1]
        replacement["id"] = f"T-{len(tasks)+1:03}"
        replacement["dependencies"] = [report["id"], specialist["id"]]
        tasks.append(replacement)


def model_context(state, task, context, provider_index, settings):
    inputs, memory, _ = context
    safe_inputs = [dict(id=e["id"], category=e["kind"], provenance=e["provenance"],
                        observation=e["observation"][:1000])
                   for e in inputs if e["kind"] in {"asset", "service", "configuration"}][:30]
    visible = {e["id"] for e in safe_inputs}
    memory_context = [dict(id=e["id"], content=e["content"][:500], verification=e["verification"])
                      for e in memory if e["evidence_ids"] and set(e["evidence_ids"]) <= visible]
    references = provider_index.search(state["objective"] + " " + task["description"], settings.reference_limit)
    return dict(objective=state["objective"], role=AGENTS[task["agent"]].name, phase=task["description"],
                evidence=safe_inputs, memory=memory_context,
                references=[dict(r, id=f"K-{i}") for i, r in enumerate(references, 1)],
                allowed_task_ids=[t["id"] for t in state["tasks"] if t["status"] == "pending"
                                  and t["agent"] in {"recon", "scan", "vulns"}]
                if task["agent"] == "orchestrator" else [])


def tick(db, state, prepared):
    for approval in state["approvals"]:
        if approval["status"] == "pending" and now() >= datetime.fromisoformat(approval["expires_at"]):
            resolve(db, state, approval, "expired", "Approval window elapsed")
    task = ready_task(state)
    if not task:
        if all(item["status"] in TERMINAL for item in state["tasks"]):
            state["status"] = "completed"
            event(db, state, "mission_completed", "Evidence review completed")
        return
    if not prepared or prepared[0] != task["id"]:
        return
    started = now()
    task.update(status="running", started_at=started.isoformat())
    agent = AGENTS[task["agent"]]
    _, settings, context, consulted, analysis = prepared
    inputs, memory, references = context
    event(db, state, "task_started", task["description"], task=task["id"], agent=agent.id)
    output = asdict(agent.review(AgentInput(inputs, memory, tuple(state["evidence"])), settings))
    feedback = critique(inputs, state["evidence"])
    card = dict(**output, id=uid(), task=task["id"], agent=agent.id, timestamp=started.isoformat(),
                inputs=inputs, retrieved_memory=memory, memory_updates=[], policy="Local read-only analysis",
                human_decision=None, human_reason=None, outcome="Completed local review",
                explanation=task["rationale"], justification=task["acceptance"],
                limitations="Confidence is an evidence heuristic, not a probability or CVSS score.",
                alternatives="A supplied observation may represent incomplete or inaccurate context.",
                objective=state["objective"], configuration=settings.model_dump(mode="json"),
                course_references=references, critic_feedback=feedback, skill_call=run_skill(agent.id, inputs),
                execution_provider=settings.provider if analysis else "deterministic",
                model_context=consulted, model_analysis=analysis)
    state["decisions"].append(card)
    if analysis:
        if analysis["status"] == "failed":
            card.update(outcome="Model analysis failed", limitations=analysis["error"])
            task.update(status="failed", duration_ms=analysis["latency_ms"])
            event(db, state, "model_failed", analysis["error"], task=task["id"], agent=agent.id,
                  provider=settings.provider, latency_ms=analysis["latency_ms"])
            return
        hypothesis = analysis["result"]
        card.update(explanation=hypothesis["explanation"], justification=hypothesis["justification"],
                    limitations=hypothesis["limitations"], outcome="Model hypothesis recorded")
        event(db, state, "model_completed", "Structured model hypothesis recorded", task=task["id"],
              agent=agent.id, provider=settings.provider, latency_ms=analysis["latency_ms"],
              tokens=analysis["tokens"])
        if hypothesis["evidence_ids"]:
            model_memory = dict(id=uid(), mission=state["id"], agent=agent.id, timestamp=started.isoformat(),
                                content=hypothesis["conclusion"], evidence_ids=hypothesis["evidence_ids"],
                                type="shared", provenance=card["id"], verification="model hypothesis",
                                confidence=output["confidence"])
            state["memory"].append(model_memory)
            card["memory_updates"].append(model_memory)
        priorities = {task_id: order for order, task_id in enumerate(hypothesis["task_priorities"])}
        if agent.id == "orchestrator" and priorities:
            state["tasks"].sort(key=lambda item: priorities.get(item["id"], len(priorities)))
            event(db, state, "plan_prioritized", "Orchestrator prioritized existing analytical tasks",
                  task=task["id"], agent=agent.id, tasks=list(priorities))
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
    known = {m["provenance"] for m in state["memory"] if m["type"] == "semantic"}
    for reference in references:
        locator = f"{reference['source']} · {reference['locator']}"
        if locator in known or len(known) >= 30:
            continue
        knowledge_record = dict(id=uid(), mission=state["id"], agent=agent.id, timestamp=started.isoformat(),
                                content=reference["content"], evidence_ids=[], type="semantic",
                                provenance=locator, verification="reference excerpt", confidence=0)
        state["memory"].append(knowledge_record)
        card["memory_updates"].append(knowledge_record)
        known.add(locator)
    if agent.id == "vulns":
        for record in inputs:
            state["findings"].append(dict(id=uid(), title="Configuration observation", asset=record["asset"],
                description=record["observation"], severity="Unrated", verification="unverified", cve=None,
                cwe=None, cvss=None, evidence_ids=[record["id"]], decision=card["id"],
                remediation="Independently validate the observation before assigning a remediation owner."))
    task.update(status="completed", duration_ms=round((now()-started).total_seconds()*1000, 2))
    event(db, state, "task_completed", output["verification"], task=task["id"], agent=agent.id,
          evidence=output["evidence_ids"], decision=card["id"])
