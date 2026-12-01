"""One-shot app creation/correction through native custody; no real provider requests."""

import io
import json
from unittest.mock import Mock
from urllib.parse import urlencode

import pytest
from pydantic import SecretStr

from fyralis.app.slack_app_creation import (
    SlackAppCreationRejected,
    SlackCreatedApp,
    create_slack_app,
)
from fyralis.app.slack_app_credentials import SlackAppConfigurationError
from fyralis.app.source_onboarding_slack_notion_http import SlackNotionSourceOnboardingHttpApp
from tests.app.test_slack_app_configuration import app_store
from tests.app.test_source_onboarding_slack_notion_http import StubService, _bridge

TOKEN = "PRIVATE-CONFIGURATION-ACCESS"


def created():
    return SlackCreatedApp(
        "ATEST123", "123.456", SecretStr("PRIVATE-CLIENT"), SecretStr("PRIVATE-SIGNING")
    )


class Opener:
    def __init__(self, payload):
        self.payload = payload
        self.requests = []

    def open(self, request, *, timeout):
        self.requests.append(request)
        assert timeout == 30
        if isinstance(self.payload, Exception):
            raise self.payload
        return io.BytesIO(json.dumps(self.payload).encode())


def test_client_sends_exact_generated_manifest_once_and_returns_secret_wrapped_credentials():
    from fyralis.app.trial_onboarding_oauth import slack_trial_manifest_v1

    opener = Opener(
        {
            "ok": True,
            "app_id": "ATEST123",
            "credentials": {
                "client_id": "123.456",
                "client_secret": "PRIVATE-CLIENT",
                "signing_secret": "PRIVATE-SIGNING",
            },
            "oauth_authorize_url": "https://untrusted.invalid/ignored",
        }
    )
    value = create_slack_app(SecretStr(TOKEN), origin="https://trial.example", opener=opener)
    assert value == created()
    request = opener.requests[0]
    assert request.full_url == "https://slack.com/api/apps.manifest.create"
    assert request.get_header("Authorization") == "Bearer " + TOKEN
    assert TOKEN.encode() not in request.data
    assert json.loads(json.loads(request.data)["manifest"]) == slack_trial_manifest_v1(
        "https://trial.example"
    )
    assert "PRIVATE-" not in repr(value)


@pytest.mark.parametrize(
    "code", ["invalid_auth", "token_expired", "missing_scope", "invalid_manifest"]
)
def test_documented_precreation_rejection_is_actionable_without_token_or_response_echo(code):
    with pytest.raises(SlackAppCreationRejected, match="before creation") as error:
        create_slack_app(
            SecretStr(TOKEN),
            origin="https://trial.example",
            opener=Opener({"ok": False, "error": code, "private": TOKEN}),
        )
    assert TOKEN not in str(error.value)


@pytest.mark.parametrize(
    "payload",
    [
        TimeoutError(TOKEN),
        {"ok": False, "error": "internal_error"},
        {"ok": True, "app_id": "ATEST123"},
    ],
)
def test_ambiguous_transport_or_provider_result_does_not_promise_no_app_exists(payload):
    opener = Opener(payload)
    with pytest.raises(SlackAppConfigurationError, match="could not be confirmed") as error:
        create_slack_app(SecretStr(TOKEN), origin="https://trial.example", opener=opener)
    assert len(opener.requests) == 1 and TOKEN not in str(error.value)


def test_automatic_creation_custody_projection_cold_retry_never_stores_management_token(tmp_path):
    make, patches, project = app_store(tmp_path)
    create = Mock(return_value=created())
    app = make().create_from_configuration_token(SecretStr(TOKEN), create=create)
    assert app.client_id == "123.456" and len(patches) == 1
    project()
    restored = make().load()
    assert restored.signing_secret == created().signing_secret
    make().create_from_configuration_token(SecretStr("resume-existing"), create=create)
    create.assert_called_once()
    assert make().creation_status().phase == "saved"
    assert make().creation_status().app_name == make().creation_app_name
    for p in (tmp_path / "state").rglob("*"):
        if p.is_file():
            assert TOKEN.encode() not in p.read_bytes()
            assert (
                b"PRIVATE-CLIENT" not in p.read_bytes() and b"PRIVATE-SIGNING" not in p.read_bytes()
            )


