"""Shared evidence-review mechanics. Individual roles own their skills and defaults."""
from dataclasses import dataclass
from pathlib import Path

import yaml

from core.context import AgentInput, AgentOutput
from core.schemas import AgentConfig
from core.skill_interface import Skill


@dataclass(frozen=True)
class BaseAgent:
    id: str
    name: str
    kind: str
    responsibility: str

    settings: AgentConfig
    skills: tuple[Skill, ...]

    @classmethod
    def load(cls, module_file, agent_id, kind, available):
        folder = Path(module_file).resolve().parent
        values = yaml.safe_load((folder / "config.yaml").read_text(encoding="utf-8"))
        if not isinstance(values, dict):
            raise ValueError(f"{agent_id}: config.yaml must contain a mapping")
        enabled = values.pop("skills", None)
        registry = {skill.name: skill for skill in available}
        if (not isinstance(enabled, list) or not enabled or
                any(not isinstance(name, str) or name not in registry for name in enabled) or
                len(set(enabled)) != len(enabled)):
            raise ValueError(f"{agent_id}: skills must be a unique, nonempty list of registered names")
        values["prompt"] = (folder / "prompt.md").read_text(encoding="utf-8").strip()
        settings = AgentConfig.model_validate(values)
        return cls(agent_id, settings.name, kind, settings.description, settings,
                   tuple(registry[name] for name in enabled))

    def configuration(self) -> dict:
        return self.settings.model_dump(mode="json")

    def review(self, inputs: AgentInput, config: AgentConfig) -> AgentOutput:
        evidence = inputs.evidence
        reliability = quality = completeness = corroboration = consistency = 0
        if evidence:
            count = len(evidence)
            reliability = sum(.25 if e["provenance"] == "synthetic" else .5 for e in evidence) / count
            quality = sum(min(len(e["observation"].split()) / 16, 1) for e in evidence) / count
            completeness = sum(
                (sum(bool(e.get(key)) for key in ("port", "protocol", "service", "service_state")) / 4)
                if e["kind"] == "service" else 1 for e in evidence
            ) / count
            pairs = [(entry, other) for entry in evidence for other in inputs.related
                     if entry.get("port") and entry["id"] != other["id"] and entry["source"] != other["source"]
                     and all(entry.get(key) == other.get(key) for key in ("asset", "port", "protocol"))
                     and entry.get("service_state") not in (None, "unknown")
                     and other.get("service_state") not in (None, "unknown")]
            if pairs:
                consistency = sum(entry["service_state"] == other["service_state"] for entry, other in pairs) / len(pairs)
                corroboration = consistency * .5
        components = dict(zip(
            ("source_reliability", "evidence_quality", "evidence_completeness", "knowledge_consistency",
             "source_corroboration"),
            (reliability, quality, completeness, consistency, corroboration),
        ))
        source, detail, knowledge, agreement = config.weights
        weights = (source, detail / 2, detail / 2, knowledge, agreement)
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
                           round(sum(a * b for a, b in zip(components.values(), weights)), 3),
                           components, verification)
