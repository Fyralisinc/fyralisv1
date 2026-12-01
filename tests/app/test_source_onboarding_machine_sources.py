from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any, cast

import pytest
from pydantic import SecretStr

from fyralis.app import (
    source_onboarding_aws,
    source_onboarding_figma,
    source_onboarding_fireflies,
    source_onboarding_grafana,
    source_onboarding_miro,
)
from fyralis.app.source_connection_lifecycle import SourceSecretReferenceV1
from fyralis.app.source_onboarding_aws import AwsMachineCredentialOperationsV1
from fyralis.app.source_onboarding_figma import FigmaMachineCredentialOperationsV1
from fyralis.app.source_onboarding_fireflies import FirefliesMachineCredentialOperationsV1
from fyralis.app.source_onboarding_grafana import GrafanaMachineCredentialOperationsV1
from fyralis.app.source_onboarding_miro import MiroMachineCredentialOperationsV1
from fyralis.connectors import (
    FigmaDiscoveredFolderV1,
    FigmaFolderDiscoveryV1,
    GrafanaApiProfileV1,
    GrafanaServerIdentityV1,
)

REFERENCE = SourceSecretReferenceV1(secret_id="secret://kubernetes/test/source/credential")


def test_fireflies_native_operations_verify_bind_canary_and_activate(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    now = datetime(2026, 11, 7, 12, tzinfo=UTC)
    reads: list[dict[str, object]] = []

    import hashlib

    from fyralis.connectors.fireflies import (
        FirefliesTranscriptHydrationV1,
        FirefliesTranscriptPageV1,
        FirefliesTranscriptReferenceV1,
        fireflies_transcript_query_digest_v1,
    )
    from tests.connectors.test_fireflies_governed_acquisition import _fixture

    class Client:
        def __init__(self, configuration, credential):
            self.configuration = configuration
            assert configuration.enabled
            assert credential.secret.get_secret_value() == "token"

        def discover_principal(self):
            return SimpleNamespace(user_id="user-1")

        def fetch_transcript_page(self, **values):
            reads.append(values)
            raw = (
                b'{"data":{"transcripts":[{"id":"a","date":1793214000000},'
                b'{"id":"b","date":1793214000000}]}}'
            )
            return FirefliesTranscriptPageV1(
                installation_generation=1,
                from_date=values["from_date"],
                to_date=values["to_date"],
                request_skip=0,
                next_skip=None,
                complete=True,
                transcripts=(
                    FirefliesTranscriptReferenceV1(
                        transcript_id="a", created_at_milliseconds=1793214000000
                    ),
                    FirefliesTranscriptReferenceV1(
                        transcript_id="b", created_at_milliseconds=1793214000000
                    ),
                ),
                raw_response=raw,
                raw_digest=hashlib.sha256(raw).hexdigest(),
            )

        def hydrate_transcript(self, reference):
            body = json.loads(_fixture("transcript_full.json"))
            body["data"]["transcript"]["id"] = reference.transcript_id
            raw = json.dumps(body).encode()
            return FirefliesTranscriptHydrationV1(
                installation_generation=1,
                transcript_id=reference.transcript_id,
                discovered_created_at_milliseconds=reference.created_at_milliseconds,
                query_digest=fireflies_transcript_query_digest_v1(),
                variables={"transcriptId": reference.transcript_id},
                provider_response=raw,
                provider_response_digest=hashlib.sha256(raw).hexdigest(),
            )

    monkeypatch.setattr(source_onboarding_fireflies, "FirefliesGraphQLClientV1", Client)
    disabled = []
    enabled = []
    operations = FirefliesMachineCredentialOperationsV1(
        tenant_id="tenant-test",
        source_instance_id="fireflies:test",
        connector_installation_id="fireflies-install",
        installation_generation=1,
        credential_variable_name="FIREFLIES_API_KEY",
        webhook_signing_secret_variable_name="FIREFLIES_WEBHOOK_SIGNING_SECRET",
        webhook_resend_on_change=True,
        resolve_secret=lambda _reference: SecretStr("token"),
        write_disabled=disabled.append,
        write_enabled=enabled.append,
        now=lambda: now,
    )
    values = {
        "coverage_mode": "principal_accessible",
    }
    result = operations.verify(REFERENCE, values)
    scope = tuple(item.scope_id for item in result.scopes)
    operations.bind_scope(REFERENCE, result.authority_reference, scope, values)
    assert operations.run_canary(REFERENCE, result.authority_reference, scope, 4) == 1
    assert reads == [{"from_date": now - timedelta(days=30), "to_date": now, "skip": 0}]
    operations.activate(REFERENCE, result.authority_reference, scope)
    operations.disconnect(REFERENCE, result.authority_reference, scope)
    assert len(disabled) == len(enabled) == 1
    assert not disabled[0].enabled and enabled[0].enabled
    assert enabled[0].webhook_enabled is True
    assert enabled[0].webhook_resend_on_change is True


def test_grafana_native_operations_verify_explicit_subset_canary_and_activate(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    class Client:
        def __init__(self, configuration, credential):  # type: ignore[no-untyped-def]
            self.configuration = configuration
            assert configuration.enabled
            assert credential.secret.get_secret_value() == "token"

        @classmethod
        def discover_installation(cls, *, base_url, credential):  # type: ignore[no-untyped-def]
            assert base_url == "https://grafana.example"
            assert credential.secret.get_secret_value() == "token"
            return (
                GrafanaServerIdentityV1(
                    version="13.4.0",
                    organization_id=9,
                    organization_name="Example",
                    major_version=13,
                    api_profile=GrafanaApiProfileV1.APP_PLATFORM_V1,
                ),
                "stacks-9",
            )

        def discover_resources(self):  # type: ignore[no-untyped-def]
            return SimpleNamespace(
                server=SimpleNamespace(organization_id=9),
                folders=(SimpleNamespace(uid="folder-1", title="Ops"),),
                dashboards=(SimpleNamespace(uid="dash-1", title="Overview"),),
                alert_rules=(),
            )

        def verify_installation(self):
            return GrafanaServerIdentityV1(
                version="13.4.0",
                organization_id=9,
                organization_name="Example",
                major_version=13,
                api_profile=GrafanaApiProfileV1.APP_PLATFORM_V1,
            )

        def fetch_selected_resource_page(self, *, kind, uid):
            import hashlib

            from fyralis.connectors.grafana import GrafanaRawPageV1, grafana_authority_digest_v1

            raw = json.dumps(
                {"metadata": {"name": uid}, "spec": {"title": "Selected overview"}}
            ).encode()
            return GrafanaRawPageV1(
                installation_generation=1,
                authority_digest=grafana_authority_digest_v1(self.configuration),
                kind=kind,
                resource_id=f"{kind.value}:{uid}",
                item_count=1,
                raw_response=raw,
                raw_digest=hashlib.sha256(raw).hexdigest(),
            )

        def fetch_annotation_page(self, scope, *, from_milliseconds, to_milliseconds):
            import hashlib

            from fyralis.connectors.grafana import (
                GrafanaRawPageKindV1,
                GrafanaRawPageV1,
                grafana_annotation_scope_resource_id_v1,
                grafana_authority_digest_v1,
            )

            raw = b"[]"
            return GrafanaRawPageV1(
                installation_generation=1,
                authority_digest=grafana_authority_digest_v1(self.configuration),
                kind=GrafanaRawPageKindV1.ANNOTATIONS,
                resource_id=grafana_annotation_scope_resource_id_v1(scope),
                window_from_milliseconds=from_milliseconds,
                window_to_milliseconds=to_milliseconds,
                item_count=0,
                raw_response=raw,
                raw_digest=hashlib.sha256(raw).hexdigest(),
            )

    monkeypatch.setattr(source_onboarding_grafana, "GrafanaReadOnlyClientV1", Client)
    disabled = []
    enabled = []
    operations = GrafanaMachineCredentialOperationsV1(
        tenant_id="tenant-test",
        source_instance_id="grafana:test",
        connector_installation_id="grafana-install",
        installation_generation=1,
        credential_variable_name="GRAFANA_TOKEN",
        webhook_signing_secret_variable_name="GRAFANA_WEBHOOK_SIGNING_SECRET",
        resolve_secret=lambda _reference: SecretStr("token"),
        write_disabled=disabled.append,
        write_enabled=enabled.append,
    )
    values = {
        "base_url": "https://grafana.example",
    }
    result = operations.verify(REFERENCE, values)
    scope = ("dashboard:dash-1",)
    operations.bind_scope(REFERENCE, result.authority_reference, scope, values)
    assert operations.run_canary(REFERENCE, result.authority_reference, scope, 2) == 0
    operations.activate(REFERENCE, result.authority_reference, scope)
    operations.disconnect(REFERENCE, result.authority_reference, scope)
    assert disabled[0].expected_organization_name == "Example"
    assert disabled[0].expected_major_version == 13
    assert disabled[0].api_namespace == "stacks-9"
    assert disabled[0].selected_dashboard_uids == ("dash-1",)
    assert tuple(scope.dashboard_uid for scope in disabled[0].annotation_scopes) == ("dash-1",)
    assert disabled[0].webhook.enabled is True
    assert len(enabled[0].resource_audiences) == 1
    assert enabled[0].resource_audiences[0].resource_kind == "dashboard"
    assert enabled[0].resource_audiences[0].resource_uid == "dash-1"
    assert enabled[0].resource_audiences[0].required_compartments == frozenset(
        {"grafana.organization:9"}
    )
    assert enabled[0].enabled


def test_ashby_operation_requires_attestation_read_and_custodied_canary(tmp_path, monkeypatch):
    from tests.app.test_hr_source_preview import verify_private_hr_source_ops

    verify_private_hr_source_ops("ashby", tmp_path, monkeypatch)


def test_hibob_operation_verifies_metadata_and_custodies_selected_people(tmp_path, monkeypatch):
    from tests.app.test_hr_source_preview import verify_private_hr_source_ops

    verify_private_hr_source_ops("hibob", tmp_path, monkeypatch)


def test_figma_operation_verifies_exact_root_and_custodies_canary(
    monkeypatch, webhooks_enabled
) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(
        source_onboarding_figma,
        "FigmaWebhookClientV1",
        lambda *_args, **_kwargs: SimpleNamespace(
            ensure_paused=lambda authority, **_kwargs: (
                SimpleNamespace(webhook_id=f"webhook-{authority.file_keys[0]}"),
            ),
            activate=lambda _authority, **_kwargs: None,
            delete=lambda _authority, **_kwargs: None,
        ),
    )
    from fyralis.connectors.figma import decode_page
    from tests.connectors.test_figma_native import FILE

    monkeypatch.setattr(
        source_onboarding_figma,
        "FigmaClientV1",
        lambda authority, _loader: SimpleNamespace(
            read=lambda read: decode_page(authority, read, FILE)
        ),
    )
    disabled, enabled = [], []
    projected_passcode = ["stale-passcode-value"]
    operations = FigmaMachineCredentialOperationsV1(
        tenant_id="tenant-test",
        source_instance_id="figma:test",
        connector_installation_id="figma-install",
        installation_generation=1,
        required_compartments=frozenset({"company"}),
        webhooks_enabled=webhooks_enabled,
        resolve_secret=lambda _reference: SecretStr("token"),
        write_disabled=disabled.append,
        write_enabled=enabled.append,
        objects=cast(Any, object()),
        broker=cast(Any, object()),
        operator_id="operator-1",
        cycle_id="0123456789abcdef0123456789abcdef",
        persist_canary=lambda _receipt: None,
        webhook_endpoint="https://fyralis.example/webhooks/figma",
        webhook_passcode_reference="secret://kubernetes/fyralis/figma-webhook/passcode",
        resolve_webhook_passcode=lambda: SecretStr("passcode-long-enough"),
        resolve_projected_webhook_passcode=lambda: SecretStr(projected_passcode[0]),
    )
    values = {
        "token_kind": "personal_access_token",
        "credential_expires_on": "2027-01-01",
        "resource_urls": "https://www.figma.com/design/file-1/Atlas-Launch",
        "organization_authority_confirmed": "yes",
    }
    result = operations.verify(REFERENCE, values)
    assert result.authority_reference == "organization:tenant-test"
    scopes = ("file:file-1",)
    operations.bind_scope(REFERENCE, result.authority_reference, scopes, values)
    assert operations.run_canary(REFERENCE, result.authority_reference, scopes, 10) == 1
    if webhooks_enabled:
        with pytest.raises(ValueError, match="projection is not ready"):
            operations.activate(REFERENCE, result.authority_reference, scopes)
        projected_passcode[0] = "passcode-long-enough"
    operations.activate(REFERENCE, result.authority_reference, scopes)
    operations.disconnect(REFERENCE, result.authority_reference, scopes)
    assert not disabled[0].enabled and enabled[0].enabled
    assert bool(disabled[0].webhook_ids) is webhooks_enabled


def test_figma_operation_parses_folder_url_and_requires_explicit_authority(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    observed = []
    monkeypatch.setattr(
        source_onboarding_figma,
        "discover_figma_folders_v1",
        lambda *_args, **_kwargs: FigmaFolderDiscoveryV1(
            folders=(
                FigmaDiscoveredFolderV1(
                    folder_id="folder-9",
                    name="Release readiness",
                ),
            )
        ),
    )
    monkeypatch.setattr(
        source_onboarding_figma,
        "FigmaClientV1",
        lambda authority, _loader: SimpleNamespace(
            read=lambda read: observed.append((authority, read)) or SimpleNamespace()
        ),
    )
    operations = FigmaMachineCredentialOperationsV1(
        tenant_id="tenant-test",
        source_instance_id="figma:test",
        connector_installation_id="figma-install",
        installation_generation=1,
        required_compartments=frozenset({"company"}),
        resolve_secret=lambda _reference: SecretStr("token"),
        write_disabled=lambda _authority: None,
        write_enabled=lambda _authority: None,
        objects=cast(Any, object()),
        broker=cast(Any, object()),
        operator_id="operator-1",
        cycle_id="0123456789abcdef0123456789abcdef",
        webhook_endpoint="https://fyralis.example/webhooks/figma",
        webhook_passcode_reference="secret://kubernetes/fyralis/figma-webhook/passcode",
        resolve_webhook_passcode=lambda: SecretStr("passcode-long-enough"),
        resolve_projected_webhook_passcode=lambda: SecretStr("passcode-long-enough"),
    )
    values = {
        "token_kind": "plan_access_token",
        "credential_expires_on": "2027-01-01",
        "resource_urls": "https://figma.com/files/123/team/456/project/folder-9",
        "organization_authority_confirmed": "yes",
    }
    result = operations.verify(REFERENCE, values)
    assert tuple(scope.scope_id for scope in result.scopes) == ("project:folder-9",)
    authority, read = observed[0]
    assert authority.organization_attestation_reference == (
        "attestation:source-onboarding/operator-1"
    )
    assert read.kind == "project" and read.resource_id == "folder-9"

    with pytest.raises(ValueError, match="authority must be confirmed"):
        operations.verify(
            REFERENCE,
            {
                "token_kind": "plan_access_token",
                "credential_expires_on": "2027-01-01",
                "resource_urls": "https://figma.com/design/file-1/Atlas",
                "organization_authority_confirmed": "no",
            },
        )


def test_miro_operation_discovers_board_and_runs_full_custodied_canary(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(
        source_onboarding_miro,
        "MiroReadOnlyClientV1",
        lambda *_args, **_kwargs: SimpleNamespace(read=lambda checkpoint: checkpoint.kind.encode()),
    )

    def replay(_authority, checkpoint, _raw, **_kwargs):  # type: ignore[no-untyped-def]
        kind = "discovery" if checkpoint.kind == "context" else "done"
        successor = checkpoint.model_copy(update={"kind": kind, "page_number": 1})
        ids = ("board-1", "board-2") if checkpoint.kind == "discovery" else ()
        return SimpleNamespace(checkpoint=successor, control=SimpleNamespace(resource_ids=ids))

    monkeypatch.setattr(source_onboarding_miro, "replay_control", replay)
    monkeypatch.setattr(
        source_onboarding_miro,
        "run_canary",
        lambda *_args, **_kwargs: SimpleNamespace(raw_digests=("a", "b", "c", "d")),
    )
    monkeypatch.setattr(
        source_onboarding_miro,
        "activate",
        lambda authority, _receipt, **_kwargs: authority.model_copy(
            update={"enabled": True, "maximum_pages": _kwargs["production_maximum_pages"]}
        ),
    )
    disabled, enabled = [], []
    revoked = []
    operations = MiroMachineCredentialOperationsV1(
        tenant_id="tenant-test",
        source_instance_id="miro:test",
        connector_installation_id="miro-install",
        installation_generation=1,
        native_credential_reference="secret-ref:miro/token",
        required_compartments=frozenset({"company"}),
        resolve_secret=lambda _reference: SecretStr(
            json.dumps(
                {
                    "access_token": "token",
                    "expires_in": 3600,
                    "refresh_token": "refresh",
                    "schema_version": "miro-oauth-token-bundle-v1",
                    "token_type": "Bearer",
                }
            )
        ),
        write_disabled=disabled.append,
        write_enabled=enabled.append,
        objects=cast(Any, object()),
        reader=cast(Any, object()),
        broker=cast(Any, object()),
        run_id="canary",
        persist_canary=lambda _receipt: None,
        revoke_credential=lambda bundle: revoked.append(
            source_onboarding_miro.miro_access_token_from_bundle(bundle).get_secret_value()
        ),
    )
    values = {"team_id": "team-1", "user_id": "user-1"}
    result = operations.verify(REFERENCE, values)
    scopes = ("board:board-1", "board:board-2")
    operations.bind_scope(REFERENCE, result.authority_reference, scopes, values)
    assert operations.run_canary(REFERENCE, result.authority_reference, scopes, 10) == 4
    operations.activate(REFERENCE, result.authority_reference, scopes)
    operations.disconnect(REFERENCE, result.authority_reference, scopes)
    assert not disabled[0].enabled and enabled[0].enabled
    assert disabled[0].selected_board_ids == ("board-1", "board-2")
    assert disabled[0].maximum_pages == 30
    assert enabled[0].maximum_pages == 30
    assert revoked == ["token"]


def test_aws_requires_lifecycle_to_target_successor_generation() -> None:
    kwargs = {
        "tenant_id": "tenant-test",
        "source_instance_id": "aws:test",
        "connector_installation_id": "aws-install",
        "canary_generation": 3,
        "lifecycle_generation": 3,
        "native_credential_reference": "secret-ref:aws/bootstrap",
        "required_compartments": frozenset({"company"}),
        "resolve_bootstrap": lambda _reference: cast(Any, object()),
        "sdk": cast(Any, object()),
        "write_disabled": lambda _authority: None,
        "write_enabled": lambda _authority: None,
        "objects": cast(Any, object()),
        "reader": cast(Any, object()),
        "broker": cast(Any, object()),
        "run_id": "canary",
    }
    with pytest.raises(ValueError, match="generation after its disabled canary"):
        AwsMachineCredentialOperationsV1(**kwargs)


def test_aws_activation_persists_exact_successor_generation(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    client = SimpleNamespace(
        authority_digest="digest", enabled_regions=lambda: ("us-east-1", "us-west-2")
    )
    step = SimpleNamespace(control=SimpleNamespace(resources=("one", "two")))
    monkeypatch.setattr(
        source_onboarding_aws.AwsReadOnlyClientV1,
        "assume_role",
        lambda *_args, **_kwargs: client,
    )
    monkeypatch.setattr(source_onboarding_aws, "capture_next", lambda *_args, **_kwargs: step)
    monkeypatch.setattr(
        source_onboarding_aws,
        "activate_after_canary",
        lambda authority, _step: authority.model_copy(
            update={"enabled": True, "installation_generation": 4}
        ),
    )
    disabled = []
    enabled = []
    operations = AwsMachineCredentialOperationsV1(
        tenant_id="tenant-test",
        source_instance_id="aws:test",
        connector_installation_id="aws-install",
        canary_generation=3,
        lifecycle_generation=4,
        native_credential_reference="secret-ref:aws/bootstrap",
        required_compartments=frozenset({"company"}),
        resolve_bootstrap=lambda _reference: cast(Any, object()),
        sdk=cast(Any, object()),
        write_disabled=disabled.append,
        write_enabled=enabled.append,
        objects=cast(Any, object()),
        reader=cast(Any, object()),
        broker=cast(Any, object()),
        run_id="canary",
        persist_canary_step=lambda _step: None,
    )
    values = {"role_arn": "arn:aws:iam::123456789012:role/FyralisRead"}
    result = operations.verify(REFERENCE, values)
    assert tuple(item.scope_id for item in result.scopes) == (
        "region:us-east-1",
        "region:us-west-2",
        "type:ec2:instance",
        "type:lambda:function",
        "type:rds:db",
    )
    scopes = ("region:us-east-1", "type:ec2:instance")
    operations.bind_scope(REFERENCE, result.authority_reference, scopes, values)
    assert operations.run_canary(REFERENCE, result.authority_reference, scopes, 5) == 2
    operations.activate(REFERENCE, result.authority_reference, scopes)
    operations.disconnect(REFERENCE, result.authority_reference, scopes)
    assert disabled[0].installation_generation == 3 and not disabled[0].enabled
    assert enabled[0].installation_generation == 4 and enabled[0].enabled
