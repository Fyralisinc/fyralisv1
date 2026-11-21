from __future__ import annotations

from typing import Any, cast
from urllib.parse import urlencode

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_onboarding_google_workspace_http import (
    GoogleWorkspaceSourceOnboardingHttpApp,
)


class _ServiceBridge:
    def __init__(self, installation: str) -> None:
        self.lifecycle = SourceConnectionLifecycleV1(
            connector_installation_id=installation,
            installation_generation=1,
            canary_item_limit=2,
        )
        self.calls: list[str] = []
        self.available_scopes = (("calendar-scope", "alice@example.com — Team"),)
        self.available_roots = (("root_a", "Executive root"),)
        self.impersonation_subject = "alice@example.com"
        self.access_mapping = (
            (
                "alice@example.com",
                "user",
                "permission-alice",
                "principal-alice",
            ),
        )

    def connect(self, *, installation_generation: int) -> tuple[str, ...]:
        self.calls.append("connect")
        self.lifecycle.record_authorization_ready(
            installation_generation=installation_generation,
            secret_reference=SourceSecretReferenceV1(secret_id="vault://google/key"),
        )
        self.lifecycle.record_authority_verified(
            installation_generation=installation_generation,
            authority_reference="authority",
        )
        return ("scope",)

    def select_calendars(self, *, installation_generation: int, scope_ids: tuple[str, ...]):
        self.calls.append(f"calendar:{scope_ids[0]}")

    def select_roots(self, *, installation_generation: int, root_file_ids: tuple[str, ...]):
        self.calls.append(f"drive:{root_file_ids[0]}")

    def run_canary(self, *, installation_generation: int) -> int:
        self.calls.append("canary")
        return 0

    def mark_ready(self, *, installation_generation: int) -> None:
        self.calls.append("ready")

    def activate(self, *, installation_generation: int) -> None:
        self.calls.append("activate")


class _GmailApp:
    def __init__(self) -> None:
        self.lifecycle = SourceConnectionLifecycleV1(
            connector_installation_id="gmail", installation_generation=1, canary_item_limit=2
        )

    def handle(self, method, path, headers, body, *, csrf_token):
        from fyralis.app.source_onboarding_admin_http import SourceOnboardingAdminHttpResponse

        return SourceOnboardingAdminHttpResponse(200, {}, f"gmail:{path}".encode())


def _app() -> tuple[GoogleWorkspaceSourceOnboardingHttpApp, _ServiceBridge, _ServiceBridge]:
    calendar = _ServiceBridge("calendar")
    drive = _ServiceBridge("drive")
    app = GoogleWorkspaceSourceOnboardingHttpApp(
        gmail_app=cast(Any, _GmailApp()),
        calendar_bridge=cast(Any, calendar),
        drive_bridge=cast(Any, drive),
        origin="https://fyralis.example",
    )
    return app, calendar, drive


def test_workspace_overview_is_truthful_about_three_independent_services() -> None:
    app, _calendar, _drive = _app()
    response = app.handle("GET", "/", {}, b"", csrf_token="csrf")
    body = response.body.decode()
    assert response.status == 200
    assert "Gmail, Calendar and Drive share one deployment DWD authority" in body
    assert "activate independently" in body
    assert "/sources/google_workspace/setup/gmail" in body
    assert "/sources/google_workspace/setup/calendar" in body
    assert "/sources/google_workspace/setup/drive" in body
    assert "alice@example.com" not in body


def test_workspace_routes_gmail_and_guards_calendar_and_drive_actions() -> None:
    app, calendar, drive = _app()
    gmail = app.handle("GET", "/gmail", {}, b"", csrf_token="csrf")
    assert gmail.body == b"gmail:/"

    headers = {
        "origin": "https://fyralis.example",
        "content-type": "application/x-www-form-urlencoded",
    }
    calendar_connect = app.handle(
        "POST",
        "/calendar/connect",
        headers,
        urlencode({"csrf_token": "csrf", "generation": "1"}).encode(),
        csrf_token="csrf",
    )
    drive_connect = app.handle(
        "POST",
        "/drive/connect",
        headers,
        urlencode({"csrf_token": "csrf", "generation": "1"}).encode(),
        csrf_token="csrf",
    )
    assert calendar_connect.status == drive_connect.status == 303
    assert calendar.calls == ["connect"]
    assert drive.calls == ["connect"]

    wrong_origin = app.handle(
        "POST",
        "/drive/selection",
        headers | {"origin": "https://wrong.example"},
        urlencode({"csrf_token": "csrf", "generation": "1", "root": "root_a"}).encode(),
        csrf_token="csrf",
    )
    assert wrong_origin.status == 403
    assert drive.calls == ["connect"]


def test_workspace_selection_pages_expose_subject_calendar_and_drive_ceiling_context() -> None:
    app, calendar, drive = _app()
    for bridge in (calendar, drive):
        bridge.lifecycle.record_authorization_ready(
            installation_generation=1,
            secret_reference=SourceSecretReferenceV1(secret_id="vault://google/key"),
        )
        bridge.lifecycle.record_authority_verified(
            installation_generation=1, authority_reference="authority"
        )
    calendar_page = app.handle("GET", "/calendar", {}, b"", csrf_token="csrf").body.decode()
    drive_page = app.handle("GET", "/drive", {}, b"", csrf_token="csrf").body.decode()
    assert "alice@example.com — Team" in calendar_page
    assert "Select calendars for each subject" in calendar_page
    assert "Reads impersonate alice@example.com" in drive_page
    assert "Each root keeps its deployment-owned access ceiling" in drive_page
    assert "developers.google.com/workspace/drive/api/guides/manage-shareddrives" in drive_page
    assert "admin/directory/v1/guides/authorizing" in drive_page
    assert "permissions/getIdForEmail" in drive_page


def test_drive_action_required_explains_successor_generation_reconnect() -> None:
    app, _calendar, drive = _app()
    drive.lifecycle.record_authorization_ready(
        installation_generation=1,
        secret_reference=SourceSecretReferenceV1(secret_id="vault://google/key"),
    )
    drive.lifecycle.record_authority_verified(
        installation_generation=1, authority_reference="authority"
    )
    drive.lifecycle.record_scope_selected(
        installation_generation=1, scope_ids=("root_a",)
    )
    drive.lifecycle.record_bounded_canary_passed(
        installation_generation=1, item_count=0
    )
    drive.lifecycle.record_ready(installation_generation=1)
    drive.lifecycle.activate(installation_generation=1)
    drive.lifecycle.require_action(installation_generation=1)

    page = app.handle("GET", "/drive", {}, b"", csrf_token="csrf").body.decode()

    assert "Drive acquisition is fenced" in page
    assert "No further content is acquired" in page
    assert "directory_bindings" in page
    assert "installation_generation" not in page
    assert "redeploy" not in page
    assert "start reviewed reconnect" in page
    assert "successor" in page
