#!/usr/bin/env python3
import subprocess
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from psycopg import sql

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
    PrincipalContext,
    PrincipalId,
    SourceInstanceId,
    TenantId,
)
from fyralis.objects import (
    AddAliasRequest,
    BindEvidenceRequest,
    Mention,
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
    ResolutionKind,
    SourceReferenceInput,
)
from scripts.migrate import apply_migrations

ROOT = Path(__file__).resolve().parents[1]


def _run_i1() -> None:
    subprocess.run([sys.executable, str(ROOT / "scripts" / "run_i1.py")], check=True)


def main() -> int:
    _run_i1()
    database = f"fyralis_i2_{uuid.uuid4().hex[:12]}"
    try:
        admin = psycopg.connect("postgresql:///postgres", autocommit=True)
    except psycopg.OperationalError as error:
        raise RuntimeError("I2 requires a reachable local PostgreSQL server") from error
    with admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    database_url = f"postgresql:///{database}"
    try:
        with psycopg.connect(database_url) as connection:
            apply_migrations(connection)

        instant = datetime(2026, 8, 9, 12, 0, tzinfo=UTC)

        def connect() -> psycopg.Connection[tuple[object, ...]]:
            return psycopg.connect(database_url)

        tenant = TenantId("i2-tenant")
        source = SourceInstanceId("i2-synthetic")
        ledger = EvidenceLedger(connect, clock=FrozenClock(instant))
        ledger.register_source(
            SourceDescriptor(
                tenant_id=tenant,
                source_instance_id=source,
                descriptor_version=1,
                source_type="synthetic",
                semantic_role="operational record",
                authority_notes="authoritative for this I2 fixture",
                freshness_notes="synchronous synthetic delivery",
                revision_capability=RevisionCapability.IMMUTABLE_EVENT,
            )
        )

        def append(item: str, content: str):  # type: ignore[no-untyped-def]
            return ledger.append(
                EvidenceCandidate(
                    tenant_id=tenant,
                    source_instance_id=source,
                    source_item_key=item,
                    revision_key="r1",
                    kind=EvidenceKind.TICKET,
                    content=content,
                    source_locator=f"synthetic://{item}",
                    access=AccessLabel(tenant_id=tenant),
                ),
                f"evidence-{item}",
            ).evidence

        exact_evidence = append("exact", "Atlas is blocked.")
        ambiguous_evidence = append("ambiguous", "Atlas needs review.")
        registry = ObjectRegistry(connect, ledger, clock=FrozenClock(instant))
        reference = SourceReferenceInput(
            source_instance_id=source,
            namespace="project-id",
            value="ATLAS-1",
        )
        first = registry.register(
            RegisterObjectRequest(
                tenant_id=tenant,
                kind=ObjectKind.PROJECT,
                canonical_name="Atlas Project",
                source_reference=reference,
            ),
            "object-atlas-project",
        )
        second = registry.register(
            RegisterObjectRequest(
                tenant_id=tenant,
                kind=ObjectKind.SYSTEM,
                canonical_name="Atlas System",
            ),
            "object-atlas-system",
        )
        for index, item in enumerate((first, second), start=1):
            registry.add_alias(
                AddAliasRequest(
                    tenant_id=tenant,
                    object_id=item.object.object_id,
                    alias="Atlas",
                ),
                f"atlas-alias-{index}",
            )
        principal = PrincipalContext(
            tenant_id=tenant,
            principal_id=PrincipalId("i2-principal"),
            policy_version=1,
        )
        exact = registry.bind(
            BindEvidenceRequest(
                tenant_id=tenant,
                evidence_id=exact_evidence.evidence_id,
                mention=Mention(text="Atlas", start=0, end=5),
                resolver_version="source-ref-v1",
                principal=principal,
                source_reference=reference,
            ),
            "bind-exact",
        )
        ambiguous = registry.bind(
            BindEvidenceRequest(
                tenant_id=tenant,
                evidence_id=ambiguous_evidence.evidence_id,
                mention=Mention(text="Atlas", start=0, end=5),
                resolver_version="exact-alias-v1",
                principal=principal,
            ),
            "bind-ambiguous",
        )
        assert exact.binding.resolution_kind == ResolutionKind.RESOLVED
        assert exact.binding.object_ids == (first.object.object_id,)
        assert ambiguous.binding.resolution_kind == ResolutionKind.AMBIGUOUS
        assert set(ambiguous.binding.object_ids) == {
            first.object.object_id,
            second.object.object_id,
        }
        assert ledger.get(tenant, ambiguous_evidence.evidence_id, principal) == ambiguous_evidence
        with psycopg.connect(database_url) as connection:
            object_count = connection.execute("SELECT count(*) FROM objects.objects").fetchone()
            binding_count = connection.execute(
                "SELECT count(*) FROM objects.evidence_binding_decisions"
            ).fetchone()
            current_count = connection.execute(
                "SELECT count(*) FROM objects.current_evidence_bindings"
            ).fetchone()
            assert object_count == (2,)
            assert binding_count == (2,)
            assert current_count == (2,)
    finally:
        with psycopg.connect("postgresql:///postgres", autocommit=True) as cleanup:
            cleanup.execute(
                sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database))
            )

    print("I2: PASS — committed Evidence, exact Objects/bindings, explicit ambiguity")
    print("I2 makes no Memory, retrieval, model-quality or production claim.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
