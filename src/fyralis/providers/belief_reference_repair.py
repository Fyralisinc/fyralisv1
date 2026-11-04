"""Bounded correction of belief references, never of State meaning or authority."""

import copy
import json
from typing import Any

from fyralis.semantic_loop import BeliefReconciliationRequest


def prepare(request: BeliefReconciliationRequest, raw: bytes) -> dict[str, Any] | None:
    payload = json.loads(raw)
    response = payload.get("response", {})
    if response.get("kind") != "finalize":
        return None
    owners = {o.object.token: o for o in request.objects}
    issued = {b.belief.token for o in request.objects for b in o.beliefs}
    issues: list[dict[str, Any]] = []
    properties = {}
    for oi, obj in enumerate(response.get("objects", [])):
        owner = owners.get(obj.get("object"))
        if owner is None:
            return None
        candidates = [
            {"belief": b.belief.token, "question": b.topic, "answer": b.statement}
            for b in owner.beliefs
        ]
        for collection in ("beliefs", "remove"):
            for bi, row in enumerate(obj.get(collection, [])):
                token = row.get("belief")
                if token is None or token in issued:
                    continue
                if not isinstance(token, str) or not candidates:
                    return None
                key = f"r{len(issues)}"
                issues.append(
                    {
                        "key": key,
                        "object_index": oi,
                        "collection": collection,
                        "row_index": bi,
                        "owner": obj["object"],
                        "rejected_decision": row,
                        "candidates": candidates,
                    }
                )
                properties[key] = {"type": "string", "enum": [c["belief"] for c in candidates]}
    if not issues:
        return None
    return {
        "issues": issues,
        "choices": properties,
        "schema": {
            "type": "object",
            "properties": {
                "corrections": {
                    "anyOf": [
                        {
                            "type": "object",
                            "properties": properties,
                            "required": list(properties),
                            "additionalProperties": False,
                        },
                        {"type": "null"},
                    ]
                }
            },
            "required": ["corrections"],
            "additionalProperties": False,
        },
    }


def apply(raw: bytes, repair: dict[str, Any], correction: bytes) -> bytes:
    envelope = json.loads(correction)
    if not isinstance(envelope, dict) or set(envelope) != {"corrections"}:
        raise ValueError("invalid belief reference correction envelope")
    replacements = envelope["corrections"]
    expected = repair["choices"]
    if not isinstance(replacements, dict) or set(replacements) != set(expected):
        raise ValueError("belief reference repair must correct exactly the issued fields")
    payload = copy.deepcopy(json.loads(raw))
    for issue in repair["issues"]:
        key = issue["key"]
        replacement = replacements[key]
        if not isinstance(replacement, str) or replacement not in expected[key]["enum"]:
            raise ValueError("belief reference repair selected an unissued or foreign belief")
        row = payload["response"]["objects"][issue["object_index"]][issue["collection"]][
            issue["row_index"]
        ]
        if row != issue["rejected_decision"]:
            raise ValueError("belief reference repair proposal changed")
        row["belief"] = replacement
    return json.dumps(payload).encode()
