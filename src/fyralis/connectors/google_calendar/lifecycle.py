from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Any, Literal, cast

from psycopg import Connection
from psycopg.rows import dict_row
from pydantic import Field, model_validator

from fyralis.connectors.runtime import (
    AcquisitionCursorV1,
    AcquisitionInstallationV1,
    AcquisitionLaneV1,
    AcquisitionLeaseV1,
    AcquisitionResourceV1,
    PostgresAcquisitionState,
)
from fyralis.foundation import Contract, SourceInstanceId, TenantId

from .errors import GoogleCalendarAcquisitionError, GoogleCalendarSyncExpired
from .types import (
    GoogleCalendarAclPageV1,
    GoogleCalendarAclRoleV1,
    GoogleCalendarEventPageDossierV1,
    GoogleCalendarEventStatusV1,
    GoogleCalendarInstallationConfigV1,
    GoogleCalendarListPageV1,
    _email_address,
    google_calendar_authority_digest_v1,
)

ConnectionFactory = Callable[[], Connection[Any]]
NonBlank = Annotated[str, Field(min_length=1, max_length=4_096, pattern=r"\S")]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class GoogleCalendarLifecycleCollectionV1(StrEnum):
    CALENDAR_LIST = "calendar_list"
    EVENTS = "events"
    ACL = "acl"


class GoogleCalendarLifecycleMutationV1(Contract):
    credential_subject: Annotated[str, Field(min_length=3, max_length=320)]
    collection: GoogleCalendarLifecycleCollectionV1
    calendar_id: NonBlank
    item_id: NonBlank
    collection_version: Annotated[int, Field(ge=0)]
    lifecycle_state: Literal["active", "cancelled", "removed", "unavailable"]
    basis: Literal["custodied_page", "acl_unavailable"]
    content_digest: Sha256Hex

    @model_validator(mode="after")
    def fact_matches_collection(self) -> GoogleCalendarLifecycleMutationV1:
        if self.credential_subject != _email_address(self.credential_subject):
            raise ValueError("Google Calendar lifecycle subject must be canonical")
        if self.collection is GoogleCalendarLifecycleCollectionV1.CALENDAR_LIST:
            if self.lifecycle_state not in {"active", "removed"}:
                raise ValueError("Calendar-list lifecycle must be active or removed")
            if self.calendar_id != self.item_id or self.basis != "custodied_page":
                raise ValueError("Calendar-list lifecycle identity must be the exact calendar")
        elif self.collection is GoogleCalendarLifecycleCollectionV1.EVENTS:
            if self.lifecycle_state not in {"active", "cancelled"}:
                raise ValueError("Event lifecycle must be active or cancelled")
            if self.basis != "custodied_page" or self.item_id == "@collection":
                raise ValueError("Event lifecycle requires an exact custodied event")
        elif self.lifecycle_state == "unavailable":
            if self.item_id != "@collection" or self.basis != "acl_unavailable":
                raise ValueError("ACL unavailable lifecycle applies only to the collection")
        elif self.lifecycle_state in {"active", "removed"}:
            if self.basis != "custodied_page":
                raise ValueError("ACL rule lifecycle requires exact page custody")
            if self.item_id == "@collection" and self.lifecycle_state != "active":
                raise ValueError("ACL collection page can only establish readable active state")
        else:
            raise ValueError("ACL lifecycle state is unsupported")
        return self