def test_unknown_outcome_blocks_repeat_until_explicit_review_then_correction_completes(tmp_path):
    make, patches, project = app_store(tmp_path)
    failed = Mock(side_effect=SlackAppConfigurationError("outcome unknown"))
    with pytest.raises(SlackAppConfigurationError):
        make().create_from_configuration_token(SecretStr(TOKEN), create=failed)
    with pytest.raises(SlackAppConfigurationError, match="prior creation outcome"):
        make().create_from_configuration_token(SecretStr(TOKEN), create=failed)
    failed.assert_called_once()
    assert not patches
    make().review_no_app_created()
    make().create_from_configuration_token(SecretStr(TOKEN), create=Mock(return_value=created()))
    project()
    assert make().load().client_id == "123.456"
    phases = {
        json.loads(p.read_text())["phase"]
        for p in (tmp_path / "state/generation-3/creation-records").glob("*.json")
    }
    assert {"request_started", "reviewed_absent", "created", "saved"} <= phases


def test_rejected_management_token_can_be_corrected_without_reconnect(tmp_path):
    make, _, project = app_store(tmp_path)
    rejected = Mock(side_effect=SlackAppCreationRejected("expired configuration token"))
    with pytest.raises(SlackAppCreationRejected):
        make().create_from_configuration_token(SecretStr("expired"), create=rejected)
    assert make().creation_status().phase == "rejected"
    make().create_from_configuration_token(SecretStr(TOKEN), create=Mock(return_value=created()))
    project()
    assert make().load().client_id == "123.456"


def test_successful_provider_result_survives_receipt_failure_without_second_creation(
    tmp_path, monkeypatch
):
    import fyralis.app.slack_app_credentials as custody

    make, patches, project = app_store(tmp_path)
    original = custody._atomic_write

    def fail_app_receipt(path, raw):
        if path.parent.name == "records":
            raise OSError("synthetic metadata fault")
        original(path, raw)

    monkeypatch.setattr(custody, "_atomic_write", fail_app_receipt)
    create = Mock(return_value=created())
    with pytest.raises(OSError):
        make().create_from_configuration_token(SecretStr(TOKEN), create=create)
    assert len(patches) == 1 and make().creation_status().phase == "created"
    project()
    monkeypatch.setattr(custody, "_atomic_write", original)
    make().create_from_configuration_token(SecretStr("resume-existing"), create=create)
    assert create.call_count == 1 and make().creation_status().phase == "saved"
    project()
    assert make().load().client_id == "123.456"


def make_http(create):
    return SlackNotionSourceOnboardingHttpApp(
        _bridge(StubService()),
        provider="slack",
        installation_generation=1,
        origin="https://trial.example",
        slack_app_configure=lambda **_: None,
        slack_app_create=create,
    )


@pytest.mark.parametrize("fault", ["csrf", "origin", "generation", "confirmation", "extra"])
def test_automatic_creation_requires_authenticated_bound_explicit_post_before_side_effect(fault):
    create = Mock()
    app = make_http(create)
    form = {
        "csrf_token": "csrf",
        "generation": "1",
        "configuration_token": TOKEN,
        "configuration_authorized": "yes",
    }
    headers = {
        "origin": "https://trial.example",
        "content-type": "application/x-www-form-urlencoded",
    }
    if fault == "origin":
        headers["origin"] = "https://foreign.invalid"
    elif fault == "csrf":
        form["csrf_token"] = "wrong"
    elif fault == "generation":
        form["generation"] = "2"
    elif fault == "confirmation":
        form.pop("configuration_authorized")
    else:
        form["extra"] = "unexpected"
    response = app.handle(
        "POST", "/app/create", headers, urlencode(form).encode(), csrf_token="csrf"
    )
    assert (
        response.status in (400, 403) and not create.called and TOKEN.encode() not in response.body
    )


def test_http_auto_form_and_post_use_one_token_not_three_app_secrets():
    create = Mock()
    app = make_http(create)
    page = app.handle("GET", "/", {}, b"", csrf_token="csrf").body.decode()
    assert page.index('name="configuration_token"') < page.index("import an existing app")
    response = app.handle(
        "POST",
        "/app/create",
        {"origin": "https://trial.example", "content-type": "application/x-www-form-urlencoded"},
        urlencode(
            {
                "csrf_token": "csrf",
                "generation": "1",
                "configuration_token": TOKEN,
                "configuration_authorized": "yes",
            }
        ).encode(),
        csrf_token="csrf",
    )
    assert response.status == 303
    assert create.call_args.args[0].get_secret_value() == TOKEN
    assert "refresh token" in page and "does not save" in page


