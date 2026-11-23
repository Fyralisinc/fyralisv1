from __future__ import annotations

from pathlib import Path
from urllib.parse import urlencode

import pytest

from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_onboarding_jira_http import JiraSourceOnboardingHttpApp
from tests.app.test_source_onboarding_jira import FIXTURES, _bridge, _discovery_responses
from tests.connectors.test_source_http import mock_source

HEADERS = {
    "content-type": "application/x-www-form-urlencoded",
    "origin": "https://fyralis.example",
}


def _post(
    app: JiraSourceOnboardingHttpApp,
    path: str,
    values: list[tuple[str, str]],
):
    return app.handle("POST", path, HEADERS, urlencode(values).encode(), csrf_token="csrf-token")


def _callback(app: JiraSourceOnboardingHttpApp):
    return app.handle(
        "GET",
        "/oauth/callback?state=one-use-state&code=provider-code",
        {},
        b"",
        csrf_token="csrf-token",
    )


def test_jira_http_authorizes_without_customer_credentials(tmp_path: Path) -> None:
    with mock_source([]) as (base_url, _requests):
        app = JiraSourceOnboardingHttpApp(
            _bridge(tmp_path, base_url),
            installation_generation=3,
            origin="https://fyralis.example",
        )
        page = app.handle("GET", "/", {}, b"", csrf_token="csrf-token")
        started = app.handle("GET", "/oauth/start", {}, b"", csrf_token="csrf-token")
        callback = _callback(app)
        selection = app.handle("GET", "/", {}, b"", csrf_token="csrf-token")

    assert page.status == 200
    assert b"Continue with Atlassian" in page.body
    assert b'type="password"' not in page.body
    assert b"api_token" not in page.body
    assert started.status == 303
    assert started.headers["Location"].startswith("https://auth.atlassian.invalid/")
    assert callback.status == 303
    assert selection.status == 200
    assert b"Synthetic Jira" in selection.body
    assert b"synthetic-jira-token" not in selection.body
    assert b"synthetic-jira-refresh" not in selection.body


def test_jira_http_runs_callback_site_scope_canary_review_and_activation(
    tmp_path: Path,
) -> None:
    responses = [
        *_discovery_responses(),
        (200, {}, (FIXTURES / "myself.json").read_bytes()),
        (200, {}, (FIXTURES / "issues_page_1.json").read_bytes()),
    ]
    with mock_source(responses) as (base_url, _requests):
        app = JiraSourceOnboardingHttpApp(
            _bridge(tmp_path, base_url),
            installation_generation=3,
            origin="https://fyralis.example",
        )
        assert _callback(app).status == 303
        selected = _post(
            app,
            "/site",
            [("csrf_token", "csrf-token"), ("generation", "3"), ("cloud_id", "cloud-123")],
        )
        assert selected.status == 303
        assert selected.headers == {"Location": "/sources/jira/setup"}
        projects = app.handle("GET", "/", {}, b"", csrf_token="csrf-token")
        assert projects.status == 200
        assert b"Atlas Engineering" in projects.body
        assert b"synthetic-jira-token" not in projects.body
        assert b"synthetic-jira-refresh" not in projects.body
        assert b"owner@example.invalid" not in projects.body
        assert (
            _post(
                app,
                "/selection",
                [
                    ("csrf_token", "csrf-token"),
                    ("generation", "3"),
                    ("resource_id", "10001"),
                ],
            ).status
            == 303
        )
        assert (
            _post(app, "/canary", [("csrf_token", "csrf-token"), ("generation", "3")]).status == 303
        )
        canary = app.handle("GET", "/", {}, b"", csrf_token="csrf-token")
        assert b"returned 1 issue(s)" in canary.body
        request_count = len(_requests)
        common = [("csrf_token", "csrf-token"), ("generation", "3")]
        assert _post(app, "/canary", common).status == 303
        assert len(_requests) == request_count
        assert _post(app, "/canary", [("csrf_token", "wrong"), ("generation", "3")]).status == 403
        assert (
            _post(app, "/canary", [("csrf_token", "csrf-token"), ("generation", "2")]).status == 400
        )
        assert len(_requests) == request_count
        current = app.handle("GET", "/", {}, b"", csrf_token="csrf-token")
        assert b"Jira canary passed" in current.body
        assert b"work sample validation failed" not in current.body
        assert (
            _post(app, "/ready", [("csrf_token", "csrf-token"), ("generation", "3")]).status == 303
        )
        assert (
            _post(app, "/activate", [("csrf_token", "csrf-token"), ("generation", "3")]).status
            == 303
        )
        connected = app.handle("GET", "/", {}, b"", csrf_token="csrf-token")

    assert b"Jira connected" in connected.body
    assert (tmp_path / "active" / "jira-installation.json").is_file()


