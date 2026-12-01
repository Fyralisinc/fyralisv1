"""Learning read and execution boundaries across explicit correction and replay."""

import json
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from fyralis.app.learning_worker import BackgroundLearningWorker
from fyralis.foundation import PrincipalContext, PrincipalId, RunId, TenantId
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop import SemanticRunConflict
from fyralis.semantic_loop.learning_goals import LearningGoalContext
from fyralis.semantic_loop.scientific_learning import PostgresScientificLearningLoop
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


class PhysicalFailure(RuntimeError):
    pass


class LateFailureModel(ScientificModel):
    def run_learning_pass_with_tools(self, request, select, prepare, **options):
        super().run_learning_pass_with_tools(request, select, prepare)
        raise PhysicalFailure("the physical contact failed after research committed")


@pytest.mark.parametrize("goal_mode", ["standalone", "completed", "incomplete"])
def test_late_failure_preserves_completed_research_but_initiator_fails_and_replays(
    connection_factory, instant, evidence_ledger, object_registry, tenant, goal_mode
):
    model = LateFailureModel()
    loop, frontier, request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    goal = (
        None
        if goal_mode == "standalone"
        else SimpleNamespace(
            principal=request.principal,
            started=True,
            completed=goal_mode == "completed",
            dispatched=False,
            fail=Mock(),
        )
    )
    worker = BackgroundLearningWorker(
        connection_factory, loop, PostgresRetrieval(connection_factory)
    )
    result = {}
    with pytest.raises(PhysicalFailure, match="physical contact failed"):
        worker._run_learning_pass(
            frontier, request, result, **({"goal_reasoning": goal} if goal else {})
        )
    assert result["learning_pass"].get("status", "completed") == "completed"
    assert result["seed_outcomes"] and all(
        item["disposition"] == "no_candidate" for item in result["seed_outcomes"]
    )
    if goal is not None:
        assert goal.fail.call_count == int(goal_mode == "incomplete")
    no_model = Mock()
    no_model.run_learning_pass_with_tools.side_effect = AssertionError("replay invoked a model")
    fresh = PostgresScientificLearningLoop(
        connection_factory,
        no_model,
        loop._object_states,
        loop._state_writer,
        loop._investigations,
        clock=loop._clock,
    )
    replay = fresh.run_pass_with_tools(frontier, request)
    assert replay.replayed and replay.status == "completed"
    assert all(item.replayed for item in replay.outcomes)
    assert tuple(item.model_copy(update={"replayed": False}) for item in replay.outcomes) == tuple(
        type(replay.outcomes[0]).model_validate_json(json.dumps(value))
        for value in result["seed_outcomes"]
    )
    no_model.run_learning_pass_with_tools.assert_not_called()


def test_primary_dispatch_failure_survives_secondary_completion_and_worker_receipt_errors(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    loop, frontier, request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, LateFailureModel()
    )
    with (
        patch.object(
            loop, "_finish_native_pass", side_effect=SemanticRunConflict("recovery failed")
        ),
        pytest.raises(PhysicalFailure) as caught,
    ):
        loop.run_pass_with_tools(frontier, request)
    assert "SemanticRunConflict" in str(caught.value.__notes__)
    worker = BackgroundLearningWorker(
        connection_factory, loop, PostgresRetrieval(connection_factory)
    )
    failure = PhysicalFailure("primary dispatch error")
    with (
        patch.object(loop, "run_pass_with_tools", side_effect=failure),
        patch.object(worker, "_connect", side_effect=RuntimeError("receipt read failed")),
        pytest.raises(PhysicalFailure) as caught,
    ):
        worker._run_learning_pass(frontier, request, {})
    assert caught.value is failure and "RuntimeError" in str(failure.__notes__)


