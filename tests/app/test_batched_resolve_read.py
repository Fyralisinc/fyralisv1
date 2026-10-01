"""Tentative identity/context is read early but remains an atomic final publication."""

import json
from threading import Barrier

import pytest

from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.providers import IdentityWireBatchDecisions
from fyralis.semantic_loop import RunCapability
from tests.app.test_atomic_joint_validator import SOURCE, AtomicProposalModel
from tests.support.app_shared_identity_batch import CONFIG, counts, staged


@pytest.mark.parametrize("interrupt", [False, True])
def test_prepared_identity_is_rolled_back_until_final_publication(
    connection_factory, tenant, monkeypatch, interrupt
):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    before = counts(connection_factory)
    reads = []
    prepare = app.semantic_loop._preview_identity_state

    def counted(request):
        reads.append(True)
        return prepare(request)

    monkeypatch.setattr(app.semantic_loop, "_preview_identity_state", counted)

    class Model(AtomicProposalModel):
        supports_batched_identity_context = True

        def propose_atomic_joint_batch(self, *args, **kwargs):
            proposal = super().propose_atomic_joint_batch(*args, **kwargs)
            before_preview = counts(connection_factory)
            result, turn = kwargs["resolve_and_read"](
                IdentityWireBatchDecisions.model_validate_json(
                    json.dumps(proposal["identity_batch"])
                )
            )
            assert result == {"status": "prepared", "published": False}
            assert turn is not None
            assert counts(connection_factory) == before_preview
            self.prepared_reads = len(reads)
            if interrupt:
                raise RuntimeError("stop after preview")
            proposal["identity_batch"] = None
            return proposal

    model = Model()
    if interrupt:
        with pytest.raises(RuntimeError, match="stop after preview"):
            SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, ids)
        assert counts(connection_factory) == before
    else:
        result = SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, ids)
        assert result.acknowledged
        assert len(reads) == model.prepared_reads  # no final reconstruction
        assert result.batch.terminal_outcome.object_state_receipt is not None
        assert result.batch.terminal_outcome.goal_receipt is not None


def test_parallel_candidate_reads_share_snapshot(connection_factory, tenant):
    app, _ids, _viewer = staged(connection_factory, tenant, (SOURCE,))
    barrier = Barrier(2)

    def operation():
        with app.connect() as c:
            snapshot = c.execute("SELECT pg_current_snapshot()::text").fetchone()[0]
            barrier.wait(timeout=5)
            assert c.execute("SHOW transaction_read_only").fetchone()[0] == "on"
            return snapshot

    results = app.database_scope.parallel_reads([operation, operation])
    assert results[0] == results[1]


def test_stamp_detects_same_count_update_and_rollback(connection_factory, tenant):
    app, _ids, _viewer = staged(connection_factory, tenant, (SOURCE,))
    with app.database_scope.publication(repeatable_read=True):
        before = app.database_scope.canonical_read_stamp(str(tenant))
    with connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET content=content WHERE tenant_id=%s",
            (str(tenant),),
        )
    with app.database_scope.publication(repeatable_read=True):
        after = app.database_scope.canonical_read_stamp(str(tenant))
    assert before != after


@pytest.mark.parametrize("change", ["identity", "canonical"])
def test_changed_inputs_refresh_instead_of_reusing(connection_factory, tenant, monkeypatch, change):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    reads = []
    prepare = app.semantic_loop._preview_identity_state

    def counted(request):
        reads.append(True)
        return prepare(request)

    monkeypatch.setattr(app.semantic_loop, "_preview_identity_state", counted)

    class Model(AtomicProposalModel):
        supports_batched_identity_context = True

        def propose_atomic_joint_batch(self, *args, **kwargs):
            proposal = super().propose_atomic_joint_batch(*args, **kwargs)
            _result, turn = kwargs["resolve_and_read"](
                IdentityWireBatchDecisions.model_validate_json(
                    json.dumps(proposal["identity_batch"])
                )
            )
            assert turn is not None
            self.prepared_reads = len(reads)
            if change == "identity":
                proposal["identity_batch"]["sources"][0]["decisions"]["proposals"][0]["reason"] = (
                    "Explicitly introduced continuing project."
                )
            else:
                with connection_factory() as c:
                    c.execute(
                        "UPDATE evidence.items SET content=content WHERE tenant_id=%s",
                        (str(tenant),),
                    )
                proposal["identity_batch"] = None
            return proposal

    model = Model()
    assert SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, ids).acknowledged
    assert len(reads) == model.prepared_reads + 1


