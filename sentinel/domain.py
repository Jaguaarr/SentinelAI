"""Typed contracts and deterministic offline evidence review."""
from dataclasses import dataclass
from ipaddress import IPv4Address, IPv4Network
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class MissionInput(Contract):
    title: str = Field(min_length=1, max_length=100)
    objective: str = Field(min_length=1, max_length=1500)
    demo: bool = False
    target: IPv4Address | None = None

    @model_validator(mode="after")
    def validate_target(self):
        if self.target and self.demo:
            raise ValueError("Demo missions use the scope of their built-in fixtures.")
        if self.target and (denial := scope(self.target)):
            raise ValueError(denial)
        return self


class EvidenceInput(Contract):
    source: str = Field(min_length=1, max_length=120)
    asset: IPv4Address
    kind: Literal["asset", "service", "configuration", "impact", "extent"]
    observation: str = Field(min_length=1, max_length=2000)


class HumanDecision(Contract):
    decision: Literal["approved", "rejected"]
    reason: str = Field(min_length=1, max_length=500)


class AgentConfig(Contract):
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(min_length=1, max_length=250)
    provider: Literal["deterministic", "local", "remote"] = "deterministic"
    model: str = Field(default="review-v1", min_length=1, max_length=120)
    temperature: float = Field(default=.2, ge=0, le=1)
    max_tokens: int = Field(default=120, ge=32, le=500)
    prompt: str = Field(min_length=1, max_length=1000)
    weights: tuple[float, float, float, float] = (.35, .30, .20, .15)

    @model_validator(mode="after")
    def normalized(self):
        if self.provider == "deterministic" and self.model != "review-v1":
            raise ValueError("The deterministic provider uses review-v1.")
        if not all(0 <= weight <= 1 for weight in self.weights) or abs(sum(self.weights) - 1) > .000001:
            raise ValueError("Weights must be between zero and one and sum to one.")
        return self


class Operation(Contract):
    name: Literal["review_prerecorded_impact"] = "review_prerecorded_impact"
    asset: IPv4Address
    evidence_id: str


EXCLUDED = {"192.168.56.1", "192.168.56.150"}
LAB = IPv4Network("192.168.56.0/24")


def scope(asset: IPv4Address) -> str | None:
    if str(asset) in EXCLUDED:
        return "Explicitly excluded address"
    if asset not in LAB or asset in (LAB.network_address, LAB.broadcast_address):
        return "Outside configured lab host scope"
    return None


@dataclass(frozen=True)
class AgentInput:
    evidence: tuple[dict, ...]
    memory: tuple[dict, ...]


@dataclass(frozen=True)
class AgentOutput:
    observation: str
    recommendation: str
    evidence_ids: tuple[str, ...]
    confidence: float
    components: dict
    verification: str


@dataclass(frozen=True)
class BaseAgent:
    id: str
    name: str
    kind: str
    responsibility: str

    def configuration(self) -> dict:
        return AgentConfig(name=self.name, description=self.responsibility,
                           prompt="Review supplied evidence and preserve source provenance.").model_dump(mode="json")

    def review(self, inputs: AgentInput, config: AgentConfig) -> AgentOutput:
        evidence = inputs.evidence
        components = dict(zip(
            ("source_reliability", "evidence_quality", "knowledge_consistency", "independent_agreement"),
            (.50 if evidence else 0, .70 if evidence else 0, 0, 0),
        ))
        observation = f"{len(evidence)} supplied record(s) matched this review."
        if self.kind and len(evidence) == 1:
            record = evidence[0]
            observation = f"{record['provenance'].title()} {self.kind} record for {record['asset']}: {record['observation']}"
        if self.id == "orchestrator":
            observation = f"Planned review for {len(evidence)} record(s) across {len({e['asset'] for e in evidence})} asset(s)."
        if self.id == "report":
            candidates = sum(e["kind"] == "configuration" for e in evidence)
            observation = f"Reviewed {len(evidence)} supplied record(s) with {candidates} candidate configuration observation(s)."
        verification = "Source and scope checked. Underlying claim requires independent corroboration."
        if not evidence:
            verification = "Insufficient evidence. No claim promoted."
        return AgentOutput(observation, self.responsibility, tuple(e["id"] for e in evidence),
                           round(sum(a * b for a, b in zip(components.values(), config.weights)), 3),
                           components, verification)


AGENTS = {
    agent.id: agent for agent in (
        BaseAgent("orchestrator", "Orchestrator", "", "Review mission scope and coordinate the dependency plan"),
        BaseAgent("recon", "Reconnaissance", "asset", "Summarize supplied asset observations"),
        BaseAgent("scan", "Service Analysis", "service", "Summarize supplied service observations"),
        BaseAgent("vulns", "Vulnerability Analysis", "configuration", "Triage candidate configuration findings"),
        BaseAgent("impact", "Impact Assessment", "impact", "Review prerecorded impact observations"),
        BaseAgent("extent", "Extent Assessment", "extent", "Review supplied compromise extent observations"),
        BaseAgent("report", "Reporting", "", "Synthesize supported conclusions and open questions"),
    )
}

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
    for key, agent in AGENTS.items():
        if not agent.kind:
            continue
        for record in evidence:
            if record["kind"] != agent.kind:
                continue
            asset = record["asset"]
            previous = asset_dependencies.setdefault(asset, [])
            previous.append(add(key, [record], [root, *previous[-1:]]))
    add("report", evidence, [items[-1] for items in asset_dependencies.values()] or [root])
    return tasks
