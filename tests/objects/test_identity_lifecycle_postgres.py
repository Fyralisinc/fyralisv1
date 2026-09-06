from datetime import datetime, timedelta

import pytest

from fyralis.evidence import Evidence, EvidenceLedger, RevisionCapability
from fyralis.foundation import PrincipalContext, PrincipalId, SourceInstanceId, TenantId
from fyralis.objects import (
    ObjectAliasStatus,
    ObjectKind,
    ObjectMutationDisposition,
    ObjectRegistry,
    ReassignSourceReferenceRequest,
    RegisterObjectRequest,
    ResolutionKind,
    SetAliasStatusRequest,
    SetCanonicalNameRequest,
    SourceReferenceInput,
)
from tests.evidence.conftest import candidate, source_descriptor


def _principal(tenant: TenantId) -> PrincipalContext:
    return PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("identity-lifecycle-test"),
        policy_version=1,
    )


def _evidence(ledger: EvidenceLedger, tenant: TenantId) -> Evidence:
    ledger.register_source(
        source_descriptor(
            tenant,
            "identity-lifecycle-source",
            RevisionCapability.IMMUTABLE_EVENT,
        )
    )
    return ledger.append(
        candidate(
            tenant,
            "identity-lifecycle-source",
            "identity-proof",
            "1",
            content="Atlas was renamed and account A-1 was reassigned.",
        ),
        "append-identity-lifecycle-proof",
    ).evidence


@pytest.mark.postgres
def test_alias_status_controls_future_lookup_and_preserves_provenance(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    evidence = _evidence(evidence_ledger, tenant)
    item = object_registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PROJECT,
            canonical_name="Atlas Migration",
        ),
        "register-alias-lifecycle",
    )
    approved = SetAliasStatusRequest(
        tenant_id=tenant,
        object_id=item.object.object_id,
        alias="Atlas",
        status=ObjectAliasStatus.APPROVED,
        evidence_id=evidence.evidence_id,
        provenance_id="review-approved-atlas",
    )
    approval = object_registry.set_alias_status(approved, "approve-atlas-alias")
    assert approval.disposition == ObjectMutationDisposition.ALIAS_APPROVED
    assert object_registry.resolve(tenant, "atlas", principal).kind == ResolutionKind.RESOLVED

    rejected = approved.model_copy(update={"status": ObjectAliasStatus.REJECTED})
    rejection = object_registry.set_alias_status(rejected, "reject-atlas-alias")
    assert rejection.disposition == ObjectMutationDisposition.ALIAS_REJECTED
    assert object_registry.resolve(tenant, "atlas", principal).kind == ResolutionKind.UNRESOLVED
    history = object_registry.identity_history(tenant, item.object.object_id, principal)
    assert history is not None
    assert tuple(decision.status for decision in history.aliases) == (
        ObjectAliasStatus.APPROVED,
        ObjectAliasStatus.REJECTED,
    )
    assert {decision.evidence_id for decision in history.aliases} == {evidence.evidence_id}


@pytest.mark.postgres
def test_source_reference_reassignment_uses_proven_effective_time(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
    instant: datetime,
) -> None:
    principal = _principal(tenant)
    evidence = _evidence(evidence_ledger, tenant)
    reference = SourceReferenceInput(
        source_instance_id=SourceInstanceId("jira-acme"),
        namespace="project-id",
        value="A-1",
    )
    old = object_registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PROJECT,
            canonical_name="Old Atlas",
            source_reference=reference,
        ),
        "register-old-atlas",
    )
    target = object_registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PROJECT,
            canonical_name="New Atlas",
        ),
        "register-new-atlas",
    )
    old_history = object_registry.identity_history(tenant, old.object.object_id, principal)
    assert old_history is not None
    old_reference_id = old_history.source_references[0].source_reference_id
    boundary = instant

    result = object_registry.reassign_source_reference(
        ReassignSourceReferenceRequest(
            tenant_id=tenant,
            target_object_id=target.object.object_id,
            source_reference=reference,
            valid_from=boundary,
            evidence_id=evidence.evidence_id,
            provenance_id="verified-reassignment",
            expected_current_source_reference_id=old_reference_id,
        ),
        "reassign-atlas-source",
    )

    assert result.disposition == ObjectMutationDisposition.SOURCE_REFERENCE_REASSIGNED
    before = object_registry.resolve_source_reference_at(
        tenant, reference, boundary - timedelta(seconds=1), principal
    )
    after = object_registry.resolve_source_reference_at(
        tenant, reference, boundary, principal
    )
    current = object_registry.resolve_source_reference(tenant, reference, principal)
    assert before is not None and before.object_id == old.object.object_id
    assert after is not None and after.object_id == target.object.object_id
    assert current is not None and current.object_id == target.object.object_id
    old_history = object_registry.identity_history(tenant, old.object.object_id, principal)
    new_history = object_registry.identity_history(tenant, target.object.object_id, principal)
    assert old_history is not None and old_history.source_references[0].valid_to == boundary
    assert new_history is not None and new_history.source_references[0].valid_from == boundary


@pytest.mark.postgres
def test_canonical_name_selection_keeps_append_only_history(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    evidence = _evidence(evidence_ledger, tenant)
    item = object_registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PROJECT,
            canonical_name="Atlas Legacy",
        ),
        "register-canonical-name-history",
    )
    changed = object_registry.set_canonical_name(
        SetCanonicalNameRequest(
            tenant_id=tenant,
            object_id=item.object.object_id,
            canonical_name="Atlas Platform",
            evidence_id=evidence.evidence_id,
            provenance_id="canonical-name-selection",
        ),
        "select-atlas-platform-name",
    )
    assert changed.disposition == ObjectMutationDisposition.CANONICAL_NAME_CHANGED
    assert changed.object.canonical_name == "Atlas Platform"
    history = object_registry.identity_history(tenant, item.object.object_id, principal)
    assert history is not None
    assert tuple(decision.canonical_name for decision in history.canonical_names) == (
        "Atlas Legacy",
        "Atlas Platform",
    )
    assert history.canonical_names[-1].evidence_id == evidence.evidence_id
