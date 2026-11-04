from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

import pytest
from pydantic import ValidationError

from fyralis.foundation import HandleKind, RunHandle, RunId, TenantId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_cli import _compact_object_local_state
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
    ObjectLocalStateContext,
    ObjectLocalStateEntryContext,
    ObjectLocalStateEntryHandle,
    RunCapability,
    RunMode,
    SemanticPhase,
    SemanticToolName,
    SemanticTurnRequest,
)


def test_historical_entry_payloads_default_to_detailed_presentation() -> None:
    entry = ObjectLocalStateEntryContext.model_validate(
        {
            "entry": {"token": "atlas-status"},
            "dimension": "deployment status",
            "statement": "Atlas is ready to deploy.",
        }
    )

    assert entry.presentation == "detailed"


def test_provider_projects_catalog_entry_without_detailed_metadata() -> None:
    long_statement = "Atlas deployment remains blocked pending approval. " * 12
    projected = _compact_object_local_state(
        {
            "object_handle": {"kind": "object", "token": "atlas"},
            "entries": [
                {
                    "entry": {"token": "atlas-status"},
                    "presentation": "catalog",
                    "dimension": "deployment status",
                    "statement": long_statement,
                    "effective_at": "2026-09-01T12:00:00Z",
                    "entry_version_id": "entry-version-7",
                    "formation_mode": "synthesized",
                    "learning_receipt_digest": "a" * 64,
                    "basis_quality_flags": ["reported"],
                    "support_evidence_count": 2,
                    "supporting_evidence_handles": [
                        {"kind": "evidence", "token": "e1"},
                        {"kind": "evidence", "token": "e2"},
                    ],
                }
            ],
        }
    )

    entry = projected["entries"][0]
    assert entry == {
        "entry": "atlas-status",
        "presentation": "catalog",
        "dimension": "deployment status",
        "statement": f"{long_statement.strip()[:237].rstrip()}...",
        "effective_at": "2026-09-01T12:00:00Z",
    }
    assert len(entry["statement"]) <= 240
    assert set(entry) == {
        "entry",
        "presentation",
        "dimension",
        "statement",
        "effective_at",
    }


def test_provider_omits_default_detailed_writable_markers() -> None:
    request = _request(
        presentation="detailed",
        required_review=True,
    )

    provider = CodexCliProvider(CodexCliConfig())
    payload = provider.render_payload(request)

    assert payload["object_local_states"][0]["entries"][0] == {
        "entry": "atlas-status",
        "dimension": "deployment status",
        "statement": "Atlas is ready to deploy.",
        "basis_quality_flags": ["governing"],
        "supporting_evidence_handles": ["e1"],
    }
    prompt = provider.render_prompt(request)
    assert "omitted presentation means `detailed`" in prompt
    assert "omitted status means\n`writable_observed_state`" in prompt


def test_required_review_rejects_catalog_entry() -> None:
    with pytest.raises(
        ValidationError,
        match="required State-entry reviews must reference detailed entries",
    ):
        _request(presentation="catalog", required_review=True)


def _request(
    *,
    presentation: Literal["detailed", "catalog"],
    required_review: bool,
) -> SemanticTurnRequest:
    evidence = RunHandle(kind=HandleKind.EVIDENCE, token="e1")
    object_handle = RunHandle(kind=HandleKind.OBJECT, token="atlas")
    source = RunHandle(kind=HandleKind.SOURCE_INSTANCE, token="source-1")
    entry_handle = ObjectLocalStateEntryHandle(token="atlas-status")
    snapshot = RetrievalSnapshot(
        scope_id=RunId("state-catalog-test"),
        frozen_at=datetime(2026, 9, 1, tzinfo=UTC),
        evidence_cutoff_sequence=1,
        semantic_cutoff_version=0,
        object_cutoff_version=0,
        binding_cutoff_sequence=0,
        access_policy_version=1,
        access_scope_digest="0" * 64,
    )
    context = ContextBundle(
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
                semantic_role="test",
                authority_notes="authoritative test fixture",
                freshness_notes="frozen",
                descriptor_version=1,
            ),
        ),
        visible_evidence=(
            ContextEvidence(
                handle=evidence,
                content="Atlas is ready to deploy.",
                source_handle=source,
                source_locator="synthetic://state-catalog/e1",
                recorded_at=snapshot.frozen_at,
                bound_object_handles=(object_handle,),
            ),
        ),
        current_propositions=(),
        historical_predecessors=(),
        directly_affected_propositions=(),
        counterevidence_candidates=(),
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
    )
    entry = ObjectLocalStateEntryContext(
        entry=entry_handle,
        presentation=presentation,
        dimension="deployment status",
        statement="Atlas is ready to deploy.",
        basis_quality_flags=("governing",),
        supporting_evidence_handles=(evidence,),
    )
    return SemanticTurnRequest(
        mode=RunMode.ASSIMILATE,
        phase=SemanticPhase.FINALIZATION,
        capabilities=frozenset({RunCapability.OBJECT_STATE}),
        instructions="Maintain grounded company understanding.",
        context=context,
        model_evidence_handles=(evidence,),
        allowed_tools=(SemanticToolName.UPDATE_OBJECT_STATE,),
        object_local_states=(
            ObjectLocalStateContext(
                object_handle=object_handle,
                entries=(entry,),
            ),
        ),
        object_state_target_handles=(object_handle,),
        required_state_review_entry_handles=(entry_handle,) if required_review else (),
        remaining_search_rounds=0,
    )
