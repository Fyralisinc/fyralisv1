from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Protocol

from fyralis.connectors.http import SourceHttpUnavailable
from fyralis.connectors.runtime import (
    AcquisitionCaptureResultV1,
    AcquisitionInstallationV1,
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    AcquisitionStateConflict,
    PostgresAcquisitionState,
    RawBroker,
    RawCaptureCommandV3,
    RawObjectStore,
    capture_raw_page_v3,
)

from .client import FirefliesGraphQLClientV1
from .custody import (
    capture_fireflies_transcript_v1,
    fireflies_discovery_capture_bytes_v1,
    fireflies_raw_partition_key_v1,
    replay_fireflies_discovery_capture_v1,
)
from .errors import FirefliesAcquisitionError
from .postgres import FirefliesTranscriptCustodyStoreV1
from .types import (
    FirefliesInstallationConfigV1,
    FirefliesTranscriptCaptureResultV1,
    FirefliesTranscriptPageV1,
    FirefliesTranscriptReferenceV1,
    fireflies_authority_digest_v1,
)


class FirefliesRawCustody(RawObjectStore, Protocol):
    def read(self, key: str) -> bytes: ...


class _FirefliesDiscoveryCustodyPage:
    def __init__(
        self,
        page: FirefliesTranscriptPageV1,
        configuration: FirefliesInstallationConfigV1,
    ) -> None:
        self.installation_generation = page.installation_generation
        self.raw_response = fireflies_discovery_capture_bytes_v1(page, configuration)
        self.raw_digest = hashlib.sha256(self.raw_response).hexdigest()


class FirefliesResourceClientV1:
    """Fetch and revalidate exact Fireflies transcript-index pages."""

    def __init__(
        self,
        client: FirefliesGraphQLClientV1,
        *,
        current_configuration: Callable[[], FirefliesInstallationConfigV1],
    ) -> None:
        self._client = client
        self._current_configuration = current_configuration

    @property
    def configuration(self) -> FirefliesInstallationConfigV1:
        return self._client.configuration

    @property
    def max_pages(self) -> int:
        return self.configuration.limits.max_pages

    def assert_current_authority(self) -> None:
        if self._current_configuration() != self.configuration:
            raise FirefliesAcquisitionError(
                "Fireflies installation authority changed during acquisition"
            )

    def fetch(
        self,
        resource: AcquisitionResourceV1,
        *,
        from_date: datetime,
        to_date: datetime,
        skip: int,
    ) -> FirefliesTranscriptPageV1:
        _assert_resource_authority(self.configuration, resource)
        self.assert_current_authority()
        page = self._client.fetch_transcript_page(
            from_date=from_date,
            to_date=to_date,
            skip=skip,
        )
        self.assert_current_authority()
        return page

    def parse_custodied(
        self,
        raw: bytes,
        *,
        from_date: datetime,
        to_date: datetime,
        skip: int,
    ) -> FirefliesTranscriptPageV1:
        return self._client.parse_transcript_page(
            raw,
            from_date=from_date,
            to_date=to_date,
            skip=skip,
        )

    def capture_transcript(
        self,
        reference: FirefliesTranscriptReferenceV1,
        *,
        objects: RawObjectStore,
        broker: RawBroker,
        captured_at: datetime,
    ) -> FirefliesTranscriptCaptureResultV1:
        return capture_fireflies_transcript_v1(
            self.configuration,
            reference,
            self._client,
            current_configuration=self._current_configuration,
            objects=objects,
            broker=broker,
            captured_at=captured_at,
        )


