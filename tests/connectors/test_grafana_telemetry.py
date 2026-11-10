from __future__ import annotations

import hashlib
import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from pydantic import SecretStr, ValidationError

from fyralis.connectors import (
    GrafanaDataSourcePolicyV1,
    GrafanaPrometheusTelemetryClientV1,
    GrafanaRawPageKindV1,
    GrafanaRawPageV1,
    GrafanaResourceAudienceV1,
    GrafanaSavedQueryPageCustodyV1,
    GrafanaTelemetryCustodyReceiptV1,
    GrafanaTelemetryPolicyV1,
    GrafanaTelemetryQueryWindowV1,
    build_grafana_context_manifest_v1,
    normalize_grafana_configuration_page_v1,
    normalize_grafana_saved_queries_v1,
)
from fyralis.connectors.grafana.errors import GrafanaAcquisitionError, GrafanaMalformedResponse
from fyralis.connectors.http import EnvironmentSecretReferenceV1, SourceRuntimeCredentialV1
from fyralis.foundation import PrincipalContext, PrincipalId, TenantId
from tests.connectors.test_grafana_context_map import _head
from tests.connectors.test_grafana_context_map import _inputs as _context_inputs
from tests.connectors.test_grafana_normalization import _configuration, _page

FIXTURES = Path(__file__).parent / "fixtures" / "grafana" / "telemetry_v1"
NOW = datetime(2026, 11, 3, 12, 0, tzinfo=UTC)


class _Custody:
    def __init__(self) -> None:
        self.items: list[tuple[bytes, bytes]] = []

    def store(
        self, *, request_bytes: bytes, response_bytes: bytes
    ) -> GrafanaTelemetryCustodyReceiptV1:
        self.items.append((request_bytes, response_bytes))
        return GrafanaTelemetryCustodyReceiptV1(
            request_custody_reference=f"memory://request/{len(self.items)}",
            response_custody_reference=f"memory://response/{len(self.items)}",
            request_digest=hashlib.sha256(request_bytes).hexdigest(),
            response_digest=hashlib.sha256(response_bytes).hexdigest(),
        )


def _policy(*, enabled: bool = False, max_series: int = 4) -> GrafanaTelemetryPolicyV1:
    return GrafanaTelemetryPolicyV1(
        enabled=enabled,
        credential_reference=EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_GRAFANA_TELEMETRY_TOKEN"
        ),
        data_sources=(
            GrafanaDataSourcePolicyV1(
                uid="prom-main",
                plugin_kind="prometheus_mimir",
                required_compartments=frozenset({"operations"}),
            ),
        ),
        max_window_seconds=7200,
        max_series=max_series,
        max_points_per_series=100,
        max_response_bytes=8192,
    )


def _query_configuration():
    return _configuration().model_copy(
        update={
            "resource_audiences": (
                GrafanaResourceAudienceV1(
                    resource_kind="dashboard",
                    resource_uid="dashboard-checkout",
                    required_compartments=frozenset({"operations"}),
                ),
            )
        }
    )


def _templates(policy: GrafanaTelemetryPolicyV1 | None = None):
    configuration = _query_configuration()
    raw = (FIXTURES / "dashboard_queries.json").read_bytes()
    page = _page(GrafanaRawPageKindV1.DASHBOARDS, "dashboards", raw)
    templates = normalize_grafana_saved_queries_v1(
        configuration, page, _page_custody(page), policy or _policy(), poll_revision=12
    )
    dashboard = normalize_grafana_configuration_page_v1(configuration, page, poll_revision=12)[0]
    return configuration, templates, _head(dashboard)


def _page_custody(page: GrafanaRawPageV1) -> GrafanaSavedQueryPageCustodyV1:
    return GrafanaSavedQueryPageCustodyV1(
        installation_generation=page.installation_generation,
        authority_digest=page.authority_digest,
        page_resource_id=page.resource_id,
        custody_resource_id="memory://grafana/dashboard-page",
        raw_digest=page.raw_digest,
    )


def _principal(*compartments: str) -> PrincipalContext:
    return PrincipalContext(
        tenant_id=TenantId("tenant-synthetic"),
        principal_id=PrincipalId("telemetry-reader"),
        compartments=frozenset(compartments),
        policy_version=1,
    )