class GoogleCalendarLifecycleStateV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: Annotated[int, Field(ge=1)]
    credential_subject: Annotated[str, Field(min_length=3, max_length=320)]
    collection: GoogleCalendarLifecycleCollectionV1
    calendar_id: NonBlank
    item_id: NonBlank
    collection_version: Annotated[int, Field(ge=0)]
    lifecycle_state: Literal["active", "cancelled", "removed", "unavailable"]
    basis: Literal["custodied_page", "acl_unavailable"]
    content_digest: Sha256Hex
    revision_digest: Sha256Hex
    observed_at: datetime

    @model_validator(mode="after")
    def state_is_exact(self) -> GoogleCalendarLifecycleStateV1:
        if self.observed_at.tzinfo is None or self.observed_at.utcoffset() is None:
            raise ValueError("Google Calendar lifecycle clock must be timezone-aware")
        mutation = GoogleCalendarLifecycleMutationV1.model_validate(
            {
                "credential_subject": self.credential_subject,
                "collection": self.collection,
                "calendar_id": self.calendar_id,
                "item_id": self.item_id,
                "collection_version": self.collection_version,
                "lifecycle_state": self.lifecycle_state,
                "basis": self.basis,
                "content_digest": self.content_digest,
            },
            strict=True,
        )
        if self.revision_digest != _revision_digest(
            self.tenant_id,
            self.source_instance_id,
            self.connector_installation_id,
            self.installation_generation,
            mutation,
        ):
            raise ValueError("Google Calendar lifecycle revision digest does not match")
        return self


class GoogleCalendarLifecycleStateReceiptV1(Contract):
    current: GoogleCalendarLifecycleStateV1
    changed: bool


class GoogleCalendarEventAccessSnapshotV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: Annotated[int, Field(ge=1)]
    authority_digest: Sha256Hex
    credential_subject: Annotated[str, Field(min_length=3, max_length=320)]
    calendar_id: NonBlank
    event_id: NonBlank
    calendar_state: Literal["active", "removed", "unknown"]
    event_state: Literal["active", "cancelled", "unknown"]
    acl_collection_state: Literal["active", "unavailable", "unknown"]
    access_state: Literal["active", "restricted"]

    @model_validator(mode="after")
    def restriction_is_fail_closed(self) -> GoogleCalendarEventAccessSnapshotV1:
        expected = (
            "active"
            if self.calendar_state == self.event_state == self.acl_collection_state == "active"
            else "restricted"
        )
        if self.access_state != expected:
            raise ValueError("Google Calendar lifecycle access snapshot is not fail-closed")
        return self


def google_calendar_acquisition_installation_v1(
    configuration: GoogleCalendarInstallationConfigV1,
) -> AcquisitionInstallationV1:
    return AcquisitionInstallationV1(
        tenant_id=configuration.tenant_id,
        source_instance_id=configuration.source_instance_id,
        connector_installation_id=configuration.connector_installation_id,
        installation_generation=configuration.installation_generation,
        source_type="google_calendar",
        authority_digest=google_calendar_authority_digest_v1(configuration),
        credential_reference=(
            f"secret://environment/{configuration.credential_reference.variable_name}"
        ),
        enabled=configuration.enabled,
        max_concurrent_leases=min(
            64,
            max(
                1,
                sum(
                    1 + (2 * len(subject.selected_calendars))
                    for subject in configuration.selected_subjects
                ),
            ),
        ),
    )


def google_calendar_live_resources_v1(
    configuration: GoogleCalendarInstallationConfigV1,
) -> tuple[AcquisitionResourceV1, ...]:
    resources: list[AcquisitionResourceV1] = []
    for subject in configuration.selected_subjects:
        resources.append(_resource(configuration, "calendar-list", subject.email_address))
        for selected in subject.selected_calendars:
            resources.append(
                _resource(
                    configuration,
                    "events",
                    subject.email_address,
                    selected.calendar_id,
                )
            )
            resources.append(
                _resource(
                    configuration,
                    "acl",
                    subject.email_address,
                    selected.calendar_id,
                )
            )
    return tuple(sorted(resources, key=lambda item: item.resource_id))


