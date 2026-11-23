"""Goal admission and finalization must preserve independent State and exact recovery."""

import pytest

from fyralis.app import compose_runtime
from fyralis.foundation import HandleKind, RunHandle, RunId, TenantId
from fyralis.objects import ObjectKind
from fyralis.retrieval import BootstrapMode, BootstrapRequest
from fyralis.semantic_loop import (
    RunCapability,
    RunMode,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticRunRequest,
    SemanticTurnResponse,
    StateEntryAdd,
    UpdateObjectStateCall,
)
from fyralis.semantic_loop.goals import GoalLookupCall, GoalUpdateCall
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object

CAPABILITIES = frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE, RunCapability.GOAL})


class GoalProvider:
    def __init__(self, *, sibling_state=False, inferred=False, invalid_owner=False):
        self.requests = []
        self.operation = "add"
        self.sibling_state = sibling_state
        self.inferred = inferred
        self.invalid_owner = invalid_owner

    def deliberate(self, request):
        self.requests.append(request)
        owner = next(
            item.handle
            for item in request.context.resolved_objects
            if item.canonical_name == "Rook"
        )
        atlas = next(
            item.handle
            for item in request.context.resolved_objects
            if item.canonical_name == "Atlas"
        )
        if self.operation == "reopen" and not request.goals:
            return SemanticTurnResponse(calls=(GoalLookupCall(owner=owner),))
        source = request.context.trigger.evidence_handle
        assert source is not None
        existing = request.goals[0].handle if request.goals else None
        goal = GoalUpdateCall(
            operation=self.operation,
            owner=(
                RunHandle(kind=HandleKind.OBJECT, token="unissued") if self.invalid_owner else owner
            )
            if self.operation == "add"
            else None,
            goal=None if self.operation == "add" else existing,
            desired_state=(
                "Launch Atlas by October 15, 2026."
                if self.operation == "revise"
                else "Launch Atlas by September 30, 2026."
                if self.operation == "add"
                else None
            ),
            grounded_objects=(owner, atlas) if self.operation in {"add", "revise"} else (),
            basis_evidence=(source,),
            inherit_prior_support=self.operation != "add",
            standing="inferred" if self.inferred else "declared",
            close_reason="achieved" if self.operation == "close" else None,
            reason="Explicit declared pursuit or source-supported lifecycle update.",
        )
        calls = [goal]
        if self.sibling_state:
            calls.insert(
                0,
                UpdateObjectStateCall(
                    object=atlas,
                    add=(
                        StateEntryAdd(
                            dimension="legal launch approval",
                            statement="Atlas legal approval is complete.",
                            basis_evidence_handles=(source,),
                        ),
                    ),
                ),
            )
        return SemanticTurnResponse(calls=tuple(calls))


def prepare(connection_factory, provider):
    app = compose_runtime(
        connection_factory,
        provider,
        normal_write_capabilities=CAPABILITIES,
        semantic_config=SemanticExecutionConfig(max_protocol_corrections=0, max_semantic_repairs=0),
    )
    tenant = TenantId("goal-runtime")
    viewer = principal(tenant)
    owner = register_object(app.objects, tenant, "Rook", "goal-owner", kind=ObjectKind.ORGANIZATION)
    atlas = register_object(app.objects, tenant, "Atlas", "goal-atlas")
    return app, tenant, viewer, owner, atlas


def request_for(app, tenant, viewer, owner, atlas, ordinal, content=None):
    record = commit_evidence(
        app.evidence,
        tenant,
        source="goal-runtime",
        item=f"declaration-{ordinal}",
        content=content
        or "Rook CEO declares launch Atlas by September 30. Atlas legal approval is complete.",
        attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
    )
    bind_objects(app.objects, record, (owner, atlas), viewer)
    context = app.retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId(f"goal-run-{ordinal}"),
            trigger_evidence_id=record.evidence_id,
        ),
    )
    return SemanticRunRequest(
        tenant_id=tenant,
        principal=viewer,
        semantic_run_id=context.snapshot.scope_id,
        mode=RunMode.ASSIMILATE,
        capabilities=CAPABILITIES,
        context=context,
        config=app.config,
    )


