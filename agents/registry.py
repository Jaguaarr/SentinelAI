"""Explicit role registry. Agent IDs match existing SQLite mission records."""
from .orchestrator.agent import AGENT as ORCHESTRATOR
from .reconnaissance.agent import AGENT as RECON
from .scanning_enumeration.agent import AGENT as SCAN
from .vulnerability_assessment.agent import AGENT as VULNS
from .exploitation.agent import AGENT as IMPACT
from .post_exploitation.agent import AGENT as EXTENT
from .reporting.agent import AGENT as REPORT


AGENTS = {agent.id: agent for agent in (ORCHESTRATOR, RECON, SCAN, VULNS, IMPACT, EXTENT, REPORT)}
