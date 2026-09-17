"""Current Learning wire shape shared by standalone output and native submission."""

import json
from typing import Any, cast

from pydantic import ValidationError

from fyralis.semantic_loop import MAX_OBJECT_STATE_ENTRY_CHARACTERS, LearningHypothesisOutput


def _object_schema(properties: dict[str, object]) -> dict[str, object]:
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": properties,
        "required": list(properties),
    }


def _learning_assessment_schema() -> dict[str, object]:
    from fyralis.semantic_loop import LearningMeaningAssessment

    raw = LearningMeaningAssessment.model_json_schema()
    definitions = raw.get("$defs", {})

    def strict(node: Any) -> Any:
        if isinstance(node, list):
            return [strict(value) for value in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:
            return strict(definitions[node["$ref"].split("/")[-1]])
        result = {
            key: strict(value)
            for key, value in node.items()
            if key not in {"$defs", "default", "title"}
        }
        if result.get("type") == "object":
            result["additionalProperties"] = False
            result["required"] = list(result.get("properties", {}))
        return result

    return cast(dict[str, object], strict(raw))


def learning_hypothesis_schema() -> dict[str, object]:
    """Stable claim assessment schema; references are checked against each issued packet."""

    def nullable_string(maximum: int) -> dict[str, object]:
        return {
            "anyOf": [
                {"type": "string", "minLength": 1, "maxLength": maximum},
                {"type": "null"},
            ]
        }

    proposal = _object_schema(
        {
            "text": {
                "type": "string",
                "minLength": 1,
                "maxLength": MAX_OBJECT_STATE_ENTRY_CHARACTERS,
            },
            "dimension": {
                "type": "string",
                "minLength": 1,
                "maxLength": 200,
                "description": (
                    "Name the question this proposal addresses. Required for a learned belief; "
                    "an investigation label does not establish a belief."
                ),
            },
            "capability": {
                "anyOf": [
                    _object_schema(
                        {
                            "strength": {"type": "string", "enum": ["weak", "moderate", "strong"]},
                            "confidence": {"type": "string", "enum": ["low", "medium", "high"]},
                        }
                    ),
                    {"type": "null"},
                ],
            },
            "resolution_test": nullable_string(2_000),
            "reviewed_investigation_ids": {
                "type": "array",
                "items": {"type": "string", "minLength": 1},
            },
            "novelty_reason": nullable_string(2_000),
            "reuse_investigation_id": nullable_string(500),
            "target_entry_version_id": nullable_string(500),
            "retire": {"type": "boolean"},
        }
    )
    schema = _object_schema(
        {
            "decision": {
                "type": "string",
                "enum": [
                    "search",
                    "no_candidate",
                    "investigation",
                    "learned_belief",
                    "reviewed_without_change",
                ],
            },
            "search_questions": {
                "type": "array",
                "items": {"type": "string", "minLength": 1, "maxLength": 1_000},
                "maxItems": 3,
            },
            "assessment": {"anyOf": [_learning_assessment_schema(), {"type": "null"}]},
            "proposal": {"anyOf": [proposal, {"type": "null"}]},
            "reason": {"type": "string", "minLength": 1, "maxLength": 1_000},
        }
    )

    schema["title"] = "learning-hypothesis-wire-v4"
    return schema


def decode_learning_submission(
    envelope: object,
) -> tuple[LearningHypothesisOutput | None, list[dict[str, object]]]:
    if not isinstance(envelope, dict) or set(envelope) != {"result"}:
        return None, [{"path": "/", "message": "Provide exactly one result object."}]
    value = envelope["result"]
    allowed = {"decision", "reason", "assessment", "proposal", "search_questions"}
    if isinstance(value, dict) and (extra := set(value) - allowed):
        return None, [
            {
                "path": "/result/" + str(key),
                "message": "Field is not part of the current submission contract.",
            }
            for key in sorted(extra)
        ]
    try:
        output = LearningHypothesisOutput.model_validate_json(json.dumps(value))
    except ValidationError as error:
        return None, [
            {
                "path": "/result/" + "/".join(map(str, item["loc"])),
                "code": item["type"],
                "message": item["msg"],
            }
            for item in error.errors(include_input=False, include_context=False, include_url=False)
        ]
    if output.decision in {"learned_belief", "investigation"} and (
        output.assessment is None or not output.assessment.cases
    ):
        return None, [
            {
                "path": "/result/assessment/cases",
                "message": "Submit the complete observed assessment; empty cases are "
                "an incomplete submission. Never probe with placeholders.",
            }
        ]
    return output, []
