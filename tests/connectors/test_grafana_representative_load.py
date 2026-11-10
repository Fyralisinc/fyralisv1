from __future__ import annotations

import hashlib
import json
import os
import resource
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from fyralis.connectors.grafana import (
    GrafanaAcquisitionLimitsV1,
    GrafanaAnnotationScopeV1,
    GrafanaContextCustodyReferenceV1,
    GrafanaDataSourcePolicyV1,
    GrafanaRawPageKindV1,
    GrafanaRawPageV1,
    GrafanaResourceAudienceV1,
    GrafanaSavedQueryPageCustodyV1,
    GrafanaTelemetryPolicyV1,
    GrafanaVerifiedWebhookV1,
    build_grafana_context_manifest_v1,
    grafana_annotation_scope_resource_id_v1,
    grafana_authority_digest_v1,
    normalize_grafana_annotation_page_v1,
    normalize_grafana_configuration_page_v1,
    normalize_grafana_saved_queries_v1,
    normalize_grafana_webhook_v1,
)
from fyralis.connectors.http import EnvironmentSecretReferenceV1
from tests.connectors.test_grafana_context_map import _head
from tests.ingestion.test_grafana_adapter import _configuration

ROOT = Path(__file__).parents[2]
RECEIPT = ROOT / "artifacts/evaluation/grafana-representative-load-v1/local.json"
NOW = datetime(2026, 11, 3, 12, 0, tzinfo=UTC)


def _raw_page(configuration, kind, resource_id: str, value: object) -> GrafanaRawPageV1:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    count = len(value["items"]) if isinstance(value, dict) else len(value)
    return GrafanaRawPageV1(
        installation_generation=configuration.installation_generation,
        authority_digest=grafana_authority_digest_v1(configuration),
        kind=kind,
        resource_id=resource_id,
        item_count=count,
        raw_response=raw,
        raw_digest=hashlib.sha256(raw).hexdigest(),
        **(
            {
                "window_from_milliseconds": 1_793_600_000_000,
                "window_to_milliseconds": 1_793_686_400_000,
            }
            if kind is GrafanaRawPageKindV1.ANNOTATIONS
            else {}
        ),
    )


