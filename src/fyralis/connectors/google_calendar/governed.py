from __future__ import annotations

import base64
import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Annotated, Literal, Protocol

from pydantic import Field, ValidationError, model_validator

from fyralis.connectors.runtime import (
    AcquisitionCaptureResultV1,
    AcquisitionInstallationV1,
    AcquisitionResourceV1,
    AcquisitionStateConflict,
    PostgresAcquisitionState,
    RawBroker,
    RawCaptureCommandV2,
    RawObjectStore,
    capture_raw_page_v2,
)
from fyralis.foundation import Contract

from .client import GoogleCalendarReadOnlyClientV1
from .custody import google_calendar_raw_page_bundle_v1
from .errors import (
    GoogleCalendarAclUnavailable,
    GoogleCalendarAcquisitionError,
    GoogleCalendarSyncExpired,
)
from .lifecycle import (
    PostgresGoogleCalendarLifecycleState,
    classify_google_calendar_acl_page_v1,
    classify_google_calendar_event_dossier_v1,
    classify_google_calendar_list_page_v1,
    google_calendar_acl_unavailable_mutation_v1,
    google_calendar_acquisition_installation_v1,
    google_calendar_live_resources_v1,
    reset_google_calendar_expired_sync_v1,
)
from .normalization import normalize_google_calendar_event_page_v1
from .types import (
    GoogleCalendarAclPageV1,
    GoogleCalendarEventPageV1,
    GoogleCalendarInstallationConfigV1,
    GoogleCalendarListPageV1,
    google_calendar_authority_digest_v1,
)

_Collection = Literal["calendar_list", "events", "acl"]
_Page = GoogleCalendarListPageV1 | GoogleCalendarEventPageV1 | GoogleCalendarAclPageV1


class GoogleCalendarRawCustody(RawObjectStore, Protocol):
    def read(self, key: str) -> bytes: ...


class GoogleCalendarSubjectCycleItemV1(Contract):
    credential_subject: Annotated[str, Field(min_length=3, max_length=320, pattern=r"\S")]
    status: Literal["processed", "idle", "failed"]
    cursor_version: Annotated[int, Field(ge=0)] | None = None
    error_kind: Literal["GoogleCalendarAcquisitionError"] | None = None

    @model_validator(mode="after")
    def details_match_status(self) -> GoogleCalendarSubjectCycleItemV1:
        if self.status == "processed" and (
            self.cursor_version is None or self.error_kind is not None
        ):
            raise ValueError("processed Calendar cycle item requires a cursor")
        if self.status == "idle" and (
            self.cursor_version is not None or self.error_kind is not None
        ):
            raise ValueError("idle Calendar cycle item cannot carry details")
        if self.status == "failed" and (self.cursor_version is not None or self.error_kind is None):
            raise ValueError("failed Calendar cycle item requires a typed error")
        return self


class GoogleCalendarSubjectCycleReceiptV1(Contract):
    observed_at: datetime
    items: tuple[GoogleCalendarSubjectCycleItemV1, ...]
    processed: Annotated[int, Field(ge=0)]
    idle: Annotated[int, Field(ge=0)]
    failed: Annotated[int, Field(ge=0)]

    @model_validator(mode="after")
    def summary_matches_items(self) -> GoogleCalendarSubjectCycleReceiptV1:
        if self.observed_at.tzinfo is None or self.observed_at.utcoffset() is None:
            raise ValueError("Calendar cycle receipt clock must be timezone-aware")
        if (
            tuple(sorted(self.items, key=lambda item: item.credential_subject)) != self.items
            or self.processed != sum(item.status == "processed" for item in self.items)
            or self.idle != sum(item.status == "idle" for item in self.items)
            or self.failed != sum(item.status == "failed" for item in self.items)
        ):
            raise ValueError("Calendar cycle receipt summary does not match items")
        return self


class GoogleCalendarWatchBindingV1(Contract):
    channel_id: Annotated[str, Field(min_length=1, max_length=4096, pattern=r"\S")]
    provider_resource_id: Annotated[str, Field(min_length=1, max_length=4096, pattern=r"\S")]
    acquisition_resource_id: Annotated[str, Field(min_length=1, max_length=512, pattern=r"\S")]


class GoogleCalendarWatchNotificationV1(Contract):
    channel_id: Annotated[str, Field(min_length=1, max_length=4096, pattern=r"\S")]
    provider_resource_id: Annotated[str, Field(min_length=1, max_length=4096, pattern=r"\S")]
    message_number: Annotated[int, Field(ge=1, le=9_223_372_036_854_775_807)]
    resource_state: Literal["exists", "not_exists", "sync"]


