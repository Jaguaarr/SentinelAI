"""Compatibility access for the former single-skill registry."""
from agents.registry import AGENTS
from infrastructure.execution.execution_policy import execute_skill


SKILLS = {key: (agent.skills[0].name, agent.skills[0].review) for key, agent in AGENTS.items()}


def run_skill(agent, records):
    return execute_skill(AGENTS[agent].skills[0], records)
