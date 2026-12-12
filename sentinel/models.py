"""Optional model drafting, isolated from mission control and evidence contents."""
import os
from urllib.parse import urlsplit

import httpx


class ModelUnavailable(Exception):
    pass


def draft_note(settings, role, counts):
    if settings.provider == "deterministic":
        return f"{role} reviewed {sum(counts.values())} supplied record(s). Verify claims against independent evidence."

    note, _ = completion(settings, [
        {"role": "system", "content": "Write a short editorial note on evidence completeness. Use only counts. "
         "Do not create findings, commands, exploit steps, tool calls or target-specific advice."},
        {"role": "user", "content": f"Role: {role}. Evidence categories and counts: {counts}."},
    ])
    return note[:1500]


def completion(settings, messages, *, json_mode=False):
    prefix = f"SENTINEL_{settings.provider.upper()}"
    url = os.getenv(prefix + "_MODEL_URL", "").strip()
    token = os.getenv(prefix + "_MODEL_KEY", "")
    if settings.provider == "groq":
        url = "https://api.groq.com/openai/v1/chat/completions"
        token = os.getenv("GROQ_API_KEY", "")
        if not token:
            raise ModelUnavailable("Set GROQ_API_KEY in the server environment.")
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
        with httpx.Client(timeout=12, follow_redirects=False, trust_env=False) as client:
            body = {"model": settings.model, "temperature": settings.temperature,
                    "max_tokens": settings.max_tokens, "messages": messages}
            if json_mode:
                body["response_format"] = {"type": "json_object"}
            response = client.post(url, headers=headers, json=body)
            response.raise_for_status()
            payload = response.json()
            note = payload["choices"][0]["message"]["content"]
            usage = payload.get("usage") or {}
            tokens = {name: usage[name] for name in ("prompt_tokens", "completion_tokens", "total_tokens")
                      if type(usage.get(name)) is int and usage[name] >= 0}
            if isinstance(note, str) and note.strip():
                return note.strip(), tokens
    except (httpx.HTTPError, KeyError, IndexError, ValueError, TypeError):
        raise ModelUnavailable("The model endpoint did not return a usable response.") from None
    raise ModelUnavailable("The model endpoint returned an empty response.")
