import pytest

from fyralis.foundation import RunId
from fyralis.retrieval import BootstrapMode, BootstrapRequest
from fyralis.semantic_loop import (
    SemanticDisposition,
    SemanticTurnResponse,
    StateEntryAdd,
    UpdateObjectStateCall,
)
from fyralis.semantic_loop.goal_adoption import (
    GoalAdoptionSelection,
    ReviewedGoalDuplicate,
    adopt_reviewed_goal_duplicates,
)
from fyralis.semantic_loop.goals import GoalStoreConflict
from tests.goals.test_goal_runtime import GoalProvider, prepare, request_for


@pytest.fixture
def adoption(connection_factory):
    class SeedProvider(GoalProvider):
        def deliberate(self, request):
            response = super().deliberate(request)
            atlas = next(
                o.handle for o in request.context.resolved_objects if o.canonical_name == "Atlas"
            )
            return SemanticTurnResponse(
                calls=(
                    *response.calls,
                    UpdateObjectStateCall(
                        object=atlas,
                        add=(
                            StateEntryAdd(
                                dimension="current launch target",
                                statement="Rook pursues launch of Atlas by September 30.",
                                basis_evidence_handles=request.context.trigger.evidence_handles,
                            ),
                            StateEntryAdd(
                                dimension="launch forecast",
                                statement="Atlas launch is forecast for October 7.",
                                basis_evidence_handles=request.context.trigger.evidence_handles,
                            ),
                        ),
                    ),
                )
            )

    provider = SeedProvider()
    app, tenant, viewer, owner, atlas = prepare(connection_factory, provider)
    initial = request_for(
        app,
        tenant,
        viewer,
        owner,
        atlas,
        0,
        "Rook CEO declares launch Atlas by September 30. Atlas launch is forecast for October 7.",
    )
    seed = app.semantic_loop.run(initial)
    assert seed.disposition == SemanticDisposition.COMPLETED_WITH_WRITES
    goal = seed.goal_receipt.versions[0]
    state = app.object_states.load_version(tenant, viewer, atlas.object_id, 1)
    target = next(e for e in state.active_entries if e.dimension == "current launch target")
    selection = GoalAdoptionSelection(
        goal_id=goal.goal_id,
        expected_goal_version_id=goal.version_id,
        duplicates=(
            ReviewedGoalDuplicate(
                object_id=atlas.object_id,
                state_version=state.state_version,
                entry_version_id=target.entry_version_id,
                redundant_current_target_only=True,
                reason="Goal represents this target; the independent forecast remains.",
            ),
        ),
    )
    context = app.retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("reviewed-adoption"),
            trigger_evidence_id=target.full_support_evidence_ids[0],
        ),
    )
    request = initial.model_copy(
        update={"context": context, "semantic_run_id": context.snapshot.scope_id}
    )

    def apply(selected=selection, req=request):
        return adopt_reviewed_goal_duplicates(
            runtime=app.semantic_loop,
            goals=app.goals,
            states=app.object_states,
            evidence=app.retrieval,
            request=req,
            selection=selected,
        )

    return app, tenant, viewer, atlas, state, selection, request, provider, apply


def test_reviewed_adoption_preserves_forecast_history_and_exact_replay(adoption):
    app, tenant, viewer, atlas, original, selection, _request, provider, apply = adoption
    result = apply()
    assert result.disposition == SemanticDisposition.COMPLETED_WITH_WRITES
    assert result.goal_receipt is None
    assert len(provider.requests) == 1
    current = app.object_states.load_version(tenant, viewer, atlas.object_id, 2)
    assert [entry.dimension for entry in current.active_entries] == ["launch forecast"]
    history = app.object_states.load_version(
        tenant, viewer, atlas.object_id, original.state_version
    )
    assert history.active_entries == original.active_entries
    replay = apply()
    assert replay.replayed and replay.object_state_receipt == result.object_state_receipt
    assert len(provider.requests) == 1
    changed = selection.model_copy(
        update={
            "duplicates": (selection.duplicates[0].model_copy(update={"reason": "Changed review"}),)
        }
    )
    from fyralis.semantic_loop.errors import SemanticRunConflict

    with pytest.raises(SemanticRunConflict):
        apply(changed)


