"""Managed Figma preview never uses production raw custody or accepts folder inventory as body."""

from datetime import UTC, datetime

import pytest
from pydantic import SecretStr

from fyralis.app.source_connection_lifecycle import SourceSecretReferenceV1
from fyralis.app.source_onboarding_figma import FigmaMachineCredentialOperationsV1
from fyralis.app.source_onboarding_figma_canary import FigmaPreviewCanaryReceiptV1
from fyralis.app.source_onboarding_machine_recovery import MachineProviderArtifactStoreV1
from fyralis.connectors import FigmaAuthorityV1, FigmaDiscoveredFolderV1, FigmaFolderDiscoveryV1
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore
from tests.app.test_figma_grafana_sdk_native_transport_postgres import HttpOpener
from tests.connectors.test_figma_native import FILE


def setup_ops(monkeypatch, tmp_path, folder=False, empty=False):
    from fyralis.app import source_onboarding_figma as source
    from fyralis.connectors.figma import native

    raw = (
        b'{"name":"Empty selected folder","files":[]}'
        if empty
        else b'{"name":"Selected folder","files":[{"key":"Child","name":"File",'
        b'"last_modified":"2026-11-16T00:00:00Z"}]}'
    )
    opener = HttpOpener(
        [(200, {}, raw if folder else FILE), (200, {}, raw if folder else FILE), (200, {}, FILE)]
    )
    monkeypatch.setattr(native, "build_opener", lambda *args: opener)
    monkeypatch.setattr(
        source,
        "discover_figma_folders_v1",
        lambda *args, **kwargs: FigmaFolderDiscoveryV1(
            folders=(FigmaDiscoveredFolderV1(folder_id="Folder", name="Selected folder"),)
        ),
    )
    disabled, enabled, canaries = [], [], []
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    artifacts = MachineProviderArtifactStoreV1(
        disabled_path=tmp_path / "disabled.json",
        enabled_path=tmp_path / "enabled.json",
        canary_path=tmp_path / "canary.json",
    )

    def create():
        return FigmaMachineCredentialOperationsV1(
            tenant_id="tenant-test",
            source_instance_id="figma:test",
            connector_installation_id="figma-private-canary",
            installation_generation=1,
            required_compartments=frozenset({"company"}),
            resolve_secret=lambda ref: SecretStr("synthetic-token"),
            write_disabled=lambda value: (disabled.append(value), artifacts.write_disabled(value)),
            write_enabled=lambda value: (enabled.append(value), artifacts.write_enabled(value)),
            objects=objects,
            broker=broker,
            operator_id="synthetic-operator",
            cycle_id="0" * 32,
            persist_canary=lambda value: (canaries.append(value), artifacts.write_canary(value)),
            load_disabled=lambda: artifacts.load_disabled(FigmaAuthorityV1),
            load_canary=lambda: artifacts.load_canary(FigmaPreviewCanaryReceiptV1),
            canary_directory=tmp_path / "preview",
            webhook_endpoint="https://fyralis.example/webhooks/figma",
            webhook_passcode_reference="secret://synthetic/passcode",
            resolve_webhook_passcode=lambda: SecretStr("synthetic-long-passcode"),
            resolve_projected_webhook_passcode=lambda: SecretStr("synthetic-long-passcode"),
            webhooks_enabled=False,
            now=lambda: datetime(2026, 11, 16, tzinfo=UTC),
        )

    ops = create()
    reference = SourceSecretReferenceV1(secret_id="secret://synthetic/token")
    values = {
        "token_kind": "personal_access_token",
        "credential_expires_on": "2027-01-01",
        "resource_urls": "https://figma.com/files/org/project/Folder"
        if folder
        else "https://figma.com/design/Selected/Name",
        "organization_authority_confirmed": "yes",
    }
    verified = ops.verify(reference, values)
    scope = ("project:Folder",) if folder else ("file:Selected",)
    ops.bind_scope(reference, verified.authority_reference, scope, values)
    return (
        ops,
        reference,
        verified.authority_reference,
        scope,
        objects,
        broker,
        opener,
        canaries,
        enabled,
        values,
        create,
        artifacts,
    )


def test_figma_managed_body_canary_must_not_publish_production_raw(monkeypatch, tmp_path):
    ops, reference, authority, scope, objects, broker, *_rest = setup_ops(monkeypatch, tmp_path)
    assert ops.run_canary(reference, authority, scope, 2) == 1
    assert broker.publish_count == objects.write_count == 0


