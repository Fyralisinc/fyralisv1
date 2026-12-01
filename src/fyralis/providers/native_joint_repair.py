"""Bounded edits to an uncommitted atomic joint proposal."""

from __future__ import annotations

import copy
from functools import lru_cache
from typing import Any

from fyralis.providers.native_joint_wire import expand
from fyralis.semantic_loop import apply_path_replacements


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
    if code == "identity_rejected":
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
    if code == "canonical_admission_rejected":
        goals = previous.get("response", {}).get("goal_updates", [])
        rows = [
            {"index": item["index"]}
            for item in feedback.get("goal_rows", [])
            if type(item.get("index")) is int and 0 <= item["index"] < len(goals)
        ]
        return {"identity_rows": [], "state_rows": [], "goal_rows": rows}
    response = previous.get("response", {})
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
        if eligible is None:
            continue
        handles, questions = eligible
        for belief_index, row in enumerate(owner.get("beliefs", [])):
            if row.get("belief") in handles or _meaning(row.get("stable_question")) in questions:
                state_rows.append({"object_index": object_index, "belief_index": belief_index})

    goals = feedback.get("new_goals", [])
    goal_ids = {_token(item.get("handle")) for item in goals}
    goal_adds = {(_token(item.get("owner")), _meaning(item.get("desired_state"))) for item in goals}
    goal_rows = []
    for index, row in enumerate(response.get("goal_updates", [])):
        if (row.get("goal") is not None and row.get("goal") in goal_ids) or (
            row.get("operation") == "add"
            and (row.get("owner"), _meaning(row.get("desired_state"))) in goal_adds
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
                "maxItems": min(8, len(editable["identity_rows"])),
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
                "maxItems": min(8, len(editable["state_rows"])),
            },
            "goal_edits": {
                "type": "array",
                "items": _object(
                    {
                        "index": {"type": "integer", "minimum": 0},
                        "replacement": goal_row if goal_row is not None else {"type": "null"},
                    }
                ),
                "maxItems": min(8, len(editable["goal_rows"])),
            },
        }
    )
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
    if set(repair) != {"full_repair_required", "identity_edits", "state_edits", "goal_edits"}:
        raise ValueError("joint repair has an invalid shape")
    identity_edits = repair["identity_edits"]
    state_edits = repair["state_edits"]
    goal_edits = repair["goal_edits"]
    if (
        not isinstance(repair["full_repair_required"], bool)
        or not isinstance(identity_edits, list)
        or not isinstance(state_edits, list)
        or not isinstance(goal_edits, list)
        or len(identity_edits) > 8
        or len(state_edits) > 8
        or len(goal_edits) > 8
    ):
        raise ValueError("joint repair exceeds its edit contract")
    if repair["full_repair_required"]:
        if identity_edits or state_edits or goal_edits:
            raise ValueError("full repair request cannot also contain edits")
        return None
    editable = editable_rows(previous, feedback)
    identity_allowed = {
        (item["source_index"], item["proposal_index"]) for item in editable["identity_rows"]
    }
    state_allowed = {
        (item["object_index"], item["belief_index"]) for item in editable["state_rows"]
    }
    goal_allowed = {item["index"] for item in editable["goal_rows"]}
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
            or set(mention)
            not in (
                {"text", "passage", "quote", "occurrence"},
                {"text", "passage", "quote", "occurrence", "choice"},
                {"text", "passage", "quote", "choice"},
            )
            or not isinstance(mention["text"], str)
            or not mention["text"].strip()
            or not isinstance(mention["passage"], str)
            or mention["quote"] is not None
            or (
                mention.get("occurrence") is not None
                and (type(mention["occurrence"]) is not int or mention["occurrence"] < 1)
            )
            or (
                mention.get("choice") is not None
                and (
                    not isinstance(mention["choice"], str)
                    or not mention["choice"]
                    or mention.get("occurrence") is not None
                )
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
                and _meaning(item.get("topic")) == _meaning(previous_belief.get("stable_question"))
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
            and _meaning(item.get("desired_state")) == _meaning(previous_goal.get("desired_state"))
        }
        if feedback.get("code") == "canonical_admission_rejected":
            if replacement.get("operation") != previous_goal.get("operation") or replacement.get(
                "goal"
            ) != previous_goal.get("goal"):
                raise ValueError("Goal repair changed the target pursuit")
        elif previous_goal.get("operation") == "add":
            if (
                replacement.get("operation") != "revise"
                or replacement.get("goal") not in permitted_goal_ids
            ):
                raise ValueError("Goal ADD may only become a revealed Goal revision")
        elif replacement.get("goal") != previous_goal.get("goal") or replacement.get(
            "operation"
        ) != previous_goal.get("operation"):
            raise ValueError("Goal repair changed the target pursuit")
        response["goal_updates"][index] = replacement
        seen_goals.add(index)
    return updated


