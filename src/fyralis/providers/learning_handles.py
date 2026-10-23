"""Conversation-local Learning references; trusted contracts always retain canonical IDs."""

import json
from typing import Any

from fyralis.semantic_loop import learning_model_payload


def _kind(field: str) -> str | None:
    if field in {"entry_id", "entry_ids"}:
        return "E"
    if field.endswith(("entry_version_id", "entry_version_ids")):
        return "S"
    if field in {"object_id", "object_ids", "focus_objects"} or field.endswith(
        ("_object_id", "_object_ids")
    ):
        return "O"
    return None


class LearningHandles:
    """Stable append-only handles, scoped to one native pass, never persisted as identity."""

    def __init__(self) -> None:
        self._forward: dict[tuple[str, str], str] = {}
        self._reverse: dict[str, tuple[str, str]] = {}
        self._counts: dict[str, int] = {}

    def _reference(self, value: Any, kind: str, mode: str) -> Any:
        if isinstance(value, (list, tuple)):
            return [self._reference(item, kind, mode) for item in value]
        if not isinstance(value, str):
            return value  # Preserve malformed shapes for the existing schema checks.
        if mode == "decode":
            found = self._reverse.get(value)
            if found is None or found[0] != kind:
                raise ValueError(
                    f"Unknown {kind} reference handle {value!r}; use an issued {kind} handle"
                )
            return found[1]
        key = (kind, value)
        if key not in self._forward and mode == "issue":
            self._counts[kind] = self._counts.get(kind, 0) + 1
            handle = f"{kind}{self._counts[kind]}"
            self._forward[key] = handle
            self._reverse[handle] = key
        return self._forward.get(key, value)

    def _walk(self, value: Any, mode: str) -> Any:
        if isinstance(value, (list, tuple)):
            return [self._walk(item, mode) for item in value]
        if not isinstance(value, dict):
            return value
        result = {}
        for key, item in value.items():
            kind = _kind(key)
            if kind:
                result[key] = self._reference(item, kind, mode)
            elif key == "rejected_response_json" and mode != "decode" and isinstance(item, str):
                # This is a structured frozen assessment, not free-form source text.
                result[key] = json.dumps(
                    self._walk(json.loads(item), "display"), separators=(",", ":")
                )
            elif key in {"issued_references", "rejected_reference"} and mode != "decode":
                parts = str(value.get("path", "")).split("/")
                field = parts[-2] if parts[-1].isdigit() and len(parts) > 1 else parts[-1]
                reference_kind = _kind(field)
                result[key] = (
                    self._reference(item, reference_kind, "display") if reference_kind else item
                )
            else:
                result[key] = self._walk(item, mode)
        return result

    def issue(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Encode trusted issued material, registering newly visible canonical references."""
        return self._walk(learning_model_payload(payload), "issue")  # type: ignore[no-any-return]

    def display(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Encode diagnostics without issuing a reference from a rejected model proposal."""
        return self._walk(payload, "display")  # type: ignore[no-any-return]

    def decode(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._walk(payload, "decode")  # type: ignore[no-any-return]

    def schema(self, value: Any, field: str = "") -> Any:
        """Only enum values carry references in the request-specific discovery schema."""
        if isinstance(value, list):
            return [self.schema(item, field) for item in value]
        if not isinstance(value, dict):
            return value
        result = {}
        for key, item in value.items():
            if key == "properties" and isinstance(item, dict):
                result[key] = {name: self.schema(node, name) for name, node in item.items()}
            elif key == "enum" and (kind := _kind(field)) is not None:
                result[key] = self._reference(item, kind, "display")
            else:
                result[key] = self.schema(item, field)
        return result


def learning_acknowledgement(receipt: dict[str, Any], seed_id: str) -> dict[str, Any]:
    """Audit receipts remain with the trusted callback; the model only needs settlement."""
    if receipt.get("status") not in {"accepted", "publication_pending"}:
        return receipt
    outcome = receipt.get("outcome", {})
    result: dict[str, Any] = {"status": receipt["status"], "seed_id": seed_id}
    if isinstance(outcome, dict) and outcome.get("disposition") is not None:
        result["disposition"] = outcome["disposition"]
    if receipt["status"] == "publication_pending":
        result.update(code=receipt["code"], instruction=receipt["instruction"])
    return result
