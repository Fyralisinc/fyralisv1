from collections.abc import Callable
from datetime import datetime

from psycopg import Connection

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, PrincipalContext, RunId, TenantId
from fyralis.memory import MemoryLedger
from fyralis.objects import ObjectRegistry
from fyralis.retrieval import BootstrapMode, BootstrapRequest, ContextBundle, PostgresRetrieval
from fyralis.semantic_loop import (
    ObjectLocalStateLifecycle,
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
    TrustedAdmission,
    UpdateObjectStateCall,
)
from fyralis.semantic_loop.prompts import STATE_ONLY_PROMPT_VERSION, STATE_ONLY_PROTOCOL_VERSION
from tests.retrieval.conftest import (
    bind_objects,
    commit_evidence,
    principal,
    register_object,
)


def _request(
    tenant: TenantId,
    viewer: PrincipalContext,
    context: ContextBundle,
) -> SemanticRunRequest:
    return SemanticRunRequest(
        tenant_id=tenant,
        semantic_run_id=context.snapshot.scope_id,
        principal=viewer,
        mode=RunMode.ASSIMILATE,
        capabilities=frozenset({RunCapability.OBJECT_STATE}),
        context=context,
        config=SemanticExecutionConfig(
            prompt_version=STATE_ONLY_PROMPT_VERSION,
            protocol_version=STATE_ONLY_PROTOCOL_VERSION,
            max_actions_per_finalization=20,
        ),
    )


def test_same_source_synthesis_repair_sees_only_its_authority_and_commits_atomically(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
) -> None:
    retrieval = PostgresRetrieval(connection_factory)
    viewer = principal(tenant)
    state_store = PostgresObjectLocalStateStore(connection_factory, clock=FrozenClock(instant))
    atlas = register_object(object_registry, tenant, "Atlas", "repair-projection-atlas")
    siblings = tuple(
        register_object(
            object_registry,
            tenant,
            f"Sibling {ordinal}",
            f"repair-projection-sibling-{ordinal}",
        )
        for ordinal in range(1, 19)
    )
    atlas_reports = (
        commit_evidence(
            evidence_ledger,
            tenant,
            attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
            source="repair-projection-shared-source",
            item="first",
            content="Atlas is blocked according to the shared status source.",
        ),
        commit_evidence(
            evidence_ledger,
            tenant,
            attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
            source="repair-projection-shared-source",
            item="second",
            content="Atlas remains blocked according to the shared status source.",
        ),
    )
    sibling_evidence = tuple(
        commit_evidence(
            evidence_ledger,
            tenant,
            attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
            source=f"repair-projection-sibling-source-{ordinal}",
            item="status",
            content=f"Sibling {ordinal} is queued.",
        )
        for ordinal in range(1, 19)
    )
    for evidence in atlas_reports:
        bind_objects(object_registry, evidence, (atlas,), viewer)
    for evidence, sibling in zip(sibling_evidence, siblings, strict=True):
        bind_objects(object_registry, evidence, (sibling,), viewer)
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("repair-projection-width-twenty"),
            trigger_evidence_ids=tuple(
                item.evidence_id for item in (*atlas_reports, *sibling_evidence)
            ),
        ),
    )
    all_object_ids = (atlas.object_id, *(item.object_id for item in siblings))

    class RepairProvider:
        def __init__(self) -> None:
            self.requests: list[SemanticTurnRequest] = []

        def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
            self.requests.append(request)
            evidence_by_content = {
                item.content: item.handle for item in request.context.visible_evidence
            }
            object_by_name = {
                item.canonical_name: item.handle for item in request.context.resolved_objects
            }
            if request.phase == SemanticPhase.SEMANTIC_REPAIR:
                assert request.protocol_version == STATE_ONLY_PROTOCOL_VERSION
                assert request.repair_scope is not None
                assert request.repair_scope.original_ordinals == (1,)
                assert len(request.repair_scope.frozen_siblings) == 18
                assert (
                    "object_state_synthesis_requires_independent_sources"
                    in request.repair_scope.issues[0].code
                )
                assert set(evidence_by_content) == {
                    atlas_reports[0].candidate.content,
                    atlas_reports[1].candidate.content,
                }
                assert set(object_by_name) == {"Atlas"}
                assert len(request.context.source_context) == 1
                assert request.object_local_states == ()
                assert request.object_state_target_handles == (object_by_name["Atlas"],)
                assert all(
                    item.current is None
                    for item in state_store.load(
                        tenant,
                        viewer,
                        context.snapshot,
                        all_object_ids,
                    ).targets
                )
                return SemanticTurnResponse(
                    calls=(
                        UpdateObjectStateCall(
                            object=object_by_name["Atlas"],
                            add=(
                                StateEntryAdd(
                                    lifecycle=ObjectLocalStateLifecycle.CONTINUOUS,
                                    epistemic_form=StateEntryEpistemicForm.ATTRIBUTED_REPORT,
                                    dimension="delivery condition",
                                    statement=(
                                        "The shared status source reports that Atlas is blocked."
                                    ),
                                    basis_evidence_handles=tuple(
                                        item.handle for item in request.context.visible_evidence
                                    ),
                                ),
                            ),
                        ),
                    )
                )

            atlas_handles = tuple(
                evidence_by_content[item.candidate.content] for item in atlas_reports
            )
            sibling_calls = tuple(
                UpdateObjectStateCall(
                    object=object_by_name[f"Sibling {ordinal}"],
                    add=(
                        StateEntryAdd(
                            dimension="execution status",
                            statement=f"Sibling {ordinal} is queued.",
                            basis_evidence_handles=(
                                evidence_by_content[f"Sibling {ordinal} is queued."],
                            ),
                        ),
                    ),
                )
                for ordinal in range(1, 19)
            )
            return SemanticTurnResponse(
                calls=(
                    UpdateObjectStateCall(
                        object=object_by_name["Atlas"],
                        add=(
                            StateEntryAdd(
                                epistemic_form=StateEntryEpistemicForm.QUALIFIED_SYNTHESIS,
                                dimension="delivery condition",
                                statement="Atlas appears blocked across the available reports.",
                                basis_evidence_handles=atlas_handles,
                            ),
                        ),
                    ),
                    *sibling_calls,
                )
            )

    provider = RepairProvider()
    outcome = SemanticLoop(
        provider,
        retrieval,
        retrieval,
        TrustedAdmission(evidence_ledger, object_registry),
        memory_ledger,
        PostgresRunJournal(connection_factory, clock=FrozenClock(instant)),
        object_state_store=state_store,
    ).run(_request(tenant, viewer, context))

    assert outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES
    assert outcome.semantic_repairs == 1
    assert outcome.object_state_receipt is not None
    assert len(outcome.object_state_receipt.updates) == 19
    assert len(provider.requests[0].context.visible_evidence) == 20
    assert len(provider.requests[1].context.visible_evidence) == 2
    assert all(
        item.current is not None
        for item in state_store.load(
            tenant,
            viewer,
            context.snapshot,
            all_object_ids,
        ).targets
    )
