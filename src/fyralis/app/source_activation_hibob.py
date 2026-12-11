"""Bind reviewed HiBob selected profiles to durable metadata-first polling."""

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
from fyralis.connectors import (
    AcquisitionCaptureAttemptV1,
    AcquisitionCaptureResultV1,
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    AcquisitionStateConflict,
    HiBobCheckpointV1,
    HiBobInstallationV1,
    HiBobRawNormalizerV1,
    HiBobReadOnlyClientV1,
    HiBobRejected,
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
    SourceHttpUnavailable,
    capture_and_advance_raw_page_v3,
    hibob_batch_ids_v1,
    hibob_capture_command_v1,
    hibob_reviewed_scope_ids_v1,
    normalize_people,
    raw_object_key_v3,
    replay_employee_wakeup,
)
from fyralis.connectors import (
    hibob_authority_digest as authority_digest,
)
from fyralis.connectors import (
    verify_hibob_metadata as verify_metadata,
)
from fyralis.foundation import Contract
from fyralis.ingestion import ProducerVersionsV1

LoadHiBobAuthorityV1 = Callable[[], HiBobInstallationV1 | None]
LoadHiBobLifecycleV1 = Callable[[HiBobInstallationV1], SourceConnectionLifecycleV1 | None]
ResolveHiBobCredentialV1 = Callable[[str], SecretStr]


class _HiBobPageV1(Contract):
    installation_generation: int
    raw_response: bytes
    raw_digest: str


def _initial_checkpoint(
    authority: HiBobInstallationV1, cursor_version: int, captured_at: datetime
) -> HiBobCheckpointV1:
    run_id = hashlib.sha256(
        json.dumps(
            [
                authority.connector_installation_id,
                authority.installation_generation,
                cursor_version,
            ],
            separators=(",", ":"),
        ).encode()
    ).hexdigest()[:32]
    return HiBobCheckpointV1(
        authority_digest=authority_digest(authority),
        run_id=run_id,
        captured_at=captured_at,
    )


def _checkpoint(
    value: str | None,
    authority: HiBobInstallationV1,
    version: int,
    captured_at: datetime,
) -> HiBobCheckpointV1:
    if value is None:
        return _initial_checkpoint(authority, version, captured_at)
    try:
        return HiBobCheckpointV1.model_validate_json(value, strict=True)
    except ValueError as error:
        raise HiBobRejected("HiBob durable checkpoint is malformed") from error


@dataclass
class HiBobGovernedAcquisitionWorkerV1:
    state: PostgresAcquisitionState
    authority: HiBobInstallationV1
    load_authority: LoadHiBobAuthorityV1
    resolve_credential: ResolveHiBobCredentialV1
    objects: RawObjectStore
    reader: RawObjectReader
    broker: RawBroker
    owner_id: str
    lease_ttl: timedelta = timedelta(minutes=5)
    poll_interval: timedelta = timedelta(minutes=5)
    failure_retry_interval: timedelta = timedelta(seconds=30)

    def process_one(self, *, now: datetime) -> AcquisitionCaptureResultV1 | None:
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("HiBob acquisition clock must be timezone-aware")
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
            checkpoint = _checkpoint(
                cursor.cursor_value, self.authority, cursor.cursor_version, now
            )
            command = hibob_capture_command_v1(self.authority, checkpoint)
            attempt = self._attempt(command.capture_id)
            raw: bytes | None = None
            if attempt is not None:
                stored = self.state.capture_command(installation, command.capture_id)
                if not isinstance(stored, RawCaptureCommandV3):
                    raise HiBobRejected("HiBob prepared capture command is malformed")
                checkpoint = _checkpoint(
                    attempt.cursor_before,
                    self.authority,
                    attempt.cursor_version_before,
                    stored.captured_at,
                )
                command = hibob_capture_command_v1(self.authority, checkpoint)
                key = (
                    attempt.receipt.object_receipt.object_key
                    if isinstance(attempt.receipt, RawCustodyReceiptV3)
                    else raw_object_key_v3(command)
                )
                try:
                    raw = self.reader.read(key)
                except (KeyError, RawObjectMissing):
                    raw = None
            token = self.resolve_credential(self.authority.credential_reference)
            client = HiBobReadOnlyClientV1(self.authority, token)
            ids = (
                hibob_batch_ids_v1(self.authority, checkpoint.next_batch)
                if checkpoint.next_batch
                else ()
            )
            if checkpoint.next_batch and not ids:
                raise HiBobRejected("HiBob selected run is already complete")
            if checkpoint.next_batch:
                metadata_checkpoint = checkpoint.model_copy(update={"next_batch": 0})
                verify_metadata(
                    self.authority,
                    self.reader.read(
                        raw_object_key_v3(
                            hibob_capture_command_v1(self.authority, metadata_checkpoint)
                        )
                    ),
                )
            if raw is None:
                raw = (
                    client.people(self.authority, ids)
                    if checkpoint.next_batch
                    else client.metadata()
                )
            if checkpoint.next_batch:
                normalize_people(self.authority, raw, ids)
            else:
                verify_metadata(self.authority, raw)
            page = _HiBobPageV1(
                installation_generation=self.authority.installation_generation,
                raw_response=raw,
                raw_digest=hashlib.sha256(raw).hexdigest(),
            )
            total_batches = (
                len(self.authority.selected_employee_ids) + self.authority.batch_size - 1
            ) // self.authority.batch_size
            cycle_complete = checkpoint.next_batch == total_batches
            cursor_after = (
                None
                if cycle_complete
                else checkpoint.model_copy(
                    update={"next_batch": checkpoint.next_batch + 1}
                ).model_dump_json()
            )
            self._assert_current()
            result = capture_and_advance_raw_page_v3(
                self.state,
                installation,
                lease,
                command,
                page,
                cursor_after=cursor_after,
                cycle_complete=cycle_complete,
                next_eligible_at=now + self.poll_interval if cycle_complete else now,
                objects=self.objects,
                broker=self.broker,
                now=now,
            )
            self._assert_current()
            return result
        except (HiBobRejected, SourceHttpUnavailable) as error:
            retry_interval = self.failure_retry_interval
            if isinstance(error, SourceHttpUnavailable):
                retry_interval = max(retry_interval, timedelta(seconds=error.retry_after_seconds))
            self.state.defer_leased_resource(
                installation,
                lease,
                next_eligible_at=now + retry_interval,
                now=now,
            )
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
            raise HiBobRejected("HiBob activation generation changed during acquisition")


