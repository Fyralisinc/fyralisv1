"""Ephemeral State proposal with mechanical validation and content-bound digests.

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


def source_review_approval(
    payload: dict[str, Any],
    request: BeliefReconciliationRequest,
) -> dict[str, str]:
    """Host review binds exact canonical meaning and the context actually reviewed."""
    canonical = question_review.normalize({"identity_batch": None, **payload}, request)
    return {"candidate": _digest(canonical), "context": _digest(request.model_dump(mode="json"))}


def source_review_feedback(
    review: dict[str, Any] | None,
    payload: dict[str, Any],
    request: BeliefReconciliationRequest,
) -> dict[str, Any] | None:
    """A model amendment or acknowledgment cannot approve an external source review."""
    if review is None:
        return None
    if not isinstance(review.get("feedback"), dict) or not review["feedback"]:
        raise ValueError("Saved source review requires actionable host feedback")
    if review.get("approved") == source_review_approval(payload, request):
        return None
    return {
        "code": "source_review_required",
        "path": "response",
        "error": "Known source-review findings remain unresolved. Correct the affected "
        "answers; trusted source review must approve this exact candidate and context.",
        "source_review": copy.deepcopy(review["feedback"]),
    }


_DRAFT_ROWS = frozenset(
    {
        "objects",
        "beliefs",
        "goal_updates",
        "open_investigations",
        "investigation_decisions",
        "source_reviews",
        "sources",
        "candidates",
        "proposals",
        "mentions",
        "remove",
    }
)


def _edit_content(value: Any) -> Any:
    """Row order is bookkeeping; preserve order in authored semantic/reference arrays."""
    if isinstance(value, dict):
        return {
            key: sorted((_edit_content(row) for row in item), key=lambda row: _digest(row))
            if key in _DRAFT_ROWS and isinstance(item, list)
            else _edit_content(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_edit_content(item) for item in value]
    return value


def draft_edit_targets(
    payload: dict[str, Any], scope: str
) -> tuple[list[dict[str, Any]], dict[str, tuple[tuple[str | int, ...], str]]]:
    """Issue content-bound choices; positions are private and recomputed for each edit."""
    catalog: list[dict[str, Any]] = []
    index: dict[str, tuple[tuple[str | int, ...], str]] = {}

    def register(
        value: Any,
        path: tuple[str | int, ...],
        anchor: str,
        kind: str,
        owner: str,
    ) -> None:
        token = "D" + _digest([scope, anchor, kind, _edit_content(value)])[:16]
        if token in index:
            # Identical malformed duplicate rows have no distinct semantic identity.
            # Still issue separate choices so either duplicate can be explicitly removed.
            token = "D" + _digest([scope, anchor, kind, _edit_content(value), path])[:16]
        index[token] = path, kind
        label = next(
            (
                str(value[key])
                for key in (
                    "stable_question",
                    "dimension",
                    "desired_state",
                    "question",
                    "name",
                    "key",
                )
                if isinstance(value, dict) and isinstance(value.get(key), str)
            ),
            str(
                path[-1]
                if path and isinstance(path[-1], str)
                else path[-2]
                if len(path) > 1
                else "proposal"
            ),
        )
        choice: dict[str, Any] = {"target": token, "kind": kind, "label": label}
        if owner:
            choice["owner"] = owner
        if isinstance(value, dict):
            for key in (
                "belief",
                "goal",
                "stable_question",
                "question",
                "dimension",
                "desired_state",
            ):
                if isinstance(value.get(key), str):
                    choice[key] = value[key]
            choice["fields"] = list(value)
        else:
            choice["entries"] = len(value)
        catalog.append(choice)

    def visit(value: Any, path: tuple[str | int, ...], anchor: str, owner: str = "") -> None:
        if isinstance(value, dict):
            owner = str(value.get("object", value.get("evidence", value.get("source", owner))))
            register(value, path, anchor, "fields", owner)
            for key, item in value.items():
                if isinstance(item, dict):
                    visit(item, (*path, key), anchor + "/" + key, owner)
                elif key in _DRAFT_ROWS and isinstance(item, list):
                    register(item, (*path, key), anchor + "/" + key, "collection", owner)
                    for position, row in enumerate(item):
                        if not isinstance(row, dict):
                            continue
                        identity = next(
                            (
                                str(row[k])
                                for k in (
                                    "object",
                                    "evidence",
                                    "source",
                                    "belief",
                                    "goal",
                                    "local_id",
                                    "key",
                                    "stable_question",
                                    "dimension",
                                    "investigation_id",
                                )
                                if isinstance(row.get(k), str)
                            ),
                            _digest(_edit_content(row)),
                        )
                        visit(
                            row, (*path, key, position), anchor + "/" + key + "/" + identity, owner
                        )

    visit(payload, (), "proposal")
    return catalog, index


def _merge_draft_fields(original: dict[str, Any], fields: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(original)
    for key, value in fields.items():
        old = original.get(key)
        if key in _DRAFT_ROWS and isinstance(old, list) and value != old:
            raise ValueError(
                "Select the collection to add entries, or explicitly remove issued entries"
            )
        if isinstance(old, dict) and isinstance(value, dict):
            result[key] = _merge_draft_fields(old, value)
        elif isinstance(old, dict) and value != old and any(k in _DRAFT_ROWS for k in old):
            raise ValueError("Select the nested draft entries instead of replacing their container")
        else:
            result[key] = copy.deepcopy(value)
    return result


def apply_draft_edits(payload: dict[str, Any], edits: dict[str, Any], scope: str) -> dict[str, Any]:
    """Apply issued updates/additions/removals without asking authors to retain siblings."""
    if set(edits) - {"updates", "additions", "removals"}:
        raise ValueError(
            "Use issued updates, additions and removals; paths and digests are host-owned"
        )
    _, choices = draft_edit_targets(payload, scope)
    operations: list[dict[str, Any]] = []
    touched: list[tuple[str | int, ...]] = []
    root_replacement: dict[str, Any] | None = None

    def select(token: Any, kind: str | None = None) -> tuple[str | int, ...]:
        if not isinstance(token, str) or token not in choices:
            raise ValueError("Unknown or stale draft selection; choose from current edit_targets")
        path, actual = choices[token]
        if kind is not None and kind != actual:
            raise ValueError(f"This operation requires an issued {kind} selection")
        return path

    def current(path: tuple[str | int, ...]) -> Any:
        value: Any = payload
        for part in path:
            value = value[part]
        return value

    def unique(path: tuple[str | int, ...]) -> None:
        if any(path[: len(old)] == old or old[: len(path)] == path for old in touched):
            raise ValueError("Draft selections overlap; combine changes to one entry")
        touched.append(path)

    updates, additions, removals = (
        edits.get(key, []) for key in ("updates", "additions", "removals")
    )
    if not all(isinstance(items, list) for items in (updates, additions, removals)):
        raise ValueError("Draft updates, additions and removals must be lists")
    for edit in updates:
        if not isinstance(edit, dict) or set(edit) - {"target", "fields", "remove_fields"}:
            raise ValueError("An update selects target and fields, with optional remove_fields")
        path = select(edit.get("target"), "fields")
        fields = edit.get("fields", {})
        remove_fields = edit.get("remove_fields", [])
        if (
            not isinstance(fields, dict)
            or not isinstance(remove_fields, list)
            or not all(isinstance(field, str) for field in remove_fields)
        ):
            raise ValueError(
                "Draft fields must be an object and remove_fields a list of field names"
            )
        original = current(path)
        identity_fields = {
            "objects": "object",
            "beliefs": "belief",
            "remove": "belief",
            "goal_updates": "goal",
            "source_reviews": "evidence",
            "sources": "source",
        }
        collection = path[-2] if len(path) > 1 and isinstance(path[-1], int) else ""
        identity = identity_fields.get(collection) if isinstance(collection, str) else None
        if (
            identity
            and identity in original
            and (
                identity in remove_fields
                or fields.get(identity, original[identity]) != original[identity]
            )
        ):
            raise ValueError(
                "An issued entry keeps its owner/identity; select another entry explicitly"
            )
        replacement = _merge_draft_fields(original, fields)
        for field in remove_fields:
            if field in fields or field not in replacement:
                raise ValueError("Remove an existing field once, separately from updated fields")
            if field in _DRAFT_ROWS or isinstance(replacement[field], dict):
                raise ValueError(
                    "Remove issued entries explicitly instead of removing their container"
                )
            del replacement[field]
        unique(path)
        if not path:
            root_replacement = replacement
        else:
            operations.append({"path": list(path), "value": replacement})
    for token in removals:
        path = select(token)
        if not path or not isinstance(path[-1], int):
            raise ValueError("Remove an issued draft row, not its required envelope or collection")
        unique(path)
        operations.append({"path": list(path), "remove": True})
    # Additions to one collection share a single host-resolved append; authors
    # supply new rows only and never reconstruct existing entries.
    grouped: dict[tuple[str | int, ...], list[Any]] = {}
    for edit in additions:
        if not isinstance(edit, dict) or set(edit) != {"target", "value"}:
            raise ValueError("An addition selects a collection target and a new row value")
        path = select(edit["target"], "collection")
        if not isinstance(edit["value"], dict):
            raise ValueError("A draft addition requires one new row")
        grouped.setdefault(path, []).append(copy.deepcopy(edit["value"]))
    for path in grouped:
        if any(path[: len(old)] == old for old in touched):
            raise ValueError("Cannot add inside an entry also changed or removed by this amendment")
    if root_replacement is not None:
        return root_replacement
    replacements = {tuple(edit["path"]): edit["value"] for edit in operations if "value" in edit}
    removed = {tuple(edit["path"]) for edit in operations if edit.get("remove")}
    missing = object()

    def apply(value: Any, path: tuple[str | int, ...]) -> Any:
        if path in removed:
            return missing
        value = replacements.get(path, value)
        if isinstance(value, dict):
            return {
                key: changed
                for key, item in value.items()
                if (changed := apply(item, (*path, key))) is not missing
            }
        if isinstance(value, list):
            return [
                changed
                for position, item in enumerate(value)
                if (changed := apply(item, (*path, position))) is not missing
            ] + grouped.get(path, [])
        return copy.deepcopy(value)

    return apply(payload, ())  # type: ignore[no-any-return]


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
            if type(parent) is dict and type(part) is str and part in parent:  # noqa: SIM114
                parent = parent[part]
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


def apply_replacements(
    payload: dict[str, Any], replacements: list[dict[str, Any]] | None
) -> dict[str, Any]:
    """Apply current path or preserved historical edits before any context or admission work."""
    edits = replacements or []
    if not isinstance(edits, list) or not all(isinstance(edit, dict) for edit in edits):
        raise ValueError("State replacements must be a list of edit objects")
    candidate_payload = copy.deepcopy(payload)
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
        touched_candidates: set[tuple[str, int]] = set()
        for edit in edits:
            evidence, index = edit["evidence"], edit["candidate_index"]
            if evidence not in rows or not isinstance(index, int) or isinstance(index, bool):
                raise ValueError("amendment requires an issued source and candidate index")
            key = (evidence, index)
            if key in touched_candidates:
                raise ValueError("one amendment per candidate position")
            touched_candidates.add(key)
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
    return candidate_payload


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
        # Acknowledgement identifies the proposed changes. Reading another original
        # is not an edit; current normalization and canonical publication still check it.
        self._digest = _digest(payload)
        return {
            "draft_digest": self._digest,
            "settled": True,
            "instructions": "Draft prechecks passed; no publication yet. Finalize with "
            "reviewed_draft, or amend the proposal. Reads preserve this digest. "
            "Publication still checks current authority and canonical admission.",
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
        candidate_payload = apply_replacements(self._payload, edits)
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