def test_multiple_objects_share_one_preparation(connection_factory, tenant, monkeypatch):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE + " Project Beacon is a separate continuing project.",),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    reads = []
    prepare = app.semantic_loop._preview_identity_state

    def counted(request):
        reads.append(True)
        return prepare(request)

    monkeypatch.setattr(app.semantic_loop, "_preview_identity_state", counted)

    class Model(AtomicProposalModel):
        supports_batched_identity_context = True

        def propose_atomic_joint_batch(self, *args, **kwargs):
            proposal = super().propose_atomic_joint_batch(*args, **kwargs)
            proposals = proposal["identity_batch"]["sources"][0]["decisions"]["proposals"]
            proposals.append(
                {
                    **proposals[0],
                    "decision_key": "I2",
                    "local_id": "N2",
                    "subject": "Project Beacon",
                    "name": "Project Beacon",
                }
            )
            before = len(reads)
            result, _turn = kwargs["resolve_and_read"](
                IdentityWireBatchDecisions.model_validate_json(
                    json.dumps(proposal["identity_batch"])
                )
            )
            assert result["status"] == "prepared"
            assert len(reads) == before + 1
            assert counts(connection_factory)[0] == 0
            proposal["identity_batch"] = None
            return proposal

    assert SharedIdentityBatchRunner(app, Model(), CONFIG).run(viewer, ids).acknowledged
    assert counts(connection_factory)[0] == 2


@pytest.mark.parametrize("goal_read", [False, True])
def test_prepared_batch_can_recover_without_cached_authorization(
    connection_factory, tenant, goal_read
):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )

    class Model(AtomicProposalModel):
        supports_batched_identity_context = True
        supports_goal_lookup = True

        def propose_atomic_joint_batch(self, *args, **kwargs):
            proposal = super().propose_atomic_joint_batch(*args, **kwargs)
            _, turn = kwargs["resolve_and_read"](
                IdentityWireBatchDecisions.model_validate_json(
                    json.dumps(proposal["identity_batch"])
                )
            )
            if goal_read:
                from fyralis.semantic_loop.goals import GoalLookupCall

                owner = next(
                    o.handle
                    for o in turn.context.resolved_objects
                    if o.canonical_name == "Project Lantern"
                )
                kwargs["lookup_goals"](GoalLookupCall(owner=owner, limit=1).model_dump(mode="json"))
            proposal["identity_batch"] = None
            return proposal

    model = Model()

    def fault(stage):
        if stage == "after_state_commit":
            raise RuntimeError("injected commit failure")

    with pytest.raises(RuntimeError, match="injected commit failure"):
        SharedIdentityBatchRunner(app, model, CONFIG, fault=fault).run(viewer, ids)
    assert counts(connection_factory)[0] == 0
    assert SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, ids).acknowledged
    assert model.calls == 1


def test_existing_object_resolution_prepares_its_state_before_final_answer(
    connection_factory, tenant, monkeypatch
):
    from tests.retrieval.conftest import register_object

    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    register_object(app.objects, tenant, "Project Lantern", "existing-project")
    reads = []
    prepare = app.semantic_loop._preview_identity_state

    def counted(request):
        reads.append(True)
        return prepare(request)

    monkeypatch.setattr(app.semantic_loop, "_preview_identity_state", counted)

    class Model(AtomicProposalModel):
        supports_batched_identity_context = True

        def propose_atomic_joint_batch(self, request, sources, *args, **kwargs):
            proposal = super().propose_atomic_joint_batch(request, sources, *args, **kwargs)
            link = sources[0]["candidate_links"][0]
            row = proposal["identity_batch"]["sources"][0]["decisions"]["proposals"][0]
            row.update(
                action="match", targets=[link["selector"]], local_id=None, name=None, kind=None
            )
            result, turn = kwargs["resolve_and_read"](
                IdentityWireBatchDecisions.model_validate_json(
                    json.dumps(proposal["identity_batch"])
                )
            )
            assert result["status"] == "prepared"
            assert turn.object_state_target_handles
            self.prepared_reads = len(reads)
            proposal["response"]["objects"][0]["object"] = link["object"]
            goal = proposal["response"]["goal_updates"][0]
            goal["owner"] = link["object"]
            goal["grounded_objects"] = [link["object"]]
            proposal["identity_batch"] = None
            return proposal

    model = Model()
    assert SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, ids).acknowledged
    assert len(reads) == model.prepared_reads
    assert counts(connection_factory)[0] == 1


