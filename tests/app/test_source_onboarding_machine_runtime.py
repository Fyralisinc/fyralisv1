from __future__ import annotations

import base64
import hashlib
import json
from collections.abc import Callable
from io import BytesIO
from types import SimpleNamespace
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest
from psycopg import Connection

from fyralis.app import source_onboarding_fireflies, source_onboarding_miro
from fyralis.app.source_connection_lifecycle import SourceConnectionLifecycleV1
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_credential_versions import SourceCredentialVersionError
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


class MemoryCredentialVersions:
    """Digest-only projection fixture retained across runtime reconstruction."""

    def __init__(self):
        self.row = None

    def stage_projection(self, credential, *, now, provider_expires_at, **expected):
        assert all(value is None for value in expected.values())
        digest = hashlib.sha256(credential.get_secret_value().encode()).hexdigest()
        if self.row is not None and self.row.state in {"pending_projection", "active"}:
            if self.row.credential_digest == digest:
                return self.row
            if self.row.state == "pending_projection":
                raise SourceCredentialVersionError("unresolved credential projection")
        self.row = SimpleNamespace(
            credential_version=1 if self.row is None else self.row.credential_version + 1,
            credential_digest=digest,
            state="pending_projection",
            provider_expires_at=provider_expires_at,
        )
        return self.row

    def confirm_mounted_projection(self, credential, *, now):
        digest = hashlib.sha256(credential.get_secret_value().encode()).hexdigest()
        if self.row is None or self.row.state not in {"pending_projection", "active"}:
            raise SourceCredentialVersionError("projection unavailable")
        if self.row.credential_digest != digest:
            raise SourceCredentialVersionError("projection digest does not match")
        self.row.state = "active"
        return self.row

    def active(self):
        return self.row if self.row is not None and self.row.state == "active" else None

    def pending(self):
        return self.row if self.row is not None and self.row.state == "pending_projection" else None

    def require_reconnect(self, credential_version, *, now):
        assert self.row is not None and self.row.credential_version == credential_version
        self.row.state = "reconnect_required"


class LifecycleStore:
    def __init__(self) -> None:
        self.snapshot = None
        self.receipts = []
        self.oauth_states = MemorySourceOAuthStateStoreV1()
        self.credential_versions = {}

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

    def latest_generation(self, *, minimum_generation, **_identity):
        return (
            minimum_generation if self.snapshot is None else self.snapshot.installation_generation
        )

    def oauth_state_store(self, **_identity):  # type: ignore[no-untyped-def]
        return self.oauth_states

    def credential_version_store(self, **_identity):  # type: ignore[no-untyped-def]
        key = tuple(sorted(_identity.items()))
        return self.credential_versions.setdefault(key, MemoryCredentialVersions())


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
            assert credential.secret.get_secret_value() == "provider-token"

        def discover_principal(self):
            return SimpleNamespace(user_id="user-1")

        def fetch_transcript_page(self, **values):
            raw = (
                b'{"data":{"transcripts":[{"id":"a","date":1793214000000},'
                b'{"id":"b","date":1793214000000}]}}'
            )
            return FirefliesTranscriptPageV1(
                installation_generation=self.configuration.installation_generation,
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
                installation_generation=self.configuration.installation_generation,
                transcript_id=reference.transcript_id,
                discovered_created_at_milliseconds=reference.created_at_milliseconds,
                query_digest=fireflies_transcript_query_digest_v1(),
                variables={"transcriptId": reference.transcript_id},
                provider_response=raw,
                provider_response_digest=hashlib.sha256(raw).hexdigest(),
            )

    monkeypatch.setattr(source_onboarding_fireflies, "FirefliesGraphQLClientV1", Client)
    mount = (tmp_path / "mount").resolve()
    mount.mkdir()
    webhook_mount = (tmp_path / "webhook-mount").resolve()
    webhook_mount.mkdir()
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
        webhook_signing_secret_variable_name="FIREFLIES_WEBHOOK_SIGNING_SECRET",
        webhook_secret_namespace="fyralis",
        webhook_secret_name="fireflies-webhook",
        webhook_secret_mount_root=webhook_mount,
    )
    assert "provider-token" not in config.model_dump_json()
    store = LifecycleStore()

    def patch_secret(*, target, merge_patch):  # type: ignore[no-untyped-def]
        payload = json.loads(merge_patch)
        root = webhook_mount if target.secret_name == "fireflies-webhook" else mount
        (root / target.secret_key).write_bytes(base64.b64decode(payload["data"][target.secret_key]))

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
    setup_page = runtime.mounted_app.handle("GET", "/", {}, b"", csrf_token="csrf")
    assert b"https://fyralis.example/webhooks/fireflies" in setup_page.body
    assert b"Open webhook instructions" in setup_page.body
    common = [("csrf_token", "csrf"), ("generation", "3")]
    assert (
        _post(
            runtime.mounted_app,
            "/credentials",
            [
                *common,
                ("coverage_mode", "principal_accessible"),
                ("auxiliary_credential", "webhook-secret"),
                ("credential", "provider-token"),
            ],
        ).status
        == 303
    )
    assert (mount / "credential").read_text() == "provider-token"
    assert (webhook_mount / "webhook-signing-secret").read_text() == "webhook-secret"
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
        assert b"webhook-secret" not in path.read_bytes()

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
            workload_principal_arn="arn:aws:iam::210987654321:role/FyralisWorkload",
            external_id="01234567-89ab-cdef-0123-456789abcdef",
        )


