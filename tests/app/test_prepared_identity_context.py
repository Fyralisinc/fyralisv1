"""Native transaction-bound reuse; semantic choices are scripted, never model-generated."""

import copy

import pytest

from fyralis.foundation import ObjectId
from fyralis.semantic_loop import (
    NoChangeCall,
    RunCapability,
    RunMode,
    SemanticRunConflict,
    SemanticTurnResponse,
)
from tests.app.test_atomic_joint_validator import SOURCE, AtomicProposalModel
from tests.support.app_shared_identity_batch import CONFIG, staged
from tests.support.semantic_loop_runtime_loop import _run_request, _seed_assimilation


def native_request(connection_factory, tenant, run_id):
    app, _, _ = staged(connection_factory, tenant, ())
    context, viewer, _ = _seed_assimilation(
        app.retrieval, app.evidence, app.objects, tenant, run_id=run_id
    )
    return app, _run_request(tenant, viewer, context)


def no_change():
    return SemanticTurnResponse(calls=(NoChangeCall(reason="No further change is supported."),))


def test_prepared_turn_matches_fresh_and_only_accepts_exact_current_request(
    connection_factory,
    tenant,
):
    app, request = native_request(connection_factory, tenant, "prepared-exact")
    loop = app.semantic_loop
    with app.database_scope.publication(repeatable_read=True):
        prepared = loop.prepare_identity_context(request)
        request = prepared.request
        assert prepared.turn == loop.preview_identity_turn(
            request, retain_issued_state_entries=True
        )
        assert loop.validate_prepared_identity_proposal(prepared, no_change()) == ()
        variants = (
            request.model_copy(update={"mode": RunMode.RECONCILE}),
            request.model_copy(
                update={"principal": request.principal.model_copy(update={"policy_version": 2})}
            ),
            request.model_copy(update={"capabilities": frozenset()}),
            request.model_copy(update={"direct_state_object_ids": (ObjectId("another-root"),)}),
            request.model_copy(update={"prior_inquiry_lookup_ids": ("new-inquiry",)}),
            request.model_copy(
                update={"config": request.config.model_copy(update={"max_search_rounds": 1})}
            ),
            request.model_copy(
                update={
                    "context": request.context.model_copy(
                        update={
                            "snapshot": request.context.snapshot.model_copy(
                                update={
                                    "evidence_cutoff_sequence": request.context.snapshot.evidence_cutoff_sequence
                                    + 1
                                }
                            )
                        }
                    )
                }
            ),
        )
        for changed in variants:
            with (
                pytest.raises(SemanticRunConflict, match="prepared_context_scope_changed"),
                loop.conversation(changed, prepared=prepared),
            ):
                pytest.fail("changed request reached a canonical conversation")
        # Refusal must not poison the valid handoff.
        assert loop.validate_prepared_identity_proposal(prepared, no_change()) == ()


@pytest.mark.parametrize("rollback_kind", ["publication", "borrowed_connection"])
def test_savepoint_rollback_invalidates_and_fresh_preparation_continues(
    connection_factory,
    tenant,
    rollback_kind,
):
    app, request = native_request(connection_factory, tenant, "prepared-rollback")
    loop = app.semantic_loop
    with app.database_scope.publication(repeatable_read=True):
        prepared = loop.prepare_identity_context(request)
        with pytest.raises(RuntimeError, match="scripted rollback"):
            context = (
                app.database_scope.publication()
                if rollback_kind == "publication"
                else app.database_scope.connect()
            )
            with context:
                raise RuntimeError("scripted rollback")
        with pytest.raises(SemanticRunConflict, match="prepared_context_scope_changed"):
            loop.validate_prepared_identity_proposal(prepared, no_change())
        fresh = loop.prepare_identity_context(prepared.request)
        assert fresh.turn == prepared.turn
        assert fresh.transaction is not prepared.transaction
        assert loop.validate_prepared_identity_proposal(fresh, no_change()) == ()
    with pytest.raises(SemanticRunConflict, match="prepared_context_scope_changed"):
        loop.validate_prepared_identity_proposal(fresh, no_change())
    with (
        app.database_scope.publication(),
        pytest.raises(SemanticRunConflict, match="prepared_context_scope_changed"),
    ):
        loop.validate_prepared_identity_proposal(fresh, no_change())


def test_new_journal_reuses_one_preparation_without_mutating_the_handoff(
    connection_factory,
    tenant,
    monkeypatch,
):
    app, request = native_request(connection_factory, tenant, "prepared-new-journal")
    loop = app.semantic_loop
    preview = loop._preview_identity_state
    copies = []
    reads = []

    def counted(request):
        reads.append(request)
        return preview(request)

    copy_state = loop._copy_prepared_state

    def copied(prepared):
        value = copy_state(prepared)
        copies.append(value)
        assert value is not prepared.state
        assert value.searches is not prepared.state.searches
        assert value.search_digests is not prepared.state.search_digests
        return value

    monkeypatch.setattr(loop, "_preview_identity_state", counted)
    monkeypatch.setattr(loop, "_copy_prepared_state", copied)
    with app.database_scope.publication(repeatable_read=True):
        prepared = loop.prepare_identity_context(request)
        assert loop.validate_prepared_identity_proposal(prepared, no_change()) == ()
        original = copy.deepcopy(prepared.state)
        with loop.conversation(prepared.request, prepared=prepared) as conversation:
            assert conversation.turn is not None
            conversation.accept(no_change())
            assert conversation.turn is None
            assert conversation.outcome.error_code is None
        assert len(reads) == len(copies) == 1
        assert prepared.state == original
    # Saved canonical readback does not need another author or a prepared handoff.
    with loop.conversation(prepared.request) as replay:
        assert replay.turn is None
        assert replay.outcome.replayed


