"""Two native, explicitly synthetic local choices for the disconnected company demo.

These are real native authority/Decision records and attributed human choice receipts.
They neither send a message nor approve delivery, execute Work or establish company policy.
"""

from __future__ import annotations

import hashlib
import json
from datetime import timedelta
from pathlib import Path
from typing import Any

from fyralis.app.authority_bindings import AuthorityBindingWriteRequest
from fyralis.app.decisions import DecisionDenied, DecisionWriteRequest
from fyralis.foundation import EvidenceId, ObjectId, RunId
from fyralis.semantic_loop import AuthorityBinding, Decision, DecisionOption


def install_production_style_decisions(
    runtime: Any,
    principal: Any,
    seed: Any,
    context: dict[str, Any],
    directory: Path,
    *,
    read_only: bool = False,
) -> dict[str, Any]:
    """Install tightly scoped fixture rights and idempotently record two local requests.

    The supplied release/supplier originals must explicitly declare this synthetic role.
    Read-only reopening installs the same in-memory readers but performs no native writes
    or receipt-file writes. Existing committed choices and authority revisions are retained.
    """
    goal_ids = {key: str(context["goal_ids"][key]) for key in ("release", "supplier")}
    sources = {key: EvidenceId(context["source_ids"][key]) for key in goal_ids}
    owners = frozenset(ObjectId(value) for value in context["owner_ids"])

    def allowed(actor: Any, goal: Any) -> bool:
        return (
            actor == principal
            and goal.tenant_id == principal.tenant_id
            and goal.goal_id in goal_ids.values()
            and goal.owner_object_id in owners
        )

    runtime.authority_binding_service._authorizer = allowed
    runtime.decision_service._authorizer = allowed
    descriptions = {
        "release": {
            "scope": "approval",
            "question": "How should we handle F-77's review?",
            "reason": (
                "The code is R3, but the test report is R2 and the reviewer still needs "
                "confirmation."
            ),
            "options": (
                DecisionOption(
                    option_id="local-evidence-review",
                    description=(
                        "Prepare the review packet. Wait for matching R3 tests and Preparer's "
                        "review before approval."
                    ),
                ),
                DecisionOption(
                    option_id="hold-for-correction",
                    description=(
                        "Hold the review until the current tests and reviewer are confirmed."
                    ),
                ),
            ),
            "constraints": (
                "An R2 test report does not verify R3 code.",
                "Confirm Preparer as reviewer before release approval.",
                "This choice records review scope; it does not approve a release or resume work.",
            ),
        },
        "supplier": {
            "scope": "decision",
            "question": "Which supplier exceptions should we review first?",
            "reason": (
                "PA is short 6 kg and PE is short 7 kg past due. PC has 4 kg with an "
                "unknown due date."
            ),
            "options": (
                DecisionOption(
                    option_id="past-due-first",
                    description=(
                        "Review PA's 6 kg and PE's 7 kg shortfalls first. Keep PC's 4 kg "
                        "unknown date visible."
                    ),
                ),
                DecisionOption(
                    option_id="unknown-dates-first",
                    description=(
                        "Confirm PC's missing due date first, keeping PA and PE's overdue "
                        "items on the list."
                    ),
                ),
            ),
            "constraints": (
                "Use accepted stock to calculate shortfalls.",
                "PB's future order is not overdue; keep PC's unknown date visible.",
                "This sets review priority; supplier contact and stock changes "
                "need separate authority.",
            ),
        },
    }
    metadata: dict[str, Any] = {
        "synthetic": True,
        "meaning": (
            "Native local Decision records with synthetic authority and source originals; "
            "no external message, Work completion, real company commitment or policy change."
        ),
        "actor_object_id": str(seed.actor.object_id),
        "decisions": {},
    }
    for key, spec in descriptions.items():
        suffix = hashlib.sha256(
            json.dumps(
                [
                    str(principal.tenant_id),
                    str(principal.principal_id),
                    str(seed.actor.object_id),
                    goal_ids[key],
                ],
                separators=(",", ":"),
            ).encode()
        ).hexdigest()[:24]
        decision_id = "demo-production:" + key + ":" + suffix
        authority_id = "demo-production:authority:" + key + ":" + suffix
        try:
            current = runtime.decision_service.get(principal, decision_id)
        except DecisionDenied:
            current = None
        if current is None and not read_only:
            snapshot = runtime.retrieval.freeze_snapshot(
                principal.tenant_id, principal, RunId(authority_id + ":read")
            )
            authority = runtime.authority_bindings.current(
                principal.tenant_id, principal, snapshot, binding_id=authority_id
            )
            if authority is None:
                authority = runtime.authority_binding_service.write(
                    principal,
                    AuthorityBindingWriteRequest(
                        command_id=authority_id + ":create",
                        expected_version=0,
                        binding=AuthorityBinding(
                            binding_id=authority_id,
                            subject_object_id=seed.actor.object_id,
                            scope=spec["scope"],
                            target_goal_ids=(goal_ids[key],),
                            rationale=(
                                "The explicit synthetic original assigns this demo operator "
                                "only the bounded local choice. This is not inferred from a "
                                "job title and grants no external tool or real company authority."
                            ),
                            basis_evidence_ids=(sources[key],),
                            valid_to=runtime.decision_service._clock.now() + timedelta(hours=2),
                        ),
                    ),
                )
            current = runtime.decision_service.create(
                principal,
                DecisionWriteRequest(
                    command_id=decision_id + ":create",
                    expected_version=0,
                    decision=Decision(
                        decision_id=decision_id,
                        question=spec["question"],
                        blocking_reason=spec["reason"],
                        authority_binding_id=authority.binding_id,
                        required_scope=spec["scope"],
                        related_goal_ids=(goal_ids[key],),
                        constraints=spec["constraints"],
                        options=spec["options"],
                        basis_evidence_ids=(sources[key],),
                    ),
                ),
            )
        metadata["decisions"][key] = {
            "decision_id": decision_id,
            "authority_binding_id": authority_id,
            "goal_id": goal_ids[key],
            "source_id": str(sources[key]),
            "available": current is not None,
            "status": current.status if current is not None else "not_seeded_or_unavailable",
            "version": current.version if current is not None else None,
            "chosen_option_id": current.chosen_option_id if current is not None else None,
        }
    if not read_only:
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "production-style-decisions.json").write_text(
            json.dumps(metadata, indent=2) + "\n"
        )
    return metadata
