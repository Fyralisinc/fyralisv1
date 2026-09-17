from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from fyralis.semantic_loop import AuthorityBinding
from fyralis.semantic_loop.decisions import (
    Decision,
    DecisionOption,
    decision_scope,
    waiting_on_user,
)


def binding(**changes):
    fields = dict(
        binding_id="maya-approval",
        subject_object_id="maya",
        scope="approval",
        target_goal_ids=("atlas",),
        rationale="Maya owns release approval.",
        basis_evidence_ids=("approval-evidence",),
    )
    return AuthorityBinding(**(fields | changes))


def decision(**changes):
    fields = dict(
        decision_id="atlas-approval",
        question="Should Atlas ship under the approved exception?",
        blocking_reason="The release cannot proceed until an approver chooses.",
        authority_binding_id="maya-approval",
        required_scope="approval",
        related_goal_ids=("atlas",),
        options=(
            DecisionOption(option_id="approve", description="Approve the release exception."),
            DecisionOption(option_id="decline", description="Decline the release exception."),
        ),
        basis_evidence_ids=("release-evidence",),
    )
    return Decision(**(fields | changes))


def test_waiting_on_user_requires_open_matching_current_authority():
    now = datetime(2026, 9, 17, tzinfo=UTC)
    item = waiting_on_user(decision(), binding(), created_at=now)
    assert item is not None
    assert item.user_object_id == "maya"
    assert item.type == "approval"
    assert item.blocking_goal_ids == ("atlas",)
    assert waiting_on_user(
        decision(status="obsolete"), binding(), created_at=now
    ) is None
    assert waiting_on_user(
        decision(), binding(scope="decision"), created_at=now
    ) is None
    assert waiting_on_user(
        decision(),
        binding(valid_to=now + timedelta(seconds=1)),
        created_at=now + timedelta(seconds=1),
    ) is None


def test_decision_contract_rejects_unbounded_or_ambiguous_choice_receipts():
    with pytest.raises(ValidationError, match="options must be unique"):
        decision(
            options=(
                DecisionOption(option_id="same", description="One."),
                DecisionOption(option_id="same", description="Two."),
            )
        )
    with pytest.raises(ValidationError, match="requires choice"):
        decision(status="committed")
    with pytest.raises(ValidationError, match="must be a declared option"):
        decision(
            status="committed",
            chosen_option_id="missing",
            committed_by="maya",
            committed_at=datetime(2026, 9, 17, tzinfo=UTC),
        )


def test_only_choice_authority_scopes_can_back_decision_requests():
    assert decision_scope("approval") == "approval"
    assert decision_scope("goal_route_edit") is None