class HiBobActivationBindingProviderV1:
    def __init__(
        self,
        *,
        state: PostgresAcquisitionState,
        load_enabled: LoadHiBobAuthorityV1,
        load_lifecycle: LoadHiBobLifecycleV1,
        expected_secret_reference: str,
        resolve_credential: ResolveHiBobCredentialV1,
        objects: RawObjectStore,
        reader: RawObjectReader,
        broker: RawBroker,
        owner_id: str,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._state = state
        self._load_enabled = load_enabled
        self._load_lifecycle = load_lifecycle
        self._expected_secret_reference = expected_secret_reference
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
            raise HiBobRejected("HiBob activation artifact is disabled")
        lifecycle = self._load_lifecycle(authority)
        if lifecycle is None:
            return ()
        snapshot = lifecycle.snapshot
        expected_scopes = hibob_reviewed_scope_ids_v1(authority)
        if (
            snapshot.secret_reference is None
            or snapshot.secret_reference.secret_id != self._expected_secret_reference
            or snapshot.authority_reference
            != f"company:{authority.company_id}:service-user:{authority.service_user_id}"
            or snapshot.selected_scope_ids != expected_scopes
            or snapshot.state
            not in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}
        ):
            raise HiBobRejected(
                "HiBob activation artifact does not match reviewed lifecycle authority"
            )
        key = (authority.connector_installation_id, authority.installation_generation)
        if key != self._generation_key:
            self._runner = self._build(authority)
            self._generation_key = key
        assert self._runner is not None
        return (SourceAcquisitionBindingV1(lifecycle, self._runner),)

    def _build(self, authority: HiBobInstallationV1) -> GovernedNativeAcquisitionRunnerV1:
        observed_at = self._now()
        installation = authority.acquisition_installation()
        self._state.register_installation(installation, now=observed_at)
        resource = AcquisitionResourceV1(
            tenant_id=installation.tenant_id,
            source_instance_id=installation.source_instance_id,
            connector_installation_id=installation.connector_installation_id,
            installation_generation=installation.installation_generation,
            resource_id="selected-people",
            lane=AcquisitionLaneV1.LIVE,
        )
        if (
            self._state.registered_resource(
                installation,
                resource_id=resource.resource_id,
                lane=resource.lane,
            )
            is None
        ):
            self._state.register_resource(resource, now=observed_at)
        worker = HiBobGovernedAcquisitionWorkerV1(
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


class PersistedHiBobRawNormalizerV1:
    def __init__(
        self,
        *,
        state: PostgresAcquisitionState,
        load_authority: LoadHiBobAuthorityV1,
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
            raise HiBobRejected("HiBob normalization authority is unavailable")
        if not isinstance(message, RawCaptureMessageV3):
            raise HiBobRejected("HiBob normalization requires raw capture v3")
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
            raise HiBobRejected("HiBob raw capture differs from current reviewed generation")
        if message.ingress_kind == "native_webhook":
            return self._webhook(authority, message, raw_page, delivery)
        attempt = self._state.capture_attempt(
            authority.acquisition_installation(), message.capture_id
        )
        checkpoint = _checkpoint(
            attempt.cursor_before,
            authority,
            attempt.cursor_version_before,
            message.captured_at,
        )
        return HiBobRawNormalizerV1(
            authority,
            checkpoint,
            producer_versions=self._producer_versions,
        )(message, raw_page, delivery)

    def _webhook(
        self,
        authority: HiBobInstallationV1,
        message: RawCaptureMessageV3,
        raw_page: bytes,
        delivery: RawDeliveryV1,
    ) -> tuple[NormalizationOutputV1, ...]:
        if (
            message.tenant_id != authority.tenant_id
            or message.source_instance_id != authority.source_instance_id
            or message.connector_installation_id != authority.connector_installation_id
            or message.installation_generation != authority.installation_generation
            or message.resource_kind != "hibob_employee_wakeup"
            or message.resource_id != message.object_content_digest
            or delivery.stream_name != message.stream_name
        ):
            raise HiBobRejected("HiBob webhook normalization authority mismatch")
        control = replay_employee_wakeup(
            authority, raw_page, expected_digest=message.object_content_digest
        )
        payload = json.dumps(
            control.model_dump(mode="json"),
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
        return (
            NormalizationOutputV1(
                stream_name="fyralis.v1.control.hibob",
                kind=NormalizationOutputKindV1.CONTROL,
                message_key=hashlib.sha256(payload).hexdigest(),
                payload=payload,
            ),
        )


__all__ = [
    "HiBobActivationBindingProviderV1",
    "HiBobGovernedAcquisitionWorkerV1",
    "PersistedHiBobRawNormalizerV1",
]
