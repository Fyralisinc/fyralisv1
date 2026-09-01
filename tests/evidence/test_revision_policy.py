from fyralis.evidence import (
    AppendDisposition,
    EvidenceCandidate,
    EvidenceKind,
    RevisionCapability,
    SemanticRoute,
    SourceHead,
    classify_revision,
)
from fyralis.foundation import AccessLabel, EvidenceId, SourceInstanceId, TenantId


def _candidate(
    revision: str,
    *,
    order: int | None = None,
    predecessor: str | None = None,
) -> EvidenceCandidate:
    tenant = TenantId("tenant")
    return EvidenceCandidate(
        tenant_id=tenant,
        source_instance_id=SourceInstanceId("source"),
        source_item_key="item",
        revision_key=revision,
        predecessor_revision_key=predecessor,
        revision_order=order,
        kind=EvidenceKind.EVENT,
        content=f"revision {revision}",
        source_locator=f"synthetic://{revision}",
        access=AccessLabel(tenant_id=tenant),
    )


def _head(order: int | None = 2) -> SourceHead:
    return SourceHead(
        tenant_id=TenantId("tenant"),
        source_instance_id=SourceInstanceId("source"),
        source_item_key="item",
        evidence_id=EvidenceId("e2"),
        revision_key="r2",
        revision_order=order,
        revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    )


def test_initial_revision_routes_only_to_assimilation() -> None:
    decision = classify_revision(
        RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        _candidate("r1", order=1),
        None,
        False,
    )
    assert decision.disposition == AppendDisposition.INSERTED_INITIAL
    assert decision.route == SemanticRoute.ASSIMILATE
    assert decision.move_head


def test_full_snapshot_total_order_advances_across_missing_predecessor() -> None:
    decision = classify_revision(
        RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        _candidate("r4", order=4, predecessor="missing"),
        _head(),
        False,
    )
    assert decision.disposition == AppendDisposition.INSERTED_HEAD_ADVANCE
    assert decision.route == SemanticRoute.RECONCILE


def test_full_snapshot_late_and_equal_order_are_not_routed() -> None:
    late = classify_revision(
        RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        _candidate("r1", order=1),
        _head(),
        False,
    )
    equal = classify_revision(
        RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        _candidate("other-r2", order=2),
        _head(),
        False,
    )
    assert late.disposition == AppendDisposition.INSERTED_HISTORICAL
    assert equal.disposition == AppendDisposition.INSERTED_REVISION_CONFLICT
    assert late.route == equal.route == SemanticRoute.NONE


def test_patch_requires_current_predecessor() -> None:
    head = _head(order=None)
    current = classify_revision(
        RevisionCapability.PATCH_PREDECESSOR_CHAIN,
        _candidate("r3", predecessor="r2"),
        head,
        True,
    )
    branch = classify_revision(
        RevisionCapability.PATCH_PREDECESSOR_CHAIN,
        _candidate("r3b", predecessor="r1"),
        head,
        True,
    )
    gap = classify_revision(
        RevisionCapability.PATCH_PREDECESSOR_CHAIN,
        _candidate("r4", predecessor="missing"),
        head,
        False,
    )
    assert current.route == SemanticRoute.RECONCILE
    assert branch.disposition == AppendDisposition.INSERTED_REVISION_CONFLICT
    assert gap.disposition == AppendDisposition.INSERTED_REVISION_GAP


def test_immutable_event_rejects_a_second_novel_revision() -> None:
    decision = classify_revision(
        RevisionCapability.IMMUTABLE_EVENT,
        _candidate("r2"),
        _head(order=None),
        False,
    )
    assert decision.disposition == AppendDisposition.INSERTED_REVISION_CONFLICT
    assert decision.route == SemanticRoute.NONE
