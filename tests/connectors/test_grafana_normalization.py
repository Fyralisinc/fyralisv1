from __future__ import annotations

import hashlib
from pathlib import Path

from fyralis.connectors.grafana import (
    GrafanaAlertRevisionDispositionV1,
    GrafanaAnnotationRevisionDispositionV1,
    GrafanaAnnotationScopeV1,
    GrafanaApiProfileV1,
    GrafanaInstallationConfigV1,
    GrafanaRawPageKindV1,
    GrafanaRawPageV1,
    GrafanaVerifiedWebhookV1,
    GrafanaWebhookConfigV1,
    classify_grafana_alert_revision_v1,
    classify_grafana_annotation_revision_v1,
    grafana_annotation_scope_resource_id_v1,
    grafana_authority_digest_v1,
    normalize_grafana_annotation_page_v1,
    normalize_grafana_configuration_page_v1,
    normalize_grafana_webhook_v1,
)
from fyralis.connectors.http import EnvironmentSecretReferenceV1

FIXTURES = Path(__file__).parent / "fixtures" / "grafana"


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
        selected_folder_uids=("folder-ops",),
        selected_dashboard_uids=("dashboard-checkout",),
        selected_alert_rule_uids=("rule-checkout-latency",),
        annotation_scopes=(GrafanaAnnotationScopeV1(dashboard_uid="dashboard-checkout"),),
        webhook=GrafanaWebhookConfigV1(
            enabled=True,
            signing_secret_reference=EnvironmentSecretReferenceV1(
                variable_name="FYRALIS_GRAFANA_WEBHOOK_SECRET"
            ),
        ),
    )


def _page(kind: GrafanaRawPageKindV1, resource_id: str, raw: bytes) -> GrafanaRawPageV1:
    return GrafanaRawPageV1(
        installation_generation=3,
        authority_digest=grafana_authority_digest_v1(_configuration()),
        kind=kind,
        resource_id=resource_id,
        item_count=1,
        raw_response=raw,
        raw_digest=hashlib.sha256(raw).hexdigest(),
        **(
            {
                "window_from_milliseconds": 1_793_699_000_000,
                "window_to_milliseconds": 1_793_701_000_000,
            }
            if kind is GrafanaRawPageKindV1.ANNOTATIONS
            else {}
        ),
    )


def _delivery(raw: bytes) -> GrafanaVerifiedWebhookV1:
    digest = hashlib.sha256(raw).hexdigest()
    return GrafanaVerifiedWebhookV1(
        installation_generation=3,
        authority_digest=grafana_authority_digest_v1(_configuration()),
        ingress_request_id=f"request-{digest[:8]}",
        signature_timestamp=1_800_000_000,
        received_at_seconds=1_800_000_001,
        signed_payload_digest=hashlib.sha256(b"1800000000:" + raw).hexdigest(),
        delivery_identity_digest=hashlib.sha256(b"delivery:" + raw).hexdigest(),
        raw_body=raw,
        raw_digest=digest,
    )


def test_default_webhook_normalizes_exact_occurrence_and_ignores_sampled_values() -> None:
    configuration = _configuration()
    raw = (FIXTURES / "normalization_v1" / "default_webhook.json").read_bytes()

    first = normalize_grafana_webhook_v1(
        configuration, _delivery(raw), delivery_revision=1_800_000_000
    )[0]
    changed_values = raw.replace(b'"B":44.2', b'"B":99.9').replace(
        b"?viewPanel=7", b"?viewPanel=7&to=1800000000"
    )
    repeat = normalize_grafana_webhook_v1(
        configuration, _delivery(changed_values), delivery_revision=1_800_000_001
    )[0]

    assert first.rule_uid == "rule-checkout-latency"
    assert first.starts_at == "2026-11-03T04:15:00Z"
    assert first.lifecycle == "firing"
    assert first.dashboard_uid == "dashboard-checkout"
    assert first.panel_id == 7
    assert first.content_digest == repeat.content_digest
    assert first.occurrence_id == repeat.occurrence_id
    assert (
        classify_grafana_alert_revision_v1(first, repeat)
        is GrafanaAlertRevisionDispositionV1.DUPLICATE
    )


