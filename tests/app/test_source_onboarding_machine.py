from __future__ import annotations

from urllib.parse import urlencode

from pydantic import SecretStr

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_onboarding_credential_custody import (
    SourceOnboardingCredentialEntryV1,
)
from fyralis.app.source_onboarding_machine import (
    MachineCredentialFieldV1,
    MachineCredentialProviderResultV1,
    MachineCredentialScopeV1,
    MachineCredentialSourceOnboardingBridgeV1,
)
from fyralis.app.source_onboarding_machine_http import (
    MachineCredentialSourceOnboardingHttpApp,
)
from fyralis.app.source_onboarding_machine_recovery import (
    MachineCredentialRecoveryRecordV1,
    MachineCredentialRecoveryStoreV1,
    MachineProviderArtifactStoreV1,
)


class Store:
    def __init__(self) -> None:
        self.credential = SecretStr("unset")

    def put(self, **values):  # type: ignore[no-untyped-def]
        self.credential = values["credential"]
        return SourceSecretReferenceV1(secret_id="secret://kubernetes/test/source/credential")


def _app(calls: list[object]) -> tuple[MachineCredentialSourceOnboardingHttpApp, Store]:
    lifecycle = SourceConnectionLifecycleV1(
        connector_installation_id="machine-test",
        installation_generation=2,
        canary_item_limit=4,
    )
    store = Store()
    entry = SourceOnboardingCredentialEntryV1(
        source_key="grafana",
        lifecycle=lifecycle,
        store=store,
        resolve_credential=lambda _reference: store.credential,
    )

    def verify(reference, values):  # type: ignore[no-untyped-def]
        calls.append(("verify", reference.secret_id, dict(values)))
        return MachineCredentialProviderResultV1(
            authority_reference="org:7",
            scopes=(
                MachineCredentialScopeV1("dashboard:a", "Dashboard A"),
                MachineCredentialScopeV1("folder:b", "Folder B"),
            ),
        )

    bridge = MachineCredentialSourceOnboardingBridgeV1(
        source_key="grafana",
        lifecycle=lifecycle,
        credential_entry=entry,
        verify=verify,
        bind_scope=lambda reference, authority, scope, values: calls.append(
            ("bind", reference.secret_id, authority, scope, dict(values))
        ),
        run_canary=lambda reference, authority, scope, limit: (
            calls.append(("canary", reference.secret_id, authority, scope, limit)) or 2
        ),
        activate=lambda reference, authority, scope: calls.append(
            ("activate", reference.secret_id, authority, scope)
        ),
    )
    return (
        MachineCredentialSourceOnboardingHttpApp(
            bridge,
            source_key="grafana",
            source_name="Grafana",
            credential_label="Service-account token",
            credential_help_text="Create a read-only service account token.",
            credential_help_url="https://example.com/grafana-token",
            fields=(MachineCredentialFieldV1("base_url", "Grafana URL", "url"),),
            installation_generation=2,
            origin="https://fyralis.example",
        ),
        store,
    )


def _post(app: MachineCredentialSourceOnboardingHttpApp, path: str, values):  # type: ignore[no-untyped-def]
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


