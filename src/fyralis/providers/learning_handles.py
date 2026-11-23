"""Conversation-local Learning references; trusted contracts always retain canonical IDs."""

import json
from typing import Any

from fyralis.semantic_loop import learning_model_payload


def _kind(field: str) -> str | None:
    if field in {"seed_id", "seed_ids"}:
        return "Q"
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

    def _walk(self, value: Any, mode: str, bound_seed_ids: frozenset[str] = frozenset()) -> Any:
        if isinstance(value, (list, tuple)):
            return [self._walk(item, mode, bound_seed_ids) for item in value]
        if not isinstance(value, dict):
            return value
        result: dict[str, Any] = {}
        for key, item in value.items():
            if key == "capability_references" and isinstance(item, (list, tuple)):
                references = []
                for reference in item:
                    if mode == "decode":
                        if not isinstance(reference, str):
                            raise ValueError("Select an issued C reference handle")
                        references.append(json.loads(self._reference(reference, "C", mode)))
                    else:
                        if (
                            isinstance(reference, str)
                            and self._reverse.get(reference, (None,))[0] == "C"
                        ):
                            references.append(reference)
                            continue
                        serialized = json.dumps(reference, sort_keys=True)
                        handle = self._forward.get(("C", serialized))
                        if handle is None:
                            raise ValueError("Capability reuse requires an already-issued C handle")
                        references.append(handle)
                result[key] = references
                continue
            if key in {"target", "capability"}:
                if isinstance(item, dict) and set(item) == {"capability_id", "version"}:
                    result[key] = (
                        self._reference(json.dumps(item, sort_keys=True), "C", mode)
                        if mode != "decode"
                        else item
                    )
                    continue
                if isinstance(item, str) and item.startswith("C") and mode == "decode":
                    result[key] = json.loads(self._reference(item, "C", mode))
                    continue
            if (
                key == "component"
                and mode == "display"
                and isinstance(item, dict)
                and set(item) == {"capability_id", "version"}
            ):
                result[key] = (
                    item["capability_id"]
                    if isinstance(item["capability_id"], str)
                    and item["capability_id"].startswith("new:")
                    and item["version"] == 1
                    else self._reference(json.dumps(item, sort_keys=True), "C", mode)
                )
                continue
            if key == "component" and isinstance(item, str) and mode == "decode":
                result[key] = (
                    {"capability_id": item, "version": 1}
                    if item.startswith("new:")
                    else json.loads(self._reference(item, "C", mode))
                )
                continue
            if (
                key in {"capabilities", "references"}
                and isinstance(item, list)
                and item
                and all(isinstance(ref, str) and ref.startswith("C") for ref in item)
                and mode == "decode"
            ):
                result[key] = [json.loads(self._reference(ref, "C", mode)) for ref in item]
                continue
            kind = _kind(key)
            if kind:
                if kind == "Q" and mode == "decode" and bound_seed_ids:

                    def bound_scope(reference: Any) -> Any:
                        if isinstance(reference, str) and reference in bound_seed_ids:
                            return reference
                        return self._reference(reference, "Q", mode)

                    result[key] = (
                        [bound_scope(reference) for reference in item]
                        if isinstance(item, (list, tuple))
                        else bound_scope(item)
                    )
                else:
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
                result[key] = self._walk(item, mode, bound_seed_ids)
        return result

    def issue(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Encode trusted issued material, registering newly visible canonical references."""
        value = learning_model_payload(payload)
        choices = {}

        def records(node: Any, *, in_record: bool = False) -> None:
            if isinstance(node, dict):
                record = node.get("record")
                record_is_capability = (
                    isinstance(record, dict)
                    and isinstance(record.get("capability_id"), str)
                    and type(record.get("version")) is int
                )
                if record_is_capability:
                    assert isinstance(record, dict)
                    ref = {key: record[key] for key in ("capability_id", "version")}
                    choices[self._reference(json.dumps(ref, sort_keys=True), "C", "issue")] = ref
                component = node.get("component")
                if (
                    in_record
                    and isinstance(component, dict)
                    and set(component) == {"capability_id", "version"}
                    and isinstance(component["capability_id"], str)
                    and not component["capability_id"].startswith("new:")
                    and type(component["version"]) is int
                    and component["version"] >= 1
                ):
                    choices[
                        self._reference(json.dumps(component, sort_keys=True), "C", "issue")
                    ] = component
                for key, child in node.items():
                    records(
                        child, in_record=in_record or (key == "record" and record_is_capability)
                    )
            elif isinstance(node, list):
                for child in node:
                    records(child, in_record=in_record)

        records(value)
        result = self._walk(value, "issue")
        if choices:
            result["capability_choices"] = choices
        return result  # type: ignore[no-any-return]

    def display(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Encode diagnostics without issuing a reference from a rejected model proposal."""
        return self._walk(payload, "display")  # type: ignore[no-any-return]

    def decode(
        self, payload: dict[str, Any], *, bound_seed_ids: tuple[str, ...] = ()
    ) -> dict[str, Any]:
        """Decode issued choices; exact host-bound question scopes can pass internal dispatch."""
        return self._walk(payload, "decode", frozenset(bound_seed_ids))  # type: ignore[no-any-return]

    def capability_choice(self, capability_id: str, version: int) -> str:
        """Project an already-issued exact version into a current legal-choice schema."""
        key = json.dumps({"capability_id": capability_id, "version": version}, sort_keys=True)
        choice = self._forward.get(("C", key))
        if choice is None:
            raise ValueError("Capability choices require an already-issued exact C reference")
        return choice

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