def reset_google_calendar_expired_sync_v1(
    configuration: GoogleCalendarInstallationConfigV1,
    resource: AcquisitionResourceV1,
    lease: AcquisitionLeaseV1,
    expired: GoogleCalendarSyncExpired,
    acquisition: PostgresAcquisitionState,
    *,
    now: datetime,
) -> AcquisitionCursorV1:
    """Reset only the typed expired collection while retaining its fenced lease."""

    configuration = _exact(configuration, GoogleCalendarInstallationConfigV1, "configuration")
    if type(expired) is not GoogleCalendarSyncExpired:
        raise TypeError("Google Calendar sync reset requires the exact typed expiry")
    expected_prefix = {
        "calendar_list": "calendar-list:",
        "events": "events:",
        "acl": "acl:",
    }.get(expired.collection)
    if expected_prefix is None or not resource.resource_id.startswith(expected_prefix):
        raise GoogleCalendarAcquisitionError(
            "Google Calendar expired collection does not match the leased resource"
        )
    if resource not in google_calendar_live_resources_v1(configuration):
        raise GoogleCalendarAcquisitionError(
            "Google Calendar expired resource authority is not current"
        )
    return acquisition.expire_leased_cursor(
        google_calendar_acquisition_installation_v1(configuration), lease, now=now
    )


def classify_google_calendar_list_page_v1(
    page: GoogleCalendarListPageV1,
    configuration: GoogleCalendarInstallationConfigV1,
    *,
    collection_version: int,
    custody_digest: str,
) -> tuple[GoogleCalendarLifecycleMutationV1, ...]:
    page = _exact(page, GoogleCalendarListPageV1, "calendar-list page")
    selected = _selected_calendars(
        configuration, page.credential_subject, page.installation_generation
    )
    _sha256(custody_digest)
    mutations = (
        GoogleCalendarLifecycleMutationV1(
            credential_subject=page.credential_subject,
            collection=GoogleCalendarLifecycleCollectionV1.CALENDAR_LIST,
            calendar_id=entry.calendar_id,
            item_id=entry.calendar_id,
            collection_version=collection_version,
            lifecycle_state="removed" if entry.deleted else "active",
            basis="custodied_page",
            content_digest=_content_digest(entry.model_dump(mode="json"), custody_digest),
        )
        for entry in page.entries
        if entry.calendar_id in selected
    )
    return tuple(sorted(mutations, key=lambda item: item.item_id))


def classify_google_calendar_event_dossier_v1(
    dossier: GoogleCalendarEventPageDossierV1,
    configuration: GoogleCalendarInstallationConfigV1,
    *,
    collection_version: int,
) -> tuple[GoogleCalendarLifecycleMutationV1, ...]:
    dossier = _exact(dossier, GoogleCalendarEventPageDossierV1, "event dossier")
    selected = _selected_calendars(
        configuration, dossier.credential_subject, dossier.installation_generation
    )
    if (
        dossier.calendar_id not in selected
        or dossier.authority_digest != google_calendar_authority_digest_v1(configuration)
    ):
        raise GoogleCalendarAcquisitionError(
            "Google Calendar event lifecycle authority is not current"
        )
    return tuple(
        GoogleCalendarLifecycleMutationV1(
            credential_subject=dossier.credential_subject,
            collection=GoogleCalendarLifecycleCollectionV1.EVENTS,
            calendar_id=dossier.calendar_id,
            item_id=event.event_id,
            collection_version=collection_version,
            lifecycle_state=(
                "cancelled" if event.status is GoogleCalendarEventStatusV1.CANCELLED else "active"
            ),
            basis="custodied_page",
            content_digest=_content_digest(
                event.model_dump(mode="json"), dossier.raw_bundle_sha256
            ),
        )
        for event in dossier.events
    )