@pytest.mark.parametrize("inferred", (False, True))
def test_goal_only_lifecycle_and_exact_replay(connection_factory, inferred):
    provider = GoalProvider(inferred=inferred)
    app, tenant, viewer, owner, atlas = prepare(connection_factory, provider)
    outcomes = []
    for ordinal, (operation, content) in enumerate(
        (
            ("add", "Rook CEO declares launch Atlas by September 30."),
            ("revise", "Rook CEO revises the Atlas launch target to October 15."),
            (
                "close",
                "Rook confirms Atlas launched October 15 "
                "and closes the launch pursuit as achieved.",
            ),
            (
                "reopen",
                "Rook corrects the Atlas launch report: "
                "no launch occurred; the pursuit remains active.",
            ),
        ),
        1,
    ):
        provider.operation = operation
        request = request_for(app, tenant, viewer, owner, atlas, ordinal, content)
        outcome = app.semantic_loop.run(request)
        assert outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES
        assert outcome.goal_receipt is not None
        assert outcome.object_state_receipt is None
        version = outcome.goal_receipt.versions[0]
        assert version.standing == ("inferred" if inferred else "declared")
        assert version.version == ordinal
        assert version.status == ("closed" if operation == "close" else "active")
        replay = app.semantic_loop.run(request)
        assert replay.replayed
        assert replay.goal_receipt == outcome.goal_receipt
        outcomes.append(outcome)
    assert len(provider.requests) == 5
    assert len({outcome.goal_receipt.versions[0].goal_id for outcome in outcomes}) == 1
    assert len(outcomes[-1].goal_receipt.versions[0].supporting_evidence_ids) == 4


def test_invalid_goal_preserves_valid_state_and_replays_rejection(connection_factory):
    provider = GoalProvider(sibling_state=True, invalid_owner=True)
    app, tenant, viewer, owner, atlas = prepare(connection_factory, provider)
    request = request_for(app, tenant, viewer, owner, atlas, 1)
    outcome = app.semantic_loop.run(request)
    assert outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES
    assert outcome.object_state_receipt is not None
    assert outcome.goal_receipt is None
    assert outcome.goal_rejection is not None
    assert outcome.goal_rejection.error_code == "goal_handle_not_issued"
    replay = app.semantic_loop.run(request)
    assert replay.replayed
    assert replay.goal_rejection == outcome.goal_rejection
    assert len(provider.requests) == 1


def test_rejected_goal_only_is_not_successful_processing(connection_factory):
    provider = GoalProvider(invalid_owner=True)
    app, tenant, viewer, owner, atlas = prepare(connection_factory, provider)
    outcome = app.semantic_loop.run(request_for(app, tenant, viewer, owner, atlas, 1))
    assert outcome.disposition == SemanticDisposition.UNRESOLVED_NO_WRITE
    assert outcome.goal_rejection is not None
    assert outcome.goal_receipt is None
    assert outcome.object_state_receipt is None


