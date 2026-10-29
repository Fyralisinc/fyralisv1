from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta

import psycopg
from psycopg import Connection

from fyralis.app.gmail_documents import GmailMessageProjectionService
from fyralis.evidence import EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId
from fyralis.objects import ObjectKind, ObjectRegistry
from tests.connectors.test_gmail_document_adapter import _adapted


def test_projection_persists_and_grounds_exact_message_and_thread_without_routes(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant,
) -> None:  # type: ignore[no-untyped-def]
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    evidence.register_source(
        SourceDescriptor(
            tenant_id="tenant-synthetic",
            source_instance_id="gmail:synthetic",
            descriptor_version=1,
            source_type="gmail",
            semantic_role="source-grounded mailbox message occurrence",
            authority_notes="provider-free exact Gmail custody",
            freshness_notes="one complete message content revision",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )
    objects = ObjectRegistry(connection_factory, evidence, clock=FrozenClock(instant))
    adapted = _adapted()
    projection_principal = PrincipalContext(
        tenant_id="tenant-synthetic",
        principal_id=PrincipalId(adapted.grounding_principal_id),
        policy_version=1,
    )
    ordinary_principal = PrincipalContext(
        tenant_id="tenant-synthetic",
        principal_id=PrincipalId("ordinary-company-user"),
        policy_version=1,
    )
    service = GmailMessageProjectionService(evidence, objects)

    first = service.project(
        adapted,
        principal=projection_principal,
        command_id="gmail-message-message-003-r1",
    )
    replay = service.project(
        adapted,
        principal=projection_principal,
        command_id="gmail-message-message-003-r1",
    )

    assert replay == first
    assert first.message_object_kind is ObjectKind.DOCUMENT
    assert first.thread_object_kind is ObjectKind.OTHER
    assert len(first.message_binding_ids) == first.document.section_count
    assert len(first.thread_binding_ids) == first.document.section_count
    assert first.actor_references == adapted.actor_references
    evidence_ids = frozenset(item.evidence_id for item in first.document.inserted_evidence)
    assert (
        evidence.visible_evidence_ids("tenant-synthetic", evidence_ids, ordinary_principal)
        == frozenset()
    )
    assert (
        evidence.claim_outbox(
            "tenant-synthetic", "think-worker", 100, instant + timedelta(minutes=1)
        )
        == ()
    )

    with psycopg.connect(postgres_database_url) as connection:
        document_routes = connection.execute(
            "SELECT status FROM evidence.document_route_outbox WHERE tenant_id=%s",
            ("tenant-synthetic",),
        ).fetchall()
        generic_routes = connection.execute(
            "SELECT count(*) FROM evidence.route_outbox WHERE tenant_id=%s",
            ("tenant-synthetic",),
        ).fetchone()
        readiness = connection.execute(
            "SELECT count(*) FROM evidence.route_readiness WHERE tenant_id=%s",
            ("tenant-synthetic",),
        ).fetchone()
        object_rows = connection.execute(
            "SELECT object_kind, canonical_name FROM objects.objects WHERE tenant_id=%s "
            "ORDER BY object_kind, canonical_name",
            ("tenant-synthetic",),
        ).fetchall()
        source_refs = connection.execute(
            "SELECT reference_namespace, reference_value FROM objects.object_source_refs "
            "WHERE tenant_id=%s ORDER BY reference_namespace",
            ("tenant-synthetic",),
        ).fetchall()
        binding_count = connection.execute(
            "SELECT count(*) FROM objects.evidence_binding_decisions WHERE tenant_id=%s",
            ("tenant-synthetic",),
        ).fetchone()

    assert document_routes == [("pending",)]
    assert generic_routes == (0,)
    assert readiness == (0,)
    assert object_rows == [
        ("document", "Gmail message message-003"),
        ("other", "Gmail thread thread-001"),
    ]
    assert source_refs == [
        ("gmail.mailbox_message.identity.v1", '[3,"operator@example.invalid","message-003"]'),
        ("gmail.mailbox_thread.identity.v1", '[3,"operator@example.invalid","thread-001"]'),
    ]
    assert binding_count == (first.document.section_count * 2,)


def test_projection_rejects_wrong_internal_principal_before_writes(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant,
) -> None:  # type: ignore[no-untyped-def]
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    evidence.register_source(
        SourceDescriptor(
            tenant_id="tenant-synthetic",
            source_instance_id="gmail:synthetic",
            descriptor_version=1,
            source_type="gmail",
            semantic_role="source-grounded mailbox message occurrence",
            authority_notes="provider-free exact Gmail custody",
            freshness_notes="one complete message content revision",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )
    adapted = _adapted()
    service = GmailMessageProjectionService(
        evidence,
        ObjectRegistry(connection_factory, evidence, clock=FrozenClock(instant)),
    )

    try:
        service.project(
            adapted,
            principal=PrincipalContext(
                tenant_id="tenant-synthetic",
                principal_id=PrincipalId("ordinary-company-user"),
                policy_version=1,
            ),
            command_id="wrong-principal",
        )
    except ValueError as error:
        assert "grounding authority" in str(error)
    else:
        raise AssertionError("ordinary principal projected internal-only Gmail Evidence")

    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT count(*) FROM evidence.document_revisions WHERE tenant_id=%s",
            ("tenant-synthetic",),
        ).fetchone() == (0,)