@pytest.mark.postgres
def test_miro_oauth_grant_survives_projection_lag_and_process_restart(
    tmp_path,
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # type: ignore[no-untyped-def]
    mount = (tmp_path / "miro-mount").resolve()
    mount.mkdir()
    config = MiroSourceOnboardingRuntimeConfigV1(
        source_instance_id="miro:test",
        connector_installation_id="miro-test",
        installation_generation=2,
        canary_item_limit=10,
        secret_namespace="fyralis",
        secret_name="miro-token",
        secret_mount_root=mount,
        artifact_directory=(tmp_path / "miro-artifacts").resolve(),
        required_compartments=frozenset({"company"}),
        native_credential_reference="secret-ref:miro/token",
        run_id="canary",
        oauth_client_id="miro-client",
        oauth_client_secret_reference={"variable_name": "MIRO_CLIENT_SECRET"},
    )
    stored: bytes | None = None

    def patch_secret(*, target, merge_patch):  # type: ignore[no-untyped-def]
        nonlocal stored
        payload = json.loads(merge_patch)
        stored = base64.b64decode(payload["data"][target.secret_key])

    raw = MachineOnboardingRawCustodyV1(
        objects=SimpleNamespace(), reader=SimpleNamespace(), broker=SimpleNamespace()
    )
    store = PostgresSourceConnectionStoreV1(connection_factory, tenant_id="tenant-test")
    first = compose_machine_source_onboarding_runtime_v1(
        config,
        tenant_id="tenant-test",
        origin="https://fyralis.example",
        store=store,
        raw_custody=raw,
        patch_secret=patch_secret,
        environment={"MIRO_CLIENT_SECRET": "miro-secret"},
    )
    setup = first.mounted_app.handle("GET", "/", {}, b"", csrf_token="csrf")
    assert b"appName: Fyralis" in setup.body
    assert b"boards:read" in setup.body
    assert b"https://fyralis.example/oauth/miro/callback" in setup.body
    assert b"miro-client" in setup.body
    assert b"Client secret" in setup.body and b"miro-secret" not in setup.body
    started = first.mounted_app.handle("GET", "/oauth/start", {}, b"", csrf_token="csrf")
    state = parse_qs(urlsplit(started.headers["Location"]).query)["state"][0]

    class Response(BytesIO):
        def __enter__(self):  # type: ignore[no-untyped-def]
            return self

        def __exit__(self, *_args):  # type: ignore[no-untyped-def]
            self.close()

    oauth = first.mounted_app._current().mounted_app._oauth  # type: ignore[attr-defined]
    oauth._opener.open = lambda *_args, **_kwargs: Response(  # type: ignore[method-assign]
        b'{"access_token":"miro-access","expires_in":3600,'
        b'"refresh_token":"miro-refresh","team_id":"team-1",'
        b'"token_type":"bearer","user_id":"user-1"}'
    )
    callback = first.mounted_app.handle(
        "GET",
        f"/oauth/callback?state={state}&code=code&client_id=miro-client"
        "&team_id=team-1&user_id=user-1",
        {},
        b"",
        csrf_token="csrf",
    )
    assert callback.status == 303
    assert stored is not None
    assert first.binding.current_lifecycle().snapshot.state.value == "authorization_ready"

    restarted = compose_machine_source_onboarding_runtime_v1(
        config,
        tenant_id="tenant-test",
        origin="https://fyralis.example",
        store=store,
        raw_custody=raw,
        patch_secret=patch_secret,
        environment={"MIRO_CLIENT_SECRET": "miro-secret"},
    )
    page = restarted.mounted_app.handle("GET", "/", {}, b"", csrf_token="csrf")
    assert b"Finish Miro verification" in page.body
    pending = _post(
        restarted.mounted_app,
        "/verify",
        [("csrf_token", "csrf"), ("generation", "2")],
    )
    assert pending.status == 409
    assert b"still updating" in pending.body
    assert b"miro-access" not in pending.body

    (mount / "credential").write_bytes(stored)
    monkeypatch.setattr(
        source_onboarding_miro,
        "MiroReadOnlyClientV1",
        lambda *_args, **_kwargs: SimpleNamespace(
            read=lambda checkpoint: (
                json.dumps({"data": [{"id": "board-1", "name": "Validated board"}]}).encode()
                if checkpoint.kind == "discovery"
                else checkpoint.kind.encode()
            )
        ),
    )

    def replay(_authority, checkpoint, _raw, **_kwargs):  # type: ignore[no-untyped-def]
        kind = "discovery" if checkpoint.kind == "context" else "done"
        successor = checkpoint.model_copy(update={"kind": kind, "page_number": 1})
        ids = ("board-1",) if checkpoint.kind == "discovery" else ()
        return SimpleNamespace(checkpoint=successor, control=SimpleNamespace(resource_ids=ids))

    monkeypatch.setattr(source_onboarding_miro, "replay_control", replay)
    verified = _post(
        restarted.mounted_app,
        "/verify",
        [("csrf_token", "csrf"), ("generation", "2")],
    )
    assert verified.status == 303
    assert restarted.binding.current_lifecycle().snapshot.state.value == "authority_verified"
    selection = restarted.mounted_app.handle("GET", "/", {}, b"", csrf_token="csrf")
    assert b"board:board-1" in selection.body
    assert b"restricted to these Fyralis access compartments: company" in selection.body
    assert b"separate Miro source installation" in selection.body
    assert b"miro-access" not in selection.body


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
            webhook_signing_secret_variable_name="FIREFLIES_WEBHOOK_SIGNING_SECRET",
            webhook_secret_namespace="fyralis",
            webhook_secret_name="fireflies-webhook",
            webhook_secret_mount_root=(tmp_path / "fireflies-webhook-mount").resolve(),
        ),
        GrafanaSourceOnboardingRuntimeConfigV1(
            **common,
            source_instance_id="grafana:test",
            connector_installation_id="grafana-test",
            secret_name="grafana-token",
            secret_mount_root=(tmp_path / "grafana-mount").resolve(),
            artifact_directory=(tmp_path / "grafana-artifacts").resolve(),
            credential_variable_name="GRAFANA_TOKEN",
            webhook_signing_secret_variable_name="GRAFANA_WEBHOOK_SIGNING_SECRET",
            webhook_secret_namespace="fyralis",
            webhook_secret_name="grafana-webhook",
            webhook_secret_mount_root=(tmp_path / "grafana-webhook-mount").resolve(),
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
            webhook_secret_namespace="fyralis",
            webhook_secret_name="ashby-webhook",
            webhook_secret_mount_root=(tmp_path / "ashby-webhook-mount").resolve(),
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
            operator_id="operator-1",
            webhook_secret_namespace="fyralis",
            webhook_secret_name="hibob-webhook",
            webhook_secret_mount_root=(tmp_path / "hibob-webhook-mount").resolve(),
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
            webhook_secret_namespace="fyralis",
            webhook_secret_name="figma-webhook",
            webhook_secret_mount_root=(tmp_path / "figma-webhook-mount").resolve(),
        ),
        MiroSourceOnboardingRuntimeConfigV1(
            **{**common, "canary_item_limit": 10},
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
            workload_principal_arn="arn:aws:iam::210987654321:role/FyralisWorkload",
            external_id="01234567-89ab-cdef-0123-456789abcdef",
        ),
    )

    def retire_and_decode(runtime: object, patches: list[dict[str, object]]) -> tuple[str, ...]:
        app = runtime.mounted_app  # type: ignore[attr-defined]
        if hasattr(app, "_current"):
            app = app._current().mounted_app
        common = app._common if hasattr(app, "_common") else app  # type: ignore[attr-defined]
        common._bridge._retire_credentials()  # type: ignore[attr-defined]
        return tuple(
            base64.b64decode(
                json.loads(patch["merge_patch"])["data"][  # type: ignore[arg-type]
                    patch["target"].secret_key  # type: ignore[union-attr]
                ]
            ).decode()
            for patch in patches
        )

    for config in source_configs:
        config.secret_mount_root.mkdir()
        (config.secret_mount_root / config.secret_key).write_text("projected")
        if isinstance(
            config,
            (
                FirefliesSourceOnboardingRuntimeConfigV1,
                GrafanaSourceOnboardingRuntimeConfigV1,
                AshbySourceOnboardingRuntimeConfigV1,
                FigmaSourceOnboardingRuntimeConfigV1,
                HiBobSourceOnboardingRuntimeConfigV1,
            ),
        ):
            config.webhook_secret_mount_root.mkdir()
            (config.webhook_secret_mount_root / config.webhook_secret_key).write_text(
                "projected-webhook"
            )
        store = LifecycleStore()
        secret_patches: list[dict[str, object]] = []
        runtime = compose_machine_source_onboarding_runtime_v1(
            config,
            tenant_id="tenant-test",
            origin="https://fyralis.example",
            store=store,  # type: ignore[arg-type]
            raw_custody=custody,
            patch_secret=lambda secret_patches=secret_patches, **values: secret_patches.append(
                values
            ),
            aws_sdk=SimpleNamespace(),  # used only after AWS credential submission
            environment={"MIRO_CLIENT_SECRET": "miro-secret"},
        )
        assert runtime.binding.lifecycle.snapshot.connector_installation_id == (
            config.connector_installation_id
        )
        if isinstance(config, AwsSourceOnboardingRuntimeConfigV1):
            page = runtime.mounted_app.handle("GET", "/", {}, b"", csrf_token="csrf").body
            assert b"cloudformation-template.json" in page
            assert b"console.aws.amazon.com/cloudformation" in page
            assert b"never-tagged resources are not included" in page
            assert b'name="credential"' not in page
            assert runtime.mounted_app._common._bridge.can_disconnect  # type: ignore[attr-defined]
            assert runtime.mounted_app._common._bridge.can_retire_credentials  # type: ignore[attr-defined]
            assert "delete the generated CloudFormation stack" in (  # type: ignore[attr-defined]
                runtime.mounted_app._common._disconnect_help_text  # type: ignore[attr-defined]
            )
            retired = retire_and_decode(runtime, secret_patches)
            retired_bundle = json.loads(retired[-1])
            assert retired_bundle["external_id"].startswith("revoked-")
        if isinstance(config, MiroSourceOnboardingRuntimeConfigV1):
            assert runtime.mounted_app._current().mounted_app._common._bridge.can_disconnect  # type: ignore[attr-defined]
            assert runtime.mounted_app._current().mounted_app._common._bridge.can_retire_credentials  # type: ignore[attr-defined]
            assert "revoke the exact Miro access/refresh token" in (  # type: ignore[attr-defined]
                runtime.mounted_app._current().mounted_app._common._disconnect_help_text  # type: ignore[attr-defined]
            )
            retired = retire_and_decode(runtime, secret_patches)
            retired_bundle = json.loads(retired[-1])
            assert retired_bundle["access_token"].startswith("revoked-")
            assert retired_bundle["refresh_token"].startswith("revoked-")
        if isinstance(config, FirefliesSourceOnboardingRuntimeConfigV1):
            assert runtime.mounted_app._current().mounted_app._bridge.can_disconnect  # type: ignore[attr-defined]
            assert runtime.mounted_app._current().mounted_app._bridge.can_retire_credentials  # type: ignore[attr-defined]
            assert "Fireflies webhook settings" in (  # type: ignore[attr-defined]
                runtime.mounted_app._current().mounted_app._disconnect_help_text  # type: ignore[attr-defined]
            )
            with pytest.raises(ValueError, match="fenced"):
                retire_and_decode(runtime, secret_patches)
            assert secret_patches == []
        if isinstance(config, GrafanaSourceOnboardingRuntimeConfigV1):
            assert runtime.mounted_app._current().mounted_app._bridge.can_disconnect  # type: ignore[attr-defined]
            assert runtime.mounted_app._current().mounted_app._bridge.can_retire_credentials  # type: ignore[attr-defined]
            assert "Alerting > Contact points" in (  # type: ignore[attr-defined]
                runtime.mounted_app._current().mounted_app._disconnect_help_text  # type: ignore[attr-defined]
            )
            with pytest.raises(ValueError, match="fenced"):
                retire_and_decode(runtime, secret_patches)
            assert secret_patches == []
        if isinstance(config, FigmaSourceOnboardingRuntimeConfigV1):
            assert runtime.mounted_app._current().mounted_app._bridge.can_replace_cleanup_credential  # type: ignore[attr-defined]
            page = runtime.mounted_app.handle("GET", "/", {}, b"", csrf_token="csrf").body
            assert b"webhooks:read and webhooks:write" in page
            assert b"Fyralis creates paused Webhooks V2" in page
            assert b"developers.figma.com/docs/rest-api/webhooks/" in page
            assert b'name="auxiliary_credential"' not in page
        if isinstance(config, AshbySourceOnboardingRuntimeConfigV1):
            assert runtime.mounted_app._bridge.can_disconnect  # type: ignore[attr-defined]
            assert runtime.mounted_app._bridge.can_retire_credentials  # type: ignore[attr-defined]
            assert runtime.mounted_app._bridge._store_auxiliary_credential is not None  # type: ignore[attr-defined]
            assert "Admin > Integrations > Webhooks" in (  # type: ignore[attr-defined]
                runtime.mounted_app._disconnect_help_text  # type: ignore[attr-defined]
            )
            runtime.mounted_app._bridge._retire_credentials()  # type: ignore[attr-defined]
            assert {
                patch["target"].secret_name  # type: ignore[union-attr]
                for patch in secret_patches
            } == {"ashby-token", "ashby-webhook"}
            retired = tuple(
                base64.b64decode(
                    json.loads(patch["merge_patch"])["data"][  # type: ignore[arg-type]
                        patch["target"].secret_key  # type: ignore[union-attr]
                    ]
                ).decode()
                for patch in secret_patches
            )
            assert len(set(retired)) == 2
            assert all(value.startswith("revoked-") for value in retired)
        if isinstance(config, HiBobSourceOnboardingRuntimeConfigV1):
            assert runtime.mounted_app._bridge.can_disconnect  # type: ignore[attr-defined]
            assert runtime.mounted_app._bridge.can_retire_credentials  # type: ignore[attr-defined]
            assert "Settings > Integrations > Webhooks" in (  # type: ignore[attr-defined]
                runtime.mounted_app._disconnect_help_text  # type: ignore[attr-defined]
            )
            runtime.mounted_app._bridge._retire_credentials()  # type: ignore[attr-defined]
            assert {
                patch["target"].secret_name  # type: ignore[union-attr]
                for patch in secret_patches
            } == {"hibob-token", "hibob-webhook"}
            retired = tuple(
                base64.b64decode(
                    json.loads(patch["merge_patch"])["data"][  # type: ignore[arg-type]
                        patch["target"].secret_key  # type: ignore[union-attr]
                    ]
                ).decode()
                for patch in secret_patches
            )
            assert len(set(retired)) == 2
            assert all(value.startswith("revoked-") for value in retired)
            page = runtime.mounted_app.handle("GET", "/", {}, b"", csrf_token="csrf").body
            assert b"apidocs.hibob.com/docs/api-service-users" in page
            assert b"intended active and inactive company audience" in page
            assert b'name="company_audience_confirmed"' in page
            assert b'name="employee_ids"' not in page
            assert b'name="selected_fields"' not in page
