from datetime import UTC, datetime

from fyralis.evidence import EvidenceLedger, RevisionCapability
from fyralis.foundation import RunId, TenantId
from fyralis.memory import MemoryEditBatch, MemoryLedger, MemoryRunContext, Replace, Support
from fyralis.objects import ObjectRegistry
from fyralis.retrieval import (
    BootstrapMode,
    BootstrapRequest,
    PostgresRetrieval,
    ReconciliationCoverageInput,
    RetrievalReason,
    SearchRequest,
    anchors_from_contexts,
)
from tests.retrieval.conftest import (
    bind_objects,
    commit_evidence,
    principal,
    register_object,
    remember,
)


def test_exact_and_provenance_programs_return_canonical_candidates(
    retrieval: PostgresRetrieval,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
) -> None:
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "algebra-exact-atlas")
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        source="approval",
        item="atlas",
        content="Legal approved Atlas.",
    )
    bind_objects(object_registry, evidence, (atlas,), viewer)
    remember(
        memory_ledger,
        object_registry,
        tenant,
        viewer,
        meaning="Legal approved Atlas.",
        objects=(atlas,),
        evidence=(evidence,),
        run="algebra-exact-memory",
    )
    nebula = register_object(object_registry, tenant, "Nebula", "algebra-exact-nebula")
    nebula_evidence = commit_evidence(
        evidence_ledger,
        tenant,
        source="approval",
        item="nebula",
        content="Finance approved Nebula.",
    )
    bind_objects(object_registry, nebula_evidence, (nebula,), viewer)
    remember(
        memory_ledger,
        object_registry,
        tenant,
        viewer,
        meaning="Finance approved Nebula.",
        objects=(nebula,),
        evidence=(nebula_evidence,),
        run="algebra-exact-nebula-memory",
    )
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("algebra-exact"),
            question="Atlas approval",
        ),
    )
    proposition = context.current_propositions[0]

    exact = retrieval.search(
        tenant,
        viewer,
        SearchRequest(
            questions=(f"Explain {proposition.handle}",),
            snapshot=context.snapshot,
            anchors=anchors_from_contexts(context),
        ),
    )
    assert proposition.handle in exact.information_needs[0].relevant_handles
    assert any(
        item.pathway == "exact" and item.candidate_count == 1
        for item in exact.information_needs[0].program_receipts
    )
    why = next(item for item in exact.why_retrieved if item.handle == proposition.handle)
    assert RetrievalReason.EXACT_REFERENCE in why.reasons

    provenance = retrieval.search(
        tenant,
        viewer,
        SearchRequest(
            questions=("What evidence supports Atlas approval?",),
            snapshot=context.snapshot,
            anchors=anchors_from_contexts(context),
        ),
    )
    assert context.visible_evidence[0].handle in provenance.information_needs[0].relevant_handles
    assert any(
        item.pathway == "provenance" and item.candidate_count > 0
        for item in provenance.information_needs[0].program_receipts
    )

    evidence_handle = next(
        item.handle for item in context.visible_evidence if item.content == "Legal approved Atlas."
    )
    reverse = retrieval.search(
        tenant,
        viewer,
        SearchRequest(
            questions=(f"Which understanding uses {evidence_handle} as evidence?",),
            snapshot=context.snapshot,
            anchors=anchors_from_contexts(context),
        ),
    )
    assert {item.meaning for item in reverse.results.propositions} == {"Legal approved Atlas."}


def test_source_actor_and_time_constraints_all_apply_before_ranking(
    retrieval: PostgresRetrieval,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
) -> None:
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "algebra-filter-atlas")
    target = commit_evidence(
        evidence_ledger,
        tenant,
        source="roadmap",
        item="target",
        content="Atlas has the quasar exception.",
        author="alice@example.com",
        source_created_at=datetime(2026, 8, 5, tzinfo=UTC),
    )
    wrong_source = commit_evidence(
        evidence_ledger,
        tenant,
        source="finance",
        item="wrong-source",
        content="Atlas has the quasar exception in finance.",
        author="alice@example.com",
        source_created_at=datetime(2026, 8, 5, tzinfo=UTC),
    )
    wrong_actor = commit_evidence(
        evidence_ledger,
        tenant,
        source="roadmap",
        item="wrong-actor",
        content="Atlas has the quasar exception from Bob.",
        author="bob@example.com",
        source_created_at=datetime(2026, 8, 5, tzinfo=UTC),
    )
    too_old = commit_evidence(
        evidence_ledger,
        tenant,
        source="roadmap",
        item="too-old",
        content="Atlas had the old quasar exception.",
        author="alice@example.com",
        source_created_at=datetime(2026, 7, 1, tzinfo=UTC),
    )
    for item in (target, wrong_source, wrong_actor, too_old):
        bind_objects(object_registry, item, (atlas,), viewer)
        remember(
            memory_ledger,
            object_registry,
            tenant,
            viewer,
            meaning=item.candidate.content,
            objects=(atlas,),
            evidence=(item,),
            run=f"algebra-filter-{item.evidence_id}",
        )
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("algebra-filters"),
            question="Atlas",
        ),
    )

    result = retrieval.search(
        tenant,
        viewer,
        SearchRequest(
            questions=(
                "What did alice@example.com publish after 2026-08-01 according to roadmap?",
            ),
            snapshot=context.snapshot,
            anchors=anchors_from_contexts(context),
        ),
    )

    candidate_contents = {
        item.content
        for item in result.results.visible_evidence
        if item.handle in result.information_needs[0].relevant_handles
    }
    assert candidate_contents == {target.candidate.content}
    candidate_meanings = {
        item.meaning
        for item in result.results.propositions
        if item.handle in result.information_needs[0].relevant_handles
    }
    assert candidate_meanings == {target.candidate.content}
    pathways = {
        item.pathway
        for item in result.information_needs[0].program_receipts
        if item.candidate_count
    }
    assert {"source", "actor", "time"} <= pathways