@pytest.mark.parametrize("goal_read", [False, True])
def test_revocation_after_preview_blocks_publication(connection_factory, tenant, goal_read):
    from datetime import UTC, datetime

    from fyralis.connectors import normalize_document
    from fyralis.foundation import SourceInstanceId
    from fyralis.retrieval import RetrievalStaleSnapshot
    from tests.support.retrieval_document_retrieval import _entitlement, _ledger, _occurrence

    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    ledger = _ledger(connection_factory, tenant)
    ledger.append_document_revision(
        normalize_document(_occurrence(tenant, _entitlement(str(viewer.principal_id)))),
        "initial-doc",
    )

    class Model(AtomicProposalModel):
        supports_batched_identity_context = True
        supports_goal_lookup = True

        def propose_atomic_joint_batch(self, *args, **kwargs):
            proposal = super().propose_atomic_joint_batch(*args, **kwargs)
            result, _turn = kwargs["resolve_and_read"](
                IdentityWireBatchDecisions.model_validate_json(
                    json.dumps(proposal["identity_batch"])
                )
            )
            assert result["status"] == "prepared"
            ledger.append_document_entitlement(
                tenant,
                SourceInstanceId("knowledge-docs"),
                "annual-plan",
                _entitlement("other-reader", observed_at=datetime(2026, 8, 13, tzinfo=UTC)),
                "revoke-after-preview",
            )
            if goal_read:
                from fyralis.semantic_loop.goals import GoalLookupCall

                owner = next(
                    o.handle
                    for o in _turn.context.resolved_objects
                    if o.canonical_name == "Project Lantern"
                )
                kwargs["lookup_goals"](GoalLookupCall(owner=owner, limit=1).model_dump(mode="json"))
            proposal["identity_batch"] = None
            return proposal

    with pytest.raises(RetrievalStaleSnapshot, match="entitlement version changed"):
        SharedIdentityBatchRunner(app, Model(), CONFIG).run(viewer, ids)
    assert counts(connection_factory)[0] == 0


def test_early_resolution_exposes_missing_state_before_final_proposal(
    connection_factory, tenant, monkeypatch
):
    from fyralis.app.shared_identity_batch import _BatchSession
    from fyralis.providers import IdentityBatchLookup
    from fyralis.semantic_loop import reconciliation_request

    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE, "Project Lantern's delivery milestone is August 9."),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    assert (
        SharedIdentityBatchRunner(app, AtomicProposalModel(), CONFIG)
        .run(viewer, ids[:1])
        .acknowledged
    )
    original = _BatchSession.turn

    def hide_initial(self):
        turn = original(self)
        if self.app.database_scope.in_publication:
            return turn
        return turn.model_copy(
            update={
                "object_local_states": tuple(
                    o.model_copy(update={"entries": ()}) for o in turn.object_local_states
                ),
                "required_state_review_entry_handles": (),
            }
        )

    monkeypatch.setattr(_BatchSession, "turn", hide_initial)

    class Model(AtomicProposalModel):
        supports_batched_identity_context = True

        def propose_atomic_joint_batch(self, request, sources, search, lookup, current, **kwargs):
            assert all(
                not o.beliefs
                for o in reconciliation_request(request, identity_pending=True).objects
            )
            # Real candidate reads execute concurrently, then one resolved context is prepared.
            lookup(
                IdentityBatchLookup.model_validate_json(
                    json.dumps(
                        {
                            "sources": [
                                {
                                    "source": "S1",
                                    "names": ["Project Lantern", "Nonexistent Project"],
                                }
                            ]
                        }
                    )
                )
            )
            proposal = super().propose_atomic_joint_batch(
                request, sources, search, lookup, current, **kwargs
            )
            link = sources[0]["candidate_links"][0]
            choice = proposal["identity_batch"]["sources"][0]["decisions"]["proposals"][0]
            choice.update(
                action="match", targets=[link["selector"]], local_id=None, name=None, kind=None
            )
            result, turn = kwargs["resolve_and_read"](
                IdentityWireBatchDecisions.model_validate_json(
                    json.dumps(proposal["identity_batch"])
                )
            )
            assert result["status"] == "prepared"
            context = reconciliation_request(turn)
            owner = next(o for o in context.objects if o.beliefs)
            assert context.goals
            belief = proposal["response"]["objects"][0]["beliefs"][0]
            belief.update(
                belief=owner.beliefs[0].belief.token,
                stable_question=None,
                current_answer="Project Lantern's delivery milestone is August 9.",
            )
            proposal["response"]["objects"][0]["object"] = owner.object.token
            proposal["response"]["goal_updates"] = []
            proposal["identity_batch"] = None
            return proposal

    model = Model()
    assert SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, ids[1:]).acknowledged
    assert model.calls == 1