class GoogleCalendarWatchWakeReceiptV1(Contract):
    acquisition_resource_id: Annotated[str, Field(min_length=1, max_length=512, pattern=r"\S")]
    cursor_version: Annotated[int, Field(ge=0)]
    cursor_value: str | None
    changed_eligibility: bool


class GoogleCalendarLoadReceiptV1(Contract):
    subjects: Annotated[int, Field(ge=1)]
    resources: Annotated[int, Field(ge=1)]
    pages: Annotated[int, Field(ge=1)]
    provider_bytes: Annotated[int, Field(ge=1)]
    lifecycle_mutations: Annotated[int, Field(ge=0)]
    duration_milliseconds: Annotated[int, Field(ge=0)]
    peak_rss_kib: Annotated[int, Field(ge=0)]
    retries: Annotated[int, Field(ge=0)]
    maximum_cursor_lag_seconds: Annotated[int, Field(ge=0)]
    model_calls: Literal[0] = 0
    ready_routes: Literal[0] = 0


class _GovernedPage:
    def __init__(
        self,
        configuration: GoogleCalendarInstallationConfigV1,
        resource: AcquisitionResourceV1,
        collection: _Collection,
        subject: str,
        calendar_id: str | None,
        page: _Page,
        *,
        requested_page_token: str | None,
        requested_sync_token: str | None,
    ) -> None:
        raw_bundle = google_calendar_raw_page_bundle_v1(
            configuration,
            subject,
            page,
            collection=collection,
            calendar_id=calendar_id,
            requested_page_token=requested_page_token,
            requested_sync_token=requested_sync_token,
        )
        self.installation_generation = configuration.installation_generation
        self.raw_response = _canonical_bytes(
            {
                "authority_digest": google_calendar_authority_digest_v1(configuration),
                "collection": collection,
                "page": page.model_dump(mode="json", exclude={"raw_response"}),
                "raw_bundle_base64": base64.b64encode(raw_bundle).decode(),
                "raw_bundle_sha256": hashlib.sha256(raw_bundle).hexdigest(),
                "resource_id": resource.resource_id,
                "schema_version": "google-calendar-governed-page-v1",
            }
        )
        self.raw_digest = hashlib.sha256(self.raw_response).hexdigest()


@dataclass(frozen=True)
class _ResourceBinding:
    resource: AcquisitionResourceV1
    collection: _Collection
    subject: str
    calendar_id: str | None


