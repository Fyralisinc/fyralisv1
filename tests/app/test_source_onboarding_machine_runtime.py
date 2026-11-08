from __future__ import annotations

import base64
import json
from types import SimpleNamespace
from urllib.parse import urlencode

import pytest

from fyralis.app import source_onboarding_fireflies
from fyralis.app.source_connection_lifecycle import SourceConnectionLifecycleV1
from fyralis.app.source_oauth_state import MemorySourceOAuthStateStoreV1
from fyralis.app.source_onboarding_machine_runtime import (
    AshbySourceOnboardingRuntimeConfigV1,
    AwsSourceOnboardingRuntimeConfigV1,
    FigmaSourceOnboardingRuntimeConfigV1,
    FirefliesSourceOnboardingRuntimeConfigV1,
    GrafanaSourceOnboardingRuntimeConfigV1,
    HiBobSourceOnboardingRuntimeConfigV1,
    MachineOnboardingRawCustodyV1,
    MiroSourceOnboardingRuntimeConfigV1,
    compose_machine_source_onboarding_runtime_v1,
)


class LifecycleStore:
    def __init__(self) -> None:
        self.snapshot = None
        self.receipts = []
        self.oauth_states = MemorySourceOAuthStateStoreV1()

    def load(self, **_identity):  # type: ignore[no-untyped-def]
        if self.snapshot is None:
            return None
        return SourceConnectionLifecycleV1.restore(
            snapshot=self.snapshot,
            receipts=tuple(self.receipts),
            commit_transition=self.commit_transition,
        )

    def commit_transition(self, previous, successor, receipt):  # type: ignore[no-untyped-def]
        if self.snapshot is not None and self.snapshot != previous:
            raise ValueError("stale lifecycle")
        self.snapshot = successor
        self.receipts.append(receipt)

    def oauth_state_store(self, **_identity):  # type: ignore[no-untyped-def]
        return self.oauth_states


def _post(app, path: str, values):  # type: ignore[no-untyped-def]
    return app.handle(
        "POST",
        path,
        {
            "origin": "https://fyralis.example",
            "content-type": "application/x-www-form-urlencoded",
        },
        urlencode(values, doseq=True).encode(),
        csrf_token="csrf",
    )


def test_fireflies_runtime_composes_custody_artifacts_and_active_restart(
    monkeypatch, tmp_path
) -> None:  # type: ignore[no-untyped-def]
    class Client:
        def __init__(self, _configuration, credential):  # type: ignore[no-untyped-def]
            assert credential.secret.get_secret_value() == "provider-token"

        def discover_principal(self):  # type: ignore[no-untyped-def]
            return SimpleNamespace(user_id="user-1")

        def fetch_transcript_page(self, **_values):  # type: ignore[no-untyped-def]
            return SimpleNamespace(transcripts=("one",))

    monkeypatch.setattr(source_onboarding_fireflies, "FirefliesGraphQLClientV1", Client)
    mount = (tmp_path / "mount").resolve()
    mount.mkdir()
    artifact_directory = (tmp_path / "artifacts").resolve()
    config = FirefliesSourceOnboardingRuntimeConfigV1(
        source_instance_id="fireflies:test",
        connector_installation_id="fireflies-test",
        installation_generation=3,
        canary_item_limit=4,
        secret_namespace="fyralis",
        secret_name="fireflies-token",
        secret_mount_root=mount,
        artifact_directory=artifact_directory,
        credential_variable_name="FIREFLIES_API_KEY",
    )
    assert "provider-token" not in config.model_dump_json()
    store = LifecycleStore()

    def patch_secret(*, target, merge_patch):  # type: ignore[no-untyped-def]
        payload = json.loads(merge_patch)
        (mount / target.secret_key).write_bytes(
            base64.b64decode(payload["data"][target.secret_key])
        )

    custody = MachineOnboardingRawCustodyV1(
        objects=SimpleNamespace(), reader=SimpleNamespace(), broker=SimpleNamespace()
    )
    runtime = compose_machine_source_onboarding_runtime_v1(
        config,
        tenant_id="tenant-test",
        origin="https://fyralis.example",
        store=store,  # type: ignore[arg-type]
        raw_custody=custody,
        patch_secret=patch_secret,
    )
    common = [("csrf_token", "csrf"), ("generation", "3")]
    assert (
        _post(
            runtime.mounted_app,
            "/credentials",
            [
                *common,
                ("coverage_mode", "principal_accessible"),
                ("credential", "provider-token"),
            ],
        ).status
        == 303
    )
    assert (
        _post(
            runtime.mounted_app,
            "/selection",
            [*common, ("resource_id", "coverage:principal_accessible")],
        ).status
        == 303
    )
    assert _post(runtime.mounted_app, "/canary", common).status == 303
    assert _post(runtime.mounted_app, "/ready", common).status == 303
    assert _post(runtime.mounted_app, "/activate", common).status == 303

    for name in ("recovery.json", "disabled.json", "enabled.json"):
        path = artifact_directory / name
        assert path.stat().st_mode & 0o777 == 0o600
        assert b"provider-token" not in path.read_bytes()

    recovered = compose_machine_source_onboarding_runtime_v1(
        config,
        tenant_id="tenant-test",
        origin="https://fyralis.example",
        store=store,  # type: ignore[arg-type]
        raw_custody=custody,
        patch_secret=patch_secret,
    )
    assert (
        b"Fireflies connected"
        in recovered.mounted_app.handle("GET", "/", {}, b"", csrf_token="csrf").body
    )

    enabled = artifact_directory / "enabled.json"
    enabled.write_text((artifact_directory / "disabled.json").read_text())
    enabled.chmod(0o600)
    with pytest.raises(ValueError, match="enabled artifact differs"):
        compose_machine_source_onboarding_runtime_v1(
            config,
            tenant_id="tenant-test",
            origin="https://fyralis.example",
            store=store,  # type: ignore[arg-type]
            raw_custody=custody,
            patch_secret=patch_secret,
        )