def classify_google_calendar_acl_page_v1(
    page: GoogleCalendarAclPageV1,
    configuration: GoogleCalendarInstallationConfigV1,
    *,
    collection_version: int,
    custody_digest: str,
) -> tuple[GoogleCalendarLifecycleMutationV1, ...]:
    page = _exact(page, GoogleCalendarAclPageV1, "ACL page")
    selected = _selected_calendars(
        configuration, page.credential_subject, page.installation_generation
    )
    if page.calendar_id not in selected:
        raise GoogleCalendarAcquisitionError(
            "Google Calendar ACL lifecycle authority is not current"
        )
    _sha256(custody_digest)
    mutations = [
        GoogleCalendarLifecycleMutationV1(
            credential_subject=page.credential_subject,
            collection=GoogleCalendarLifecycleCollectionV1.ACL,
            calendar_id=page.calendar_id,
            item_id="@collection",
            collection_version=collection_version,
            lifecycle_state="active",
            basis="custodied_page",
            content_digest=_content_digest({"readable": True}, custody_digest),
        )
    ]
    mutations.extend(
        GoogleCalendarLifecycleMutationV1(
            credential_subject=page.credential_subject,
            collection=GoogleCalendarLifecycleCollectionV1.ACL,
            calendar_id=page.calendar_id,
            item_id=rule.rule_id,
            collection_version=collection_version,
            lifecycle_state=("removed" if rule.role is GoogleCalendarAclRoleV1.NONE else "active"),
            basis="custodied_page",
            content_digest=_content_digest(rule.model_dump(mode="json"), custody_digest),
        )
        for rule in page.rules
    )
    return tuple(sorted(mutations, key=lambda item: item.item_id))


def google_calendar_acl_unavailable_mutation_v1(
    configuration: GoogleCalendarInstallationConfigV1,
    *,
    credential_subject: str,
    calendar_id: str,
    collection_version: int,
) -> GoogleCalendarLifecycleMutationV1:
    subject = _email_address(credential_subject)
    if calendar_id not in _selected_calendars(
        configuration, subject, configuration.installation_generation
    ):
        raise GoogleCalendarAcquisitionError(
            "Google Calendar ACL lifecycle authority is not current"
        )
    return GoogleCalendarLifecycleMutationV1(
        credential_subject=subject,
        collection=GoogleCalendarLifecycleCollectionV1.ACL,
        calendar_id=calendar_id,
        item_id="@collection",
        collection_version=collection_version,
        lifecycle_state="unavailable",
        basis="acl_unavailable",
        content_digest=_content_digest(
            {"calendar_id": calendar_id, "credential_subject": subject, "unavailable": True},
            google_calendar_authority_digest_v1(configuration),
        ),
    )


