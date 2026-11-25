"""Exact native Calendar event-copy authority; no attendee or employee grant inference."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionSnapshotV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.connectors.google_calendar import (
    GoogleCalendarInstallationConfigV1,
    google_calendar_authority_digest_v1,
)
from fyralis.connectors.google_calendar_documents import (
    GOOGLE_CALENDAR_OBSERVATION_CONTRACT_ATTRIBUTE,
    GOOGLE_CALENDAR_OBSERVATION_CONTRACT_V2,
    GoogleCalendarEventDocumentV1,
    google_calendar_observation_key_v2,
)
from fyralis.evidence import Evidence, EvidenceLedger
from fyralis.evidence.postgres import ConnectionFactory
from fyralis.foundation import EvidenceId, PrincipalContext, PrincipalId, TenantId
from fyralis.ingestion import AuthorityAssertionV1

if TYPE_CHECKING:
    from fyralis.app.source_onboarding_google_workspace_runtime import (
        GoogleWorkspaceSourceOnboardingRuntimeConfigV1,
    )


def calendar_scope_id_v1(subject: str, calendar_id: str) -> str:
    from fyralis.app.source_onboarding_google_calendar import _scope_id

    return _scope_id(subject, calendar_id)


def calendar_configuration_scope_ids_v1(
    artifact: GoogleCalendarInstallationConfigV1,
) -> tuple[str, ...]:
    return tuple(
        sorted(
            calendar_scope_id_v1(subject.email_address, calendar.calendar_id)
            for subject in artifact.selected_subjects
            for calendar in subject.selected_calendars
        )
    )


def google_calendar_runtime_generation_v1(
    configuration: GoogleWorkspaceSourceOnboardingRuntimeConfigV1,
    generation: int,
) -> GoogleWorkspaceSourceOnboardingRuntimeConfigV1:
    floor = configuration.calendar.installation_generation
    if type(generation) is not int or generation < floor:
        raise ValueError("Calendar generation precedes configured floor")
    if generation == floor:
        return configuration
    disabled_path = configuration.calendar_disabled_configuration_path
    return configuration.model_copy(
        update={
            "calendar": configuration.calendar.model_copy(
                update={"installation_generation": generation}
            ),
            "calendar_disabled_configuration_path": disabled_path.parent
            / f"generation-{generation}"
            / disabled_path.name,
            "calendar_activation_directory": configuration.calendar_activation_directory
            / f"generation-{generation}",
        }
    )


def _protected_calendar(path: Path) -> GoogleCalendarInstallationConfigV1 | None:
    if not path.exists():
        return None
    if not path.is_absolute() or path.is_symlink() or not path.is_file():
        raise PermissionError("Calendar approved artifact is unavailable")
    info = path.stat()
    if info.st_mode & 0o077 or info.st_size > 1_048_576:
        raise PermissionError("Calendar approved artifact is not protected")
    return GoogleCalendarInstallationConfigV1.model_validate_json(path.read_bytes(), strict=True)


def calendar_native_authority_reference_v1(
    configuration: GoogleWorkspaceSourceOnboardingRuntimeConfigV1,
) -> str:
    raw = (
        configuration.gmail.authority.model_dump_json()
        + "\n"
        + configuration.calendar.model_dump_json()
    )
    return "google-dwd-calendar:" + hashlib.sha256(raw.encode()).hexdigest()


def _reviewed_calendar_pair(
    configuration: GoogleWorkspaceSourceOnboardingRuntimeConfigV1,
    snapshot: SourceConnectionSnapshotV1,
    tenant_id: str,
) -> GoogleCalendarInstallationConfigV1 | None:
    artifact = _protected_calendar(
        configuration.calendar_activation_directory / "google-calendar-installation.json"
    )
    approved = _protected_calendar(configuration.calendar_disabled_configuration_path)
    if artifact is None or approved is None:
        return None
    trusted = {
        subject.email_address: subject for subject in configuration.calendar.selected_subjects
    }
    subjects_valid = all(
        subject.email_address in trusted
        and subject
        == trusted[subject.email_address].model_copy(
            update={"selected_calendars": subject.selected_calendars}
        )
        and set(subject.selected_calendars)
        <= set(trusted[subject.email_address].selected_calendars)
        for subject in artifact.selected_subjects
    )
    expected = configuration.calendar.model_copy(
        update={"selected_subjects": artifact.selected_subjects, "enabled": True}
    )
    authority = configuration.gmail.authority
    if (
        artifact != expected
        or not artifact.enabled
        or approved.enabled
        or approved.model_copy(update={"enabled": True}) != artifact
        or artifact.tenant_id != tenant_id
        or authority.tenant_id != tenant_id
        or not subjects_valid
        or not {s.email_address for s in artifact.selected_subjects}
        <= set(authority.allowed_subjects)
        or snapshot.authority_reference != calendar_native_authority_reference_v1(configuration)
        or snapshot.secret_reference
        != SourceSecretReferenceV1(secret_id=authority.key_reference.secret_id)
        or snapshot.selected_scope_ids != calendar_configuration_scope_ids_v1(artifact)
    ):
        raise PermissionError("Calendar artifact differs from current reviewed native authority")
    return artifact


def load_current_calendar_configuration_v1(
    configuration: GoogleWorkspaceSourceOnboardingRuntimeConfigV1,
    *,
    store: PostgresSourceConnectionStoreV1,
    tenant_id: str,
) -> GoogleCalendarInstallationConfigV1 | None:
    template = configuration.calendar
    generation = store.latest_generation(
        connector_installation_id=template.connector_installation_id,
        minimum_generation=template.installation_generation,
    )
    lifecycle = store.load(
        connector_installation_id=template.connector_installation_id,
        installation_generation=generation,
    )
    if lifecycle is None or lifecycle.snapshot.state not in {
        SourceConnectionStateV1.ACTIVE,
        SourceConnectionStateV1.HEALTHY,
    }:
        return None
    selected = google_calendar_runtime_generation_v1(configuration, generation)
    return _reviewed_calendar_pair(selected, lifecycle.snapshot, tenant_id)


def load_retired_calendar_configuration_v1(
    configuration: GoogleWorkspaceSourceOnboardingRuntimeConfigV1,
    *,
    store: PostgresSourceConnectionStoreV1,
    tenant_id: str,
    assertion: AuthorityAssertionV1,
) -> GoogleCalendarInstallationConfigV1 | None:
    template = configuration.calendar
    if (
        assertion.tenant_id != tenant_id
        or assertion.source_type != "google_calendar"
        or assertion.source_instance_id != template.source_instance_id
        or assertion.connector_installation_id != template.connector_installation_id
        or assertion.installation_generation < template.installation_generation
    ):
        return None
    latest = store.latest_generation(
        connector_installation_id=template.connector_installation_id,
        minimum_generation=template.installation_generation,
    )
    if latest <= assertion.installation_generation:
        return None
    old = store.load(
        connector_installation_id=template.connector_installation_id,
        installation_generation=assertion.installation_generation,
    )
    successor = store.load(
        connector_installation_id=template.connector_installation_id, installation_generation=latest
    )
    if (
        old is None
        or successor is None
        or old.snapshot.state is not SourceConnectionStateV1.DISCONNECTED
    ):
        return None
    selected = google_calendar_runtime_generation_v1(
        configuration, assertion.installation_generation
    )
    return _reviewed_calendar_pair(selected, old.snapshot, tenant_id)


def calendar_document_native_reference_v1(
    configuration: GoogleWorkspaceSourceOnboardingRuntimeConfigV1,
    artifact: GoogleCalendarInstallationConfigV1,
    connect: ConnectionFactory,
) -> str:
    with connect() as connection:
        row = connection.execute(
            "SELECT authority_digest,installation_generation,source_type,enabled,paused "
            "FROM connector_runtime.ingestion_installations WHERE tenant_id=%s "
            "AND source_instance_id=%s AND connector_installation_id=%s",
            (artifact.tenant_id, artifact.source_instance_id, artifact.connector_installation_id),
        ).fetchone()
    if row != (
        google_calendar_authority_digest_v1(artifact),
        artifact.installation_generation,
        "google_calendar",
        True,
        False,
    ):
        raise PermissionError("Calendar native acquisition authority is not current")
    return calendar_native_authority_reference_v1(
        google_calendar_runtime_generation_v1(configuration, artifact.installation_generation)
    )


def calendar_provider_available_v1(
    connect: ConnectionFactory,
    configuration: GoogleCalendarInstallationConfigV1,
    *,
    subject: str,
    calendar_id: str,
) -> bool:
    """Current provider metadata only; cancelled event copies remain coordination facts."""
    with connect() as connection:
        row = connection.execute(
            "SELECT EXISTS (SELECT 1 "
            "FROM connector_runtime.current_google_calendar_lifecycle head "
            "JOIN connector_runtime.google_calendar_lifecycle_revisions revision USING ("
            "tenant_id,source_instance_id,connector_installation_id,installation_generation,"
            "credential_subject,collection,calendar_id,item_id,collection_version,revision_digest) "
            "JOIN connector_runtime.ingestion_installations native USING ("
            "tenant_id,source_instance_id,connector_installation_id,installation_generation) "
            "WHERE head.tenant_id=%s AND head.source_instance_id=%s "
            "AND head.connector_installation_id=%s AND head.installation_generation=%s "
            "AND native.authority_digest=%s AND native.enabled AND NOT native.paused "
            "AND head.credential_subject=%s AND head.calendar_id=%s "
            "AND head.collection='calendar_list' AND head.item_id=head.calendar_id "
            "AND revision.lifecycle_state='active' "
            "AND NOT EXISTS (SELECT 1 "
            "FROM connector_runtime.current_google_calendar_lifecycle acl_head "
            "JOIN connector_runtime.google_calendar_lifecycle_revisions acl_revision USING ("
            "tenant_id,source_instance_id,connector_installation_id,installation_generation,"
            "credential_subject,collection,calendar_id,item_id,collection_version,revision_digest) "
            "WHERE acl_head.tenant_id=head.tenant_id "
            "AND acl_head.source_instance_id=head.source_instance_id "
            "AND acl_head.connector_installation_id=head.connector_installation_id "
            "AND acl_head.installation_generation=head.installation_generation "
            "AND acl_head.credential_subject=head.credential_subject "
            "AND acl_head.calendar_id=head.calendar_id "
            "AND acl_head.collection='acl' AND acl_head.item_id='@collection' "
            "AND acl_revision.lifecycle_state='unavailable'))",
            (
                configuration.tenant_id,
                configuration.source_instance_id,
                configuration.connector_installation_id,
                configuration.installation_generation,
                google_calendar_authority_digest_v1(configuration),
                subject,
                calendar_id,
            ),
        ).fetchone()
    return row is not None and row[0] is True


class CalendarStructuralEvidenceReaderV1:
    """Exact pending event-copy sections for source-owned binding; not ordinary serving."""

    def __init__(
        self,
        connect: ConnectionFactory,
        evidence: EvidenceLedger,
        current_configuration: Callable[[], GoogleCalendarInstallationConfigV1 | None],
        authority_reference: Callable[[GoogleCalendarInstallationConfigV1], str],
    ) -> None:
        self._connect, self._evidence = connect, evidence
        self._current, self._authority_reference = current_configuration, authority_reference

    def source_locators(
        self, tenant_id: TenantId, evidence_ids: tuple[EvidenceId, ...], principal: PrincipalContext
    ) -> dict[EvidenceId, str]:
        return {
            item.evidence_id: item.candidate.source_locator
            for evidence_id in dict.fromkeys(evidence_ids)
            if (item := self.get(tenant_id, evidence_id, principal)) is not None
        }

    def get(
        self, tenant_id: TenantId, evidence_id: EvidenceId, principal: PrincipalContext
    ) -> Evidence | None:
        current = self._current()
        if current is None:
            return None
        digest = google_calendar_authority_digest_v1(current)
        expected = PrincipalContext(
            tenant_id=current.tenant_id,
            principal_id=PrincipalId("google-calendar-grounding:" + digest),
            policy_version=1,
        )
        if tenant_id != current.tenant_id or principal != expected:
            return None
        reference = self._authority_reference(current)
        with self._connect() as connection:
            row = connection.execute(
                "SELECT digest.attribute_value,subject.attribute_value,calendar.attribute_value,"
                "native_ref.attribute_value,native_scope.attribute_value "
                "FROM evidence.document_revision_sections section "
                "JOIN evidence.document_heads head "
                "ON head.tenant_id=section.tenant_id "
                "AND head.source_instance_id=section.source_instance_id "
                "AND head.document_key=section.document_key "
                "AND head.current_revision_key=section.revision_key "
                + " ".join(
                    "JOIN evidence.document_revision_attributes "
                    + alias
                    + " ON "
                    + alias
                    + ".tenant_id=head.tenant_id AND "
                    + alias
                    + ".source_instance_id=head.source_instance_id AND "
                    + alias
                    + ".document_key=head.document_key AND "
                    + alias
                    + ".revision_key=head.current_revision_key AND "
                    + alias
                    + ".attribute_key='"
                    + attribute
                    + "'"
                    for alias, attribute in (
                        ("digest", "google_calendar_authority_digest"),
                        ("subject", "google_calendar_credential_subject"),
                        ("calendar", "google_calendar_calendar_id"),
                        ("native_ref", "google_calendar_native_authority_reference"),
                        ("native_scope", "google_calendar_native_scope_id"),
                    )
                )
                + " WHERE section.tenant_id=%s AND section.evidence_id=%s "
                "AND head.source_instance_id=%s AND head.is_active",
                (tenant_id, evidence_id, current.source_instance_id),
            ).fetchone()
        allowed = {
            (s.email_address, c.calendar_id)
            for s in current.selected_subjects
            for c in s.selected_calendars
        }
        if (
            row is None
            or row[0] != digest
            or (row[1], row[2]) not in allowed
            or row[3] != reference
            or row[4] != calendar_scope_id_v1(row[1], row[2])
            or not calendar_provider_available_v1(
                self._connect, current, subject=row[1], calendar_id=row[2]
            )
        ):
            return None
        value = self._evidence.get_for_grounding(tenant_id, evidence_id, principal)
        if self._current() != current or not calendar_provider_available_v1(
            self._connect, current, subject=row[1], calendar_id=row[2]
        ):
            return None
        self._authority_reference(current)
        return value

    def get_many(
        self, tenant_id: TenantId, evidence_ids: tuple[EvidenceId, ...], principal: PrincipalContext
    ) -> tuple[Evidence, ...]:
        return tuple(
            value
            for key in evidence_ids
            if (value := self.get(tenant_id, key, principal)) is not None
        )

    def visible_ids(
        self, tenant_id: TenantId, evidence_ids: tuple[EvidenceId, ...], principal: PrincipalContext
    ) -> frozenset[EvidenceId]:
        return frozenset(
            value.evidence_id for value in self.get_many(tenant_id, evidence_ids, principal)
        )

    def through_sequence(
        self, tenant_id: TenantId, maximum_sequence: int, principal: PrincipalContext
    ) -> tuple[Evidence, ...]:
        return self._evidence.through_sequence(tenant_id, maximum_sequence, principal)


def calendar_observation_superseded_v2(
    configuration: GoogleCalendarInstallationConfigV1,
    adaptation: GoogleCalendarEventDocumentV1,
    *,
    native_reference: str,
    connect: ConnectionFactory,
) -> bool:
    """Only a newer, current, grounded observation of this exact copy retires a frame."""
    occurrence = adaptation.occurrence
    attributes = dict(occurrence.attributes)
    if (
        attributes.get(GOOGLE_CALENDAR_OBSERVATION_CONTRACT_ATTRIBUTE)
        != GOOGLE_CALENDAR_OBSERVATION_CONTRACT_V2
    ):
        return False
    with connect() as connection:
        row = connection.execute(
            "SELECT revision.revision_key,revision.source_updated_at,semantic.attribute_value "
            "FROM evidence.document_heads head JOIN evidence.document_revisions revision "
            "ON revision.tenant_id=head.tenant_id AND "
            "revision.source_instance_id=head.source_instance_id "
            "AND revision.document_key=head.document_key AND "
            "revision.revision_key=head.current_revision_key "
            "JOIN evidence.document_revision_attributes marker ON marker.tenant_id=head.tenant_id "
            "AND marker.source_instance_id=head.source_instance_id AND "
            "marker.document_key=head.document_key "
            "AND marker.revision_key=head.current_revision_key AND marker.attribute_key=%s AND "
            "marker.attribute_value=%s "
            "JOIN evidence.document_revision_attributes reference ON "
            "reference.tenant_id=head.tenant_id "
            "AND reference.source_instance_id=head.source_instance_id AND "
            "reference.document_key=head.document_key "
            "AND reference.revision_key=head.current_revision_key AND "
            "reference.attribute_key='google_calendar_native_authority_reference' "
            "AND reference.attribute_value=%s "
            "JOIN evidence.document_revision_attributes digest ON digest.tenant_id=head.tenant_id "
            "AND digest.source_instance_id=head.source_instance_id AND "
            "digest.document_key=head.document_key "
            "AND digest.revision_key=head.current_revision_key AND "
            "digest.attribute_key='google_calendar_authority_digest' "
            "AND digest.attribute_value=%s "
            "JOIN evidence.document_revision_attributes semantic ON "
            "semantic.tenant_id=head.tenant_id "
            "AND semantic.source_instance_id=head.source_instance_id AND "
            "semantic.document_key=head.document_key "
            "AND semantic.revision_key=head.current_revision_key AND "
            "semantic.attribute_key='google_calendar_semantic_revision_sha256' "
            "WHERE head.tenant_id=%s AND head.source_instance_id=%s AND head.document_key=%s "
            "AND head.is_active "
            "AND EXISTS (SELECT 1 FROM evidence.document_revision_sections section "
            "WHERE section.tenant_id=head.tenant_id AND "
            "section.source_instance_id=head.source_instance_id "
            "AND section.document_key=head.document_key AND "
            "section.revision_key=head.current_revision_key "
            "AND evidence.current_native_source_authority_valid("
            "section.tenant_id,section.evidence_id))",
            (
                GOOGLE_CALENDAR_OBSERVATION_CONTRACT_ATTRIBUTE,
                GOOGLE_CALENDAR_OBSERVATION_CONTRACT_V2,
                native_reference,
                google_calendar_authority_digest_v1(configuration),
                configuration.tenant_id,
                configuration.source_instance_id,
                occurrence.document_key,
            ),
        ).fetchone()
    return (
        row is not None
        and row[1] is not None
        and occurrence.source_updated_at is not None
        and row[0] == google_calendar_observation_key_v2(row[1], row[2])
        and row[1] > occurrence.source_updated_at
    )
