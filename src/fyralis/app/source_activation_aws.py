"""Bind reviewed AWS cross-account authority to durable tagged-resource polling."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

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
    AwsBootstrapCredentialsV1,
    AwsCheckpointV1,
    AwsInstallationV1,
    AwsRawNormalizerV1,
    AwsReadOnlyClientV1,
    AwsRejected,
    AwsSdkPort,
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
    aws_capture_command_v1,
    capture_and_advance_raw_page_v3,
    raw_object_key_v3,
    replay_control,
)
from fyralis.connectors import (
    aws_authority_digest as authority_digest,
)
from fyralis.foundation import Contract

LoadAwsAuthorityV1 = Callable[[], AwsInstallationV1 | None]
LoadAwsLifecycleV1 = Callable[[AwsInstallationV1], SourceConnectionLifecycleV1 | None]
ResolveAwsBootstrapV1 = Callable[[str], AwsBootstrapCredentialsV1]


class _AwsPageV1(Contract):
    installation_generation: int
    raw_response: bytes
    raw_digest: str


def _initial_checkpoint(
    authority: AwsInstallationV1, version: int, captured_at: datetime
) -> AwsCheckpointV1:
    run_id = hashlib.sha256(
        json.dumps(
            [authority.connector_installation_id, authority.installation_generation, version],
            separators=(",", ":"),
        ).encode()
    ).hexdigest()[:32]
    return AwsCheckpointV1(
        authority_digest=authority_digest(authority),
        run_id=run_id,
        captured_at=captured_at,
    )


def _checkpoint(
    value: str | None,
    authority: AwsInstallationV1,
    version: int,
    captured_at: datetime,
) -> AwsCheckpointV1:
    if value is None:
        return _initial_checkpoint(authority, version, captured_at)
    try:
        return AwsCheckpointV1.model_validate_json(value, strict=True)
    except ValueError as error:
        raise AwsRejected("AWS durable checkpoint is malformed") from error


@dataclass
class AwsGovernedAcquisitionWorkerV1:
    state: PostgresAcquisitionState
    authority: AwsInstallationV1
    load_authority: LoadAwsAuthorityV1
    resolve_bootstrap: ResolveAwsBootstrapV1
    sdk: AwsSdkPort
    objects: RawObjectStore
    reader: RawObjectReader
    broker: RawBroker
    owner_id: str
    lease_ttl: timedelta = timedelta(minutes=5)
    poll_interval: timedelta = timedelta(minutes=15)
    failure_retry_interval: timedelta = timedelta(seconds=30)

    def process_one(self, *, now: datetime) -> AcquisitionCaptureResultV1 | None:
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("AWS acquisition clock must be timezone-aware")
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
            command = aws_capture_command_v1(self.authority, checkpoint)
            attempt = self._attempt(command.capture_id)
            raw: bytes | None = None
            if attempt is not None:
                stored = self.state.capture_command(installation, command.capture_id)
                if not isinstance(stored, RawCaptureCommandV3):
                    raise AwsRejected("AWS prepared capture command is malformed")
                checkpoint = _checkpoint(
                    attempt.cursor_before,
                    self.authority,
                    attempt.cursor_version_before,
                    stored.captured_at,
                )
                command = aws_capture_command_v1(self.authority, checkpoint)
                key = (
                    attempt.receipt.object_receipt.object_key
                    if isinstance(attempt.receipt, RawCustodyReceiptV3)
                    else raw_object_key_v3(command)
                )
                try:
                    raw = self.reader.read(key)
                except (KeyError, RawObjectMissing):
                    raw = None
            if raw is None:
                try:
                    raw = self.reader.read(raw_object_key_v3(command))
                except (KeyError, RawObjectMissing):
                    raw = None
            if raw is None:
                client = AwsReadOnlyClientV1.assume_role(
                    self.authority, self.resolve_bootstrap, sdk=self.sdk
                )

                def seal(value: bytes) -> None:
                    nonlocal raw
                    if raw is not None:
                        raise AwsRejected("AWS SDK supplied duplicate response bytes")
                    raw = value
                    page = _AwsPageV1(
                        installation_generation=self.authority.installation_generation,
                        raw_response=value,
                        raw_digest=hashlib.sha256(value).hexdigest(),
                    )
                    self.objects.put_if_absent(raw_object_key_v3(command), value, page.raw_digest)

                client.read(
                    self.authority.selected_regions[checkpoint.region_index],
                    checkpoint.token,
                    seal,
                )
            if raw is None:
                raise AwsRejected("AWS transport supplied no response bytes")
            _control, successor = replay_control(
                self.authority,
                checkpoint,
                raw,
                expected_digest=hashlib.sha256(raw).hexdigest(),
            )
            page = _AwsPageV1(
                installation_generation=self.authority.installation_generation,
                raw_response=raw,
                raw_digest=hashlib.sha256(raw).hexdigest(),
            )
            self._assert_current()
            result = capture_and_advance_raw_page_v3(
                self.state,
                installation,
                lease,
                command,
                page,
                cursor_after=None if successor.done else successor.model_dump_json(),
                cycle_complete=successor.done,
                # A retry must reproduce the prepared cursor intent even after time advances.
                next_eligible_at=(
                    attempt.next_eligible_at
                    if attempt is not None
                    else now + self.poll_interval
                    if successor.done
                    else now
                ),
                objects=self.objects,
                broker=self.broker,
                now=now,
            )
            self._assert_current()
            return result
        except AwsRejected:
            self.state.defer_leased_resource(
                installation,
                lease,
                next_eligible_at=now + self.failure_retry_interval,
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
            raise AwsRejected("AWS activation generation changed during acquisition")


class AwsActivationBindingProviderV1:
    def __init__(
        self,
        *,
        state: PostgresAcquisitionState,
        load_enabled: LoadAwsAuthorityV1,
        load_lifecycle: LoadAwsLifecycleV1,
        expected_secret_reference: str,
        resolve_bootstrap: ResolveAwsBootstrapV1,
        sdk: AwsSdkPort,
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
        self._resolve_bootstrap = resolve_bootstrap
        self._sdk = sdk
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
            raise AwsRejected("AWS activation artifact is disabled")
        lifecycle = self._load_lifecycle(authority)
        if lifecycle is None:
            return ()
        snapshot = lifecycle.snapshot
        expected_scopes = tuple(
            sorted(
                [f"region:{item}" for item in authority.selected_regions]
                + [f"type:{item}" for item in authority.selected_resource_types]
            )
        )
        if (
            snapshot.secret_reference is None
            or snapshot.secret_reference.secret_id != self._expected_secret_reference
            or snapshot.authority_reference
            != f"account:{authority.account_id}:role:{authority.role_arn}"
            or snapshot.selected_scope_ids != expected_scopes
            or snapshot.state
            not in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}
        ):
            raise AwsRejected("AWS activation artifact does not match reviewed lifecycle authority")
        key = (authority.connector_installation_id, authority.installation_generation)
        if key != self._generation_key:
            self._runner = self._build(authority)
            self._generation_key = key
        assert self._runner is not None
        return (SourceAcquisitionBindingV1(lifecycle, self._runner),)

    def _build(self, authority: AwsInstallationV1) -> GovernedNativeAcquisitionRunnerV1:
        observed_at = self._now()
        installation = authority.acquisition_installation()
        self._state.register_installation(installation, now=observed_at)
        resource = AcquisitionResourceV1(
            tenant_id=installation.tenant_id,
            source_instance_id=installation.source_instance_id,
            connector_installation_id=installation.connector_installation_id,
            installation_generation=installation.installation_generation,
            resource_id="selected-tagged-resources",
            lane=AcquisitionLaneV1.LIVE,
        )
        if (
            self._state.registered_resource(
                installation, resource_id=resource.resource_id, lane=resource.lane
            )
            is None
        ):
            self._state.register_resource(resource, now=observed_at)
        worker = AwsGovernedAcquisitionWorkerV1(
            state=self._state,
            authority=authority,
            load_authority=self._load_enabled,
            resolve_bootstrap=self._resolve_bootstrap,
            sdk=self._sdk,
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


class PersistedAwsRawNormalizerV1:
    def __init__(
        self, *, state: PostgresAcquisitionState, load_authority: LoadAwsAuthorityV1
    ) -> None:
        self._state = state
        self._load_authority = load_authority

    def __call__(
        self, message: RawCaptureMessage, raw_page: bytes, delivery: RawDeliveryV1
    ) -> tuple[NormalizationOutputV1, ...]:
        authority = self._load_authority()
        if authority is None or not authority.enabled:
            raise AwsRejected("AWS normalization authority is unavailable")
        if not isinstance(message, RawCaptureMessageV3):
            raise AwsRejected("AWS normalization requires raw capture v3")
        attempt = self._state.capture_attempt(
            authority.acquisition_installation(), message.capture_id
        )
        checkpoint = _checkpoint(
            attempt.cursor_before,
            authority,
            attempt.cursor_version_before,
            message.captured_at,
        )
        return AwsRawNormalizerV1(authority, checkpoint)(message, raw_page, delivery)


__all__ = [
    "AwsActivationBindingProviderV1",
    "AwsGovernedAcquisitionWorkerV1",
    "PersistedAwsRawNormalizerV1",
]
