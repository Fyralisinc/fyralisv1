"""First-time Miro configuration is visible before secrets and can be downloaded exactly."""

from types import SimpleNamespace

import yaml

from fyralis.app.source_connection_lifecycle import SourceConnectionLifecycleV1
from fyralis.app.source_onboarding_admin_http import SourceOnboardingAdminHttpResponse
from fyralis.app.source_onboarding_miro_http import MiroSourceOnboardingHttpApp


def app():
    bridge = SimpleNamespace(
        lifecycle=SourceConnectionLifecycleV1(
            connector_installation_id="miro-first", installation_generation=1, canary_item_limit=10
        )
    )
    return MiroSourceOnboardingHttpApp(
        bridge,
        SimpleNamespace(
            handle=lambda *_, **__: SourceOnboardingAdminHttpResponse(404, {}, b"not found")
        ),
        SimpleNamespace(),
        installation_generation=1,
        origin="https://connect.example",
        app_configure=lambda **_: None,
        app_preflight=lambda: "Save your app credentials before authorization.",
    )


def test_miro_prepare_then_save_then_authorize_is_not_hidden_behind_details():
    page = app().handle("GET", "/", {}, b"", csrf_token="csrf").body.decode()
    assert "1. Prepare" in page and page.index("1. Prepare") < page.index("2. Save")
    assert page.index("2. Save") < page.index("3. Authorize")
    assert '<section class="provider-setup-guide">' in page
    assert "Expire user authorization token" in page
    assert 'href="/sources/miro/setup/app-manifest"' in page
    assert "team ID" in page and "board ID" in page  # explicitly not requested


def test_miro_download_is_provider_configuration_without_credentials_or_scope_expansion():
    source = app()
    response = source.handle("GET", "/app-manifest", {}, b"", csrf_token="csrf")
    assert response.status == 200 and response.headers["Cache-Control"] == "no-store"
    value = yaml.safe_load(response.body)
    assert value["redirectUris"] == ["https://connect.example/oauth/miro/callback"]
    assert value["scopes"] == ["boards:read"]
    assert "secret" not in response.body.decode().lower()
    assert source._bridge.lifecycle.snapshot.state.value == "setup"
    assert not source.allows_unauthenticated("GET", "/app-manifest")
