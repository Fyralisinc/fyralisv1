#!/usr/bin/env python3
import subprocess
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from psycopg import sql

from fyralis.evaluation import ReferenceAdmission, ReferenceEvidence, ReferenceMemory
from fyralis.evidence import (
    EvidenceCandidate,
    EvidenceKind,
    EvidenceLedger,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.foundation import (
    AccessLabel,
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
from fyralis.objects import ObjectKind, ObjectRegistry, RegisterObjectRequest
from fyralis.semantic_loop import (
    AdmissionContext,
    IssuedEvidence,
    IssuedObject,
    RememberCall,
    TrustedAdmission,
)
from scripts.migrate import apply_migrations

ROOT = Path(__file__).resolve().parents[1]


def _run_i2() -> None:
    subprocess.run([sys.executable, str(ROOT / "scripts" / "run_i2.py")], check=True)


def main() -> int:
    _run_i2()
    database = f"fyralis_i3_{uuid.uuid4().hex[:12]}"
    try:
        admin = psycopg.connect("postgresql:///postgres", autocommit=True)
    except psycopg.OperationalError as error:
        raise RuntimeError("I3 requires a reachable local PostgreSQL server") from error
    with admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    database_url = f"postgresql:///{database}"
    try:
        with psycopg.connect(database_url) as connection:
            apply_migrations(connection)

        instant = datetime(2026, 8, 9, 12, 0, tzinfo=UTC)

        def connect() -> psycopg.Connection[tuple[object, ...]]:
            return psycopg.connect(database_url)

        tenant = TenantId("i3-tenant")
        principal = PrincipalContext(
            tenant_id=tenant,
            principal_id=PrincipalId("i3-principal"),
            policy_version=1,
        )
        source = SourceInstanceId("i3-synthetic")
        evidence_ledger = EvidenceLedger(connect, clock=FrozenClock(instant))
        evidence_ledger.register_source(
            SourceDescriptor(
                tenant_id=tenant,
                source_instance_id=source,
                descriptor_version=1,
                source_type="synthetic",
                semantic_role="first-party statement",
                authority_notes="authoritative for the attributed statement",
                freshness_notes="synchronous I3 fixture",
                revision_capability=RevisionCapability.IMMUTABLE_EVENT,
            )
        )
        evidence = evidence_ledger.append(
            EvidenceCandidate(
                tenant_id=tenant,
                source_instance_id=source,
                source_item_key="approval",
                revision_key="r1",
                kind=EvidenceKind.MESSAGE,
                content="Maya Chen says Legal approved Atlas.",
                source_locator="synthetic://i3/approval",
                access=AccessLabel(tenant_id=tenant),
            ),
            "i3-evidence",
        ).evidence
        objects = ObjectRegistry(connect, evidence_ledger, clock=FrozenClock(instant))
        maya = objects.register(
            RegisterObjectRequest(
                tenant_id=tenant,
                kind=ObjectKind.PERSON,
                canonical_name="Maya Chen",
            ),
            "i3-maya",
        ).object
        legal = objects.register(
            RegisterObjectRequest(
                tenant_id=tenant,
                kind=ObjectKind.ORGANIZATION,
                canonical_name="Legal",
            ),
            "i3-legal",
        ).object
        atlas = objects.register(
            RegisterObjectRequest(
                tenant_id=tenant,
                kind=ObjectKind.PROJECT,
                canonical_name="Atlas",
            ),
            "i3-atlas",
        ).object
        evidence_handle = RunHandle(kind=HandleKind.EVIDENCE, token="e1")
        context = AdmissionContext(
            tenant_id=tenant,
            semantic_run_id=RunId("i3-semantic-run"),
            principal=principal,
            object_registry_version=objects.object_registry_version(tenant),
            evidence=(
                IssuedEvidence(
                    handle=evidence_handle,
                    evidence_id=evidence.evidence_id,
                    bound_object_ids=(maya.object_id, legal.object_id, atlas.object_id),
                ),
            ),
            objects=(
                IssuedObject(
                    handle=RunHandle(kind=HandleKind.OBJECT, token="o1"),
                    object_id=maya.object_id,
                    kind=ObjectKind.PERSON,
                ),
                IssuedObject(
                    handle=RunHandle(kind=HandleKind.OBJECT, token="o2"),
                    object_id=legal.object_id,
                    kind=ObjectKind.ORGANIZATION,
                ),
                IssuedObject(
                    handle=RunHandle(kind=HandleKind.OBJECT, token="o3"),
                    object_id=atlas.object_id,
                    kind=ObjectKind.PROJECT,
                ),
            ),
        )
        bound = TrustedAdmission(evidence_ledger, objects).bind(
            (RememberCall(statement="Maya Chen says Legal approved Atlas. ⟦e1⟧"),),
            context,
        )
        memory = MemoryLedger(connect, clock=FrozenClock(instant))
        commit = memory.apply(bound.batch, bound.context)
        proposition = memory.get(tenant, commit.created_proposition_ids[0], principal)
        assert proposition is not None
        assert proposition.meaning == "Maya Chen says Legal approved Atlas."
        assert proposition.object_ids == frozenset(
            {maya.object_id, legal.object_id, atlas.object_id}
        )
        assert proposition.basis_evidence_ids == frozenset({evidence.evidence_id})

        reference = ReferenceMemory()
        reference.apply(
            tenant_id=tenant,
            command_id="i3-semantic-run",
            at=instant,
            batch=bound.batch,
            admission=ReferenceAdmission(
                evidence={
                    evidence.evidence_id: ReferenceEvidence(
                        evidence.evidence_id,
                        evidence.candidate.access,
                    )
                },
                objects=frozenset({maya.object_id, legal.object_id, atlas.object_id}),
            ),
        )
        expected = reference.current(tenant)[0]
        assert proposition.meaning == expected.meaning
        assert proposition.object_ids == expected.object_ids
        assert proposition.basis_evidence_ids == expected.basis_evidence_ids
        assert memory.apply(bound.batch, bound.context) == commit
    finally:
        with psycopg.connect("postgresql:///postgres", autocommit=True) as cleanup:
            cleanup.execute(
                sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database))
            )

    print("I3: PASS — cited calls, trusted grounding/binding, atomic Memory and reference parity")
    print("I3 makes no Retrieval ranking, live-model quality or production claim.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
