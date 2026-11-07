"""Actual accumulated Learning/Goal provenance, not an isolated memo helper."""

from collections import Counter
from unittest.mock import patch

import pytest

from fyralis.app import compose_runtime
from fyralis.foundation import RunId
from fyralis.semantic_loop import SemanticRunConflict, learning_compat
from tests.goals.test_goal_connection_flow import publish_state
from tests.goals.test_goal_next_maintenance import maintained as maintained
from tests.goals.test_unified_goal_reasoning import postgres_database_url as postgres_database_url
from tests.providers.test_goal_callback_continuation import PersistedResearch, run_goals
from tests.retrieval.conftest import commit_evidence
from tests.semantic_loop.conftest import evidence_ledger as evidence_ledger
from tests.semantic_loop.conftest import object_registry as object_registry
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


@pytest.mark.parametrize("cold", [False, True])
def test_acquisition_checks_original_bases_once_and_preserves_actual_context(
    maintained, instant, record_property, cold
):
    app, model, principal, goal = maintained
    source = "jira://offline/OPERATION-17"
    originals = []
    for index in range(9):
        originals.append(
            commit_evidence(
                app.evidence,
                principal.tenant_id,
                source="operation-source",
                item=str(index),
                locator=source if index == 0 else f"{source}/comment/{index:03}",
                content=f"Read-only readiness observation {index}; execution is unverified.",
            )
        )
    research = PersistedResearch(source)
    _, frontier, seed = _runtime(
        app.connect,
        instant,
        app.evidence,
        app.objects,
        principal.tenant_id,
        research,
    )

    def compose():
        return compose_runtime(
            app.connect,
            model,
            scientific_learning_model=research,
            goal_gap_config=app.goal_gaps._config.model_copy(
                update={"bootstrap_max_characters": 60_000, "max_semantic_repairs": 1}
            ),
            goal_gap_authorizer=lambda p, g: True,
            goal_graph_reader_authorizer=lambda p, g: True,
            goal_next_authorizer=lambda p, g: True,
            goal_gap_worker_authorizer=lambda p: True,
        )

    app = compose()
    loop = app.scientific_learning_loop
    assert loop is not None and loop.capabilities is app.answering.capability_reader
    owner = app.objects.get(principal.tenant_id, goal.owner_object_id, principal)
    for index in (1, 2):
        publish_state(
            app,
            principal,
            owner,
            f"Rook reports the cobalt export certificate remains unissued, update {index}.",
            index,
        )
        current = frontier.model_copy(update={"learning_run_id": RunId(f"operation-{index}")})
        snapshot = app.retrieval.freeze_snapshot(
            principal.tenant_id, principal, current.learning_run_id
        )
        request = seed.model_copy(
            update={
                "snapshot": snapshot,
                "fallback_owner_object_id": goal.owner_object_id,
            }
        )
        assert loop.run_pass_with_tools(current, request).status == "completed"
        reference = loop.completed_input(current, request)
        run_goals(app, model, principal, goal, reference, f"operation-goals-{index}")
    expected = loop._goal_reader.load(principal, (goal.owner_object_id,))
    if cold:
        app = compose()
        loop = app.scientific_learning_loop
        assert not loop.capabilities._receipts
    calls = len(model.requests)
    with (
        patch.object(
            loop.capabilities, "_authorize_basis", wraps=loop.capabilities._authorize_basis
        ) as preparation,
        patch.object(
            loop, "_authorize_learning_contexts", wraps=loop._authorize_learning_contexts
        ) as authorizations,
        patch.object(
            loop, "_check_learning_state_versions", wraps=loop._check_learning_state_versions
        ) as state_checks,
    ):
        first = loop._goal_reader.load(principal, (goal.owner_object_id,))
    # Immutable plan construction can be reused. Count its actual native
    # authorization on every fresh read, including the prepared warm path.
    identifiers = [
        call.args[0].seed_id
        for call in authorizations.call_args_list
        if call.args[0].seed_id is not None
    ]
    assert len(set(identifiers)) >= 2
    assert set(identifiers) == {context.seed_id for context in research.contexts}
    assert max(Counter(identifiers).values()) == 1, identifiers
    assert preparation.call_count == (len(set(identifiers)) if cold else 0)
    state_ids = [identifier for call in state_checks.call_args_list for identifier in call.args[1]]
    assert state_ids and len(state_ids) == len(set(state_ids))
    assert first == expected
    assert loop._goal_reader.load(principal, (goal.owner_object_id,)) == first
    assert first is not None and first.authorization_inputs
    assert loop.capabilities._authorized.get() is None
    assert loop.capabilities._records.get() is None
    record_property("acquisition_unique_original_bases", identifiers)
    record_property("acquisition_plan_constructions", preparation.call_count)

    # A source seen only by Learning still authorizes the derived Goal input.
    from fyralis.answering import PostgresGoalGapStore

    assessment = PostgresGoalGapStore(app.connect).get_assessment(
        principal, first.goals[0].gap_assessment_id
    )
    source_id = originals[-1].evidence_id
    assert source_id not in {
        citation.evidence_id
        for segment in assessment.released.answer.segments
        for citation in segment.citations
    }
    with app.connect() as connection:
        compartments = connection.execute(
            "SELECT access_compartments FROM evidence.items WHERE evidence_id=%s", (source_id,)
        ).fetchone()[0]
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] WHERE evidence_id=%s",
            (source_id,),
        )
    try:
        with pytest.raises((PermissionError, SemanticRunConflict), match=r"accessible|visibility"):
            loop._goal_reader.authorize_completed(principal, first)
        hidden = loop._goal_reader.load(principal, (goal.owner_object_id,))
        assert hidden is not None and not hidden.authorization_inputs
        assert all(lead.gap is None and lead.next_proposal is None for lead in hidden.goals)
        assert loop.capabilities._authorized.get() is None
        assert loop.capabilities._records.get() is None
    finally:
        with app.connect() as connection:
            connection.execute(
                "UPDATE evidence.items SET access_compartments=%s WHERE evidence_id=%s",
                (compartments, source_id),
            )
    loop._goal_reader.authorize_completed(principal, first)
    assert loop._goal_reader.load(principal, (goal.owner_object_id,)) == first
    assert len(model.requests) == calls


