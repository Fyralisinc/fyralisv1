from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta

import psycopg
import pytest
from psycopg import Connection

from fyralis.app.google_calendar_access import (
    GoogleCalendarEventAccessService,
    GoogleCalendarRetrievalFusionService,
)
from fyralis.app.google_calendar_documents import GoogleCalendarEventProjectionService
from fyralis.connectors.google_calendar import (
    GoogleCalendarEventAccessSnapshotV1,
    GoogleCalendarLifecycleCollectionV1,
    GoogleCalendarLifecycleMutationV1,
    GoogleCalendarSelectedCalendarV1,
    GoogleCalendarSubjectV1,
    PostgresGoogleCalendarLifecycleState,
    adapt_google_calendar_event_v1,
    normalize_google_calendar_event_page_v1,
)
from fyralis.evidence import EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId
from fyralis.objects import ObjectRegistry
from tests.connectors.test_google_calendar_normalization import (
    CALENDAR,
    SUBJECT,
    _bundle,
    _configuration,
)


def _principal(value: str) -> PrincipalContext:
    return PrincipalContext(
        tenant_id="tenant-synthetic", principal_id=PrincipalId(value), policy_version=1
    )


def _services(connection_factory: Callable[[], Connection[tuple[object, ...]]], instant: datetime):
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    evidence.register_source(
        SourceDescriptor(
            tenant_id="tenant-synthetic",
            source_instance_id="google-calendar:synthetic",
            descriptor_version=1,
            source_type="google_calendar",
            semantic_role="source-grounded coordination event copy",
            authority_notes="provider-free exact Calendar custody",
            freshness_notes="normalized event revision pending current access",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )
    projection = GoogleCalendarEventProjectionService(
        evidence, ObjectRegistry(connection_factory, evidence, clock=FrozenClock(instant))
    )
    return (
        evidence,
        projection,
        GoogleCalendarEventAccessService(evidence),
        GoogleCalendarRetrievalFusionService(evidence),
    )


def _adapted(configuration=None, *, subject: str = SUBJECT, calendar_id: str = CALENDAR):  # type: ignore[no-untyped-def]
    configuration = configuration or _configuration()
    dossier = normalize_google_calendar_event_page_v1(
        _bundle(
            configuration=configuration,
            extra={"credential_subject": subject, "calendar_id": calendar_id},
        ),
        configuration,
    )
    return adapt_google_calendar_event_v1(
        dossier, "event-series-1", configuration, revision_order=1
    )


def _observed(adaptation, minutes: int) -> datetime:  # type: ignore[no-untyped-def]
    assert adaptation.occurrence.source_updated_at is not None
    return adaptation.occurrence.source_updated_at + timedelta(minutes=minutes)


def _active_lifecycle(adaptation) -> GoogleCalendarEventAccessSnapshotV1:  # type: ignore[no-untyped-def]
    occurrence = adaptation.occurrence
    attributes = dict(occurrence.attributes)
    return GoogleCalendarEventAccessSnapshotV1(
        tenant_id=occurrence.tenant_id,
        source_instance_id=occurrence.source_instance_id,
        connector_installation_id=attributes["google_calendar_connector_installation_id"],
        installation_generation=int(attributes["google_calendar_installation_generation"]),
        authority_digest=adaptation.authority_digest,
        credential_subject=attributes["google_calendar_credential_subject"],
        calendar_id=attributes["google_calendar_calendar_id"],
        event_id=attributes["google_calendar_event_id"],
        calendar_state="active",
        event_state="active",
        acl_collection_state="active",
        access_state="active",
    )


def test_owner_access_then_disconnect_and_stale_grant_fail_closed(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
) -> None:
    evidence, projection, access, _ = _services(connection_factory, instant)
    configuration = _configuration()
    adaptation = _adapted(configuration)
    projected = projection.project(
        adaptation,
        principal=_principal(adaptation.grounding_principal_id),
        command_id="calendar-project-owner",
    )
    evidence_ids = frozenset(item.evidence_id for item in projected.document.inserted_evidence)

    allowed = access.apply_current(
        adaptation,
        configuration,
        lifecycle=_active_lifecycle(adaptation),
        observed_at=_observed(adaptation, 1),
        command_id="calendar-access-owner",
    )
    owner = configuration.selected_subjects[0].owner_principal_id
    assert allowed.decision.access_state == "allowed"
    assert (
        evidence.visible_evidence_ids("tenant-synthetic", evidence_ids, _principal(owner))
        == evidence_ids
    )
    assert (
        evidence.visible_evidence_ids(
            "tenant-synthetic", evidence_ids, _principal("guest@example.invalid")
        )
        == frozenset()
    )

    revoked = access.apply_current(
        adaptation,
        configuration.model_copy(update={"enabled": False}),
        lifecycle=_active_lifecycle(adaptation),
        observed_at=_observed(adaptation, 2),
        command_id="calendar-access-disabled",
    )
    assert revoked.decision.access_state == "revoked"
    stale = access.apply_current(
        adaptation,
        configuration,
        lifecycle=_active_lifecycle(adaptation),
        observed_at=_observed(adaptation, 1),
        command_id="calendar-access-stale",
    )
    assert stale.decision.access_state == "allowed"
    assert not stale.entitlement.changed
    assert (
        evidence.visible_evidence_ids("tenant-synthetic", evidence_ids, _principal(owner))
        == frozenset()
    )

    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT count(*) FROM evidence.route_outbox WHERE tenant_id=%s",
            ("tenant-synthetic",),
        ).fetchone() == (0,)
        assert connection.execute(
            "SELECT count(*) FROM evidence.route_readiness WHERE tenant_id=%s",
            ("tenant-synthetic",),
        ).fetchone() == (0,)


