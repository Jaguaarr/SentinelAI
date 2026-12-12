"""Relevance-ranked retrieval across persisted mission memory categories."""
from sentinel.knowledge import relevance, words


def related_memory(state, task, limit):
    query = words(state["objective"] + " " + task["description"])
    evidence = set(task["evidence_ids"])
    ranked = []
    for entry in state["memory"]:
        score = 5 * len(evidence.intersection(entry["evidence_ids"])) + relevance(query, entry["content"])
        if score:
            ranked.append((score, entry["timestamp"], entry))
    ranked.sort(key=lambda row: row[:2], reverse=True)
    return tuple(row[2] for row in ranked[:limit])
