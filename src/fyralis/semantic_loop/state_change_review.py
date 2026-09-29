"""Ephemeral State proposal with mechanical validation and context-bound digests.

Semantic comparison belongs to the model using issued context. Staging never generates
pairwise comparisons, semantic judgments or acknowledgment obligations.
"""

from __future__ import annotations

import copy
import hashlib
import json
from typing import Any

from fyralis.semantic_loop import question_review
from fyralis.semantic_loop.belief_reconciliation import BeliefReconciliationRequest


def _digest(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def apply_path_replacements(payload: dict[str, Any], edits: list[dict[str, Any]]) -> dict[str, Any]:
    """Edit paths against the original proposal; canonical staging validates the result."""
    candidate = copy.deepcopy(payload)
    touched: set[tuple[str | int, ...]] = set()
    for edit in edits:
        path = edit.get("path")
        if (
            not isinstance(path, list)
            or not 1 <= len(path) <= 8
            or type(path[0]) is not str
            or path[0] not in {"response", "source_reviews", "identity_batch"}
            or any(type(part) not in {str, int} or part == "" for part in path)
            or any(type(part) is int and part < 0 for part in path)
            or ("value" in edit) == (edit.get("remove") is True)
            or set(edit) - {"path", "value", "remove"}
        ):
            raise ValueError("path amendment requires a bounded path and value or remove:true")
        key = tuple(path)
        if any(key[: len(old)] == old or old[: len(key)] == key for old in touched):
            raise ValueError("amendment paths overlap in the pending proposal")
        touched.add(key)
    # Descending list indices keep every path anchored to the original proposal
    # even when the model removes an earlier row and edits a later one together.
    ordered = sorted(
        edits,
        key=lambda edit: tuple(
            (0, part) if type(part) is str else (1, -part) for part in edit["path"]
        ),
    )
    for edit in ordered:
        path = edit["path"]
        parent: Any = candidate
        for part in path[:-1]:
            if type(parent) is dict and type(part) is str and part in parent:
                parent = parent.get(part)
            elif type(parent) is list and type(part) is int and part < len(parent):
                parent = parent[part]
            else:
                raise ValueError("amendment path is outside the pending proposal")
        last = path[-1]
        remove = edit.get("remove") is True
        if type(parent) is dict and type(last) is str:
            if remove:
                if last not in parent:
                    raise ValueError("cannot remove an absent proposal field")
                del parent[last]
            else:
                parent[last] = copy.deepcopy(edit["value"])
        elif type(parent) is list and type(last) is int:
            if last > len(parent) or (remove and last == len(parent)):
                raise ValueError("amendment index is outside the pending proposal")
            if remove:
                del parent[last]
            elif last == len(parent):
                parent.append(copy.deepcopy(edit["value"]))
            else:
                parent[last] = copy.deepcopy(edit["value"])
        else:
            raise ValueError("amendment path has the wrong field or index type")
    return candidate


class StateChangeReview:
    """One unpublished proposal; existing public name retained for staging callers."""

    def __init__(self) -> None:
        self._payload: dict[str, Any] | None = None
        self._request: BeliefReconciliationRequest | None = None
        self._digest = ""
        self._last_amend: tuple[str, str, dict[str, Any]] | None = None

    @property
    def has_draft(self) -> bool:
        return self._payload is not None

    @property
    def draft_digest(self) -> str:
        if self._payload is None:
            raise ValueError("no State draft is staged")
        return self._digest

    def proposal(self) -> dict[str, Any]:
        if self._payload is None:
            raise ValueError("no State draft is staged")
        return copy.deepcopy(self._payload)

    def stage(
        self, payload: dict[str, Any], request: BeliefReconciliationRequest
    ) -> dict[str, Any]:
        # Validate before replacing the prior proposal. No semantic meaning is adjudicated here.
        question_review.normalize(payload, request)
        self._payload = copy.deepcopy(payload)
        self._request = request
        self._digest = _digest({"payload": payload, "context": request.model_dump(mode="json")})
        return {
            "draft_digest": self._digest,
            "settled": True,
            "instructions": "Mechanical validation passed; no publication yet. Finalize with "
            "reviewed_draft, or submit a corrected proposal. This is not semantic approval.",
        }

    def amend(
        self, digest: str, replacements: list[dict[str, Any]] | None = None
    ) -> dict[str, Any]:
        edits = replacements or []
        signature = _digest(edits)
        if (
            self._last_amend
            and self._last_amend[:2] == (digest, signature)
            and self._digest == self._last_amend[2]["draft_digest"]
        ):
            return copy.deepcopy(self._last_amend[2])
        self._check_digest(digest)
        assert self._payload is not None and self._request is not None
        candidate_payload = copy.deepcopy(self._payload)
        if edits and any("path" in edit for edit in edits):
            if not all("path" in edit for edit in edits):
                raise ValueError("do not mix path and belief amendments")
            candidate_payload = apply_path_replacements(candidate_payload, edits)
        elif "source_reviews" not in candidate_payload:
            objects = {row["object"]: row for row in candidate_payload["response"]["objects"]}
            touched: set[tuple[str, int]] = set()
            for edit in edits:
                owner, index = edit.get("object"), edit.get("belief_index")
                if (
                    not isinstance(owner, str)
                    or owner not in objects
                    or type(index) is not int
                    or "belief" not in edit
                ):
                    raise ValueError(
                        "direct amendment requires an issued Object, belief_index and belief"
                    )
                key = (owner, index)
                if key in touched:
                    raise ValueError("one amendment per belief position")
                touched.add(key)
                beliefs = objects[owner]["beliefs"]
                if index < 0 or index > len(beliefs):
                    raise ValueError("belief index is outside the current draft")
                replacement = copy.deepcopy(edit.get("belief"))
                if replacement is None:
                    if index == len(beliefs):
                        raise ValueError("cannot remove an absent belief")
                    beliefs[index] = None
                elif index == len(beliefs):
                    beliefs.append(replacement)
                else:
                    beliefs[index] = replacement
            for row in objects.values():
                row["beliefs"] = [belief for belief in row["beliefs"] if belief is not None]
        else:
            rows = {r["evidence"]: r for r in candidate_payload["source_reviews"]}
            touched = set()
            for edit in edits:
                evidence, index = edit["evidence"], edit["candidate_index"]
                if evidence not in rows or not isinstance(index, int) or isinstance(index, bool):
                    raise ValueError("amendment requires an issued source and candidate index")
                key = (evidence, index)
                if key in touched:
                    raise ValueError("one amendment per candidate position")
                touched.add(key)
                candidates = rows[evidence]["candidates"]
                if index < 0 or index > len(candidates):
                    raise ValueError("candidate index is outside the current draft")
                replacement = copy.deepcopy(edit["candidate"])
                if replacement is None:
                    # A tombstone during this operation keeps all original indexes stable.
                    if index == len(candidates):
                        raise ValueError("cannot remove an absent candidate")
                    candidates[index] = None
                elif index == len(candidates):
                    candidates.append(replacement)
                else:
                    candidates[index] = replacement
            for row in rows.values():
                row["candidates"] = [
                    candidate for candidate in row["candidates"] if candidate is not None
                ]
                row["no_additional_changes_reason"] = (
                    None
                    if row["candidates"]
                    else row.get("no_additional_changes_reason")
                    or "Staged changes withdrawn by amendment."
                )
        result = self.stage(candidate_payload, self._request)
        self._last_amend = digest, signature, copy.deepcopy(result)
        return result

    def refresh(self, request: BeliefReconciliationRequest) -> dict[str, Any]:
        if self._payload is None:
            raise ValueError("no State draft is staged")
        return self.stage(self._payload, request)

    def finish(self, digest: str) -> dict[str, Any]:
        self._check_digest(digest)
        return self.proposal()

    def _check_digest(self, digest: str) -> None:
        if self._payload is None or digest != self._digest:
            raise ValueError("stale or unknown State draft digest")
