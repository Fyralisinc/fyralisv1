#!/usr/bin/env python3
import hashlib
import json
import subprocess
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from psycopg import sql

from fyralis.connectors import SyntheticRawEvent, normalize_synthetic
from fyralis.evidence import EvidenceKind, EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import (
    FrozenClock,
    HandleKind,
    PrincipalContext,
    PrincipalId,
    RunHandle,
    RunId,
    SourceInstanceId,
    TenantId,
)
from fyralis.memory import MemoryLedger
from fyralis.objects import (
    BindEvidenceRequest,
    Mention,
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
    ResolutionKind,
)
from fyralis.providers import ScriptedProvider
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
    RetrievalReason,
    RetrievalSnapshot,
    WhyRetrieved,
)
from fyralis.semantic_loop import (
    AdmissionContext,
    AnswerOutcome,
    AnswerSegment,
    IssuedEvidence,
    IssuedObject,
    RememberCall,
    RunCapability,
    RunMode,
    SemanticPhase,
    SemanticToolName,
    SemanticTurnRequest,
    SemanticTurnResponse,
    TrustedAdmission,
)
from scripts.migrate import apply_migrations

ROOT = Path(__file__).resolve().parents[1]


def _run_i3() -> None:
    subprocess.run([sys.executable, str(ROOT / "scripts" / "run_i3.py")], check=True)


