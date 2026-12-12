from core.skill_interface import Skill


def review(records):
    return {"configuration_candidates": [record["id"] for record in records if record["kind"] == "configuration"],
            "rating": "unrated"}


SKILL = Skill("risk-assessment", review)
