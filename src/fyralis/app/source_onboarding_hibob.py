"""HiBob machine-credential onboarding through the native people contract."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from typing import Literal, cast

from pydantic import SecretStr

from fyralis.app.source_connection_lifecycle import SourceSecretReferenceV1
from fyralis.app.source_onboarding_machine import (
    MachineCredentialFieldV1,
    MachineCredentialProviderResultV1,
    MachineCredentialScopeV1,
)
from fyralis.connectors import (
    HiBobCheckpointV1,
    HiBobInstallationV1,
    HiBobReadOnlyClientV1,
    HiBobSelectedFieldV1,
    RawBroker,
    RawObjectReader,
    RawObjectStore,
    normalize_people,
)
from fyralis.connectors import (
    capture_next_hibob as capture_next,
)
from fyralis.connectors import (
    hibob_authority_digest as authority_digest,
)
from fyralis.connectors import (
    verify_hibob_metadata as verify_metadata,
)
from fyralis.foundation import SourceInstanceId, TenantId

ResolveSecret = Callable[[SourceSecretReferenceV1], SecretStr]
WriteInstallation = Callable[[HiBobInstallationV1], None]
LoadInstallation = Callable[[], HiBobInstallationV1]

HIBOB_ONBOARDING_FIELDS_V1 = (
    MachineCredentialFieldV1("company_id", "HiBob company ID", "number"),
    MachineCredentialFieldV1(
        "company_binding_attestation",
        "Administrator company attestation",
        placeholder="attestation:change-ticket/HIBOB-1",
    ),
    MachineCredentialFieldV1("service_user_id", "Service user ID"),
    MachineCredentialFieldV1("employee_ids", "Employee IDs (comma-separated)"),
    MachineCredentialFieldV1(
        "selected_fields",
        "Fields (field|category|type, comma-separated)",
        placeholder="root.id|root|text,root.displayName|root|text",
    ),
)


def _ids(value: str) -> tuple[str, ...]:
    return tuple(sorted({item.strip() for item in value.split(",") if item.strip()}))


def _fields(value: str) -> tuple[HiBobSelectedFieldV1, ...]:
    result: list[HiBobSelectedFieldV1] = []
    for item in value.split(","):
        parts = tuple(part.strip() for part in item.split("|"))
        if len(parts) != 3:
            raise ValueError("HiBob field selection must use field|category|type")
        field_type = cast(Literal["text", "text-area", "list", "date", "number"], parts[2])
        result.append(HiBobSelectedFieldV1(id=parts[0], category_id=parts[1], type=field_type))
    return tuple(sorted(result, key=lambda field: field.id))


class HiBobMachineCredentialOperationsV1:
    """Admin-attested company binding plus exact metadata and employee proof."""

    def __init__(
        self,
        *,
        tenant_id: str,
        source_instance_id: str,
        connector_installation_id: str,
        installation_generation: int,
        native_credential_reference: str,
        required_compartments: frozenset[str],
        resolve_secret: ResolveSecret,
        write_disabled: WriteInstallation,
        write_enabled: WriteInstallation,
        load_disabled: LoadInstallation | None = None,
        objects: RawObjectStore,
        reader: RawObjectReader,
        broker: RawBroker,
        run_id: str,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._tenant_id = tenant_id
        self._source_instance_id = source_instance_id
        self._connector_installation_id = connector_installation_id
        self._generation = installation_generation
        self._native_credential_reference = native_credential_reference
        self._required_compartments = required_compartments
        self._resolve_secret = resolve_secret
        self._write_disabled = write_disabled
        self._write_enabled = write_enabled
        self._load_disabled = load_disabled
        self._objects = objects
        self._reader = reader
        self._broker = broker
        self._run_id = run_id
        self._now = now
        self._installation: HiBobInstallationV1 | None = None
        self._verified_count: int | None = None
        self._canary_complete = False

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
        installation = self._installation_from(values)
        self._installation = installation
        self._require_installation(authority_reference, scope_ids)
        if self._load_disabled is None or self._load_disabled() != installation:
            raise ValueError("HiBob reviewed disabled installation is unavailable")
        self._canary_complete = canary_item_count is not None

    def verify(
        self, reference: SourceSecretReferenceV1, values: Mapping[str, str]
    ) -> MachineCredentialProviderResultV1:
        installation = self._installation_from(values)
        client = HiBobReadOnlyClientV1(installation, self._resolve_secret(reference))
        verify_metadata(installation, client.metadata())
        people = normalize_people(
            installation,
            client.people(installation, installation.selected_employee_ids),
            installation.selected_employee_ids,
        )
        self._installation = installation
        self._verified_count = len(people)
        scopes = tuple(
            sorted(
                (
                    *(
                        MachineCredentialScopeV1(f"employee:{item}", f"Employee {item}")
                        for item in installation.selected_employee_ids
                    ),
                    *(
                        MachineCredentialScopeV1(f"field:{item.id}", f"Field {item.id}")
                        for item in installation.selected_fields
                    ),
                ),
                key=lambda item: item.scope_id,
            )
        )
        return MachineCredentialProviderResultV1(
            authority_reference=f"company:{installation.company_id}:service-user:{installation.service_user_id}",
            scopes=scopes,
        )

    def bind_scope(
        self,
        _reference: SourceSecretReferenceV1,
        authority_reference: str,
        scope_ids: tuple[str, ...],
        _values: Mapping[str, str],
    ) -> None:
        self._write_disabled(self._require_installation(authority_reference, scope_ids))

    def run_canary(
        self,
        _reference: SourceSecretReferenceV1,
        authority_reference: str,
        scope_ids: tuple[str, ...],
        item_limit: int,
    ) -> int:
        installation = self._require_installation(authority_reference, scope_ids)
        client = HiBobReadOnlyClientV1(installation, self._resolve_secret(_reference))
        checkpoint = HiBobCheckpointV1(
            authority_digest=authority_digest(installation),
            run_id=self._run_id,
            captured_at=self._now(),
        )
        store = _CanaryCheckpointStore()
        metadata = capture_next(
            installation,
            checkpoint,
            client=client,
            objects=self._objects,
            reader=self._reader,
            broker=self._broker,
            checkpoints=store,
            current_authority=lambda: installation,
            canary=True,
        )
        people = capture_next(
            installation,
            metadata.checkpoint,
            client=client,
            objects=self._objects,
            reader=self._reader,
            broker=self._broker,
            checkpoints=store,
            current_authority=lambda: installation,
            canary=True,
        )
        self._canary_complete = True
        return min(len(people.control.people), item_limit)

    def activate(
        self,
        _reference: SourceSecretReferenceV1,
        authority_reference: str,
        scope_ids: tuple[str, ...],
    ) -> None:
        installation = self._require_installation(authority_reference, scope_ids)
        if not self._canary_complete:
            raise ValueError("HiBob activation requires its reviewed canary")
        self._write_enabled(installation.model_copy(update={"enabled": True}))

    def _installation_from(self, values: Mapping[str, str]) -> HiBobInstallationV1:
        return HiBobInstallationV1(
            tenant_id=TenantId(self._tenant_id),
            source_instance_id=SourceInstanceId(self._source_instance_id),
            connector_installation_id=self._connector_installation_id,
            installation_generation=self._generation,
            company_id=int(values["company_id"]),
            company_binding_attestation=values["company_binding_attestation"],
            service_user_id=values["service_user_id"],
            credential_reference=self._native_credential_reference,
            selected_employee_ids=_ids(values["employee_ids"]),
            selected_fields=_fields(values["selected_fields"]),
            required_compartments=self._required_compartments,
        )

    def _require_installation(
        self, authority_reference: str, scope_ids: tuple[str, ...]
    ) -> HiBobInstallationV1:
        installation = self._installation
        if installation is None:
            raise ValueError("HiBob verified installation is unavailable")
        expected_authority = (
            f"company:{installation.company_id}:service-user:{installation.service_user_id}"
        )
        expected_scopes = tuple(
            sorted(
                [f"employee:{item}" for item in installation.selected_employee_ids]
                + [f"field:{item.id}" for item in installation.selected_fields]
            )
        )
        if authority_reference != expected_authority or scope_ids != expected_scopes:
            raise ValueError("HiBob authority or scope changed after verification")
        return installation


__all__ = ["HIBOB_ONBOARDING_FIELDS_V1", "HiBobMachineCredentialOperationsV1"]


class _CanaryCheckpointStore:
    def __init__(self) -> None:
        self.current: HiBobCheckpointV1 | None = None

    def advance(self, previous: HiBobCheckpointV1, successor: HiBobCheckpointV1) -> None:
        if self.current is not None and self.current != previous:
            raise ValueError("HiBob canary checkpoint changed concurrently")
        self.current = successor
