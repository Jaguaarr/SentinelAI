from core.skill_interface import Skill


def review(records):
    assets = {}
    for record in records:
        assets.setdefault(record["asset"], []).append(record["id"])
    return {"reported_assets": assets}


SKILL = Skill("asset-inventory", review)
