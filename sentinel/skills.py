"""Registry of the bounded evidence tools assigned to each agent role."""
from collections import Counter

from .review import critique


def inventory(records):
    return {"asset_count": len({record["asset"] for record in records}),
            "categories": dict(Counter(record["kind"] for record in records))}


def summarize(records):
    return {"observations": [
        {key: record[key] for key in ("id", "asset", "source", "provenance", "observation")}
        for record in records
    ]}


def claims(records):
    return {**summarize(records), "verification_issues": critique(records)}


def services(records):
    return {**summarize(records), "services": [
        {key: record.get(key) for key in ("id", "asset", "port", "protocol", "service", "version", "service_state")}
        for record in records
    ]}


def extent(records):
    return {**summarize(records), "verification_required": True}


def report(records):
    return {**inventory(records), "candidates": sum(record["kind"] == "configuration" for record in records)}


# Impact review exposes the proposal's evidence identifiers before approval.
SKILLS = {
    "orchestrator": ("scope-and-inventory", inventory),
    "recon": ("asset-inventory", summarize),
    "scan": ("service-inventory", services),
    "vulns": ("claim-triage", claims),
    "impact": ("impact-review-plan", inventory),
    "extent": ("extent-review", extent),
    "report": ("report-synthesis", report),
}


def run_skill(agent, records):
    name, tool = SKILLS[agent]
    return {"name": name, "result": tool(records)}
