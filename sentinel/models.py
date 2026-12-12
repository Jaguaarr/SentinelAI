"""Provider selection and compatibility entry points for model callers."""
from infrastructure.llm import groq_provider, local_provider
from infrastructure.llm.base_provider import ModelUnavailable, request_completion


def completion(settings, messages, *, json_mode=False):
    if settings.provider == "groq":
        url, token = groq_provider.endpoint()
    else:
        url, token = local_provider.endpoint(settings.provider)
    return request_completion(url, token, settings, messages, json_mode=json_mode)


def draft_note(settings, role, counts):
    if settings.provider == "deterministic":
        return f"{role} reviewed {sum(counts.values())} supplied record(s). Verify claims against independent evidence."

    note, _ = completion(settings, [
        {"role": "system", "content": "Write a short editorial note on evidence completeness. Use only counts. "
         "Do not create findings, commands, exploit steps, tool calls or target-specific advice."},
        {"role": "user", "content": f"Role: {role}. Evidence categories and counts: {counts}."},
    ])
    return note[:1500]
