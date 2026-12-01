"""Grafana preview verifies exact selection, classifies real work and replays privately."""

import json
from urllib.parse import urlsplit

import pytest
from pydantic import SecretStr

from fyralis.app.source_connection_lifecycle import SourceSecretReferenceV1
from fyralis.app.source_onboarding_grafana import GrafanaMachineCredentialOperationsV1
from fyralis.app.source_onboarding_grafana_canary import GrafanaPreviewCanaryReceiptV1
from fyralis.app.source_onboarding_machine_recovery import MachineProviderArtifactStoreV1
from tests.app.test_figma_grafana_sdk_native_transport_postgres import HttpOpener
from tests.connectors.test_fireflies_governed_acquisition import NOW
from tests.connectors.test_grafana_raw_acquisition import _configuration


def fixture(monkeypatch, tmp_path, body_count=0, wrong=False):
    from fyralis.connectors import http

    config = _configuration().model_copy(update={"enabled": False})

    def responses(wrong=False):
        uid = "unselected" if wrong else "dashboard-checkout"
        body = (
            []
            if not body_count
            else [
                {
                    "id": 1,
                    "dashboardUID": "dashboard-checkout",
                    "text": "Native body",
                    "time": int(NOW.timestamp() * 1000) - 500,
                    "tags": [],
                }
            ]
        )
        return [
            (200, {}, b'{"database":"ok","version":"12.1.0"}'),
            (200, {}, b'{"id":42,"name":"Synthetic Operations"}'),
            (
                200,
                {},
                json.dumps(
                    {
                        "apiVersion": "dashboard.grafana.app/v1",
                        "kind": "Dashboard",
                        "metadata": {"name": uid},
                        "spec": {"title": "Selected checkout"},
                    }
                ).encode(),
            ),
            (200, {}, json.dumps(body).encode()),
        ]

    opener = HttpOpener(responses(wrong))
    monkeypatch.setattr(http, "build_opener", lambda *args: opener)
    artifacts = MachineProviderArtifactStoreV1(
        disabled_path=tmp_path / "disabled.json",
        enabled_path=tmp_path / "enabled.json",
        canary_path=tmp_path / "canary.json",
    )
    artifacts.write_disabled(config)
    enabled = []

    def create():
        return GrafanaMachineCredentialOperationsV1(
            tenant_id=config.tenant_id,
            source_instance_id=config.source_instance_id,
            connector_installation_id=config.connector_installation_id,
            installation_generation=config.installation_generation,
            credential_variable_name=config.credential_reference.variable_name,
            webhook_signing_secret_variable_name="TEST_GRAFANA_WEBHOOK",
            resolve_secret=lambda reference: SecretStr("synthetic-token"),
            write_disabled=artifacts.write_disabled,
            write_enabled=lambda value: (enabled.append(value), artifacts.write_enabled(value)),
            load_disabled=lambda: config,
            load_canary=lambda: artifacts.load_canary(GrafanaPreviewCanaryReceiptV1),
            persist_canary=artifacts.write_canary,
            canary_directory=tmp_path / "preview",
            now=lambda: NOW,
        )

    ops = create()
    reference = SourceSecretReferenceV1(secret_id="secret://synthetic/token")
    scopes = ("dashboard:dashboard-checkout",)
    values = {"base_url": config.base_url}
    ops.recover(reference, values, "org:42", scopes, None)
    return ops, reference, scopes, opener, artifacts, enabled, create, values, responses


@pytest.mark.parametrize("body_count", (0, 1))
def test_grafana_canary_reads_exact_selected_uid_and_counts_actual_work(
    monkeypatch, tmp_path, body_count
):
    ops, reference, scopes, opener, artifacts, enabled, create, values, *_ = fixture(
        monkeypatch, tmp_path, body_count
    )
    assert ops.run_canary(reference, "org:42", scopes, 2) == body_count
    assert any(
        urlsplit(url).path.endswith("/dashboards/dashboard-checkout")
        for method, url in opener.requests
    )
    receipt = artifacts.load_canary(GrafanaPreviewCanaryReceiptV1)
    assert receipt.item_count == body_count and not receipt.canonical_eligible
    assert ("Configuration-only" in ops.preview_summary()) is (body_count == 0)
    assert len(opener.requests) == 4 and not enabled
    artifacts.write_canary(receipt.model_copy(update={"sample_title": "Substituted"}))
    wrong = create()
    wrong.recover(reference, values, "org:42", scopes, body_count)
    with pytest.raises(ValueError, match="fresh preview"):
        wrong.activate(reference, "org:42", scopes)
    assert not enabled
    artifacts.write_canary(receipt)
    restarted = create()
    restarted.recover(reference, values, "org:42", scopes, body_count)
    restarted.activate(reference, "org:42", scopes)
    assert enabled[-1].enabled and len(opener.requests) == 4


def test_grafana_substituted_resource_rejected_then_corrected_within_same_bound(
    monkeypatch, tmp_path
):
    ops, reference, scopes, opener, _artifacts, enabled, _create, _values, responses = fixture(
        monkeypatch, tmp_path, wrong=True
    )
    with pytest.raises(ValueError, match="substituted"):
        ops.run_canary(reference, "org:42", scopes, 2)
    assert not enabled
    opener.responses = responses()
    assert ops.run_canary(reference, "org:42", scopes, 2) == 0
    ops.activate(reference, "org:42", scopes)
    assert enabled[-1].enabled and len(opener.requests) == 8