def test_machine_credential_http_runs_disabled_reviewed_activation_without_secret_rendering() -> (
    None
):
    calls: list[object] = []
    app, store = _app(calls)
    common = [("csrf_token", "csrf"), ("generation", "2")]
    credential_page = app.handle("GET", "/", {}, b"", csrf_token="csrf")
    assert b"Create a read-only service account token" in credential_page.body
    assert b'href="https://example.com/grafana-token"' in credential_page.body

    assert (
        _post(
            app,
            "/credentials",
            [*common, ("base_url", "https://grafana.example"), ("credential", "private-token")],
        ).status
        == 303
    )
    selection = app.handle("GET", "/", {}, b"", csrf_token="csrf")
    assert b"Dashboard A" in selection.body
    assert b"private-token" not in selection.body
    assert _post(app, "/selection", [*common, ("resource_id", "dashboard:a")]).status == 303
    assert _post(app, "/canary", common).status == 303
    assert b"2 item(s)" in app.handle("GET", "/", {}, b"", csrf_token="csrf").body
    assert _post(app, "/ready", common).status == 303
    assert _post(app, "/activate", common).status == 303
    assert b"Grafana connected" in app.handle("GET", "/", {}, b"", csrf_token="csrf").body
    assert store.credential.get_secret_value() == "private-token"
    assert [call[0] for call in calls] == ["verify", "bind", "canary", "activate"]
    app._bridge._disconnect = (  # type: ignore[attr-defined]
        lambda reference, authority, scope: calls.append(
            ("disconnect", reference.secret_id, authority, scope)
        )
    )
    retired: list[bool] = []
    app._bridge._retire_credentials = lambda: retired.append(True)  # type: ignore[attr-defined]
    connected = app.handle("GET", "/", {}, b"", csrf_token="csrf").body
    assert b"Disconnect Grafana" in connected
    guided = MachineCredentialSourceOnboardingHttpApp(
        app._bridge,  # type: ignore[attr-defined]
        source_key="grafana",
        source_name="Grafana",
        credential_label="Service-account token",
        credential_help_text="Create a read-only service account token.",
        credential_help_url="https://example.com/grafana-token",
        fields=(MachineCredentialFieldV1("base_url", "Grafana URL", "url"),),
        installation_generation=2,
        origin="https://fyralis.example",
        disconnect_help_text="Delete the provider webhook before disconnecting.",
        disconnect_help_url="https://example.com/webhook-removal",
    )
    guided_page = guided.handle("GET", "/", {}, b"", csrf_token="csrf").body
    assert b"Delete the provider webhook before disconnecting" in guided_page
    assert b'href="https://example.com/webhook-removal"' in guided_page
    assert _post(app, "/disconnect", common).status == 303
    assert app._bridge.lifecycle.snapshot.state is SourceConnectionStateV1.DISCONNECTED  # type: ignore[attr-defined]
    assert calls[-1][0] == "disconnect"
    assert retired == [True]


def test_machine_credential_confirmation_field_is_explicit_checkbox() -> None:
    field = MachineCredentialFieldV1(
        "authority_confirmed",
        "I confirm authority",
        input_type="checkbox",
    )
    rendered = MachineCredentialSourceOnboardingHttpApp._field(field)
    assert 'type="checkbox"' in rendered
    assert 'value="yes"' in rendered
    assert " required" in rendered


def test_machine_credential_fixed_authority_uses_generated_value_without_secret_input() -> None:
    calls: list[object] = []
    original, store = _app(calls)
    app = MachineCredentialSourceOnboardingHttpApp(
        original._bridge,  # type: ignore[attr-defined]
        source_key="aws",
        source_name="AWS",
        credential_label="Fyralis external ID",
        credential_help_text="Create the generated cross-account role.",
        credential_help_url="https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_common-scenarios_third-party.html",
        fields=(MachineCredentialFieldV1("role_arn", "Read-only IAM role ARN"),),
        installation_generation=2,
        origin="https://fyralis.example",
        fixed_credential=SecretStr('{"external_id":"generated-by-fyralis"}'),
        setup_artifact_url="/sources/aws/setup/cloudformation-template.json",
        setup_artifact_label="Download generated template",
        provider_setup_url="https://console.aws.amazon.com/cloudformation/home#/stacks/create/template",
        provider_setup_label="Open AWS CloudFormation",
    )

    page = app.handle("GET", "/", {}, b"", csrf_token="csrf").body
    assert b"/sources/aws/setup/cloudformation-template.json" in page
    assert b"console.aws.amazon.com/cloudformation" in page
    assert b'name="credential"' not in page
    assert (
        _post(
            app,
            "/credentials",
            [
                ("csrf_token", "csrf"),
                ("generation", "2"),
                ("role_arn", "arn:aws:iam::123456789012:role/FyralisReadOnly"),
            ],
        ).status
        == 303
    )
    assert store.credential.get_secret_value() == '{"external_id":"generated-by-fyralis"}'


