"""Deployment-defined compatible endpoints for local and remote models."""
import os
from urllib.parse import urlsplit

from .base_provider import ModelUnavailable


def endpoint(provider):
    prefix = f"SENTINEL_{provider.upper()}"
    url = os.getenv(prefix + "_MODEL_URL", "").strip()
    token = os.getenv(prefix + "_MODEL_KEY", "")
    try:
        parsed = urlsplit(url)
        valid = parsed.scheme == "https" and parsed.hostname
        if provider == "local":
            valid = parsed.scheme in {"http", "https"} and parsed.hostname in {"localhost", "127.0.0.1", "::1"}
        if not valid or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ModelUnavailable("Configure a trusted model endpoint in the server environment.")
    except ValueError:
        raise ModelUnavailable("The configured model endpoint is invalid.") from None
    return url, token
