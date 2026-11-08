"""One Workspace setup surface with independently activated native services."""

from __future__ import annotations

import html
import secrets
from collections.abc import Mapping
from urllib.parse import parse_qs, urlsplit

from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_onboarding import TrialOnboardingError
from fyralis.app.source_onboarding_admin_http import SourceOnboardingAdminHttpResponse
from fyralis.app.source_onboarding_google_calendar import (
    GoogleCalendarSourceOnboardingBridgeV1,
)
from fyralis.app.source_onboarding_google_drive import GoogleDriveSourceOnboardingBridgeV1
from fyralis.app.source_onboarding_google_gmail_http import GoogleGmailSourceOnboardingHttpApp

_FORM_CONTENT_TYPE = "application/x-www-form-urlencoded"
_MAX_FORM_BYTES = 65_536
_PREFIX = "/sources/google_workspace/setup"


class GoogleWorkspaceSourceOnboardingHttpApp:
    """Render Gmail, Calendar and Drive as three honest activation units."""

    def __init__(
        self,
        *,
        gmail_app: GoogleGmailSourceOnboardingHttpApp,
        calendar_bridge: GoogleCalendarSourceOnboardingBridgeV1,
        drive_bridge: GoogleDriveSourceOnboardingBridgeV1,
        origin: str | None = None,
    ) -> None:
        self._gmail = gmail_app
        self._calendar = calendar_bridge
        self._drive = drive_bridge
        self._origin = origin.rstrip("/") if origin is not None else None

    @staticmethod
    def allows_unauthenticated(_method: str, _path: str) -> bool:
        return False

    def handle(
        self,
        method: str,
        path: str,
        headers: Mapping[str, str],
        body: bytes,
        *,
        csrf_token: str,
    ) -> SourceOnboardingAdminHttpResponse:
        method = method.upper()
        parsed = urlsplit(path)
        if parsed.query:
            return self._text(404, "source setup route not found\n")
        if method == "GET" and parsed.path == "/":
            return self._html(200, self._overview())
        service, separator, remainder = parsed.path.removeprefix("/").partition("/")
        subpath = "/" + remainder if separator else "/"
        if service == "gmail":
            return self._gmail.handle(method, subpath, headers, body, csrf_token=csrf_token)
        if service not in {"calendar", "drive"}:
            return self._text(404, "source setup route not found\n")
        if method == "GET" and subpath == "/":
            return self._html(200, self._service_page(service, csrf_token))
        if method == "POST" and subpath in {
            "/connect",
            "/selection",
            "/canary",
            "/ready",
            "/activate",
        }:
            return self._action(service, subpath, headers, body, csrf_token=csrf_token)
        return self._text(404, "source setup route not found\n")

    def _action(
        self,
        service: str,
        action: str,
        headers: Mapping[str, str],
        body: bytes,
        *,
        csrf_token: str,
    ) -> SourceOnboardingAdminHttpResponse:
        if self._origin is not None and headers.get("origin") != self._origin:
            return self._text(403, "request origin rejected\n")
        if headers.get("content-type", "").partition(";")[0].strip().lower() != (
            _FORM_CONTENT_TYPE
        ):
            return self._text(415, "form content type required\n")
        bridge = self._calendar if service == "calendar" else self._drive
        try:
            form = self._form(body)
            scope_field = "calendar" if service == "calendar" else "root"
            expected = {"csrf_token", "generation"}
            if action == "/selection":
                expected.add(scope_field)
            if set(form) != expected:
                raise ValueError("Google Workspace source form fields are invalid")
            if not secrets.compare_digest(self._one(form, "csrf_token"), csrf_token):
                return self._text(403, "csrf token required\n")
            generation = int(self._one(form, "generation"))
            if generation != bridge.lifecycle.snapshot.installation_generation:
                raise ValueError("Google Workspace source generation is stale")
            if action == "/connect":
                bridge.connect(installation_generation=generation)
            elif action == "/selection":
                selected = tuple(sorted(set(form.get(scope_field, ()))))
                if not selected:
                    raise ValueError("at least one source scope is required")
                if service == "calendar":
                    self._calendar.select_calendars(
                        installation_generation=generation, scope_ids=selected
                    )
                else:
                    self._drive.select_roots(
                        installation_generation=generation, root_file_ids=selected
                    )
            elif action == "/canary":
                bridge.run_canary(installation_generation=generation)
            elif action == "/ready":
                bridge.mark_ready(installation_generation=generation)
            elif action == "/activate":
                bridge.activate(installation_generation=generation)
            else:
                raise ValueError("Google Workspace source action is unavailable")
        except (TrialOnboardingError, UnicodeDecodeError, ValueError):
            return self._html(
                400,
                self._service_page(
                    service,
                    csrf_token,
                    failure=f"Google Workspace {service.title()} setup failed safely.",
                ),
            )
        return self._redirect(f"{_PREFIX}/{service}")

    def _overview(self) -> str:
        cards = "".join(
            '<article class="service">'
            f"<h2>{html.escape(name)}</h2>"
            f'<p class="status">{html.escape(self._status(bridge.lifecycle.snapshot.state))}</p>'
            f"<p>{html.escape(description)}</p>"
            f'<a href="{_PREFIX}/{key}">Open {html.escape(name)} setup</a>'
            "</article>"
            for key, name, bridge, description in (
                (
                    "gmail",
                    "Gmail",
                    self._gmail,
                    "Explicit mailboxes and Gmail filters.",
                ),
                (
                    "calendar",
                    "Calendar",
                    self._calendar,
                    "Explicit calendars for each impersonated Workspace subject.",
                ),
                (
                    "drive",
                    "Drive",
                    self._drive,
                    "One impersonation subject and explicit trusted roots with access ceilings.",
                ),
            )
        )
        return self._document(
            "<h1>Google Workspace</h1>"
            "<p>Gmail, Calendar and Drive share one deployment DWD authority but activate "
            "independently. Activating one service never activates another.</p>"
            '<p>A Workspace super administrator must configure domain-wide delegation once. '
            '<a href="https://support.google.com/a/answer/162106" target="_blank" '
            'rel="noopener noreferrer">Open Google\'s official instructions</a>.</p>'
            f'<div class="grid">{cards}</div>'
        )

    def _service_page(self, service: str, csrf_token: str, *, failure: str | None = None) -> str:
        bridge = self._calendar if service == "calendar" else self._drive
        state = bridge.lifecycle.snapshot.state
        failure_html = f'<p class="error">{html.escape(failure)}</p>' if failure else ""
        name = service.title()
        if state in {SourceConnectionStateV1.SETUP, SourceConnectionStateV1.AUTHORIZATION_READY}:
            content = self._step(
                service,
                f"Connect Google Workspace {name}",
                "Verify the deployment DWD authority while ingestion stays disabled.",
                "/connect",
                f"Verify delegation and discover {name} scope",
                csrf_token,
            )
            content += (
                '<p><a href="https://support.google.com/a/answer/162106" target="_blank" '
                'rel="noopener noreferrer">Open Google domain-wide delegation instructions</a>.'
                "</p>"
            )
        elif state is SourceConnectionStateV1.AUTHORITY_VERIFIED:
            content = self._selection(service, csrf_token)
        elif state is SourceConnectionStateV1.SCOPE_SELECTED:
            content = self._step(
                service,
                f"{name} scope saved",
                "The service remains disabled. Run one bounded read over the first selection.",
                "/canary",
                f"Run bounded {name} canary",
                csrf_token,
            )
        elif state is SourceConnectionStateV1.CANARY_PASSED:
            content = self._step(
                service,
                f"{name} canary passed",
                "The disabled canary returned "
                f"{bridge.lifecycle.snapshot.canary_item_count} item(s).",
                "/ready",
                "Approve this result",
                csrf_token,
            )
        elif state is SourceConnectionStateV1.READY:
            content = self._step(
                service,
                f"{name} is ready",
                f"Activation enables only this reviewed {name} generation and scope.",
                "/activate",
                f"Activate {name} ingestion",
                csrf_token,
            )
        elif state in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}:
            content = (
                f"<h1>Google Workspace {name} connected</h1>"
                f"<p>{name} is active. Other Workspace services retain their own states.</p>"
            )
        elif state is SourceConnectionStateV1.ACTION_REQUIRED and service == "drive":
            content = (
                "<h1>Google Workspace Drive acquisition is fenced</h1>"
                "<p>Fyralis stopped Drive reads because the reviewed credential, Directory "
                "identity mapping or provider permission authority could not be revalidated. "
                "No further content is acquired in this generation.</p>"
                "<p>Confirm the administrator and service-account delegation in Google Admin, "
                "update the deployment-owned <code>directory_bindings</code> if company users or "
                "groups changed, increment <code>installation_generation</code>, redeploy, and "
                "complete discovery, canary and approval for the successor generation. Do not "
                "edit the active installation or permission-policy files.</p>"
                '<p><a href="https://support.google.com/a/answer/162106" target="_blank" '
                'rel="noopener noreferrer">Review domain-wide delegation</a> and '
                '<a href="https://developers.google.com/workspace/admin/directory/v1/guides/'
                'authorizing" target="_blank" rel="noopener noreferrer">Directory read-only '
                "scope requirements</a>.</p>"
            )
        else:
            content = f"<h1>Google Workspace {name} needs attention</h1>"
        return self._document(f"{failure_html}{content}")

    def _selection(self, service: str, csrf_token: str) -> str:
        if service == "calendar":
            field = "calendar"
            rows = self._calendar.available_scopes
            title = "Select calendars for each subject"
            detail = "Only provider-visible calendars in the deployment mapping are shown."
            provider_help = (
                "https://developers.google.com/workspace/calendar/api/v3/reference/calendarList/list",
                "Review Google's Calendar list API",
            )
        else:
            field = "root"
            rows = self._drive.available_roots
            title = "Select trusted Drive roots"
            detail = (
                f"Reads impersonate {self._drive.impersonation_subject}. Each root keeps its "
                "deployment-owned access ceiling."
            )
            mappings = self._drive.access_mapping
            detail += (
                f" {len(mappings)} active Directory user/group binding(s) have verified Google "
                "permission IDs and reviewed Fyralis access subjects; unmapped users, groups, "
                "domains and public links remain hidden."
            )
            provider_help = (
                "https://developers.google.com/workspace/drive/api/guides/manage-shareddrives",
                "Review Google's Shared Drive discovery rules",
            )
            detail += (
                " Directory bindings require Google's read-only users and groups scopes; Drive "
                "permission IDs are resolved from each reviewed company email."
            )
        options = "".join(
            '<label class="resource"><input type="checkbox" '
            f'name="{field}" value="{html.escape(value, quote=True)}">'
            f"{html.escape(label)}</label>"
            for value, label in rows
        )
        if not options:
            raise TrialOnboardingError("no approved Google Workspace scope is available")
        identity_help = (
            '<p><a href="https://developers.google.com/workspace/admin/directory/v1/guides/'
            'authorizing" target="_blank" rel="noopener noreferrer">Review Google Directory '
            'read-only scopes</a> and <a href="https://developers.google.com/workspace/drive/'
            'api/reference/rest/v2/permissions/getIdForEmail" target="_blank" '
            'rel="noopener noreferrer">Drive permission-ID resolution</a>.</p>'
            if service == "drive"
            else ""
        )
        return (
            f"<h1>{html.escape(title)}</h1><p>{html.escape(detail)}</p>"
            f'<p><a href="{provider_help[0]}" target="_blank" rel="noopener noreferrer">'
            f"{html.escape(provider_help[1])}</a>.</p>"
            f"{identity_help}"
            f'<form method="post" action="{_PREFIX}/{service}/selection">'
            f"{self._hidden(csrf_token, self._generation(service))}{options}"
            f'<button type="submit">Save {html.escape(service.title())} scope</button></form>'
        )

    def _step(
        self,
        service: str,
        title: str,
        description: str,
        action: str,
        label: str,
        csrf_token: str,
    ) -> str:
        return (
            f"<h1>{html.escape(title)}</h1><p>{html.escape(description)}</p>"
            f'<form method="post" action="{_PREFIX}/{service}{action}">'
            f"{self._hidden(csrf_token, self._generation(service))}"
            f'<button type="submit">{html.escape(label)}</button></form>'
        )

    def _generation(self, service: str) -> int:
        bridge = self._calendar if service == "calendar" else self._drive
        return bridge.lifecycle.snapshot.installation_generation

    @staticmethod
    def _status(state: SourceConnectionStateV1) -> str:
        return state.value.replace("_", " ").title()

    @staticmethod
    def _hidden(csrf_token: str, generation: int) -> str:
        return (
            f'<input type="hidden" name="csrf_token" value="{html.escape(csrf_token, quote=True)}">'
            f'<input type="hidden" name="generation" value="{generation}">'
        )

    @staticmethod
    def _form(body: bytes) -> dict[str, list[str]]:
        if len(body) > _MAX_FORM_BYTES:
            raise ValueError("Google Workspace source form exceeded byte bound")
        return parse_qs(
            body.decode("utf-8"),
            keep_blank_values=False,
            strict_parsing=True,
            max_num_fields=100_010,
        )

    @staticmethod
    def _one(form: Mapping[str, list[str]], name: str) -> str:
        values = form.get(name)
        if values is None or len(values) != 1 or not values[0]:
            raise ValueError(f"Google Workspace source field {name} is invalid")
        return values[0]

    @staticmethod
    def _document(content: str) -> str:
        return (
            '<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            "<title>Fyralis — Google Workspace setup</title>"
            "<style>.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:16px}"
            ".service,.resource{display:block;border:1px solid #cbd5e1;padding:16px;margin:8px 0}"
            ".status{font-weight:700}.error{color:#9f1239}</style></head><body><main>"
            f'<p><a href="/sources/google_workspace">Back to Google Workspace</a></p>{content}'
            "</main></body></html>"
        )

    @staticmethod
    def _html(status: int, value: str) -> SourceOnboardingAdminHttpResponse:
        return SourceOnboardingAdminHttpResponse(
            status=status,
            headers={"Content-Type": "text/html; charset=utf-8"},
            body=value.encode(),
        )

    @staticmethod
    def _text(status: int, value: str) -> SourceOnboardingAdminHttpResponse:
        return SourceOnboardingAdminHttpResponse(
            status=status,
            headers={"Content-Type": "text/plain; charset=utf-8"},
            body=value.encode(),
        )

    @staticmethod
    def _redirect(location: str) -> SourceOnboardingAdminHttpResponse:
        return SourceOnboardingAdminHttpResponse(
            status=303,
            headers={"Location": location},
            body=b"",
        )


__all__ = ["GoogleWorkspaceSourceOnboardingHttpApp"]
