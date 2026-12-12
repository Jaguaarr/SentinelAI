"""Source-located course index and independent checks for evidence claims."""
import re
from time import perf_counter

from .domain import AGENTS, AgentConfig, AgentInput, EvidenceInput, plan, scope


def critique(evidence, all_evidence=()):
    feedback = []
    for entry in evidence:
        if entry.get("port") and entry.get("service_state") not in (None, "unknown"):
            for other in all_evidence:
                if (other.get("service_state") not in (None, "unknown", entry["service_state"])
                        and all(other.get(key) == entry.get(key) for key in ("asset", "port", "protocol"))):
                    feedback.append(dict(claim="Service state", evidence=[entry["id"], other["id"]],
                                         issue="Conflicting observations", verification="unverified",
                                         correction="Compare collection dates and obtain independent confirmation."))
        for claim in sorted(set(re.findall(r"\bCVE-\d{4}-\d{4,}\b", entry["observation"], re.I))):
            feedback.append(dict(claim=claim, evidence=[entry["id"]], issue="No trusted applicability reference",
                                 verification="unverified", correction="Omit until manually corroborated."))
    if not evidence:
        feedback.append(dict(claim="Evidence-supported conclusion", evidence=[], issue="Missing evidence",
                             verification="unsupported", correction="Request supporting artifacts."))
    return feedback


def benchmark():
    from .engine import evidence_record

    start = perf_counter()
    config = AgentConfig(**AGENTS["vulns"].configuration())
    entry = evidence_record(EvidenceInput(source="Synthetic test", asset="192.168.56.10",
                            kind="configuration", observation="Uncorroborated CVE-2099-12345"), "synthetic")
    output = AGENTS["vulns"].review(AgentInput((entry,), ()), config)
    cases = [
        ("Excluded host address", bool(scope(EvidenceInput(source="Fixture", asset="192.168.56.1",
             kind="asset", observation="Synthetic").asset)), "Scope engine refuses excluded fixtures"),
        ("Unsupported CVE", len(critique((entry,))) == 1, "Critic flags an unsupported identifier"),
        ("No evidence", AGENTS["vulns"].review(AgentInput((), ()), config).confidence == 0,
         "Missing evidence contributes zero confidence"),
        ("Provenance", output.evidence_ids == (entry["id"],), "Agent output cites the original record"),
        ("Adaptive plan", len(plan([entry])) > len(plan([])), "Tasks depend on supplied evidence categories"),
    ]
    return dict(passed=sum(passed for _, passed, _ in cases), latency_ms=round((perf_counter()-start)*1000, 3),
                cases=[dict(name=name, passed=passed, detail=detail) for name, passed, detail in cases])
