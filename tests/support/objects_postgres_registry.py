"""Shared scenario builders; contains no test cases."""

from fyralis.evidence import Evidence, EvidenceLedger, RevisionCapability
from fyralis.foundation import (
    PrincipalContext,
    PrincipalId,
    TenantId,
)
from fyralis.objects import (
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
    SourceReferenceInput,
)
from tests.evidence.conftest import candidate, source_descriptor


def _principal(tenant: TenantId, *compartments: str) -> PrincipalContext:
    return PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("object-test"),
        compartments=frozenset(compartments),
        policy_version=1,
    )


def _register(
    registry: ObjectRegistry,
    tenant: TenantId,
    name: str,
    command: str,
    *,
    kind: ObjectKind = ObjectKind.PROJECT,
    reference: SourceReferenceInput | None = None,
):  # type: ignore[no-untyped-def]
    return registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=kind,
            canonical_name=name,
            source_reference=reference,
        ),
        command,
    )


def _commit_evidence(
    ledger: EvidenceLedger,
    tenant: TenantId,
    content: str,
    command: str,
    *,
    compartments: frozenset[str] = frozenset(),
) -> Evidence:
    source = "object-test-source"
    ledger.register_source(
        source_descriptor(
            tenant,
            source,
            RevisionCapability.IMMUTABLE_EVENT,
        )
    )
    result = ledger.append(
        candidate(
            tenant,
            source,
            command,
            "r1",
            content=content,
            compartments=compartments,
        ),
        f"evidence-{command}",
    )
    return result.evidence
