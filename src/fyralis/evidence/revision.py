from dataclasses import dataclass

from fyralis.evidence.types import (
    AppendDisposition,
    EvidenceCandidate,
    RevisionCapability,
    SemanticRoute,
    SourceHead,
)


@dataclass(frozen=True)
class RevisionDecision:
    disposition: AppendDisposition
    route: SemanticRoute
    move_head: bool
    suppress_semantic_route: bool
    anomaly: str | None = None


def classify_revision(
    capability: RevisionCapability,
    candidate: EvidenceCandidate,
    head: SourceHead | None,
    predecessor_is_known: bool,
) -> RevisionDecision:
    if head is None:
        if capability == RevisionCapability.PATCH_PREDECESSOR_CHAIN:
            if candidate.predecessor_revision_key is not None:
                return _gap("initial patch names an unavailable predecessor")
        elif (
            capability == RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER
            and candidate.revision_order is None
        ):
            return _conflict("full-snapshot revision has no comparable order")
        return RevisionDecision(
            disposition=AppendDisposition.INSERTED_INITIAL,
            route=SemanticRoute.ASSIMILATE,
            move_head=True,
            suppress_semantic_route=False,
        )

    if capability == RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER:
        if candidate.revision_order is None or head.revision_order is None:
            return _conflict("full-snapshot revision order is incomparable")
        if candidate.revision_order > head.revision_order:
            return RevisionDecision(
                disposition=AppendDisposition.INSERTED_HEAD_ADVANCE,
                route=SemanticRoute.RECONCILE,
                move_head=True,
                suppress_semantic_route=False,
            )
        if candidate.revision_order < head.revision_order:
            return RevisionDecision(
                disposition=AppendDisposition.INSERTED_HISTORICAL,
                route=SemanticRoute.NONE,
                move_head=False,
                suppress_semantic_route=True,
            )
        return _conflict("different full-snapshot revisions have equal order")

    if capability == RevisionCapability.PATCH_PREDECESSOR_CHAIN:
        if candidate.predecessor_revision_key == head.revision_key:
            return RevisionDecision(
                disposition=AppendDisposition.INSERTED_HEAD_ADVANCE,
                route=SemanticRoute.RECONCILE,
                move_head=True,
                suppress_semantic_route=False,
            )
        if predecessor_is_known:
            return _conflict("patch branches from a non-current predecessor")
        return _gap("patch predecessor is unavailable")

    return _conflict("immutable-event source item already has a revision")


def _gap(reason: str) -> RevisionDecision:
    return RevisionDecision(
        disposition=AppendDisposition.INSERTED_REVISION_GAP,
        route=SemanticRoute.NONE,
        move_head=False,
        suppress_semantic_route=True,
        anomaly=reason,
    )


def _conflict(reason: str) -> RevisionDecision:
    return RevisionDecision(
        disposition=AppendDisposition.INSERTED_REVISION_CONFLICT,
        route=SemanticRoute.NONE,
        move_head=False,
        suppress_semantic_route=True,
        anomaly=reason,
    )
