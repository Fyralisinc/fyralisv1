"""Execution-local, revisioned context for fresh Assimilation model turns.

This is deliberately not canonical company memory. Evidence and admitted State remain the
authority; the model's working account is disposable when authorization changes.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

MAX_ACCOUNT_CHARACTERS = 4_000
MAX_NEEDS = 16
MAX_NEED_CHARACTERS = 500
MAX_PINS = 16
MAX_PINNED_CHARACTERS = 8_000
MAX_TURNS = 40
MAX_ACTIONS_PER_TURN = 8
READ_ONLY_ACTIONS = frozenset(
    {
        "identity_lookup",
        "search_memory",
        "lookup_goals",
        "lookup_investigations",
        "read_evidence",
        "read_state_draft",
    }
)


def digest(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def initial_workspace(access_digest: str, trigger_evidence_ids: tuple[str, ...]) -> dict[str, Any]:
    value: dict[str, Any] = {
        "revision": 0,
        "phase": "identity",
        "access_digest": access_digest,
        "trigger_evidence_ids": list(trigger_evidence_ids),
        "working_account": "",
        "open_needs": [],
        "pins": [],
        "new_material": None,
        "pending_turn": None,
        "turns": [],
    }
    return transition(value)


def transition(workspace: dict[str, Any], **changes: Any) -> dict[str, Any]:
    value = {**workspace, **changes}
    value["context_digest"] = digest(
        {
            key: item
            for key, item in value.items()
            if key not in {"digest", "context_digest", "pending_turn", "turns"}
        }
    )
    value["digest"] = digest({key: item for key, item in value.items() if key != "digest"})
    return value


def validate_response(response: dict[str, Any], workspace: dict[str, Any]) -> dict[str, Any]:
    if set(response) != {
        "expected_revision",
        "expected_digest",
        "working_account",
        "open_needs",
        "pin_requests",
        "actions",
    }:
        raise ValueError("invalid semantic workspace response fields")
    if (
        response["expected_revision"] != workspace["revision"]
        or response["expected_digest"] != workspace["context_digest"]
    ):
        raise ValueError("stale semantic workspace response")
    account = response["working_account"]
    needs = response["open_needs"]
    pins = response["pin_requests"]
    if not isinstance(account, str) or len(account) > MAX_ACCOUNT_CHARACTERS:
        raise ValueError("working account budget exceeded")
    if (
        not isinstance(needs, list)
        or len(needs) > MAX_NEEDS
        or any(
            not isinstance(need, dict)
            or set(need) != {"id", "question", "reason", "status"}
            or not isinstance(need["id"], str)
            or not 1 <= len(need["id"]) <= 40
            or not isinstance(need["question"], str)
            or not 1 <= len(need["question"]) <= MAX_NEED_CHARACTERS
            or not isinstance(need["reason"], str)
            or len(need["reason"]) > MAX_NEED_CHARACTERS
            or need["status"] not in {"open", "satisfied", "blocked"}
            for need in needs
        )
        or len({need["id"] for need in needs}) != len(needs)
    ):
        raise ValueError("open information needs budget exceeded")
    if (
        not isinstance(pins, list)
        or len(pins) > MAX_PINS
        or any(
            not isinstance(pin, dict)
            or set(pin) != {"evidence", "start", "end"}
            or not isinstance(pin["evidence"], str)
            or type(pin["start"]) is not int
            or type(pin["end"]) is not int
            or not 0 <= pin["start"] < pin["end"]
            for pin in pins
        )
        or sum(pin["end"] - pin["start"] for pin in pins) > MAX_PINNED_CHARACTERS
    ):
        raise ValueError("pin budget exceeded")
    actions = response["actions"]
    if not isinstance(actions, list) or not 1 <= len(actions) <= MAX_ACTIONS_PER_TURN:
        raise ValueError("one to eight semantic workspace actions required")
    parsed = []
    for action in actions:
        if not isinstance(action, dict) or set(action) != {"kind", "arguments_json"}:
            raise ValueError("invalid semantic workspace action")
        if not isinstance(action["arguments_json"], str):
            raise ValueError("action arguments must be JSON text")
        arguments = json.loads(action["arguments_json"])
        if not isinstance(arguments, dict):
            raise ValueError("action arguments must be an object")
        parsed.append({**action, "arguments": arguments})
    if len(parsed) > 1 and any(item["kind"] not in READ_ONLY_ACTIONS for item in parsed):
        raise ValueError("mutating actions require their own turn")
    return {**response, "parsed_actions": parsed}


def response_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": [
            "expected_revision",
            "expected_digest",
            "working_account",
            "open_needs",
            "pin_requests",
            "actions",
        ],
        "properties": {
            "expected_revision": {"type": "integer", "minimum": 0},
            "expected_digest": {"type": "string"},
            "working_account": {"type": "string", "maxLength": MAX_ACCOUNT_CHARACTERS},
            "open_needs": {
                "type": "array",
                "maxItems": MAX_NEEDS,
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["id", "question", "reason", "status"],
                    "properties": {
                        "id": {"type": "string", "minLength": 1, "maxLength": 40},
                        "question": {
                            "type": "string",
                            "minLength": 1,
                            "maxLength": MAX_NEED_CHARACTERS,
                        },
                        "reason": {"type": "string", "maxLength": MAX_NEED_CHARACTERS},
                        "status": {
                            "type": "string",
                            "enum": ["open", "satisfied", "blocked"],
                        },
                    },
                },
            },
            "pin_requests": {
                "type": "array",
                "maxItems": MAX_PINS,
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["evidence", "start", "end"],
                    "properties": {
                        "evidence": {"type": "string"},
                        "start": {"type": "integer", "minimum": 0},
                        "end": {"type": "integer", "minimum": 1},
                    },
                },
            },
            "actions": {
                "type": "array",
                "minItems": 1,
                "maxItems": MAX_ACTIONS_PER_TURN,
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["kind", "arguments_json"],
                    "properties": {
                        "kind": {
                            "type": "string",
                            "enum": [
                                "identity_lookup",
                                "apply_identity",
                                "search_memory",
                                "lookup_goals",
                                "lookup_investigations",
                                "read_evidence",
                                "stage_state",
                                "amend_state",
                                "read_state_draft",
                                "finish",
                            ],
                        },
                        "arguments_json": {"type": "string"},
                    },
                },
            },
        },
    }


def prompt(
    workspace: dict[str, Any],
    current_context: dict[str, Any],
    *,
    identity_sources: list[dict[str, Any]] | None = None,
    staging_schema: dict[str, Any] | None = None,
    identity_selectors: bool = False,
) -> str:
    """Rebuild a request from current authority; never include previous turn transcripts."""
    from fyralis.providers.evidence_navigation import GUIDANCE as EVIDENCE_READ_GUIDANCE
    from fyralis.providers.identity_wire import (
        COMPACT_IDENTITY_GUIDANCE,
        SHARED_SELECTOR_GUIDANCE,
    )
    from fyralis.providers.state_meaning_compact import GUIDANCE as STATE_MEANING_GUIDANCE
    from fyralis.providers.state_review_session import GUIDANCE as STATE_REVIEW_GUIDANCE
    from fyralis.semantic_loop import question_review

    visible = {
        key: workspace[key]
        for key in (
            "revision",
            "context_digest",
            "phase",
            "trigger_evidence_ids",
            "working_account",
            "open_needs",
            "pins",
            "new_material",
        )
    }
    evidence = {
        item["handle"]: item
        for item in current_context.get("evidence", [])
        if isinstance(item, dict) and isinstance(item.get("handle"), str)
    }
    pinned_passages = []
    for pin in workspace["pins"]:
        source = evidence.get(pin["evidence"])
        content = None if source is None else source.get("content")
        if not isinstance(content, str) or pin["end"] > len(content):
            raise ValueError("pinned Evidence range is no longer currently authorized")
        pinned_passages.append({**pin, "text": content[pin["start"] : pin["end"]]})
    payload = {
        "task": "Review every trigger for identity and material State, Goal and Investigation "
        "changes. "
        "Ground every canonical proposal in currently issued Evidence. A working account is "
        "only a temporary reasoning aid, never a citation. Preserve uncertainty. "
        "Apply identity first. Stage the complete proposal; a settled draft is finalized "
        "by the host.",
        "workspace": visible,
        "pinned_passages": pinned_passages,
        "current_context": current_context,
        "identity_sources": identity_sources if workspace["phase"] == "identity" else None,
        "staging_schema": staging_schema if workspace["phase"] == "semantic" else None,
        "actions": {
            "identity_lookup": '{"sources":[{"source":"S1","names":["Project Lantern"]}]}',
            "apply_identity": '{"sources":[{"source":"S1","decisions":{"proposals":'
            '[{"action":"create","mention":{"text":"Project Lantern",'
            '"occurrence":1},"targets":[],"local_id":"N1",'
            '"name":"Project Lantern","kind":"project","support":[],'
            '"reason":"source-established project","author_fallback":false}]},'
            '"withdrawal_reason":null}],"finish":true}'
            if identity_selectors
            else '{"sources":[{"source":"S1","decisions":{"proposals":'
            '[{"action":"create","mention":{"text":"Project Lantern","quote":'
            '"exact source quote"},"targets":[],"local_id":"N1","name":"Project Lantern",'
            '"kind":"project","support":[],"reason":"source-established project",'
            '"author_fallback":false}]},"withdrawal_reason":null}],"finish":true}',
            "search_memory": '{"questions":["one precise question"],"breadth":"focused"}',
            "lookup_goals": '{"owner":null,"objects":[],"goal":null,"cursor":null,"limit":10}',
            "lookup_investigations": '{"focus_objects":[],"question":"precise open issue",'
            '"resolution_need":"what would settle it"}',
            "read_evidence": '{"reads":[{"evidence":"handle","start":0,"end":100}]}',
            "stage_state": "complete current staging_schema submission JSON",
            "amend_state": "digest or repair_digest plus replacements JSON",
            "read_state_draft": (
                "query JSON; source handles read exact rows, empty object reads full "
                "draft only after recovery"
            ),
            "finish": "compatibility only; a settled State draft finishes automatically",
        },
        "instruction": "Choose one action, or batch up to eight independent read-only actions. "
        "Mutating actions require their own turn. Each arguments_json must contain its JSON object "
        "directly, without tool, lookup, batch, decisions, or submission wrappers beyond the "
        "exact shape shown for that action. A successful identity lookup with "
        "more_candidates_available:false is complete for those names: apply a supported "
        "identity decision, retain uncertainty, or move on; do not repeat it. "
        "The initial identity_sources have no broad candidate catalog; this is not proof of "
        "novelty. "
        "Use identity_lookup for names where existing Objects could change your judgment. "
        "Completed name lookups and the latest result describe coverage for those names; "
        "do not repeat a completed lookup because the initial catalog was empty. "
        "The host checks proposed creation names during apply_identity. "
        "For a clear new Object, submit "
        "apply_identity directly; use identity_lookup only when candidates could change "
        "your judgment. "
        "A settled stage_state or amend_state result is a complete validated draft and the "
        "host finishes it automatically; do not request another turn. read_state_draft is "
        "only for an unresolved pending draft; it cannot "
        "read a settled one. "
        "Pins identify exact currently issued Evidence character ranges, not copied source text. "
        "Copy workspace.revision into expected_revision and workspace.context_digest into "
        "expected_digest. "
        "After the host executes it, a fresh request will contain the current context and "
        "only that new result. Never assume prior context absent from this request was reviewed.",
    }
    guidance = (
        (
            SHARED_SELECTOR_GUIDANCE.replace("apply_identity_decisions", "apply_identity")
            .replace("lookup_objects", "identity_lookup")
            .replace(
                "Accepted replies preserve your source/local references and contain context_delta. "
                "Merge\ncontext_delta with the current State view; unchanged sources and State "
                "are not repeated.",
                "After identity acceptance, the next rebased turn supplies current State and "
                "Goal context. Review it before staging; do not reuse an absent old card.",
            )
            + "\nBATCH IDENTITY: Read every source. One apply_identity may cover all sources; "
            "finish:true records omitted sources as no-ops. A later source may support an "
            "earlier mention using its issued identity Evidence ID. Correct or explicitly "
            "withdraw pending rejected decisions; omission cannot clear them. New local "
            "references use S1/N1 across sources and N1 within a source.\n"
            if identity_selectors
            else COMPACT_IDENTITY_GUIDANCE
        )
        if workspace["phase"] == "identity"
        else question_review.DIRECT_GUIDANCE
        + STATE_MEANING_GUIDANCE
        + STATE_REVIEW_GUIDANCE
        + EVIDENCE_READ_GUIDANCE
        + "\nSEARCH: If a missing authoritative record determines a consequential fact, "
        "search_memory before persisting its absence. A trigger reference to an earlier "
        "decision does not establish that decision's resolution.\n"
        + "\nREBASED FINISH: A settled stage_state or amend_state is terminal. The host "
        "finalizes the just-validated draft digest; do not call finish after staging.\n"
    )
    return (
        guidance
        + "\nCURRENT REBASED TURN\n"
        + json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
    )
