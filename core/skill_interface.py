"""A skill consumes immutable, already ingested evidence and returns JSON data."""
from collections.abc import Callable, Mapping
from dataclasses import dataclass

Evidence = tuple[Mapping[str, object], ...]


@dataclass(frozen=True)
class Skill:
    name: str
    review: Callable[[Evidence], dict]


def observations(records):
    return {"observations": [
        {key: record[key] for key in ("id", "asset", "source", "provenance", "observation")}
        for record in records
    ]}