def test_proposition_time_path_uses_basis_not_later_corroboration(
    retrieval: PostgresRetrieval,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
) -> None:
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "temporal-basis-atlas")
    basis = commit_evidence(
        evidence_ledger,
        tenant,
        source="temporal-basis",
        item="basis",
        content="Atlas has an approved control.",
        source_created_at=datetime(2026, 7, 1, tzinfo=UTC),
    )
    corroboration = commit_evidence(
        evidence_ledger,
        tenant,
        source="temporal-basis",
        item="corroboration",
        content="Atlas approval is independently confirmed.",
        source_created_at=datetime(2026, 8, 5, tzinfo=UTC),
    )
    bind_objects(object_registry, basis, (atlas,), viewer)
    bind_objects(object_registry, corroboration, (atlas,), viewer)
    created = remember(
        memory_ledger,
        object_registry,
        tenant,
        viewer,
        meaning=basis.candidate.content,
        objects=(atlas,),
        evidence=(basis,),
        run="temporal-basis-remember",
    )
    memory_ledger.apply(
        MemoryEditBatch(
            edits=(
                Support(
                    target=created.created_proposition_ids[0],
                    expected_target_version=1,
                    corroborating_evidence_ids=(corroboration.evidence_id,),
                ),
            )
        ),
        MemoryRunContext(
            tenant_id=tenant,
            semantic_run_id=RunId("temporal-basis-support"),
            principal=viewer,
            expected_object_registry_version=object_registry.object_registry_version(tenant),
        ),
    )
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("temporal-basis-bootstrap"),
            question="xylophone",
        ),
    )

    result = retrieval.search(
        tenant,
        viewer,
        SearchRequest(
            questions=("What was source published after 2026-08-01?",),
            snapshot=context.snapshot,
            anchors=anchors_from_contexts(context),
        ),
    )

    relevant = set(result.information_needs[0].relevant_handles)
    assert all(item.handle not in relevant for item in result.results.propositions)
    assert any(
        item.content == corroboration.candidate.content and item.handle in relevant
        for item in result.results.visible_evidence
    )


def test_revision_and_lifecycle_programs_return_closed_history(
    retrieval: PostgresRetrieval,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
) -> None:
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "algebra-history-atlas")
    old = commit_evidence(
        evidence_ledger,
        tenant,
        source="roadmap",
        item="date",
        revision="r1",
        order=1,
        content="Atlas launches August 9.",
        capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    )
    new = commit_evidence(
        evidence_ledger,
        tenant,
        source="roadmap",
        item="date",
        revision="r2",
        order=2,
        predecessor="r1",
        content="Atlas launches August 16.",
        capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    )
    bind_objects(object_registry, old, (atlas,), viewer)
    bind_objects(object_registry, new, (atlas,), viewer)
    created = remember(
        memory_ledger,
        object_registry,
        tenant,
        viewer,
        meaning="Atlas launches August 9.",
        objects=(atlas,),
        evidence=(old,),
        run="algebra-history-old",
    )
    memory_ledger.apply(
        MemoryEditBatch(
            edits=(
                Replace(
                    target=created.created_proposition_ids[0],
                    expected_target_version=1,
                    meaning="Atlas launches August 16.",
                    object_ids=(atlas.object_id,),
                    basis_evidence_ids=(new.evidence_id,),
                ),
            )
        ),
        MemoryRunContext(
            tenant_id=tenant,
            semantic_run_id=RunId("algebra-history-replace"),
            principal=viewer,
            expected_object_registry_version=object_registry.object_registry_version(tenant),
        ),
    )
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.RECONCILIATION,
            scope_id=RunId("algebra-history"),
            trigger_evidence_id=new.evidence_id,
            previous_evidence_id=old.evidence_id,
            directly_affected_proposition_ids=(created.created_proposition_ids[0],),
            reconciliation_coverage=ReconciliationCoverageInput(
                scope_id="algebra-history",
                pending_target_ids=(created.created_proposition_ids[0],),
                complete=False,
                note="History fixture.",
            ),
        ),
    )

    result = retrieval.search(
        tenant,
        viewer,
        SearchRequest(
            questions=("How did the Atlas roadmap revision history change?",),
            snapshot=context.snapshot,
            anchors=anchors_from_contexts(context),
        ),
    )

    assert {item.meaning for item in result.results.propositions} == {
        "Atlas launches August 9.",
        "Atlas launches August 16.",
    }
    pathways = {
        item.pathway
        for item in result.information_needs[0].program_receipts
        if item.candidate_count
    }
    assert {"revision", "lifecycle"} <= pathways