@pytest.mark.parametrize("changed_response", [False, True])
def test_admitted_plan_is_reused_only_for_the_exact_validated_calls(
    connection_factory,
    tenant,
    monkeypatch,
    changed_response,
):
    app, request = native_request(connection_factory, tenant, "prepared-exact-calls")
    loop = app.semantic_loop
    prepare_finalization = loop._prepare_finalization
    admitted_calls = []

    def counted(request, state, turn, calls):
        admitted_calls.append(calls)
        return prepare_finalization(request, state, turn, calls)

    monkeypatch.setattr(loop, "_prepare_finalization", counted)
    validated = no_change()
    submitted = (
        SemanticTurnResponse(calls=(NoChangeCall(reason="A distinct supported final decision."),))
        if changed_response
        else validated
    )
    with app.database_scope.publication(repeatable_read=True):
        prepared = loop.prepare_identity_context(request)
        assert loop.validate_prepared_identity_proposal(prepared, validated) == ()
        with loop.conversation(prepared.request, prepared=prepared) as conversation:
            assert conversation.turn is not None
            conversation.accept(submitted)
            assert conversation.turn is None
            assert conversation.outcome.no_change.reason == submitted.calls[0].reason
    assert admitted_calls == (
        [validated.calls, submitted.calls] if changed_response else [validated.calls]
    )


def test_recovered_journal_reconstructs_its_saved_context_instead_of_using_handoff(
    connection_factory,
    tenant,
    monkeypatch,
):
    app, request = native_request(connection_factory, tenant, "prepared-recovered-journal")
    loop = app.semantic_loop
    with app.database_scope.publication(repeatable_read=True):
        prepared = loop.prepare_identity_context(request)
        app.journal.begin_or_load(prepared.request)
        with app.journal.claim(prepared.request) as lease:
            app.journal.record_object_state_context(
                prepared.request, lease, prepared.state.object_state_snapshot
            )

        def forbidden(_):
            pytest.fail("saved journal must not consume fresh prepared working state")

        monkeypatch.setattr(loop, "_copy_prepared_state", forbidden)
        with loop.conversation(prepared.request, prepared=prepared) as recovered:
            assert recovered.turn is not None
            recovered.accept(no_change())
            assert recovered.turn is None
            assert recovered.outcome.error_code is None


def test_inflight_journal_keeps_indeterminate_outcome_instead_of_consuming_handoff(
    connection_factory,
    tenant,
    monkeypatch,
):
    app, request = native_request(connection_factory, tenant, "prepared-inflight-journal")
    loop = app.semantic_loop
    with app.database_scope.publication(repeatable_read=True):
        prepared = loop.prepare_identity_context(request)
        app.journal.begin_or_load(prepared.request)
        with app.journal.claim(prepared.request) as lease:
            app.journal.begin_attempt(prepared.request, lease, prepared.turn)

        def forbidden(_):
            pytest.fail("indeterminate journal must not consume a fresh prepared handoff")

        monkeypatch.setattr(loop, "_copy_prepared_state", forbidden)
        with loop.conversation(prepared.request, prepared=prepared) as recovered:
            assert recovered.turn is None
            assert recovered.outcome.error_code == "provider_call_indeterminate"
            assert recovered.outcome.semantic_calls == 1


def test_atomic_stage_and_publication_hydrate_at_most_once_and_preserve_native_replay(
    connection_factory,
    tenant,
    monkeypatch,
):
    from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner

    app, sources, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    preview = app.semantic_loop._preview_identity_state
    hydration = []

    def counted(request):
        hydration.append(request)
        return preview(request)

    monkeypatch.setattr(app.semantic_loop, "_preview_identity_state", counted)

    class Model(AtomicProposalModel):
        supports_atomic_joint_staging = True

        def propose_atomic_joint_batch(self, *args, **kwargs):
            proposal = super().propose_atomic_joint_batch(*args, **kwargs)
            start = len(hydration)
            assert kwargs["validate_atomic_joint"](proposal) is None
            # Cheap unpublished validation does not hydrate State or rehearse
            # the canonical writer. Identity/State authority is checked at publication.
            assert len(hydration) - start == 0
            return proposal

    model = Model()
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    admit = runner._admit_atomic_native
    admissions = []

    def counted_admit(*args, **kwargs):
        start = len(hydration)
        try:
            return admit(*args, **kwargs)
        finally:
            admissions.append(len(hydration) - start)

    monkeypatch.setattr(runner, "_admit_atomic_native", counted_admit)
    assert runner.run(viewer, sources).acknowledged
    assert admissions == [0]  # One actual publication, with no discarded writer rehearsal.
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
        ).fetchone() == (1,)
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.goal_versions"
        ).fetchone() == (1,)
    assert runner.run(viewer, sources).replayed
    assert model.calls == 1
