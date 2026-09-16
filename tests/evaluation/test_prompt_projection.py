import hashlib
import json
from datetime import UTC, datetime

from fyralis.foundation import HandleKind, RunHandle, RunId, TenantId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.retrieval import (
    BootstrapMode,
    BudgetReport,
    ContextBundle,
    ContextEvidence,
    ContextObject,
    ContextProposition,
    ContextSource,
    ContextTrigger,
    CoverageLimitations,
    ReconciliationCoverage,
    RetrievalSnapshot,
)
from fyralis.semantic_loop import (
    RunCapability,
    RunMode,
    SemanticPhase,
    SemanticToolName,
    SemanticTurnRequest,
)
from fyralis.semantic_loop.prompts import trusted_instructions
from fyralis_evaluation.companyyear import CorpusExecutionConfig


def test_companyyear_sized_provider_projection_is_closed_deterministic_and_bounded() -> None:
    request = _companyyear_sized_request()
    provider = CodexCliProvider(CodexCliConfig())
    request_before = request.model_dump_json()
    request_digest = hashlib.sha256(request_before.encode()).hexdigest()

    first_payload = provider.render_payload(request)
    second_payload = provider.render_payload(request)
    first_prompt = provider.render_prompt(request)
    second_prompt = provider.render_prompt(request)

    assert first_payload == second_payload
    assert first_prompt == second_prompt
    assert request.model_dump_json() == request_before
    assert hashlib.sha256(request.model_dump_json().encode()).hexdigest() == request_digest
    assert len(first_prompt) <= 45_000
    assert len(json.dumps(first_payload, separators=(",", ":"))) < len(request_before)
    assert "tenant-companyyear-projection" not in first_prompt
    assert "hidden-evidence-must-not-appear" not in first_prompt
    assert "Visible Alias 0" not in first_prompt

    context = first_payload["context"]
    catalog = first_payload["record_catalog"]
    assert isinstance(context, dict)
    assert isinstance(catalog, dict)
    issued_evidence = {f"evidence-{index}" for index in range(20)}
    projected_evidence = {item["handle"] for item in catalog["evidence"]}
    assert projected_evidence == issued_evidence
    assert set(context["trigger"]["evidence_handles"]) <= projected_evidence
    assert all(
        set(item["basis_evidence_handles"]) <= projected_evidence
        for item in catalog["propositions"]
    )
    assert context["visible_evidence_handles"] == [f"evidence-{index}" for index in range(20)]
    assert first_payload["model_evidence_handles"] == [f"evidence-{index}" for index in range(20)]
    assert first_payload["mutable_proposition_handles"] == []
    assert first_payload["corroboration_proposition_handles"] == [
        f"proposition-{index}" for index in range(10)
    ]
    assert all("historical_states" not in item for item in first_payload["object_local_states"])
    first_evidence = next(item for item in catalog["evidence"] if item["handle"] == "evidence-0")
    assert first_evidence["source_created_at"] == "2026-08-13T00:00:00Z"
    assert first_evidence["author_locator"] == "synthetic:user-0"
    assert first_evidence["revision_key"] == "r1"
    assert first_evidence["quality_flags"] == ["stale_replica"]