def test_machine_credential_generated_auxiliary_secret_is_not_customer_input() -> None:
    calls: list[object] = []
    original, _store = _app(calls)
    stored: list[SecretStr] = []
    original._bridge._store_auxiliary_credential = stored.append  # type: ignore[attr-defined]
    app = MachineCredentialSourceOnboardingHttpApp(
        original._bridge,  # type: ignore[attr-defined]
        source_key="figma",
        source_name="Figma",
        credential_label="Plan access token",
        credential_help_text="Create a scoped plan access token.",
        credential_help_url="https://developers.figma.com/docs/rest-api/plan-access-tokens/",
        fields=(MachineCredentialFieldV1("base_url", "Figma URL", "url"),),
        installation_generation=2,
        origin="https://fyralis.example",
        auxiliary_credential_label="Webhook passcode",
        auxiliary_credential_help_text="Fyralis owns selected Webhooks V2 subscriptions.",
        auxiliary_credential_help_url="https://developers.figma.com/docs/rest-api/webhooks/",
        fixed_auxiliary_credential=SecretStr("generated-passcode"),
    )

    page = app.handle("GET", "/", {}, b"", csrf_token="csrf").body
    assert b"Fyralis generates and separately stores" in page
    assert b'name="auxiliary_credential"' not in page
    response = _post(
        app,
        "/credentials",
        [
            ("csrf_token", "csrf"),
            ("generation", "2"),
            ("base_url", "https://figma.com"),
            ("credential", "plan-token"),
        ],
    )
    assert response.status == 303
    assert [item.get_secret_value() for item in stored] == ["generated-passcode"]


def test_machine_credential_callback_failure_is_redacted_and_does_not_advance() -> None:
    calls: list[object] = []
    app, _store = _app(calls)
    app._bridge._verify = lambda _reference, _values: (_ for _ in ()).throw(  # type: ignore[attr-defined]
        RuntimeError("private-token")
    )
    response = _post(
        app,
        "/credentials",
        [
            ("csrf_token", "csrf"),
            ("generation", "2"),
            ("base_url", "https://grafana.example"),
            ("credential", "private-token"),
        ],
    )
    assert response.status == 400
    assert b"private-token" not in response.body
    assert app._bridge.lifecycle.snapshot.state is SourceConnectionStateV1.AUTHORIZATION_READY  # type: ignore[attr-defined]


def test_machine_disconnect_failure_fences_generation_for_retry() -> None:
    calls: list[object] = []
    app, _store = _app(calls)
    common = [("csrf_token", "csrf"), ("generation", "2")]
    assert (
        _post(
            app,
            "/credentials",
            [*common, ("base_url", "https://grafana.example"), ("credential", "token")],
        ).status
        == 303
    )
    assert _post(app, "/selection", [*common, ("resource_id", "dashboard:a")]).status == 303
    assert _post(app, "/canary", common).status == 303
    assert _post(app, "/ready", common).status == 303
    assert _post(app, "/activate", common).status == 303
    app._bridge._disconnect = (  # type: ignore[attr-defined]
        lambda *_args: (_ for _ in ()).throw(RuntimeError("private-provider-body"))
    )
    cleanup_credentials: list[SecretStr] = []
    app._bridge._store_cleanup_credential = cleanup_credentials.append  # type: ignore[attr-defined]

    response = _post(app, "/disconnect", common)

    assert response.status == 400
    assert b"private-provider-body" not in response.body
    assert app._bridge.lifecycle.snapshot.state is SourceConnectionStateV1.ACTION_REQUIRED  # type: ignore[attr-defined]
    attention = app.handle("GET", "/", {}, b"", csrf_token="csrf").body
    assert b"Cleanup-only credential" in attention
    assert b"official token instructions" in attention
    assert (
        _post(
            app,
            "/cleanup-credential",
            [*common, ("credential", "replacement-admin-token")],
        ).status
        == 303
    )
    assert [value.get_secret_value() for value in cleanup_credentials] == [
        "replacement-admin-token"
    ]
    assert app._bridge.lifecycle.snapshot.state is SourceConnectionStateV1.ACTION_REQUIRED  # type: ignore[attr-defined]
    retired: list[bool] = []
    retirement_attempts = [0]

    def retire_after_retry() -> None:
        retirement_attempts[0] += 1
        if retirement_attempts[0] == 1:
            raise RuntimeError("private-custody-failure")
        retired.append(True)

    app._bridge._disconnect = lambda *_args: None  # type: ignore[attr-defined]
    app._bridge._retire_credentials = retire_after_retry  # type: ignore[attr-defined]
    failed_retirement = _post(app, "/disconnect", common)
    assert failed_retirement.status == 400
    assert b"private-custody-failure" not in failed_retirement.body
    assert app._bridge.lifecycle.snapshot.state is SourceConnectionStateV1.DISCONNECTED  # type: ignore[attr-defined]
    assert (
        b"Retire local credentials again"
        in app.handle(  # type: ignore[attr-defined]
            "GET", "/", {}, b"", csrf_token="csrf"
        ).body
    )
    assert _post(app, "/disconnect", common).status == 303
    assert retired == [True]