def test_machine_runtime_rejects_aws_without_successor_generation(tmp_path) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(ValueError, match="succeed its canary"):
        AwsSourceOnboardingRuntimeConfigV1(
            source_instance_id="aws:test",
            connector_installation_id="aws-test",
            installation_generation=3,
            canary_generation=3,
            canary_item_limit=4,
            secret_namespace="fyralis",
            secret_name="aws-bootstrap",
            secret_mount_root=(tmp_path / "mount").resolve(),
            artifact_directory=(tmp_path / "artifacts").resolve(),
            required_compartments=frozenset({"company"}),
            native_credential_reference="secret-ref:aws/bootstrap",
            run_id="canary",
        )


def test_all_seven_machine_sources_have_a_concrete_runtime_composer(tmp_path) -> None:  # type: ignore[no-untyped-def]
    custody = MachineOnboardingRawCustodyV1(
        objects=SimpleNamespace(), reader=SimpleNamespace(), broker=SimpleNamespace()
    )
    common = {
        "installation_generation": 2,
        "canary_item_limit": 4,
        "secret_namespace": "fyralis",
        "secret_key": "credential",
    }
    source_configs = (
        FirefliesSourceOnboardingRuntimeConfigV1(
            **common,
            source_instance_id="fireflies:test",
            connector_installation_id="fireflies-test",
            secret_name="fireflies-token",
            secret_mount_root=(tmp_path / "fireflies-mount").resolve(),
            artifact_directory=(tmp_path / "fireflies-artifacts").resolve(),
            credential_variable_name="FIREFLIES_API_KEY",
        ),
        GrafanaSourceOnboardingRuntimeConfigV1(
            **common,
            source_instance_id="grafana:test",
            connector_installation_id="grafana-test",
            secret_name="grafana-token",
            secret_mount_root=(tmp_path / "grafana-mount").resolve(),
            artifact_directory=(tmp_path / "grafana-artifacts").resolve(),
            credential_variable_name="GRAFANA_TOKEN",
        ),
        AshbySourceOnboardingRuntimeConfigV1(
            **common,
            source_instance_id="ashby:test",
            connector_installation_id="ashby-test",
            secret_name="ashby-token",
            secret_mount_root=(tmp_path / "ashby-mount").resolve(),
            artifact_directory=(tmp_path / "ashby-artifacts").resolve(),
            required_compartments=frozenset({"company"}),
            operator_id="operator-1",
            cycle_id="0123456789abcdef0123456789abcdef",
        ),
        HiBobSourceOnboardingRuntimeConfigV1(
            **common,
            source_instance_id="hibob:test",
            connector_installation_id="hibob-test",
            secret_name="hibob-token",
            secret_mount_root=(tmp_path / "hibob-mount").resolve(),
            artifact_directory=(tmp_path / "hibob-artifacts").resolve(),
            required_compartments=frozenset({"company"}),
            native_credential_reference="secret-ref:hibob/token",
            run_id="canary",
        ),
        FigmaSourceOnboardingRuntimeConfigV1(
            **common,
            source_instance_id="figma:test",
            connector_installation_id="figma-test",
            secret_name="figma-token",
            secret_mount_root=(tmp_path / "figma-mount").resolve(),
            artifact_directory=(tmp_path / "figma-artifacts").resolve(),
            required_compartments=frozenset({"company"}),
            operator_id="operator-1",
            cycle_id="0123456789abcdef0123456789abcdef",
        ),
        MiroSourceOnboardingRuntimeConfigV1(
            **common,
            source_instance_id="miro:test",
            connector_installation_id="miro-test",
            secret_name="miro-token",
            secret_mount_root=(tmp_path / "miro-mount").resolve(),
            artifact_directory=(tmp_path / "miro-artifacts").resolve(),
            required_compartments=frozenset({"company"}),
            native_credential_reference="secret-ref:miro/token",
            run_id="canary",
            oauth_client_id="miro-client",
            oauth_client_secret_reference={"variable_name": "MIRO_CLIENT_SECRET"},
        ),
        AwsSourceOnboardingRuntimeConfigV1(
            **common,
            source_instance_id="aws:test",
            connector_installation_id="aws-test",
            secret_name="aws-token",
            secret_mount_root=(tmp_path / "aws-mount").resolve(),
            artifact_directory=(tmp_path / "aws-artifacts").resolve(),
            required_compartments=frozenset({"company"}),
            canary_generation=1,
            native_credential_reference="secret-ref:aws/bootstrap",
            run_id="canary",
        ),
    )
    for config in source_configs:
        config.secret_mount_root.mkdir()
        (config.secret_mount_root / config.secret_key).write_text("projected")
        store = LifecycleStore()
        runtime = compose_machine_source_onboarding_runtime_v1(
            config,
            tenant_id="tenant-test",
            origin="https://fyralis.example",
            store=store,  # type: ignore[arg-type]
            raw_custody=custody,
            patch_secret=lambda **_values: None,
            aws_sdk=SimpleNamespace(),  # used only after AWS credential submission
            environment={"MIRO_CLIENT_SECRET": "miro-secret"},
        )
        assert runtime.binding.lifecycle.snapshot.connector_installation_id == (
            config.connector_installation_id
        )
