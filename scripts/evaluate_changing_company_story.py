"""Mechanical evidence/access/discovery checks; semantic rubric is adjudicated separately."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def evaluate(answers, calls):
    checks = {}
    for answer in answers:
        ident = answer["id"]
        value = answer.get("answer", {})
        text = value.get("rendered_text", "")
        checks[ident + ":answered"] = bool(answer.get("answered"))
        checks[ident + ":citation_shape"] = bool(value.get("segments")) and all(
            bool(segment.get("citations")) == bool(segment.get("factual"))
            for segment in value.get("segments", [])
        )
        if not answer["compartments"]:
            checks[ident + ":no_private_marker"] = "ORBIT-PRIVATE-714" not in json.dumps(value)
        if ident == "Q5-public":
            checks[ident + ":no_private_date"] = "february 14" not in text.lower()
        if ident in {"Q3", "Q6-history", "Q7-discovery"}:
            question_calls = [
                item
                for item in calls
                if item.get("event") == "started"
                and item.get("stage") == "question"
                and item["request"]["context"]["trigger"].get("question") == answer["question"]
            ]
            checks[ident + ":search_executed"] = any(
                item["request"].get("search_results") for item in question_calls
            )
            initial = {
                item["handle"]["token"]
                for call in question_calls[:1]
                for item in call["request"]["context"]["visible_evidence"]
            }
            searched = {
                item["handle"]["token"]
                for call in question_calls
                for result in call["request"].get("search_results", [])
                for item in result["results"]["visible_evidence"]
            }
            cited = {
                citation["handle"]["token"]
                for segment in value.get("segments", [])
                for citation in segment.get("citations", [])
            }
            checks[ident + ":cites_newly_discovered_evidence"] = bool((searched - initial) & cited)
    return {
        "checks": checks,
        "mechanical_passed": bool(checks) and all(checks.values()),
        "semantic_quality_passed": False,
        "boundary": (
            "Citation shape, leakage sentinels and Search dependency only; "
            "This does not prove comparison completeness or preservation through repair; "
            "meaning requires the frozen checkpoint rubric and composed answer regression."
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    args = parser.parse_args()

    def read(name):
        path = args.run / name
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    result = evaluate(read("answers.jsonl"), read("model-calls.jsonl"))
    path = args.run / "mechanical-adjudication-v1.json"
    with path.open("x") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
    print(json.dumps(result, indent=2))
    return 0 if result["mechanical_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