@dataclass
class GoogleCalendarGovernedAcquisitionWorker:
    state: PostgresAcquisitionState
    lifecycle_state: PostgresGoogleCalendarLifecycleState
    installation: AcquisitionInstallationV1
    configuration: GoogleCalendarInstallationConfigV1
    client: GoogleCalendarReadOnlyClientV1
    current_configuration: Callable[[], GoogleCalendarInstallationConfigV1]
    objects: GoogleCalendarRawCustody
    broker: RawBroker
    owner_id: str
    lease_ttl: timedelta = timedelta(minutes=5)
    poll_interval: timedelta = timedelta(minutes=5)
    failure_retry_interval: timedelta = timedelta(seconds=30)
    after_stage: Callable[[str], None] | None = None

    def process_one(self, *, now: datetime) -> AcquisitionCaptureResultV1 | None:
        self._assert_runtime(now)
        lease = None
        bindings = self._subject_bindings()
        scheduled = tuple(
            sorted(
                bindings,
                key=lambda item: (
                    self.state.cursor(self.installation, item.resource).next_eligible_at,
                    item.resource.resource_id,
                ),
            )
        )
        for binding in scheduled:
            try:
                lease = self.state.acquire_next_lease(
                    self.installation,
                    owner_id=self.owner_id,
                    now=now,
                    ttl=self.lease_ttl,
                    resource_id=binding.resource.resource_id,
                )
                break
            except AcquisitionStateConflict as error:
                if str(error) != "no acquisition resource is currently eligible":
                    raise
        if lease is None:
            return None
        try:
            resource = self.state.resource_for_lease(self.installation, lease, now=now)
            binding = self._binding(resource)
            cursor = self.state.cursor(self.installation, resource)
            if self.state.cycle_page_count(self.installation, resource) >= (
                self.configuration.limits.max_pages_per_lease
            ):
                raise GoogleCalendarAcquisitionError("Calendar sync page bound exhausted")
            capture_id = _capture_id(resource, cursor.cursor_value, cursor.cursor_version)
            resumed = self._resume_page(capture_id, resource)
            governed: _GovernedPage | _StoredPage
            if resumed is None:
                try:
                    page, requested_page, requested_sync = self._fetch_page(
                        binding, cursor.cursor_value
                    )
                except GoogleCalendarSyncExpired as expired:
                    cursor = reset_google_calendar_expired_sync_v1(
                        self.configuration,
                        resource,
                        lease,
                        expired,
                        self.state,
                        now=now,
                    )
                    capture_id = _capture_id(resource, cursor.cursor_value, cursor.cursor_version)
                    page = self._request(binding, None, None)
                    requested_page = requested_sync = None
                governed = _GovernedPage(
                    self.configuration,
                    resource,
                    binding.collection,
                    binding.subject,
                    binding.calendar_id,
                    page,
                    requested_page_token=requested_page,
                    requested_sync_token=requested_sync,
                )
                next_eligible = _next_eligible(page, now=now, poll_interval=self.poll_interval)
                raw = governed.raw_response
                digest = governed.raw_digest
            else:
                page, raw, next_eligible = resumed
                governed = _StoredPage(raw, self.configuration.installation_generation)
                digest = hashlib.sha256(raw).hexdigest()
            if type(page) is GoogleCalendarEventPageV1 and (
                self.state.cycle_page_count(self.installation, resource)
                * self.configuration.limits.page_size
                + len(page.events)
                > self.configuration.limits.max_events_per_lease
            ):
                raise GoogleCalendarAcquisitionError("Calendar event bound exhausted")
            cursor_after, cycle_complete = _next_cursor(page)
            command = RawCaptureCommandV2(
                tenant_id=self.installation.tenant_id,
                source_instance_id=self.installation.source_instance_id,
                connector_installation_id=self.installation.connector_installation_id,
                installation_generation=self.installation.installation_generation,
                capture_id=capture_id,
                ingress_kind="google_calendar_poll",
                resource_kind="google_calendar_governed_page",
                resource_id=resource.resource_id,
                stream_name="fyralis.v1.raw.google_calendar",
            )
            attempt = self.state.prepare_capture(
                self.installation,
                lease,
                resource,
                command,
                page_digest=digest,
                cursor_after=cursor_after,
                cycle_complete=cycle_complete,
                next_eligible_at=next_eligible,
                now=now,
            )
            if attempt.receipt is None:
                receipt = capture_raw_page_v2(
                    command, governed, objects=self.objects, broker=self.broker
                )
                self.state.record_custody(self.installation, lease, command, receipt, now=now)
            if self.after_stage is not None:
                self.after_stage("calendar_custody_recorded")
            self._apply_page(page, raw, cursor.cursor_version + 1, observed_at=now)
            if self.after_stage is not None:
                self.after_stage("calendar_lifecycle_applied")
            self._assert_current_authority()
            return self.state.advance_cursor(self.installation, lease, capture_id, now=now)
        except GoogleCalendarAclUnavailable:
            binding = self._binding(
                self.state.resource_for_lease(self.installation, lease, now=now)
            )
            assert binding.calendar_id is not None
            cursor = self.state.cursor(self.installation, binding.resource)
            mutation = google_calendar_acl_unavailable_mutation_v1(
                self.configuration,
                credential_subject=binding.subject,
                calendar_id=binding.calendar_id,
                collection_version=cursor.cursor_version + 1,
            )
            self.lifecycle_state.apply(self.configuration, mutation, observed_at=now)
            self.state.defer_leased_resource(
                self.installation,
                lease,
                next_eligible_at=now + self.failure_retry_interval,
                now=now,
            )
            raise
        except GoogleCalendarAcquisitionError:
            self.state.defer_leased_resource(
                self.installation,
                lease,
                next_eligible_at=now + self.failure_retry_interval,
                now=now,
            )
            raise
        finally:
            self.state.release_lease(self.installation, lease, now=now)

    def _fetch_page(
        self, binding: _ResourceBinding, cursor_value: str | None
    ) -> tuple[_Page, str | None, str | None]:
        requested_page, requested_sync = _decode_cursor(cursor_value)
        return (
            self._request(binding, requested_page, requested_sync),
            requested_page,
            requested_sync,
        )

    def _request(
        self,
        binding: _ResourceBinding,
        page_token: str | None,
        sync_token: str | None,
    ) -> _Page:
        self._assert_current_authority()
        page: _Page
        if binding.collection == "calendar_list":
            page = self.client.list_calendar_list_page(
                binding.subject, page_token=page_token, sync_token=sync_token
            )
        elif binding.collection == "events":
            assert binding.calendar_id is not None
            page = self.client.list_events_page(
                binding.subject,
                binding.calendar_id,
                page_token=page_token,
                sync_token=sync_token,
            )
        else:
            assert binding.calendar_id is not None
            page = self.client.list_acl_page(
                binding.subject,
                binding.calendar_id,
                page_token=page_token,
                sync_token=sync_token,
            )
        self._assert_current_authority()
        return page

    def _apply_page(
        self, page: _Page, raw: bytes, collection_version: int, *, observed_at: datetime
    ) -> None:
        if type(page) is GoogleCalendarListPageV1:
            mutations = classify_google_calendar_list_page_v1(
                page,
                self.configuration,
                collection_version=collection_version,
                custody_digest=hashlib.sha256(raw).hexdigest(),
            )
        elif type(page) is GoogleCalendarAclPageV1:
            mutations = classify_google_calendar_acl_page_v1(
                page,
                self.configuration,
                collection_version=collection_version,
                custody_digest=hashlib.sha256(raw).hexdigest(),
            )
        else:
            inner = _decode_governed_page(raw, self.configuration, None)[1]
            dossier = normalize_google_calendar_event_page_v1(inner, self.configuration)
            mutations = classify_google_calendar_event_dossier_v1(
                dossier, self.configuration, collection_version=collection_version
            )
        for mutation in mutations:
            self.lifecycle_state.apply(self.configuration, mutation, observed_at=observed_at)

    def _resume_page(
        self, capture_id: str, resource: AcquisitionResourceV1
    ) -> tuple[_Page, bytes, datetime] | None:
        try:
            attempt = self.state.capture_attempt(self.installation, capture_id)
        except AcquisitionStateConflict as error:
            if str(error) == "capture attempt is not prepared":
                return None
            raise
        if attempt.receipt is None:
            return None
        try:
            raw = self.objects.read(attempt.receipt.object_receipt.object_key)
        except KeyError as error:
            raise GoogleCalendarAcquisitionError("durable Calendar custody is missing") from error
        if hashlib.sha256(raw).hexdigest() != attempt.page_digest:
            raise GoogleCalendarAcquisitionError("durable Calendar custody failed integrity check")
        page, _ = _decode_governed_page(raw, self.configuration, resource)
        return page, raw, attempt.next_eligible_at

    def _subject_bindings(self) -> tuple[_ResourceBinding, ...]:
        return tuple(
            item
            for item in _resource_bindings(self.configuration)
            if item.subject == self.client.credential_subject
        )

    def _binding(self, resource: AcquisitionResourceV1) -> _ResourceBinding:
        match = next((item for item in self._subject_bindings() if item.resource == resource), None)
        if match is None:
            raise GoogleCalendarAcquisitionError(
                "Calendar worker resource is outside credential subject authority"
            )
        return match

    def _assert_current_authority(self) -> None:
        if self.current_configuration() != self.configuration:
            raise GoogleCalendarAcquisitionError(
                "Google Calendar installation authority changed during acquisition"
            )

    def _assert_runtime(self, now: datetime) -> None:
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("Calendar acquisition clock must be timezone-aware")
        if self.poll_interval <= timedelta(0) or self.failure_retry_interval <= timedelta(0):
            raise ValueError("Calendar acquisition intervals must be positive")
        expected = google_calendar_acquisition_installation_v1(self.configuration)
        if self.installation != expected or not self.configuration.enabled:
            raise GoogleCalendarAcquisitionError("Calendar worker installation is not current")
        if self.client.configuration != self.configuration:
            raise GoogleCalendarAcquisitionError("Calendar client authority does not match worker")
        if not self._subject_bindings():
            raise GoogleCalendarAcquisitionError("Calendar credential subject is not selected")


