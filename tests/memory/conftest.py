from collections.abc import Callable
from datetime import datetime

import pytest
from psycopg import Connection

from fyralis.evidence import Evidence, EvidenceLedger, RevisionCapability
from fyralis.foundation import (
    FrozenClock,
    PrincipalContext,
    PrincipalId,
    RunId,
    TenantId,
)
from fyralis.memory import MemoryLedger, MemoryRunContext
from fyralis.objects import ObjectKind, ObjectRegistry, RegisterObjectRequest
from tests.evidence.conftest import candidate, source_descriptor


@pytest.fixture
def evidence_ledger(
    connection_factory: Callable[[], Connection[tuple[object, ...]]], instant: datetime
) -> EvidenceLedger:
    return EvidenceLedger(connection_factory, clock=FrozenClock(instant))


@pytest.fixture
def object_registry(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    evidence_ledger: EvidenceLedger,
    instant: datetime,
) -> ObjectRegistry:
    return ObjectRegistry(connection_factory, evidence_ledger, clock=FrozenClock(instant))


@pytest.fixture
def memory_ledger(
    connection_factory: Callable[[], Connection[tuple[object, ...]]], instant: datetime
) -> MemoryLedger:
    return MemoryLedger(connection_factory, clock=FrozenClock(instant))


def principal(tenant: TenantId, *compartments: str) -> PrincipalContext:
    return PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("memory-test"),
        compartments=frozenset(compartments),
        policy_version=1,
    )


def run_context(
    tenant: TenantId,
    registry: ObjectRegistry,
    run: str,
    *,
    compartments: tuple[str, ...] = (),
) -> MemoryRunContext:
    return MemoryRunContext(
        tenant_id=tenant,
        semantic_run_id=RunId(run),
        principal=principal(tenant, *compartments),
        expected_object_registry_version=registry.object_registry_version(tenant),
    )


def commit_evidence(
    ledger: EvidenceLedger,
    tenant: TenantId,
    item: str,
    content: str,
    *,
    compartments: frozenset[str] = frozenset(),
) -> Evidence:
    source = "memory-test-source"
    ledger.register_source(source_descriptor(tenant, source, RevisionCapability.IMMUTABLE_EVENT))
    return ledger.append(
        candidate(
            tenant,
            source,
            item,
            "r1",
            content=content,
            compartments=compartments,
        ),
        f"evidence-{item}",
    ).evidence


def register_object(
    registry: ObjectRegistry,
    tenant: TenantId,
    name: str,
    command: str,
    *,
    kind: ObjectKind = ObjectKind.PROJECT,
):  # type: ignore[no-untyped-def]
    return registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=kind,
            canonical_name=name,
        ),
        command,
    ).object
