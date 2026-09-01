from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from fyralis.evidence import (
    AppendDisposition,
    AppendResult,
    Evidence,
    EvidenceCandidate,
    EvidenceKind,
    EvidenceRouteEvent,
    OutboxStatus,
    SemanticRoute,
)
from fyralis.foundation import AccessLabel, EvidenceId, SourceInstanceId, TenantId


def _evidence() -> Evidence:
    tenant = TenantId("tenant")
    return Evidence(
        evidence_id=EvidenceId("e1"),
        evidence_sequence=1,
        source_descriptor_version=1,
        candidate=EvidenceCandidate(
            tenant_id=tenant,
            source_instance_id=SourceInstanceId("source"),
            source_item_key="item",
            revision_key="r1",
            revision_order=1,
            kind=EvidenceKind.EVENT,
            content="Atlas changed.",
            source_locator="synthetic://item/r1",
            access=AccessLabel(tenant_id=tenant),
        ),
        stable_payload_digest="a" * 64,
        recorded_at=datetime(2026, 8, 9, tzinfo=UTC),
    )


def test_append_disposition_cannot_disagree_with_route() -> None:
    with pytest.raises(ValidationError, match="disagree"):
        AppendResult(
            evidence=_evidence(),
            disposition=AppendDisposition.INSERTED_INITIAL,
            semantic_route=SemanticRoute.NONE,
            new_head_evidence_id=EvidenceId("e1"),
        )


def test_outbox_event_requires_a_real_route_and_complete_processing_lease() -> None:
    base = {
        "event_id": "route-1",
        "tenant_id": TenantId("tenant"),
        "evidence_id": EvidenceId("e1"),
        "old_head_evidence_id": None,
        "new_head_evidence_id": EvidenceId("e1"),
        "status": OutboxStatus.PROCESSING,
        "attempts": 1,
        "created_at": datetime(2026, 8, 9, tzinfo=UTC),
    }
    with pytest.raises(ValidationError, match="assimilation or reconciliation"):
        EvidenceRouteEvent(
            **base,
            semantic_route=SemanticRoute.NONE,
            lease_until=datetime(2026, 8, 9, 1, tzinfo=UTC),
            claimed_by="worker",
        )
    with pytest.raises(ValidationError, match="complete lease"):
        EvidenceRouteEvent(
            **base,
            semantic_route=SemanticRoute.ASSIMILATE,
        )
