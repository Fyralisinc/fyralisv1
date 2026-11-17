"""Ashby machine-credential onboarding through the native jobs contract."""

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
    AshbyAuthorityV1,
    AshbyClientV1,
    AshbyPositionV1,
    RawBroker,
    RawObjectStore,
)
from fyralis.foundation import SourceInstanceId, TenantId

ResolveSecret = Callable[[SourceSecretReferenceV1], SecretStr]
WriteAuthority = Callable[[AshbyAuthorityV1], None]
LoadAuthority = Callable[[], AshbyAuthorityV1]
LoadCanary = Callable[[], HRPreviewCanaryReceiptV1]
PersistCanary = Callable[[HRPreviewCanaryReceiptV1], None]

ASHBY_ONBOARDING_FIELDS_V1 = (
    MachineCredentialFieldV1("organization_id", "Ashby organization ID"),
    MachineCredentialFieldV1(
        "organization_authority_confirmed",
        "I confirm this API key belongs to the intended Ashby organization",
        input_type="checkbox",
    ),
)


class AshbyMachineCredentialOperationsV1:
    """Admin-attested organization plus credential-backed jobs:read scope."""

    def __init__(
        self,
        *,
        tenant_id: str,
        source_instance_id: str,
        connector_installation_id: str,
        installation_generation: int,
        required_compartments: frozenset[str],
        resolve_secret: ResolveSecret,
        write_disabled: WriteAuthority,
        write_enabled: WriteAuthority,
        load_disabled: LoadAuthority | None = None,
        load_canary: LoadCanary | None = None,
        persist_canary: PersistCanary | None = None,
        objects: RawObjectStore | None = None,
        broker: RawBroker | None = None,
        canary_directory: Path | None = None,
        operator_id: str,
        cycle_id: str,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._tenant_id = tenant_id
        self._source_instance_id = source_instance_id
        self._connector_installation_id = connector_installation_id
        self._generation = installation_generation
        self._required_compartments = required_compartments
        self._resolve_secret = resolve_secret
        self._write_disabled = write_disabled
        self._write_enabled = write_enabled
        self._load_disabled = load_disabled
        self._load_canary = load_canary
        self._persist_canary = persist_canary
        self._operator_id = operator_id
        self._cycle_id = cycle_id
        self._now = now
        self._authority: AshbyAuthorityV1 | None = None
        self._canary: HRPreviewCanaryReceiptV1 | None = None
        self._canary_directory = canary_directory
        self._canary_error: str | None = None

    def recover(
        self,
        reference: SourceSecretReferenceV1,
        values: Mapping[str, str],
        authority_reference: str,
        scope_ids: tuple[str, ...],
        canary_item_count: int | None,
    ) -> None:
        if not scope_ids:
            return
        authority = self._authority_from(reference, values, reviewed_recovery=True)
        if (
            self._load_disabled is None
            or self._load_disabled() != authority
            or authority_reference != f"organization:{authority.organization_id}"
        ):
            raise ValueError("Ashby reviewed disabled authority is unavailable")
        self._authority = authority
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
        authority = self._authority_from(reference, values)
        client = AshbyClientV1(
            authority.model_copy(update={"enabled": True}),
            lambda _reference: self._resolve_secret(reference),
        )
        client.jobs_page(AshbyPositionV1(cycle_id=self._cycle_id))
        self._authority = authority
        return MachineCredentialProviderResultV1(
            authority_reference=f"organization:{authority.organization_id}",
            scopes=(MachineCredentialScopeV1("jobs:read", "Jobs"),),
        )

    def bind_scope(
        self,
        _reference: SourceSecretReferenceV1,
        authority_reference: str,
        scope_ids: tuple[str, ...],
        _values: Mapping[str, str],
    ) -> None:
        if self._authority is None:
            # Fixed jobs scope was restored and subset-checked by the common bridge.
            # Rebuild metadata here; the explicit canary owns the next provider read.
            self._authority = self._authority_from(_reference, _values)
        self._write_disabled(self._require_authority(authority_reference, scope_ids))

    def run_canary(
        self,
        _reference: SourceSecretReferenceV1,
        authority_reference: str,
        scope_ids: tuple[str, ...],
        item_limit: int,
    ) -> int:
        configuration = self._require_authority(authority_reference, scope_ids)
        self._canary = None
        self._canary_error = None
        if self._canary_directory is None:
            self._canary_directory = Path(tempfile.mkdtemp(prefix="fyralis-ashby-preview-"))
        directory = self._canary_directory
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        if (
            not directory.is_absolute()
            or directory.is_symlink()
            or directory.stat().st_mode & 0o077
        ):
            raise ValueError("HR preview directory must be protected and private")
        sampled = sampled_hr_configuration_v1(configuration, item_limit)
        assert isinstance(sampled, AshbyAuthorityV1)
        try:
            self._canary = capture_hr_preview_v1(
                configuration=configuration,
                client=AshbyClientV1(
                    sampled.model_copy(update={"enabled": True}),
                    lambda _: self._resolve_secret(_reference),
                ),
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
        configuration = self._authority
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
            f"Verified {self._canary.item_count} ashby record bodies privately. "
            "Company binding is administrator-attested. Ingestion starts after activation."
        )

    def activate(
        self,
        _reference: SourceSecretReferenceV1,
        authority_reference: str,
        scope_ids: tuple[str, ...],
    ) -> None:
        configuration = self._require_authority(authority_reference, scope_ids)
        self.validate_canary()
        self._write_enabled(configuration.model_copy(update={"enabled": True}))

    def disconnect(
        self,
        _reference: SourceSecretReferenceV1,
        authority_reference: str,
        scope_ids: tuple[str, ...],
    ) -> None:
        self._require_authority(authority_reference, scope_ids)

    def _authority_from(
        self,
        reference: SourceSecretReferenceV1,
        values: Mapping[str, str],
        *,
        reviewed_recovery: bool = False,
    ) -> AshbyAuthorityV1:
        attestation = f"attestation:source-onboarding/{self._operator_id}"
        if values.get("organization_authority_confirmed") != "yes":
            # Historical reviewed recovery is evidence, never authority for a fresh verify.
            if reviewed_recovery and values.get("organization_attestation_reference"):
                attestation = values["organization_attestation_reference"]
            else:
                raise ValueError("Confirm the API key belongs to the intended Ashby organization")
        return AshbyAuthorityV1(
            tenant_id=TenantId(self._tenant_id),
            source_instance_id=SourceInstanceId(self._source_instance_id),
            connector_installation_id=self._connector_installation_id,
            installation_generation=self._generation,
            organization_id=values["organization_id"],
            organization_attestation_reference=attestation,
            credential_reference=reference.secret_id,
            required_compartments=self._required_compartments,
        )

    def _require_authority(
        self, authority_reference: str, scope_ids: tuple[str, ...]
    ) -> AshbyAuthorityV1:
        authority = self._authority
        if (
            authority is None
            or authority_reference != f"organization:{authority.organization_id}"
            or scope_ids != ("jobs:read",)
        ):
            raise ValueError("Ashby authority or scope changed after verification")
        return authority


__all__ = ["ASHBY_ONBOARDING_FIELDS_V1", "AshbyMachineCredentialOperationsV1"]
