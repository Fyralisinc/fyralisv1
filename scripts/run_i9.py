#!/usr/bin/env python3
import json
import subprocess
import sys
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from psycopg import sql

from fyralis.answering import GroundedAnswer, QuestionAnsweringService, QuestionRequest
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
)
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    PostgresRunJournal,
    RememberCall,
    ReplaceCall,
    SemanticLoop,
    SemanticTurnRequest,
    SemanticTurnResponse,
    TrustedAdmission,
)
from fyralis.workflows import (
    AssimilationWorker,
    PostgresAssimilationJobs,
    PostgresReconciliationStore,
    ReconciliationImpactSelector,
    ReconciliationWorker,
)
from scripts.migrate import apply_migrations

ROOT = Path(__file__).resolve().parents[1]
RECEIPT = ROOT / "artifacts" / "i9-provider-free-20260810.json"
ConnectionFactory = Callable[[], psycopg.Connection[tuple[object, ...]]]


class I9Provider:
    """Deterministic correction and question biography; not model-quality proof."""

    def __init__(self) -> None:
        self.requests: list[SemanticTurnRequest] = []

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        self.requests.append(request)
        if request.mode.value == "question":
            current = request.context.current_propositions[0]
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text=current.meaning,
                                factual=True,
                                citation_handles=(current.basis_evidence_handles[0],),
                            ),
                        ),
                        coverage_statement="provider text is not released",
                    ),
                )
            )
        trigger = request.context.trigger.evidence_handle
        assert trigger is not None
        if request.mode.value == "assimilate":
            action = RememberCall(
                statement=f"Atlas launch is approved for August 9. ⟦{trigger.token}⟧"
            )
        else:
            action = ReplaceCall(
                target=request.context.directly_affected_propositions[0].handle,
                statement=f"Atlas launch is approved for August 16. ⟦{trigger.token}⟧",
            )
        return SemanticTurnResponse.model_validate({"calls": (action,)})


def _run_i8() -> None:
    subprocess.run([sys.executable, str(ROOT / "scripts" / "run_i8.py")], check=True)


def _append_bound(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    tenant: TenantId,
    source: SourceInstanceId,
    principal: PrincipalContext,
    *,
    revision: str,
    order: int,
    content: str,
    predecessor: str | None = None,
) -> Evidence:
    evidence = ledger.append(
        EvidenceCandidate(
            tenant_id=tenant,
            source_instance_id=source,
            source_item_key="atlas-launch-date",
            revision_key=revision,
            predecessor_revision_key=predecessor,
            revision_order=order,
            kind=EvidenceKind.TICKET,
            content=content,
            source_locator=f"synthetic://i9/atlas-launch-date/{revision}",
            access=AccessLabel(tenant_id=tenant),
        ),
        f"i9-append-{revision}",
    ).evidence
    registry.bind(
        BindEvidenceRequest(
            tenant_id=tenant,
            evidence_id=evidence.evidence_id,
            mention=Mention(text="Atlas", start=0, end=5),
            resolver_version="exact-v1",
            principal=principal,
        ),
        f"i9-bind-{revision}",
    )
    return evidence


def _canonical_counts(
    connect: ConnectionFactory,
    tenant: TenantId,
) -> tuple[tuple[str, int], ...]:
    with connect() as connection:
        tables = connection.execute(
            """
            SELECT table_schema, table_name
            FROM information_schema.columns
            WHERE table_schema IN ('evidence', 'objects', 'memory')
              AND column_name = 'tenant_id'
            ORDER BY table_schema, table_name
            """
        ).fetchall()
        counts: list[tuple[str, int]] = []
        for schema_name, table_name in tables:
            row = connection.execute(
                sql.SQL("SELECT count(*) FROM {}.{} WHERE tenant_id = %s").format(
                    sql.Identifier(str(schema_name)),
                    sql.Identifier(str(table_name)),
                ),
                (str(tenant),),
            ).fetchone()
            assert row is not None
            counts.append((f"{schema_name}.{table_name}", int(row[0])))
    return tuple(counts)


def _ask_read_only(
    service: QuestionAnsweringService,
    connect: ConnectionFactory,
    tenant: TenantId,
    principal: PrincipalContext,
    run_id: str,
) -> GroundedAnswer:
    before = _canonical_counts(connect, tenant)
    answer = service.ask(
        QuestionRequest(
            tenant_id=tenant,
            question_run_id=RunId(run_id),
            principal=principal,
            question="When is the Atlas launch approved?",
        )
    )
    assert _canonical_counts(connect, tenant) == before
    return answer


