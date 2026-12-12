"""Compatibility import for the mission service."""
import sys
from application import mission_service

sys.modules[__name__] = mission_service