def test_machine_bridge_recovers_authority_scope_canary_ready_and_active(tmp_path) -> None:  # type: ignore[no-untyped-def]
    credential_store = Store()
    recovery = MachineCredentialRecoveryStoreV1((tmp_path / "machine-recovery.json").resolve())
    recovered: list[tuple[tuple[str, ...], int | None]] = []

    def make(lifecycle):  # type: ignore[no-untyped-def]
        entry = SourceOnboardingCredentialEntryV1(
            source_key="grafana",
            lifecycle=lifecycle,
            store=credential_store,
            resolve_credential=lambda _reference: credential_store.credential,
        )
        return MachineCredentialSourceOnboardingBridgeV1(
            source_key="grafana",
            lifecycle=lifecycle,
            credential_entry=entry,
            verify=lambda _reference, _values: MachineCredentialProviderResultV1(
                authority_reference="org:7",
                scopes=(MachineCredentialScopeV1("dashboard:a", "Dashboard A"),),
            ),
            bind_scope=lambda *_args: None,
            run_canary=lambda *_args: 1,
            activate=lambda *_args: None,
            recovery_store=recovery,
            recover=lambda _reference, _values, _authority, scopes, count: recovered.append(
                (scopes, count)
            ),
        )

    lifecycle = SourceConnectionLifecycleV1(
        connector_installation_id="machine-test",
        installation_generation=2,
        canary_item_limit=4,
    )
    bridge = make(lifecycle)
    bridge.submit(
        installation_generation=2,
        credential=SecretStr("token"),
        setup_values={"base_url": "https://grafana.example"},
    )

    lifecycle = SourceConnectionLifecycleV1.restore(
        snapshot=lifecycle.snapshot, receipts=lifecycle.receipts
    )
    bridge = make(lifecycle)
    assert tuple(item.scope_id for item in bridge.discovered_scopes) == ("dashboard:a",)
    bridge.select(installation_generation=2, scope_ids=("dashboard:a",))

    lifecycle = SourceConnectionLifecycleV1.restore(
        snapshot=lifecycle.snapshot, receipts=lifecycle.receipts
    )
    bridge = make(lifecycle)
    assert recovered[-1] == (("dashboard:a",), None)
    bridge.run_canary(installation_generation=2)

    lifecycle = SourceConnectionLifecycleV1.restore(
        snapshot=lifecycle.snapshot, receipts=lifecycle.receipts
    )
    bridge = make(lifecycle)
    assert recovered[-1] == (("dashboard:a",), 1)
    bridge.mark_ready(installation_generation=2)

    lifecycle = SourceConnectionLifecycleV1.restore(
        snapshot=lifecycle.snapshot, receipts=lifecycle.receipts
    )
    bridge = make(lifecycle)
    bridge.activate(installation_generation=2)

    lifecycle = SourceConnectionLifecycleV1.restore(
        snapshot=lifecycle.snapshot, receipts=lifecycle.receipts
    )
    bridge = make(lifecycle)
    assert lifecycle.snapshot.state is SourceConnectionStateV1.ACTIVE
    assert recovered[-1] == (("dashboard:a",), 1)


def test_machine_provider_artifacts_are_distinct_atomic_and_private(tmp_path) -> None:  # type: ignore[no-untyped-def]
    store = MachineProviderArtifactStoreV1(
        disabled_path=(tmp_path / "disabled.json").resolve(),
        enabled_path=(tmp_path / "enabled.json").resolve(),
        canary_path=(tmp_path / "canary.json").resolve(),
    )
    record = MachineCredentialRecoveryRecordV1(
        source_key="grafana",
        connector_installation_id="grafana-test",
        installation_generation=2,
        setup_values=(("base_url", "https://grafana.example"),),
        authority_reference="org:7",
        discovered_scopes=(("dashboard:a", "Dashboard A"),),
    )
    store.write_disabled(record)
    assert store.load_disabled(MachineCredentialRecoveryRecordV1) == record
    assert (tmp_path / "disabled.json").stat().st_mode & 0o777 == 0o600
