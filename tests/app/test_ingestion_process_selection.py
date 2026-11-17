from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from typing import cast

import pytest
from pydantic import ValidationError

from fyralis.app.ingestion_process_selection import (
    EvidenceCoordinatorProcessSelectionV1,
    EvidenceCoordinatorWorkloadV1,
    compose_configured_evidence_coordinator_process,
    compose_selected_evidence_coordinator_process,
    load_evidence_coordinator_process_selection,
)
from fyralis.app.worker import RoleProcess


def _forbidden_factory(message: str) -> Callable[[Mapping[str, str]], RoleProcess]:
    def construct(_environment: Mapping[str, str]) -> RoleProcess:
        raise AssertionError(message)

    return construct


def test_default_selection_constructs_only_normalized_delivery() -> None:
    environment = {"FYRALIS_ROLE": "evidence-coordinator"}
    selected = cast(RoleProcess, object())
    events: list[tuple[str, Mapping[str, str]]] = []

    def normalized(received: Mapping[str, str]) -> RoleProcess:
        events.append(("normalized", received))
        return selected

    result = compose_selected_evidence_coordinator_process(
        environment,
        selection=EvidenceCoordinatorProcessSelectionV1(),
        document_routes=_forbidden_factory("unselected document route resources"),
        normalized_delivery=normalized,
        notion_aggregate=_forbidden_factory(
            "default selection constructed Notion aggregate resources"
        ),
        document_projection=_forbidden_factory(
            "default selection constructed document projection resources"
        ),
    )

    assert result is selected
    assert events == [("normalized", environment)]


def test_explicit_notion_selection_constructs_only_the_independent_aggregate_process() -> None:
    environment = {"FYRALIS_ROLE": "evidence-coordinator", "FYRALIS_ROLE_ENABLED": "true"}
    selected = cast(RoleProcess, object())
    events: list[tuple[str, Mapping[str, str]]] = []

    def notion(received: Mapping[str, str]) -> RoleProcess:
        events.append(("notion", received))
        return selected

    result = compose_selected_evidence_coordinator_process(
        environment,
        selection=EvidenceCoordinatorProcessSelectionV1(
            workload=EvidenceCoordinatorWorkloadV1.NOTION_AGGREGATE
        ),
        document_routes=_forbidden_factory("unselected document route resources"),
        normalized_delivery=_forbidden_factory(
            "Notion selection constructed normalized-delivery resources"
        ),
        notion_aggregate=notion,
        document_projection=_forbidden_factory(
            "Notion selection constructed document projection resources"
        ),
    )

    assert result is selected
    assert events == [("notion", environment)]


def test_selected_factory_failure_escapes_without_fallback_to_another_workload() -> None:
    events: list[str] = []

    def fail(_environment: Mapping[str, str]) -> RoleProcess:
        events.append("notion")
        raise RuntimeError("Notion dependency construction failed")

    def normalized(_environment: Mapping[str, str]) -> RoleProcess:
        events.append("normalized")
        return cast(RoleProcess, object())

    with pytest.raises(RuntimeError, match="Notion dependency construction failed"):
        compose_selected_evidence_coordinator_process(
            {"FYRALIS_ROLE": "evidence-coordinator"},
            selection=EvidenceCoordinatorProcessSelectionV1(
                workload=EvidenceCoordinatorWorkloadV1.NOTION_AGGREGATE
            ),
            document_routes=_forbidden_factory("unselected document route resources"),
            normalized_delivery=normalized,
            notion_aggregate=fail,
            document_projection=_forbidden_factory(
                "Notion selection constructed document projection resources"
            ),
        )

    assert events == ["notion"]


def test_selection_contract_rejects_unknown_workloads_and_fields() -> None:
    with pytest.raises(ValidationError):
        EvidenceCoordinatorProcessSelectionV1.model_validate({"workload": "notion"})
    with pytest.raises(ValidationError):
        EvidenceCoordinatorProcessSelectionV1.model_validate(
            {"workload": "normalized-delivery", "multiplex": True}
        )


