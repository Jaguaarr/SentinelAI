"""Runtime definition for Service Analysis."""
from agents.base_agent import BaseAgent

from .skills.service_inventory import SKILL as SERVICE_INVENTORY
from .skills.scan_result_analysis import SKILL as SCAN_RESULT_ANALYSIS


AGENT = BaseAgent.load(__file__, "scan", "service", (SERVICE_INVENTORY, SCAN_RESULT_ANALYSIS,))
