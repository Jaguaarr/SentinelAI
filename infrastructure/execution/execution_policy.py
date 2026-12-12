"""Only skills wired in source code can run. YAML can select from that set."""
import json
from types import MappingProxyType


def execute_skill(skill, records):
    snapshot = tuple(MappingProxyType(dict(record)) for record in records)
    try:
        result = skill.review(snapshot)
        if not isinstance(result, dict):
            raise TypeError("Skill result must be an object")
        json.dumps(result, allow_nan=False)
    except Exception:
        return {"name": skill.name, "error": "Skill failed or returned an invalid result."}
    return {"name": skill.name, "result": result}
