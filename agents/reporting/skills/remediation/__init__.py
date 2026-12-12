from core.skill_interface import Skill


def review(records):
    return {"follow_up": [{"evidence_id": record["id"], "action": "Confirm the observation before assigning an owner."}
                          for record in records if record["kind"] == "configuration"]}


SKILL = Skill("remediation", review)