def _check_basis(row: Any, key: str, readable: set[str]) -> None:
    if not isinstance(row, dict):
        raise ValueError("context repair requires a complete replacement row")
    basis = row.get(key)
    if (
        not isinstance(basis, list)
        or not basis
        or any(not isinstance(handle, str) for handle in basis)
    ):
        raise ValueError("context repair cites Evidence not delivered in full")
    missing = sorted(set(basis) - readable)
    if missing:
        raise ValueError(
            "context repair cites Evidence not delivered in full: "
            + ", ".join(missing)
            + ". Read these sources with read_evidence, then resubmit the correction."
        )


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
    }
    if "goal_updates" in final:
        rows["goal_row"] = final["goal_updates"]["items"]
        rows["goal_append"] = final["goal_updates"]["items"]  # Saved v9 feedback only.
        rows["goal_appends"] = {
            "type": "array",
            "items": final["goal_updates"]["items"],
            "minItems": 1,
            "maxItems": 16,
        }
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
    for option, target in zip(options, targets, strict=True):
        if target["kind"] == "goal_appends":
            option["properties"]["replacement"]["maxItems"] = target["max_items"]
            option["properties"]["replacement"]["minItems"] = max(
                1, sum(goal is not None for goal in target["goals"])
            )
    # Removing an uncommitted operation never deletes a saved Goal. Full
    # admission/review still decides whether omitting that operation is valid.
    options.extend(
        _object(
            {
                "path": {"type": "string", "const": target["path"]},
                "remove": {"type": "boolean", "const": True},
            }
        )
        for target in targets
        if target["kind"] == "goal_row"
    )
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
    removals = []
    for edit in edits:
        if not isinstance(edit, dict) or set(edit) not in (
            {"path", "replacement"},
            {"path", "remove"},
        ):
            raise ValueError("path repair has an invalid edit")
        path = edit["path"]
        if not isinstance(path, str) or path not in allowed or path in seen:
            raise ValueError("unrelated or repeated joint repair path")
        kind = allowed[path]
        if "remove" in edit:
            parts = path.split("/")
            if (
                kind != "goal_row"
                or edit["remove"] is not True
                or len(parts) != 4
                or parts[1:3] != ["response", "goal_updates"]
                or not parts[3].isdecimal()
            ):
                raise ValueError("Only a selected pending Goal operation can be withdrawn")
            target_value(previous, path)
            removals.append({"path": ["response", "goal_updates", int(parts[3])], "remove": True})
            seen.add(path)
            continue
        if kind == "goal_appends":
            target = next(t for t in feedback["targets"] if t["path"] == path)
            rows = previous["response"].get("goal_updates", [])
            appended = edit["replacement"]
            if (
                path != "/response/goal_updates"
                or not isinstance(appended, list)
                or not 1 <= len(appended) <= target["max_items"]
                or len(rows) + len(appended) > 16
            ):
                raise ValueError("Goal appends exceed the issued bounded correction")
            remaining = list(target["goals"])
            originals = {g["handle"]: g for g in target["current_goals"]}
            for row in appended:
                _check_basis(row, "basis_evidence", readable_evidence)
                goal = row.get("goal")
                if goal not in remaining or row.get("operation") != (
                    "add" if goal is None else "revise"
                ):
                    raise ValueError(
                        "Goal append must revise a named missing Goal or add a "
                        "named missing pursuit once"
                    )
                remaining.remove(goal)
                if goal is not None:
                    original = originals[goal]
                    if (
                        row.get("desired_state") != original["desired_state"]
                        or row.get("standing") != original["standing"]
                        or row.get("owner") not in {None, original["owner"]}
                    ):
                        raise ValueError(
                            "Participation append changed ownership, standing or pursuit"
                        )
            if any(goal is not None for goal in remaining):
                raise ValueError("Correct every named missing Goal in the bounded append set")
            updated["response"].setdefault("goal_updates", []).extend(copy.deepcopy(appended))
            seen.add(path)
            continue
        if kind == "goal_append":
            rows = previous["response"].get("goal_updates", [])
            if path != f"/response/goal_updates/{len(rows)}":
                raise ValueError("Goal append must use the issued end position")
            _check_basis(edit["replacement"], "basis_evidence", readable_evidence)
            updated["response"].setdefault("goal_updates", []).append(edit["replacement"])
            seen.add(path)
            continue
        original = target_value(previous, path)
        replacement = edit["replacement"]
        if kind == "identity_mention":
            if not isinstance(replacement, dict) or replacement.get("text") != original.get("text"):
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
            if feedback.get("code") == "core_goal_participation_gap" and any(
                replacement.get(key) != original.get(key) for key in ("owner", "standing")
            ):
                raise ValueError("Participation correction changed ownership or standing")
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
        _replace_target(updated, path, replacement)
        seen.add(path)
    return apply_path_replacements(updated, removals) if removals else updated