def test_exact_known_material_binding_lookup_filter_and_withdrawal_use_fresh_authority(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    from tests.retrieval.conftest import principal

    earlier_snapshot = PostgresRetrieval(connection_factory).freeze_snapshot(
        tenant, principal(tenant), RunId("before-selected-observations")
    )

    class Selected(ScientificModel):
        def discover_learning(self, discovery):
            output = super().discover_learning(discovery)
            first = discovery.frontier_entries[0]
            return output.model_copy(
                update={
                    "seeds": (
                        output.seeds[0].model_copy(
                            update={
                                "source_entry_version_ids": (first.entry_version_id,),
                                "focus_object_ids": (first.object_id,),
                            }
                        ),
                    )
                }
            )

        def run_learning_pass_with_tools(self, discovery, select, prepare, **options):
            question = prepare(select(self.discover_learning(discovery))[0])
            before = question.current()
            issued = {e.entry_version_id for h in before.trajectories for e in h.entries}
            owners = {o.object_id for o in before.owner_candidates}
            outside = next(
                e
                for e in discovery.frontier_entries
                if e.entry_version_id not in issued and e.object_id not in owners
            )
            with pytest.raises(ValueError, match="accessible observed"):
                loop._read_selected_material(
                    request.model_copy(update={"snapshot": earlier_snapshot}),
                    (outside.entry_version_id,),
                )
            # A known read filter is not a provider/owner selection.
            query = {
                "question": before.hypothesis,
                "resolution_need": "A dated comparison",
                "focus_objects": [str(outside.object_id)],
            }
            assert question.lookup_investigations(query).get("status") != "rejected"
            assert (
                question.lookup_investigations({**query, "focus_objects": ["absent-object"]})[
                    "status"
                ]
                == "rejected"
            )
            question.explain("A bounded account remains valid when relevant support is selected.")
            account = question.current().working_explanation
            with connection_factory() as c:
                source, compartments = c.execute(
                    "SELECT e.evidence_id,e.access_compartments FROM evidence.items e "
                    "JOIN semantic_runs.object_local_state_entry_versions s "
                    "ON s.tenant_id=e.tenant_id AND e.evidence_id=ANY(s.basis_evidence_ids) "
                    "WHERE s.entry_version_id=%s LIMIT 1",
                    (outside.entry_version_id,),
                ).fetchone()
                c.execute(
                    "UPDATE evidence.items SET access_compartments=%s WHERE evidence_id=%s",
                    (["withdrawn-selected-support"], source),
                )
            unchanged = question.current()
            with pytest.raises(ValueError, match="accessible observed"):
                question.bind_material((outside.entry_version_id,))
            assert question.current() == unchanged
            with connection_factory() as c:
                c.execute(
                    "UPDATE evidence.items SET access_compartments=%s WHERE evidence_id=%s",
                    (compartments, source),
                )
            question.bind_material((outside.entry_version_id,))
            after = question.current()
            assert {e.entry_version_id for h in after.trajectories for e in h.entries} == (
                issued | {outside.entry_version_id}
            )
            assert after.working_explanation == account and not after.search_rounds
            assert after.owner_candidates == before.owner_candidates  # No provider grant.
            # Already-bound reuse stays a fresh check; it does not write another context.
            with patch.object(loop, "_connect", wraps=loop._connect) as connects:
                question.bind_material((outside.entry_version_id,))
            assert question.current() is after and connects.call_count > 0
            # Revoke again after successful binding: restore is not a cached grant.
            with connection_factory() as c:
                c.execute(
                    "UPDATE evidence.items SET access_compartments=%s WHERE evidence_id=%s",
                    (["withdrawn-selected-support"], source),
                )
            with pytest.raises(SemanticRunConflict, match="no longer authorized"):
                question.authorize_context()
            with connection_factory() as c:
                c.execute(
                    "UPDATE evidence.items SET access_compartments=%s WHERE evidence_id=%s",
                    (compartments, source),
                )
            question.authorize_context()
            question.submit(self.test_learning_hypothesis(question.current()))
            with pytest.raises(SemanticRunConflict, match="closed after submission"):
                question.bind_material((outside.entry_version_id,))

    model = Selected()
    loop, frontier, request = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        model,
        connected=False,
    )
    with patch.object(loop, "_execute_search", side_effect=AssertionError("exact bind searched")):
        assert loop.run_pass_with_tools(frontier, request).status == "completed"
    assert loop.run_pass_with_tools(frontier, request).replayed


def test_completed_input_reuse_checks_once_per_operation_and_invalid_digest_never_grants(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    loop, frontier, request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, ScientificModel()
    )
    loop.run_pass_with_tools(frontier, request)
    reference = loop.completed_input(frontier, request)
    with patch.object(
        loop, "_load_completed_input_digest", wraps=loop._load_completed_input_digest
    ) as load:
        with loop.capabilities.authorization_boundary():
            loop.authorize_completed_input(request.principal, reference)
            loop.authorize_completed_input(request.principal, reference)
            assert load.call_count == 1
            with pytest.raises(PermissionError, match="receipt changed"):
                loop.authorize_completed_input(
                    request.principal, reference.model_copy(update={"context_digest": "0" * 64})
                )
            # A failed nested check invalidates the outer scope too.
            loop.authorize_completed_input(request.principal, reference)
            assert load.call_count == 3
        loop.authorize_completed_input(request.principal, reference)
        assert load.call_count == 4


def test_goal_input_reuse_is_principal_context_and_purpose_scoped_not_outer_learning_scope():
    principal = PrincipalContext(
        tenant_id=TenantId("audit"), principal_id=PrincipalId("reader"), policy_version=1
    )
    loop = PostgresScientificLearningLoop(
        Mock(), Mock(), Mock(), Mock(), Mock(), goal_reader=Mock()
    )
    context = LearningGoalContext(principal=principal)
    with loop.capabilities.authorization_boundary():
        loop._authorize_goal_context(principal, context, completed=True)
        loop._authorize_goal_context(principal, context, completed=True)
        assert loop._goal_reader.authorize_completed.call_count == 1
        loop._authorize_goal_context(principal, context, completed=False)
        assert loop._goal_reader.authorize.call_count == 1
    loop._authorize_goal_context(principal, context, completed=True)
    assert loop._goal_reader.authorize_completed.call_count == 2
