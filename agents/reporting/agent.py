"""Runtime definition for Reporting."""
from agents.base_agent import BaseAgent

from .skills.report_generation import SKILL as REPORT_GENERATION
from .skills.risk_assessment import SKILL as RISK_ASSESSMENT
from .skills.remediation import SKILL as REMEDIATION


AGENT = BaseAgent.load(__file__, "report", "", (REPORT_GENERATION, RISK_ASSESSMENT, REMEDIATION,))
