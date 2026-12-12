"""Typed contracts and deterministic offline evidence review."""
from ipaddress import IPv4Address
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


from security.scope import scope


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class MissionInput(Contract):
    title: str = Field(min_length=1, max_length=100)
    objective: str = Field(min_length=1, max_length=1500)
    demo: bool = False
    target: IPv4Address | None = None
    model_analysis: bool = False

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
    port: int | None = Field(default=None, ge=1, le=65535)
    protocol: Literal["tcp", "udp"] | None = None
    service: str | None = Field(default=None, max_length=80)
    version: str | None = Field(default=None, max_length=120)
    service_state: Literal["open", "closed", "filtered", "unknown"] | None = None

    @model_validator(mode="after")
    def service_fields(self):
        fields = (self.port, self.protocol, self.service, self.version, self.service_state)
        if any(field is not None for field in fields):
            if self.kind != "service" or not self.port or not self.protocol:
                raise ValueError("Structured service records require kind=service, port and protocol.")
        return self


class HumanDecision(Contract):
    decision: Literal["approved", "rejected"]
    reason: str = Field(min_length=1, max_length=500)


class FindingValidation(Contract):
    evidence_id: str = Field(min_length=1, max_length=64)
    reason: str = Field(min_length=1, max_length=500)


class AgentConfig(Contract):
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(min_length=1, max_length=250)
    provider: Literal["deterministic", "groq", "local", "remote"] = "deterministic"
    model: str = Field(default="review-v1", min_length=1, max_length=120)
    temperature: float = Field(default=.2, ge=0, le=1)
    max_tokens: int = Field(default=120, ge=32, le=500)
    prompt: str = Field(min_length=1, max_length=1000)
    weights: tuple[float, float, float, float] = (.35, .30, .20, .15)
    memory_limit: int = Field(default=4, ge=0, le=10)
    reference_limit: int = Field(default=3, ge=0, le=5)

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