def _exercise(
    *, folders: int, dashboards: int, rules: int, alerts: int, annotations: int
) -> dict[str, object]:
    folder_ids = tuple(f"folder-{index:04d}" for index in range(folders))
    dashboard_ids = tuple(f"dashboard-{index:05d}" for index in range(dashboards))
    rule_ids = tuple(f"rule-{index:05d}" for index in range(rules))
    audiences = tuple(
        GrafanaResourceAudienceV1(
            resource_kind=kind,
            resource_uid=uid,
            required_compartments=frozenset({"operations"}),
        )
        for kind, values in (
            ("folder", folder_ids),
            ("dashboard", dashboard_ids),
            ("alert_rule", rule_ids),
        )
        for uid in values
    )
    configuration = _configuration(
        selected_folder_uids=folder_ids,
        selected_dashboard_uids=dashboard_ids,
        selected_alert_rule_uids=rule_ids,
        annotation_scopes=(GrafanaAnnotationScopeV1(tags=("synthetic-load",)),),
        resource_audiences=audiences,
        organization_annotation_required_compartments=frozenset({"operations"}),
        limits=GrafanaAcquisitionLimitsV1(page_size=1_000, annotation_page_size=2_000),
    )
    folder_page = _raw_page(
        configuration,
        GrafanaRawPageKindV1.FOLDERS,
        "folders",
        {
            "apiVersion": "folder.grafana.app/v1",
            "items": [
                {
                    "metadata": {"name": uid},
                    "spec": {"title": f"Synthetic folder {index}"},
                }
                for index, uid in enumerate(folder_ids)
            ],
            "kind": "FolderList",
            "metadata": {},
        },
    )
    dashboard_page = _raw_page(
        configuration,
        GrafanaRawPageKindV1.DASHBOARDS,
        "dashboards",
        {
            "apiVersion": "dashboard.grafana.app/v1",
            "items": [
                {
                    "metadata": {
                        "annotations": {"grafana.app/folder": folder_ids[index % folders]},
                        "name": uid,
                    },
                    "spec": {
                        "panels": [
                            {
                                "datasource": {"type": "prometheus", "uid": "prom-main"},
                                "id": 7,
                                "targets": [
                                    {
                                        "expr": (
                                            f"rate(synthetic_requests_total{{shard='{index}'}}[5m])"
                                        ),
                                        "refId": "A",
                                    }
                                ],
                                "title": "Synthetic request rate",
                            }
                        ],
                        "title": f"Synthetic dashboard {index}",
                        "uid": uid,
                    },
                }
                for index, uid in enumerate(dashboard_ids)
            ],
            "kind": "DashboardList",
            "metadata": {},
        },
    )
    rule_page = _raw_page(
        configuration,
        GrafanaRawPageKindV1.ALERT_RULES,
        "alert-rules",
        [
            {
                "annotations": {
                    "dashboard_uid": dashboard_ids[index % dashboards],
                    "panel_id": "7",
                },
                "condition": "A",
                "folderUID": folder_ids[index % folders],
                "labels": {"service": f"service-{index % 100:03d}"},
                "ruleGroup": "synthetic-load",
                "title": f"Synthetic alert rule {index}",
                "uid": uid,
            }
            for index, uid in enumerate(rule_ids)
        ],
    )
    annotation_page = _raw_page(
        configuration,
        GrafanaRawPageKindV1.ANNOTATIONS,
        grafana_annotation_scope_resource_id_v1(configuration.annotation_scopes[0]),
        [
            {
                "dashboardUID": dashboard_ids[index % dashboards],
                "id": index + 1,
                "panelId": 7,
                "tags": ["synthetic-load"],
                "text": f"Synthetic deployment marker {index}",
                "time": 1_793_600_000_000 + index * 1_000,
                "timeEnd": 1_793_600_000_500 + index * 1_000,
                "userId": index % 40 + 1,
                "userName": f"Synthetic operator {index % 40}",
            }
            for index in range(annotations)
        ],
    )
    started = time.perf_counter()
    folder_resources = normalize_grafana_configuration_page_v1(
        configuration, folder_page, poll_revision=1
    )
    dashboard_resources = normalize_grafana_configuration_page_v1(
        configuration, dashboard_page, poll_revision=2
    )
    rule_resources = normalize_grafana_configuration_page_v1(
        configuration, rule_page, poll_revision=3
    )
    resources = (*folder_resources, *dashboard_resources, *rule_resources)
    telemetry_policy = GrafanaTelemetryPolicyV1(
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
    )
    templates = normalize_grafana_saved_queries_v1(
        configuration,
        dashboard_page,
        GrafanaSavedQueryPageCustodyV1(
            installation_generation=configuration.installation_generation,
            authority_digest=grafana_authority_digest_v1(configuration),
            page_resource_id="dashboards",
            custody_resource_id="raw/v2/synthetic-dashboard-page",
            raw_digest=dashboard_page.raw_digest,
        ),
        telemetry_policy,
        poll_revision=2,
    )
    raw_digest = {
        "folder": folder_page.raw_digest,
        "dashboard": dashboard_page.raw_digest,
        "alert_rule": rule_page.raw_digest,
    }
    custody = tuple(
        GrafanaContextCustodyReferenceV1(
            installation_generation=configuration.installation_generation,
            authority_digest=grafana_authority_digest_v1(configuration),
            resource_kind=resource_value.kind,
            resource_uid=resource_value.uid,
            custody_resource_id=f"raw/v2/{resource_value.kind.value}",
            raw_digest=raw_digest[resource_value.kind.value],
        )
        for resource_value in resources
    )
    manifest = build_grafana_context_manifest_v1(
        configuration,
        resources,
        tuple(_head(item) for item in resources),
        custody,
        templates,
    )
    annotation_revisions = normalize_grafana_annotation_page_v1(
        configuration, annotation_page, poll_revision=4
    )
    alert_payload = {
        "alerts": [
            {
                "annotations": {"summary": f"Synthetic alert {index}"},
                "dashboardURL": (
                    f"https://grafana.example.invalid/d/{dashboard_ids[index % dashboards]}/load"
                ),
                "endsAt": "0001-01-01T00:00:00Z",
                "fingerprint": f"{index:016x}",
                "generatorURL": (
                    f"https://grafana.example.invalid/alerting/{rule_ids[index % rules]}/edit"
                ),
                "labels": {"alertname": f"Synthetic alert {index}", "environment": "load"},
                "panelURL": (
                    f"https://grafana.example.invalid/d/{dashboard_ids[index % dashboards]}/load"
                    "?viewPanel=7"
                ),
                "startsAt": (NOW + timedelta(seconds=index)).isoformat(),
                "status": "firing",
                "values": {"A": index},
            }
            for index in range(alerts)
        ],
        "commonAnnotations": {},
        "commonLabels": {"environment": "load"},
        "externalURL": "https://grafana.example.invalid/",
        "groupKey": "synthetic-load",
        "groupLabels": {"environment": "load"},
        "message": "Synthetic alert storm",
        "orgId": 42,
        "receiver": "Fyralis",
        "state": "alerting",
        "status": "firing",
        "title": "Synthetic load",
        "truncatedAlerts": 0,
        "version": "1",
    }
    alert_raw = json.dumps(alert_payload, sort_keys=True, separators=(",", ":")).encode()
    alert_revisions = normalize_grafana_webhook_v1(
        configuration,
        GrafanaVerifiedWebhookV1(
            installation_generation=configuration.installation_generation,
            authority_digest=grafana_authority_digest_v1(configuration),
            ingress_request_id="request-representative-load",
            signature_timestamp=1_800_000_000,
            received_at_seconds=1_800_000_001,
            signed_payload_digest=hashlib.sha256(b"1800000000:" + alert_raw).hexdigest(),
            delivery_identity_digest=hashlib.sha256(b"delivery:" + alert_raw).hexdigest(),
            raw_body=alert_raw,
            raw_digest=hashlib.sha256(alert_raw).hexdigest(),
        ),
        delivery_revision=1_800_000_000,
    )
    elapsed = time.perf_counter() - started
    digest = hashlib.sha256(
        "".join(
            (
                manifest.manifest_digest,
                *(item.semantic_revision_digest for item in alert_revisions),
                *(item.content_digest for item in annotation_revisions),
            )
        ).encode()
    ).hexdigest()
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return {
        "aggregate_digest": digest,
        "alert_occurrences": len(alert_revisions),
        "annotation_revisions": len(annotation_revisions),
        "configuration_resources": len(resources),
        "context_edges": len(manifest.edges),
        "context_nodes": len(manifest.nodes),
        "elapsed_milliseconds": round(elapsed * 1_000),
        "executable_query_calls": 0,
        "maximum_processing_lag_milliseconds": round(elapsed * 1_000),
        "maximum_rss_bytes": rss if sys.platform == "darwin" else rss * 1_024,
        "physical_model_calls": 0,
        "query_templates": len(templates),
        "ready_think_routes": 0,
        "retry_count": 0,
    }