def test_alert_revision_classification_is_terminal_and_conflict_safe() -> None:
    configuration = _configuration()
    raw = (FIXTURES / "normalization_v1" / "default_webhook.json").read_bytes()
    firing = normalize_grafana_webhook_v1(configuration, _delivery(raw), delivery_revision=10)[0]
    resolved = normalize_grafana_webhook_v1(
        configuration,
        _delivery(raw.replace(b'"status":"firing"', b'"status":"resolved"')),
        delivery_revision=11,
    )[0]
    delayed_firing = firing.model_copy(update={"delivery_revision": 12})
    conflict = normalize_grafana_webhook_v1(
        configuration,
        _delivery(
            raw.replace(
                b"Checkout latency exceeded the SLO", b"Checkout latency changed materially"
            )
        ),
        delivery_revision=10,
    )[0]

    assert classify_grafana_alert_revision_v1(firing, resolved).value == "advance"
    assert (
        classify_grafana_alert_revision_v1(resolved, delayed_firing)
        is GrafanaAlertRevisionDispositionV1.STALE
    )
    assert (
        classify_grafana_alert_revision_v1(firing, conflict)
        is GrafanaAlertRevisionDispositionV1.CONFLICT
    )


def test_annotation_content_and_poll_revision_are_separate() -> None:
    configuration = _configuration()
    raw = (FIXTURES / "normalization_v1" / "annotations.json").read_bytes()
    scope = configuration.annotation_scopes[0]
    page = _page(
        GrafanaRawPageKindV1.ANNOTATIONS,
        grafana_annotation_scope_resource_id_v1(scope),
        raw,
    )
    first = normalize_grafana_annotation_page_v1(configuration, page, poll_revision=7)[0]
    repeat = normalize_grafana_annotation_page_v1(configuration, page, poll_revision=8)[0]

    assert first.annotation_id == "501"
    assert first.dashboard_uid == "dashboard-checkout"
    assert first.content_digest == repeat.content_digest
    assert (
        classify_grafana_annotation_revision_v1(first, repeat)
        is GrafanaAnnotationRevisionDispositionV1.DUPLICATE
    )
    conflict = first.model_copy(update={"content_digest": "f" * 64})
    assert (
        classify_grafana_annotation_revision_v1(first, conflict)
        is GrafanaAnnotationRevisionDispositionV1.CONFLICT
    )


def test_configuration_normalization_emits_secret_free_stable_resources() -> None:
    configuration = _configuration()
    raw = (FIXTURES / "contracts_v1" / "alert_rules.json").read_bytes()
    page = _page(GrafanaRawPageKindV1.ALERT_RULES, "alert-rules", raw)

    resources = normalize_grafana_configuration_page_v1(configuration, page, poll_revision=4)

    selected = next(item for item in resources if item.uid == "rule-checkout-latency")
    assert selected.kind == "alert_rule"
    assert selected.folder_uid == "folder-ops"
    assert "data" not in selected.model_dump_json()
    assert "secret" not in selected.model_dump_json().lower()


def test_configuration_digest_ignores_transport_metadata_but_detects_semantic_change() -> None:
    configuration = _configuration()
    raw = (FIXTURES / "contracts_v1" / "dashboards_app_page_1.json").read_bytes()
    page = _page(GrafanaRawPageKindV1.DASHBOARDS, "dashboards", raw)
    baseline = normalize_grafana_configuration_page_v1(configuration, page, poll_revision=4)[0]
    volatile = raw.replace(
        b'"namespace":"default"',
        b'"namespace":"default","resourceVersion":"99"',
    )
    same = normalize_grafana_configuration_page_v1(
        configuration,
        _page(GrafanaRawPageKindV1.DASHBOARDS, "dashboards", volatile),
        poll_revision=5,
    )[0]
    changed = raw.replace(b"Checkout Overview", b"Checkout Operations")
    revision = normalize_grafana_configuration_page_v1(
        configuration,
        _page(GrafanaRawPageKindV1.DASHBOARDS, "dashboards", changed),
        poll_revision=5,
    )[0]

    assert baseline.content_digest == same.content_digest
    assert baseline.content_digest != revision.content_digest
