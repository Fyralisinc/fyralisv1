"""Bounded edits to an uncommitted atomic joint proposal."""

from __future__ import annotations

import copy
from typing import Any


def _object(fields: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": fields,
        "required": list(fields),
    }


def _token(value: Any) -> str | None:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        token = value.get("token")
        if isinstance(token, str):
            return token
    return None


def _tokens(value: Any) -> set[str]:
    if not isinstance(value, (list, tuple)):
        return set()
    return {token for item in value if (token := _token(item)) is not None}


def _meaning(value: Any) -> str:
    return " ".join(value.casefold().split()) if isinstance(value, str) else ""


def affected_objects(feedback: dict[str, Any]) -> set[str]:
    """Include contextual participants as well as owners and grounded Objects."""
    affected: set[str] = set()
    for item in feedback.get("new_state", []):
        if (owner := _token(item.get("object"))) is not None:
            affected.add(owner)
        affected.update(_tokens(item.get("grounded_object_handles")))
        affected.update(_tokens(item.get("contextual_object_handles")))
    for item in feedback.get("new_goals", []):
        if (owner := _token(item.get("owner"))) is not None:
            affected.add(owner)
        affected.update(_tokens(item.get("grounded_objects")))
        affected.update(_tokens(item.get("contextual_objects")))
    return affected


def editable_rows(
    previous: dict[str, Any], feedback: dict[str, Any]
) -> dict[str, list[dict[str, int]]]:
    """Expose only the rows named by a precise host rejection."""
    code = feedback.get("code")
    if semantic := feedback.get("semantic_rows"):
        return {
            "identity_rows": [],
            "state_rows": [],
            **{
                key: list(semantic[key])
                for key in ("object_sections", "goal_rows", "opening_rows", "decision_rows")
            },
        }
    if code in {"identity_rejected", "identity_passage_required"}:
        identity = previous.get("identity_batch")
        sources = identity.get("sources", []) if isinstance(identity, dict) else []
        rows = []
        for issue in feedback.get("issues", []):
            path = issue.get("path")
            if (
                not isinstance(path, list)
                or len(path) != 7
                or path[:2] != ["identity_batch", "sources"]
                or path[3:5] != ["decisions", "proposals"]
                or path[6] != "mention"
            ):
                continue
            source_index, proposal_index = path[2], path[5]
            if (
                type(source_index) is int
                and type(proposal_index) is int
                and 0 <= source_index < len(sources)
                and sources[source_index].get("source") == issue.get("source")
                and 0 <= proposal_index < len(sources[source_index]["decisions"]["proposals"])
            ):
                row = {"source_index": source_index, "proposal_index": proposal_index}
                if row not in rows:
                    rows.append(row)
        return {"identity_rows": rows, "state_rows": [], "goal_rows": []}
    response = previous.get("response", {})
    related_objects = affected_objects(feedback) if code == "new_context_requires_review" else set()
    state_by_owner: dict[str, tuple[set[str], set[str]]] = {}
    for item in feedback.get("new_state", []):
        owner = _token(item.get("object"))
        if owner is None:
            continue
        handles, questions = state_by_owner.setdefault(owner, (set(), set()))
        if (handle := _token(item.get("belief"))) is not None:
            handles.add(handle)
        if question := _meaning(item.get("topic")):
            questions.add(question)
    state_rows = []
    for object_index, owner in enumerate(response.get("objects", [])):
        eligible = state_by_owner.get(owner.get("object"))
        for belief_index, row in enumerate(owner.get("beliefs", [])):
            # A newly revealed question can be the same in meaning without
            # matching the model's question text. Let the model compare saved
            # decisions on that owner; the host still freezes all other rows.
            owner_or_context = code == "new_context_requires_review" and (
                owner.get("object") in related_objects
                or bool(_tokens(row.get("contextual_objects")) & related_objects)
            )
            exact = eligible is not None and (
                row.get("belief") in eligible[0]
                or _meaning(row.get("stable_question")) in eligible[1]
            )
            if owner_or_context or exact:
                state_rows.append({"object_index": object_index, "belief_index": belief_index})

    goals = feedback.get("new_goals", [])
    goal_ids = {_token(item.get("handle")) for item in goals}
    goal_owners = {_token(item.get("owner")) for item in goals}
    goal_adds = {(_token(item.get("owner")), _meaning(item.get("desired_state"))) for item in goals}
    goal_rows = []
    for index, row in enumerate(response.get("goal_updates", [])):
        participants = {
            row.get("owner"),
            *_tokens(row.get("grounded_objects")),
            *_tokens(row.get("contextual_objects")),
        }
        if (
            (code == "new_context_requires_review" and bool(participants & related_objects))
            or (row.get("goal") is not None and row.get("goal") in goal_ids)
            or (
                row.get("operation") == "add"
                and (
                    (code == "new_context_requires_review" and row.get("owner") in goal_owners)
                    or (row.get("owner"), _meaning(row.get("desired_state"))) in goal_adds
                )
            )
        ):
            goal_rows.append({"index": index})
    return {"identity_rows": [], "state_rows": state_rows, "goal_rows": goal_rows}


