from __future__ import annotations

from pathlib import Path
from urllib.parse import urlencode

from fyralis.app.source_onboarding_jira_http import JiraSourceOnboardingHttpApp
from tests.app.test_source_onboarding_jira import (
    FIXTURES,
    _bridge,
    _discovery_responses,
)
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
    return app.handle(
        "POST",
        path,
        HEADERS,
        urlencode(values).encode(),
        csrf_token="csrf-token",
    )


def test_jira_http_never_renders_or_redirects_with_the_api_token(tmp_path: Path) -> None:
    with mock_source(_discovery_responses()) as (base_url, _requests):
        app = JiraSourceOnboardingHttpApp(
            _bridge(tmp_path, base_url),
            installation_generation=3,
            origin="https://fyralis.example",
        )
        page = app.handle("GET", "/", {}, b"", csrf_token="csrf-token")
        assert page.status == 200
        assert b'type="password"' in page.body
        response = _post(
            app,
            "/credentials",
            [
                ("csrf_token", "csrf-token"),
                ("generation", "3"),
                ("site_url", "https://synthetic.atlassian.net"),
                ("account_email", "owner@example.invalid"),
                ("api_token", "synthetic-jira-token"),
            ],
        )
        assert response.status == 303
        assert response.headers == {"Location": "/sources/jira/setup"}
        selection = app.handle("GET", "/", {}, b"", csrf_token="csrf-token")

    assert selection.status == 200
    assert b"Atlas Engineering" in selection.body
    assert b"synthetic-jira-token" not in selection.body
    assert b"owner@example.invalid" not in selection.body


def test_jira_http_runs_selection_canary_review_and_activation(tmp_path: Path) -> None:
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
        assert _post(
            app,
            "/credentials",
            [
                ("csrf_token", "csrf-token"),
                ("generation", "3"),
                ("site_url", "https://synthetic.atlassian.net"),
                ("account_email", "owner@example.invalid"),
                ("api_token", "synthetic-jira-token"),
            ],
        ).status == 303
        assert _post(
            app,
            "/selection",
            [
                ("csrf_token", "csrf-token"),
                ("generation", "3"),
                ("resource_id", "10001"),
            ],
        ).status == 303
        assert _post(
            app,
            "/canary",
            [("csrf_token", "csrf-token"), ("generation", "3")],
        ).status == 303
        canary = app.handle("GET", "/", {}, b"", csrf_token="csrf-token")
        assert b"returned 1 issue(s)" in canary.body
        assert _post(
            app,
            "/ready",
            [("csrf_token", "csrf-token"), ("generation", "3")],
        ).status == 303
        assert _post(
            app,
            "/activate",
            [("csrf_token", "csrf-token"), ("generation", "3")],
        ).status == 303
        connected = app.handle("GET", "/", {}, b"", csrf_token="csrf-token")

    assert b"Jira connected" in connected.body
    assert (tmp_path / "active" / "jira-installation.json").is_file()


def test_jira_http_rejects_bad_origin_csrf_generation_and_extra_fields(tmp_path: Path) -> None:
    with mock_source([]) as (base_url, _requests):
        app = JiraSourceOnboardingHttpApp(
            _bridge(tmp_path, base_url),
            installation_generation=3,
            origin="https://fyralis.example",
        )
        body = urlencode(
            {
                "csrf_token": "wrong",
                "generation": "3",
                "site_url": "https://synthetic.atlassian.net",
                "account_email": "owner@example.invalid",
                "api_token": "synthetic-jira-token",
            }
        ).encode()
        rejected = app.handle(
            "POST", "/credentials", HEADERS, body, csrf_token="csrf-token"
        )
        assert rejected.status == 403
        wrong_origin = app.handle(
            "POST",
            "/credentials",
            {**HEADERS, "origin": "https://evil.invalid"},
            body,
            csrf_token="csrf-token",
        )
        assert wrong_origin.status == 403
        extra = _post(
            app,
            "/credentials",
            [
                ("csrf_token", "csrf-token"),
                ("generation", "3"),
                ("site_url", "https://synthetic.atlassian.net"),
                ("account_email", "owner@example.invalid"),
                ("api_token", "synthetic-jira-token"),
                ("unexpected", "value"),
            ],
        )
        assert extra.status == 400
        stale = _post(
            app,
            "/credentials",
            [
                ("csrf_token", "csrf-token"),
                ("generation", "4"),
                ("site_url", "https://synthetic.atlassian.net"),
                ("account_email", "owner@example.invalid"),
                ("api_token", "synthetic-jira-token"),
            ],
        )
        assert stale.status == 400
