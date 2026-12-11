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
        "superseded_by",
        "goals",
        "history",
        "belief",
        "evidence",
        "evidence_id",
        "evidence_ids",
        "source_handle",
        "text_from_evidence",
        "current_answer_from_belief",
        "author_object_handle",
        "author_object",
        "bound_object_handles",
        "bound_objects",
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
        "select_investigation_id",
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
        "available_evidence",
        "available_objects",
        "focus_objects",
        "issued_references",
        "rejected_reference",
        "draft_digest",
        "repair_digest",
        "digest",
        "reviewed_draft",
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

    def __init__(self, *, goal_only: bool = False) -> None:
        self._goal_only = goal_only
        self._forward: dict[str, str] = {}
        self._reverse: dict[str, str] = {}

    def _reference(self, value: str, mode: str, path: str) -> str:
        if _LOCAL.fullmatch(value):
            return value
        if self._goal_only:
            # Existing canonical callback clients retain their contract. Native
            # R# choices still require exact membership before host validation.
            if mode == "decode" and not re.fullmatch(r"R[1-9][0-9]*", value):
                return value
            if mode != "decode" and not value.startswith("goal:"):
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
        if isinstance(value, (list, tuple)):
            return [self._walk(v, mode, field, f"{path}/{i}") for i, v in enumerate(value)]
        if isinstance(value, dict):
            result = {}
            for key, item in value.items():
                # Some structured results key reference maps by a run handle.
                is_reference_key = key in (self._reverse if mode == "decode" else self._forward)
                if mode == "issue" and key.startswith(("h_", "olste_")):
                    is_reference_key = True
                mapped = self._reference(key, mode, path) if is_reference_key else key
                # ReconciliationDelta's replace is a transport wrapper, not a new
                # semantic field. Its scalar/list members retain the parent kind.
                reference_field = (
                    "evidence_id"
                    if field == "identity_evidence_ids"
                    else field
                    if key == "replace"
                    else key
                )
                target = value.get("path")
                if key in {"replacement", "current", "value"}:
                    if isinstance(target, str):
                        reference_field = next(
                            (
                                part
                                for part in reversed(target.split("/"))
                                if part and not part.isdecimal()
                            ),
                            key,
                        )
                    elif isinstance(target, list):
                        reference_field = next(
                            (part for part in reversed(target) if isinstance(part, str)), key
                        )
                if key == "response_schema" and mode != "decode":
                    result[mapped] = self.schema(item)
                elif key == "questions" and mode == "decode":
                    result[mapped] = [self.search_question(q) for q in item]
                else:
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

    def search_question(self, question: str) -> str:
        """Resolve explicit selectors, never arbitrary prose or source text."""

        def resolve(match: re.Match[str]) -> str:
            kind, reference = match.groups()
            canonical = self._reference(reference, "decode", "/questions")
            return canonical if kind == "goal" else "evidence:" + canonical

        return re.sub(
            r"\b(goal|evidence):(R[1-9][0-9]*)\b",
            resolve,
            question,
        )

    def feedback(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Display host diagnostics without issuing choices from rejected input."""
        result: dict[str, Any] = self.display(payload)
        for field in ("reason", "message", "instruction", "instructions"):
            if isinstance(result.get(field), str):
                for canonical, reference in self._forward.items():
                    result[field] = result[field].replace(canonical, reference)
        return result

    def tool_result(
        self, payload: dict[str, Any], *, feedback_only: bool = False
    ) -> dict[str, Any]:
        """Project native draft feedback without issuing references from rejected proposals."""
        draft_status = payload.get("draft_status")
        payload = {key: value for key, value in payload.items() if key != "draft_status"}
        for packet in (payload, payload.get("canonical_feedback", {})):
            if isinstance(packet, dict) and "context_delta" in packet:
                self.issue(packet["context_delta"])
        for packet in (payload, payload.get("feedback", {}), payload.get("amendment", {})):
            if isinstance(packet, dict):
                for key in ("draft_digest", "repair_digest", "digest"):
                    if key in packet:
                        self.issue({key: packet[key]})
        rejected = (
            feedback_only
            or payload.get("error")
            or payload.get("code")
            or payload.get("status") == "rejected"
            or payload.get("settled") is False
        )
        result: dict[str, Any] = self.feedback(payload) if rejected else self.issue(payload)
        if isinstance(draft_status, dict):
            result["draft_status"] = self.feedback(draft_status)
        if payload.get("settled") is True:
            result["instructions"] = (
                "Mechanical validation passed; no publication yet. Finish with "
                "result:{done:true}, or amend the candidate using its issued edit_targets. "
                "The host retains unchanged siblings."
            )
        return result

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
    "never invent or expand them. S#/C# and S#/N# remain source-local identity selectors. "
    "The host owns draft digests: amend through issued edit_targets using updates, "
    "additions and explicit removals; unchanged siblings remain intact. "
    'After settled:true finish with {"result":{"done":true}}.\n'
)