def test_runtime_auto_create_projects_both_secrets_and_issues_oauth_from_returned_client(
    tmp_path, monkeypatch
):
    import base64
    from typing import cast
    from urllib.parse import parse_qs, urlsplit

    import fyralis.app.slack_app_creation as client
    from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
    from fyralis.app.source_onboarding_slack_notion_runtime import (
        SlackNotionSourceOnboardingRuntimeConfigV1,
        SlackNotionSourceOnboardingRuntimeV1,
    )
    from tests.app.test_source_onboarding_slack_notion_runtime import MemoryStore, configuration

    raw = configuration(tmp_path).model_dump(mode="json")
    for source in ("slack", "notion"):
        raw[source + "_app"] = {
            "secret_target": {
                "namespace": "fyralis",
                "secret_name": source + "-app",
                "secret_key": "credential",
            },
            "secret_mount_root": str(tmp_path / (source + "-app")),
            "state_directory": str(tmp_path / (source + "-app-state")),
        }
    for name in ["slack", "notion", "slack-signing", "slack-app", "notion-app"]:
        (tmp_path / name).mkdir(mode=0o700)
    cfg = SlackNotionSourceOnboardingRuntimeConfigV1.model_validate_json(json.dumps(raw))
    patches = {}

    def patch(*, target, merge_patch):
        data = base64.b64decode(json.loads(merge_patch)["data"][target.secret_key])
        patches[target.secret_name] = data
        directory = {"slack-app": "slack-app", "slack-signing-secret": "slack-signing"}[
            target.secret_name
        ]
        p = tmp_path / directory / target.secret_key
        p.write_bytes(data)
        p.chmod(0o600)

    create = Mock(return_value=created())
    monkeypatch.setattr(client, "create_slack_app", create)
    runtime = SlackNotionSourceOnboardingRuntimeV1(
        cfg,
        tenant_id="tenant",
        origin="https://trial.example",
        environment={},
        store=cast(PostgresSourceConnectionStoreV1, MemoryStore()),
        patch_secret=patch,
    )
    app = runtime.mounted_apps["slack"]
    response = app.handle(
        "POST",
        "/app/create",
        {"origin": "https://trial.example", "content-type": "application/x-www-form-urlencoded"},
        urlencode(
            {
                "csrf_token": "csrf",
                "generation": "3",
                "configuration_token": TOKEN,
                "configuration_authorized": "yes",
            }
        ).encode(),
        csrf_token="csrf",
    )
    assert response.status == 303
    assert set(patches) == {"slack-app", "slack-signing-secret"}
    assert patches["slack-signing-secret"] == b"PRIVATE-SIGNING"
    oauth = app.handle("GET", "/oauth/start", {}, b"", csrf_token="csrf")
    assert oauth.status == 303
    assert parse_qs(urlsplit(oauth.headers["Location"]).query)["client_id"] == ["123.456"]
    assert create.call_count == 1
    assert not runtime.bindings["slack"].current_lifecycle().snapshot.selected_scope_ids


def test_active_generation_is_rejected_before_app_creation(tmp_path):
    from fyralis.app.source_connection_lifecycle import (
        SourceConnectionLifecycleV1,
        SourceSecretReferenceV1,
    )

    make, patches, _ = app_store(tmp_path)
    app = make(connector_installation_id="trial-slack-T1")
    lifecycle = SourceConnectionLifecycleV1(
        connector_installation_id="trial-slack-T1",
        installation_generation=3,
        canary_item_limit=2,
        commit_transition=app._store.commit_transition,
    )
    lifecycle.record_authorization_ready(
        installation_generation=3,
        secret_reference=SourceSecretReferenceV1(secret_id="vault://slack/test"),
    )
    create = Mock(return_value=created())
    with pytest.raises(SlackAppConfigurationError, match="Review reconnect"):
        app.create_from_configuration_token(SecretStr(TOKEN), create=create)
    create.assert_not_called()
    assert not patches


def test_return_after_generation_change_records_app_identity_but_cannot_publish_credentials(
    tmp_path,
):
    from fyralis.app.source_connection_lifecycle import (
        SourceConnectionSnapshotV1,
        SourceConnectionStateV1,
    )

    make, patches, _ = app_store(tmp_path)
    app = make(connector_installation_id="trial-slack-T1")

    def delayed(_):
        app._store.rows[("trial-slack-T1", 4)] = (
            SourceConnectionSnapshotV1(
                connector_installation_id="trial-slack-T1",
                installation_generation=4,
                canary_item_limit=2,
                state=SourceConnectionStateV1.SETUP,
            ),
            (),
        )
        return created()

    with pytest.raises(SlackAppConfigurationError, match="older setup"):
        app.create_from_configuration_token(SecretStr(TOKEN), create=delayed)
    assert not patches and app._creation()[0].app_id == "ATEST123"


