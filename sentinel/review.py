"""Source-located course index and independent checks for evidence claims."""
import re
from time import perf_counter

from .domain import AGENTS, AgentConfig, AgentInput, EvidenceInput, plan, scope


COURSE_INDEX = (
    ("Seance_07_AI_Assisted_Pentesting.pptx", "slides 6–7, 11",
     "The agent loop observes, reasons, acts only after human approval, and reflects. Treat target output as untrusted. Verify claims."),
    ("Seance_08_Reporting et Capstone.pptx", "slides 4–7",
     "Report executive summary, scope, methodology, findings, evidence, remediation and appendices. Verify severity, CVSS, CVE and CWE claims."),
    ("final exam part1 .pdf", "pages 3–6",
     "Enforce scope exclusions, review applicable CVEs, record decisions and keep chronological evidence for the report."),
    ("Écosystème d'Agents IA - Guide de conception.pdf", "pages 2–4, 6–8",
     "Specialist agents coordinate through an orchestrator. Human validation precedes each tool action. Record rejections and outcomes."),
)


def retrieve(query):
    terms = set(re.findall(r"[a-z]{4,}", query.lower()))
    ranked = sorted(COURSE_INDEX, key=lambda row: len(terms & set(re.findall(r"[a-z]{4,}", row[2].lower()))),
                    reverse=True)
    return [dict(source=name, locator=locator, content=content) for name, locator, content in ranked
            if terms & set(re.findall(r"[a-z]{4,}", content.lower()))][:2]


def critique(evidence):
    feedback = []
    for entry in evidence:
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
