from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta

import psycopg
from psycopg import Connection

from fyralis.app.google_calendar_access import (
    GoogleCalendarEventAccessService,
    GoogleCalendarRetrievalFusionService,
)
from fyralis.app.google_calendar_documents import GoogleCalendarEventProjectionService
from fyralis.connectors.google_calendar import (
    GoogleCalendarSelectedCalendarV1,
    GoogleCalendarSubjectV1,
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
        observed_at=_observed(adaptation, 2),
        command_id="calendar-access-disabled",
    )
    assert revoked.decision.access_state == "revoked"
    stale = access.apply_current(
        adaptation,
        configuration,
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
            observed_at=_observed(adaptation, index),
            command_id=f"calendar-revoke-{index}",
        )
        assert receipt.decision.access_state == "revoked"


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