def test_provider_created_but_secret_write_failed_can_complete_manual_correction_through_http(
    tmp_path,
):
    from fyralis.app.source_onboarding_credential_custody import SourceCredentialCustodyError

    make, patches, project = app_store(tmp_path)
    store = make()
    create = Mock(return_value=created())
    writer = store._writer._patch_secret
    store._writer._patch_secret = Mock(
        side_effect=SourceCredentialCustodyError("write unavailable")
    )
    app = SlackNotionSourceOnboardingHttpApp(
        _bridge(StubService()),
        provider="slack",
        installation_generation=3,
        origin="https://trial.example",
        slack_app_configure=store.configure,
        slack_app_create=lambda value: store.create_from_configuration_token(value, create=create),
        slack_app_creation_status=store.creation_status,
    )
    headers = {
        "origin": "https://trial.example",
        "content-type": "application/x-www-form-urlencoded",
    }
    failed = app.handle(
        "POST",
        "/app/create",
        headers,
        urlencode(
            {
                "csrf_token": "csrf",
                "generation": "3",
                "configuration_token": TOKEN,
                "configuration_authorized": "yes",
            }
        ).encode(),
        csrf_token="csrf",
    )
    assert failed.status == 409 and store.creation_status().app_id == "ATEST123" and not patches
    store._writer._patch_secret = writer
    corrected = app.handle(
        "POST",
        "/app/configure",
        headers,
        urlencode(
            {
                "csrf_token": "csrf",
                "generation": "3",
                "client_id": "123.456",
                "client_secret": "PRIVATE-CLIENT",
                "signing_secret": "PRIVATE-SIGNING",
            }
        ).encode(),
        csrf_token="csrf",
    )
    assert corrected.status == 303
    project()
    assert (
        make().load().client_id == "123.456" and make().creation_status().phase == "manual_imported"
    )
    make().create_from_configuration_token(SecretStr("resume-existing"), create=create)
    create.assert_called_once()


def test_automatic_creation_is_behind_real_hub_login_and_csrf_boundary():
    from types import SimpleNamespace

    from fyralis.app.source_onboarding_admin_http import (
        SourceDetailView,
        SourceOnboardingAdminHttpApp,
    )

    source = make_http(Mock())
    controller = SimpleNamespace(
        get_source=lambda key: SourceDetailView(
            key="slack",
            name="Slack",
            status="Needs setup",
            prerequisites=(),
            current_step="Prepare",
            next_action="Create app",
            generation=1,
        )
    )
    tokens = iter(["session-test", "csrf-test"])
    hub = SourceOnboardingAdminHttpApp(
        controller,
        bootstrap_token=SecretStr("operator-test-only"),
        origin="https://trial.example",
        secure_cookie=False,
        token_factory=lambda: next(tokens),
        mounted_apps={"slack": source},
    )
    route = "/sources/slack/setup/app/create"
    assert hub.handle("POST", route, {}, b"").status == 401
    login = hub.handle(
        "POST",
        "/session",
        {"content-type": "application/x-www-form-urlencoded"},
        b"token=operator-test-only",
    )
    cookie = login.headers["Set-Cookie"].split(";", 1)[0]
    body = urlencode(
        {
            "csrf_token": "csrf-test",
            "generation": "1",
            "configuration_token": TOKEN,
            "configuration_authorized": "yes",
        }
    ).encode()
    valid = hub.handle(
        "POST",
        route,
        {
            "cookie": cookie,
            "origin": "https://trial.example",
            "content-type": "application/x-www-form-urlencoded",
        },
        body,
    )
    assert valid.status == 303 and source._slack_app_create.call_count == 1
    assert TOKEN.encode() not in valid.body


def test_creation_name_is_generated_for_reconciliation_without_changing_permissions():
    opener = Opener(
        {
            "ok": True,
            "app_id": "ATEST123",
            "credentials": {
                "client_id": "123.456",
                "client_secret": "client",
                "signing_secret": "signing",
            },
        }
    )
    create_slack_app(
        SecretStr(TOKEN),
        origin="https://trial.example",
        app_name="Fyralis-1234567890",
        opener=opener,
    )
    manifest = json.loads(json.loads(opener.requests[0].data)["manifest"])
    assert manifest["display_information"]["name"] == "Fyralis-1234567890"
    assert manifest["oauth_config"]["redirect_urls"] == [
        "https://trial.example/oauth/slack/callback"
    ]
    assert manifest["settings"]["token_rotation_enabled"] is True