class _StoredPage:
    def __init__(self, raw: bytes, generation: int) -> None:
        self.raw_response = raw
        self.raw_digest = hashlib.sha256(raw).hexdigest()
        self.installation_generation = generation


def process_google_calendar_subject_cycle_v1(
    workers: tuple[GoogleCalendarGovernedAcquisitionWorker, ...],
    *,
    now: datetime,
    max_subjects: int,
) -> GoogleCalendarSubjectCycleReceiptV1:
    if type(max_subjects) is not int or not 1 <= max_subjects <= 100_000:
        raise ValueError("Calendar subject cycle bound is invalid")
    if not workers or len(workers) > max_subjects:
        raise ValueError("Calendar subject cycle exceeds its explicit bound")
    subjects = [worker.client.credential_subject for worker in workers]
    if len(subjects) != len(set(subjects)):
        raise ValueError("Calendar subject cycle contains duplicate credential subjects")
    items: list[GoogleCalendarSubjectCycleItemV1] = []
    for worker in workers:
        subject = worker.client.credential_subject
        try:
            result = worker.process_one(now=now)
        except GoogleCalendarAcquisitionError:
            items.append(
                GoogleCalendarSubjectCycleItemV1(
                    credential_subject=subject,
                    status="failed",
                    error_kind="GoogleCalendarAcquisitionError",
                )
            )
            continue
        items.append(
            GoogleCalendarSubjectCycleItemV1(
                credential_subject=subject,
                status="idle" if result is None else "processed",
                cursor_version=None if result is None else result.cursor.cursor_version,
            )
        )
    ordered = tuple(sorted(items, key=lambda item: item.credential_subject))
    return GoogleCalendarSubjectCycleReceiptV1(
        observed_at=now,
        items=ordered,
        processed=sum(item.status == "processed" for item in ordered),
        idle=sum(item.status == "idle" for item in ordered),
        failed=sum(item.status == "failed" for item in ordered),
    )