def test_reviewed_adoption_rejects_changed_goal_or_wrong_entry_without_closing(adoption):
    app, tenant, viewer, atlas, original, selection, request, _, apply = adoption
    with pytest.raises(GoalStoreConflict, match="Goal version"):
        apply(selection.model_copy(update={"expected_goal_version_id": "not-current"}))
    bad_entry = selection.duplicates[0].model_copy(update={"entry_version_id": "missing"})
    with pytest.raises(GoalStoreConflict, match="State version"):
        apply(selection.model_copy(update={"duplicates": (bad_entry,)}))
    current = (
        app.object_states.load(tenant, viewer, request.context.snapshot, (atlas.object_id,))
        .targets[0]
        .current
    )
    assert current == original


def test_reviewed_adoption_rechecks_access_before_terminal_replay(adoption, monkeypatch):
    from fyralis.retrieval import RetrievalHandleError

    app, _, _, _, _, _, _, _, apply = adoption
    apply()
    calls = []

    def revoked(*args, **kwargs):
        calls.append(args)
        raise RetrievalHandleError("exact Evidence hydration is incomplete or unauthorized")

    monkeypatch.setattr(app.retrieval, "hydrate_evidence", revoked)
    with pytest.raises(RetrievalHandleError, match="unauthorized"):
        apply()
    assert len(calls) == 1


def test_reviewed_adoption_rejects_changed_principal_scope(adoption):
    app, tenant, viewer, atlas, original, _, request, _, apply = adoption
    changed = viewer.model_copy(update={"policy_version": viewer.policy_version + 1})
    with pytest.raises(GoalStoreConflict, match="scope"):
        apply(req=request.model_copy(update={"principal": changed}))
    assert (
        app.object_states.load_version(tenant, viewer, atlas.object_id, original.state_version)
        == original
    )


@pytest.mark.parametrize("change", ("version", "private_support"))
def test_reviewed_adoption_rechecks_goal_after_state_context(adoption, monkeypatch, change):
    from contextlib import contextmanager

    from fyralis.semantic_loop.goals import GoalOperation
    from tests.retrieval.conftest import bind_objects, commit_evidence
    from tests.support.semantic_loop_object_states import _start_run

    app, tenant, viewer, atlas, original, selection, request, _, apply = adoption
    before = app.goals.load(
        tenant, viewer, request.context.snapshot, goal_ids=(selection.goal_id,)
    ).goals[0]
    original_conversation = app.semantic_loop.conversation

    @contextmanager
    def conversation_with_goal_drift(*args, **kwargs):
        with original_conversation(*args, **kwargs) as conversation:
            assert conversation.turn is not None
            fields = before.model_dump(include=set(GoalOperation.model_fields))
            fields.update(
                operation="revise",
                ordinal=1,
                expected_version=before.version,
                desired_state="Revised independently during adoption.",
            )
            publisher = viewer
            if change == "private_support":
                publisher = viewer.model_copy(update={"compartments": frozenset({"restricted"})})
                source = commit_evidence(
                    app.evidence,
                    tenant,
                    source="adoption-private",
                    item="revision",
                    content="Rook revises the Atlas target privately.",
                    compartments=frozenset({"restricted"}),
                )
                objects = tuple(
                    app.objects.get(tenant, oid, publisher) for oid in before.grounded_object_ids
                )
                bind_objects(app.objects, source, objects, publisher)
                fields.update(
                    operation_evidence_ids=(source.evidence_id,),
                    supporting_evidence_ids=(source.evidence_id,),
                )
            else:
                source = app.evidence.get(tenant, before.supporting_evidence_ids[0], publisher)
            drift = _start_run(
                app.retrieval, app.journal, tenant, publisher, source, "adoption-goal-drift"
            )
            fields["access_scope_digest"] = drift.snapshot.access_scope_digest
            app.goals.apply(
                tenant,
                RunId("adoption-goal-drift"),
                publisher,
                (GoalOperation(**fields),),
                expected_publication_sequence=before.publication_sequence,
            )
            yield conversation

    monkeypatch.setattr(app.semantic_loop, "conversation", conversation_with_goal_drift)
    with pytest.raises(GoalStoreConflict, match="before State retirement"):
        apply()
    assert app.object_states.load_version(tenant, viewer, atlas.object_id, 2) is None
    assert app.object_states.load_version(tenant, viewer, atlas.object_id, 1) == original
