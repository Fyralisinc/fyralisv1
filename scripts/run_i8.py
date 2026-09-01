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
    RunId,
    SourceInstanceId,
    TenantId,
)
from fyralis.memory import MemoryLedger
from fyralis.objects import (
    BindEvidenceRequest,
    Mention,
    MergeObjectsRequest,
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
)
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    PostgresRunJournal,
    RememberCall,
    ReplaceCall,
    SemanticDisposition,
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
    ReconciliationStatus,
    ReconciliationWorker,
)
from scripts.migrate import apply_migrations

ROOT = Path(__file__).resolve().parents[1]


class I8Provider:
    """Deterministic correction biography; never a live-model quality claim."""

    def __init__(self) -> None:
        self.requests: list[SemanticTurnRequest] = []

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        self.requests.append(request)
        trigger = request.context.trigger.evidence_handle
        if request.mode.value == "assimilate":
            assert trigger is not None
            return _finalize(
                RememberCall(statement=f"Atlas launch is approved for August 9. ⟦{trigger.token}⟧")
            )
        target = request.context.directly_affected_propositions[0].handle
        if trigger is not None:
            return _finalize(
                ReplaceCall(
                    target=target,
                    statement=(f"Atlas launch is approved for August 16. ⟦{trigger.token}⟧"),
                )
            )
        evidence = next(
            item.handle for item in request.context.visible_evidence if "August 16" in item.content
        )
        return _finalize(
            ReplaceCall(
                target=target,
                statement=(f"Atlas Program launch is approved for August 16. ⟦{evidence.token}⟧"),
            )
        )


def _finalize(*actions: object) -> SemanticTurnResponse:
    return SemanticTurnResponse.model_validate({"calls": actions})


def _run_i7() -> None:
    subprocess.run([sys.executable, str(ROOT / "scripts" / "run_i7.py")], check=True)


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
            source_locator=f"synthetic://i8/atlas-launch-date/{revision}",
            access=AccessLabel(tenant_id=tenant),
        ),
        f"i8-append-{revision}",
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
        f"i8-bind-{revision}",
    )
    return evidence