@pytest.mark.parametrize(
    "persist_first", (False, True), ids=("before-goal-write", "after-goal-write")
)
def test_goal_database_failure_rolls_back_state_and_recovers_without_recalling_provider(
    connection_factory, persist_first
):
    provider = GoalProvider(sibling_state=True)
    app, tenant, viewer, owner, atlas = prepare(connection_factory, provider)
    request = request_for(app, tenant, viewer, owner, atlas, 1)
    store = app.semantic_loop._goal_store

    class FailOnce:
        def __init__(self):
            self.failed = False

        def __getattr__(self, name):
            return getattr(store, name)

        def apply(self, *args, **kwargs):
            if not self.failed:
                self.failed = True
                if persist_first:
                    store.apply(*args, **kwargs)
                raise RuntimeError("injected Goal database failure after State commit")
            return store.apply(*args, **kwargs)

    app.semantic_loop._goal_store = FailOnce()
    with pytest.raises(RuntimeError, match="injected Goal database failure"):
        app.semantic_loop.run(request)
    with connection_factory() as connection:
        state_count = connection.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_effects WHERE tenant_id=%s",
            (str(tenant),),
        ).fetchone()[0]
    assert state_count == 0
    recovered = app.semantic_loop.run(request)
    assert recovered.disposition == SemanticDisposition.COMPLETED_WITH_WRITES
    assert recovered.object_state_receipt is not None
    assert recovered.goal_receipt is not None
    assert len(provider.requests) == 1
    with connection_factory() as connection:
        counts = connection.execute(
            "SELECT (SELECT count(*) FROM semantic_runs.object_local_state_effects "
            "WHERE tenant_id=%s), "
            "(SELECT count(*) FROM semantic_runs.goal_versions WHERE tenant_id=%s)",
            (str(tenant), str(tenant)),
        ).fetchone()
    assert counts == (1, 1)


def test_catalog_concurrency_rejects_goal_after_state_and_replays_durable_rejection(
    connection_factory,
):
    provider = GoalProvider(sibling_state=True)
    app, tenant, viewer, owner, atlas = prepare(connection_factory, provider)
    request = request_for(app, tenant, viewer, owner, atlas, 1)
    competing = request_for(app, tenant, viewer, owner, atlas, 2)
    app.journal.begin_or_load(competing)
    store = app.semantic_loop._goal_store

    class ConcurrentPublication:
        def __init__(self):
            self.published = False

        def __getattr__(self, name):
            return getattr(store, name)

        def apply(self, tenant_id, semantic_run_id, principal, operations, **kwargs):
            if not self.published:
                self.published = True
                competitor = operations[0].model_copy(update={"goal_id": "concurrent-goal"})
                store.apply(
                    tenant_id, competing.semantic_run_id, principal, (competitor,), **kwargs
                )
            return store.apply(tenant_id, semantic_run_id, principal, operations, **kwargs)

    app.semantic_loop._goal_store = ConcurrentPublication()
    result = app.semantic_loop.run(request)
    assert result.disposition == SemanticDisposition.COMPLETED_WITH_WRITES
    assert result.object_state_receipt is not None
    assert result.goal_receipt is None
    assert result.goal_rejection is not None
    assert result.goal_rejection.error_code == "goal_publication_changed"
    replay = app.semantic_loop.run(request)
    assert replay.replayed
    assert replay.goal_rejection == result.goal_rejection
    assert len(provider.requests) == 1
    with connection_factory() as connection:
        rejected = connection.execute(
            "SELECT goal_disposition FROM semantic_runs.runs "
            "WHERE tenant_id=%s AND semantic_run_id=%s",
            (str(tenant), str(request.semantic_run_id)),
        ).fetchone()[0]
        versions = connection.execute(
            "SELECT goal_id FROM semantic_runs.goal_versions WHERE tenant_id=%s",
            (str(tenant),),
        ).fetchall()
    assert rejected["rejection"]["error_code"] == "goal_publication_changed"
    assert rejected["operations"] == []
    assert versions == [("concurrent-goal",)]


def test_inferred_goal_cannot_be_promoted_by_model_revision(connection_factory):
    provider = GoalProvider(inferred=True)
    app, tenant, viewer, owner, atlas = prepare(connection_factory, provider)
    first = app.semantic_loop.run(request_for(app, tenant, viewer, owner, atlas, 1))
    assert first.goal_receipt.versions[0].standing == "inferred"
    provider.operation = "revise"
    provider.inferred = False
    outcome = app.semantic_loop.run(request_for(app, tenant, viewer, owner, atlas, 2))
    assert outcome.goal_receipt is None
    assert outcome.goal_rejection.error_code == "goal_standing_requires_explicit_adoption"