def check_candidate_scope(
    previous: dict[str, Any],
    candidate: dict[str, Any],
    *,
    feedback: dict[str, Any],
    readable_evidence: set[str],
) -> None:
    """Reapply issued edits to prove a staged amendment changed no sibling decisions."""
    # Native removals/additions may move selected rows. Match untouched rows
    # exactly and privately restore the old order before applying existing scope
    # checks. No row identity, support or field constraint is relaxed.
    row_keys = {
        "objects": ("object",),
        "beliefs": ("belief", "stable_question"),
        "remove": ("belief",),
        "goal_updates": ("operation", "goal", "desired_state"),
        "open_investigations": ("question", "resolution_need"),
        "investigation_decisions": ("investigation", "disposition"),
        "sources": ("source",),
        "proposals": ("mention",),
    }
    parents: dict[str, set[int]] = {}
    for target in feedback.get("targets", []):
        parts = target["path"].split("/")
        for position, part in enumerate(parts):
            if part.isdecimal() and position and parts[position - 1] in row_keys:
                parents.setdefault("/".join(parts[:position]), set()).add(int(part))
    if parents:
        candidate = copy.deepcopy(candidate)
    for path, selected in sorted(parents.items(), key=lambda item: len(item[0].split("/"))):
        before = target_value(expand(previous), path)
        after = target_value(expand(candidate), path)
        raw = target_value(candidate, path)
        goals = path == "/response/goal_updates"
        if not selected <= set(range(len(before))) or (not goals and len(before) != len(after)):
            raise ValueError("Atomic repair changed an unselected sibling decision")
        remaining = set(range(len(after)))
        aligned: dict[int, int] = {}
        for position, row in enumerate(before):
            if position not in selected:
                matches = [i for i in remaining if after[i] == row]
                if not matches:
                    raise ValueError("Atomic repair changed an unselected sibling decision")
                aligned[position] = min(matches)
                remaining.remove(aligned[position])
        keys = row_keys[path.rsplit("/", 1)[1]]
        for position in sorted(selected):
            signature = tuple(before[position].get(key) for key in keys)
            matches = [
                i for i in remaining if tuple(after[i].get(key) for key in keys) == signature
            ]
            if len(matches) == 1:
                aligned[position] = matches[0]
                remaining.remove(matches[0])
        unresolved = sorted(selected - aligned.keys())
        if not goals:
            if len(unresolved) != len(remaining):
                raise ValueError("Atomic repair changed an unselected sibling decision")
            aligned.update(zip(unresolved, sorted(remaining), strict=True))
            remaining.clear()
        ordered = [raw[aligned[i]] for i in sorted(aligned)] + [raw[i] for i in sorted(remaining)]
        _replace_target(candidate, path, ordered)
    for target in feedback.get("targets", []):
        if target.get("kind") != "object_row":
            continue
        original = target_value(expand(previous), target["path"])
        changed = target_value(expand(candidate), target["path"])
        reordered: dict[str, list[Any]] = {}
        changed_rows = 0
        for field in ("beliefs", "remove"):
            before, after = original.get(field), changed.get(field)
            if (
                not isinstance(before, list)
                or not isinstance(after, list)
                or len(before) != len(after)
            ):
                break  # Existing object-row validation reports the shape/count error.
            remaining = set(range(len(after)))
            aligned = {}
            for position, row in enumerate(before):
                matches = [i for i in remaining if after[i] == row]
                if matches:
                    aligned[position] = min(matches)
                    remaining.remove(aligned[position])
            changed_rows += len(remaining)
            unresolved = sorted(set(range(len(before))) - aligned.keys())
            aligned.update(zip(unresolved, sorted(remaining), strict=True))
            raw = target_value(candidate, target["path"])[field]
            reordered[field] = [raw[aligned[i]] for i in range(len(before))]
        if len(reordered) == 2 and changed_rows <= 1:
            target_value(candidate, target["path"]).update(reordered)
    if feedback.get("targets"):
        edits = []
        before_goals = previous.get("response", {}).get("goal_updates", [])
        after_goals = candidate.get("response", {}).get("goal_updates", [])
        align_goals = any(t["kind"] == "goal_row" for t in feedback["targets"])
        for target in feedback["targets"]:
            if align_goals and target["kind"] in {"goal_row", "goal_append", "goal_appends"}:
                continue
            if target["kind"] == "goal_appends":
                value = candidate["response"]["goal_updates"][
                    len(previous["response"].get("goal_updates", [])) :
                ]
            else:
                value = target_value(candidate, target["path"])
            edits.append({"path": target["path"], "replacement": value})
        if align_goals:
            canonical_before = expand(previous)["response"].get("goal_updates", [])
            canonical_after = expand(candidate)["response"].get("goal_updates", [])
            goal_paths = {
                int(t["path"].rsplit("/", 1)[1]): t["path"]
                for t in feedback["targets"]
                if t["kind"] == "goal_row"
            }

            @lru_cache(None)
            def align(i: int, j: int) -> tuple[dict[str, Any], ...] | None:
                if i == len(before_goals):
                    if j == len(after_goals):
                        return ()
                    append = next(
                        (
                            t
                            for t in feedback["targets"]
                            if t["kind"] in {"goal_append", "goal_appends"}
                        ),
                        None,
                    )
                    if append is None:
                        return None
                    tail = after_goals[j:]
                    edit = {
                        "path": append["path"],
                        "replacement": tail if append["kind"] == "goal_appends" else tail[0],
                    }
                    if append["kind"] == "goal_append" and len(tail) != 1:
                        return None
                    try:
                        apply_targets(
                            previous,
                            {"full_repair_required": False, "edits": [edit]},
                            feedback=feedback,
                            readable_evidence=readable_evidence,
                        )
                    except (ValueError, KeyError, TypeError):
                        return None
                    return (edit,)
                if j < len(after_goals):
                    if i not in goal_paths:
                        if canonical_before[i] == canonical_after[j]:
                            tail = align(i + 1, j + 1)
                            if tail is not None:
                                return tail
                    else:
                        edit = {"path": goal_paths[i], "replacement": after_goals[j]}
                        try:
                            apply_targets(
                                previous,
                                {"full_repair_required": False, "edits": [edit]},
                                feedback=feedback,
                                readable_evidence=readable_evidence,
                            )
                        except (ValueError, KeyError, TypeError):
                            pass
                        else:
                            tail = align(i + 1, j + 1)
                            if tail is not None:
                                return (edit, *tail)
                if i in goal_paths:
                    tail = align(i + 1, j)
                    if tail is not None:
                        return ({"path": goal_paths[i], "remove": True}, *tail)
                return None

            goal_edits = align(0, 0)
            if goal_edits is None:
                raise ValueError("Atomic repair changed an unselected sibling decision")
            edits.extend(goal_edits)
        reconstructed = apply_targets(
            previous,
            {"full_repair_required": False, "edits": edits},
            feedback=feedback,
            readable_evidence=readable_evidence,
        )
    else:
        allowed = editable_rows(previous, feedback)
        repair: dict[str, Any] = {
            "full_repair_required": False,
            "identity_edits": [],
            "state_edits": [],
            "goal_edits": [],
        }
        for row in allowed["identity_rows"]:
            repair["identity_edits"].append(
                {
                    **row,
                    "mention": candidate["identity_batch"]["sources"][row["source_index"]][
                        "decisions"
                    ]["proposals"][row["proposal_index"]]["mention"],
                }
            )
        for row in allowed["state_rows"]:
            repair["state_edits"].append(
                {
                    **row,
                    "replacement": candidate["response"]["objects"][row["object_index"]]["beliefs"][
                        row["belief_index"]
                    ],
                }
            )
        for row in allowed["goal_rows"]:
            repair["goal_edits"].append(
                {**row, "replacement": candidate["response"]["goal_updates"][row["index"]]}
            )
        reconstructed = apply(
            previous, repair, feedback=feedback, readable_evidence=readable_evidence
        )
    if reconstructed is None or expand(reconstructed) != expand(candidate):
        raise ValueError("Atomic repair changed an unselected sibling decision")