@contextmanager
def _server(response: bytes) -> Iterator[tuple[str, list[bytes]]]:
    bodies: list[bytes] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            assert self.path == "/api/ds/query"
            size = int(self.headers["Content-Length"])
            bodies.append(self.rfile.read(size))
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(response)

        def log_message(self, format: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", bodies
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_saved_prometheus_query_is_exact_deterministic_and_secret_free() -> None:
    configuration, templates, _head_value = _templates()
    repeated = _templates()[1]

    assert templates == repeated
    assert len(templates) == 1
    template = templates[0]
    assert template.dashboard_uid == "dashboard-checkout"
    assert template.panel_id == 7
    assert template.data_source_uid == "prom-main"
    assert template.expression.startswith("histogram_quantile")
    assert template.required_compartments == frozenset({"operations"})
    assert template.authority_digest
    assert (
        template.raw_digest
        == hashlib.sha256((FIXTURES / "dashboard_queries.json").read_bytes()).hexdigest()
    )
    assert configuration.enabled is True


def test_unbound_variable_secret_field_and_unselected_datasource_fail_closed() -> None:
    raw = (FIXTURES / "dashboard_queries.json").read_bytes()
    configuration = _query_configuration()
    page = _page(GrafanaRawPageKindV1.DASHBOARDS, "dashboards", raw)
    variable_raw = raw.replace(b"checkout_latency", b"$service")
    variable = page.model_copy(
        update={
            "raw_response": variable_raw,
            "raw_digest": hashlib.sha256(variable_raw).hexdigest(),
        }
    )
    with pytest.raises(GrafanaMalformedResponse, match="variable"):
        normalize_grafana_saved_queries_v1(
            configuration, variable, _page_custody(variable), _policy(), poll_revision=12
        )
    secret_raw = raw.replace(b'"refId":"A"', b'"password":"secret","refId":"A"')
    secret = page.model_copy(
        update={
            "raw_response": secret_raw,
            "raw_digest": hashlib.sha256(secret_raw).hexdigest(),
        }
    )
    with pytest.raises(GrafanaMalformedResponse, match="secret"):
        normalize_grafana_saved_queries_v1(
            configuration, secret, _page_custody(secret), _policy(), poll_revision=12
        )
    with pytest.raises(GrafanaMalformedResponse, match="data source"):
        normalize_grafana_saved_queries_v1(
            configuration,
            page,
            _page_custody(page),
            _policy().model_copy(update={"data_sources": ()}),
            poll_revision=12,
        )
    with pytest.raises(GrafanaMalformedResponse, match="custody"):
        normalize_grafana_saved_queries_v1(
            configuration,
            page,
            _page_custody(page).model_copy(update={"raw_digest": "0" * 64}),
            _policy(),
            poll_revision=12,
        )


def test_disabled_policy_and_request_contract_reject_arbitrary_query() -> None:
    _configuration_value, templates, head = _templates()
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        GrafanaTelemetryQueryWindowV1.model_validate(
            {
                "from_time": NOW - timedelta(minutes=30),
                "to_time": NOW + timedelta(minutes=30),
                "query": "up",
            }
        )
    custody = _Custody()
    with _server((FIXTURES / "query_response.json").read_bytes()) as (base_url, _bodies):
        client = GrafanaPrometheusTelemetryClientV1(
            _query_configuration().model_copy(update={"base_url": base_url}),
            _policy(),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic-token")),
            custody=custody,
        )
        with pytest.raises(GrafanaAcquisitionError, match="disabled"):
            client.execute(
                templates[0],
                current_dashboard_head=head,
                window=GrafanaTelemetryQueryWindowV1(
                    from_time=NOW - timedelta(minutes=30), to_time=NOW + timedelta(minutes=30)
                ),
                principal=_principal("operations"),
                evidence_ids=("evidence-1",),
                observed_at=NOW,
            )
    assert custody.items == []


def test_bounded_query_custodies_exact_bytes_before_returning_series() -> None:
    configuration, templates, head = _templates(_policy(enabled=True))
    response = (FIXTURES / "query_response.json").read_bytes()
    custody = _Custody()
    with _server(response) as (base_url, bodies):
        client = GrafanaPrometheusTelemetryClientV1(
            configuration.model_copy(update={"base_url": base_url}),
            _policy(enabled=True),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic-token")),
            custody=custody,
        )
        receipt = client.execute(
            templates[0],
            current_dashboard_head=head,
            window=GrafanaTelemetryQueryWindowV1(
                from_time=NOW - timedelta(minutes=30), to_time=NOW + timedelta(minutes=30)
            ),
            principal=_principal("operations"),
            evidence_ids=("evidence-1",),
            observed_at=NOW,
        )

    assert receipt.status == "available"
    assert receipt.parked_reason is None
    assert len(receipt.series) == 1
    assert receipt.series[0].points == ((1793706300000, 0.42), (1793706360000, 0.37))
    assert custody.items == [(bodies[0], response)]
    request = json.loads(bodies[0])
    assert request["queries"][0]["expr"] == templates[0].expression
    assert request["queries"][0]["datasource"]["uid"] == "prom-main"


def test_access_window_and_high_cardinality_fail_without_partial_exposure() -> None:
    configuration, templates, head = _templates(_policy(enabled=True, max_series=1))
    with (
        pytest.raises(GrafanaAcquisitionError, match="audience"),
        _server((FIXTURES / "query_response.json").read_bytes()) as (base_url, _),
    ):
        GrafanaPrometheusTelemetryClientV1(
            configuration.model_copy(update={"base_url": base_url}),
            _policy(enabled=True),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic-token")),
            custody=_Custody(),
        ).execute(
            templates[0],
            current_dashboard_head=head,
            window=GrafanaTelemetryQueryWindowV1(
                from_time=NOW - timedelta(minutes=30), to_time=NOW
            ),
            principal=_principal("security"),
            evidence_ids=("evidence-1",),
            observed_at=NOW,
        )
    with (
        pytest.raises(GrafanaAcquisitionError, match="window"),
        _server((FIXTURES / "query_response.json").read_bytes()) as (base_url, _),
    ):
        GrafanaPrometheusTelemetryClientV1(
            configuration.model_copy(update={"base_url": base_url}),
            _policy(enabled=True),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic-token")),
            custody=_Custody(),
        ).execute(
            templates[0],
            current_dashboard_head=head,
            window=GrafanaTelemetryQueryWindowV1(from_time=NOW - timedelta(hours=3), to_time=NOW),
            principal=_principal("operations"),
            evidence_ids=("evidence-1",),
            observed_at=NOW,
        )

    response = json.loads((FIXTURES / "query_response.json").read_bytes())
    response["results"]["A"]["frames"].append(response["results"]["A"]["frames"][0])
    raw = json.dumps(response, sort_keys=True, separators=(",", ":")).encode()
    custody = _Custody()
    with _server(raw) as (base_url, _):
        receipt = GrafanaPrometheusTelemetryClientV1(
            configuration.model_copy(update={"base_url": base_url}),
            _policy(enabled=True, max_series=1),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic-token")),
            custody=custody,
        ).execute(
            templates[0],
            current_dashboard_head=head,
            window=GrafanaTelemetryQueryWindowV1(
                from_time=NOW - timedelta(minutes=30), to_time=NOW
            ),
            principal=_principal("operations"),
            evidence_ids=("evidence-1",),
            observed_at=NOW,
        )
    assert receipt.status == "parked"
    assert receipt.parked_reason == "series_limit_exceeded"
    assert receipt.series == ()
    assert custody.items[0][1] == raw


def test_saved_query_adds_exact_access_scoped_context_edges() -> None:
    context_configuration, resources, heads, custody = _context_inputs()
    raw = (FIXTURES / "dashboard_queries.json").read_bytes()
    page = _page(GrafanaRawPageKindV1.DASHBOARDS, "dashboards", raw)
    templates = normalize_grafana_saved_queries_v1(
        context_configuration,
        page,
        _page_custody(page),
        _policy(),
        poll_revision=12,
    )
    dashboard = normalize_grafana_configuration_page_v1(
        context_configuration, page, poll_revision=12
    )[0]
    resources = tuple(dashboard if item.kind == "dashboard" else item for item in resources)
    heads = tuple(_head(item) for item in resources)
    manifest = build_grafana_context_manifest_v1(
        context_configuration,
        resources,
        heads,
        custody,
        templates,
    )

    assert {
        (node.kind, node.title)
        for node in manifest.nodes
        if node.kind in {"query_template", "data_source"}
    } == {("query_template", "Query A"), ("data_source", "prom-main")}
    assert {
        (edge.kind, edge.qualifier)
        for edge in manifest.edges
        if edge.kind in {"panel_uses_query_template", "panel_queries_data_source"}
    } == {
        ("panel_uses_query_template", "A"),
        ("panel_queries_data_source", "prom-main"),
    }


def test_stale_dashboard_and_changed_audience_reject_saved_query() -> None:
    configuration, templates, head = _templates(_policy(enabled=True))
    raw = (FIXTURES / "dashboard_queries.json").read_bytes()
    dashboard = normalize_grafana_configuration_page_v1(
        configuration,
        _page(GrafanaRawPageKindV1.DASHBOARDS, "dashboards", raw),
        poll_revision=12,
    )[0]
    stale_head = _head(dashboard.model_copy(update={"content_digest": "f" * 64}))
    response = (FIXTURES / "query_response.json").read_bytes()
    with _server(response) as (base_url, _):
        client = GrafanaPrometheusTelemetryClientV1(
            configuration.model_copy(update={"base_url": base_url}),
            _policy(enabled=True),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic-token")),
            custody=_Custody(),
        )
        with pytest.raises(GrafanaAcquisitionError, match="not current"):
            client.execute(
                templates[0],
                current_dashboard_head=stale_head,
                window=GrafanaTelemetryQueryWindowV1(
                    from_time=NOW - timedelta(minutes=30), to_time=NOW
                ),
                principal=_principal("operations"),
                evidence_ids=("evidence-1",),
                observed_at=NOW,
            )

    narrowed = configuration.model_copy(
        update={
            "resource_audiences": (
                GrafanaResourceAudienceV1(
                    resource_kind="dashboard",
                    resource_uid="dashboard-checkout",
                    required_compartments=frozenset({"security"}),
                ),
            )
        }
    )
    with _server(response) as (base_url, _):
        client = GrafanaPrometheusTelemetryClientV1(
            narrowed.model_copy(update={"base_url": base_url}),
            _policy(enabled=True),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic-token")),
            custody=_Custody(),
        )
        with pytest.raises(GrafanaAcquisitionError, match=r"authority|audience"):
            client.execute(
                templates[0],
                current_dashboard_head=head,
                window=GrafanaTelemetryQueryWindowV1(
                    from_time=NOW - timedelta(minutes=30), to_time=NOW
                ),
                principal=_principal("operations", "security"),
                evidence_ids=("evidence-1",),
                observed_at=NOW,
            )


def test_malformed_response_is_custodied_and_never_partially_exposed() -> None:
    configuration, templates, head = _templates(_policy(enabled=True))
    malformed = b'{"results":{"A":{"frames":['
    custody = _Custody()
    with _server(malformed) as (base_url, _):
        receipt = GrafanaPrometheusTelemetryClientV1(
            configuration.model_copy(update={"base_url": base_url}),
            _policy(enabled=True),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic-token")),
            custody=custody,
        ).execute(
            templates[0],
            current_dashboard_head=head,
            window=GrafanaTelemetryQueryWindowV1(
                from_time=NOW - timedelta(minutes=30), to_time=NOW
            ),
            principal=_principal("operations"),
            evidence_ids=("evidence-1",),
            observed_at=NOW,
        )

    assert receipt.status == "parked"
    assert receipt.parked_reason == "malformed_response"
    assert receipt.series == ()
    assert custody.items[0][1] == malformed


def test_changed_result_has_distinct_snapshot_custody_digest() -> None:
    configuration, templates, head = _templates(_policy(enabled=True))
    first = (FIXTURES / "query_response.json").read_bytes()
    second = first.replace(b"0.37", b"0.91")
    snapshots = []
    for response in (first, second):
        with _server(response) as (base_url, _):
            snapshots.append(
                GrafanaPrometheusTelemetryClientV1(
                    configuration.model_copy(update={"base_url": base_url}),
                    _policy(enabled=True),
                    SourceRuntimeCredentialV1(secret=SecretStr("synthetic-token")),
                    custody=_Custody(),
                ).execute(
                    templates[0],
                    current_dashboard_head=head,
                    window=GrafanaTelemetryQueryWindowV1(
                        from_time=NOW - timedelta(minutes=30), to_time=NOW
                    ),
                    principal=_principal("operations"),
                    evidence_ids=("evidence-1",),
                    observed_at=NOW,
                )
            )

    assert snapshots[0].custody.response_digest != snapshots[1].custody.response_digest
    assert snapshots[0].series != snapshots[1].series


def test_inconsistent_custody_receipt_is_rejected() -> None:
    class BadCustody(_Custody):
        def store(
            self, *, request_bytes: bytes, response_bytes: bytes
        ) -> GrafanaTelemetryCustodyReceiptV1:
            receipt = super().store(request_bytes=request_bytes, response_bytes=response_bytes)
            return receipt.model_copy(update={"response_digest": "0" * 64})

    configuration, templates, head = _templates(_policy(enabled=True))
    response = (FIXTURES / "query_response.json").read_bytes()
    with (
        _server(response) as (base_url, _),
        pytest.raises(GrafanaAcquisitionError, match="custody"),
    ):
        GrafanaPrometheusTelemetryClientV1(
            configuration.model_copy(update={"base_url": base_url}),
            _policy(enabled=True),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic-token")),
            custody=BadCustody(),
        ).execute(
            templates[0],
            current_dashboard_head=head,
            window=GrafanaTelemetryQueryWindowV1(
                from_time=NOW - timedelta(minutes=30), to_time=NOW
            ),
            principal=_principal("operations"),
            evidence_ids=("evidence-1",),
            observed_at=NOW,
        )