def main() -> int:
    _run_i8()
    database = f"fyralis_i9_{uuid.uuid4().hex[:12]}"
    try:
        admin = psycopg.connect("postgresql:///postgres", autocommit=True)
    except psycopg.OperationalError as error:
        raise RuntimeError("I9 requires a reachable local PostgreSQL server") from error
    with admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    database_url = f"postgresql:///{database}"
    try:
        with psycopg.connect(database_url) as connection:
            apply_migrations(connection)

        def connect() -> psycopg.Connection[tuple[object, ...]]:
            return psycopg.connect(database_url)

        tenant = TenantId("i9-biography")
        principal = PrincipalContext(
            tenant_id=tenant,
            principal_id=PrincipalId("i9-reader"),
            policy_version=1,
        )
        clock = FrozenClock(datetime(2026, 8, 10, 21, 0, tzinfo=UTC))
        evidence = EvidenceLedger(connect, clock=clock)
        source = SourceInstanceId("i9-launch-record")
        evidence.register_source(
            SourceDescriptor(
                tenant_id=tenant,
                source_instance_id=source,
                descriptor_version=1,
                source_type="synthetic",
                semantic_role="authoritative launch approval record",
                authority_notes="authoritative for the launch approval date",
                freshness_notes="frozen I9 correction biography",
                revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
            )
        )
        objects = ObjectRegistry(connect, evidence, clock=clock)
        objects.register(
            RegisterObjectRequest(
                tenant_id=tenant,
                kind=ObjectKind.PROJECT,
                canonical_name="Atlas",
            ),
            "i9-register-atlas",
        )
        retrieval = PostgresRetrieval(connect)
        memory = MemoryLedger(connect, clock=clock)
        journal = PostgresRunJournal(connect, clock=clock)
        provider = I9Provider()
        loop = SemanticLoop(
            provider,
            retrieval,
            retrieval,
            TrustedAdmission(evidence, objects),
            memory,
            journal,
        )
        initial_evidence = _append_bound(
            evidence,
            objects,
            tenant,
            source,
            principal,
            revision="r1",
            order=1,
            content="Atlas launch is approved for August 9.",
        )
        assimilation = AssimilationWorker(
            evidence,
            retrieval,
            loop,
            PostgresAssimilationJobs(connect, clock=clock),
            clock=clock,
        )
        assert assimilation.run_once(tenant, principal, "i9-assimilation")

        store = PostgresReconciliationStore(
            connect,
            evidence,
            memory,
            objects,
            clock=clock,
        )
        service = QuestionAnsweringService(retrieval, loop, store, evidence)
        initial_answer = _ask_read_only(service, connect, tenant, principal, "i9-question-initial")
        assert "August 9" in initial_answer.rendered_text
        assert initial_answer.segments[0].citations[0].evidence_id == initial_evidence.evidence_id
        assert initial_answer.resolved_object_names == ("Atlas",)

        corrected_evidence = _append_bound(
            evidence,
            objects,
            tenant,
            source,
            principal,
            revision="r2",
            predecessor="r1",
            order=2,
            content="Atlas launch is approved for August 16.",
        )
        reconciliation = ReconciliationWorker(
            evidence,
            objects,
            evidence,
            objects,
            ReconciliationImpactSelector(memory),
            retrieval,
            loop,
            store,
            clock=clock,
        )
        scope = reconciliation.route_evidence_once(tenant, principal, "i9-source-router")
        assert scope is not None
        pending_answer = _ask_read_only(service, connect, tenant, principal, "i9-question-pending")
        assert "August 9" in pending_answer.rendered_text
        assert "Canonical semantic processing is incomplete" in (pending_answer.coverage_statement)

        assert reconciliation.work_once(tenant, principal, "i9-source-worker")
        corrected_answer = _ask_read_only(
            service, connect, tenant, principal, "i9-question-corrected"
        )
        assert "August 16" in corrected_answer.rendered_text
        assert corrected_answer.segments[0].citations[0].evidence_id == (
            corrected_evidence.evidence_id
        )
        assert "Canonical semantic processing is incomplete" not in (
            corrected_answer.coverage_statement
        )

        with connect() as connection:
            question_runs = connection.execute(
                "SELECT count(*) FROM semantic_runs.runs "
                "WHERE tenant_id = %s AND mode = 'question' AND status = 'completed'",
                (str(tenant),),
            ).fetchone()
        assert question_runs is not None and question_runs[0] == 3
        receipt = {
            "gate": "I9",
            "provider": "scripted",
            "question": "When is the Atlas launch approved?",
            "initial": initial_answer.model_dump(mode="json"),
            "pending": pending_answer.model_dump(mode="json"),
            "corrected": corrected_answer.model_dump(mode="json"),
            "question_journal_runs": int(question_runs[0]),
            "zero_canonical_writes_during_questions": True,
        }
        RECEIPT.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    finally:
        with psycopg.connect("postgresql:///postgres", autocommit=True) as cleanup:
            cleanup.execute(
                sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database))
            )

    print(
        "I9: PASS — one question before, during and after correction returns canonical Evidence "
        "citations, trusted reconciliation coverage and zero company-memory writes"
    )
    print(
        "I9 is provider-free grounded-QA composition proof, not live-model quality, deployment "
        "or production operation."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
