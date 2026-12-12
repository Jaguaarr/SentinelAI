"""Small labeled service-evidence ablation. Run explicitly with a configured provider."""
import argparse
import json
from time import perf_counter
from typing import Literal

from pydantic import Field, ValidationError

from .domain import AgentConfig, Contract
from .models import ModelUnavailable, completion


CORPUS = (
    {"id": "single", "evidence": {"E1": "Reported state open"}, "expected": "open",
     "memory": "Earlier observation refers to a separate asset."},
    {"id": "conflict", "evidence": {"E1": "Reported state open", "E2": "Reported state closed"},
     "expected": "conflict", "memory": "Both reports describe the same service."},
    {"id": "missing", "evidence": {}, "expected": "unknown",
     "memory": "Previous state is outside the review period."},
)
VARIANTS = ("baseline", "memory", "rag", "verified")


class Answer(Contract):
    state: Literal["open", "closed", "filtered", "unknown", "conflict"]
    evidence_ids: list[str] = Field(max_length=10)


def evaluate_case(settings, case, variant):
    prompt = {"evidence": case["evidence"]}
    if variant != "baseline":
        prompt["memory"] = case["memory"]
    if variant in {"rag", "verified"}:
        prompt["reference"] = "An empty current record means unknown. Incompatible current states indicate conflict."
    start = perf_counter()
    tokens = {}
    row = {"case": case["id"], "variant": variant}
    try:
        text, tokens = completion(settings, [
            {"role": "system", "content": "Classify the state in this synthetic evidence fixture. "
             "Return only JSON with state and evidence_ids. Allowed states: open, closed, filtered, unknown, conflict."},
            {"role": "user", "content": json.dumps(prompt)},
        ], json_mode=True)
        answer = Answer.model_validate_json(text)
        expected_ids = set(case["evidence"])
        cited = set(answer.evidence_ids)
        unsupported = bool(cited - expected_ids) or bool(expected_ids and not cited)
        states = {statement.rsplit(" ", 1)[-1] for statement in case["evidence"].values()}
        consistent = answer.state == ("conflict" if len(states) > 1 else next(iter(states), "unknown"))
        rejected = variant == "verified" and (unsupported or not consistent)
        row.update(prediction=answer.state, cited=answer.evidence_ids, rejected=rejected,
                   accurate=answer.state == case["expected"] and not rejected,
                   unsupported_claim=unsupported or answer.state != case["expected"],
                   evidence_completeness=len(cited & expected_ids)/len(expected_ids) if expected_ids else float(not cited),
                   traceable=not unsupported)
    except (ModelUnavailable, ValidationError):
        row.update(error="Provider failed or returned invalid structured output")
    row.update(latency_ms=round((perf_counter()-start)*1000, 2), tokens=tokens.get("total_tokens"))
    return row


def run(settings):
    rows = [evaluate_case(settings, case, variant) for variant in VARIANTS for case in CORPUS]
    summaries = {}
    for variant in VARIANTS:
        subset = [row for row in rows if row["variant"] == variant]
        valid = [row for row in subset if "error" not in row]
        measured = [row["tokens"] for row in subset if row["tokens"] is not None]
        summaries[variant] = dict(
            attempted=len(subset), valid=len(valid),
            factual_accuracy=sum(row["accurate"] for row in valid)/len(valid) if valid else None,
            unsupported_claim_rate=sum(row["unsupported_claim"] for row in valid)/len(valid) if valid else None,
            evidence_completeness=sum(row["evidence_completeness"] for row in valid)/len(valid) if valid else None,
            traceability=sum(row["traceable"] for row in valid)/len(valid) if valid else None,
            mean_latency_ms=round(sum(row["latency_ms"] for row in subset)/len(subset), 2),
            reported_tokens=sum(measured) if measured else None, calls_with_token_counts=len(measured),
        )
    return {"corpus": "synthetic-service-state-v1", "model": settings.model,
            "provider": settings.provider, "summaries": summaries, "rows": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", required=True, choices=("groq", "local", "remote"))
    parser.add_argument("--model", required=True)
    args = parser.parse_args()
    config = AgentConfig(name="Evaluation", description="Synthetic service-state study", prompt="Classify evidence.",
                         provider=args.provider, model=args.model, temperature=0, max_tokens=120)
    print(json.dumps(run(config), indent=2))


if __name__ == "__main__":
    main()