def schema(
    joint_schema: dict[str, Any], previous: dict[str, Any], feedback: dict[str, Any]
) -> dict[str, Any]:
    """Use active mention and canonical State/Goal row types."""
    final = next(
        item
        for item in joint_schema["properties"]["response"]["anyOf"]
        if "objects" in item["properties"]
    )
    fields = final["properties"]
    belief_row = fields["objects"]["items"]["properties"]["beliefs"]["items"]
    goal_row = fields.get("goal_updates", {}).get("items")
    editable = editable_rows(previous, feedback)
    result = _object(
        {
            "full_repair_required": {"type": "boolean"},
            "identity_edits": {
                "type": "array",
                "items": _object(
                    {
                        "source_index": {"type": "integer", "minimum": 0},
                        "proposal_index": {"type": "integer", "minimum": 0},
                        "mention": joint_schema["$defs"]["IdentityWireMention"],
                    }
                ),
                "maxItems": len(editable["identity_rows"]),
            },
            "state_edits": {
                "type": "array",
                "items": _object(
                    {
                        "object_index": {"type": "integer", "minimum": 0},
                        "belief_index": {"type": "integer", "minimum": 0},
                        "replacement": belief_row,
                    }
                ),
                "maxItems": len(editable["state_rows"]),
            },
            "goal_edits": {
                "type": "array",
                "items": _object(
                    {
                        "index": {"type": "integer", "minimum": 0},
                        "replacement": goal_row if goal_row is not None else {"type": "null"},
                    }
                ),
                "maxItems": len(editable["goal_rows"]),
            },
        }
    )
    if feedback.get("semantic_rows"):
        result["properties"].update(
            {
                "object_edits": {
                    "type": "array",
                    "items": _object(
                        {
                            "index": {"type": "integer", "minimum": 0},
                            "replacement": fields["objects"]["items"],
                        }
                    ),
                    "maxItems": len(editable["object_sections"]),
                },
                "opening_edits": {
                    "type": "array",
                    "items": _object(
                        {
                            "index": {"type": "integer", "minimum": 0},
                            "replacement": fields["open_investigations"]["items"],
                        }
                    ),
                    "maxItems": len(editable["opening_rows"]),
                },
                "decision_edits": {
                    "type": "array",
                    "items": _object(
                        {
                            "index": {"type": "integer", "minimum": 0},
                            "replacement": fields["investigation_decisions"]["items"],
                        }
                    ),
                    "maxItems": len(editable["decision_rows"]),
                },
            }
        )
        result["required"] = list(result["properties"])
    if "$defs" in joint_schema:
        result["$defs"] = copy.deepcopy(joint_schema["$defs"])
    return result