class PostgresGoogleCalendarLifecycleState:
    """Immutable exact lifecycle revisions plus one monotonic head per Calendar item."""

    def __init__(self, connect: ConnectionFactory) -> None:
        self._connect = connect

    def register_configuration(
        self, configuration: GoogleCalendarInstallationConfigV1, *, now: datetime
    ) -> None:
        configuration = _exact(configuration, GoogleCalendarInstallationConfigV1, "configuration")
        acquisition = PostgresAcquisitionState(self._connect)
        acquisition.register_installation(
            google_calendar_acquisition_installation_v1(configuration), now=now
        )

    def apply(
        self,
        configuration: GoogleCalendarInstallationConfigV1,
        mutation: GoogleCalendarLifecycleMutationV1,
        *,
        observed_at: datetime,
    ) -> GoogleCalendarLifecycleStateReceiptV1:
        configuration = _exact(configuration, GoogleCalendarInstallationConfigV1, "configuration")
        mutation = _exact(mutation, GoogleCalendarLifecycleMutationV1, "mutation")
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("Google Calendar lifecycle clock must be timezone-aware")
        selected = _selected_calendars(
            configuration, mutation.credential_subject, configuration.installation_generation
        )
        if not configuration.enabled or mutation.calendar_id not in selected:
            raise GoogleCalendarAcquisitionError(
                "Google Calendar lifecycle authority is not current"
            )
        authority = google_calendar_acquisition_installation_v1(configuration)
        key = (
            configuration.tenant_id,
            configuration.source_instance_id,
            configuration.connector_installation_id,
            configuration.installation_generation,
            mutation.credential_subject,
            mutation.collection.value,
            mutation.calendar_id,
            mutation.item_id,
        )
        digest = _revision_digest(*key[:4], mutation)
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                SELECT installation_generation, source_type, authority_digest, enabled
                FROM connector_runtime.ingestion_installations
                WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s
                FOR UPDATE
                """,
                key[:3],
            )
            installation = cursor.fetchone()
            if installation is None or (
                int(installation["installation_generation"])
                != configuration.installation_generation
                or installation["source_type"] != "google_calendar"
                or installation["authority_digest"] != authority.authority_digest
                or installation["enabled"] is not True
            ):
                raise GoogleCalendarAcquisitionError(
                    "Google Calendar lifecycle authority is not current"
                )
            current = self._current_row(cursor, key, for_update=True)
            if current is not None:
                state = _state_from_row(current)
                if mutation.collection_version < state.collection_version:
                    return GoogleCalendarLifecycleStateReceiptV1(current=state, changed=False)
                if mutation.collection_version == state.collection_version:
                    if state.revision_digest != digest:
                        raise GoogleCalendarAcquisitionError(
                            "Google Calendar same collection version has different "
                            "lifecycle content"
                        )
                    return GoogleCalendarLifecycleStateReceiptV1(current=state, changed=False)
            values = (
                *key,
                mutation.collection_version,
                mutation.lifecycle_state,
                mutation.basis,
                mutation.content_digest,
                digest,
                observed_at,
            )
            cursor.execute(
                """
                INSERT INTO connector_runtime.google_calendar_lifecycle_revisions (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation, credential_subject, collection, calendar_id,
                    item_id, collection_version, lifecycle_state, basis, content_digest,
                    revision_digest, observed_at
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                """,
                values,
            )
            cursor.execute(
                """
                INSERT INTO connector_runtime.current_google_calendar_lifecycle (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation, credential_subject, collection, calendar_id,
                    item_id, collection_version, revision_digest, updated_at
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation, credential_subject, collection, calendar_id, item_id
                ) DO UPDATE SET collection_version=EXCLUDED.collection_version,
                    revision_digest=EXCLUDED.revision_digest, updated_at=EXCLUDED.updated_at
                """,
                (*key, mutation.collection_version, digest, observed_at),
            )
        state = GoogleCalendarLifecycleStateV1(
            tenant_id=configuration.tenant_id,
            source_instance_id=configuration.source_instance_id,
            connector_installation_id=configuration.connector_installation_id,
            installation_generation=configuration.installation_generation,
            **mutation.model_dump(mode="python"),
            revision_digest=digest,
            observed_at=observed_at,
        )
        return GoogleCalendarLifecycleStateReceiptV1(current=state, changed=True)

    def current(
        self,
        configuration: GoogleCalendarInstallationConfigV1,
        *,
        collection: GoogleCalendarLifecycleCollectionV1,
        credential_subject: str,
        calendar_id: str,
        item_id: str,
    ) -> GoogleCalendarLifecycleStateV1 | None:
        configuration = _exact(configuration, GoogleCalendarInstallationConfigV1, "configuration")
        key = (
            configuration.tenant_id,
            configuration.source_instance_id,
            configuration.connector_installation_id,
            configuration.installation_generation,
            _email_address(credential_subject),
            collection.value,
            calendar_id,
            item_id,
        )
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            self._assert_current_installation(cursor, configuration)
            row = self._current_row(cursor, key, for_update=False)
        return None if row is None else _state_from_row(row)

    def event_access_snapshot(
        self,
        configuration: GoogleCalendarInstallationConfigV1,
        *,
        credential_subject: str,
        calendar_id: str,
        event_id: str,
    ) -> GoogleCalendarEventAccessSnapshotV1:
        configuration = _exact(configuration, GoogleCalendarInstallationConfigV1, "configuration")
        if not configuration.enabled:
            raise GoogleCalendarAcquisitionError(
                "Google Calendar lifecycle authority is not current"
            )
        subject = _email_address(credential_subject)
        authority_digest = google_calendar_authority_digest_v1(configuration)
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT revision.*
                FROM connector_runtime.current_google_calendar_lifecycle AS current
                JOIN connector_runtime.google_calendar_lifecycle_revisions AS revision USING (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation, credential_subject, collection, calendar_id,
                    item_id, collection_version, revision_digest
                )
                JOIN connector_runtime.ingestion_installations AS installation
                  ON installation.tenant_id = current.tenant_id
                 AND installation.source_instance_id = current.source_instance_id
                 AND installation.connector_installation_id = current.connector_installation_id
                 AND installation.installation_generation = current.installation_generation
                WHERE current.tenant_id=%s AND current.source_instance_id=%s
                  AND current.connector_installation_id=%s
                  AND current.installation_generation=%s
                  AND current.credential_subject=%s AND current.calendar_id=%s
                  AND installation.source_type='google_calendar'
                  AND installation.authority_digest=%s AND installation.enabled=true
                  AND (
                    (current.collection='calendar_list' AND current.item_id=%s)
                    OR (current.collection='events' AND current.item_id=%s)
                    OR (current.collection='acl' AND current.item_id='@collection')
                  )
                """,
                (
                    configuration.tenant_id,
                    configuration.source_instance_id,
                    configuration.connector_installation_id,
                    configuration.installation_generation,
                    subject,
                    calendar_id,
                    authority_digest,
                    calendar_id,
                    event_id,
                ),
            )
            rows = tuple(_state_from_row(row) for row in cursor.fetchall())
            if not rows:
                self._assert_current_installation(cursor, configuration)
        states = {(item.collection, item.item_id): item for item in rows}
        calendar = states.get((GoogleCalendarLifecycleCollectionV1.CALENDAR_LIST, calendar_id))
        event = states.get((GoogleCalendarLifecycleCollectionV1.EVENTS, event_id))
        acl = states.get((GoogleCalendarLifecycleCollectionV1.ACL, "@collection"))
        calendar_state = "unknown" if calendar is None else calendar.lifecycle_state
        event_state = "unknown" if event is None else event.lifecycle_state
        acl_state = "unknown" if acl is None else acl.lifecycle_state
        active = calendar_state == event_state == acl_state == "active"
        return GoogleCalendarEventAccessSnapshotV1(
            tenant_id=configuration.tenant_id,
            source_instance_id=configuration.source_instance_id,
            connector_installation_id=configuration.connector_installation_id,
            installation_generation=configuration.installation_generation,
            authority_digest=authority_digest,
            credential_subject=subject,
            calendar_id=calendar_id,
            event_id=event_id,
            calendar_state=cast(Literal["active", "removed", "unknown"], calendar_state),
            event_state=cast(Literal["active", "cancelled", "unknown"], event_state),
            acl_collection_state=cast(Literal["active", "unavailable", "unknown"], acl_state),
            access_state="active" if active else "restricted",
        )

    @staticmethod
    def _assert_current_installation(
        cursor: Any, configuration: GoogleCalendarInstallationConfigV1
    ) -> None:
        if not configuration.enabled:
            raise GoogleCalendarAcquisitionError(
                "Google Calendar lifecycle authority is not current"
            )
        cursor.execute(
            """
            SELECT installation_generation, source_type, authority_digest, enabled
            FROM connector_runtime.ingestion_installations
            WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s
            """,
            (
                configuration.tenant_id,
                configuration.source_instance_id,
                configuration.connector_installation_id,
            ),
        )
        installation = cursor.fetchone()
        if installation is None or (
            int(installation["installation_generation"]) != configuration.installation_generation
            or installation["source_type"] != "google_calendar"
            or installation["authority_digest"]
            != google_calendar_authority_digest_v1(configuration)
            or installation["enabled"] is not True
        ):
            raise GoogleCalendarAcquisitionError(
                "Google Calendar lifecycle authority is not current"
            )

    @staticmethod
    def _current_row(
        cursor: Any, key: tuple[object, ...], *, for_update: bool
    ) -> dict[str, object] | None:
        cursor.execute(
            f"""
            SELECT revision.*
            FROM connector_runtime.current_google_calendar_lifecycle AS current
            JOIN connector_runtime.google_calendar_lifecycle_revisions AS revision USING (
                tenant_id, source_instance_id, connector_installation_id,
                installation_generation, credential_subject, collection, calendar_id,
                item_id, collection_version, revision_digest
            )
            WHERE current.tenant_id=%s AND current.source_instance_id=%s
              AND current.connector_installation_id=%s AND current.installation_generation=%s
              AND current.credential_subject=%s AND current.collection=%s
              AND current.calendar_id=%s AND current.item_id=%s
            {"FOR UPDATE OF current" if for_update else ""}
            """,
            key,
        )
        return cast(dict[str, object] | None, cursor.fetchone())


