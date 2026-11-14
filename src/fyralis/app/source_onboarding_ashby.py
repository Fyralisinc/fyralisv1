"""Ashby machine-credential onboarding through the native jobs contract."""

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
    AshbyAcquiredPageV1,
    AshbyAuthorityV1,
    AshbyCanaryReceiptV1,
    AshbyClientV1,
    AshbyPositionV1,
    RawBroker,
    RawObjectStore,
    activate_ashby_v1,
    custody_ashby_canary_v1,
)
from fyralis.foundation import SourceInstanceId, TenantId

ResolveSecret = Callable[[SourceSecretReferenceV1], SecretStr]
WriteAuthority = Callable[[AshbyAuthorityV1], None]
LoadAuthority = Callable[[], AshbyAuthorityV1]
LoadCanary = Callable[[], AshbyCanaryReceiptV1]
PersistCanary = Callable[[AshbyCanaryReceiptV1], None]

ASHBY_ONBOARDING_FIELDS_V1 = (
    MachineCredentialFieldV1("organization_id", "Ashby organization ID"),
    MachineCredentialFieldV1(
        "organization_attestation_reference",
        "Administrator organization attestation reference",
        placeholder="attestation:change-ticket/ASHBY-1",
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
        objects: RawObjectStore,
        broker: RawBroker,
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
        self._objects = objects
        self._broker = broker
        self._operator_id = operator_id
        self._cycle_id = cycle_id
        self._now = now
        self._authority: AshbyAuthorityV1 | None = None
        self._page: AshbyAcquiredPageV1 | None = None
        self._canary: AshbyCanaryReceiptV1 | None = None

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
        authority = self._authority_from(reference, values)
        if (
            self._load_disabled is None
            or self._load_disabled() != authority
            or authority_reference != f"organization:{authority.organization_id}"
        ):
            raise ValueError("Ashby reviewed disabled authority is unavailable")
        self._authority = authority
        if canary_item_count is None:
            client = AshbyClientV1(
                authority.model_copy(update={"enabled": True}),
                lambda _reference: self._resolve_secret(reference),
            )
            self._page = client.jobs_page(AshbyPositionV1(cycle_id=self._cycle_id))
        else:
            if self._load_canary is None:
                raise ValueError("Ashby reviewed canary receipt is unavailable")
            self._canary = self._load_canary()
            if self._canary.job_count < canary_item_count:
                raise ValueError("Ashby recovered canary differs from lifecycle")

    def verify(
        self, reference: SourceSecretReferenceV1, values: Mapping[str, str]
    ) -> MachineCredentialProviderResultV1:
        authority = self._authority_from(reference, values)
        client = AshbyClientV1(
            authority.model_copy(update={"enabled": True}),
            lambda _reference: self._resolve_secret(reference),
        )
        self._page = client.jobs_page(AshbyPositionV1(cycle_id=self._cycle_id))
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
        self._write_disabled(self._require_authority(authority_reference, scope_ids))

    def run_canary(
        self,
        _reference: SourceSecretReferenceV1,
        authority_reference: str,
        scope_ids: tuple[str, ...],
        item_limit: int,
    ) -> int:
        authority = self._require_authority(authority_reference, scope_ids)
        if self._page is None:
            raise ValueError("Ashby verified first page is unavailable")
        self._canary = custody_ashby_canary_v1(
            authority,
            self._page,
            captured_at=self._now(),
            objects=self._objects,
            broker=self._broker,
        )
        if self._persist_canary is None:
            raise ValueError("Ashby canary receipt persistence is required")
        self._persist_canary(self._canary)
        return min(int(self._canary.job_count), item_limit)

    def activate(
        self,
        _reference: SourceSecretReferenceV1,
        authority_reference: str,
        scope_ids: tuple[str, ...],
    ) -> None:
        authority = self._require_authority(authority_reference, scope_ids)
        if self._canary is None:
            raise ValueError("Ashby activation requires its reviewed canary")
        self._write_enabled(
            activate_ashby_v1(authority, self._canary, operator_id=self._operator_id)
        )

    def disconnect(
        self,
        _reference: SourceSecretReferenceV1,
        authority_reference: str,
        scope_ids: tuple[str, ...],
    ) -> None:
        self._require_authority(authority_reference, scope_ids)

    def _authority_from(
        self, reference: SourceSecretReferenceV1, values: Mapping[str, str]
    ) -> AshbyAuthorityV1:
        return AshbyAuthorityV1(
            tenant_id=TenantId(self._tenant_id),
            source_instance_id=SourceInstanceId(self._source_instance_id),
            connector_installation_id=self._connector_installation_id,
            installation_generation=self._generation,
            organization_id=values["organization_id"],
            organization_attestation_reference=values["organization_attestation_reference"],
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
