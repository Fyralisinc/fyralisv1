"""Strict decoding shared by Jira capture and normalization."""

import json

from .errors import JiraAcquisitionError


def captured_json(raw: bytes, label: str) -> dict[str, object]:
    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate field")
            result[key] = value
        return result

    try:
        value = json.loads(raw, object_pairs_hook=reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise JiraAcquisitionError(f"captured Jira {label} is malformed") from error
    if type(value) is not dict:
        raise JiraAcquisitionError(f"captured Jira {label} is malformed")
    return value
