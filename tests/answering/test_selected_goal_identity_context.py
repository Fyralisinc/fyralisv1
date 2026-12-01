"""A selected Goal's exact readable identities survive document-only source context."""

from unittest.mock import patch

import pytest

from fyralis.answering import QuestionNotAnswered, QuestionRequest
from fyralis.app import compose_runtime
from fyralis.foundation import HandleKind, RunId, TenantId
from fyralis.objects import ObjectKind
from fyralis.retrieval import make_run_handle
from fyralis.semantic_loop import (
    GoalExpectationDraft,
    GoalNextContext,
    GoalOperation,
    GoalOutcomeContext,
    SemanticExecutionConfig,
)
from tests.goals.test_unified_goal_reasoning import postgres_database_url as postgres_database_url
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object
from tests.support.app_identity_ingestion import NoModel
from tests.support.semantic_loop_object_states import _start_run


@pytest.fixture
def selected_goal(connection_factory):
    app = compose_runtime(connection_factory, NoModel())
    tenant = TenantId("selected-goal-identity")
    reader = principal(tenant)
    owner = register_object(app.objects, tenant, "Company", "company", kind=ObjectKind.ORGANIZATION)
    person = register_object(app.objects, tenant, "Alex", "alex", kind=ObjectKind.PERSON)
    system = register_object(app.objects, tenant, "Grafana", "grafana", kind=ObjectKind.SYSTEM)
    document = register_object(
        app.objects, tenant, "SRE screen", "screen", kind=ObjectKind.DOCUMENT
    )
    original = commit_evidence(
        app.evidence,
        tenant,
        source="meeting",
        item="screen",
        content=(
            "SRE screen: Company asks Alex to improve production reliability "
            "using Grafana. Current staffing is unknown."
        ),
    )
    bind_objects(app.objects, original, (document,), reader)
    context = _start_run(app.retrieval, app.journal, tenant, reader, original, "declare")
    operation = GoalOperation(
        operation="add",
        ordinal=1,
        expected_version=0,
        goal_id="senior-reliability",
        owner_object_id=owner.object_id,
        desired_state="Production has accountable senior reliability ownership.",
        grounded_object_ids=(owner.object_id, person.object_id),
        contextual_object_ids=(system.object_id,),
        operation_evidence_ids=(original.evidence_id,),
        supporting_evidence_ids=(original.evidence_id,),
        reason="Explicit selected pursuit",
        access_scope_digest=context.snapshot.access_scope_digest,
    )
    goal = app.goals.apply(
        tenant, RunId("declare"), reader, (operation,), expected_publication_sequence=0
    ).versions[0]
    return app, reader, goal, (owner, person, system), document, original


def goal_request(reader, goal, original, mode, scope):
    extra = {}
    if mode == "next":
        extra["goal_next_context"] = GoalNextContext(
            goal_version_id=goal.version_id,
            gap_assessment_id="gap:prior",
            gap_text="Current staffing and operating handoff remain unknown.",
        )
    elif mode == "outcome":
        extra["goal_outcome_context"] = GoalOutcomeContext(
            expectation_id="expectation:prior",
            parent_goal_version_id=goal.version_id,
            basis_gap_assessment_id="gap:prior",
            chosen_next="Confirm current staffing.",
            immediate_effect="A staffing decision is recorded.",
            expectation=GoalExpectationDraft(
                parent_effect="Owner is known.", observation_basis="Dated staffing record."
            ),
            predicted_at="2026-10-01",
            accepted_at="2026-10-02",
        )
    return QuestionRequest(
        tenant_id=reader.tenant_id,
        principal=reader,
        question_run_id=RunId(scope),
        question="What is currently known about the selected pursuit?",
        goal_id=goal.goal_id,
        context_evidence_ids=(original.evidence_id,),
        config=SemanticExecutionConfig(
            product_question=mode == "ask",
            goal_gap=mode == "gap",
            prompt_version="identity-test:goal-gap-v14"
            if mode == "gap"
            else "identity-test:" + mode,
            bootstrap_max_characters=60000,
        ),
        **extra,
    )


@pytest.mark.parametrize("mode", ["ask", "gap", "next", "outcome"])
def test_selected_identity_metadata_is_in_current_context_without_extra_acquisition(
    selected_goal, mode
):
    app, reader, goal, identities, document, original = selected_goal
    request = goal_request(reader, goal, original, mode, "native-" + mode)
    with (
        patch.object(app.objects, "get", wraps=app.objects.get) as gets,
        patch.object(app.retrieval, "bootstrap", side_effect=AssertionError("No broad bootstrap")),
        patch.object(app.object_states, "load", side_effect=AssertionError("No full State load")),
    ):
        steps = app.answering.answer_steps(request)
        try:
            native = next(steps)
        finally:
            steps.close()
    expected = {
        make_run_handle(
            reader.tenant_id, native.context.snapshot, HandleKind.OBJECT, str(item.object_id)
        ): (
            item.kind.value,
            item.canonical_name,
        )
        for item in identities
    }
    actual = {
        item.handle: (item.kind, item.canonical_name) for item in native.context.resolved_objects
    }
    assert expected.items() <= actual.items()
    # The only original binding is the document; Goal membership owns the other IDs.
    assert original.evidence_id in request.context_evidence_ids
    assert len(native.context.visible_evidence) == 1
    assert {item.object_id for item in identities} == {call.args[1] for call in gets.call_args_list}
    assert gets.call_count == len(identities)
    assert len(actual) == len(identities) + 1
    assert (
        make_run_handle(
            reader.tenant_id, native.context.snapshot, HandleKind.OBJECT, str(document.object_id)
        )
        in actual
    )


def test_fresh_phase_reissues_exact_same_people_and_revocation_restoration_is_fresh(
    selected_goal, connection_factory
):
    app, reader, goal, identities, _, original = selected_goal
    contexts = []
    for scope in ("gap-phase", "next-phase"):
        steps = app.answering.answer_steps(goal_request(reader, goal, original, "next", scope))
        try:
            contexts.append(next(steps).context)
        finally:
            steps.close()
    for identity in identities:
        handles = [
            make_run_handle(
                reader.tenant_id, c.snapshot, HandleKind.OBJECT, str(identity.object_id)
            )
            for c in contexts
        ]
        assert handles[0] != handles[1]
        assert all(
            any(
                o.handle == h and o.canonical_name == identity.canonical_name
                for o in c.resolved_objects
            )
            for c, h in zip(contexts, handles, strict=True)
        )
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] WHERE evidence_id=%s",
            (original.evidence_id,),
        )
    request = goal_request(reader, goal, original, "next", "withdrawn-phase")
    steps = app.answering.answer_steps(request)
    try:
        with pytest.raises(QuestionNotAnswered, match="inaccessible"):
            next(steps)
    finally:
        steps.close()
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] WHERE evidence_id=%s",
            (original.evidence_id,),
        )
    steps = app.answering.answer_steps(request)
    try:
        restored = next(steps)
    finally:
        steps.close()
    assert {item.canonical_name for item in identities} <= {
        o.canonical_name for o in restored.context.resolved_objects
    }
