"""Compatibility imports for the original SentinelAI Python namespace."""
from agents.base_agent import BaseAgent
from agents.registry import AGENTS
from core.context import AgentInput, AgentOutput
from core.schemas import AgentConfig, Contract, EvidenceInput, FindingValidation, HumanDecision, MissionInput, Operation
from core.workflow import DEMO, plan
from security.scope import EXCLUDED, LAB, scope
