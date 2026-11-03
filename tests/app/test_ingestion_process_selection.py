from __future__ import annotations

from collections.abc import Mapping
from typing import cast

import pytest
from pydantic import ValidationError

from fyralis.app.ingestion_process_selection import (
    EvidenceCoordinatorProcessSelectionV1,
    EvidenceCoordinatorWorkloadV1,
    compose_selected_evidence_coordinator_process,
)
from fyralis.app.worker import RoleProcess


def test_default_selection_constructs_only_normalized_delivery() -> None:
    environment = {"FYRALIS_ROLE": "evidence-coordinator"}
    selected = cast(RoleProcess, object())
    events: list[tuple[str, Mapping[str, str]]] = []

    result = compose_selected_evidence_coordinator_process(
        environment,
        selection=EvidenceCoordinatorProcessSelectionV1(),
        normalized_delivery=lambda received: events.append(("normalized", received)) or selected,
        notion_aggregate=lambda _received: (_ for _ in ()).throw(
            AssertionError("default selection constructed Notion aggregate resources")
        ),
    )

    assert result is selected
    assert events == [("normalized", environment)]


def test_explicit_notion_selection_constructs_only_the_independent_aggregate_process() -> None:
    environment = {"FYRALIS_ROLE": "evidence-coordinator", "FYRALIS_ROLE_ENABLED": "true"}
    selected = cast(RoleProcess, object())
    events: list[tuple[str, Mapping[str, str]]] = []

    result = compose_selected_evidence_coordinator_process(
        environment,
        selection=EvidenceCoordinatorProcessSelectionV1(
            workload=EvidenceCoordinatorWorkloadV1.NOTION_AGGREGATE
        ),
        normalized_delivery=lambda _received: (_ for _ in ()).throw(
            AssertionError("Notion selection constructed normalized-delivery resources")
        ),
        notion_aggregate=lambda received: events.append(("notion", received)) or selected,
    )

    assert result is selected
    assert events == [("notion", environment)]


def test_selected_factory_failure_escapes_without_fallback_to_another_workload() -> None:
    events: list[str] = []

    def fail(_environment: Mapping[str, str]) -> RoleProcess:
        events.append("notion")
        raise RuntimeError("Notion dependency construction failed")

    with pytest.raises(RuntimeError, match="Notion dependency construction failed"):
        compose_selected_evidence_coordinator_process(
            {"FYRALIS_ROLE": "evidence-coordinator"},
            selection=EvidenceCoordinatorProcessSelectionV1(
                workload=EvidenceCoordinatorWorkloadV1.NOTION_AGGREGATE
            ),
            normalized_delivery=lambda _received: (
                events.append("normalized") or cast(RoleProcess, object())
            ),
            notion_aggregate=fail,
        )

    assert events == ["notion"]


def test_selection_contract_rejects_unknown_workloads_and_fields() -> None:
    with pytest.raises(ValidationError):
        EvidenceCoordinatorProcessSelectionV1.model_validate({"workload": "notion"})
    with pytest.raises(ValidationError):
        EvidenceCoordinatorProcessSelectionV1.model_validate(
            {"workload": "normalized-delivery", "multiplex": True}
        )
