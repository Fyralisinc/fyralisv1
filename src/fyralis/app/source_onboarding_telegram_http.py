"""Telegram setup flow mounted behind the authenticated Sources hub."""

from __future__ import annotations

import html
import secrets
from collections.abc import Callable, Mapping
from urllib.parse import parse_qs

from pydantic import SecretStr

from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_onboarding_admin_http import SourceOnboardingAdminHttpResponse
from fyralis.app.source_onboarding_telegram_bridge import (
    TelegramSourceOnboardingBridgeError,
    TelegramSourceOnboardingBridgeV1,
)
from fyralis.app.telegram_onboarding import TelegramOnboardingError
from fyralis.connectors import (
    TelegramAuthorizationStateKindV1,
    TelegramChatKindV1,
    TelegramDialogSelectionPolicyV1,
    TelegramInstallationConfigV1,
)
from fyralis.foundation import PrincipalId

_MAX_FORM_BYTES = 1_048_576
_FORM_CONTENT_TYPE = "application/x-www-form-urlencoded"


class TelegramSourceOnboardingHttpApp:
    """Source-owned Telegram forms sharing only the hub's operator session and CSRF token."""

    def __init__(
        self,
        bridge: TelegramSourceOnboardingBridgeV1,
        *,
        installation_generation: int,
        origin: str | None = None,
        on_activation: Callable[[TelegramInstallationConfigV1], None] | None = None,
    ) -> None:
        self._bridge = bridge
        self._generation = installation_generation
        self._origin = origin.rstrip("/") if origin is not None else None
        self._on_activation = on_activation

    @staticmethod
    def allows_unauthenticated(method: str, path: str) -> bool:
        del method, path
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
        if method == "GET" and path == "/":
            return self._html(200, self._page(csrf_token))
        if method != "POST":
            return self._text(404, "source setup route not found\n")
        if self._origin is not None and headers.get("origin") != self._origin:
            return self._text(403, "request origin rejected\n")
        if headers.get("content-type", "").partition(";")[0].strip().lower() != _FORM_CONTENT_TYPE:
            return self._text(415, "form content type required\n")
        try:
            form = self._form(body)
            supplied_csrf = self._one(form, "csrf_token")
            if not secrets.compare_digest(supplied_csrf, csrf_token):
                return self._text(403, "csrf token required\n")
            self._apply(path, form)
        except (TelegramOnboardingError, TelegramSourceOnboardingBridgeError, ValueError):
            return self._html(400, self._page(csrf_token, failure="Telegram setup failed safely."))
        return self._redirect("/sources/telegram/setup")

    def _apply(self, path: str, form: Mapping[str, list[str]]) -> None:
        if path == "/connect/qr":
            self._bridge.connect_with_qr(installation_generation=self._generation)
            return
        if path == "/connect/phone":
            self._bridge.connect_with_phone(
                installation_generation=self._generation,
                phone_number=SecretStr(self._one(form, "phone_number")),
            )
            return
        if path == "/auth/code":
            self._bridge.submit_code(
                installation_generation=self._generation,
                code=SecretStr(self._one(form, "code")),
            )
            return
        if path == "/auth/password":
            self._bridge.submit_password(
                installation_generation=self._generation,
                password=SecretStr(self._one(form, "password")),
            )
            return
        if path == "/refresh":
            self._bridge.refresh(installation_generation=self._generation)
            return
        if path == "/selection":
            self._prepare_selection(form)
            return
        if path == "/canary":
            self._bridge.run_canary(installation_generation=self._generation)
            return
        if path == "/ready":
            self._bridge.mark_ready(installation_generation=self._generation)
            return
        if path == "/activate":
            installation = self._bridge.activate(installation_generation=self._generation)
            if self._on_activation is not None:
                self._on_activation(installation)
            return
        raise TelegramSourceOnboardingBridgeError("Telegram setup action is unavailable")

    def _prepare_selection(self, form: Mapping[str, list[str]]) -> None:
        snapshot = self._bridge.snapshot
        known = {item.chat_id for item in snapshot.dialogs}
        try:
            selected = tuple(sorted({int(item) for item in form.get("dialog_id", ())}))
        except ValueError as error:
            raise TelegramSourceOnboardingBridgeError(
                "Telegram dialog selection is invalid"
            ) from error
        if not selected or not set(selected) <= known:
            raise TelegramSourceOnboardingBridgeError("Telegram dialog selection is invalid")
        policy = TelegramDialogSelectionPolicyV1(
            explicitly_included_dialog_ids=selected,
            explicitly_excluded_dialog_ids=tuple(sorted(known - set(selected))),
        )
        self._bridge.preview_selection(
            installation_generation=self._generation,
            policy=policy,
        )
        self._bridge.prepare_disabled_installation(
            installation_generation=self._generation,
            policy=policy,
            direct_message_consent=form.get("direct_message_consent") == ["yes"],
            non_private_allowed_principal_ids=(
                PrincipalId(self._one(form, "audience_principal_id")),
            ),
            telegram_terms_acknowledged=form.get("telegram_terms_acknowledged") == ["yes"],
        )

    def _page(self, csrf_token: str, *, failure: str | None = None) -> str:
        telegram = self._bridge.snapshot
        lifecycle = self._bridge.lifecycle_snapshot
        csrf = html.escape(csrf_token, quote=True)
        error = f'<p class="error">{html.escape(failure)}</p>' if failure else ""
        if self._bridge.requires_authority_refresh:
            content = self._step(
                "Restore Telegram session",
                "Refresh the current account and selected chats before continuing.",
                "/refresh",
                "Restore Telegram authority",
                csrf,
            )
        elif lifecycle.state is SourceConnectionStateV1.SETUP:
            content = self._authorization(telegram.authorization_state, csrf)
        elif lifecycle.state is SourceConnectionStateV1.AUTHORITY_VERIFIED:
            content = self._selection(csrf)
        elif lifecycle.state is SourceConnectionStateV1.SCOPE_SELECTED:
            content = self._step(
                "Telegram scope selected",
                "The installation is disabled. Run one bounded history canary.",
                "/canary",
                "Run bounded canary",
                csrf,
            )
        elif lifecycle.state is SourceConnectionStateV1.CANARY_PASSED:
            content = self._step(
                "Telegram canary passed",
                f"The disabled canary returned {lifecycle.canary_item_count} item(s).",
                "/ready",
                "Approve this result",
                csrf,
            )
        elif lifecycle.state is SourceConnectionStateV1.READY:
            content = self._step(
                "Telegram is ready",
                "Activation will enable only the reviewed installation generation.",
                "/activate",
                "Activate Telegram",
                csrf,
            )
        elif lifecycle.state in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}:
            content = "<h1>Telegram connected</h1><p>Initial native acquisition may now run.</p>"
        else:
            content = (
                "<h1>Telegram needs attention</h1><p>Review this source from the Sources hub.</p>"
            )
        return self._document(f"{error}{content}")

    def _authorization(self, state: TelegramAuthorizationStateKindV1 | None, csrf: str) -> str:
        if state is TelegramAuthorizationStateKindV1.WAIT_OTHER_DEVICE_CONFIRMATION:
            link = html.escape(
                self._bridge.qr_login_link(
                    installation_generation=self._generation
                ).get_secret_value(),
                quote=True,
            )
            action = f'<p><a class="button" href="{link}">Open Telegram</a></p>'
        elif state is TelegramAuthorizationStateKindV1.WAIT_CODE:
            action = self._secret_form("/auth/code", "Telegram code", "code", csrf)
        elif state is TelegramAuthorizationStateKindV1.WAIT_PASSWORD:
            action = self._secret_form("/auth/password", "Two-step password", "password", csrf)
        elif state is None:
            csrf_field = self._csrf(csrf)
            action = (
                '<form method="post" action="/sources/telegram/setup/connect/qr">'
                f"{csrf_field}"
                "<button>Connect with QR</button></form>"
                '<form method="post" action="/sources/telegram/setup/connect/phone">'
                f"{csrf_field}"
                '<label>Phone number <input name="phone_number" autocomplete="tel" '
                "required></label>"
                "<button>Use phone</button></form>"
            )
        else:
            action = "<p>Telegram is preparing the account session.</p>"
        refresh = (
            f'<form method="post" action="/sources/telegram/setup/refresh">{self._csrf(csrf)}'
            "<button>Check connection</button></form>"
            if state is not None
            else ""
        )
        return f"<h1>Connect Telegram</h1>{action}{refresh}"

    def _selection(self, csrf: str) -> str:
        snapshot = self._bridge.snapshot
        defaults = {item.chat_id for item in snapshot.selected_dialogs}
        dialogs = "".join(
            '<label class="dialog"><input type="checkbox" name="dialog_id" '
            f'value="{item.chat_id}" {"checked" if item.chat_id in defaults else ""} '
            f"{'disabled' if item.kind is TelegramChatKindV1.SECRET else ''}> "
            f"<b>{html.escape(item.title)}</b> · {html.escape(item.kind.value)}</label>"
            for item in snapshot.dialogs
        )
        return (
            "<h1>Choose Telegram chats</h1>"
            '<form method="post" action="/sources/telegram/setup/selection">'
            f"{self._csrf(csrf)}{dialogs}"
            '<label>Audience principal <input name="audience_principal_id" required></label>'
            '<label><input type="checkbox" name="direct_message_consent" value="yes"> '
            "Authorize selected private messages</label>"
            '<label><input type="checkbox" name="telegram_terms_acknowledged" value="yes" '
            "required> Confirm participant authority and Telegram terms</label>"
            "<button>Save disabled scope</button></form>"
        )

    @staticmethod
    def _step(title: str, copy: str, path: str, action: str, csrf: str) -> str:
        return (
            f"<h1>{html.escape(title)}</h1><p>{html.escape(copy)}</p>"
            f'<form method="post" action="/sources/telegram/setup{path}">'
            f"{TelegramSourceOnboardingHttpApp._csrf(csrf)}"
            f"<button>{html.escape(action)}</button></form>"
        )

    @staticmethod
    def _secret_form(path: str, label: str, name: str, csrf: str) -> str:
        return (
            f'<form method="post" action="/sources/telegram/setup{path}">'
            f"{TelegramSourceOnboardingHttpApp._csrf(csrf)}"
            f'<label>{html.escape(label)} <input type="password" name="{name}" required></label>'
            "<button>Continue</button></form>"
        )

    @staticmethod
    def _csrf(value: str) -> str:
        return f'<input type="hidden" name="csrf_token" value="{html.escape(value, quote=True)}">'

    @staticmethod
    def _form(body: bytes) -> dict[str, list[str]]:
        if len(body) > _MAX_FORM_BYTES:
            raise TelegramSourceOnboardingBridgeError("Telegram setup form exceeded byte bound")
        try:
            return parse_qs(
                body.decode("utf-8"),
                keep_blank_values=False,
                strict_parsing=True,
                max_num_fields=100_010,
            )
        except (UnicodeDecodeError, ValueError) as error:
            raise TelegramSourceOnboardingBridgeError("Telegram setup form is invalid") from error

    @staticmethod
    def _one(form: Mapping[str, list[str]], name: str) -> str:
        values = form.get(name, [])
        if len(values) != 1 or not values[0].strip() or len(values[0]) > 4096:
            raise TelegramSourceOnboardingBridgeError(f"Telegram setup {name} is required")
        return values[0]

    @staticmethod
    def _document(content: str) -> str:
        return (
            '<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            "<title>Fyralis · Telegram setup</title><style>"
            "body{font:16px system-ui;max-width:760px;margin:40px auto;padding:0 20px}"
            "form{margin:16px 0}.dialog,label{display:block;padding:8px 0}"
            "button,.button{padding:8px 12px}.error{background:#fee;padding:10px}"
            '</style></head><body><p><a href="/sources/telegram">Back to Telegram</a></p>'
            f"{content}</body></html>"
        )

    @classmethod
    def _html(cls, status: int, value: str) -> SourceOnboardingAdminHttpResponse:
        return SourceOnboardingAdminHttpResponse(
            status,
            cls._headers("text/html; charset=utf-8"),
            value.encode(),
        )

    @classmethod
    def _text(cls, status: int, value: str) -> SourceOnboardingAdminHttpResponse:
        return SourceOnboardingAdminHttpResponse(
            status,
            cls._headers("text/plain; charset=utf-8"),
            value.encode(),
        )

    @classmethod
    def _redirect(cls, location: str) -> SourceOnboardingAdminHttpResponse:
        return SourceOnboardingAdminHttpResponse(
            303,
            cls._headers("text/plain; charset=utf-8") | {"Location": location},
            b"",
        )

    @staticmethod
    def _headers(content_type: str) -> dict[str, str]:
        return {
            "Cache-Control": "no-store",
            "Content-Type": content_type,
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
        }


__all__ = ["TelegramSourceOnboardingHttpApp"]