def test_current_state_support_is_shared_across_seed_snapshots_but_not_fresh_operations(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    loop, frontier, seed = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        ScientificModel(),
    )
    selected = learning_compat.run_frontier_once(loop, frontier)
    with connection_factory() as c:
        payload = c.execute(
            "SELECT model_request FROM semantic_runs.learning_batches WHERE learning_run_id=%s",
            (str(frontier.learning_run_id),),
        ).fetchone()[0]
    identifiers = {r["entry_version_id"] for r in payload["frontier_entries"]}
    assert identifiers and selected.seed_ids
    later = seed.model_copy(
        update={
            "snapshot": seed.snapshot.model_copy(
                update={
                    "scope_id": RunId("another-known-snapshot"),
                }
            )
        }
    )
    with patch.object(
        loop, "_check_learning_state_versions", wraps=loop._check_learning_state_versions
    ) as checks:
        with loop.capabilities.authorization_boundary():
            loop._authorize_learning_state_versions(seed, identifiers)
            loop._authorize_learning_state_versions(later, identifiers)
        assert checks.call_count == 1
        with connection_factory() as c:
            source, compartments = c.execute(
                "SELECT evidence_id,access_compartments FROM evidence.items WHERE evidence_id="
                "(SELECT unnest(basis_evidence_ids) FROM "
                "semantic_runs.object_local_state_entry_versions "
                "WHERE entry_version_id=%s LIMIT 1)",
                (next(iter(identifiers)),),
            ).fetchone()
            c.execute(
                "UPDATE evidence.items SET access_compartments=%s WHERE evidence_id=%s",
                (["withdrawn-operation-support"], source),
            )
        with pytest.raises(SemanticRunConflict, match="no longer authorized"):
            loop._authorize_learning_state_versions(later, identifiers)
        with connection_factory() as c:
            c.execute(
                "UPDATE evidence.items SET access_compartments=%s WHERE evidence_id=%s",
                (compartments, source),
            )
        loop._authorize_learning_state_versions(seed, identifiers)
        assert checks.call_count == 3


def test_saved_goal_uses_known_exposure_and_still_rechecks_withdrawal(maintained):
    from fyralis.answering import QuestionNotAnswered
    from tests.goals.test_goal_callback_read_boundaries import (
        completed_next,
        original_acl,
        set_acl,
    )

    app, _, principal, _, released = completed_next(maintained)
    # Share frozen snapshot work without widening either phase's namespace.
    import fyralis.retrieval.postgres as retrieval_module

    contexts = (
        *released.frozen.gap.released.receipt.inputs.contexts,
        *released.released.receipt.inputs.contexts,
    )
    sequential = tuple(
        app.retrieval.expose_historical(principal.tenant_id, principal, c) for c in contexts
    )
    with patch.object(
        retrieval_module, "_load_candidate_state", wraps=retrieval_module._load_candidate_state
    ) as loads:
        batched = app.retrieval._expose_many(
            principal.tenant_id, principal, contexts, historical=True
        )
    assert batched == sequential
    assert loads.call_count == len({c.snapshot.model_dump_json() for c in contexts})
    expose = app.retrieval._expose_many
    with patch.object(app.retrieval, "_expose_many", wraps=expose) as reads:
        app.answering.reauthorize(principal, released.released)
    assert reads.call_count > 0
    assert all(call.kwargs.get("_known_exposure") is not None for call in reads.call_args_list)
    source, compartments = original_acl(app, released)
    set_acl(app, source, ["withdrawn-known-exposure"])
    try:
        with pytest.raises(QuestionNotAnswered, match="inaccessible"):
            app.answering.reauthorize(principal, released.released)
    finally:
        set_acl(app, source, compartments)
    app.answering.reauthorize(principal, released.released)


def test_reuse_key_cannot_hide_a_changed_request_snapshot(maintained):
    from fyralis.semantic_loop import RunCapability, RunMode, SemanticRunRequest
    from tests.goals.test_goal_callback_read_boundaries import completed_next

    app, _, principal, _, released = completed_next(maintained)
    inputs = released.released.receipt.inputs
    request = SemanticRunRequest(
        tenant_id=principal.tenant_id,
        principal=principal,
        semantic_run_id=inputs.exposure.snapshot.scope_id,
        mode=RunMode.QUESTION,
        capabilities=frozenset({RunCapability.SEARCH, RunCapability.ANSWER}),
        context=inputs.contexts[0],
    )
    wrong = request.model_copy(
        update={
            "context": request.context.model_copy(
                update={
                    "snapshot": request.context.snapshot.model_copy(
                        update={"scope_id": RunId("wrong-scope")}
                    ),
                }
            )
        }
    )
    with (
        patch.object(
            app.semantic_loop,
            "reauthorize_question_inputs",
            wraps=app.semantic_loop.reauthorize_question_inputs,
        ) as checks,
        app.answering.authorization_boundary(),
    ):
        app.answering._reauthorize_inputs(request, inputs, historical=True)
        with pytest.raises(SemanticRunConflict, match="snapshot mismatch"):
            app.answering._reauthorize_inputs(wrong, inputs, historical=True)
        app.answering._reauthorize_inputs(request, inputs, historical=True)
    assert checks.call_count == 3
