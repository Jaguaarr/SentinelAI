"""Resolve per-agent configuration overrides."""
from agents.registry import AGENTS
from core.schemas import AgentConfig


def config(db, agent):
    row = db.execute("SELECT data FROM configs WHERE agent=?", (agent,)).fetchone()
    return AgentConfig.model_validate_json(row[0]) if row else AgentConfig(**AGENTS[agent].configuration())
