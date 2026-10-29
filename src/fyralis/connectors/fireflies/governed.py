from __future__ import annotations

import base64
import binascii
import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Protocol

from fyralis.connectors.runtime import (
    AcquisitionCaptureResultV1,
    AcquisitionInstallationV1,
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    AcquisitionStateConflict,
    PostgresAcquisitionState,
    RawBroker,
    RawCaptureCommandV2,
    RawObjectStore,
    capture_raw_page_v2,
)

from .client import FirefliesGraphQLClientV1, fireflies_transcripts_query_digest_v1
from .custody import capture_fireflies_transcript_v1
from .errors import FirefliesAcquisitionError
from .types import (
    FirefliesInstallationConfigV1,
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
        self.raw_response = _canonical_bytes(
            {
                "authority_sha256": fireflies_authority_digest_v1(configuration),
                "installation_generation": page.installation_generation,
                "operation_name": "FyralisFirefliesTranscriptsV1",
                "provider_response_base64": base64.b64encode(page.raw_response).decode(),
                "provider_response_sha256": page.raw_digest,
                "query_sha256": fireflies_transcripts_query_digest_v1(),
                "schema_version": "fireflies-raw-transcript-index-capture-v1",
                "variables": _page_variables(page, configuration),
            }
        )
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
    ) -> None:
        capture_fireflies_transcript_v1(
            self.configuration,
            reference,
            self._client,
            current_configuration=self._current_configuration,
            objects=objects,
            broker=broker,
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
            if self.state.cycle_page_count(self.installation, resource) >= self.client.max_pages:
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
            command = RawCaptureCommandV2(
                tenant_id=self.installation.tenant_id,
                source_instance_id=self.installation.source_instance_id,
                connector_installation_id=self.installation.connector_installation_id,
                installation_generation=self.installation.installation_generation,
                capture_id=capture_id,
                ingress_kind="fireflies_poll",
                resource_kind="fireflies_transcript_index",
                resource_id=resource.resource_id,
                stream_name="fyralis.v1.raw.fireflies",
            )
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
                receipt = capture_raw_page_v2(
                    command,
                    custody_page,
                    objects=self.objects,
                    broker=self.broker,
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
                self.client.capture_transcript(
                    reference,
                    objects=self.objects,
                    broker=self.broker,
                )
            if self.after_stage is not None:
                self.after_stage("transcripts_custodied")
            self.client.assert_current_authority()
            return self.state.advance_cursor(
                self.installation,
                lease,
                command.capture_id,
                now=now,
            )
        except FirefliesAcquisitionError:
            self.state.defer_leased_resource(
                self.installation,
                lease,
                next_eligible_at=now + self.failure_retry_interval,
                now=now,
            )
            raise
        finally:
            self.state.release_lease(self.installation, lease, now=now)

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


def _page_variables(
    page: FirefliesTranscriptPageV1,
    configuration: FirefliesInstallationConfigV1,
) -> dict[str, object]:
    return {
        "channelId": None,
        "fromDate": _milliseconds_iso(page.from_date),
        "limit": configuration.limits.page_size,
        "organizers": [],
        "participants": [],
        "skip": page.request_skip,
        "toDate": _milliseconds_iso(page.to_date),
    }


def _decode_discovery_custody(
    raw: bytes,
    configuration: FirefliesInstallationConfigV1,
) -> tuple[bytes, datetime, datetime, int]:
    def unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
        value: dict[str, object] = {}
        for key, item in pairs:
            if key in value:
                raise ValueError("duplicate field")
            value[key] = item
        return value

    try:
        value = json.loads(raw, object_pairs_hook=unique)
        expected = {
            "authority_sha256",
            "installation_generation",
            "operation_name",
            "provider_response_base64",
            "provider_response_sha256",
            "query_sha256",
            "schema_version",
            "variables",
        }
        if type(value) is not dict or set(value) != expected:
            raise ValueError
        variables = value["variables"]
        if type(variables) is not dict or set(variables) != {
            "channelId",
            "fromDate",
            "limit",
            "organizers",
            "participants",
            "skip",
            "toDate",
        }:
            raise ValueError
        if (
            value["schema_version"] != "fireflies-raw-transcript-index-capture-v1"
            or value["operation_name"] != "FyralisFirefliesTranscriptsV1"
            or value["query_sha256"] != fireflies_transcripts_query_digest_v1()
            or value["authority_sha256"] != fireflies_authority_digest_v1(configuration)
            or value["installation_generation"] != configuration.installation_generation
            or variables["limit"] != configuration.limits.page_size
            or variables["organizers"] != []
            or variables["participants"] != []
            or variables["channelId"] is not None
            or type(variables["skip"]) is not int
            or variables["skip"] < 0
            or type(value["provider_response_base64"]) is not str
            or type(value["provider_response_sha256"]) is not str
        ):
            raise ValueError
        provider_raw = base64.b64decode(value["provider_response_base64"], validate=True)
        if hashlib.sha256(provider_raw).hexdigest() != value["provider_response_sha256"]:
            raise ValueError
        from_date = datetime.fromisoformat(str(variables["fromDate"]).replace("Z", "+00:00"))
        to_date = datetime.fromisoformat(str(variables["toDate"]).replace("Z", "+00:00"))
        if from_date.tzinfo is None or to_date.tzinfo is None or from_date >= to_date:
            raise ValueError
    except (binascii.Error, json.JSONDecodeError, TypeError, ValueError) as error:
        raise FirefliesAcquisitionError("invalid Fireflies discovery custody") from error
    return provider_raw, from_date.astimezone(UTC), to_date.astimezone(UTC), variables["skip"]


def _milliseconds_iso(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _canonical_bytes(value: object) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
