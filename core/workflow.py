"""Build the evidence review graph with stable role identifiers."""
from pathlib import Path

import yaml

from agents.registry import AGENTS


WORKFLOW_PATH = Path(__file__).resolve().parents[1] / "config" / "workflow.yaml"
SPECIALISTS = yaml.safe_load(WORKFLOW_PATH.read_text(encoding="utf-8"))["specialists"]
if sorted(SPECIALISTS) != sorted(agent.id for agent in AGENTS.values() if agent.kind):
    raise ValueError("workflow.yaml must list every specialist exactly once")


DEMO = (
    ("asset", "192.168.56.10", "Synthetic inventory identifies a legacy payroll web application."),
    ("service", "192.168.56.10", "Synthetic inventory records an HTTP service."),
    ("configuration", "192.168.56.10", "Fixture describes unsafe query construction in a legacy payroll form."),
    ("configuration", "192.168.56.20", "Fixture describes anonymous access on a legacy file service."),
    ("impact", "192.168.56.10", "Synthetic assessment describes potential access to confidential payroll data."),
    ("extent", "192.168.56.20", "Synthetic assessment does not establish the extent of exposure."),
)


def plan(evidence: list[dict]) -> list[dict]:
    tasks = []

    def add(agent, records, dependencies):
        tasks.append(dict(id=f"T-{len(tasks)+1:03}", agent=agent, evidence_ids=[e["id"] for e in records],
                          dependencies=dependencies, status="pending",
                          description=AGENTS[agent].responsibility,
                          acceptance="Preserve source IDs and record verification limits.",
                          rationale=f"Route to {AGENTS[agent].name} for its assigned evidence category."))
        return tasks[-1]["id"]

    root = add("orchestrator", evidence, [])
    asset_dependencies = {}
    for key in SPECIALISTS:
        agent = AGENTS[key]
        for record in evidence:
            if record["kind"] != agent.kind:
                continue
            asset = record["asset"]
            previous = asset_dependencies.setdefault(asset, [])
            previous.append(add(key, [record], [root, *previous[-1:]]))
    add("report", evidence, [items[-1] for items in asset_dependencies.values()] or [root])
    return tasks
