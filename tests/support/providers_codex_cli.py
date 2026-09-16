"""Shared scenario builders; contains no test cases."""

from datetime import UTC, datetime
from pathlib import Path

from fyralis.foundation import HandleKind, RunHandle, RunId, TenantId
from fyralis.retrieval import (
    BootstrapMode,
    BudgetReport,
    ContextBundle,
    ContextEvidence,
    ContextObject,
    ContextSource,
    ContextTrigger,
    CoverageLimitations,
    ReconciliationCoverage,
    RetrievalSnapshot,
)
from fyralis.semantic_loop import (
    ObjectDossier,
    RunCapability,
    RunMode,
    SemanticPhase,
    SemanticToolName,
    SemanticTurnRequest,
)


def _request() -> SemanticTurnRequest:
    evidence = RunHandle(kind=HandleKind.EVIDENCE, token="e1")
    object_handle = RunHandle(kind=HandleKind.OBJECT, token="object-1")
    source = RunHandle(kind=HandleKind.SOURCE_INSTANCE, token="source-1")
    snapshot = RetrievalSnapshot(
        scope_id=RunId("provider-test"),
        frozen_at=datetime(2026, 8, 10, tzinfo=UTC),
        evidence_cutoff_sequence=1,
        semantic_cutoff_version=0,
        object_cutoff_version=0,
        binding_cutoff_sequence=0,
        access_policy_version=1,
        access_scope_digest="0" * 64,
    )
    return SemanticTurnRequest(
        mode=RunMode.ASSIMILATE,
        phase=SemanticPhase.INVESTIGATION,
        capabilities=frozenset({RunCapability.SEARCH, RunCapability.MEMORY_EDIT}),
        allowed_tools=(
            SemanticToolName.SEARCH_MEMORY,
            SemanticToolName.REMEMBER,
            SemanticToolName.OPEN_INVESTIGATION,
            SemanticToolName.NO_CHANGE,
            SemanticToolName.ABSTAIN,
        ),
        instructions="Maintain grounded company understanding.",
        context=ContextBundle(
            tenant_id=TenantId("tenant-a"),
            mode=BootstrapMode.ASSIMILATION,
            snapshot=snapshot,
            trigger=ContextTrigger(
                mode=BootstrapMode.ASSIMILATION,
                evidence_handle=evidence,
            ),
            resolved_objects=(
                ContextObject(
                    handle=object_handle,
                    kind="project",
                    canonical_name="Atlas",
                ),
            ),
            source_context=(
                ContextSource(
                    handle=source,
                    source_type="synthetic",
                    semantic_role="provider contract fixture",
                    authority_notes="authoritative fixture",
                    freshness_notes="frozen fixture",
                    descriptor_version=1,
                ),
            ),
            current_propositions=(),
            historical_predecessors=(),
            directly_affected_propositions=(),
            counterevidence_candidates=(),
            visible_evidence=(
                ContextEvidence(
                    handle=evidence,
                    content="Atlas is approved.",
                    source_handle=source,
                    source_locator="synthetic://provider/e1",
                    recorded_at=snapshot.frozen_at,
                    bound_object_handles=(object_handle,),
                ),
            ),
            unsettled_reconciliation_coverage=ReconciliationCoverage(
                note="No reconciliation is pending."
            ),
            retrieval_coverage=CoverageLimitations(
                searched_sources=(),
                evidence_cutoff_sequence=1,
                semantic_cutoff_version=0,
                object_cutoff_version=0,
                binding_cutoff_sequence=0,
                access_policy_version=1,
                access_scope_digest="0" * 64,
            ),
            budget_report=BudgetReport(
                max_results=20,
                max_characters=20_000,
                consumed_results=0,
                consumed_characters=0,
            ),
            why_retrieved=(),
        ),
        model_evidence_handles=(evidence,),
        object_dossiers=(
            ObjectDossier(
                object_handle=object_handle,
                trigger_evidence_handles=(evidence,),
                relevant_evidence_handles=(evidence,),
            ),
        ),
        remaining_search_rounds=2,
    )


def _output_path(command: tuple[str, ...]) -> Path:
    return Path(command[command.index("--output-last-message") + 1])
