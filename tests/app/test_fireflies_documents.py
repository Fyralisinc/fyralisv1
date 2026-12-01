from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import psycopg
from psycopg import Connection

from fyralis.app.fireflies_documents import (
    FirefliesMeetingAccessService,
    FirefliesMeetingAnalysisProjectionService,
    FirefliesMeetingProjectionService,
)
from fyralis.connectors import adapt_fireflies_analysis_v1, derive_fireflies_meeting_access_v1
from fyralis.evidence import EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId
from fyralis.objects import ObjectKind, ObjectRegistry
from tests.connectors.test_fireflies_access import _dossier, _policy
from tests.connectors.test_fireflies_analysis_adapter import _dossier as _analysis_dossier
from tests.connectors.test_fireflies_document_adapter import _adapted, _configuration


def test_projection_persists_and_exactly_grounds_meeting_but_cannot_route_to_think(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant,
) -> None:  # type: ignore[no-untyped-def]
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    evidence.register_source(
        SourceDescriptor(
            tenant_id="tenant-synthetic",
            source_instance_id="fireflies:synthetic",
            descriptor_version=1,
            source_type="fireflies",
            semantic_role="source-grounded meeting transcript",
            authority_notes="provider-free exact transcript custody",
            freshness_notes="initial complete transcript revision",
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
    service = FirefliesMeetingProjectionService(evidence, objects)

    first = service.project(
        adapted,
        principal=projection_principal,
        command_id="fireflies-meeting-meeting-synthetic-001-r1",
    )
    replay = service.project(
        adapted,
        principal=projection_principal,
        command_id="fireflies-meeting-meeting-synthetic-001-r1",
    )

    assert replay == first
    assert first.document.section_count == 2
    assert first.document_object_kind is ObjectKind.MEETING
    assert len(first.meeting_binding_ids) == first.document.section_count
    assert first.actor_references == adapted.actor_references
    evidence_ids = frozenset(item.evidence_id for item in first.document.inserted_evidence)
    assert (
        evidence.visible_evidence_ids("tenant-synthetic", evidence_ids, ordinary_principal)
        == frozenset()
    )
    assert (
        evidence.claim_outbox(
            "tenant-synthetic",
            "think-worker",
            100,
            instant + timedelta(minutes=1),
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
        grounding_work = connection.execute(
            "SELECT count(*) FROM ingestion.grounding_readiness_work WHERE tenant_id=%s",
            ("tenant-synthetic",),
        ).fetchone()
        object_rows = connection.execute(
            "SELECT object_kind, canonical_name FROM objects.objects WHERE tenant_id=%s",
            ("tenant-synthetic",),
        ).fetchall()
        source_refs = connection.execute(
            """
            SELECT reference_namespace, reference_value
            FROM objects.object_source_refs WHERE tenant_id=%s
            """,
            ("tenant-synthetic",),
        ).fetchall()
        binding_count = connection.execute(
            "SELECT count(*) FROM objects.evidence_binding_decisions WHERE tenant_id=%s",
            ("tenant-synthetic",),
        ).fetchone()

    assert document_routes == [("pending",)]
    assert generic_routes == (0,)
    assert readiness == (0,)
    assert grounding_work == (0,)
    assert object_rows == [("meeting", "Synthetic launch review")]
    assert source_refs == [("fireflies.transcript.id", "meeting-synthetic-001")]
    assert binding_count == (first.document.section_count,)


def test_projection_rejects_tampered_primary_claim_before_writes(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant,
) -> None:  # type: ignore[no-untyped-def]
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    evidence.register_source(
        SourceDescriptor(
            tenant_id="tenant-synthetic",
            source_instance_id="fireflies:synthetic",
            descriptor_version=1,
            source_type="fireflies",
            semantic_role="source-grounded meeting transcript",
            authority_notes="provider-free exact transcript custody",
            freshness_notes="initial complete transcript revision",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )
    adapted = _adapted()
    attributes = dict(adapted.occurrence.attributes)
    attributes["source_primary_reference_value"] = "substituted"
    tampered = adapted.model_copy(
        update={
            "occurrence": adapted.occurrence.model_copy(
                update={"attributes": tuple(sorted(attributes.items()))}
            )
        }
    )
    service = FirefliesMeetingProjectionService(
        evidence,
        ObjectRegistry(connection_factory, evidence, clock=FrozenClock(instant)),
    )
    principal = PrincipalContext(
        tenant_id="tenant-synthetic",
        principal_id=PrincipalId(adapted.grounding_principal_id),
        policy_version=1,
    )

    try:
        service.project(tampered, principal=principal, command_id="tampered")
    except ValueError as error:
        assert "primary claim" in str(error)
    else:
        raise AssertionError("tampered primary claim was accepted")

    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT count(*) FROM evidence.document_revisions WHERE tenant_id=%s",
            ("tenant-synthetic",),
        ).fetchone() == (0,)


def test_current_access_reveals_then_immediately_hides_stored_evidence(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant,
) -> None:  # type: ignore[no-untyped-def]
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    evidence.register_source(
        SourceDescriptor(
            tenant_id="tenant-synthetic",
            source_instance_id="fireflies:synthetic",
            descriptor_version=1,
            source_type="fireflies",
            semantic_role="source-grounded meeting transcript",
            authority_notes="provider-free exact transcript custody",
            freshness_notes="initial complete transcript revision",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )
    adapted = _adapted()
    projection = FirefliesMeetingProjectionService(
        evidence,
        ObjectRegistry(connection_factory, evidence, clock=FrozenClock(instant)),
    ).project(
        adapted,
        principal=PrincipalContext(
            tenant_id="tenant-synthetic",
            principal_id=PrincipalId(adapted.grounding_principal_id),
            policy_version=1,
        ),
        command_id="project-fireflies-access-test",
    )
    service = FirefliesMeetingAccessService(evidence)
    configuration = _configuration()
    policy = _policy(configuration)
    access_time = datetime(2026, 10, 29, tzinfo=UTC)
    allowed = derive_fireflies_meeting_access_v1(
        _dossier(configuration), configuration, policy, observed_at=access_time
    )
    first = service.apply(adapted, allowed, command_id="fireflies-access-allowed-v1")
    replay = service.apply(adapted, allowed, command_id="fireflies-access-allowed-v1")
    evidence_ids = frozenset(item.evidence_id for item in projection.document.inserted_evidence)
    operator = PrincipalContext(
        tenant_id="tenant-synthetic",
        principal_id=PrincipalId("person-operator"),
        policy_version=1,
    )
    guest = PrincipalContext(
        tenant_id="tenant-synthetic",
        principal_id=PrincipalId("person-guest"),
        policy_version=1,
    )

    assert replay == first
    assert evidence.visible_evidence_ids("tenant-synthetic", evidence_ids, operator) == evidence_ids
    assert evidence.visible_evidence_ids("tenant-synthetic", evidence_ids, guest) == evidence_ids

    owner_only = derive_fireflies_meeting_access_v1(
        _dossier(configuration, "owner-only-synthetic"),
        configuration,
        policy,
        observed_at=access_time + timedelta(minutes=1),
    )
    service.apply(adapted, owner_only, command_id="fireflies-access-owner-v2")
    assert evidence.visible_evidence_ids("tenant-synthetic", evidence_ids, operator) == evidence_ids
    assert evidence.visible_evidence_ids("tenant-synthetic", evidence_ids, guest) == frozenset()

    disabled = configuration.model_copy(update={"enabled": False})
    unavailable = derive_fireflies_meeting_access_v1(
        _dossier(configuration),
        disabled,
        policy,
        observed_at=access_time + timedelta(minutes=2),
    )
    service.apply(adapted, unavailable, command_id="fireflies-access-disconnected-v3")
    assert evidence.visible_evidence_ids("tenant-synthetic", evidence_ids, operator) == frozenset()

    changed = _configuration(installation_generation=4)
    generation_changed = derive_fireflies_meeting_access_v1(
        _dossier(configuration),
        changed,
        policy,
        observed_at=access_time + timedelta(minutes=3),
    )
    generation_receipt = service.apply(
        adapted,
        generation_changed,
        command_id="fireflies-access-generation-v4",
    )
    assert generation_receipt.decision.reason == "installation_generation_changed"
    assert evidence.visible_evidence_ids("tenant-synthetic", evidence_ids, operator) == frozenset()
    assert (
        evidence.claim_outbox(
            "tenant-synthetic", "think-worker", 100, instant + timedelta(minutes=4)
        )
        == ()
    )


def test_provider_analysis_persists_separately_with_access_and_exact_meeting_grounding(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant,
) -> None:  # type: ignore[no-untyped-def]
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    evidence.register_source(
        SourceDescriptor(
            tenant_id="tenant-synthetic",
            source_instance_id="fireflies:synthetic",
            descriptor_version=1,
            source_type="fireflies",
            semantic_role="source-grounded meeting transcript and attributed provider analysis",
            authority_notes="provider-free exact transcript custody",
            freshness_notes="independent transcript and analysis revisions",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )
    configuration = _configuration()
    analysis = adapt_fireflies_analysis_v1(_analysis_dossier(), configuration, revision_order=1)
    assert analysis is not None
    principal = PrincipalContext(
        tenant_id="tenant-synthetic",
        principal_id=PrincipalId(analysis.grounding_principal_id),
        policy_version=1,
    )
    projection = FirefliesMeetingAnalysisProjectionService(
        evidence,
        ObjectRegistry(connection_factory, evidence, clock=FrozenClock(instant)),
    ).project(analysis, principal=principal, command_id="project-fireflies-analysis-r1")

    allowed = derive_fireflies_meeting_access_v1(
        _dossier(configuration),
        configuration,
        _policy(configuration),
        observed_at=datetime(2026, 10, 29, tzinfo=UTC),
    )
    FirefliesMeetingAccessService(evidence).apply_analysis(
        analysis, allowed, command_id="authorize-fireflies-analysis-r1"
    )
    evidence_ids = frozenset(item.evidence_id for item in projection.document.inserted_evidence)
    operator = PrincipalContext(
        tenant_id="tenant-synthetic",
        principal_id=PrincipalId("person-operator"),
        policy_version=1,
    )

    assert projection.document_object_kind is ObjectKind.MEETING
    assert len(projection.meeting_binding_ids) == projection.document.section_count
    assert evidence.visible_evidence_ids("tenant-synthetic", evidence_ids, operator) == evidence_ids
    assert all(
        "not human speech" in item.candidate.content
        for item in projection.document.inserted_evidence
    )
    unavailable = derive_fireflies_meeting_access_v1(
        _dossier(configuration),
        configuration.model_copy(update={"enabled": False}),
        _policy(configuration),
        observed_at=datetime(2026, 10, 29, 0, 1, tzinfo=UTC),
    )
    FirefliesMeetingAccessService(evidence).apply_analysis(
        analysis, unavailable, command_id="hide-fireflies-analysis-r2"
    )
    assert evidence.visible_evidence_ids("tenant-synthetic", evidence_ids, operator) == frozenset()
    assert (
        evidence.claim_outbox(
            "tenant-synthetic", "think-worker", 100, instant + timedelta(minutes=1)
        )
        == ()
    )