def apply(
    previous: dict[str, Any],
    repair: dict[str, Any],
    *,
    feedback: dict[str, Any],
    readable_evidence: set[str],
) -> dict[str, Any] | None:
    """Patch only eligible rows, keeping every sibling decision."""
    semantic = bool(feedback.get("semantic_rows"))
    extra = {"object_edits", "opening_edits", "decision_edits"} if semantic else set()
    fields = {"full_repair_required", "identity_edits", "state_edits", "goal_edits"} | extra
    if set(repair) != fields:
        raise ValueError("joint repair has an invalid shape")
    identity_edits = repair["identity_edits"]
    state_edits = repair["state_edits"]
    goal_edits = repair["goal_edits"]
    object_edits = repair["object_edits"] if semantic else []
    opening_edits = repair["opening_edits"] if semantic else []
    decision_edits = repair["decision_edits"] if semantic else []
    if (
        not isinstance(repair["full_repair_required"], bool)
        or not isinstance(identity_edits, list)
        or not isinstance(state_edits, list)
        or not isinstance(goal_edits, list)
        or not isinstance(object_edits, list)
        or not isinstance(opening_edits, list)
        or not isinstance(decision_edits, list)
    ):
        raise ValueError("joint repair exceeds its edit contract")
    if repair["full_repair_required"]:
        if any(
            (
                identity_edits,
                state_edits,
                goal_edits,
                object_edits,
                opening_edits,
                decision_edits,
            )
        ):
            raise ValueError("full repair request cannot also contain edits")
        return None
    if semantic and not (object_edits or goal_edits or opening_edits or decision_edits):
        raise ValueError("canonical repair must change an affected row")
    editable = editable_rows(previous, feedback)
    identity_allowed = {
        (item["source_index"], item["proposal_index"]) for item in editable["identity_rows"]
    }
    state_allowed = {
        (item["object_index"], item["belief_index"]) for item in editable["state_rows"]
    }
    goal_allowed = {item["index"] for item in editable["goal_rows"]}
    object_allowed = {item["index"] for item in editable.get("object_sections", [])}
    opening_allowed = {item["index"] for item in editable.get("opening_rows", [])}
    decision_allowed = {item["index"] for item in editable.get("decision_rows", [])}
    updated = copy.deepcopy(previous)
    seen_identity: set[tuple[int, int]] = set()
    for edit in identity_edits:
        if not isinstance(edit, dict) or set(edit) != {"source_index", "proposal_index", "mention"}:
            raise ValueError("invalid identity mention edit")
        source_index, proposal_index = edit["source_index"], edit["proposal_index"]
        key = (source_index, proposal_index)
        mention = edit["mention"]
        if (
            type(source_index) is not int
            or type(proposal_index) is not int
            or key not in identity_allowed
            or key in seen_identity
            or not isinstance(mention, dict)
            or set(mention) != {"text", "passage", "quote", "occurrence"}
            or not isinstance(mention["text"], str)
            or not mention["text"].strip()
            or not isinstance(mention["passage"], str)
            or mention["quote"] is not None
            or (
                mention["occurrence"] is not None
                and (type(mention["occurrence"]) is not int or mention["occurrence"] < 1)
            )
        ):
            raise ValueError("unrelated or malformed identity mention edit")
        original = updated["identity_batch"]["sources"][source_index]["decisions"]["proposals"][
            proposal_index
        ]["mention"]
        # This path fixes a locator. Changing the subject, target or action needs
        # the explicit full repair path.
        if mention["text"] != original.get("text"):
            raise ValueError("identity locator repair changed the mention subject")
        updated["identity_batch"]["sources"][source_index]["decisions"]["proposals"][
            proposal_index
        ]["mention"] = mention
        seen_identity.add(key)
    response = updated.get("response")
    if not isinstance(response, dict):
        raise ValueError("saved proposal has no response")
    seen_state: set[tuple[int, int]] = set()
    for edit in state_edits:
        if not isinstance(edit, dict) or set(edit) != {
            "object_index",
            "belief_index",
            "replacement",
        }:
            raise ValueError("invalid State row edit")
        object_index, belief_index = edit["object_index"], edit["belief_index"]
        key = (object_index, belief_index)
        if (
            type(object_index) is not int
            or type(belief_index) is not int
            or key not in state_allowed
            or key in seen_state
        ):
            raise ValueError("unrelated or repeated State row edit")
        replacement = edit["replacement"]
        _check_basis(replacement, "basis_evidence_handles", readable_evidence)
        previous_belief = response["objects"][object_index]["beliefs"][belief_index]
        previous_handle = previous_belief.get("belief")
        if previous_handle is not None:
            if replacement.get("belief") != previous_handle:
                raise ValueError("State repair changed the target belief")
        elif replacement.get("belief") is not None:
            owner = response["objects"][object_index].get("object")
            revealed = {
                _token(item.get("belief"))
                for item in feedback.get("new_state", [])
                if _token(item.get("object")) == owner
            }
            if replacement.get("belief") not in revealed:
                raise ValueError("State ADD may only become a revealed belief revision")
        response["objects"][object_index]["beliefs"][belief_index] = replacement
        seen_state.add(key)
    seen_goals: set[int] = set()
    for edit in goal_edits:
        if not isinstance(edit, dict) or set(edit) != {"index", "replacement"}:
            raise ValueError("invalid Goal row edit")
        index = edit["index"]
        if type(index) is not int or index not in goal_allowed or index in seen_goals:
            raise ValueError("unrelated or repeated Goal row edit")
        replacement = edit["replacement"]
        _check_basis(replacement, "basis_evidence", readable_evidence)
        previous_goal = response["goal_updates"][index]
        permitted_goal_ids = {
            _token(item.get("handle"))
            for item in feedback.get("new_goals", [])
            if _token(item.get("owner")) == previous_goal.get("owner")
        }
        if semantic or feedback.get("code") == "canonical_admission_rejected":
            if replacement.get("operation") != previous_goal.get("operation") or replacement.get(
                "goal"
            ) != previous_goal.get("goal"):
                raise ValueError("Goal repair changed the target pursuit")
        elif previous_goal.get("operation") == "add" and permitted_goal_ids:
            keeps_add = (
                replacement.get("operation") == "add"
                and replacement.get("goal") is None
                and replacement.get("owner") == previous_goal.get("owner")
            )
            revises_revealed = (
                replacement.get("operation") == "revise"
                and replacement.get("goal") in permitted_goal_ids
            )
            if not (keeps_add or revises_revealed):
                raise ValueError("Goal ADD must stay on its owner or revise a revealed Goal")
        elif replacement.get("goal") != previous_goal.get("goal") or replacement.get(
            "operation"
        ) != previous_goal.get("operation"):
            raise ValueError("Goal repair changed the target pursuit")
        response["goal_updates"][index] = replacement
        seen_goals.add(index)
    for edits, allowed, field_name in (
        (object_edits, object_allowed, "objects"),
        (opening_edits, opening_allowed, "open_investigations"),
        (decision_edits, decision_allowed, "investigation_decisions"),
    ):
        seen: set[int] = set()
        for edit in edits:
            if not isinstance(edit, dict) or set(edit) != {"index", "replacement"}:
                raise ValueError("invalid localized semantic edit")
            index, replacement = edit["index"], edit["replacement"]
            if type(index) is not int or index not in allowed or index in seen:
                raise ValueError("unrelated or repeated semantic edit")
            old = response[field_name][index]
            if not isinstance(replacement, dict):
                raise ValueError("semantic edit requires a complete replacement row")
            if field_name == "objects":
                if replacement.get("object") != old.get("object"):
                    raise ValueError("State repair changed its Object")
                if set(replacement) != set(old):
                    raise ValueError("State repair changed its section shape")
                changed_rows = 0
                for field in ("beliefs", "remove", "keep"):
                    before = old.get(field, [])
                    after = replacement.get(field, [])
                    if not isinstance(before, list) or not isinstance(after, list):
                        raise ValueError("State repair has invalid rows")
                    if len(before) != len(after):
                        raise ValueError("State repair changed sibling rows")
                    changed_rows += sum(a != b for a, b in zip(before, after, strict=True))
                if changed_rows != 1:
                    raise ValueError("State repair must change exactly one row")
                for row in (*replacement.get("beliefs", []), *replacement.get("remove", [])):
                    _check_basis(row, "basis_evidence_handles", readable_evidence)
            elif field_name == "open_investigations":
                if any(
                    replacement.get(field) != old.get(field)
                    for field in (
                        "question",
                        "resolution_need",
                        "focus_objects",
                        "seed_evidence_handles",
                    )
                ):
                    raise ValueError("Investigation repair changed the underlying question")
                _check_basis(replacement, "seed_evidence_handles", readable_evidence)
            else:
                if replacement.get("investigation") != old.get("investigation"):
                    raise ValueError("Investigation decision changed its target")
                evidence = replacement.get("evidence_handles")
                if not isinstance(evidence, list) or any(
                    not isinstance(handle, str) or handle not in readable_evidence
                    for handle in evidence
                ):
                    raise ValueError("Investigation decision cites unread Evidence")
            response[field_name][index] = replacement
            seen.add(index)
    return updated


