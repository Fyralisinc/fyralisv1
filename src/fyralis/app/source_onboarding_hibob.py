"""HiBob machine-credential onboarding through the native people contract."""

from __future__ import annotations

import tempfile
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from pydantic import SecretStr

from fyralis.app.source_connection_lifecycle import SourceSecretReferenceV1
from fyralis.app.source_onboarding_hr_canary import (
    HRPreviewCanaryReceiptV1,
    capture_hr_preview_v1,
    sampled_hr_configuration_v1,
    verify_hr_preview_v1,
)
from fyralis.app.source_onboarding_machine import (
    MachineCredentialFieldV1,
    MachineCredentialProviderResultV1,
    MachineCredentialScopeV1,
)
from fyralis.connectors import (
    HiBobInstallationV1,
    HiBobReadOnlyClientV1,
    HiBobSelectedFieldV1,
    RawBroker,
    RawObjectReader,
    RawObjectStore,
    discover_hibob_employee_ids,
    discover_hibob_fields,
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
        objects: RawObjectStore | None = None,
        reader: RawObjectReader | None = None,
        broker: RawBroker | None = None,
        canary_directory: Path | None = None,
        load_canary: Callable[[], HRPreviewCanaryReceiptV1] | None = None,
        persist_canary: Callable[[HRPreviewCanaryReceiptV1], None] | None = None,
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
        self._run_id = run_id
        self._operator_id = operator_id
        self._now = now
        self._installation: HiBobInstallationV1 | None = None
        self._available_fields: tuple[HiBobSelectedFieldV1, ...] = ()
        self._canary: HRPreviewCanaryReceiptV1 | None = None
        self._canary_directory = canary_directory
        self._load_canary = load_canary
        self._persist_canary = persist_canary
        self._canary_error: str | None = None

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
        expected = self._bootstrap(values)
        if (
            installation.enabled
            or installation.tenant_id != expected.tenant_id
            or installation.source_instance_id != expected.source_instance_id
            or installation.connector_installation_id != expected.connector_installation_id
            or installation.installation_generation != expected.installation_generation
            or installation.company_id != expected.company_id
            or installation.service_user_id != expected.service_user_id
            or installation.credential_reference != expected.credential_reference
            or installation.required_compartments != expected.required_compartments
        ):
            raise ValueError("HiBob reviewed disabled installation is unavailable")
        self._installation = installation
        self._available_fields = installation.selected_fields
        if self._selected(authority_reference, scope_ids) != installation:
            raise ValueError("HiBob reviewed disabled installation is unavailable")
        if canary_item_count is not None:
            try:
                if self._load_canary is None:
                    raise ValueError("HR sealed preview receipt is unavailable")
                self._canary = self._load_canary()
                self.validate_canary()
                if self._canary.item_count != canary_item_count:
                    raise ValueError("HR preview count differs from lifecycle")
            except Exception:
                self._canary = None
                self._canary_error = "Previous preview is invalid. Read and review a fresh HR body."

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
                        MachineCredentialScopeV1(
                            f"field:{item.id}",
                            "Employee identity; also select a substantive employee field"
                            if item.id == "root.id"
                            else f"Field {item.id}",
                        )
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
        if self._installation is None:
            # Explicit cold selection rediscovers current metadata/audience; construction
            # and recovery do not contact the provider or imply broader reviewed scope.
            self.verify(_reference, _values)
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
        configuration = self._selected(authority_reference, scope_ids)
        self._canary = None
        self._canary_error = None
        if self._canary_directory is None:
            self._canary_directory = Path(tempfile.mkdtemp(prefix="fyralis-hibob-preview-"))
        directory = self._canary_directory
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        if (
            not directory.is_absolute()
            or directory.is_symlink()
            or directory.stat().st_mode & 0o077
        ):
            raise ValueError("HR preview directory must be protected and private")
        sampled = sampled_hr_configuration_v1(configuration, item_limit)
        assert isinstance(sampled, HiBobInstallationV1)
        try:
            self._canary = capture_hr_preview_v1(
                configuration=configuration,
                client=HiBobReadOnlyClientV1(sampled, self._resolve_secret(_reference)),
                current_configuration=self._load_disabled
                if self._load_disabled is not None
                else lambda: configuration,
                root=directory / uuid4().hex,
                item_limit=item_limit,
                captured_at=self._now(),
            )
            if self._persist_canary is not None:
                self._persist_canary(self._canary)
        except Exception:
            self._canary_error = (
                "No verified HR body. Check fields, access and limits, then repeat the canary."
            )
            raise
        return self._canary.item_count

    def validate_canary(self) -> None:
        configuration = self._installation
        if self._canary_error is not None:
            raise ValueError(self._canary_error)
        if configuration is None or self._canary is None or self._canary_directory is None:
            raise ValueError("Run and review a fresh private HR body canary before activation")
        try:
            receipt = self._load_canary() if self._load_canary is not None else self._canary
            if receipt != self._canary:
                raise ValueError("HR preview receipt changed")
            verify_hr_preview_v1(
                configuration=configuration,
                receipt=receipt,
                directory=self._canary_directory,
                current_configuration=self._load_disabled
                if self._load_disabled is not None
                else lambda: configuration,
            )
        except Exception:
            self._canary_error = (
                "Sealed HR preview changed or is unavailable. Repeat and review the canary."
            )
            raise ValueError(self._canary_error) from None

    def preview_failure(self) -> str | None:
        return self._canary_error

    def preview_summary(self) -> str | None:
        if self._canary_error is not None:
            return self._canary_error
        if self._canary is None:
            return None
        return (
            f"Verified {self._canary.item_count} hibob record bodies privately. "
            "Company binding is administrator-attested. Ingestion starts after activation."
        )

    def activate(
        self,
        _reference: SourceSecretReferenceV1,
        authority_reference: str,
        scope_ids: tuple[str, ...],
    ) -> None:
        configuration = self._selected(authority_reference, scope_ids)
        self.validate_canary()
        self._write_enabled(configuration.model_copy(update={"enabled": True}))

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
        fields = tuple(item for item in self._available_fields if f"field:{item.id}" in scope_ids)
        if (
            not employees
            or not any(field.id != "root.id" for field in fields)
            or len(fields) > 16
            or "root.id" not in {field.id for field in fields}
        ):
            raise ValueError(
                "HiBob selection requires employees, root.id and a substantive field (at most 16)"
            )
        return installation.model_copy(
            update={"selected_employee_ids": employees, "selected_fields": fields}
        )


__all__ = ["HIBOB_ONBOARDING_FIELDS_V1", "HiBobMachineCredentialOperationsV1"]
