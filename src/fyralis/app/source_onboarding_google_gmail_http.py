"""Google Workspace Gmail DWD setup mounted behind the shared Sources hub."""

from __future__ import annotations

import html
import secrets
from collections.abc import Callable, Mapping
from urllib.parse import parse_qs, urlsplit

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
)
from fyralis.app.source_onboarding import TrialOnboardingError
from fyralis.app.source_onboarding_admin_http import SourceOnboardingAdminHttpResponse
from fyralis.app.source_onboarding_credential_custody import SourceCredentialCustodyError
from fyralis.app.source_onboarding_google_gmail import GoogleGmailSourceOnboardingBridgeV1

_FORM_CONTENT_TYPE = "application/x-www-form-urlencoded"
_MAX_FORM_BYTES = 65_536


class GoogleGmailSourceOnboardingHttpApp:
    """Secret-free DWD forms sharing the hub's authenticated operator session."""

    def __init__(
        self,
        bridge: GoogleGmailSourceOnboardingBridgeV1,
        *,
        installation_generation: int,
        origin: str | None = None,
        route_prefix: str = "/sources/google_workspace/setup",
        reconnect: Callable[[], None] | None = None,
        credential_ready: Callable[[], None] | None = None,
    ) -> None:
        if type(installation_generation) is not int or installation_generation < 1:
            raise ValueError("Gmail onboarding installation generation is invalid")
        self._bridge = bridge
        self._reconnect = reconnect
        self._credential_ready = credential_ready
        self._generation = installation_generation
        self._origin = origin.rstrip("/") if origin is not None else None
        if not route_prefix.startswith("/") or route_prefix.endswith("/"):
            raise ValueError("Gmail onboarding route prefix is invalid")
        self._route_prefix = route_prefix

    @staticmethod
    def allows_unauthenticated(_method: str, _path: str) -> bool:
        return False

    @property
    def lifecycle(self) -> SourceConnectionLifecycleV1:
        """Expose the source-owned lifecycle for aggregate Workspace status rendering."""
        return self._bridge.lifecycle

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
        if method == "GET" and parsed.path == "/" and not parsed.query:
            return self._html(200, self._page(csrf_token))
        if (
            method == "POST"
            and parsed.path
            in {"/connect", "/selection", "/canary", "/ready", "/activate", "/reconnect"}
            and not parsed.query
        ):
            return self._action(parsed.path, headers, body, csrf_token=csrf_token)
        return self._text(404, "source setup route not found\n")

    def _action(
        self,
        path: str,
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
        try:
            form = self._form(body)
            common = {"csrf_token", "generation"}
            expected = {
                "/reconnect": common,
                "/connect": common,
                "/selection": common | {"mailbox"},
                "/canary": common,
                "/ready": common,
                "/activate": common,
            }[path]
            if set(form) != expected:
                raise ValueError("Google Workspace source form fields are invalid")
            if not secrets.compare_digest(self._one(form, "csrf_token"), csrf_token):
                return self._text(403, "csrf token required\n")
            generation = int(self._one(form, "generation"))
            if generation != self._generation:
                raise ValueError("Google Workspace source generation is stale")
            self._apply(path, form)
        except (SourceCredentialCustodyError, TrialOnboardingError, UnicodeDecodeError, ValueError):
            return self._html(
                400,
                self._page(
                    csrf_token,
                    failure=(
                        "Google Workspace Gmail setup failed safely. Upload or reuse the shared "
                        "key on Workspace setup, check read-only scopes and active administrator "
                        "in Google Directory, then retry verification. Select only displayed "
                        "mailboxes and approve the bounded canary before activation."
                    ),
                ),
            )
        return self._redirect(self._route_prefix)

    def _apply(self, path: str, form: Mapping[str, list[str]]) -> None:
        if path == "/reconnect":
            if self._reconnect is None:
                raise ValueError("reviewed Gmail reconnect is unavailable")
            self._reconnect()
            return
        if path == "/connect":
            if self._credential_ready is not None:
                self._credential_ready()
            self._bridge.connect(installation_generation=self._generation)
            return
        if path == "/selection":
            mailboxes = tuple(sorted(set(form.get("mailbox", ()))))
            if not mailboxes:
                raise ValueError("at least one Gmail mailbox is required")
            self._bridge.select_mailboxes(
                installation_generation=self._generation,
                mailbox_addresses=mailboxes,
            )
            return
        if path == "/canary":
            self._bridge.run_canary(installation_generation=self._generation)
            return
        if path == "/ready":
            self._bridge.mark_ready(installation_generation=self._generation)
            return
        if path == "/activate":
            self._bridge.activate(installation_generation=self._generation)
            return
        raise ValueError("Google Workspace source action is unavailable")

    def _page(self, csrf_token: str, *, failure: str | None = None) -> str:
        snapshot = self._bridge.lifecycle.snapshot
        failure_html = f'<p class="error">{html.escape(failure)}</p>' if failure else ""
        if snapshot.state in {
            SourceConnectionStateV1.SETUP,
            SourceConnectionStateV1.AUTHORIZATION_READY,
        }:
            content = self._step(
                "Connect Google Workspace Gmail",
                (
                    "A Workspace super administrator must already have granted the displayed "
                    "read-only DWD scopes. Fyralis will verify the deployment-supplied service "
                    "account and Directory authority without enabling ingestion."
                ),
                "/connect",
                "Verify delegation and discover mailboxes",
                csrf_token,
            )
            content += (
                '<p><a href="https://support.google.com/a/answer/162106" target="_blank" '
                'rel="noopener noreferrer">Open Google domain-wide delegation instructions</a>.'
                "</p>"
            )
        elif snapshot.state is SourceConnectionStateV1.AUTHORITY_VERIFIED:
            content = self._selection(csrf_token)
        elif snapshot.state is SourceConnectionStateV1.SCOPE_SELECTED:
            content = self._step(
                "Gmail mailbox scope saved",
                (
                    "The Gmail installation remains disabled. Run one bounded read over the "
                    "first selected mailbox."
                ),
                "/canary",
                "Run bounded Gmail canary",
                csrf_token,
            )
        elif snapshot.state is SourceConnectionStateV1.CANARY_PASSED:
            content = self._step(
                "Gmail canary passed",
                f"The disabled canary returned {snapshot.canary_item_count} message reference(s).",
                "/ready",
                "Approve this result",
                csrf_token,
            )
        elif snapshot.state is SourceConnectionStateV1.READY:
            content = self._step(
                "Gmail is ready",
                "Activation enables only the reviewed DWD authority, mailboxes and generation.",
                "/activate",
                "Activate Gmail ingestion",
                csrf_token,
            )
        elif snapshot.state in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}:
            content = (
                "<h1>Google Workspace Gmail connected</h1>"
                "<p>Gmail is active. Calendar and Drive require separate source-owned setup and "
                "are not activated by this connection.</p>"
            )
        else:
            content = (
                "<h1>Google Workspace Gmail needs attention</h1>"
                "<p>Review it from the Sources hub.</p>"
            )
        if self._reconnect is not None and snapshot.state is not SourceConnectionStateV1.SETUP:
            content += self._step(
                "Review Gmail reconnect",
                "Stop this Gmail generation and start a disabled successor using the same "
                "deployment-supplied DWD key. Reverify Directory authority and review "
                "mailboxes, canary and activation. Calendar and Drive are unchanged.",
                "/reconnect",
                "Start reviewed Gmail reconnect",
                csrf_token,
            )
            content += (
                "<p>For global deauthorization, a Workspace super administrator must open "
                '<a href="https://admin.google.com/ac/owl/domainwidedelegation" '
                'target="_blank" rel="noopener noreferrer">'
                "Google Admin domain-wide delegation</a>, "
                "select the service-account client and delete its authorization. This affects "
                "every application using that delegation. This reconnect does not revoke the "
                "shared service-account key or other Workspace services.</p>"
            )
        return self._document(f"{failure_html}{content}")

    def _selection(self, csrf_token: str) -> str:
        options = "".join(
            '<label class="resource"><input type="checkbox" name="mailbox" '
            f'value="{html.escape(mailbox, quote=True)}">{html.escape(mailbox)}</label>'
            for mailbox in self._bridge.available_mailboxes
        )
        if not options:
            return self._step(
                "Refresh Gmail discovery",
                "The reviewed authority is retained. Reverify Directory users before selecting "
                "mailboxes; no new key or authorization is required.",
                "/connect",
                "Reverify and refresh mailbox discovery",
                csrf_token,
            )
        return (
            "<h1>Select Gmail mailboxes</h1>"
            "<p>Only active Directory users allowed by the deployment authority are shown. "
            "Calendar and Drive are not part of this activation.</p>"
            f'<form method="post" action="{html.escape(self._route_prefix, quote=True)}/selection">'
            f"{self._hidden(csrf_token)}{options}"
            '<button type="submit">Save Gmail mailbox scope</button></form>'
        )

    def _step(
        self,
        title: str,
        description: str,
        action: str,
        label: str,
        csrf_token: str,
    ) -> str:
        return (
            f"<h1>{html.escape(title)}</h1><p>{html.escape(description)}</p>"
            f'<form method="post" action="{html.escape(self._route_prefix, quote=True)}{action}">'
            f"{self._hidden(csrf_token)}"
            f'<button type="submit">{html.escape(label)}</button></form>'
        )

    def _hidden(self, csrf_token: str) -> str:
        return (
            f'<input type="hidden" name="csrf_token" value="{html.escape(csrf_token, quote=True)}">'
            f'<input type="hidden" name="generation" value="{self._generation}">'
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

    def _document(self, content: str) -> str:
        back = self._route_prefix.rpartition("/")[0] or "/sources/google_workspace"
        return (
            '<!doctype html><html><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            "<title>Fyralis — Google Workspace Gmail setup</title></head><body>"
            f'<p><a href="{html.escape(back, quote=True)}">Back to Google Workspace</a></p>'
            f"{content}"
            "<details><summary>Rotate the shared Google key</summary><p>"
            "Your deployment administrator replaces the service-account key in its secret store "
            "and restarts onboarding and polling. Reverify provider authority before retiring "
            'the old key. <a href="https://console.cloud.google.com/iam-admin/serviceaccounts" '
            'target="_blank" rel="noopener noreferrer">Manage Google service-account keys</a>.'
            "</p></details>"
            "</body></html>"
        )

    @staticmethod
    def _html(status: int, value: str) -> SourceOnboardingAdminHttpResponse:
        return SourceOnboardingAdminHttpResponse(
            status=status,
            headers={"Content-Type": "text/html; charset=utf-8"},
            body=value.encode("utf-8"),
        )

    @staticmethod
    def _text(status: int, value: str) -> SourceOnboardingAdminHttpResponse:
        return SourceOnboardingAdminHttpResponse(
            status=status,
            headers={"Content-Type": "text/plain; charset=utf-8"},
            body=value.encode("utf-8"),
        )

    @staticmethod
    def _redirect(location: str) -> SourceOnboardingAdminHttpResponse:
        return SourceOnboardingAdminHttpResponse(
            status=303,
            headers={"Location": location},
            body=b"",
        )


__all__ = ["GoogleGmailSourceOnboardingHttpApp"]