def main() -> int:
    _run_i7()
    database = f"fyralis_i8_{uuid.uuid4().hex[:12]}"
    try:
        admin = psycopg.connect("postgresql:///postgres", autocommit=True)
    except psycopg.OperationalError as error:
        raise RuntimeError("I8 requires a reachable local PostgreSQL server") from error
    with admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    database_url = f"postgresql:///{database}"
    try:
        with psycopg.connect(database_url) as connection:
            apply_migrations(connection)

        instant = datetime(2026, 8, 10, 20, 0, tzinfo=UTC)

        def connect() -> psycopg.Connection[tuple[object, ...]]:
            return psycopg.connect(database_url)

        tenant = TenantId("i8-biography")
        principal = PrincipalContext(
            tenant_id=tenant,
            principal_id=PrincipalId("i8-worker"),
            policy_version=1,
        )
        clock = FrozenClock(instant)
        evidence = EvidenceLedger(connect, clock=clock)
        source = SourceInstanceId("i8-launch-record")
        evidence.register_source(
            SourceDescriptor(
                tenant_id=tenant,
                source_instance_id=source,
                descriptor_version=1,
                source_type="synthetic",
                semantic_role="authoritative launch approval record",
                authority_notes="authoritative for launch approval date",
                freshness_notes="frozen I8 correction biography",
                revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
            )
        )
        objects = ObjectRegistry(connect, evidence, clock=clock)
        atlas = objects.register(
            RegisterObjectRequest(
                tenant_id=tenant,
                kind=ObjectKind.PROJECT,
                canonical_name="Atlas",
            ),
            "i8-register-atlas",
        ).object
        retrieval = PostgresRetrieval(connect)
        memory = MemoryLedger(connect, clock=clock)
        journal = PostgresRunJournal(connect, clock=clock)
        provider = I8Provider()
        loop = SemanticLoop(
            provider,
            retrieval,
            retrieval,
            TrustedAdmission(evidence, objects),
            memory,
            journal,
        )

        initial = _append_bound(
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
        initial_result = assimilation.run_once(tenant, principal, "i8-assimilation")
        assert initial_result[0].job.terminal_outcome is not None
        assert initial_result[0].job.terminal_outcome.disposition == (
            SemanticDisposition.COMPLETED_WITH_WRITES
        )
        original = memory.current(tenant, principal)[0]
        assert original.basis_evidence_ids == frozenset({initial.evidence_id})

        revised = _append_bound(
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
        store = PostgresReconciliationStore(
            connect,
            evidence,
            memory,
            objects,
            clock=clock,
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
        source_scope = reconciliation.route_evidence_once(tenant, principal, "i8-source-router")
        assert source_scope is not None
        assert source_scope.status == ReconciliationStatus.PENDING
        assert len(source_scope.targets) == 1
        pending = store.coverage_for_scope(tenant, source_scope.scope_id, principal)
        pending_context = retrieval.bootstrap(
            tenant,
            principal,
            BootstrapRequest(
                mode=BootstrapMode.ANSWER,
                scope_id=RunId("i8-source-pending-answer"),
                question="When is the Atlas launch approved?",
                reconciliation_coverage=pending,
            ),
        )
        assert not pending_context.unsettled_reconciliation_coverage.complete
        source_result = reconciliation.work_once(tenant, principal, "i8-source-target-worker")
        assert source_result[0].scope.status == ReconciliationStatus.COMPLETE
        corrected = memory.current(tenant, principal)[0]
        assert corrected.meaning == "Atlas launch is approved for August 16."
        assert corrected.basis_evidence_ids == frozenset({revised.evidence_id})

        atlas_program = objects.register(
            RegisterObjectRequest(
                tenant_id=tenant,
                kind=ObjectKind.PROJECT,
                canonical_name="Atlas Program",
            ),
            "i8-register-atlas-program",
        ).object
        merge = objects.merge(
            MergeObjectsRequest(
                tenant_id=tenant,
                source_object_id=atlas.object_id,
                target_object_id=atlas_program.object_id,
                expected_object_registry_version=2,
            ),
            "i8-merge-atlas-program",
        )
        merge_scope = reconciliation.route_object_once(tenant, principal, "i8-object-router")
        assert merge_scope is not None
        assert merge_scope.status == ReconciliationStatus.PENDING
        merge_pending = store.coverage_for_scope(tenant, merge_scope.scope_id, principal)
        assert not merge_pending.complete and len(merge_pending.pending_target_ids) == 1
        merge_result = reconciliation.work_once(tenant, principal, "i8-object-target-worker")
        assert merge_result[0].scope.status == ReconciliationStatus.COMPLETE

        current = memory.current(tenant, principal)
        assert len(current) == 1
        assert current[0].meaning == "Atlas Program launch is approved for August 16."
        assert current[0].object_ids == frozenset({atlas_program.object_id})
        history = memory.history(tenant, original.proposition_id, principal).propositions
        assert len(history) == 3
        assert [item.meaning for item in history] == [
            "Atlas launch is approved for August 9.",
            "Atlas launch is approved for August 16.",
            "Atlas Program launch is approved for August 16.",
        ]
        assert sum(item.is_current for item in history) == 1
        assert evidence.get(tenant, initial.evidence_id, principal) == initial
        assert evidence.get(tenant, revised.evidence_id, principal) == revised
        assert objects.get_merge(tenant, merge.merge.merge_id, principal) == merge.merge
        representative = objects.representative(tenant, atlas.object_id, principal)
        assert representative is not None
        assert representative.object_id == atlas_program.object_id
        assert store.coverage_for_scope(tenant, source_scope.scope_id, principal).complete
        assert store.coverage_for_scope(tenant, merge_scope.scope_id, principal).complete
        telemetry = store.telemetry(tenant)
        assert telemetry.complete_scopes == 2
        assert telemetry.unsettled_targets == 0
        with connect() as connection:
            evidence_routes = connection.execute(
                "SELECT count(*) FROM evidence.route_outbox "
                "WHERE tenant_id = %s AND status = 'published'",
                (str(tenant),),
            ).fetchone()
            object_routes = connection.execute(
                "SELECT count(*) FROM objects.object_outbox "
                "WHERE tenant_id = %s AND event_kind = 'object_merged' "
                "AND status = 'published'",
                (str(tenant),),
            ).fetchone()
            assert evidence_routes is not None and evidence_routes[0] == 2
            assert object_routes is not None and object_routes[0] == 1
        assert len(provider.requests) == 3
    finally:
        with psycopg.connect("postgresql:///postgres", autocommit=True) as cleanup:
            cleanup.execute(
                sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database))
            )

    print(
        "I8: PASS — source and Object-identity correction move through explicit pending scopes "
        "to settled current Memory with complete Evidence, binding, merge and semantic history"
    )
    print(
        "I8 is provider-free reconciliation/recovery proof, not live-model quality, deployment "
        "or production operation."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
