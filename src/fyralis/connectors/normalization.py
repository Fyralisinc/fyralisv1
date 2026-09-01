from datetime import datetime
from typing import Annotated

from pydantic import Field

from fyralis.evidence import EvidenceCandidate, EvidenceKind
from fyralis.foundation import AccessLabel, Contract, SourceInstanceId, TenantId

NonEmpty = Annotated[str, Field(min_length=1)]


class SyntheticRawEvent(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    item_key: NonEmpty
    revision_key: NonEmpty
    predecessor_revision_key: str | None = None
    revision_order: int | None = None
    kind: EvidenceKind
    text: NonEmpty
    source_created_at: datetime | None = None
    source_updated_at: datetime | None = None
    author: str | None = None
    locator: NonEmpty
    required_compartments: tuple[str, ...] = ()
    attributes: tuple[tuple[str, str], ...] = ()


def normalize_synthetic(event: SyntheticRawEvent) -> EvidenceCandidate:
    return EvidenceCandidate(
        tenant_id=event.tenant_id,
        source_instance_id=event.source_instance_id,
        source_item_key=event.item_key,
        revision_key=event.revision_key,
        predecessor_revision_key=event.predecessor_revision_key,
        revision_order=event.revision_order,
        kind=event.kind,
        content=event.text,
        source_created_at=event.source_created_at,
        source_updated_at=event.source_updated_at,
        author_locator=event.author,
        source_locator=event.locator,
        access=AccessLabel(
            tenant_id=event.tenant_id,
            required_compartments=frozenset(event.required_compartments),
        ),
        attributes=tuple(sorted(event.attributes)),
    )