def main() -> int:
    _run_i3()
    database = f"fyralis_i4_{uuid.uuid4().hex[:12]}"
    try:
        admin = psycopg.connect("postgresql:///postgres", autocommit=True)
    except psycopg.OperationalError as error:
        raise RuntimeError("I4 requires a reachable local PostgreSQL server") from error
    with admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    database_url = f"postgresql:///{database}"
    try:
        with psycopg.connect(database_url) as connection:
            apply_migrations(connection)

        instant = datetime(2026, 8, 9, 12, 0, tzinfo=UTC)

        def connect() -> psycopg.Connection[tuple[object, ...]]:
            return psycopg.connect(database_url)

        tenant = TenantId("i4-tenant")
        source = SourceInstanceId("i4-synthetic")
        principal = PrincipalContext(
            tenant_id=tenant,
            principal_id=PrincipalId("i4-principal"),
            compartments=frozenset({"atlas"}),
            policy_version=1,
        )
        evidence_ledger = EvidenceLedger(connect, clock=FrozenClock(instant))
        evidence_ledger.register_source(
            SourceDescriptor(
                tenant_id=tenant,
                source_instance_id=source,
                descriptor_version=1,
                source_type="synthetic",
                semantic_role="operational approval record",
                authority_notes="authoritative for approval state",
                freshness_notes="synchronous I4 fixture",
                revision_capability=RevisionCapability.IMMUTABLE_EVENT,
            )
        )
        raw = SyntheticRawEvent(
            tenant_id=tenant,
            source_instance_id=source,
            item_key="atlas-approval",
            revision_key="r1",
            kind=EvidenceKind.TICKET,
            text="Legal approval for Atlas is complete.",
            author="synthetic:legal",
            locator="synthetic://i4/atlas-approval",
            required_compartments=("atlas",),
        )
        evidence = evidence_ledger.append(normalize_synthetic(raw), "i4-evidence").evidence
        objects = ObjectRegistry(connect, evidence_ledger, clock=FrozenClock(instant))
        atlas = objects.register(
            RegisterObjectRequest(
                tenant_id=tenant,
                kind=ObjectKind.PROJECT,
                canonical_name="Atlas",
            ),
            "i4-atlas",
        ).object
        binding = objects.bind(
            BindEvidenceRequest(
                tenant_id=tenant,
                evidence_id=evidence.evidence_id,
                mention=Mention(text="Atlas", start=19, end=24),
                resolver_version="exact-v1",
                principal=principal,
            ),
            "i4-binding",
        ).binding
        assert binding.resolution_kind == ResolutionKind.RESOLVED
        assert binding.object_ids == (atlas.object_id,)

        evidence_handle = RunHandle(kind=HandleKind.EVIDENCE, token="e1")
        object_handle = RunHandle(kind=HandleKind.OBJECT, token="o1")
        source_handle = RunHandle(kind=HandleKind.SOURCE_INSTANCE, token="s1")
        access_scope_digest = hashlib.sha256(
            json.dumps(
                [
                    str(principal.tenant_id),
                    str(principal.principal_id),
                    principal.policy_version,
                    sorted(principal.compartments),
                ],
                ensure_ascii=False,
                separators=(",", ":"),
            ).encode()
        ).hexdigest()
        snapshot = RetrievalSnapshot(
            scope_id=RunId("i4-context"),
            frozen_at=instant,
            evidence_cutoff_sequence=evidence.evidence_sequence,
            semantic_cutoff_version=0,
            object_cutoff_version=objects.object_registry_version(tenant),
            binding_cutoff_sequence=objects.binding_watermark(tenant),
            access_policy_version=principal.policy_version,
            access_scope_digest=access_scope_digest,
        )
        context_bundle = ContextBundle(
            tenant_id=tenant,
            mode=BootstrapMode.ASSIMILATION,
            snapshot=snapshot,
            trigger=ContextTrigger(
                mode=BootstrapMode.ASSIMILATION,
                evidence_handle=evidence_handle,
            ),
            resolved_objects=(
                ContextObject(
                    handle=object_handle,
                    kind=atlas.kind.value,
                    canonical_name=atlas.canonical_name,
                    aliases=atlas.aliases,
                ),
            ),
            source_context=(
                ContextSource(
                    handle=source_handle,
                    source_type="synthetic",
                    semantic_role="operational approval record",
                    authority_notes="authoritative for approval state",
                    freshness_notes="synchronous I4 fixture",
                    descriptor_version=1,
                ),
            ),
            current_propositions=(),
            historical_predecessors=(),
            directly_affected_propositions=(),
            counterevidence_candidates=(),
            visible_evidence=(
                ContextEvidence(
                    handle=evidence_handle,
                    content=evidence.candidate.content,
                    source_handle=source_handle,
                    source_locator=evidence.candidate.source_locator,
                    recorded_at=evidence.recorded_at,
                ),
            ),
            unsettled_reconciliation_coverage=ReconciliationCoverage(
                complete=True,
                note="No reconciliation scope applies to the I4 fixture.",
            ),
            retrieval_coverage=CoverageLimitations(
                searched_sources=(source_handle,),
                evidence_cutoff_sequence=snapshot.evidence_cutoff_sequence,
                semantic_cutoff_version=snapshot.semantic_cutoff_version,
                object_cutoff_version=snapshot.object_cutoff_version,
                binding_cutoff_sequence=snapshot.binding_cutoff_sequence,
                access_policy_version=principal.policy_version,
                access_scope_digest=access_scope_digest,
                omissions=("I4 uses an exact hand-built context; Retrieval is proven by I5.",),
            ),
            budget_report=BudgetReport(
                max_results=20,
                max_characters=20_000,
                consumed_results=0,
                consumed_characters=0,
            ),
            why_retrieved=(
                WhyRetrieved(
                    handle=evidence_handle,
                    reasons=(RetrievalReason.TRIGGER,),
                    score=200,
                ),
            ),
        )
        provider = ScriptedProvider(
            responses=(
                SemanticTurnResponse(
                    calls=(RememberCall(statement="Legal approval for Atlas is complete. ⟦e1⟧"),)
                ),
            )
        )
        request = SemanticTurnRequest(
            mode=RunMode.ASSIMILATE,
            phase=SemanticPhase.FINALIZATION,
            capabilities=frozenset({RunCapability.SEARCH, RunCapability.MEMORY_EDIT}),
            allowed_tools=(SemanticToolName.REMEMBER,),
            instructions="Maintain durable company understanding from the supplied Evidence.",
            context=context_bundle,
            model_evidence_handles=context_bundle.trigger.evidence_handles,
            remaining_search_rounds=0,
        )
        response = provider.deliberate(request)
        actions = tuple(call for call in response.calls if isinstance(call, RememberCall))
        assert actions
        admission_context = AdmissionContext(
            tenant_id=tenant,
            semantic_run_id=RunId("i4-semantic-run"),
            principal=principal,
            object_registry_version=objects.object_registry_version(tenant),
            current_binding_ids=(binding.binding_id,),
            evidence=(
                IssuedEvidence(
                    handle=evidence_handle,
                    evidence_id=evidence.evidence_id,
                    bound_object_ids=(atlas.object_id,),
                ),
            ),
            objects=(
                IssuedObject(
                    handle=object_handle,
                    object_id=atlas.object_id,
                    kind=ObjectKind.PROJECT,
                ),
            ),
        )
        bound = TrustedAdmission(evidence_ledger, objects).bind(
            actions,
            admission_context,
        )
        memory = MemoryLedger(connect, clock=FrozenClock(instant))
        commit = memory.apply(bound.batch, bound.context)
        proposition = memory.current(tenant, principal)[0]
        assert proposition.proposition_id == commit.created_proposition_ids[0]
        assert proposition.meaning == "Legal approval for Atlas is complete."
        assert proposition.object_ids == frozenset({atlas.object_id})
        assert proposition.basis_evidence_ids == frozenset({evidence.evidence_id})

        answer = AnswerOutcome(
            segments=(
                AnswerSegment(
                    text="Legal approval for Atlas is complete.",
                    factual=True,
                    citation_handles=(evidence_handle,),
                ),
            ),
            coverage_statement="Direct canonical Memory and its complete visible basis were read.",
        )
        assert answer.segments[0].citation_handles == (evidence_handle,)
        assert evidence_ledger.get(tenant, evidence.evidence_id, principal) == evidence
        assert memory.apply(bound.batch, bound.context) == commit
    finally:
        with psycopg.connect("postgresql:///postgres", autocommit=True) as cleanup:
            cleanup.execute(
                sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database))
            )

    print("I4: PASS — synthetic Evidence to grounded Proposition and cited readback")
    print("I4 is a provider-free walking skeleton, not Retrieval or model-quality proof.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
