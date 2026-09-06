from collections.abc import Callable
from datetime import datetime

from psycopg import Connection

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, RunId, TenantId
from fyralis.memory import MemoryLedger
from fyralis.objects import ObjectRegistry
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    ObjectLocalStateRevisionSupportMode,
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    RunCapability,
    RunMode,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticLoop,
    SemanticPhase,
    SemanticRunRequest,
    SemanticTurnRequest,
    SemanticTurnResponse,
    StateEntryAdd,
    StateEntryEpistemicForm,
    StateEntryKeep,
    StateEntryRevision,
    TrustedAdmission,
    UpdateObjectStateCall,
)
from fyralis.semantic_loop.prompts import STATE_ONLY_PROMPT_VERSION, STATE_ONLY_PROTOCOL_VERSION
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object


def test_width_twenty_overclaim_repair_preserves_qualified_report_and_siblings_atomically(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
) -> None:
    """One real PostgreSQL batch, scripted model only; no provider or scale qualification."""
    retrieval = PostgresRetrieval(connection_factory)
    viewer = principal(tenant)
    clock = FrozenClock(instant)
    store = PostgresObjectLocalStateStore(connection_factory, clock=clock)
    journal = PostgresRunJournal(connection_factory, clock=clock)
    atlas = register_object(object_registry, tenant, "Atlas", "origin-integration-atlas")
    native_type = "architecture_decisions.adr.decision"
    routine_type = "issue_tracker.issue.fields.description"
    seed = commit_evidence(
        evidence_ledger,
        tenant,
        source="origin-native",
        item="seed",
        content="Atlas deployment is awaiting approval. Atlas rollback is approved.",
        attributes=(("native_signal_type", native_type),),
    )
    bind_objects(object_registry, seed, (atlas,), viewer)
    seed_context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("origin-integration-seed"),
            trigger_evidence_id=seed.evidence_id,
        ),
    )

    class SeedModel:
        def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
            assert request.phase != SemanticPhase.SEMANTIC_REPAIR
            return SemanticTurnResponse(
                calls=(
                    UpdateObjectStateCall(
                        object=request.context.resolved_objects[0].handle,
                        add=tuple(
                            StateEntryAdd(
                                dimension=dimension,
                                statement=statement,
                                basis_evidence_handles=request.context.trigger.evidence_handles,
                            )
                            for dimension, statement in (
                                ("deployment approval", "Atlas deployment is awaiting approval."),
                                ("rollback approval", "Atlas rollback is approved."),
                            )
                        ),
                    ),
                )
            )

    config = SemanticExecutionConfig(
        prompt_version=STATE_ONLY_PROMPT_VERSION,
        protocol_version=STATE_ONLY_PROTOCOL_VERSION,
    )
    seed_outcome = SemanticLoop(
        SeedModel(),
        retrieval,
        retrieval,
        TrustedAdmission(evidence_ledger, object_registry),
        memory_ledger,
        journal,
        object_state_store=store,
    ).run(
        SemanticRunRequest(
            tenant_id=tenant,
            semantic_run_id=seed_context.snapshot.scope_id,
            principal=viewer,
            mode=RunMode.ASSIMILATE,
            capabilities=frozenset({RunCapability.OBJECT_STATE}),
            context=seed_context,
            config=config,
        )
    )
    assert seed_outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES
    seed_state = store.load_version(tenant, viewer, atlas.object_id, 1)
    assert seed_state is not None
    seed_entries = {entry.dimension: entry for entry in seed_state.active_entries}

    contents = (
        "Atlas deployment approval is granted.",
        "Atlas monitoring is enabled.",
        "Engineering reports Atlas delivery is blocked by the unresolved security review.",
        *(f"Atlas routine synchronization note {ordinal}." for ordinal in range(17)),
    )
    triggers = tuple(
        commit_evidence(
            evidence_ledger,
            tenant,
            source="origin-native" if ordinal < 2 else "origin-routine",
            item=f"batch-{ordinal}",
            content=content,
            attributes=(("native_signal_type", native_type if ordinal < 2 else routine_type),),
        )
        for ordinal, content in enumerate(contents)
    )
    for evidence in triggers:
        bind_objects(object_registry, evidence, (atlas,), viewer)
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("origin-integration-width-twenty"),
            trigger_evidence_ids=tuple(item.evidence_id for item in triggers),
        ),
    )

    class RepairModel:
        requests: list[SemanticTurnRequest]
        original: UpdateObjectStateCall | None = None

        def __init__(self) -> None:
            self.requests = []

        def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
            self.requests.append(request)
            if request.phase == SemanticPhase.SEMANTIC_REPAIR:
                assert request.repair_scope is not None
                assert request.repair_scope.original_ordinals == (1,)
                assert any(
                    "object_state_epistemic_overclaim" in issue.code
                    for issue in request.repair_scope.issues
                )
                # Validation must finish before the one atomic State effect is written.
                assert store.load_version(tenant, viewer, atlas.object_id, 2) is None
                assert store.load_version(tenant, viewer, atlas.object_id, 1) == seed_state
                assert self.original is not None
                return SemanticTurnResponse(
                    calls=(
                        self.original.model_copy(
                            update={
                                "add": (
                                    self.original.add[0],
                                    self.original.add[1].model_copy(
                                        update={
                                            "epistemic_form": (
                                                StateEntryEpistemicForm.ATTRIBUTED_REPORT
                                            ),
                                        }
                                    ),
                                )
                            }
                        ),
                    )
                )

            assert len(request.context.trigger.evidence_handles) == 20
            evidence_handles = {
                item.content: item.handle for item in request.context.visible_evidence
            }
            state = request.object_local_states[0]
            entries = {entry.dimension: entry.entry for entry in state.entries}
            self.original = UpdateObjectStateCall(
                object=state.object_handle,
                add=(
                    StateEntryAdd(
                        dimension="monitoring coverage",
                        statement=contents[1],
                        basis_evidence_handles=(evidence_handles[contents[1]],),
                    ),
                    StateEntryAdd(
                        epistemic_form=StateEntryEpistemicForm.GOVERNING_FACT,
                        dimension="delivery security dependency",
                        statement=contents[2],
                        basis_evidence_handles=(evidence_handles[contents[2]],),
                    ),
                ),
                revise=(
                    StateEntryRevision(
                        entry=entries["deployment approval"],
                        support_mode=ObjectLocalStateRevisionSupportMode.REPLACE,
                        statement=contents[0],
                        basis_evidence_handles=(evidence_handles[contents[0]],),
                    ),
                ),
                keep=(
                    StateEntryKeep(
                        entry=entries["rollback approval"],
                        reason="Atlas rollback approval remains unchanged.",
                    ),
                ),
            )
            return SemanticTurnResponse(calls=(self.original,))

    model = RepairModel()
    outcome = SemanticLoop(
        model,
        retrieval,
        retrieval,
        TrustedAdmission(evidence_ledger, object_registry),
        memory_ledger,
        journal,
        object_state_store=store,
    ).run(
        SemanticRunRequest(
            tenant_id=tenant,
            semantic_run_id=context.snapshot.scope_id,
            principal=viewer,
            mode=RunMode.ASSIMILATE,
            capabilities=frozenset({RunCapability.OBJECT_STATE}),
            context=context,
            config=config,
        )
    )

    assert outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES
    assert len(model.requests) == 2
    assert outcome.semantic_repairs == 1
    assert outcome.object_state_receipt is not None
    assert len(outcome.object_state_receipt.updates) == 1
    final_state = store.load_version(tenant, viewer, atlas.object_id, 2)
    assert final_state is not None
    entries = {entry.dimension: entry for entry in final_state.active_entries}
    assert set(entries) == {
        "deployment approval",
        "rollback approval",
        "monitoring coverage",
        "delivery security dependency",
    }
    assert entries["delivery security dependency"].statement == "Attributed report: " + contents[2]
    assert entries["delivery security dependency"].basis_evidence_ids == (triggers[2].evidence_id,)
    assert entries["deployment approval"].statement == contents[0]
    assert entries["deployment approval"].entry_version == 2
    assert entries["rollback approval"] == seed_entries["rollback approval"]
    assert entries["monitoring coverage"].statement == contents[1]
    assert entries["monitoring coverage"].basis_evidence_ids == (triggers[1].evidence_id,)
    assert store.load_version(tenant, viewer, atlas.object_id, 3) is None