def _check_basis(row: Any, key: str, readable: set[str]) -> None:
    if not isinstance(row, dict):
        raise ValueError("context repair requires a complete replacement row")
    basis = row.get(key)
    if (
        not isinstance(basis, list)
        or not basis
        or any(not isinstance(handle, str) or handle not in readable for handle in basis)
    ):
        raise ValueError("context repair cites Evidence not delivered in full")


def _target_schema(joint_schema: dict[str, Any], kind: str) -> dict[str, Any]:
    final = next(
        item
        for item in joint_schema["properties"]["response"]["anyOf"]
        if "objects" in item["properties"]
    )["properties"]
    objects = final["objects"]["items"]
    rows = {
        "identity_mention": joint_schema["$defs"]["IdentityWireMention"],
        "identity_proposal": joint_schema["$defs"]["IdentityWireProposal"],
        "object_owner": objects["properties"]["object"],
        "object_row": objects,
        "state_belief": objects["properties"]["beliefs"]["items"],
        "state_remove": objects["properties"]["remove"]["items"],
        "opening_row": final["open_investigations"]["items"],
        "investigation_decision_row": final["investigation_decisions"]["items"],
        "unissued_investigation_decision": {
            "anyOf": [final["investigation_decisions"]["items"], {"type": "null"}]
        },
    }
    if "goal_updates" in final:
        rows["goal_row"] = final["goal_updates"]["items"]
    if "investigation_assessment" in final:
        rows["investigation_assessment"] = final["investigation_assessment"]
    if kind not in rows:
        raise ValueError("joint repair target has no active row schema")
    return copy.deepcopy(rows[kind])


