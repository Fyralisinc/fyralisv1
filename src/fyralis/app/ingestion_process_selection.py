from __future__ import annotations

from collections.abc import Callable, Mapping
from enum import StrEnum

from fyralis.app.worker import RoleProcess
from fyralis.foundation import Contract

EvidenceCoordinatorProcessFactory = Callable[[Mapping[str, str]], RoleProcess]


class EvidenceCoordinatorWorkloadV1(StrEnum):
    NORMALIZED_DELIVERY = "normalized-delivery"
    NOTION_AGGREGATE = "notion-aggregate"


class EvidenceCoordinatorProcessSelectionV1(Contract):
    workload: EvidenceCoordinatorWorkloadV1 = EvidenceCoordinatorWorkloadV1.NORMALIZED_DELIVERY


def compose_selected_evidence_coordinator_process(
    environment: Mapping[str, str],
    *,
    selection: EvidenceCoordinatorProcessSelectionV1,
    normalized_delivery: EvidenceCoordinatorProcessFactory,
    notion_aggregate: EvidenceCoordinatorProcessFactory,
) -> RoleProcess:
    """Construct exactly one independently supervised evidence-coordinator workload."""

    if selection.workload is EvidenceCoordinatorWorkloadV1.NORMALIZED_DELIVERY:
        return normalized_delivery(environment)
    return notion_aggregate(environment)


__all__ = [
    "EvidenceCoordinatorProcessFactory",
    "EvidenceCoordinatorProcessSelectionV1",
    "EvidenceCoordinatorWorkloadV1",
    "compose_selected_evidence_coordinator_process",
]