@pytest.mark.parametrize("value", ("", "notion", " notion-aggregate", "NOTION-AGGREGATE"))
def test_environment_loader_rejects_noncanonical_workload_values(value: str) -> None:
    with pytest.raises(ValueError, match="FYRALIS_EVIDENCE_COORDINATOR_WORKLOAD"):
        load_evidence_coordinator_process_selection(
            {"FYRALIS_EVIDENCE_COORDINATOR_WORKLOAD": value}
        )


def test_configured_selection_defaults_without_reading_transport_or_database_secrets() -> None:
    class SecretRejectingEnvironment(Mapping[str, str]):
        def __init__(self, values: dict[str, str]) -> None:
            self._values = values

        def __getitem__(self, key: str) -> str:
            if key in {
                "FYRALIS_DATABASE_URL",
                "FYRALIS_RAW_TRANSPORT_CREDENTIAL",
                "FYRALIS_NORMALIZED_TRANSPORT_CREDENTIAL",
            }:
                raise AssertionError("selection read a runtime secret")
            return self._values[key]

        def __iter__(self) -> Iterator[str]:
            return iter(self._values)

        def __len__(self) -> int:
            return len(self._values)

    environment = SecretRejectingEnvironment({"FYRALIS_ROLE": "evidence-coordinator"})
    selected = cast(RoleProcess, object())

    def normalized(received: Mapping[str, str]) -> RoleProcess:
        assert received is environment
        return selected

    result = compose_configured_evidence_coordinator_process(
        environment,
        document_routes=_forbidden_factory("unselected document route resources"),
        normalized_delivery=normalized,
        notion_aggregate=_forbidden_factory(
            "default selection constructed Notion aggregate resources"
        ),
        document_projection=_forbidden_factory(
            "default selection constructed document projection resources"
        ),
    )

    assert result is selected


def test_configured_selection_maps_exact_notion_value_to_only_aggregate_factory() -> None:
    environment = {
        "FYRALIS_ROLE": "evidence-coordinator",
        "FYRALIS_EVIDENCE_COORDINATOR_WORKLOAD": "notion-aggregate",
    }
    selected = cast(RoleProcess, object())

    def notion(received: Mapping[str, str]) -> RoleProcess:
        assert received is environment
        return selected

    result = compose_configured_evidence_coordinator_process(
        environment,
        document_routes=_forbidden_factory("unselected document route resources"),
        normalized_delivery=_forbidden_factory(
            "explicit Notion selection constructed normalized resources"
        ),
        notion_aggregate=notion,
        document_projection=_forbidden_factory(
            "explicit Notion selection constructed document projection resources"
        ),
    )

    assert result is selected


def test_explicit_document_projection_constructs_only_projection_resources() -> None:
    environment = {
        "FYRALIS_ROLE": "evidence-coordinator",
        "FYRALIS_EVIDENCE_COORDINATOR_WORKLOAD": "document-projection",
    }
    selected = cast(RoleProcess, object())

    def projection(received: Mapping[str, str]) -> RoleProcess:
        assert received is environment
        return selected

    result = compose_configured_evidence_coordinator_process(
        environment,
        document_routes=_forbidden_factory("unselected document route resources"),
        normalized_delivery=_forbidden_factory(
            "document projection constructed normalized delivery resources"
        ),
        notion_aggregate=_forbidden_factory("document projection constructed Notion resources"),
        document_projection=projection,
    )

    assert result is selected


def test_document_routes_constructs_only_its_database_workload():
    environment = {
        "FYRALIS_EVIDENCE_COORDINATOR_WORKLOAD": "document-routes",
    }
    selected = cast(RoleProcess, object())
    seen = []

    def routes(received):
        seen.append(received)
        return selected

    assert (
        compose_configured_evidence_coordinator_process(
            environment,
            normalized_delivery=_forbidden_factory("normalized resources"),
            notion_aggregate=_forbidden_factory("aggregate resources"),
            document_projection=_forbidden_factory("projection resources"),
            document_routes=routes,
        )
        is selected
    )
    assert seen == [environment]
