"""Runtime definition for Reconnaissance."""
from agents.base_agent import BaseAgent

from .skills.asset_inventory import SKILL as ASSET_INVENTORY
from .skills.evidence_collection import SKILL as EVIDENCE_COLLECTION


AGENT = BaseAgent.load(__file__, "recon", "asset", (ASSET_INVENTORY, EVIDENCE_COLLECTION,))
