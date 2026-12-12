"""Scope check shared across import surfaces."""
from .scope import scope


def evidence_denial(asset, target):
    return scope(asset) or (
        "Evidence asset differs from the mission target"
        if target and str(asset) != target else None
    )