def test_generation_deselection_and_installation_replacement_revoke(
    connection_factory: Callable[[], Connection[tuple[object, ...]]], instant: datetime
) -> None:
    _, projection, access, _ = _services(connection_factory, instant)
    configuration = _configuration()
    adaptation = _adapted(configuration)
    projection.project(
        adaptation,
        principal=_principal(adaptation.grounding_principal_id),
        command_id="calendar-project-revocation-matrix",
    )
    variants = (
        configuration.model_copy(update={"installation_generation": 8}),
        configuration.model_copy(update={"connector_installation_id": "replacement"}),
        configuration.model_copy(
            update={
                "selected_subjects": (
                    GoogleCalendarSubjectV1(
                        email_address=SUBJECT,
                        owner_principal_id="principal:operator@example.invalid",
                        selected_calendars=(GoogleCalendarSelectedCalendarV1(calendar_id=SUBJECT),),
                    ),
                )
            }
        ),
    )
    for index, variant in enumerate(variants, 1):
        receipt = access.apply_current(
            adaptation,
            variant,
            lifecycle=_active_lifecycle(adaptation),
            observed_at=_observed(adaptation, index),
            command_id=f"calendar-revoke-{index}",
        )
        assert receipt.decision.access_state == "revoked"


def test_exact_lifecycle_restriction_revokes_without_releasing_a_route(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
) -> None:
    _, projection, access, _ = _services(connection_factory, instant)
    configuration = _configuration()
    adaptation = _adapted(configuration)
    projection.project(
        adaptation,
        principal=_principal(adaptation.grounding_principal_id),
        command_id="calendar-project-lifecycle",
    )
    lifecycle = PostgresGoogleCalendarLifecycleState(connection_factory)
    lifecycle.register_configuration(configuration, now=instant)
    for collection, item_id, digest in (
        (GoogleCalendarLifecycleCollectionV1.CALENDAR_LIST, CALENDAR, "a" * 64),
        (GoogleCalendarLifecycleCollectionV1.EVENTS, "event-series-1", "b" * 64),
        (GoogleCalendarLifecycleCollectionV1.ACL, "@collection", "c" * 64),
    ):
        lifecycle.apply(
            configuration,
            GoogleCalendarLifecycleMutationV1(
                credential_subject=SUBJECT,
                collection=collection,
                calendar_id=CALENDAR,
                item_id=item_id,
                collection_version=1,
                lifecycle_state="active",
                basis="custodied_page",
                content_digest=digest,
            ),
            observed_at=instant,
        )
    active = lifecycle.event_access_snapshot(
        configuration,
        credential_subject=SUBJECT,
        calendar_id=CALENDAR,
        event_id="event-series-1",
    )
    assert (
        access.apply_current(
            adaptation,
            configuration,
            lifecycle=active,
            observed_at=_observed(adaptation, 1),
            command_id="calendar-lifecycle-active",
        ).decision.access_state
        == "allowed"
    )
    substituted = active.model_copy(update={"tenant_id": "tenant-substituted"})
    with pytest.raises(ValueError, match="differs from stored event copy"):
        access.apply_current(
            adaptation,
            configuration,
            lifecycle=substituted,
            observed_at=_observed(adaptation, 1),
            command_id="calendar-lifecycle-substituted",
        )

    lifecycle.apply(
        configuration,
        GoogleCalendarLifecycleMutationV1(
            credential_subject=SUBJECT,
            collection=GoogleCalendarLifecycleCollectionV1.EVENTS,
            calendar_id=CALENDAR,
            item_id="event-series-1",
            collection_version=2,
            lifecycle_state="cancelled",
            basis="custodied_page",
            content_digest="d" * 64,
        ),
        observed_at=instant,
    )
    cancelled = lifecycle.event_access_snapshot(
        configuration,
        credential_subject=SUBJECT,
        calendar_id=CALENDAR,
        event_id="event-series-1",
    )
    revoked = access.apply_current(
        adaptation,
        configuration,
        lifecycle=cancelled,
        observed_at=_observed(adaptation, 2),
        command_id="calendar-lifecycle-cancelled",
    )
    assert revoked.decision.access_state == "revoked"
    assert revoked.decision.lifecycle_access_state == "restricted"
    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT count(*) FROM evidence.route_outbox WHERE tenant_id=%s",
            ("tenant-synthetic",),
        ).fetchone() == (0,)