def target_schema(joint_schema: dict[str, Any], feedback: dict[str, Any]) -> dict[str, Any]:
    """One replacement shape per exact host-selected path."""
    targets = feedback.get("targets", [])
    if not targets:
        raise ValueError("path repair requires an exact target")
    options = [
        _object(
            {
                "path": {"type": "string", "const": target["path"]},
                "replacement": _target_schema(joint_schema, target["kind"]),
            }
        )
        for target in targets
    ]
    result = _object(
        {
            "full_repair_required": {"type": "boolean"},
            "edits": {
                "type": "array",
                "items": {"anyOf": options},
                "maxItems": len(options),
            },
        }
    )
    result["$defs"] = copy.deepcopy(joint_schema.get("$defs", {}))
    return result


def target_value(previous: dict[str, Any], path: str) -> Any:
    """Resolve an existing path without permitting insertion or deletion."""
    if not path.startswith("/"):
        raise ValueError("joint repair path must be absolute")
    value: Any = previous
    for part in path[1:].split("/"):
        if isinstance(value, list):
            if not part.isdecimal() or int(part) >= len(value):
                raise ValueError("joint repair path is not an existing row")
            value = value[int(part)]
        elif isinstance(value, dict) and part in value:
            value = value[part]
        else:
            raise ValueError("joint repair path is not an existing field")
    return value


def _replace_target(previous: dict[str, Any], path: str, replacement: Any) -> None:
    parent_path, _, key = path.rpartition("/")
    parent = target_value(previous, parent_path)
    if isinstance(parent, list):
        parent[int(key)] = replacement
    else:
        parent[key] = replacement


