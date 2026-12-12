"""Bound human approval for a recorded offline impact review."""
from datetime import timedelta

from security.audit import binding, event, now, uid
from security.scope import scope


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
