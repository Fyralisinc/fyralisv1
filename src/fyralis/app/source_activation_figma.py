"""Bind reviewed Figma roots to durable polling and exact replay normalization."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal

from pydantic import Field, SecretStr

from fyralis.app.source_activation_supervisor import SourceAcquisitionBindingV1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
)
from fyralis.app.source_native_runner import GovernedNativeAcquisitionRunnerV1
from fyralis.connectors.figma import (
    FigmaAuthorityV1,
    FigmaClientV1,
    FigmaError,
    FigmaPageV1,
    FigmaRawNormalizerV1,
    FigmaReadV1,
    capture_command,
    decode_page,
    figma_capture_id_v1,
    replay_figma_webhook_v1,
)
from fyralis.connectors.http import SourceHttpUnavailable
from fyralis.connectors.runtime import (
    AcquisitionCaptureAttemptV1,
    AcquisitionCaptureResultV1,
    AcquisitionInstallationV1,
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
    capture_and_advance_raw_page_v3,
    raw_object_key_v3,
)
from fyralis.foundation import Contract
from fyralis.ingestion import ProducerVersionsV1

LoadFigmaAuthorityV1 = Callable[[], FigmaAuthorityV1 | None]
LoadFigmaLifecycleV1 = Callable[[FigmaAuthorityV1], SourceConnectionLifecycleV1 | None]
ResolveFigmaCredentialV1 = Callable[[str], SecretStr]


class FigmaRuntimeCursorV1(Contract):
    read: FigmaReadV1
    project_inventory_capture_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")


def _root_resource(
    installation: AcquisitionInstallationV1, *, kind: str, resource_id: str
) -> AcquisitionResourceV1:
    del kind
    return AcquisitionResourceV1(
        tenant_id=installation.tenant_id,
        source_instance_id=installation.source_instance_id,
        connector_installation_id=installation.connector_installation_id,
        installation_generation=installation.installation_generation,
        resource_id=resource_id,
        lane=AcquisitionLaneV1.LIVE,
    )


def _project_file_resource(
    installation: AcquisitionInstallationV1, *, project_id: str, file_key: str
) -> AcquisitionResourceV1:
    del project_id
    return _root_resource(
        installation,
        kind="file",
        resource_id=file_key,
    )


def _read_context(value: str | None) -> FigmaRuntimeCursorV1:
    if value is None:
        raise FigmaError("Figma durable replay context is unavailable")
    try:
        return FigmaRuntimeCursorV1.model_validate_json(value, strict=True)
    except ValueError as error:
        raise FigmaError("Figma durable replay context is malformed") from error


@dataclass
class FigmaGovernedAcquisitionWorkerV1:
    state: PostgresAcquisitionState
    authority: FigmaAuthorityV1
    load_authority: LoadFigmaAuthorityV1
    resolve_credential: ResolveFigmaCredentialV1
    objects: RawObjectStore
    reader: RawObjectReader
    broker: RawBroker
    owner_id: str
    lease_ttl: timedelta = timedelta(minutes=5)
    poll_interval: timedelta = timedelta(minutes=5)
    failure_retry_interval: timedelta = timedelta(seconds=30)

    @property
    def installation(self) -> AcquisitionInstallationV1:
        return self.authority.acquisition_installation()

    def process_one(self, *, now: datetime) -> AcquisitionCaptureResultV1 | None:
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("Figma acquisition clock must be timezone-aware")
        self._assert_current()
        installation = self.installation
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
            kind, provider_id, discovered = self._resource_identity(resource.resource_id)
            inventory: FigmaPageV1 | None = None
            inventory_receipt: RawCustodyReceiptV3 | None = None
            inventory_capture_id: str | None = None
            if discovered:
                inventory_result = self._project_inventory_for_file(provider_id)
                if inventory_result is None:
                    self.state.defer_leased_resource(
                        installation,
                        lease,
                        next_eligible_at=now + self.poll_interval,
                        now=now,
                    )
                    return None
                inventory, inventory_receipt = inventory_result
                inventory_capture_id = inventory_receipt.capture_id
            cycle_id = (
                inventory.read.cycle_id
                if inventory is not None
                else hashlib.sha256(
                    json.dumps(
                        [
                            self.authority.connector_installation_id,
                            self.authority.installation_generation,
                            resource.resource_id,
                            cursor.cursor_version,
                        ],
                        separators=(",", ":"),
                    ).encode()
                ).hexdigest()[:32]
            )
            read = FigmaReadV1(kind=kind, resource_id=provider_id, cycle_id=cycle_id)
            capture_id = figma_capture_id_v1(self.authority, read)
            attempt = self._attempt(capture_id)
            if discovered and attempt is not None and attempt.status == "complete":
                # A discovered file belongs to exactly one custodied folder cycle. The
                # next folder capture wakes it; reusing this identity with a new file
                # cursor would conflict with immutable custody and cannot observe edits.
                self.state.defer_leased_resource(
                    installation, lease, next_eligible_at=now + self.poll_interval, now=now
                )
                return None
            captured_at = now
            if attempt is not None:
                context = _read_context(attempt.cursor_after)
                if context.read != read:
                    raise FigmaError("Figma prepared replay context changed")
                if context.project_inventory_capture_id != inventory_capture_id:
                    if context.project_inventory_capture_id is None:
                        raise FigmaError("Figma prepared inventory context changed")
                    inventory, inventory_receipt = self._inventory_by_capture_id(
                        context.project_inventory_capture_id
                    )
                    inventory_capture_id = context.project_inventory_capture_id
                stored_command = self.state.capture_command(installation, capture_id)
                if not isinstance(stored_command, RawCaptureCommandV3):
                    raise FigmaError("Figma prepared capture command is malformed")
                captured_at = stored_command.captured_at
                raw = self._read_prepared_raw(stored_command, attempt)
                page = (
                    None
                    if raw is None
                    else decode_page(
                        self.authority,
                        read,
                        raw,
                        project_inventory=inventory,
                    )
                )
            else:
                page = None
            if page is None:
                page = FigmaClientV1(self.authority, self.resolve_credential).read(
                    read,
                    project_inventory=inventory,
                    inventory_custody=inventory_receipt,
                )
            self._assert_current()
            command = capture_command(
                self.authority,
                page,
                captured_at=captured_at,
                project_inventory=inventory,
            )
            context = FigmaRuntimeCursorV1(
                read=read, project_inventory_capture_id=inventory_capture_id
            )

            def register_discovered(stage: str) -> None:
                if stage == "receipt_persisted" and page.read.kind == "project":
                    self._register_project_files(page, now=now)

            result = capture_and_advance_raw_page_v3(
                self.state,
                installation,
                lease,
                command,
                page,
                cursor_after=context.model_dump_json(),
                cycle_complete=True,
                next_eligible_at=now + self.poll_interval,
                objects=self.objects,
                broker=self.broker,
                now=now,
                after_stage=register_discovered,
            )
            if page.read.kind == "project":
                self._register_project_files(page, now=now)
            self._assert_current()
            return result
        except FigmaError as error:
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
            return self.state.capture_attempt(self.installation, capture_id)
        except AcquisitionStateConflict as error:
            if str(error) == "capture attempt is not prepared":
                return None
            raise

    def _read_prepared_raw(
        self, command: RawCaptureCommandV3, attempt: AcquisitionCaptureAttemptV1
    ) -> bytes | None:
        key = (
            attempt.receipt.object_receipt.object_key
            if isinstance(attempt.receipt, RawCustodyReceiptV3)
            else raw_object_key_v3(command)
        )
        try:
            return self.reader.read(key)
        except (KeyError, RawObjectMissing):
            return None

    def _latest_project_inventory(self, project_id: str) -> tuple[FigmaPageV1, RawCustodyReceiptV3]:
        resource = self.state.registered_resource(
            self.installation,
            resource_id=project_id,
            lane=AcquisitionLaneV1.LIVE,
        )
        if resource is None:
            raise FigmaError("Figma selected project resource is unavailable")
        attempts = self.state.completed_cycle_attempts(self.installation, resource)
        receipt = attempts[-1].receipt
        if not isinstance(receipt, RawCustodyReceiptV3):
            raise FigmaError("Figma project inventory custody is unavailable")
        return self._inventory_by_capture_id(receipt.capture_id)

    def _inventory_by_capture_id(self, capture_id: str) -> tuple[FigmaPageV1, RawCustodyReceiptV3]:
        attempt = self.state.capture_attempt(self.installation, capture_id)
        receipt = attempt.receipt
        if not isinstance(receipt, RawCustodyReceiptV3):
            raise FigmaError("Figma project inventory custody is unavailable")
        context = _read_context(attempt.cursor_after)
        if context.read.kind != "project" or context.project_inventory_capture_id is not None:
            raise FigmaError("Figma project inventory context is malformed")
        raw = self.reader.read(receipt.object_receipt.object_key)
        return decode_page(self.authority, context.read, raw), receipt

    def _register_project_files(self, page: FigmaPageV1, *, now: datetime) -> None:
        for file_key in page.file_keys:
            resource = _project_file_resource(
                self.installation,
                project_id=page.read.resource_id,
                file_key=file_key,
            )
            existing = self.state.registered_resource(
                self.installation,
                resource_id=resource.resource_id,
                lane=resource.lane,
            )
            if existing is None:
                self.state.register_resource(resource, now=now)
            else:
                self.state.wake_resource(self.installation, existing, now=now)

    def _project_inventory_for_file(
        self, file_key: str
    ) -> tuple[FigmaPageV1, RawCustodyReceiptV3] | None:
        for project_id in self.authority.project_ids:
            inventory, receipt = self._latest_project_inventory(project_id)
            if file_key in inventory.file_keys:
                return inventory, receipt
        return None

    def _resource_identity(self, resource_id: str) -> tuple[Literal["file", "project"], str, bool]:
        if resource_id in self.authority.project_ids:
            return "project", resource_id, False
        if resource_id in self.authority.file_keys:
            return "file", resource_id, False
        return "file", resource_id, True

    def _assert_current(self) -> None:
        if self.load_authority() != self.authority:
            raise FigmaError("Figma activation generation changed during acquisition")


class FigmaActivationBindingProviderV1:
    def __init__(
        self,
        *,
        state: PostgresAcquisitionState,
        load_enabled: LoadFigmaAuthorityV1,
        load_lifecycle: LoadFigmaLifecycleV1,
        resolve_credential: ResolveFigmaCredentialV1,
        objects: RawObjectStore,
        reader: RawObjectReader,
        broker: RawBroker,
        owner_id: str,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        if not owner_id.strip():
            raise ValueError("Figma activation owner cannot be blank")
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
            raise FigmaError("Figma activation artifact is disabled")
        lifecycle = self._load_lifecycle(authority)
        if lifecycle is None:
            return ()
        snapshot = lifecycle.snapshot
        expected_scopes = tuple(
            sorted(
                [f"file:{value}" for value in authority.file_keys]
                + [f"project:{value}" for value in authority.project_ids]
            )
        )
        if (
            snapshot.connector_installation_id != authority.connector_installation_id
            or snapshot.installation_generation != authority.installation_generation
            or snapshot.secret_reference is None
            or snapshot.secret_reference.secret_id != authority.credential_reference
            or snapshot.authority_reference != f"organization:{authority.organization_id}"
            or snapshot.selected_scope_ids != expected_scopes
            or snapshot.state
            not in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}
        ):
            raise FigmaError(
                "Figma activation artifact does not match reviewed lifecycle authority"
            )
        key = (authority.connector_installation_id, authority.installation_generation)
        if key != self._generation_key:
            self._runner = self._build(authority)
            self._generation_key = key
        assert self._runner is not None
        return (SourceAcquisitionBindingV1(lifecycle, self._runner),)

    def _build(self, authority: FigmaAuthorityV1) -> GovernedNativeAcquisitionRunnerV1:
        observed_at = self._now()
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("Figma activation clock must be timezone-aware")
        installation = authority.acquisition_installation()
        if set(authority.file_keys) & set(authority.project_ids):
            raise FigmaError("Figma selected file and project identities overlap")
        self._state.register_installation(installation, now=observed_at)
        for kind, values in (("file", authority.file_keys), ("project", authority.project_ids)):
            for provider_id in values:
                resource = _root_resource(installation, kind=kind, resource_id=provider_id)
                if (
                    self._state.registered_resource(
                        installation,
                        resource_id=resource.resource_id,
                        lane=resource.lane,
                    )
                    is None
                ):
                    self._state.register_resource(resource, now=observed_at)
        worker = FigmaGovernedAcquisitionWorkerV1(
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
            resources = self._state.registered_resources(installation)
            if not resources:
                return False
            try:
                for resource in resources:
                    self._state.completed_cycle_attempts(installation, resource)
            except AcquisitionStateConflict as error:
                if str(error) == "resource has no complete cycle":
                    return False
                raise
            return True

        return GovernedNativeAcquisitionRunnerV1(worker, (initial_sync_complete,), now=self._now)


class PersistedFigmaRawNormalizerV1:
    def __init__(
        self,
        *,
        state: PostgresAcquisitionState,
        reader: RawObjectReader,
        load_authority: LoadFigmaAuthorityV1,
        producer_versions: ProducerVersionsV1,
    ) -> None:
        self._state = state
        self._reader = reader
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
            raise FigmaError("Figma normalization authority is unavailable")
        if not isinstance(message, RawCaptureMessageV3):
            raise FigmaError("Figma normalization requires raw capture v3")
        if message.ingress_kind == "figma_webhook":
            return self._webhook(authority, message, raw_page, delivery)
        installation = authority.acquisition_installation()
        attempt = self._state.capture_attempt(installation, message.capture_id)
        context = _read_context(attempt.cursor_after)
        inventory: FigmaPageV1 | None = None
        inventory_receipt: RawCustodyReceiptV3 | None = None
        if context.project_inventory_capture_id is not None:
            inventory_attempt = self._state.capture_attempt(
                installation, context.project_inventory_capture_id
            )
            stored_inventory_receipt = inventory_attempt.receipt
            if not isinstance(stored_inventory_receipt, RawCustodyReceiptV3):
                raise FigmaError("Figma normalization inventory custody is unavailable")
            inventory_receipt = stored_inventory_receipt
            inventory_context = _read_context(inventory_attempt.cursor_after)
            if inventory_context.read.kind != "project":
                raise FigmaError("Figma normalization inventory context is malformed")
            inventory = decode_page(
                authority,
                inventory_context.read,
                self._reader.read(inventory_receipt.object_receipt.object_key),
            )
        return FigmaRawNormalizerV1(
            authority,
            context.read,
            producer_versions=self._producer_versions,
            project_inventory=inventory,
            inventory_custody=inventory_receipt,
        )(message, raw_page, delivery)

    @staticmethod
    def _webhook(
        authority: FigmaAuthorityV1,
        message: RawCaptureMessageV3,
        raw_page: bytes,
        delivery: RawDeliveryV1,
    ) -> tuple[NormalizationOutputV1, ...]:
        if (
            message.tenant_id != authority.tenant_id
            or message.source_instance_id != authority.source_instance_id
            or message.connector_installation_id != authority.connector_installation_id
            or message.installation_generation != authority.installation_generation
            or message.resource_kind != "figma_webhook"
            or message.resource_id not in authority.webhook_ids
            or delivery.stream_name != message.stream_name
        ):
            raise FigmaError("Figma webhook normalization authority mismatch")
        control = replay_figma_webhook_v1(
            authority, raw_page, expected_digest=message.object_content_digest
        )
        payload = json.dumps(
            control.model_dump(mode="json"), sort_keys=True, separators=(",", ":")
        ).encode()
        return (
            NormalizationOutputV1(
                stream_name="fyralis.v1.control.figma",
                kind=NormalizationOutputKindV1.CONTROL,
                message_key=hashlib.sha256(payload).hexdigest(),
                payload=payload,
            ),
        )


__all__ = [
    "FigmaActivationBindingProviderV1",
    "FigmaGovernedAcquisitionWorkerV1",
    "FigmaRuntimeCursorV1",
    "PersistedFigmaRawNormalizerV1",
]
