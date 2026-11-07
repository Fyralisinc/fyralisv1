"""Signal linked-device setup flow mounted behind the authenticated Sources hub."""

from __future__ import annotations

import html
import secrets
from collections.abc import Mapping
from urllib.parse import parse_qs

from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_onboarding import TrialOnboardingError
from fyralis.app.source_onboarding_admin_http import SourceOnboardingAdminHttpResponse
from fyralis.app.source_onboarding_signal import SignalSourceOnboardingBridgeV1

_FORM = "application/x-www-form-urlencoded"


class SignalSourceOnboardingHttpApp:
    def __init__(
        self,
        bridge: SignalSourceOnboardingBridgeV1,
        *,
        installation_generation: int,
        origin: str | None = None,
    ) -> None:
        self._bridge = bridge
        self._generation = installation_generation
        self._origin = origin.rstrip("/") if origin is not None else None

    @staticmethod
    def allows_unauthenticated(method: str, path: str) -> bool:
        del method, path
        return False

    def handle(
        self, method: str, path: str, headers: Mapping[str, str], body: bytes, *, csrf_token: str
    ) -> SourceOnboardingAdminHttpResponse:
        if method.upper() == "GET" and path == "/":
            return self._html(200, self._page(csrf_token))
        if method.upper() != "POST":
            return self._text(404, "source setup route not found\n")
        if self._origin is not None and headers.get("origin") != self._origin:
            return self._text(403, "request origin rejected\n")
        if headers.get("content-type", "").partition(";")[0].strip().lower() != _FORM:
            return self._text(415, "form content type required\n")
        try:
            form = self._form(body)
            if not secrets.compare_digest(self._one(form, "csrf_token"), csrf_token):
                return self._text(403, "csrf token required\n")
            if int(self._one(form, "generation")) != self._generation:
                raise ValueError("stale generation")
            self._apply(path, form)
        except (TrialOnboardingError, TypeError, ValueError, PermissionError):
            return self._html(400, self._page(csrf_token, failure="Signal setup failed safely."))
        return self._redirect("/sources/signal/setup")

    def _apply(self, path: str, form: Mapping[str, list[str]]) -> None:
        if path == "/link":
            self._fields(form, {"csrf_token", "generation"})
            self._bridge.begin_link(installation_generation=self._generation)
        elif path == "/refresh":
            self._fields(form, {"csrf_token", "generation"})
            self._bridge.refresh_link(installation_generation=self._generation)
        elif path == "/selection":
            self._fields(form, {"csrf_token", "generation", "conversation_id"})
            self._bridge.select_conversations(
                installation_generation=self._generation,
                conversation_ids=tuple(form.get("conversation_id", ())),
            )
        elif path == "/canary":
            self._fields(form, {"csrf_token", "generation"})
            self._bridge.run_canary(installation_generation=self._generation)
        elif path == "/ready":
            self._fields(form, {"csrf_token", "generation"})
            self._bridge.mark_ready(installation_generation=self._generation)
        elif path == "/activate":
            self._fields(form, {"csrf_token", "generation"})
            self._bridge.activate(installation_generation=self._generation)
        else:
            raise ValueError("unsupported action")

    def _page(self, csrf: str, *, failure: str | None = None) -> str:
        snapshot = self._bridge.lifecycle.snapshot
        error = f'<p class="error">{html.escape(failure)}</p>' if failure else ""
        if snapshot.state is SourceConnectionStateV1.SETUP:
            content = self._step(
                "Connect Signal",
                "Start a dedicated unofficial signal-cli linked-device session. Fyralis will "
                "not request message content before scope review.",
                "/link",
                "Create linked-device QR",
                csrf,
            )
        elif snapshot.state is SourceConnectionStateV1.AUTHORIZATION_READY:
            uri = self._bridge.link_uri
            link = (
                '<p><a class="button" href="'
                + html.escape(uri.get_secret_value(), quote=True)
                + '">Open Signal linked-device authorization</a></p>'
                if uri is not None
                else "<p>Complete the pending linked-device authorization in Signal.</p>"
            )
            content = (
                "<h1>Approve Signal linked device</h1>"
                + link
                + self._step(
                    "Check authorization",
                    "Continue after Signal approves the dedicated linked device.",
                    "/refresh",
                    "Check linked device",
                    csrf,
                )
            )
        elif snapshot.state is SourceConnectionStateV1.AUTHORITY_VERIFIED:
            inventory = self._bridge.inventory
            if inventory is None:
                raise ValueError("Signal inventory unavailable")
            choices = "".join(
                '<label class="resource"><input type="checkbox" name="conversation_id" '
                f'value="{html.escape(item.conversation_id, quote=True)}"> '
                f"{html.escape(item.display_name)}</label>"
                for item in inventory.conversations
            )
            content = (
                "<h1>Select Signal conversations</h1>"
                "<p>This unofficial linked-device boundary provides live and sync events, "
                "not arbitrary pre-link history. signal-cli receives account-wide events under "
                "the configured approval; only the selected conversations become trusted "
                "Fyralis scope.</p>"
                '<form method="post" action="/sources/signal/setup/selection">'
                f"{self._hidden(csrf)}{choices}"
                "<button>Save disabled conversation scope</button></form>"
            )
        elif snapshot.state is SourceConnectionStateV1.SCOPE_SELECTED:
            content = self._step(
                "Signal scope saved",
                "Run one bounded native linked-device canary while disabled.",
                "/canary",
                "Run bounded canary",
                csrf,
            )
        elif snapshot.state is SourceConnectionStateV1.CANARY_PASSED:
            content = self._step(
                "Signal canary passed",
                f"The disabled canary returned {snapshot.canary_item_count} item(s).",
                "/ready",
                "Approve this result",
                csrf,
            )
        elif snapshot.state is SourceConnectionStateV1.READY:
            content = self._step(
                "Signal is ready",
                "Activation enables only this reviewed linked account, conversation scope and "
                "generation.",
                "/activate",
                "Activate Signal",
                csrf,
            )
        elif snapshot.state in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}:
            content = (
                "<h1>Signal connected</h1><p>Native linked-device acquisition may now run.</p>"
            )
        else:
            content = "<h1>Signal needs attention</h1><p>Review it from the Sources hub.</p>"
        return self._document(error + content)

    def _step(self, title: str, copy: str, action: str, label: str, csrf: str) -> str:
        return (
            f"<h1>{html.escape(title)}</h1><p>{html.escape(copy)}</p>"
            f'<form method="post" action="/sources/signal/setup{action}">'
            f"{self._hidden(csrf)}<button>{html.escape(label)}</button></form>"
        )

    def _hidden(self, csrf: str) -> str:
        return (
            f'<input type="hidden" name="csrf_token" '
            f'value="{html.escape(csrf, quote=True)}">'
            f'<input type="hidden" name="generation" value="{self._generation}">'
        )

    @staticmethod
    def _form(body: bytes) -> dict[str, list[str]]:
        if len(body) > 131_072:
            raise ValueError("form too large")
        return parse_qs(
            body.decode(), keep_blank_values=False, strict_parsing=True, max_num_fields=2000
        )

    @staticmethod
    def _one(form: Mapping[str, list[str]], name: str) -> str:
        values = form.get(name)
        if values is None or len(values) != 1 or not values[0]:
            raise ValueError("invalid field")
        return values[0]

    @staticmethod
    def _fields(form: Mapping[str, list[str]], expected: set[str]) -> None:
        if set(form) != expected:
            raise ValueError("unexpected form fields")

    @staticmethod
    def _document(content: str) -> str:
        return (
            '<!doctype html><html><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            "<title>Fyralis — Signal setup</title></head><body>"
            '<p><a href="/sources/signal">Back to Signal</a></p>' + content + "</body></html>"
        )

    @staticmethod
    def _html(status: int, value: str) -> SourceOnboardingAdminHttpResponse:
        return SourceOnboardingAdminHttpResponse(
            status=status, headers={"Content-Type": "text/html; charset=utf-8"}, body=value.encode()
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
            status=303, headers={"Location": location}, body=b""
        )


__all__ = ["SignalSourceOnboardingHttpApp"]