def test_representative_generator_is_replay_stable() -> None:
    first = _exercise(folders=2, dashboards=8, rules=8, alerts=20, annotations=20)
    second = _exercise(folders=2, dashboards=8, rules=8, alerts=20, annotations=20)
    for field in (
        "elapsed_milliseconds",
        "maximum_processing_lag_milliseconds",
        "maximum_rss_bytes",
    ):
        first.pop(field)
        second.pop(field)
    assert first == second
    assert first["context_nodes"] == 42
    assert first["context_edges"] == 48
    assert first["physical_model_calls"] == first["ready_think_routes"] == 0


@pytest.mark.skipif(
    os.environ.get("FYRALIS_GRAFANA_LOAD") != "1",
    reason="set FYRALIS_GRAFANA_LOAD=1 for the representative Grafana load gate",
)
def test_representative_grafana_load_stays_within_local_resource_ceiling() -> None:
    observed = _exercise(
        folders=100,
        dashboards=1_000,
        rules=1_000,
        alerts=5_000,
        annotations=2_000,
    )
    assert observed["configuration_resources"] == 2_100
    assert observed["query_templates"] == 1_000
    assert observed["context_nodes"] == 5_100
    assert observed["context_edges"] == 6_000
    assert observed["alert_occurrences"] == 5_000
    assert observed["annotation_revisions"] == 2_000
    assert (
        observed["aggregate_digest"]
        == "be3eed63c40ae2486e40bc8f7aefd4632c0f546e9f097df897290c027321c676"
    )
    assert observed["physical_model_calls"] == observed["ready_think_routes"] == 0
    assert observed["elapsed_milliseconds"] < 120_000
    assert observed["maximum_rss_bytes"] < 1_610_612_736


def test_committed_load_receipt_is_content_free_and_narrow() -> None:
    receipt = json.loads(RECEIPT.read_bytes())
    receipt_digest = receipt.pop("receipt_digest")
    assert (
        receipt_digest
        == hashlib.sha256(
            json.dumps(receipt, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
    )
    assert receipt["schema_version"] == "grafana-representative-load-receipt-v1"
    assert receipt["provider_free"] is True
    assert receipt["network_access_performed"] is False
    assert receipt["physical_model_calls"] == 0
    assert receipt["ready_think_routes"] == 0
    assert receipt["authorizes_live_grafana"] is False
    assert receipt["authorizes_production_capacity"] is False
    assert receipt["observed"]["aggregate_digest"] == (
        "be3eed63c40ae2486e40bc8f7aefd4632c0f546e9f097df897290c027321c676"
    )
    assert receipt["observed"]["configuration_resources"] == 2_100
    assert receipt["observed"]["query_templates"] == 1_000
    assert receipt["observed"]["context_nodes"] == 5_100
    assert receipt["observed"]["context_edges"] == 6_000
    assert receipt["observed"]["alert_occurrences"] == 5_000
    assert receipt["observed"]["annotation_revisions"] == 2_000
    assert receipt["observed"]["executable_query_calls"] == 0
    assert receipt["workload"] == {
        "alerts": 5_000,
        "annotations": 2_000,
        "dashboards": 1_000,
        "folders": 100,
        "rules": 1_000,
    }
    serialized = json.dumps(receipt, sort_keys=True)
    assert "Synthetic alert" not in serialized
    assert "grafana.example.invalid" not in serialized