def wake_google_calendar_resource_v1(
    notification: GoogleCalendarWatchNotificationV1,
    binding: GoogleCalendarWatchBindingV1,
    configuration: GoogleCalendarInstallationConfigV1,
    state: PostgresAcquisitionState,
    *,
    now: datetime,
) -> GoogleCalendarWatchWakeReceiptV1:
    if type(notification) is not GoogleCalendarWatchNotificationV1:
        raise TypeError("Calendar watch wake requires an exact notification contract")
    if type(binding) is not GoogleCalendarWatchBindingV1:
        raise TypeError("Calendar watch wake requires an exact binding contract")
    if type(configuration) is not GoogleCalendarInstallationConfigV1:
        raise TypeError("Calendar watch wake requires an exact installation configuration")
    notification = GoogleCalendarWatchNotificationV1.model_validate(
        notification.model_dump(mode="python"), strict=True
    )
    binding = GoogleCalendarWatchBindingV1.model_validate(
        binding.model_dump(mode="python"), strict=True
    )
    configuration = GoogleCalendarInstallationConfigV1.model_validate(
        configuration.model_dump(mode="python"), strict=True
    )
    if notification.channel_id != binding.channel_id or (
        notification.provider_resource_id != binding.provider_resource_id
    ):
        raise GoogleCalendarAcquisitionError("Calendar watch notification binding mismatch")
    resource = next(
        (
            item
            for item in google_calendar_live_resources_v1(configuration)
            if item.resource_id == binding.acquisition_resource_id
        ),
        None,
    )
    if resource is None:
        raise GoogleCalendarAcquisitionError("Calendar watch resource is not selected")
    installation = google_calendar_acquisition_installation_v1(configuration)
    before = state.cursor(installation, resource)
    changed = state.wake_resource(installation, resource, now=now)
    after = state.cursor(installation, resource)
    if after.cursor_value != before.cursor_value or after.cursor_version != before.cursor_version:
        raise GoogleCalendarAcquisitionError("Calendar watch wake changed acquisition cursor")
    return GoogleCalendarWatchWakeReceiptV1(
        acquisition_resource_id=resource.resource_id,
        cursor_version=after.cursor_version,
        cursor_value=after.cursor_value,
        changed_eligibility=changed,
    )


def _resource_bindings(
    configuration: GoogleCalendarInstallationConfigV1,
) -> tuple[_ResourceBinding, ...]:
    resources = google_calendar_live_resources_v1(configuration)
    candidates: list[tuple[_Collection, str, str | None]] = []
    for subject in configuration.selected_subjects:
        candidates.append(("calendar_list", subject.email_address, None))
        for calendar in subject.selected_calendars:
            candidates.append(("events", subject.email_address, calendar.calendar_id))
            candidates.append(("acl", subject.email_address, calendar.calendar_id))
    bindings: list[_ResourceBinding] = []
    for collection, candidate_subject, calendar_id in candidates:
        prefix = "calendar-list" if collection == "calendar_list" else collection
        digest = hashlib.sha256(
            _canonical_bytes(
                {
                    "calendar_id": calendar_id,
                    "collection": prefix,
                    "credential_subject": candidate_subject,
                }
            )
        ).hexdigest()
        resource_id = f"{prefix}:{digest}"
        resource = next(item for item in resources if item.resource_id == resource_id)
        bindings.append(_ResourceBinding(resource, collection, candidate_subject, calendar_id))
    return tuple(sorted(bindings, key=lambda item: item.resource.resource_id))


