from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import SecretStr

from fyralis.connectors.grafana import (
    GrafanaAcquisitionError,
    GrafanaAcquisitionLimitsV1,
    GrafanaAnnotationScopeV1,
    GrafanaApiProfileV1,
    GrafanaGovernedAcquisitionWorker,
    GrafanaInstallationConfigV1,
    GrafanaRawPageKindV1,
    GrafanaReadOnlyClientV1,
    GrafanaWebhookConfigV1,
    grafana_acquisition_installation_v1,
    grafana_annotation_scope_resource_id_v1,
    grafana_poll_resource_v1,
)
from fyralis.connectors.http import (
    EnvironmentSecretReferenceV1,
    SourceJsonArrayResponseV1,
    SourceJsonResponseV1,
    SourceRuntimeCredentialV1,
)
from fyralis.connectors.runtime import (
    AcquisitionLaneV1,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
)

FIXTURES = Path(__file__).parent / "fixtures" / "grafana" / "custody_v1"


class ScriptedHttp:
    def __init__(self, *responses: SourceJsonResponseV1 | SourceJsonArrayResponseV1) -> None:
        self.responses = list(responses)
        self.requests: list[tuple[str, dict[str, object]]] = []

    def get(self, path: str, *, query=None):  # type: ignore[no-untyped-def]
        self.requests.append((path, dict(query or {})))
        response = self.responses.pop(0)
        assert type(response) is SourceJsonResponseV1
        return response

    def get_array(self, path: str, *, query=None):  # type: ignore[no-untyped-def]
        self.requests.append((path, dict(query or {})))
        response = self.responses.pop(0)
        assert type(response) is SourceJsonArrayResponseV1
        return response


def _array(values: list[object]) -> SourceJsonArrayResponseV1:
    raw = json.dumps(values, separators=(",", ":")).encode()
    return SourceJsonArrayResponseV1(raw=raw, payload=values)


def _object(value: dict[str, object]) -> SourceJsonResponseV1:
    raw = json.dumps(value, separators=(",", ":")).encode()
    return SourceJsonResponseV1(raw=raw, payload=value)


def _configuration() -> GrafanaInstallationConfigV1:
    return GrafanaInstallationConfigV1(
        tenant_id="tenant-synthetic",
        source_instance_id="grafana:synthetic",
        connector_installation_id="grafana-installation-synthetic",
        installation_generation=3,
        enabled=True,
        base_url="https://grafana.example.invalid",
        credential_reference=EnvironmentSecretReferenceV1(variable_name="FYRALIS_GRAFANA_TOKEN"),
        expected_organization_id=42,
        expected_organization_name="Synthetic Operations",
        api_profile=GrafanaApiProfileV1.APP_PLATFORM_V1,
        expected_major_version=12,
        selected_dashboard_uids=("dashboard-checkout",),
        annotation_scopes=(GrafanaAnnotationScopeV1(dashboard_uid="dashboard-checkout"),),
        webhook=GrafanaWebhookConfigV1(),
        limits=GrafanaAcquisitionLimitsV1(
            page_size=2,
            annotation_page_size=2,
            max_annotation_slice_milliseconds=1_000,
            minimum_annotation_slice_milliseconds=100,
        ),
    )


def _client(configuration: GrafanaInstallationConfigV1, http: ScriptedHttp):
    client = GrafanaReadOnlyClientV1(
        configuration, SourceRuntimeCredentialV1(secret=SecretStr("synthetic-token"))
    )
    client._http = http  # type: ignore[assignment]
    return client


def test_app_configuration_pages_keep_exact_bytes_and_cursor_lineage() -> None:
    configuration = _configuration()
    first_payload = {
        "apiVersion": "folder.grafana.app/v1",
        "items": [{"kind": "Folder"}],
        "kind": "FolderList",
        "metadata": {"continue": "next-folder"},
    }
    second_payload = {
        "apiVersion": "folder.grafana.app/v1",
        "items": [],
        "kind": "FolderList",
        "metadata": {},
    }
    http = ScriptedHttp(_object(first_payload), _object(second_payload))
    client = _client(configuration, http)

    first = client.fetch_folder_page()
    second = client.fetch_folder_page(cursor=first.next_cursor)

    assert first.kind is GrafanaRawPageKindV1.FOLDERS
    assert first.raw_response == _object(first_payload).raw
    assert first.next_cursor == "next-folder"
    assert second.request_cursor == "next-folder"
    assert second.next_cursor is None