@dataclass
class FirefliesGovernedAcquisitionWorker:
    state: PostgresAcquisitionState
    installation: AcquisitionInstallationV1
    client: FirefliesResourceClientV1
    objects: FirefliesRawCustody
    broker: RawBroker
    owner_id: str
    lease_ttl: timedelta = timedelta(minutes=5)
    live_poll_interval: timedelta = timedelta(minutes=5)
    live_overlap: timedelta = timedelta(minutes=15)
    failure_retry_interval: timedelta = timedelta(seconds=30)
    after_stage: Callable[[str], None] | None = None
    transcript_custody: FirefliesTranscriptCustodyStoreV1 | None = None
    new_cycle_client: Callable[[], FirefliesResourceClientV1] | None = None
    _cycle_clients: dict[tuple[str, AcquisitionLaneV1], tuple[int, FirefliesResourceClientV1]] = (
        field(default_factory=dict, init=False, repr=False)
    )

    def process_one(self, *, now: datetime) -> AcquisitionCaptureResultV1 | None:
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("Fireflies acquisition clock must be timezone-aware")
        if self.live_overlap <= timedelta(0):
            raise ValueError("Fireflies live overlap must be positive")
        if self.failure_retry_interval <= timedelta(0):
            raise ValueError("Fireflies failure retry interval must be positive")
        try:
            lease = self.state.acquire_next_lease(
                self.installation,
                owner_id=self.owner_id,
                now=now,
                ttl=self.lease_ttl,
            )
        except AcquisitionStateConflict as error:
            if str(error) == "no acquisition resource is currently eligible":
                return None
            raise
        try:
            self.client.assert_current_authority()
            resource = self.state.resource_for_lease(self.installation, lease, now=now)
            cursor = self.state.cursor(self.installation, resource)
            page_count = self.state.cycle_page_count(self.installation, resource)
            # Keep one budget for this durable resource cycle across pages, retries and
            # interleaved resources; renew only after its last cycle completed.
            if self.new_cycle_client is not None:
                key = (resource.resource_id, resource.lane)
                cycle = cursor.cursor_version - page_count
                saved = self._cycle_clients.get(key)
                if saved is None or saved[0] != cycle:
                    value = self.client if not self._cycle_clients else self.new_cycle_client()
                    self._cycle_clients[key] = (cycle, value)
                self.client = self._cycle_clients[key][1]
            if page_count >= self.client.max_pages:
                raise FirefliesAcquisitionError("Fireflies transcript-page bound exhausted")
            previous_live_end = (
                self._previous_live_end(resource)
                if resource.lane is AcquisitionLaneV1.LIVE
                and cursor.cursor_value is None
                and cursor.cycle_complete
                else None
            )
            from_date, to_date, skip = _page_position(
                resource,
                cursor.cursor_value,
                now=now,
                live_overlap=self.live_overlap,
                previous_live_end=previous_live_end,
            )
            capture_id = _capture_id(
                self.installation,
                resource,
                cursor.cursor_value,
                cursor.cursor_version,
            )
            resumed = self._resume_page(
                capture_id,
                from_date=from_date,
                to_date=to_date,
                skip=skip,
            )
            if resumed is None:
                page = self.client.fetch(
                    resource,
                    from_date=from_date,
                    to_date=to_date,
                    skip=skip,
                )
                next_eligible_at = (
                    now + self.live_poll_interval
                    if page.complete and resource.lane is AcquisitionLaneV1.LIVE
                    else now + timedelta(microseconds=1)
                )
            else:
                page, next_eligible_at = resumed
            cursor_after = (
                None
                if page.complete
                else _encode_cursor(page.from_date, page.to_date, page.next_skip)
            )
            command = self._capture_command(capture_id, resource, captured_at=now)
            custody_page = _FirefliesDiscoveryCustodyPage(page, self.client.configuration)
            attempt = self.state.prepare_capture(
                self.installation,
                lease,
                resource,
                command,
                page_digest=custody_page.raw_digest,
                cursor_after=cursor_after,
                cycle_complete=page.complete,
                next_eligible_at=next_eligible_at,
                now=now,
            )
            if attempt.receipt is None:
                receipt = capture_raw_page_v3(
                    command,
                    custody_page,
                    objects=self.objects,
                    broker=self.broker,
                    partition_key=fireflies_raw_partition_key_v1(self.client.configuration),
                )
                self.state.record_custody(
                    self.installation,
                    lease,
                    command,
                    receipt,
                    now=now,
                )
            if self.after_stage is not None:
                self.after_stage("discovery_custody_recorded")
            for reference in page.transcripts:
                journal = self.transcript_custody
                recovered = (
                    None
                    if journal is None
                    else journal.recover(
                        self.client.configuration,
                        reference.transcript_id,
                        command.captured_at,
                        objects=self.objects,
                        broker=self.broker,
                    )
                )
                if recovered is not None:
                    continue
                transcript = self.client.capture_transcript(
                    reference,
                    objects=self.objects,
                    broker=self.broker
                    if journal is None
                    else journal.preparing_broker(self.broker),
                    captured_at=command.captured_at,
                )
                if journal is not None:
                    journal.record(transcript.receipt)
            if self.after_stage is not None:
                self.after_stage("transcripts_custodied")
            self.client.assert_current_authority()
            return self.state.advance_cursor(
                self.installation,
                lease,
                command.capture_id,
                now=now,
            )
        except FirefliesAcquisitionError as error:
            retry_interval = self.failure_retry_interval
            if isinstance(error, SourceHttpUnavailable):
                retry_interval = max(retry_interval, timedelta(seconds=error.retry_after_seconds))
            self.state.defer_leased_resource(
                self.installation,
                lease,
                next_eligible_at=now + retry_interval,
                now=now,
            )
            raise
        finally:
            self.state.release_lease(self.installation, lease, now=now)

    def _capture_command(
        self,
        capture_id: str,
        resource: AcquisitionResourceV1,
        *,
        captured_at: datetime,
    ) -> RawCaptureCommandV3:
        try:
            prepared = self.state.capture_command(self.installation, capture_id)
        except AcquisitionStateConflict as error:
            if str(error) != "capture attempt is not prepared":
                raise
        else:
            if not isinstance(prepared, RawCaptureCommandV3):
                raise FirefliesAcquisitionError(
                    "prepared Fireflies capture does not use V3 custody"
                )
            return prepared
        return RawCaptureCommandV3(
            tenant_id=self.installation.tenant_id,
            source_instance_id=self.installation.source_instance_id,
            connector_installation_id=self.installation.connector_installation_id,
            installation_generation=self.installation.installation_generation,
            capture_id=capture_id,
            captured_at=captured_at,
            ingress_kind="fireflies_poll",
            resource_kind="fireflies_transcript_index",
            resource_id=resource.resource_id,
            stream_name="fyralis.v1.raw.fireflies",
        )

    def _resume_page(
        self,
        capture_id: str,
        *,
        from_date: datetime,
        to_date: datetime,
        skip: int,
    ) -> tuple[FirefliesTranscriptPageV1, datetime] | None:
        try:
            attempt = self.state.capture_attempt(self.installation, capture_id)
        except AcquisitionStateConflict as error:
            if str(error) == "capture attempt is not prepared":
                return None
            raise
        if attempt.receipt is None:
            return None
        raw = self.objects.read(attempt.receipt.object_receipt.object_key)
        if hashlib.sha256(raw).hexdigest() != attempt.page_digest:
            raise FirefliesAcquisitionError(
                "durable Fireflies discovery custody failed integrity verification"
            )
        provider_raw, from_date, to_date, skip = _decode_discovery_custody(
            raw,
            self.client.configuration,
        )
        return (
            self.client.parse_custodied(
                provider_raw,
                from_date=from_date,
                to_date=to_date,
                skip=skip,
            ),
            attempt.next_eligible_at,
        )

    def _previous_live_end(self, resource: AcquisitionResourceV1) -> datetime:
        attempts = self.state.completed_cycle_attempts(self.installation, resource)
        receipt = attempts[-1].receipt
        assert receipt is not None
        try:
            raw = self.objects.read(receipt.object_receipt.object_key)
        except KeyError as error:
            raise FirefliesAcquisitionError(
                "durable Fireflies discovery custody is missing"
            ) from error
        if hashlib.sha256(raw).hexdigest() != attempts[-1].page_digest:
            raise FirefliesAcquisitionError(
                "durable Fireflies discovery custody failed integrity verification"
            )
        _, _, to_date, _ = _decode_discovery_custody(raw, self.client.configuration)
        return to_date


