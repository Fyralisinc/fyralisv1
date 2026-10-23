from collections.abc import Callable
from datetime import datetime

import pytest
from psycopg import Connection

from fyralis.evidence import (
    Evidence,
    EvidenceCandidate,
    EvidenceKind,
    EvidenceLedger,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.foundation import (
    AccessLabel,
    FrozenClock,
    PrincipalContext,
    PrincipalId,
    RunId,
    SourceInstanceId,
    TenantId,
)
from fyralis.memory import MemoryCommit, MemoryEditBatch, MemoryLedger, MemoryRunContext, Remember
from fyralis.objects import (
    BindEvidenceRequest,
    Mention,
    Object,
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
)
from fyralis.retrieval import PostgresRetrieval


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


@pytest.fixture
def retrieval(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> PostgresRetrieval:
    return PostgresRetrieval(connection_factory)


def principal(tenant: TenantId, *compartments: str, policy_version: int = 1) -> PrincipalContext:
    return PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("retrieval-test"),
        compartments=frozenset(compartments),
        policy_version=policy_version,
    )


def register_object(
    registry: ObjectRegistry,
    tenant: TenantId,
    name: str,
    command: str,
    *,
    kind: ObjectKind = ObjectKind.PROJECT,
) -> Object:
    return registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=kind,
            canonical_name=name,
        ),
        command,
    ).object


def commit_evidence(
    ledger: EvidenceLedger,
    tenant: TenantId,
    *,
    source: str,
    item: str,
    content: str,
    revision: str = "r1",
    order: int | None = None,
    predecessor: str | None = None,
    capability: RevisionCapability = RevisionCapability.IMMUTABLE_EVENT,
    compartments: frozenset[str] = frozenset(),
    author: str = "synthetic:user",
    locator: str | None = None,
    source_created_at: datetime | None = None,
    source_updated_at: datetime | None = None,
    attributes: tuple[tuple[str, str], ...] = (),
) -> Evidence:
    source_id = SourceInstanceId(source)
    ledger.register_source(
        SourceDescriptor(
            tenant_id=tenant,
            source_instance_id=source_id,
            descriptor_version=1,
            source_type="synthetic",
            semantic_role="operational record",
            authority_notes="authoritative for its own fields",
            freshness_notes="frozen retrieval fixture",
            revision_capability=capability,
        )
    )
    return ledger.append(
        EvidenceCandidate(
            tenant_id=tenant,
            source_instance_id=source_id,
            source_item_key=item,
            revision_key=revision,
            predecessor_revision_key=predecessor,
            revision_order=order,
            kind=EvidenceKind.TICKET,
            content=content,
            source_created_at=source_created_at,
            source_updated_at=source_updated_at,
            author_locator=author,
            source_locator=locator or f"synthetic://{source}/{item}/{revision}",
            access=AccessLabel(
                tenant_id=tenant,
                required_compartments=compartments,
            ),
            attributes=(("revision", revision), *attributes),
        ),
        f"evidence-{source}-{item}-{revision}",
    ).evidence


def bind_objects(
    registry: ObjectRegistry,
    evidence: Evidence,
    objects: tuple[Object, ...],
    principal_context: PrincipalContext,
) -> None:
    for index, item in enumerate(objects):
        start = evidence.candidate.content.index(item.canonical_name)
        registry.bind(
            BindEvidenceRequest(
                tenant_id=evidence.candidate.tenant_id,
                evidence_id=evidence.evidence_id,
                mention=Mention(
                    text=item.canonical_name,
                    start=start,
                    end=start + len(item.canonical_name),
                ),
                resolver_version="exact-v1",
                principal=principal_context,
            ),
            f"bind-{evidence.evidence_id}-{index}",
        )


def remember(
    ledger: MemoryLedger,
    registry: ObjectRegistry,
    tenant: TenantId,
    principal_context: PrincipalContext,
    *,
    meaning: str,
    objects: tuple[Object, ...],
    evidence: tuple[Evidence, ...],
    run: str,
) -> MemoryCommit:
    return ledger.apply(
        MemoryEditBatch(
            edits=(
                Remember(
                    meaning=meaning,
                    object_ids=tuple(item.object_id for item in objects),
                    basis_evidence_ids=tuple(item.evidence_id for item in evidence),
                ),
            )
        ),
        MemoryRunContext(
            tenant_id=tenant,
            semantic_run_id=RunId(run),
            principal=principal_context,
            expected_object_registry_version=registry.object_registry_version(tenant),
        ),
    )