def _companyyear_sized_request() -> SemanticTurnRequest:
    frozen_at = datetime(2026, 8, 13, tzinfo=UTC)
    evidence_handles = tuple(
        _handle(HandleKind.EVIDENCE, f"evidence-{index}") for index in range(28)
    )
    source_handles = tuple(
        _handle(HandleKind.SOURCE_INSTANCE, f"source-{index}") for index in range(25)
    )
    object_handles = tuple(_handle(HandleKind.OBJECT, f"object-{index}") for index in range(75))
    proposition_handles = tuple(
        _handle(HandleKind.PROPOSITION, f"proposition-{index}") for index in range(10)
    )
    snapshot = RetrievalSnapshot(
        scope_id=RunId("companyyear-prompt-projection"),
        frozen_at=frozen_at,
        evidence_cutoff_sequence=28,
        semantic_cutoff_version=10,
        object_cutoff_version=75,
        binding_cutoff_sequence=75,
        access_policy_version=1,
        access_scope_digest="0" * 64,
    )
    context = ContextBundle(
        tenant_id=TenantId("tenant-companyyear-projection"),
        mode=BootstrapMode.ASSIMILATION,
        snapshot=snapshot,
        trigger=ContextTrigger(
            mode=BootstrapMode.ASSIMILATION,
            evidence_handles=evidence_handles[:20],
        ),
        resolved_objects=tuple(
            ContextObject(
                handle=handle,
                kind="project" if index % 3 == 0 else "person",
                canonical_name=f"Company Object {index}",
                aliases=(f"Visible Alias {index}",),
            )
            for index, handle in enumerate(object_handles)
        ),
        source_context=tuple(
            ContextSource(
                handle=handle,
                source_type="synthetic-company-source",
                semantic_role="operational update",
                authority_notes="Source-authored observation; authority depends on the claim.",
                freshness_notes="Frozen at the Evidence timestamp.",
                descriptor_version=1,
            )
            for handle in source_handles
        ),
        current_propositions=tuple(
            ContextProposition(
                handle=handle,
                meaning=f"Company Object {index} has a durable current state.",
                object_handles=(object_handles[index],),
                basis_evidence_handles=(evidence_handles[index],),
                proposition_version=1,
                is_current=True,
            )
            for index, handle in enumerate(proposition_handles)
        ),
        historical_predecessors=(),
        directly_affected_propositions=(),
        counterevidence_candidates=(),
        visible_evidence=tuple(
            ContextEvidence(
                handle=handle,
                content=(
                    (
                        "hidden-evidence-must-not-appear. Visible Alias 0. "
                        if index >= 20
                        else f"Company Object {index % 75} reported operational detail {index}. "
                    )
                    + "The observation includes routine delivery context and qualifiers. " * 6
                ),
                source_handle=source_handles[index % len(source_handles)],
                source_locator=f"synthetic://companyyear/{index}",
                recorded_at=frozen_at,
                source_created_at=frozen_at,
                author_locator=f"synthetic:user-{index}",
                source_item_key=f"item-{index}",
                revision_key="r1",
                quality_flags=("stale_replica",) if index == 0 else (),
            )
            for index, handle in enumerate(evidence_handles)
        ),
        unsettled_reconciliation_coverage=ReconciliationCoverage(
            note="No unsettled reconciliation is visible."
        ),
        retrieval_coverage=CoverageLimitations(
            searched_sources=source_handles,
            evidence_cutoff_sequence=28,
            semantic_cutoff_version=10,
            object_cutoff_version=75,
            binding_cutoff_sequence=75,
            access_policy_version=1,
            access_scope_digest="0" * 64,
        ),
        budget_report=BudgetReport(
            max_results=30,
            max_characters=40_000,
            consumed_results=28,
            consumed_characters=20_000,
        ),
        why_retrieved=(),
    )
    config = CorpusExecutionConfig().semantic_config()
    return SemanticTurnRequest(
        mode=RunMode.ASSIMILATE,
        phase=SemanticPhase.INVESTIGATION,
        capabilities=frozenset({RunCapability.SEARCH, RunCapability.MEMORY_EDIT}),
        instructions=trusted_instructions(RunMode.ASSIMILATE, None, config),
        context=context,
        model_evidence_handles=evidence_handles[:20],
        allowed_tools=(
            SemanticToolName.SEARCH_MEMORY,
            SemanticToolName.REMEMBER,
            SemanticToolName.OPEN_INVESTIGATION,
            SemanticToolName.NO_CHANGE,
            SemanticToolName.ABSTAIN,
        ),
        mutable_proposition_handles=(),
        corroboration_proposition_handles=proposition_handles,
        remaining_search_rounds=1,
    )


def _handle(kind: HandleKind, token: str) -> RunHandle:
    return RunHandle(kind=kind, token=token)