def fireflies_acquisition_installation_v1(
    configuration: FirefliesInstallationConfigV1,
) -> AcquisitionInstallationV1:
    return AcquisitionInstallationV1(
        tenant_id=configuration.tenant_id,
        source_instance_id=configuration.source_instance_id,
        connector_installation_id=configuration.connector_installation_id,
        installation_generation=configuration.installation_generation,
        source_type="fireflies",
        authority_digest=fireflies_authority_digest_v1(configuration),
        credential_reference=(
            f"secret://environment/{configuration.credential_reference.variable_name}"
        ),
        enabled=configuration.enabled,
    )


def fireflies_poll_resource_v1(
    installation: AcquisitionInstallationV1,
    *,
    lane: AcquisitionLaneV1,
    range_start: datetime | None = None,
    range_end: datetime | None = None,
) -> AcquisitionResourceV1:
    if installation.source_type != "fireflies":
        raise ValueError("Fireflies resource requires a Fireflies installation")
    return AcquisitionResourceV1(
        tenant_id=installation.tenant_id,
        source_instance_id=installation.source_instance_id,
        connector_installation_id=installation.connector_installation_id,
        installation_generation=installation.installation_generation,
        resource_id="transcripts",
        lane=lane,
        range_start=range_start,
        range_end=range_end,
    )