def _next_cursor(page: _Page) -> tuple[str, bool]:
    if page.next_page_token is not None:
        return _encode_cursor("page", page.next_page_token), False
    assert page.next_sync_token is not None
    return _encode_cursor("sync", page.next_sync_token), True


def _next_eligible(page: _Page, *, now: datetime, poll_interval: timedelta) -> datetime:
    return now + (poll_interval if page.next_sync_token is not None else timedelta(microseconds=1))


def _encode_cursor(kind: Literal["page", "sync"], value: str) -> str:
    return json.dumps(
        {"kind": kind, "schema_version": "google-calendar-cursor-v1", "value": value},
        sort_keys=True,
        separators=(",", ":"),
    )


def _decode_cursor(value: str | None) -> tuple[str | None, str | None]:
    if value is None:
        return None, None
    try:
        item = json.loads(value)
        if type(item) is not dict or set(item) != {"kind", "schema_version", "value"}:
            raise ValueError
        if item["schema_version"] != "google-calendar-cursor-v1":
            raise ValueError
        kind = item["kind"]
        token = item["value"]
        if kind not in {"page", "sync"} or type(token) is not str or not token:
            raise ValueError
    except (json.JSONDecodeError, TypeError, ValueError) as error:
        raise GoogleCalendarAcquisitionError("malformed Calendar acquisition cursor") from error
    return (token, None) if kind == "page" else (None, token)


def _capture_id(
    resource: AcquisitionResourceV1, cursor_value: str | None, cursor_version: int
) -> str:
    return hashlib.sha256(
        _canonical_bytes(
            {
                "cursor_value": cursor_value,
                "cursor_version": cursor_version,
                "installation_generation": resource.installation_generation,
                "resource_id": resource.resource_id,
            }
        )
    ).hexdigest()[:32]


def _decode_governed_page(
    raw: bytes,
    configuration: GoogleCalendarInstallationConfigV1,
    resource: AcquisitionResourceV1 | None,
) -> tuple[_Page, bytes]:
    def unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate field")
            result[key] = value
        return result

    try:
        item = json.loads(raw, object_pairs_hook=unique)
        expected = {
            "authority_digest",
            "collection",
            "page",
            "raw_bundle_base64",
            "raw_bundle_sha256",
            "resource_id",
            "schema_version",
        }
        if type(item) is not dict or set(item) != expected:
            raise ValueError
        inner = base64.b64decode(item["raw_bundle_base64"], validate=True)
        if (
            item["schema_version"] != "google-calendar-governed-page-v1"
            or item["authority_digest"] != google_calendar_authority_digest_v1(configuration)
            or hashlib.sha256(inner).hexdigest() != item["raw_bundle_sha256"]
            or (resource is not None and item["resource_id"] != resource.resource_id)
        ):
            raise ValueError
        inner_item = json.loads(inner, object_pairs_hook=unique)
        provider = base64.b64decode(inner_item["provider_response_base64"], validate=True)
        if hashlib.sha256(provider).hexdigest() != inner_item["provider_response_sha256"]:
            raise ValueError
        page_payload = item["page"]
        if type(page_payload) is not dict:
            raise ValueError
        collection = item["collection"]
        page_type: type[_Page]
        if collection == "calendar_list":
            page_type = GoogleCalendarListPageV1
        elif collection == "events":
            page_type = GoogleCalendarEventPageV1
        elif collection == "acl":
            page_type = GoogleCalendarAclPageV1
        else:
            raise ValueError
        restored = page_type.model_validate(
            {**page_payload, "raw_response": provider}, strict=False
        )
        page = page_type.model_validate(restored.model_dump(mode="python"), strict=True)
    except (KeyError, TypeError, ValueError, ValidationError) as error:
        raise GoogleCalendarAcquisitionError("durable Calendar page is malformed") from error
    return page, inner


def _canonical_bytes(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
