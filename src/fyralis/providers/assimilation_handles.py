"""Short native assimilation references; canonical authority stays behind the wire."""

from __future__ import annotations

import re
from typing import Any

# These are reference-bearing fields, not prose. Collections retain this field for
# scalar members; dictionary rows are visited by their own field names.
_FIELDS = frozenset(
    {
        "handle",
        "token",
        "object",
        "objects",
        "owner",
        "goal",
        "goals",
        "history",
        "belief",
        "evidence",
        "evidence_id",
        "evidence_ids",
        "source_handle",
        "author_object_handle",
        "bound_object_handles",
        "object_handles",
        "object_id",
        "object_ids",
        "author_object_id",
        "candidate_object_id",
        "grounded_objects",
        "grounded_object_handles",
        "contextual_objects",
        "basis",
        "basis_evidence",
        "basis_evidence_handles",
        "supporting_evidence_handles",
        "adjacent_evidence",
        "company_state_fallback_handle",
        "target_objects",
        "targets",
        "remove",
        "order",
        "cursor",
        "next_cursor",
        "investigation_id",
        "reviewed_investigation_ids",
        "reuse_investigation_id",
        "entry_id",
        "entry_version_id",
        "state_entry_id",
        "affected_object_handles",
        "retained_state_entry_handles",
        "reference",
        "investigation",
        "covered_investigation",
        "available_investigations",
        "focus_objects",
        "issued_references",
        "rejected_reference",
    }
)
_LOCAL = re.compile(r"(?:S\d+(?:/[CNPE]\d+)?|[CN]\d+)$")


class AssimilationReferenceError(ValueError):
    def __init__(self, value: str, path: str) -> None:
        self.feedback = {
            "code": "unissued_reference",
            "path": path,
            "rejected_reference": value,
            "message": f"Reference {value!r} was not issued in this conversation.",
            "next_action": (
                "Copy the reference from the delivered context or tool result; do not invent one."
            ),
        }
        super().__init__(self.feedback["message"])


class AssimilationHandles:
    """One stable append-only map per model conversation, never persisted as identity."""

    def __init__(self) -> None:
        self._forward: dict[str, str] = {}
        self._reverse: dict[str, str] = {}

    def _reference(self, value: str, mode: str, path: str) -> str:
        if _LOCAL.fullmatch(value):
            return value
        if mode == "decode":
            if value not in self._reverse:
                raise AssimilationReferenceError(value, path)
            return self._reverse[value]
        if value not in self._forward and mode == "issue":
            label = f"R{len(self._forward) + 1}"
            self._forward[value] = label
            self._reverse[label] = value
        return self._forward.get(value, value)

    def _walk(self, value: Any, mode: str, field: str = "", path: str = "") -> Any:
        if isinstance(value, list):
            return [self._walk(v, mode, field, f"{path}/{i}") for i, v in enumerate(value)]
        if isinstance(value, dict):
            result = {}
            for key, item in value.items():
                # Some structured results key reference maps by a run handle.
                is_reference_key = key in (self._reverse if mode == "decode" else self._forward)
                if mode == "issue" and key.startswith(("h_", "olste_")):
                    is_reference_key = True
                mapped = self._reference(key, mode, path) if is_reference_key else key
                reference_field = "evidence_id" if field == "identity_evidence_ids" else key
                if key in {"replacement", "current"} and isinstance(value.get("path"), str):
                    reference_field = value["path"].rsplit("/", 1)[-1]
                result[mapped] = self._walk(item, mode, reference_field, f"{path}/{key}")
            return result
        if isinstance(value, str) and (field in _FIELDS or field.endswith(("_handle", "_handles"))):
            return self._reference(value, mode, path)
        return value

    def issue(self, payload: Any) -> Any:
        return self._walk(payload, "issue")

    def display(self, payload: Any) -> Any:
        """Diagnostics and rejected proposals cannot mint references."""
        return self._walk(payload, "display")

    def decode(self, payload: Any) -> Any:
        return self._walk(payload, "decode")

    def schema(self, value: Any) -> Any:
        if isinstance(value, list):
            return [self.schema(v) for v in value]
        if not isinstance(value, dict):
            return value
        return {
            key: [self._forward.get(v, v) if isinstance(v, str) else v for v in item]
            if key == "enum" and isinstance(item, list)
            else r"^R[1-9][0-9]*$"
            if key == "pattern" and isinstance(item, str) and item.startswith(("^h_", "^ih_"))
            else self.schema(item)
            for key, item in value.items()
        }


GUIDANCE = (
    "References such as R1 are stable within this conversation. Copy issued references exactly; "
    "never invent or expand them. S#/C# and S#/N# remain source-local identity selectors.\n"
)
