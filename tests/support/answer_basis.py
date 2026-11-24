"""Explicit scripted-author migration using the response schema actually issued to it."""

import copy


def authored_answer(result, response_schema):
    """Keep retained fixture meaning; author the currently issued answer representation."""

    def answer_properties(node):
        if isinstance(node, dict):
            properties = node.get("properties", {})
            if properties.get("tool", {}).get("const") == "answer" and "segments" in properties:
                return properties
            for child in node.values():
                found = answer_properties(child)
                if found is not None:
                    return found
        elif isinstance(node, list):
            for child in node:
                found = answer_properties(child)
                if found is not None:
                    return found
        return None

    properties = answer_properties(response_schema)
    if properties is None or "basis" not in properties["segments"]["items"]["properties"]:
        return copy.deepcopy(result)
    result = copy.deepcopy(result)
    for call in result.get("calls", []):
        if call.get("tool") != "answer":
            continue
        for segment in call.get("segments", []):
            if "basis" not in segment:
                segment["basis"] = [
                    *segment.pop("state_entry_version_ids", []),
                    *segment.pop("citation_handles", []),
                ]
            if "claim" in properties["segments"]["items"]["properties"]:
                # Keep the entire historical fixture sentence, including any
                # qualifications already in it; this is not semantic extraction.
                if "claim" not in segment:
                    segment["claim"] = segment.pop("text")
                segment.setdefault("conditions", [])
                segment.setdefault("uncertainty", [])
        gap_schema = properties.get("goal_gap", {})
        if "anyOf" in gap_schema:
            gap_schema = next(
                (node for node in gap_schema["anyOf"] if node.get("type") == "object"), {}
            )
        conditions = gap_schema.get("properties", {}).get("conditions", {}).get("items", {})
        if conditions and "interventions" not in conditions.get("properties", {}):
            for condition in (call.get("goal_gap") or {}).get("conditions", []):
                if condition.get("interventions") == []:
                    condition.pop("interventions")
        next_value = call.get("goal_next") or {}
        recommendation = next_value.get("recommendation")
        if isinstance(recommendation, dict):
            variants = (
                properties.get("goal_next", {})
                .get("properties", {})
                .get("recommendation", {})
                .get("anyOf", [])
            )
            branch = next(
                (
                    node.get("properties", {})
                    for node in variants
                    if node.get("properties", {}).get("type", {}).get("const")
                    == recommendation.get("type")
                ),
                {},
            )
            if branch:
                if "reviewed_investigation_ids" not in branch:
                    recommendation.pop("reviewed_investigation_ids", None)
                for field in ("execution", "decision_request"):
                    if field not in branch and recommendation.get(field) is None:
                        recommendation.pop(field, None)
    return result
