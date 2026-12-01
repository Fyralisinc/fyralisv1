"""Bind reviewed Ashby jobs authority to durable polling and exact replay."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from pydantic import SecretStr

from fyralis.app.source_activation_supervisor import SourceAcquisitionBindingV1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
)
from fyralis.app.source_native_runner import GovernedNativeAcquisitionRunnerV1
from fyralis.connectors.ashby import (
    AshbyAuthorityV1,
    AshbyClientV1,
    AshbyError,
    AshbyPositionV1,
    AshbyRawNormalizerV1,
    AshbyRetryLater,
    ashby_capture_id_v1,
    capture_and_advance_ashby_page_v1,
    decode_jobs_page,
    replay_ashby_webhook_wakeup_v1,
)
from fyralis.connectors.http import SourceHttpUnavailable
from fyralis.connectors.runtime import (
    AcquisitionCaptureAttemptV1,
    AcquisitionCaptureResultV1,
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    AcquisitionStateConflict,
    NormalizationOutputKindV1,
    NormalizationOutputV1,
    PostgresAcquisitionState,
    RawBroker,
    RawCaptureCommandV3,
    RawCaptureMessage,
    RawCaptureMessageV3,
    RawCustodyReceiptV3,
    RawDeliveryV1,
    RawObjectMissing,
    RawObjectReader,
    RawObjectStore,
    raw_object_key_v3,
)
from fyralis.ingestion import ProducerVersionsV1

LoadAshbyAuthorityV1 = Callable[[], AshbyAuthorityV1 | None]
LoadAshbyLifecycleV1 = Callable[[AshbyAuthorityV1], SourceConnectionLifecycleV1 | None]
ResolveAshbyCredentialV1 = Callable[[str], SecretStr]


def _initial_position(authority: AshbyAuthorityV1, cursor_version: int) -> AshbyPositionV1:
    cycle_id = hashlib.sha256(
        json.dumps(
            [
                authority.connector_installation_id,
                authority.installation_generation,
                "jobs",
                cursor_version,
            ],
            separators=(",", ":"),
        ).encode()
    ).hexdigest()[:32]
    return AshbyPositionV1(cycle_id=cycle_id)


def _position(value: str | None, authority: AshbyAuthorityV1, version: int) -> AshbyPositionV1:
    if value is None:
        return _initial_position(authority, version)
    try:
        return AshbyPositionV1.model_validate_json(value, strict=True)
    except ValueError as error:
        raise AshbyError("Ashby durable position is malformed") from error


@dataclass
class AshbyGovernedAcquisitionWorkerV1:
    state: PostgresAcquisitionState
    authority: AshbyAuthorityV1
    load_authority: LoadAshbyAuthorityV1
    resolve_credential: ResolveAshbyCredentialV1
    objects: RawObjectStore
    reader: RawObjectReader
    broker: RawBroker
    owner_id: str
    lease_ttl: timedelta = timedelta(minutes=5)
    poll_interval: timedelta = timedelta(minutes=5)
    failure_retry_interval: timedelta = timedelta(seconds=30)

    def process_one(self, *, now: datetime) -> AcquisitionCaptureResultV1 | None:
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("Ashby acquisition clock must be timezone-aware")
        self._assert_current()
        installation = self.authority.acquisition_installation()
        try:
            lease = self.state.acquire_next_lease(
                installation, owner_id=self.owner_id, now=now, ttl=self.lease_ttl
            )
        except AcquisitionStateConflict as error:
            if str(error) == "no acquisition resource is currently eligible":
                return None
            raise
        try:
            resource = self.state.resource_for_lease(installation, lease, now=now)
            cursor = self.state.cursor(installation, resource)
            position = _position(cursor.cursor_value, self.authority, cursor.cursor_version)
            capture_id = ashby_capture_id_v1(self.authority, position)
            attempt = self._attempt(capture_id)
            captured_at = now
            raw: bytes | None = None
            if attempt is not None:
                replay_position = _position(
                    attempt.cursor_before,
                    self.authority,
                    attempt.cursor_version_before,
                )
                if replay_position != position:
                    raise AshbyError("Ashby prepared replay position changed")
                command = self.state.capture_command(installation, capture_id)
                if not isinstance(command, RawCaptureCommandV3):
                    raise AshbyError("Ashby prepared capture command is malformed")
                captured_at = command.captured_at
                key = (
                    attempt.receipt.object_receipt.object_key
                    if isinstance(attempt.receipt, RawCustodyReceiptV3)
                    else raw_object_key_v3(command)
                )
                try:
                    raw = self.reader.read(key)
                except (KeyError, RawObjectMissing):
                    raw = None
            page = (
                AshbyClientV1(self.authority, self.resolve_credential).jobs_page(position)
                if raw is None
                else decode_jobs_page(self.authority, position, raw)
            )
            self._assert_current()
            result = capture_and_advance_ashby_page_v1(
                self.state,
                self.authority,
                lease,
                page,
                captured_at=captured_at,
                now=now,
                next_eligible_at=(
                    now + self.poll_interval if not page.response.moreDataAvailable else now
                ),
                objects=self.objects,
                broker=self.broker,
            )
            self._assert_current()
            return result
        except AshbyError as error:
            retry_interval = self.failure_retry_interval
            if isinstance(error, AshbyRetryLater) and error.retryable:
                retry_interval = max(retry_interval, timedelta(seconds=error.retry_after_seconds))
            self.state.defer_leased_resource(
                installation,
                lease,
                next_eligible_at=now + retry_interval,
                now=now,
            )
            if isinstance(error, AshbyRetryLater) and error.retryable:
                raise SourceHttpUnavailable(
                    "Ashby source is temporarily unavailable",
                    retry_after_seconds=error.retry_after_seconds,
                ) from error
            raise
        finally:
            self.state.release_lease(installation, lease, now=now)

    def _attempt(self, capture_id: str) -> AcquisitionCaptureAttemptV1 | None:
        try:
            return self.state.capture_attempt(self.authority.acquisition_installation(), capture_id)
        except AcquisitionStateConflict as error:
            if str(error) == "capture attempt is not prepared":
                return None
            raise

    def _assert_current(self) -> None:
        if self.load_authority() != self.authority:
            raise AshbyError("Ashby activation generation changed during acquisition")


class AshbyActivationBindingProviderV1:
    def __init__(
        self,
        *,
        state: PostgresAcquisitionState,
        load_enabled: LoadAshbyAuthorityV1,
        load_lifecycle: LoadAshbyLifecycleV1,
        resolve_credential: ResolveAshbyCredentialV1,
        objects: RawObjectStore,
        reader: RawObjectReader,
        broker: RawBroker,
        owner_id: str,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        if not owner_id.strip():
            raise ValueError("Ashby activation owner cannot be blank")
        self._state = state
        self._load_enabled = load_enabled
        self._load_lifecycle = load_lifecycle
        self._resolve_credential = resolve_credential
        self._objects = objects
        self._reader = reader
        self._broker = broker
        self._owner_id = owner_id
        self._now = now
        self._generation_key: tuple[str, int] | None = None
        self._runner: GovernedNativeAcquisitionRunnerV1 | None = None

    def __call__(self) -> Sequence[SourceAcquisitionBindingV1]:
        authority = self._load_enabled()
        if authority is None:
            return ()
        if not authority.enabled:
            raise AshbyError("Ashby activation artifact is disabled")
        lifecycle = self._load_lifecycle(authority)
        if lifecycle is None:
            return ()
        snapshot = lifecycle.snapshot
        if (
            snapshot.connector_installation_id != authority.connector_installation_id
            or snapshot.installation_generation != authority.installation_generation
            or snapshot.secret_reference is None
            or snapshot.secret_reference.secret_id != authority.credential_reference
            or snapshot.authority_reference != f"organization:{authority.organization_id}"
            or snapshot.selected_scope_ids != ("jobs:read",)
            or snapshot.state
            not in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}
        ):
            raise AshbyError(
                "Ashby activation artifact does not match reviewed lifecycle authority"
            )
        key = (authority.connector_installation_id, authority.installation_generation)
        if key != self._generation_key:
            self._runner = self._build(authority)
            self._generation_key = key
        assert self._runner is not None
        return (SourceAcquisitionBindingV1(lifecycle, self._runner),)

    def _build(self, authority: AshbyAuthorityV1) -> GovernedNativeAcquisitionRunnerV1:
        observed_at = self._now()
        installation = authority.acquisition_installation()
        self._state.register_installation(installation, now=observed_at)
        resource = AcquisitionResourceV1(
            tenant_id=installation.tenant_id,
            source_instance_id=installation.source_instance_id,
            connector_installation_id=installation.connector_installation_id,
            installation_generation=installation.installation_generation,
            resource_id="jobs",
            lane=AcquisitionLaneV1.LIVE,
        )
        if (
            self._state.registered_resource(
                installation, resource_id="jobs", lane=AcquisitionLaneV1.LIVE
            )
            is None
        ):
            self._state.register_resource(resource, now=observed_at)
        worker = AshbyGovernedAcquisitionWorkerV1(
            state=self._state,
            authority=authority,
            load_authority=self._load_enabled,
            resolve_credential=self._resolve_credential,
            objects=self._objects,
            reader=self._reader,
            broker=self._broker,
            owner_id=self._owner_id,
        )

        def initial_sync_complete() -> bool:
            try:
                self._state.completed_cycle_attempts(installation, resource)
            except AcquisitionStateConflict as error:
                if str(error) == "resource has no complete cycle":
                    return False
                raise
            return True

        return GovernedNativeAcquisitionRunnerV1(worker, (initial_sync_complete,), now=self._now)


class PersistedAshbyRawNormalizerV1:
    def __init__(
        self,
        *,
        state: PostgresAcquisitionState,
        load_authority: LoadAshbyAuthorityV1,
        producer_versions: ProducerVersionsV1,
    ) -> None:
        self._state = state
        self._load_authority = load_authority
        self._producer_versions = producer_versions

    def __call__(
        self,
        message: RawCaptureMessage,
        raw_page: bytes,
        delivery: RawDeliveryV1,
    ) -> tuple[NormalizationOutputV1, ...]:
        authority = self._load_authority()
        if authority is None or not authority.enabled:
            raise AshbyError("Ashby normalization authority is unavailable")
        if not isinstance(message, RawCaptureMessageV3):
            raise AshbyError("Ashby normalization requires raw capture v3")
        if (
            message.tenant_id,
            message.source_instance_id,
            message.connector_installation_id,
            message.installation_generation,
        ) != (
            authority.tenant_id,
            authority.source_instance_id,
            authority.connector_installation_id,
            authority.installation_generation,
        ):
            raise AshbyError("Ashby raw capture differs from current reviewed generation")
        if message.ingress_kind == "ashby_webhook_wakeup":
            return self._webhook(authority, message, raw_page, delivery)
        attempt = self._state.capture_attempt(
            authority.acquisition_installation(), message.capture_id
        )
        position = _position(attempt.cursor_before, authority, attempt.cursor_version_before)
        return AshbyRawNormalizerV1(
            authority,
            position,
            producer_versions=self._producer_versions,
        )(message, raw_page, delivery)

    @staticmethod
    def _webhook(
        authority: AshbyAuthorityV1,
        message: RawCaptureMessageV3,
        raw_page: bytes,
        delivery: RawDeliveryV1,
    ) -> tuple[NormalizationOutputV1, ...]:
        if (
            message.tenant_id != authority.tenant_id
            or message.source_instance_id != authority.source_instance_id
            or message.connector_installation_id != authority.connector_installation_id
            or message.installation_generation != authority.installation_generation
            or message.resource_kind != "ashby_jobs"
            or message.resource_id != "jobs"
            or delivery.stream_name != message.stream_name
        ):
            raise AshbyError("Ashby webhook normalization authority mismatch")
        control = replay_ashby_webhook_wakeup_v1(
            authority, raw_page, expected_digest=message.object_content_digest
        )
        payload = json.dumps(
            control.model_dump(mode="json"), sort_keys=True, separators=(",", ":")
        ).encode()
        return (
            NormalizationOutputV1(
                stream_name="fyralis.v1.control.ashby",
                kind=NormalizationOutputKindV1.CONTROL,
                message_key=hashlib.sha256(payload).hexdigest(),
                payload=payload,
            ),
        )


__all__ = [
    "AshbyActivationBindingProviderV1",
    "AshbyGovernedAcquisitionWorkerV1",
    "PersistedAshbyRawNormalizerV1",
]
