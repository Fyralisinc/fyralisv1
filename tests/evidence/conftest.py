from collections.abc import Callable
from datetime import datetime

import pytest
from psycopg import Connection

from fyralis.evidence import (
    EvidenceCandidate,
    EvidenceKind,
    EvidenceLedger,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.foundation import AccessLabel, FrozenClock, SourceInstanceId, TenantId


@pytest.fixture
def evidence_ledger(
    connection_factory: Callable[[], Connection[tuple[object, ...]]], instant: datetime
) -> EvidenceLedger:
    return EvidenceLedger(connection_factory, clock=FrozenClock(instant))


def source_descriptor(
    tenant: TenantId,
    source: str,
    capability: RevisionCapability = RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    *,
    version: int = 1,
) -> SourceDescriptor:
    return SourceDescriptor(
        tenant_id=tenant,
        source_instance_id=SourceInstanceId(source),
        descriptor_version=version,
        source_type="synthetic",
        semantic_role="operational record",
        authority_notes="authoritative for its own fields",
        freshness_notes="event delivered by the synthetic test source",
        revision_capability=capability,
    )


def candidate(
    tenant: TenantId,
    source: str,
    item: str,
    revision: str,
    *,
    order: int | None = None,
    predecessor: str | None = None,
    content: str | None = None,
    compartments: frozenset[str] = frozenset(),
) -> EvidenceCandidate:
    return EvidenceCandidate(
        tenant_id=tenant,
        source_instance_id=SourceInstanceId(source),
        source_item_key=item,
        revision_key=revision,
        predecessor_revision_key=predecessor,
        revision_order=order,
        kind=EvidenceKind.TICKET,
        content=content or f"{item} at {revision}",
        author_locator="synthetic:user",
        source_locator=f"synthetic://{source}/{item}/{revision}",
        access=AccessLabel(
            tenant_id=tenant,
            required_compartments=compartments,
        ),
        attributes=(("revision", revision),),
    )
