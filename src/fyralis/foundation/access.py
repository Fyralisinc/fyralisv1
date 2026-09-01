from typing import Annotated

from pydantic import Field, field_serializer, model_validator

from fyralis.foundation.contract import Contract
from fyralis.foundation.ids import PrincipalId, TenantId

AccessPolicyVersion = Annotated[int, Field(ge=1)]


class AccessLabel(Contract):
    tenant_id: TenantId
    required_compartments: frozenset[str] = frozenset()

    @field_serializer("required_compartments", when_used="json")
    def serialize_required_compartments(
        self, required_compartments: frozenset[str]
    ) -> tuple[str, ...]:
        return tuple(sorted(required_compartments))


class PrincipalContext(Contract):
    tenant_id: TenantId
    principal_id: PrincipalId
    compartments: frozenset[str] = frozenset()
    policy_version: AccessPolicyVersion

    @field_serializer("compartments", when_used="json")
    def serialize_compartments(self, compartments: frozenset[str]) -> tuple[str, ...]:
        return tuple(sorted(compartments))


def can_read(label: AccessLabel, principal: PrincipalContext) -> bool:
    return (
        label.tenant_id == principal.tenant_id
        and label.required_compartments <= principal.compartments
    )


class AdmissionAccess(Contract):
    """Visibility closure derived only from a Proposition's admission basis."""

    labels: tuple[AccessLabel, ...]

    @model_validator(mode="after")
    def one_tenant(self) -> "AdmissionAccess":
        tenants = {label.tenant_id for label in self.labels}
        if len(tenants) > 1:
            raise ValueError("admission basis cannot cross tenants")
        return self

    def derived_label(self) -> AccessLabel:
        if not self.labels:
            raise ValueError("an admission basis must contain evidence")
        return AccessLabel(
            tenant_id=self.labels[0].tenant_id,
            required_compartments=frozenset().union(
                *(label.required_compartments for label in self.labels)
            ),
        )
