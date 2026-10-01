"""Canonical Goal failures identify a safe row/field and preserve group atomicity."""

from datetime import UTC, datetime

import pytest

from fyralis.foundation import HandleKind, RunHandle
from fyralis.semantic_loop import GoalContext, GoalUpdateCall
from fyralis.semantic_loop.belief_reconciliation import _compile_goal_group
from fyralis.semantic_loop.errors import SemanticHostDefect
from fyralis.semantic_loop.goal_admission import admit_goal_group, goal_handle
from fyralis.semantic_loop.goals import GoalVersion
from tests.goals.test_goal_admission import issued as _issued_fixture
from tests.providers.test_goal_reconciliation import envelope, parsed, request


@pytest.fixture
def issued():
    return _issued_fixture.__wrapped__()


@pytest.mark.parametrize(
    "field,kind,array",
    [
        ("owner", HandleKind.OBJECT, False),
        ("grounded_objects", HandleKind.OBJECT, True),
        ("contextual_objects", HandleKind.OBJECT, True),
        ("basis_evidence", HandleKind.EVIDENCE, True),
    ],
)
def test_unissued_canonical_reference_identifies_second_row_without_leaking_value(
    issued, field, kind, array
):
    context, snapshot, good = issued
    secret = RunHandle(kind=kind, token="unissued-sensitive-value")
    bad = good.model_copy(update={field: (secret,) if array else secret})
    result = admit_goal_group((good, bad), context, snapshot, ())
    assert result.operations == ()
    rejection = result.rejection
    assert rejection.error_code == "goal_handle_not_issued"
    assert rejection.issues[0].path == f"/response/goal_updates/1/{field}" + ("/0" if array else "")
    assert "issued" in rejection.issues[0].message
    assert rejection.issues[0].next_action
    assert secret.token not in rejection.model_dump_json()


def goal_version(issued, *, status="active"):
    context, snapshot, call = issued
    operation = admit_goal_group((call,), context, snapshot, ()).operations[0]
    version = GoalVersion(
        **operation.model_copy(
            update={
                "status": status,
                "operation": "close" if status == "closed" else "add",
                "expected_version": 1 if status == "closed" else 0,
                "close_reason": "abandoned" if status == "closed" else None,
            }
        ).model_dump(),
        tenant_id="tenant",
        semantic_run_id="prior",
        version=1,
        version_id="v1",
        publication_sequence=1,
        created_at=datetime(2026, 9, 1, tzinfo=UTC),
        effect_digest="a" * 64,
    )
    visible = GoalContext(
        handle=goal_handle(version),
        owner=call.owner,
        desired_state=version.desired_state,
        version=1,
    )
    return context, snapshot.model_copy(update={"goals": (version,)}), call, visible


@pytest.mark.parametrize(
    "status,operation,standing,code,field",
    [
        ("closed", "revise", "declared", "goal_not_active", "operation"),
        ("active", "reopen", "declared", "goal_not_closed", "operation"),
        ("active", "revise", "inferred", "goal_standing_requires_explicit_adoption", "standing"),
    ],
)
def test_goal_lifecycle_failures_are_actionable(issued, status, operation, standing, code, field):
    context, snapshot, original, visible = goal_version(issued, status=status)
    call = GoalUpdateCall(
        operation=operation,
        goal=visible.handle,
        standing=standing,
        desired_state="Changed intent" if operation == "revise" else None,
        basis_evidence=original.basis_evidence,
        inherit_prior_support=True,
        reason="Supported change",
    )
    result = admit_goal_group((call,), context, snapshot, (visible,))
    assert result.rejection.error_code == code
    assert result.rejection.issues[0].path == f"/response/goal_updates/0/{field}"
    assert result.rejection.issues[0].next_action


def test_duplicate_goal_and_budget_failures_name_the_affected_scope(issued):
    context, snapshot, original, visible = goal_version(issued)
    call = GoalUpdateCall(
        operation="revise",
        goal=visible.handle,
        desired_state="Changed intent",
        basis_evidence=original.basis_evidence,
        reason="Supported change",
    )
    repeated = admit_goal_group((call, call), context, snapshot, (visible,)).rejection
    assert repeated.error_code == "goal_updated_twice"
    assert repeated.issues[0].path == "/response/goal_updates/1/goal"
    basis = admit_goal_group(
        (call,), context, snapshot, (visible,), max_basis_per_action=0
    ).rejection
    assert basis.error_code == "goal_basis_budget_exceeded"
    assert basis.issues[0].path == "/response/goal_updates/0/basis_evidence"


def test_unexpected_binding_failure_is_not_sent_to_model_as_a_reference_error(issued, monkeypatch):
    import fyralis.semantic_loop.goal_admission as module

    def broken(*args):
        raise KeyError("private internal identifier")

    monkeypatch.setattr(module, "_bind", broken)
    context, snapshot, call = issued
    with pytest.raises(SemanticHostDefect, match="goal_binding_host_failure") as caught:
        admit_goal_group((call,), context, snapshot, ())
    assert "private internal identifier" not in str(caught.value)


def test_compiler_reports_all_invalid_reference_fields_without_losing_row_indices():
    req = request(existing=True)
    output = parsed(req, envelope())
    call = output.goal_updates[0]
    unknown = RunHandle(kind=HandleKind.OBJECT, token="unissued-private-value")
    bad = call.model_copy(update={"owner": unknown, "contextual_objects": (unknown,)})
    compiled, rejection = _compile_goal_group(
        req, output.model_copy(update={"goal_updates": (call, bad)})
    )
    assert compiled == ()
    assert rejection.error_code == "goal_proposal_invalid"
    assert {issue.path for issue in rejection.issues} == {
        "/response/goal_updates/1/owner",
        "/response/goal_updates/1/contextual_objects/0",
    }
    assert all(issue.next_action for issue in rejection.issues)
    assert unknown.token not in rejection.model_dump_json()
