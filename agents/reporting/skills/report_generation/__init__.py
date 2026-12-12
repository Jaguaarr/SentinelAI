from collections import Counter

from core.skill_interface import Skill


def review(records):
    return {"categories": dict(Counter(record["kind"] for record in records)),
            "candidates": sum(record["kind"] == "configuration" for record in records)}


SKILL = Skill("report-synthesis", review)
