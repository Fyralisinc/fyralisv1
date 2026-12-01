"""The mounted first-time product shell is consistent and never enables unsupported sources."""

from dataclasses import replace

import pytest

from fyralis.app.source_connection_catalog import SOURCE_CONNECTION_CATALOG
from fyralis.app.source_onboarding_admin_http import SourceOnboardingAdminHttpResponse
from tests.app.test_source_onboarding_admin_http import FakeController, _app, _login


class Mounted:
    def __init__(self):
        self.calls = []

    def allows_unauthenticated(self, *_):
        return False

    def handle(self, method, path, headers, body, *, csrf_token):
        self.calls.append((method, path))
        return SourceOnboardingAdminHttpResponse(
            200,
            {"Content-Type": "text/html"},
            b"<html><head></head><body><h1>Provider setup</h1></body></html>",
        )


@pytest.mark.parametrize(
    "entry", [e for e in SOURCE_CONNECTION_CATALOG if e.source_key != "signal"]
)
def test_every_supported_family_shares_ownership_current_step_and_next_action(entry):
    controller = FakeController()
    controller.detail = replace(
        controller.detail,
        key=entry.source_key,
        name=entry.display_name,
        status="Needs setup",
        authorization_ownership=entry.authorization_ownership.value,
        official_documentation_url=entry.official_documentation_url,
    )
    controller.get_source = lambda key: controller.detail if key == entry.source_key else None
    mounted = Mounted()
    app = _app(controller, mounted_apps={entry.source_key: mounted})
    cookie, _ = _login(app)
    response = app.handle("GET", f"/sources/{entry.source_key}/setup", {"Cookie": cookie}, b"")
    assert response.status == 200
    text = response.body.decode()
    assert 'class="setup-progress"' in text and 'aria-current="step"' in text
    assert '<aside class="setup-sidebar">' in text
    assert '<nav aria-label="Setup progress">' in text
    assert 'class="workspace-header"' in text
    assert 'class="setup-content"' in text
    assert "Provider setup &amp; authorization" in text and "Choose resources" in text
    assert "Review &amp; activate" in text and "Connected" in text
    assert "Authorization ownership" in text and "Next action" in text
    assert entry.official_documentation_url in text
    assert text.index('class="setup-progress"') < text.index("<h1>Provider setup")
    assert mounted.calls == [("GET", "/")]
    assert "bootstrap-secret" not in text and "csrf-secret" not in text


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_unsupported_signal_never_invokes_a_mounted_link_or_activation_handler(method):
    controller = FakeController()
    controller.detail = replace(
        controller.detail,
        key="signal",
        name="Signal",
        authorization_ownership="externally_unsupported",
    )
    controller.get_source = lambda key: controller.detail if key == "signal" else None
    mounted = Mounted()
    app = _app(controller, mounted_apps={"signal": mounted})
    cookie, _ = _login(app)
    response = app.handle(method, "/sources/signal/setup", {"Cookie": cookie}, b"")
    assert response.status in {403, 409}
    assert b"not supported" in response.body
    assert not mounted.calls


def test_post_save_pending_projection_uses_the_new_lifecycle_step_in_the_shared_shell():
    controller = FakeController()

    class Saved(Mounted):
        def handle(self, method, path, headers, body, *, csrf_token):
            controller.detail = replace(
                controller.detail,
                status="Authorization ready",
                current_step="Verify the saved account",
                next_action="Retry verification",
            )
            return SourceOnboardingAdminHttpResponse(
                202,
                {"Content-Type": "text/html"},
                b"<html><head></head><body>Credential saved; projection pending</body></html>",
            )

    app = _app(controller, mounted_apps={"slack": Saved()})
    cookie, _ = _login(app)
    response = app.handle("POST", "/sources/slack/setup/app/configure", {"Cookie": cookie}, b"")
    assert response.status == 202
    assert b"Verify the saved account" in response.body and b"Retry verification" in response.body
    assert b"Credential saved; projection pending" in response.body


def test_progress_read_failure_does_not_hide_acknowledged_custody_or_show_stale_steps():
    controller = FakeController()
    reads = []

    def read(key):
        reads.append(key)
        if len(reads) > 1:
            raise RuntimeError("synthetic progress read unavailable")
        return controller.detail

    class Saved(Mounted):
        def handle(self, *_, **__):
            return SourceOnboardingAdminHttpResponse(
                202,
                {"Content-Type": "text/html"},
                b"<html><head></head><body>Saved; retry verification</body></html>",
            )

    controller.get_source = read
    app = _app(controller, mounted_apps={"slack": Saved()})
    cookie, _ = _login(app)
    response = app.handle("POST", "/sources/slack/setup/app/configure", {"Cookie": cookie}, b"")
    assert response.status == 202 and b"Saved; retry verification" in response.body
    assert b'class="setup-progress"' not in response.body
