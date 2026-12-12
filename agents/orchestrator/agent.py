"""Runtime definition for Orchestrator."""
from agents.base_agent import BaseAgent

from .skills.scope_inventory import SKILL as SCOPE_INVENTORY


AGENT = BaseAgent.load(__file__, "orchestrator", "", (SCOPE_INVENTORY,))