def test_figma_managed_empty_folder_inventory_must_not_pass_as_file_body(monkeypatch, tmp_path):
    ops, reference, authority, scope, objects, broker, *_rest = setup_ops(
        monkeypatch, tmp_path, folder=True, empty=True
    )
    with pytest.raises(ValueError, match=r"file|body"):
        ops.run_canary(reference, authority, scope, 2)
    assert broker.publish_count == objects.write_count == 0


def test_figma_empty_folder_corrected_body_restart_and_tamper_remain_private(monkeypatch, tmp_path):
    (
        ops,
        reference,
        authority,
        scope,
        objects,
        broker,
        opener,
        canaries,
        enabled,
        values,
        create,
        artifacts,
    ) = setup_ops(monkeypatch, tmp_path, folder=True, empty=True)
    with pytest.raises(ValueError, match=r"file|body"):
        ops.run_canary(reference, authority, scope, 2)
    opener.responses = [
        (
            200,
            {},
            b'{"name":"Corrected folder","files":[{"key":"Child","name":"File",'
            b'"last_modified":"2026-11-16T00:00:00Z"}]}',
        ),
        (200, {}, FILE),
    ]
    assert ops.run_canary(reference, authority, scope, 2) == 1
    receipt = canaries[-1]
    assert receipt.sampled_file_key == "Child" and receipt.root_read.resource_id == "Folder"
    assert opener.requests[-1][1].endswith("/v1/files/Child")
    assert len(opener.requests) == 4
    assert broker.publish_count == objects.write_count == 0 and not enabled
    artifacts.write_canary(receipt.model_copy(update={"sampled_file_key": "Unapproved"}))
    wrong = create()
    wrong.recover(reference, values, authority, scope, 1)
    with pytest.raises(ValueError, match="fresh sample"):
        wrong.activate(reference, authority, scope)
    assert not enabled and len(opener.requests) == 4
    artifacts.write_canary(receipt)
    restarted = create()
    restarted.recover(reference, values, authority, scope, 1)
    restarted.activate(reference, authority, scope)
    assert enabled[-1].enabled and broker.publish_count == objects.write_count == 0
    assert len(opener.requests) == 4


def test_figma_private_onboarding_profile_needs_no_production_raw_transport(tmp_path):
    from fyralis.app.source_onboarding_machine_runtime import FigmaSourceOnboardingRuntimeConfigV1
    from fyralis.app.source_onboarding_runtime import SourceOnboardingRuntimeConfigV1

    source = FigmaSourceOnboardingRuntimeConfigV1(
        installation_generation=1,
        canary_item_limit=2,
        secret_namespace="fyralis",
        source_instance_id="figma:private-preview",
        connector_installation_id="figma-private-preview",
        secret_name="figma-token",
        secret_mount_root=(tmp_path / "mount").resolve(),
        artifact_directory=(tmp_path / "artifacts").resolve(),
        required_compartments=frozenset({"company"}),
        operator_id="operator",
        cycle_id="0123456789abcdef0123456789abcdef",
        webhook_secret_namespace="fyralis",
        webhook_secret_name="figma-webhook",
        webhook_secret_mount_root=(tmp_path / "webhook").resolve(),
    )
    profile = SourceOnboardingRuntimeConfigV1(
        tenant_id="tenant-synthetic",
        origin="https://fyralis.example",
        machine_sources=(source,),
    )
    assert profile.machine_raw_custody is None


def test_figma_cold_verified_folder_selection_reconstructs_only_on_explicit_bind(
    monkeypatch, tmp_path
):
    _ops, reference, authority, scope, objects, broker, opener, *_rest = setup_ops(
        monkeypatch, tmp_path, folder=True
    )
    values, create, artifacts = _rest[-3:]
    before = len(opener.requests)
    cold = create()
    cold.recover(reference, values, authority, (), None)
    assert len(opener.requests) == before
    with pytest.raises(ValueError, match="files or folders"):
        cold.bind_scope(reference, authority, ("unknown:Selected",), values)
    with pytest.raises(ValueError, match="authority changed"):
        cold.bind_scope(reference, "organization:other", scope, values)
    assert len(opener.requests) == before
    cold.bind_scope(reference, authority, scope, values)
    restored = artifacts.load_disabled(FigmaAuthorityV1)
    assert restored.project_ids == ("Folder",) and not restored.file_keys
    assert restored.selected_scopes == ("file_content:read", "folders:read")
    assert len(opener.requests) == before and objects.write_count == broker.publish_count == 0
