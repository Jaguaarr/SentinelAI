"""Shared evidence-review inputs and outputs."""
from dataclasses import dataclass


@dataclass(frozen=True)
class AgentInput:
    evidence: tuple[dict, ...]
    memory: tuple[dict, ...]
    related: tuple[dict, ...] = ()


@dataclass(frozen=True)
class AgentOutput:
    observation: str
    recommendation: str
    evidence_ids: tuple[str, ...]
    confidence: float
    components: dict
    verification: str
