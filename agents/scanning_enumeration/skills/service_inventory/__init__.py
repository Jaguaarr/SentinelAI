from core.skill_interface import Skill


def review(records):
    return {"services": [
        {key: record.get(key) for key in ("id", "asset", "port", "protocol", "service", "version", "service_state")}
        for record in records
    ]}


SKILL = Skill("service-inventory", review)