@pytest.mark.parametrize(
    "permission_response",
    [
        b'{"permissions":{"ADMINISTER":{"havePermission":false}}}',
        b'{"permissions":{"ADMINISTER":{"havePermission":"true"}}}',
        b'{"permissions":{}}',
    ],
)
def test_jira_http_requires_administrator_then_explicit_reauthorization_completes(
    tmp_path: Path,
    permission_response: bytes,
) -> None:
    responses = [
        (200, {}, permission_response),
        *_discovery_responses(),
        (200, {}, (FIXTURES / "myself.json").read_bytes()),
        (200, {}, (FIXTURES / "issues_page_1.json").read_bytes()),
    ]
    with mock_source(responses) as (base_url, requests):
        bridge = _bridge(tmp_path, base_url)
        app = JiraSourceOnboardingHttpApp(
            bridge, installation_generation=3, origin="https://fyralis.example"
        )
        site = [("csrf_token", "csrf-token"), ("generation", "3"), ("cloud_id", "cloud-123")]
        assert _callback(app).status == 303
        denied = _post(app, "/site", site)
        assert denied.status == 400
        assert b"Reconnect Jira" in denied.body and b"Administer Jira" in denied.body
        assert bridge.lifecycle.snapshot.state is SourceConnectionStateV1.AUTHORIZATION_READY
        assert bridge.inventory is None
        assert len(requests) == 1
        assert not (tmp_path / "active" / "jira-installation.json").exists()
        # The administrator explicitly retries OAuth after correcting the authorizing account.
        assert app.handle("GET", "/oauth/start", {}, b"", csrf_token="csrf-token").status == 303
        assert _callback(app).status == 303
        assert _post(app, "/site", site).status == 303
        assert (
            _post(
                app,
                "/selection",
                [("csrf_token", "csrf-token"), ("generation", "3"), ("resource_id", "10001")],
            ).status
            == 303
        )
        for step in ("canary", "ready", "activate"):
            assert (
                _post(app, f"/{step}", [("csrf_token", "csrf-token"), ("generation", "3")]).status
                == 303
            )
        assert bridge.lifecycle.snapshot.state is SourceConnectionStateV1.ACTIVE
        assert len(requests) == 6


def test_jira_http_rejects_bad_callback_origin_csrf_generation_and_fields(
    tmp_path: Path,
) -> None:
    with mock_source([]) as (base_url, _requests):
        app = JiraSourceOnboardingHttpApp(
            _bridge(tmp_path, base_url),
            installation_generation=3,
            origin="https://fyralis.example",
        )
        assert (
            app.handle(
                "GET",
                "/oauth/callback?state=one-use-state&code=provider-code&extra=x",
                {},
                b"",
                csrf_token="csrf-token",
            ).status
            == 400
        )
        values = [
            ("csrf_token", "wrong"),
            ("generation", "3"),
            ("cloud_id", "cloud-123"),
        ]
        body = urlencode(values).encode()
        assert app.handle("POST", "/site", HEADERS, body, csrf_token="csrf-token").status == 403
        assert (
            app.handle(
                "POST",
                "/site",
                {**HEADERS, "origin": "https://evil.invalid"},
                body,
                csrf_token="csrf-token",
            ).status
            == 403
        )
        assert (
            _post(
                app,
                "/site",
                [
                    ("csrf_token", "csrf-token"),
                    ("generation", "3"),
                    ("cloud_id", "cloud-123"),
                    ("unexpected", "value"),
                ],
            ).status
            == 400
        )
        assert (
            _post(
                app,
                "/site",
                [
                    ("csrf_token", "csrf-token"),
                    ("generation", "4"),
                    ("cloud_id", "cloud-123"),
                ],
            ).status
            == 400
        )


def test_jira_native_canary_retries_corrected_work_in_same_authorized_scope(tmp_path: Path) -> None:
    from fyralis.connectors.runtime import TrialFileCustody

    responses = [
        *_discovery_responses(),
        (200, {}, (FIXTURES / "myself.json").read_bytes()),
        (200, {}, b'{"isLast":true,"issues":[{"id":"20001"}]}'),
        (200, {}, (FIXTURES / "myself.json").read_bytes()),
        (200, {}, (FIXTURES / "issues_page_1.json").read_bytes()),
    ]
    with mock_source(responses) as (base_url, requests):
        bridge = _bridge(tmp_path, base_url)
        app = JiraSourceOnboardingHttpApp(
            bridge, installation_generation=3, origin="https://fyralis.example"
        )
        common = [("csrf_token", "csrf-token"), ("generation", "3")]
        assert _callback(app).status == 303
        assert _post(app, "/site", [*common, ("cloud_id", "cloud-123")]).status == 303
        assert _post(app, "/selection", [*common, ("resource_id", "10001")]).status == 303
        selected = bridge.lifecycle.snapshot
        rejected = _post(app, "/canary", common)
        assert rejected.status == 400
        assert b"Run bounded canary" in rejected.body
        assert b"failed" in rejected.body
        assert bridge.lifecycle.snapshot == selected
        assert selected.state is SourceConnectionStateV1.SCOPE_SELECTED
        assert not (tmp_path / "active" / "jira-installation.json").exists()
        attempts = list((tmp_path / "disabled").glob("jira-canary-g3-*"))
        assert len(attempts) == 1
        failed = TrialFileCustody(attempts[0])
        assert not failed.is_sealed()
        assert len(failed.read_resource_pages("jira", "canary:issues:10001")) == 1
        # Correct the provider response and explicitly retry the same native canary action.
        assert _post(app, "/canary", common).status == 303
        assert bridge.lifecycle.snapshot.state is SourceConnectionStateV1.CANARY_PASSED
        assert bridge.lifecycle.snapshot.selected_scope_ids == selected.selected_scope_ids
        assert bridge.lifecycle.snapshot.authority_reference == selected.authority_reference
        assert len(requests) == 7
        attempts = list((tmp_path / "disabled").glob("jira-canary-g3-*"))
        assert len(attempts) == 2
        assert sum(TrialFileCustody(path).is_sealed() for path in attempts) == 1
        assert not (tmp_path / "active" / "jira-installation.json").exists()
        assert _post(app, "/ready", common).status == 303
        assert _post(app, "/activate", common).status == 303
        assert bridge.lifecycle.snapshot.state is SourceConnectionStateV1.ACTIVE
        assert len(requests) == 7
    assert failed.read_resource_pages("jira", "canary:issues:10001")
