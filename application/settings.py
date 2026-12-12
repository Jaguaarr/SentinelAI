"""Bounded application settings loaded with the API factory."""
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    poll_seconds: float = Field(ge=.25, le=10)
    evidence_limit: int = Field(ge=1, le=40)


def load_settings():
    path = Path(__file__).resolve().parents[1] / "config" / "settings.yaml"
    return Settings.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