def _resource(
    configuration: GoogleCalendarInstallationConfigV1,
    collection: str,
    credential_subject: str,
    calendar_id: str | None = None,
) -> AcquisitionResourceV1:
    digest = hashlib.sha256(
        _canonical_bytes(
            {
                "calendar_id": calendar_id,
                "collection": collection,
                "credential_subject": credential_subject,
            }
        )
    ).hexdigest()
    return AcquisitionResourceV1(
        tenant_id=configuration.tenant_id,
        source_instance_id=configuration.source_instance_id,
        connector_installation_id=configuration.connector_installation_id,
        installation_generation=configuration.installation_generation,
        resource_id=f"{collection}:{digest}",
        lane=AcquisitionLaneV1.LIVE,
    )


def _selected_calendars(
    configuration: GoogleCalendarInstallationConfigV1,
    credential_subject: str,
    generation: int,
) -> frozenset[str]:
    subject = _email_address(credential_subject)
    selected = next(
        (item for item in configuration.selected_subjects if item.email_address == subject), None
    )
    if generation != configuration.installation_generation or selected is None:
        raise GoogleCalendarAcquisitionError("Google Calendar lifecycle authority is not current")
    return frozenset(item.calendar_id for item in selected.selected_calendars)


def _exact[ContractT: Contract](value: object, expected: type[ContractT], label: str) -> ContractT:
    if type(value) is not expected:
        raise TypeError(f"Google Calendar lifecycle requires an exact {label} contract")
    contract = cast(Contract, value)
    return expected.model_validate(contract.model_dump(mode="python"), strict=True)


