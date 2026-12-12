"""Compatibility import for the original ASGI factory and route module."""
import sys
from presentation.api import routes

sys.modules[__name__] = routes