def _assert_resource_authority(
    configuration: FirefliesInstallationConfigV1,
    resource: AcquisitionResourceV1,
) -> None:
    expected = (
        configuration.tenant_id,
        configuration.source_instance_id,
        configuration.connector_installation_id,
        configuration.installation_generation,
    )
    actual = (
        resource.tenant_id,
        resource.source_instance_id,
        resource.connector_installation_id,
        resource.installation_generation,
    )
    if expected != actual or resource.resource_id != "transcripts":
        raise FirefliesAcquisitionError(
            "Fireflies resource authority does not match configuration authority"
        )


def _page_position(
    resource: AcquisitionResourceV1,
    cursor: str | None,
    *,
    now: datetime,
    live_overlap: timedelta,
    previous_live_end: datetime | None,
) -> tuple[datetime, datetime, int]:
    if cursor is not None:
        return _decode_cursor(cursor)
    if resource.lane is AcquisitionLaneV1.BACKFILL:
        assert resource.range_start is not None and resource.range_end is not None
        return resource.range_start.astimezone(UTC), resource.range_end.astimezone(UTC), 0
    to_date = now.astimezone(UTC)
    if previous_live_end is not None and previous_live_end > to_date:
        raise FirefliesAcquisitionError("Fireflies live clock moved before durable watermark")
    watermark = previous_live_end or to_date
    return watermark - live_overlap, to_date, 0


def _encode_cursor(from_date: datetime, to_date: datetime, skip: int | None) -> str:
    if skip is None:
        raise ValueError("Fireflies nonterminal page requires a next skip")
    return json.dumps(
        {
            "from": from_date.astimezone(UTC).isoformat(),
            "skip": skip,
            "to": to_date.astimezone(UTC).isoformat(),
        },
        sort_keys=True,
        separators=(",", ":"),
    )


def _decode_cursor(value: str) -> tuple[datetime, datetime, int]:
    try:
        payload = json.loads(value)
        if type(payload) is not dict or set(payload) != {"from", "skip", "to"}:
            raise ValueError
        from_date = datetime.fromisoformat(payload["from"])
        to_date = datetime.fromisoformat(payload["to"])
        skip = payload["skip"]
    except (TypeError, ValueError, json.JSONDecodeError) as error:
        raise FirefliesAcquisitionError("malformed Fireflies acquisition cursor") from error
    if (
        type(skip) is not int
        or skip < 1
        or from_date.tzinfo is None
        or to_date.tzinfo is None
        or from_date >= to_date
    ):
        raise FirefliesAcquisitionError("malformed Fireflies acquisition cursor")
    return from_date.astimezone(UTC), to_date.astimezone(UTC), skip


def _capture_id(
    installation: AcquisitionInstallationV1,
    resource: AcquisitionResourceV1,
    cursor: str | None,
    cursor_version: int,
) -> str:
    basis = json.dumps(
        {
            "connector_installation_id": installation.connector_installation_id,
            "cursor": cursor,
            "cursor_version": cursor_version,
            "generation": installation.installation_generation,
            "lane": resource.lane.value,
            "resource_id": resource.resource_id,
            "source_instance_id": installation.source_instance_id,
            "tenant_id": installation.tenant_id,
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return hashlib.sha256(basis).hexdigest()[:32]


def _decode_discovery_custody(
    raw: bytes,
    configuration: FirefliesInstallationConfigV1,
) -> tuple[bytes, datetime, datetime, int]:
    page = replay_fireflies_discovery_capture_v1(raw, configuration)
    return page.raw_response, page.from_date, page.to_date, page.request_skip
