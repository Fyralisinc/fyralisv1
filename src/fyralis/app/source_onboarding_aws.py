"""AWS onboarding with an explicit disabled-canary to active-generation handoff."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from typing import Literal, cast

from fyralis.app.source_connection_lifecycle import SourceSecretReferenceV1
from fyralis.app.source_onboarding_machine import (
    MachineCredentialFieldV1,
    MachineCredentialProviderResultV1,
    MachineCredentialScopeV1,
)
from fyralis.connectors import (
    AwsBootstrapCredentialsV1,
    AwsCheckpointV1,
    AwsInstallationV1,
    AwsReadOnlyClientV1,
    AwsSdkPort,
    AwsStepV1,
    RawBroker,
    RawObjectReader,
    RawObjectStore,
    activate_after_canary,
)
from fyralis.connectors import (
    aws_authority_digest as authority_digest,
)
from fyralis.connectors import (
    capture_next_aws as capture_next,
)
from fyralis.foundation import SourceInstanceId, TenantId

ResolveBootstrap = Callable[[SourceSecretReferenceV1], AwsBootstrapCredentialsV1]
WriteInstallation = Callable[[AwsInstallationV1], None]
LoadInstallation = Callable[[], AwsInstallationV1]
LoadStep = Callable[[], AwsStepV1]
PersistStep = Callable[[AwsStepV1], None]

AWS_ONBOARDING_FIELDS_V1 = (
    MachineCredentialFieldV1("role_arn", "Read-only IAM role ARN"),
)

_SUPPORTED_RESOURCE_TYPES = ("ec2:instance", "lambda:function", "rds:db")
_DISCOVERY_REGION = "us-east-1"


class _CanaryCheckpointStore:
    def __init__(self) -> None:
        self.current: AwsCheckpointV1 | None = None

    def advance(self, previous: AwsCheckpointV1, successor: AwsCheckpointV1) -> None:
        if self.current is not None and self.current != previous:
            raise ValueError("AWS canary checkpoint changed concurrently")
        self.current = successor


class AwsMachineCredentialOperationsV1:
    """STS-bound authority whose reviewed lifecycle targets the successor generation."""

    def __init__(
        self,
        *,
        tenant_id: str,
        source_instance_id: str,
        connector_installation_id: str,
        canary_generation: int,
        lifecycle_generation: int,
        native_credential_reference: str,
        required_compartments: frozenset[str],
        resolve_bootstrap: ResolveBootstrap,
        sdk: AwsSdkPort,
        write_disabled: WriteInstallation,
        write_enabled: WriteInstallation,
        load_disabled: LoadInstallation | None = None,
        load_canary_step: LoadStep | None = None,
        persist_canary_step: PersistStep | None = None,
        objects: RawObjectStore,
        reader: RawObjectReader,
        broker: RawBroker,
        run_id: str,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        if canary_generation + 1 != lifecycle_generation:
            raise ValueError("AWS lifecycle must target the generation after its disabled canary")
        self._tenant_id = tenant_id
        self._source_instance_id = source_instance_id
        self._connector_installation_id = connector_installation_id
        self._canary_generation = canary_generation
        self._lifecycle_generation = lifecycle_generation
        self._native_credential_reference = native_credential_reference
        self._required_compartments = required_compartments
        self._resolve_bootstrap = resolve_bootstrap
        self._sdk = sdk
        self._write_disabled = write_disabled
        self._write_enabled = write_enabled
        self._load_disabled = load_disabled
        self._load_canary_step = load_canary_step
        self._persist_canary_step = persist_canary_step
        self._objects = objects
        self._reader = reader
        self._broker = broker
        self._run_id = run_id
        self._now = now
        self._reference: SourceSecretReferenceV1 | None = None
        self._authority: AwsInstallationV1 | None = None
        self._client: AwsReadOnlyClientV1 | None = None
        self._step: AwsStepV1 | None = None

    def recover(
        self,
        _reference: SourceSecretReferenceV1,
        values: Mapping[str, str],
        authority_reference: str,
        scope_ids: tuple[str, ...],
        canary_item_count: int | None,
    ) -> None:
        if not scope_ids:
            return
        regions = tuple(item[7:] for item in scope_ids if item.startswith("region:"))
        resource_types = tuple(item[5:] for item in scope_ids if item.startswith("type:"))
        authority = self._authority_from(values, regions, resource_types)
        if (
            authority_reference != self._authority_reference(authority)
            or self._load_disabled is None
            or self._load_disabled() != authority
        ):
            raise ValueError("AWS reviewed disabled installation is unavailable")
        self._reference = _reference
        self._authority = authority
        if canary_item_count is not None:
            if self._load_canary_step is None:
                raise ValueError("AWS reviewed canary step is unavailable")
            self._step = self._load_canary_step()
            if len(self._step.control.resources) < canary_item_count:
                raise ValueError("AWS recovered canary differs from lifecycle")

    def verify(
        self, reference: SourceSecretReferenceV1, values: Mapping[str, str]
    ) -> MachineCredentialProviderResultV1:
        provisional = self._authority_from(
            values, (_DISCOVERY_REGION,), (_SUPPORTED_RESOURCE_TYPES[0],)
        )
        client = self._assume(provisional, reference)
        regions = client.enabled_regions()
        self._reference = reference
        self._authority = provisional
        self._client = None
        scopes = tuple(
            sorted(
                (
                    *(
                        MachineCredentialScopeV1(f"region:{item}", f"Region {item}")
                        for item in regions
                    ),
                    *(
                        MachineCredentialScopeV1(f"type:{item}", f"Resource type {item}")
                        for item in _SUPPORTED_RESOURCE_TYPES
                    ),
                ),
                key=lambda item: item.scope_id,
            )
        )
        return MachineCredentialProviderResultV1(
            authority_reference=(
                f"account:{provisional.account_id}:role:{provisional.role_arn}"
            ),
            scopes=scopes,
        )

    def bind_scope(
        self,
        reference: SourceSecretReferenceV1,
        authority_reference: str,
        scope_ids: tuple[str, ...],
        values: Mapping[str, str],
    ) -> None:
        regions = tuple(item[7:] for item in scope_ids if item.startswith("region:"))
        resource_types = tuple(item[5:] for item in scope_ids if item.startswith("type:"))
        authority = self._authority_from(values, regions, resource_types)
        if authority_reference != self._authority_reference(authority):
            raise ValueError("AWS account or role changed after STS verification")
        self._client = self._assume(authority, reference)
        self._authority = authority
        self._write_disabled(authority)

    def run_canary(
        self,
        _reference: SourceSecretReferenceV1,
        authority_reference: str,
        scope_ids: tuple[str, ...],
        item_limit: int,
    ) -> int:
        authority, client = self._require_selected(authority_reference, scope_ids)
        checkpoint = AwsCheckpointV1(
            authority_digest=authority_digest(authority),
            run_id=self._run_id,
            captured_at=self._now(),
        )
        self._step = capture_next(
            authority,
            checkpoint,
            client=client,
            objects=self._objects,
            reader=self._reader,
            broker=self._broker,
            checkpoints=_CanaryCheckpointStore(),
            current_authority=lambda: authority,
            canary=True,
        )
        if self._persist_canary_step is None:
            raise ValueError("AWS canary step persistence is required")
        self._persist_canary_step(self._step)
        return min(len(self._step.control.resources), item_limit)

    def activate(
        self,
        _reference: SourceSecretReferenceV1,
        authority_reference: str,
        scope_ids: tuple[str, ...],
    ) -> None:
        authority = self._require_authority(authority_reference, scope_ids)
        if self._step is None:
            raise ValueError("AWS activation requires its reviewed canary")
        enabled = activate_after_canary(authority, self._step)
        if enabled.installation_generation != self._lifecycle_generation:
            raise ValueError("AWS native activation did not produce the reviewed target generation")
        self._write_enabled(enabled)

    def disconnect(
        self,
        _reference: SourceSecretReferenceV1,
        authority_reference: str,
        scope_ids: tuple[str, ...],
    ) -> None:
        """Validate the reviewed role before the shared lifecycle permanently fences it."""

        self._require_authority(authority_reference, scope_ids)

    def _authority_from(
        self, values: Mapping[str, str], regions: tuple[str, ...], resource_types: tuple[str, ...]
    ) -> AwsInstallationV1:
        role_arn = values["role_arn"]
        arn_parts = role_arn.split(":", 5)
        if (
            len(arn_parts) != 6
            or arn_parts[:2] != ["arn", "aws"]
            or arn_parts[2] != "iam"
            or not arn_parts[4].isdigit()
            or len(arn_parts[4]) != 12
            or not arn_parts[5].startswith("role/")
        ):
            raise ValueError("AWS read-only role ARN is invalid")
        return AwsInstallationV1(
            tenant_id=TenantId(self._tenant_id),
            source_instance_id=SourceInstanceId(self._source_instance_id),
            connector_installation_id=self._connector_installation_id,
            installation_generation=self._canary_generation,
            account_id=arn_parts[4],
            role_arn=role_arn,
            credential_reference=self._native_credential_reference,
            selected_regions=regions,
            selected_resource_types=cast(
                tuple[Literal["ec2:instance", "rds:db", "lambda:function"], ...],
                resource_types,
            ),
            required_compartments=self._required_compartments,
        )

    def _assume(
        self, authority: AwsInstallationV1, reference: SourceSecretReferenceV1
    ) -> AwsReadOnlyClientV1:
        return AwsReadOnlyClientV1.assume_role(
            authority,
            lambda _native_reference: self._resolve_bootstrap(reference),
            sdk=self._sdk,
            canary=True,
        )

    def _require_selected(
        self, authority_reference: str, scope_ids: tuple[str, ...]
    ) -> tuple[AwsInstallationV1, AwsReadOnlyClientV1]:
        authority, client = self._authority, self._client
        if client is None and authority is not None and self._reference is not None:
            client = self._assume(authority, self._reference)
            self._client = client
        if (
            authority is None
            or client is None
            or authority_reference != self._authority_reference(authority)
        ):
            raise ValueError("AWS selected authority is unavailable")
        expected = tuple(
            sorted(
                [f"region:{item}" for item in authority.selected_regions]
                + [f"type:{item}" for item in authority.selected_resource_types]
            )
        )
        if scope_ids != expected:
            raise ValueError("AWS selected scope changed after STS verification")
        return authority, client

    def _require_authority(
        self, authority_reference: str, scope_ids: tuple[str, ...]
    ) -> AwsInstallationV1:
        authority = self._authority
        if authority is None or authority_reference != self._authority_reference(authority):
            raise ValueError("AWS selected authority is unavailable")
        expected = tuple(
            sorted(
                [f"region:{item}" for item in authority.selected_regions]
                + [f"type:{item}" for item in authority.selected_resource_types]
            )
        )
        if scope_ids != expected:
            raise ValueError("AWS selected scope changed after STS verification")
        return authority

    @staticmethod
    def _authority_reference(authority: AwsInstallationV1) -> str:
        return f"account:{authority.account_id}:role:{authority.role_arn}"


__all__ = ["AWS_ONBOARDING_FIELDS_V1", "AwsMachineCredentialOperationsV1"]