def _canonical_bytes(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def _sha256(value: str) -> str:
    if len(value) != 64 or any(character not in "0123456789abcdef" for character in value):
        raise ValueError("Google Calendar lifecycle custody digest must be SHA-256 hex")
    return value


def _content_digest(value: object, custody_digest: str) -> str:
    return hashlib.sha256(
        _canonical_bytes({"custody_digest": custody_digest, "value": value})
    ).hexdigest()


def _revision_digest(
    tenant_id: str,
    source_instance_id: str,
    connector_installation_id: str,
    installation_generation: int,
    mutation: GoogleCalendarLifecycleMutationV1,
) -> str:
    return hashlib.sha256(
        _canonical_bytes(
            {
                "connector_installation_id": connector_installation_id,
                "installation_generation": installation_generation,
                "mutation": mutation.model_dump(mode="json"),
                "source_instance_id": source_instance_id,
                "tenant_id": tenant_id,
            }
        )
    ).hexdigest()


def _state_from_row(row: dict[str, object]) -> GoogleCalendarLifecycleStateV1:
    return GoogleCalendarLifecycleStateV1(
        tenant_id=TenantId(str(row["tenant_id"])),
        source_instance_id=SourceInstanceId(str(row["source_instance_id"])),
        connector_installation_id=str(row["connector_installation_id"]),
        installation_generation=int(str(row["installation_generation"])),
        credential_subject=str(row["credential_subject"]),
        collection=GoogleCalendarLifecycleCollectionV1(str(row["collection"])),
        calendar_id=str(row["calendar_id"]),
        item_id=str(row["item_id"]),
        collection_version=int(str(row["collection_version"])),
        lifecycle_state=cast(
            Literal["active", "cancelled", "removed", "unavailable"],
            str(row["lifecycle_state"]),
        ),
        basis=cast(Literal["custodied_page", "acl_unavailable"], str(row["basis"])),
        content_digest=str(row["content_digest"]),
        revision_digest=str(row["revision_digest"]),
        observed_at=cast(datetime, row["observed_at"]),
    )
