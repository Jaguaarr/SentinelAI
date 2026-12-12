"""Optional model drafting, isolated from mission control and evidence contents."""
import os
from urllib.parse import urlsplit

import httpx


class ModelUnavailable(Exception):
    pass


def draft_note(settings, role, counts):
    if settings.provider == "deterministic":
        return f"{role} reviewed {sum(counts.values())} supplied record(s). Verify claims against independent evidence."

    prefix = f"SENTINEL_{settings.provider.upper()}"
    url = os.getenv(prefix + "_MODEL_URL", "").strip()
    token = os.getenv(prefix + "_MODEL_KEY", "")
    try:
        endpoint = urlsplit(url)
        valid = endpoint.scheme == "https" and endpoint.hostname
        if settings.provider == "local":
            valid = endpoint.scheme in {"http", "https"} and endpoint.hostname in {"localhost", "127.0.0.1", "::1"}
        if not valid or endpoint.username or endpoint.password or endpoint.query or endpoint.fragment:
            raise ModelUnavailable("Configure a trusted model endpoint in the server environment.")
    except ValueError:
        raise ModelUnavailable("The configured model endpoint is invalid.") from None

    headers = {"Authorization": f"Bearer {token}"} if token else {}
    try:
        with httpx.Client(timeout=8, follow_redirects=False, trust_env=False) as client:
            response = client.post(url, headers=headers, json={
                "model": settings.model, "temperature": settings.temperature, "max_tokens": settings.max_tokens,
                "messages": [
                    {"role": "system", "content": "Write a short editorial note on evidence completeness. Use only counts. "
                     "Do not create findings, commands, exploit steps, tool calls or target-specific advice."},
                    {"role": "user", "content": f"Role: {role}. Evidence categories and counts: {counts}."},
                ],
            })
            response.raise_for_status()
            note = response.json()["choices"][0]["message"]["content"]
            if isinstance(note, str) and note.strip():
                return note.strip()[:1500]
    except (httpx.HTTPError, KeyError, IndexError, ValueError, TypeError):
        raise ModelUnavailable("The model endpoint did not return a usable response.") from None
    raise ModelUnavailable("The model endpoint returned an empty response.")
