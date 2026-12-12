"""Shared bounded Chat Completions transport."""
import httpx


class ModelUnavailable(Exception):
    pass


def request_completion(url, token, settings, messages, *, json_mode=False):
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
