from collections import Counter

from core.skill_interface import Skill


def review(records):
    return {"asset_count": len({record["asset"] for record in records}),
            "categories": dict(Counter(record["kind"] for record in records))}


SKILL = Skill("scope-and-inventory", review)