@pytest.mark.parametrize(
    "change", ["none", "canonical_before", "canonical_after", "invalid_query", "save_failure"]
)
def test_goal_reads_preserve_resolution_until_a_real_change(
    connection_factory, tenant, monkeypatch, change
):
    from fyralis.app.shared_identity_batch import _BatchSession
    from fyralis.semantic_loop.goals import GoalLookupCall

    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    reads = []
    prepare = app.semantic_loop._preview_identity_state

    def counted(request):
        reads.append(True)
        return prepare(request)

    monkeypatch.setattr(app.semantic_loop, "_preview_identity_state", counted)
    real_save = _BatchSession.save_recovery
    fail_save = [False]

    def saving(session):
        if fail_save[0] and not app.database_scope.in_publication:
            raise RuntimeError("receipt unavailable")
        return real_save(session)

    monkeypatch.setattr(_BatchSession, "save_recovery", saving)

    def change_canonical():
        with connection_factory() as c:
            c.execute(
                "UPDATE evidence.items SET content=content WHERE tenant_id=%s", (str(tenant),)
            )

    class Model(AtomicProposalModel):
        supports_batched_identity_context = True
        supports_goal_lookup = True

        def propose_atomic_joint_batch(self, *args, **kwargs):
            proposal = super().propose_atomic_joint_batch(*args, **kwargs)
            _, turn = kwargs["resolve_and_read"](
                IdentityWireBatchDecisions.model_validate_json(
                    json.dumps(proposal["identity_batch"])
                )
            )
            owner = next(
                o.handle
                for o in turn.context.resolved_objects
                if o.canonical_name == "Project Lantern"
            )
            query = GoalLookupCall(owner=owner, limit=1).model_dump(mode="json")
            before = len(reads)
            if change == "canonical_before":
                change_canonical()
            if change == "invalid_query":
                with pytest.raises(ValueError):
                    kwargs["lookup_goals"]({"queries": []})
            if change == "save_failure":
                fail_save[0] = True
                with pytest.raises(RuntimeError, match="receipt unavailable"):
                    kwargs["lookup_goals"](query)
                fail_save[0] = False
            for n in range(3):
                kwargs["lookup_goals"]({"queries": [query, query]} if n == 1 else query)
                assert counts(connection_factory)[0] == 0
            assert len(reads) == before + (1 if change == "canonical_before" else 0)
            self.reads_before_publication = len(reads)
            if change == "canonical_after":
                change_canonical()
            proposal["identity_batch"] = None
            return proposal

    model = Model()
    result = SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, ids)
    assert result.batch.status.value == "complete"
    assert len(reads) == model.reads_before_publication + (change == "canonical_after")
    assert result.batch.terminal_outcome.object_state_receipt is not None
    assert result.batch.terminal_outcome.goal_receipt is not None
