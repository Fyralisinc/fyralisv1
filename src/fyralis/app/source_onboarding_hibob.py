"""HiBob machine-credential onboarding through the native people contract."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import UTC, datetime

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
    discover_hibob_employee_ids,
    discover_hibob_fields,
)
from fyralis.connectors import (
    capture_next_hibob as capture_next,
)
from fyralis.connectors import (
    hibob_authority_digest as authority_digest,
)
from fyralis.foundation import SourceInstanceId, TenantId

ResolveSecret = Callable[[SourceSecretReferenceV1], SecretStr]
WriteInstallation = Callable[[HiBobInstallationV1], None]
LoadInstallation = Callable[[], HiBobInstallationV1]
_ALL_DISCOVERED_EMPLOYEES_SCOPE = "employees:all-discovered"

HIBOB_ONBOARDING_FIELDS_V1 = (
    MachineCredentialFieldV1("company_id", "HiBob company ID", "number"),
    MachineCredentialFieldV1("service_user_id", "Service user ID"),
    MachineCredentialFieldV1(
        "company_audience_confirmed",
        "I confirm this service user can view the intended active and inactive company audience",
        input_type="checkbox",
    ),
)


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
        operator_id: str,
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
        self._operator_id = operator_id
        self._now = now
        self._installation: HiBobInstallationV1 | None = None
        self._available_fields: tuple[HiBobSelectedFieldV1, ...] = ()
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
        if self._load_disabled is None:
            raise ValueError("HiBob reviewed disabled installation is unavailable")
        installation = self._load_disabled()
        self._installation = installation
        self._available_fields = installation.selected_fields
        if self._selected(authority_reference, scope_ids) != installation:
            raise ValueError("HiBob reviewed disabled installation is unavailable")
        self._canary_complete = canary_item_count is not None

    def verify(
        self, reference: SourceSecretReferenceV1, values: Mapping[str, str]
    ) -> MachineCredentialProviderResultV1:
        installation = self._bootstrap(values)
        client = HiBobReadOnlyClientV1(installation, self._resolve_secret(reference))
        fields = discover_hibob_fields(client.metadata())
        employee_ids = discover_hibob_employee_ids(client.people_inventory(installation))
        root_id = next(field for field in fields if field.id == "root.id")
        installation = installation.model_copy(
            update={
                "selected_employee_ids": employee_ids,
                "selected_fields": (root_id,),
            }
        )
        self._installation = installation
        self._available_fields = fields
        scopes = tuple(
            sorted(
                (
                    MachineCredentialScopeV1(
                        _ALL_DISCOVERED_EMPLOYEES_SCOPE,
                        (
                            "All "
                            f"{len(installation.selected_employee_ids)} discovered active and "
                            "inactive employees"
                        ),
                    ),
                    *(
                        MachineCredentialScopeV1(f"field:{item.id}", f"Field {item.id}")
                        for item in fields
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
        selected = self._selected(authority_reference, scope_ids)
        self._installation = selected
        self._available_fields = selected.selected_fields
        self._write_disabled(selected)

    def run_canary(
        self,
        _reference: SourceSecretReferenceV1,
        authority_reference: str,
        scope_ids: tuple[str, ...],
        item_limit: int,
    ) -> int:
        installation = self._selected(authority_reference, scope_ids)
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
        installation = self._selected(authority_reference, scope_ids)
        if not self._canary_complete:
            raise ValueError("HiBob activation requires its reviewed canary")
        self._write_enabled(installation.model_copy(update={"enabled": True}))

    def disconnect(
        self,
        _reference: SourceSecretReferenceV1,
        authority_reference: str,
        scope_ids: tuple[str, ...],
    ) -> None:
        self._selected(authority_reference, scope_ids)

    def _bootstrap(self, values: Mapping[str, str]) -> HiBobInstallationV1:
        if values["company_audience_confirmed"] != "yes":
            raise ValueError("HiBob company audience authority must be confirmed")
        return HiBobInstallationV1(
            tenant_id=TenantId(self._tenant_id),
            source_instance_id=SourceInstanceId(self._source_instance_id),
            connector_installation_id=self._connector_installation_id,
            installation_generation=self._generation,
            company_id=int(values["company_id"]),
            company_binding_attestation=f"attestation:source-onboarding/{self._operator_id}",
            service_user_id=values["service_user_id"],
            credential_reference=self._native_credential_reference,
            selected_employee_ids=("1",),
            selected_fields=(HiBobSelectedFieldV1(id="root.id", category_id="root", type="text"),),
            required_compartments=self._required_compartments,
        )

    def _selected(
        self, authority_reference: str, scope_ids: tuple[str, ...]
    ) -> HiBobInstallationV1:
        installation = self._installation
        if installation is None:
            raise ValueError("HiBob verified installation is unavailable")
        expected_authority = (
            f"company:{installation.company_id}:service-user:{installation.service_user_id}"
        )
        available_scope_ids = {
            _ALL_DISCOVERED_EMPLOYEES_SCOPE,
            *(f"field:{item.id}" for item in self._available_fields),
        }
        if (
            authority_reference != expected_authority
            or not scope_ids
            or not set(scope_ids) <= available_scope_ids
        ):
            raise ValueError("HiBob authority or scope changed after verification")
        employees = (
            installation.selected_employee_ids
            if _ALL_DISCOVERED_EMPLOYEES_SCOPE in scope_ids
            else ()
        )
        fields = tuple(
            item for item in self._available_fields if f"field:{item.id}" in scope_ids
        )
        if (
            not employees
            or not fields
            or len(fields) > 16
            or "root.id" not in {field.id for field in fields}
        ):
            raise ValueError("HiBob selection requires employees, root.id and at most 16 fields")
        return installation.model_copy(
            update={"selected_employee_ids": employees, "selected_fields": fields}
        )


__all__ = ["HIBOB_ONBOARDING_FIELDS_V1", "HiBobMachineCredentialOperationsV1"]


class _CanaryCheckpointStore:
    def __init__(self) -> None:
        self.current: HiBobCheckpointV1 | None = None

    def advance(self, previous: HiBobCheckpointV1, successor: HiBobCheckpointV1) -> None:
        if self.current is not None and self.current != previous:
            raise ValueError("HiBob canary checkpoint changed concurrently")
        self.current = successor
