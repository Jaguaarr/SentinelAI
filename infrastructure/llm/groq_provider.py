"""Server-owned Groq endpoint and credentials."""
import os

from .base_provider import ModelUnavailable


def endpoint():
    token = os.getenv("GROQ_API_KEY", "")
    if not token:
        raise ModelUnavailable("Set GROQ_API_KEY in the server environment.")
    return "https://api.groq.com/openai/v1/chat/completions", token