def test_duplicate_fusion_happens_only_after_visibility_filtering(
    connection_factory: Callable[[], Connection[tuple[object, ...]]], instant: datetime
) -> None:
    evidence, projection, access, fusion = _services(connection_factory, instant)
    second_calendar = "other-calendar@example.invalid"
    configuration = _configuration(
        selected_subjects=(
            GoogleCalendarSubjectV1(
                email_address=SUBJECT,
                owner_principal_id="principal:calendar-owner",
                selected_calendars=(
                    GoogleCalendarSelectedCalendarV1(calendar_id=CALENDAR),
                    GoogleCalendarSelectedCalendarV1(calendar_id=second_calendar),
                ),
            ),
        )
    )
    copies = (
        _adapted(configuration, calendar_id=CALENDAR),
        _adapted(configuration, calendar_id=second_calendar),
    )
    assert copies[0].duplicate_fusion_key == copies[1].duplicate_fusion_key
    for index, copy in enumerate(copies):
        projection.project(
            copy,
            principal=_principal(copy.grounding_principal_id),
            command_id=f"calendar-project-copy-{index}",
        )
        access.apply_current(
            copy,
            configuration,
            lifecycle=_active_lifecycle(copy),
            observed_at=_observed(copy, 1),
            command_id=f"calendar-access-copy-{index}",
        )

    selected = fusion.select_visible(copies, principal=_principal("principal:calendar-owner"))
    assert len(selected.selected_document_keys) == 1
    assert len(selected.fused_groups) == 1
    assert len(selected.fused_groups[0].equivalent_document_keys) == 2
    assert (
        fusion.select_visible(copies, principal=_principal("unauthorized")).selected_document_keys
        == ()
    )
    assert (
        evidence.claim_outbox(
            "tenant-synthetic", "think-worker", 100, instant + timedelta(minutes=1)
        )
        == ()
    )