def test_annotation_windows_split_when_provider_limit_is_reached() -> None:
    configuration = _configuration()
    scope = configuration.annotation_scopes[0]
    http = ScriptedHttp(
        SourceJsonArrayResponseV1(
            raw=(FIXTURES / "annotations_saturated.json").read_bytes(),
            payload=json.loads((FIXTURES / "annotations_saturated.json").read_bytes()),
        ),
        _array([{"id": 1}]),
        _array([]),
    )
    client = _client(configuration, http)

    pages = tuple(
        client.iter_annotation_window(scope, from_milliseconds=1_000, to_milliseconds=2_000)
    )

    assert [(page.window_from_milliseconds, page.window_to_milliseconds) for page in pages] == [
        (1_000, 2_000),
        (1_000, 1_500),
        (1_500, 2_000),
    ]
    assert [page.saturated for page in pages] == [True, False, False]
    assert all(page.resource_id == grafana_annotation_scope_resource_id_v1(scope) for page in pages)
    assert http.requests[0] == (
        "/api/annotations",
        {
            "dashboardUID": "dashboard-checkout",
            "from": 1_000,
            "limit": 2,
            "to": 2_000,
        },
    )


def test_selected_configuration_read_custodies_only_the_exact_reviewed_resource() -> None:
    configuration = _configuration()
    response = _object({"kind": "Dashboard", "metadata": {"name": "dashboard-checkout"}})
    http = ScriptedHttp(response)
    client = _client(configuration, http)

    page = client.fetch_selected_resource_page(
        kind=GrafanaRawPageKindV1.DASHBOARDS,
        uid="dashboard-checkout",
    )

    assert page.raw_response == response.raw
    assert page.resource_id == "dashboards:dashboard-checkout"
    assert http.requests == [
        (
            "/apis/dashboard.grafana.app/v1/namespaces/default/dashboards/dashboard-checkout",
            {},
        )
    ]
    with pytest.raises(GrafanaAcquisitionError, match="not selected"):
        client.fetch_selected_resource_page(
            kind=GrafanaRawPageKindV1.DASHBOARDS,
            uid="other-dashboard",
        )


def test_saturated_minimum_annotation_window_fails_without_claiming_completeness() -> None:
    configuration = _configuration()
    scope = configuration.annotation_scopes[0]
    http = ScriptedHttp(_array([{"id": 1}, {"id": 2}]))
    client = _client(configuration, http)
    pages = client.iter_annotation_window(
        scope, from_milliseconds=1_000, to_milliseconds=1_100
    )

    first = next(pages)
    assert first.saturated is True
    with pytest.raises(GrafanaAcquisitionError, match="minimum time slice remains saturated"):
        next(pages)
    assert len(http.requests) == 1


def test_governed_worker_checkpoints_after_raw_custody_and_restart(
    connection_factory,
) -> None:
    configuration = _configuration().model_copy(
        update={"selected_alert_rule_uids": ("dashboard-checkout",)}
    )
    now = datetime(2026, 11, 7, 12, tzinfo=UTC)
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    installation = grafana_acquisition_installation_v1(configuration)
    state = PostgresAcquisitionState(connection_factory)
    state.register_installation(installation, now=now)
    resource = grafana_poll_resource_v1(
        installation,
        resource_id="alert_rules:dashboard-checkout",
        lane=AcquisitionLaneV1.BACKFILL,
        range_start=datetime(2026, 11, 1, tzinfo=UTC),
        range_end=datetime(2026, 11, 7, tzinfo=UTC),
    )
    state.register_resource(resource, now=now)
    client = _client(configuration, ScriptedHttp(_object({"uid": "dashboard-checkout"})))
    worker = GrafanaGovernedAcquisitionWorker(
        state=state,
        installation=installation,
        configuration=configuration,
        current_configuration=lambda: configuration,
        client=client,
        objects=objects,
        broker=broker,
        owner_id="grafana-worker-a",
    )

    result = worker.process_one(now=now)

    assert result is not None
    assert result.cursor.cycle_complete is True
    assert len(state.completed_cycle_attempts(installation, resource)) == 1
    assert objects.write_count == broker.publish_count == 1
    assert worker.process_one(now=now) is None