def apply_targets(
    previous: dict[str, Any],
    repair: dict[str, Any],
    *,
    feedback: dict[str, Any],
    readable_evidence: set[str],
) -> dict[str, Any] | None:
    """Apply only host-selected existing paths, then let full admission revalidate."""
    if set(repair) != {"full_repair_required", "edits"}:
        raise ValueError("path repair has an invalid shape")
    edits = repair["edits"]
    if not isinstance(repair["full_repair_required"], bool) or not isinstance(edits, list):
        raise ValueError("path repair has an invalid edit contract")
    allowed = {item["path"]: item["kind"] for item in feedback.get("targets", [])}
    if not allowed or len(edits) > len(allowed):
        raise ValueError("path repair exceeds its selected targets")
    if repair["full_repair_required"]:
        if edits:
            raise ValueError("full repair request cannot also contain edits")
        return None
    updated = copy.deepcopy(previous)
    seen: set[str] = set()
    deleted_decisions: list[int] = []
    for edit in edits:
        if not isinstance(edit, dict) or set(edit) != {"path", "replacement"}:
            raise ValueError("path repair has an invalid edit")
        path = edit["path"]
        if not isinstance(path, str) or path not in allowed or path in seen:
            raise ValueError("unrelated or repeated joint repair path")
        kind = allowed[path]
        original = target_value(previous, path)
        replacement = edit["replacement"]
        if kind == "identity_mention":
            may_correct_absent_surface = any(
                target["path"] == path and target.get("source_surface_absent") is True
                for target in feedback.get("targets", [])
            )
            if not isinstance(replacement, dict) or (
                replacement.get("text") != original.get("text")
                and not may_correct_absent_surface
            ):
                raise ValueError("identity locator repair changed the mention subject")
        elif kind == "identity_proposal":
            old_mention = original.get("mention") if isinstance(original, dict) else None
            new_mention = replacement.get("mention") if isinstance(replacement, dict) else None
            if (
                isinstance(old_mention, dict)
                and isinstance(old_mention.get("text"), str)
                and (
                    not isinstance(new_mention, dict)
                    or new_mention.get("text") != old_mention["text"]
                )
            ):
                raise ValueError("identity proposal repair changed the mention subject")
        elif kind in {"state_belief", "state_remove"}:
            _check_basis(replacement, "basis_evidence_handles", readable_evidence)
        elif kind == "goal_row":
            _check_basis(replacement, "basis_evidence", readable_evidence)
            if isinstance(original, dict) and any(
                replacement.get(key) != original.get(key)
                for key in ("operation", "goal", "desired_state")
            ):
                raise ValueError("Goal row repair changed the pursuit")
        elif kind == "opening_row":
            _check_basis(replacement, "seed_evidence_handles", readable_evidence)
            if isinstance(original, dict) and any(
                replacement.get(key) != original.get(key) for key in ("question", "resolution_need")
            ):
                raise ValueError("Investigation repair changed the question")
        elif kind == "object_row":
            if not isinstance(replacement, dict):
                raise ValueError("Object repair requires a complete replacement row")
            if not isinstance(replacement.get("beliefs"), list) or not isinstance(
                replacement.get("remove"), list
            ):
                raise ValueError("Object repair requires complete belief and removal rows")
            if (
                isinstance(original, dict)
                and isinstance(original.get("beliefs"), list)
                and isinstance(original.get("remove"), list)
            ) and (
                replacement.get("object") != original.get("object")
                or len(replacement["beliefs"]) != len(original.get("beliefs", []))
                or len(replacement["remove"]) != len(original.get("remove", []))
                or sum(
                    before != after
                    for key in ("beliefs", "remove")
                    for before, after in zip(original[key], replacement[key], strict=True)
                )
                > 1
            ):
                raise ValueError("Object repair changed ownership or sibling State decisions")
            for row in (*replacement.get("beliefs", []), *replacement.get("remove", [])):
                _check_basis(row, "basis_evidence_handles", readable_evidence)
        elif kind == "investigation_decision_row":
            basis = replacement.get("evidence_handles") if isinstance(replacement, dict) else None
            if not isinstance(basis, list) or any(
                not isinstance(handle, str) or handle not in readable_evidence for handle in basis
            ):
                raise ValueError("Investigation repair cites Evidence not delivered in full")
            if isinstance(original, dict) and any(
                replacement.get(key) != original.get(key)
                for key in ("investigation", "disposition")
            ):
                raise ValueError("Investigation repair changed the target decision")
        elif kind == "unissued_investigation_decision":
            if replacement is None:
                deleted_decisions.append(int(path.rsplit("/", 1)[1]))
                seen.add(path)
                continue
            basis = replacement.get("evidence_handles") if isinstance(replacement, dict) else None
            if not isinstance(basis, list) or any(
                not isinstance(handle, str) or handle not in readable_evidence for handle in basis
            ):
                raise ValueError("Investigation repair cites Evidence not delivered in full")
        _replace_target(updated, path, replacement)
        seen.add(path)
    for index in sorted(deleted_decisions, reverse=True):
        del updated["response"]["investigation_decisions"][index]
    return updated
