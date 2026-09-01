import pytest
from pydantic import ValidationError

from fyralis.foundation import (
    AccessLabel,
    AdmissionAccess,
    PrincipalContext,
    PrincipalId,
    TenantId,
    can_read,
)


def test_can_read_requires_tenant_and_all_compartments() -> None:
    label = AccessLabel(
        tenant_id=TenantId("a"), required_compartments=frozenset({"legal", "atlas"})
    )
    allowed = PrincipalContext(
        tenant_id=TenantId("a"),
        principal_id=PrincipalId("p"),
        compartments=frozenset({"legal", "atlas", "finance"}),
        policy_version=1,
    )
    missing = allowed.model_copy(update={"compartments": frozenset({"legal"})})
    other_tenant = allowed.model_copy(update={"tenant_id": TenantId("b")})

    assert can_read(label, allowed)
    assert not can_read(label, missing)
    assert not can_read(label, other_tenant)


def test_admission_access_is_union_but_rejects_cross_tenant() -> None:
    derived = AdmissionAccess(
        labels=(
            AccessLabel(tenant_id=TenantId("a"), required_compartments=frozenset({"legal"})),
            AccessLabel(tenant_id=TenantId("a"), required_compartments=frozenset({"atlas"})),
        )
    ).derived_label()
    assert derived.required_compartments == frozenset({"legal", "atlas"})

    with pytest.raises(ValidationError, match="cannot cross tenants"):
        AdmissionAccess(
            labels=(
                AccessLabel(tenant_id=TenantId("a")),
                AccessLabel(tenant_id=TenantId("b")),
            )
        )


def test_public_contract_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        AccessLabel.model_validate(
            {"tenant_id": "a", "required_compartments": [], "accidental": True}
        )
