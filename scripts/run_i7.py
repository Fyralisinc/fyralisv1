#!/usr/bin/env python3
import subprocess
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from psycopg import sql

from fyralis.evidence import (
    Evidence,
    EvidenceCandidate,
    EvidenceKind,
    EvidenceLedger,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.foundation import (
    AccessLabel,
    FrozenClock,
    PrincipalContext,
    PrincipalId,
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
)
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop import (
    PostgresRunJournal,
    RememberCall,
    SameAsCall,
    SearchCall,
    SemanticDisposition,
    SemanticLoop,
    SemanticTurnRequest,
    SemanticTurnResponse,
    TrustedAdmission,
)
from fyralis.workflows import AssimilationWorker, PostgresAssimilationJobs
from scripts.migrate import apply_migrations

ROOT = Path(__file__).resolve().parents[1]


class BiographyProvider:
    """Deterministic I7 behavior fixture; this is not a live-model quality claim."""

    def __init__(self) -> None:
        self.requests: list[SemanticTurnRequest] = []

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        self.requests.append(request)
        trigger = request.context.trigger.evidence_handle
        assert trigger is not None
        content = next(
            item.content for item in request.context.visible_evidence if item.handle == trigger
        )
        if "Maya reports" in content:
            return _finalize(
                RememberCall(statement=f"Maya reports that Legal approved Atlas. ⟦{trigger.token}⟧")
            )
        target = request.context.current_propositions[0].handle
        if "official approval record" in content:
            return _finalize(SameAsCall(target=target))
        if "Security cleared" in content:
            if not request.search_results:
                return SemanticTurnResponse(
                    calls=(
                        SearchCall(
                            questions=("What prior Legal approval was reported for Atlas?",)
                        ),
                    )
                )
            approval = next(
                item.handle
                for result in request.search_results
                for item in result.results.visible_evidence
                if "Maya reports" in item.content
            )
            return _finalize(
                RememberCall(
                    statement=(
                        "Atlas can launch because Legal approval and security clearance are "
                        f"both recorded. ⟦{approval.token}⟧ ⟦{trigger.token}⟧"
                    ),
                )
            )
        raise AssertionError(f"unexpected I7 biography signal: {content}")


def _finalize(*actions: object) -> SemanticTurnResponse:
    return SemanticTurnResponse.model_validate({"calls": actions})


def _run_i6() -> None:
    subprocess.run([sys.executable, str(ROOT / "scripts" / "run_i6.py")], check=True)


def _append_bound(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    tenant: TenantId,
    source: SourceInstanceId,
    principal: PrincipalContext,
    item: str,
    content: str,
) -> Evidence:
    evidence = ledger.append(
        EvidenceCandidate(
            tenant_id=tenant,
            source_instance_id=source,
            source_item_key=item,
            revision_key="r1",
            kind=EvidenceKind.EVENT,
            content=content,
            source_locator=f"synthetic://i7/{item}",
            access=AccessLabel(tenant_id=tenant),
        ),
        f"i7-append-{item}",
    ).evidence
    start = content.index("Atlas")
    registry.bind(
        BindEvidenceRequest(
            tenant_id=tenant,
            evidence_id=evidence.evidence_id,
            mention=Mention(text="Atlas", start=start, end=start + len("Atlas")),
            resolver_version="exact-v1",
            principal=principal,
        ),
        f"i7-bind-{item}",
    )
    return evidence


def main() -> int:
    _run_i6()
    database = f"fyralis_i7_{uuid.uuid4().hex[:12]}"
    try:
        admin = psycopg.connect("postgresql:///postgres", autocommit=True)
    except psycopg.OperationalError as error:
        raise RuntimeError("I7 requires a reachable local PostgreSQL server") from error
    with admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    database_url = f"postgresql:///{database}"
    try:
        with psycopg.connect(database_url) as connection:
            apply_migrations(connection)

        instant = datetime(2026, 8, 10, 18, 0, tzinfo=UTC)

        def connect() -> psycopg.Connection[tuple[object, ...]]:
            return psycopg.connect(database_url)

        tenant = TenantId("i7-biography")
        principal = PrincipalContext(
            tenant_id=tenant,
            principal_id=PrincipalId("i7-worker"),
            policy_version=1,
        )
        clock = FrozenClock(instant)
        evidence = EvidenceLedger(connect, clock=clock)
        source = SourceInstanceId("i7-company-signals")
        evidence.register_source(
            SourceDescriptor(
                tenant_id=tenant,
                source_instance_id=source,
                descriptor_version=1,
                source_type="synthetic",
                semantic_role="multi-step company biography",
                authority_notes="each signal states its own attribution and authority",
                freshness_notes="frozen I7 fixture",
                revision_capability=RevisionCapability.IMMUTABLE_EVENT,
            )
        )
        objects = ObjectRegistry(connect, evidence, clock=clock)
        objects.register(
            RegisterObjectRequest(
                tenant_id=tenant,
                kind=ObjectKind.PROJECT,
                canonical_name="Atlas",
            ),
            "i7-register-atlas",
        )
        retrieval = PostgresRetrieval(connect)
        memory = MemoryLedger(connect, clock=clock)
        journal = PostgresRunJournal(connect, clock=clock)
        jobs = PostgresAssimilationJobs(connect, clock=clock)
        provider = BiographyProvider()
        loop = SemanticLoop(
            provider,
            retrieval,
            retrieval,
            TrustedAdmission(evidence, objects),
            memory,
            journal,
        )
        worker = AssimilationWorker(
            evidence,
            retrieval,
            loop,
            jobs,
            clock=clock,
        )

        approval = _append_bound(
            evidence,
            objects,
            tenant,
            source,
            principal,
            "attributed-approval",
            "Maya reports that Legal approved Atlas.",
        )
        first = worker.run_once(tenant, principal, "i7-worker-1")
        assert first[0].job.terminal_outcome is not None
        assert (
            first[0].job.terminal_outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES
        )
        attributed = memory.current(tenant, principal)[0]
        assert attributed.meaning == "Maya reports that Legal approved Atlas."
        assert attributed.basis_evidence_ids == frozenset({approval.evidence_id})

        official = _append_bound(
            evidence,
            objects,
            tenant,
            source,
            principal,
            "official-corroboration",
            "The official approval record corroborates the Atlas approval.",
        )
        worker.run_once(tenant, principal, "i7-worker-2")
        supported = memory.current(tenant, principal)[0]
        assert supported.basis_evidence_ids == frozenset({approval.evidence_id})
        assert supported.corroborating_evidence_ids == frozenset({official.evidence_id})

        security = _append_bound(
            evidence,
            objects,
            tenant,
            source,
            principal,
            "security-clearance",
            "Security cleared Atlas after reviewing the launch controls.",
        )
        worker.run_once(tenant, principal, "i7-worker-3")
        current = memory.current(tenant, principal)
        assert len(current) == 2
        synthesis = next(
            item
            for item in current
            if item.meaning
            == "Atlas can launch because Legal approval and security clearance are both recorded."
        )
        assert synthesis.meaning == (
            "Atlas can launch because Legal approval and security clearance are both recorded."
        )
        assert synthesis.basis_evidence_ids == frozenset(
            {approval.evidence_id, security.evidence_id}
        )
        approval_memory = next(
            item for item in current if item.proposition_id != synthesis.proposition_id
        )
        assert approval_memory.corroborating_evidence_ids == frozenset({official.evidence_id})
        assert all(
            memory.history(tenant, item.proposition_id, principal).propositions == (item,)
            for item in current
        )
        assert jobs.telemetry(tenant).model_dump(exclude={"tenant_id"}) == {
            "total_jobs": 3,
            "running_jobs": 0,
            "retryable_jobs": 0,
            "completed_jobs": 3,
            "failed_jobs": 0,
            "total_attempts": 3,
        }
        with connect() as connection:
            published = connection.execute(
                "SELECT count(*) FROM evidence.route_outbox "
                "WHERE tenant_id = %s AND status = 'published'",
                (str(tenant),),
            ).fetchone()
            assert published is not None and published[0] == 3
        assert len(provider.requests) == 4
    finally:
        with psycopg.connect("postgresql:///postgres", autocommit=True) as cleanup:
            cleanup.execute(
                sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database))
            )

    print(
        "I7: PASS — three routed signals preserve one corroborated fact plus one multi-Evidence "
        "synthesis without granting assimilation false supersession authority"
    )
    print(
        "I7 is provider-free assimilation/recovery proof, not reconciliation, live-model quality, "
        "deployment or production operation."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
