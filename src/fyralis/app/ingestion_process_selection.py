from __future__ import annotations

from collections.abc import Callable, Mapping
from enum import StrEnum

from fyralis.app.worker import RoleProcess
from fyralis.foundation import Contract

EvidenceCoordinatorProcessFactory = Callable[[Mapping[str, str]], RoleProcess]
_WORKLOAD_ENVIRONMENT_VARIABLE = "FYRALIS_EVIDENCE_COORDINATOR_WORKLOAD"


class EvidenceCoordinatorWorkloadV1(StrEnum):
    NORMALIZED_DELIVERY = "normalized-delivery"
    NOTION_AGGREGATE = "notion-aggregate"
    DOCUMENT_PROJECTION = "document-projection"


class EvidenceCoordinatorProcessSelectionV1(Contract):
    workload: EvidenceCoordinatorWorkloadV1 = EvidenceCoordinatorWorkloadV1.NORMALIZED_DELIVERY


def load_evidence_coordinator_process_selection(
    environment: Mapping[str, str],
) -> EvidenceCoordinatorProcessSelectionV1:
    value = environment.get(_WORKLOAD_ENVIRONMENT_VARIABLE)
    if value is None:
        return EvidenceCoordinatorProcessSelectionV1()
    try:
        workload = EvidenceCoordinatorWorkloadV1(value)
    except ValueError as error:
        raise ValueError(
            f"{_WORKLOAD_ENVIRONMENT_VARIABLE} must be exactly one of "
            "'normalized-delivery', 'notion-aggregate', or 'document-projection'"
        ) from error
    return EvidenceCoordinatorProcessSelectionV1(workload=workload)


def compose_selected_evidence_coordinator_process(
    environment: Mapping[str, str],
    *,
    selection: EvidenceCoordinatorProcessSelectionV1,
    normalized_delivery: EvidenceCoordinatorProcessFactory,
    notion_aggregate: EvidenceCoordinatorProcessFactory,
    document_projection: EvidenceCoordinatorProcessFactory,
) -> RoleProcess:
    """Construct exactly one independently supervised evidence-coordinator workload."""

    if selection.workload is EvidenceCoordinatorWorkloadV1.NORMALIZED_DELIVERY:
        return normalized_delivery(environment)
    if selection.workload is EvidenceCoordinatorWorkloadV1.NOTION_AGGREGATE:
        return notion_aggregate(environment)
    return document_projection(environment)


def compose_configured_evidence_coordinator_process(
    environment: Mapping[str, str],
    *,
    normalized_delivery: EvidenceCoordinatorProcessFactory,
    notion_aggregate: EvidenceCoordinatorProcessFactory,
    document_projection: EvidenceCoordinatorProcessFactory,
) -> RoleProcess:
    return compose_selected_evidence_coordinator_process(
        environment,
        selection=load_evidence_coordinator_process_selection(environment),
        normalized_delivery=normalized_delivery,
        notion_aggregate=notion_aggregate,
        document_projection=document_projection,
    )


__all__ = [
    "EvidenceCoordinatorProcessFactory",
    "EvidenceCoordinatorProcessSelectionV1",
    "EvidenceCoordinatorWorkloadV1",
    "compose_configured_evidence_coordinator_process",
    "compose_selected_evidence_coordinator_process",
    "load_evidence_coordinator_process_selection",
]
