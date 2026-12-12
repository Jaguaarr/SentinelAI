"""Mission state changes and evidence review orchestration."""
from dataclasses import asdict
from datetime import datetime

from agents.registry import AGENTS
from application.agent_service import config
from core.context import AgentInput
from core.schemas import EvidenceInput, Operation
from core.workflow import DEMO, plan
from infrastructure.execution.execution_policy import execute_skill
from security.approval import propose, resolve
from security.audit import binding, event, now, uid
from infrastructure.memory.retrieval import related_memory
from sentinel.review import critique


def evidence_record(data, provenance):
    content = data.model_dump(mode="json", exclude_none=True)
    return dict(**content, id=uid(), timestamp=now().isoformat(), provenance=provenance,
                verification="unverified", digest=binding(content))


def create(data):
    evidence = [evidence_record(EvidenceInput(source="SentinelAI demo fixture", kind=kind,
                 asset=asset, observation=observation), "synthetic") for kind, asset, observation in DEMO] if data.demo else []
    return dict(**data.model_dump(mode="json"), id=uid(), status="draft", evidence=evidence, tasks=plan(evidence),
                decisions=[], approvals=[], memory=[], findings=[], created_at=now().isoformat())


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


def run_agent_skills(task, inputs):
    return [execute_skill(skill, inputs) for skill in AGENTS[task["agent"]].skills]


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


def model_context(state, task, context, provider_index, settings, skill_calls):
    inputs, memory, _ = context
    safe_inputs = [dict(id=e["id"], category=e["kind"], provenance=e["provenance"],
                        observation=e["observation"][:1000])
                   for e in inputs if e["kind"] in {"asset", "service", "configuration"}][:30]
    visible = {e["id"] for e in safe_inputs}
    memory_context = [dict(id=e["id"], content=e["content"][:500], verification=e["verification"])
                      for e in memory if e["evidence_ids"] and set(e["evidence_ids"]) <= visible]
    references = provider_index.search(state["objective"] + " " + task["description"], settings.reference_limit)
    normalized = [call for call in skill_calls if call["name"] in {"scan-result-analysis", "configuration-review"}]
    return dict(objective=state["objective"], role=AGENTS[task["agent"]].name, phase=task["description"],
                evidence=safe_inputs, memory=memory_context,
                normalized_artifacts=normalized,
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
    _, settings, context, consulted, analysis, skill_calls = prepared
    inputs, memory, references = context
    event(db, state, "task_started", task["description"], task=task["id"], agent=agent.id)
    output = asdict(agent.review(AgentInput(inputs, memory, tuple(state["evidence"])), settings))
    feedback = critique(inputs, state["evidence"])
    if not skill_calls:
        skill_calls = run_agent_skills(task, inputs)
    card = dict(**output, id=uid(), task=task["id"], agent=agent.id, timestamp=started.isoformat(),
                inputs=inputs, retrieved_memory=memory, memory_updates=[], policy="Local read-only analysis",
                human_decision=None, human_reason=None, outcome="Completed local review",
                explanation=task["rationale"], justification=task["acceptance"],
                limitations="Confidence is an evidence heuristic, not a probability or CVSS score.",
                alternatives="A supplied observation may represent incomplete or inaccurate context.",
                objective=state["objective"], configuration=settings.model_dump(mode="json"),
                course_references=references, critic_feedback=feedback, skill_call=skill_calls[0], skill_calls=skill_calls,
                execution_provider=settings.provider if analysis else "deterministic",
                model_context=consulted, model_analysis=analysis)
    state["decisions"].append(card)
    if any("error" in call for call in skill_calls):
        card["outcome"] = "Skill execution failed"
        task["status"] = "failed"
        event(db, state, "skill_failed", "A registered review skill failed", task=task["id"], agent=agent.id)
        return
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
