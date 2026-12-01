"""Telegram setup flow mounted behind the authenticated Sources hub."""

from __future__ import annotations

import html
import secrets
from collections.abc import Callable, Mapping
from urllib.parse import parse_qs

from pydantic import SecretStr

from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_onboarding_admin_http import SourceOnboardingAdminHttpResponse
from fyralis.app.source_onboarding_credential_custody import SourceCredentialCustodyError
from fyralis.app.source_onboarding_telegram_bridge import (
    TelegramPendingQrCancellationUnavailable,
    TelegramSourceOnboardingBridgeError,
    TelegramSourceOnboardingBridgeV1,
)
from fyralis.app.telegram_app_credentials import (
    TelegramAppConfigurationError,
    TelegramAppCredentialStoreV1,
    TelegramAppProjectionPending,
)
from fyralis.app.telegram_onboarding import TelegramOnboardingError
from fyralis.app.telegram_session_ownership import (
    TelegramSessionAccountMismatchError,
    TelegramSessionBusyError,
)
from fyralis.connectors import (
    TelegramAuthorizationStateKindV1,
    TelegramChatKindV1,
    TelegramDialogSelectionPolicyV1,
    TelegramInstallationConfigV1,
)
from fyralis.connectors.telegram import TelegramAcquisitionError
from fyralis.connectors.telegram.errors import (
    TelegramOwnerDiagnosticError,
    TelegramOwnerFailureCodeV1,
    TelegramOwnerPhaseV1,
)
from fyralis.connectors.telegram.history_policy import validate_history_cap_v1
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
        reconnect: Callable[[], None] | None = None,
        require_generation: bool = False,
        allow_existing_session_refresh: bool = False,
        lifecycle_action: Callable[[str], None] | None = None,
        app_store: TelegramAppCredentialStoreV1 | None = None,
        app_changed: Callable[[], None] | None = None,
        max_history_items_per_chat: int | None = None,
    ) -> None:
        history_cap = (
            None
            if max_history_items_per_chat is None
            else validate_history_cap_v1(max_history_items_per_chat)
        )
        self._history_scope = (
            ""
            if history_cap is None
            else f" History is limited to the latest {history_cap:,} "
            "messages per selected chat in each traversal; periodic refresh starts from the latest "
            "messages again and does not extend into older history. Live updates are separate."
        )
        self._bridge = bridge
        self._generation = installation_generation
        self._reconnect = reconnect
        self._require_generation = require_generation
        self._allow_existing_session_refresh = allow_existing_session_refresh
        self._lifecycle_action = lifecycle_action
        self._app = app_store
        self._app_changed = app_changed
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
        action_started = False
        try:
            form = self._form(body)
            supplied_csrf = self._one(form, "csrf_token")
            if not secrets.compare_digest(supplied_csrf, csrf_token):
                return self._text(403, "csrf token required\n")
            if self._require_generation and self._one(form, "installation_generation") != str(
                self._generation
            ):
                raise ValueError("Telegram setup generation changed; return to current setup")
            action_started = True
            self._apply(path, form)
        except TelegramAppProjectionPending:
            return self._html(
                400,
                self._page(
                    csrf_token,
                    failure=(
                        "Your Telegram app is saved; its private projection is not ready. "
                        "Wait briefly and confirm app availability before connecting."
                    ),
                    app_setup=True,
                ),
            )
        except TelegramAppConfigurationError as error:
            return self._html(400, self._page(csrf_token, failure=str(error), app_setup=True))
        except SourceCredentialCustodyError:
            return self._html(
                400,
                self._page(
                    csrf_token,
                    failure=(
                        "Telegram app storage is unavailable. "
                        "Retry the same API values to resume setup."
                    ),
                    app_setup=True,
                ),
            )
        except TelegramPendingQrCancellationUnavailable:
            return self._html(
                400,
                self._page(
                    csrf_token,
                    failure=(
                        "This login changed. Check connection before choosing "
                        "another sign-in method."
                    ),
                ),
            )
        except TelegramSessionAccountMismatchError:
            return self._html(
                400,
                self._page(
                    csrf_token,
                    failure=(
                        "Reconnect requires the originally reviewed Telegram account. "
                        "Switch to that "
                        "account, then verify the existing session again."
                    ),
                ),
            )
        except TelegramSessionBusyError:
            return self._html(
                400,
                self._page(
                    csrf_token,
                    failure=(
                        "Telegram session is in use. Pause current capture, "
                        "wait for its owner to stop, "
                        "then retry this setup action."
                    ),
                ),
            )
        except (TelegramOnboardingError, TelegramSourceOnboardingBridgeError, ValueError):
            if path == "/canary" and action_started:
                return self._diagnostic_response(
                    csrf_token,
                    path,
                    TelegramOwnerDiagnosticError(
                        phase=TelegramOwnerPhaseV1.CANARY_STATE,
                        failure_code=TelegramOwnerFailureCodeV1.CANARY_REJECTED,
                    ),
                )
            return self._html(
                400,
                self._page(
                    csrf_token,
                    failure="Telegram setup failed safely.",
                    app_setup=path.startswith("/app/"),
                ),
            )
        except TelegramOwnerDiagnosticError as error:
            return self._diagnostic_response(csrf_token, path, error)
        except TelegramAcquisitionError:
            return self._html(
                400,
                self._page(
                    csrf_token,
                    failure=(
                        "Telegram could not verify this app or account. "
                        "Correct app setup and retry connection."
                    ),
                    app_setup=self._app is not None,
                ),
            )
        return self._redirect("/sources/telegram/setup")

    def _diagnostic_response(
        self, csrf: str, path: str, error: TelegramOwnerDiagnosticError
    ) -> SourceOnboardingAdminHttpResponse:
        reference = f"{error.phase.value}/{error.failure_code.value}"
        if error.native_error_code is not None:
            reference += f"/{error.native_error_code}"
        if error.buffer_counts:
            reference += (
                " ["
                + ", ".join(
                    f"{category.value}={count}"
                    for category, count in sorted(error.buffer_counts.items())
                )
                + "]"
            )
        action, label = "/refresh", "Check connection"
        if path == "/canary":
            if self._bridge.requires_authority_refresh:
                label = "Verify retained scope"
            elif self._bridge.lifecycle_snapshot.state is SourceConnectionStateV1.SCOPE_SELECTED:
                action, label = "/canary", "Retry canary"
        return self._html(
            400,
            self._document(
                "<h1>Telegram needs attention</h1>"
                "<p>Keep the current app, session and reviewed scope.</p>"
                f'<p class="error">Diagnostic: {html.escape(reference)}</p>'
                f'<form method="post" action="/sources/telegram/setup{action}">'
                f"{self._csrf(csrf)}<button>{label}</button></form>"
            ),
        )

    def _apply(self, path: str, form: Mapping[str, list[str]]) -> None:
        if path.startswith("/app/") and self._app is not None:
            if path == "/app/save":
                self._app.assert_editable()
                if self._app_changed is not None:
                    self._app_changed()
                self._app.configure(
                    api_id=self._one(form, "api_id"),
                    api_hash=SecretStr(self._one(form, "api_hash")),
                )
            elif path == "/app/confirm":
                self._app.confirm_projection()
            elif path == "/app/reuse":
                self._app.assert_editable()
                if self._app_changed is not None:
                    self._app_changed()
                self._app.reuse_previous()
            else:
                raise TelegramAppConfigurationError("Telegram app setup action is unavailable")
            return
        if (
            self._app is not None
            and not self._app.is_ready()
            and path not in {"/reconnect", "/pause", "/disconnect"}
        ):
            raise TelegramAppProjectionPending("Confirm app projection before connecting")
        if path in {"/pause", "/disconnect"} and self._lifecycle_action is not None:
            self._lifecycle_action(path.removeprefix("/"))
            return
        if path == "/reconnect" and self._reconnect is not None:
            self._reconnect()
            return
        if path == "/connect/qr":
            self._bridge.connect_with_qr(installation_generation=self._generation)
            return
        if path == "/connect/cancel-qr":
            self._bridge.cancel_pending_qr(installation_generation=self._generation)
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

    def _page(self, csrf_token: str, *, failure: str | None = None, app_setup: bool = False) -> str:
        telegram = self._bridge.snapshot
        lifecycle = self._bridge.lifecycle_snapshot
        csrf = html.escape(csrf_token, quote=True)
        error = f'<p class="error">{html.escape(failure)}</p>' if failure else ""
        if self._app is not None and (
            app_setup
            or (lifecycle.state is SourceConnectionStateV1.SETUP and not self._app.is_ready())
        ):
            content = self._app_page(csrf)
        elif self._bridge.requires_authority_refresh:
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
                "The installation is disabled. Run one bounded history canary."
                + self._history_scope,
                "/canary",
                "Run bounded canary",
                csrf,
            )
        elif lifecycle.state is SourceConnectionStateV1.CANARY_PASSED:
            content = self._step(
                "Telegram canary passed",
                f"The disabled canary returned {lifecycle.canary_item_count} item(s)."
                + self._history_scope,
                "/ready",
                "Approve this result",
                csrf,
            )
        elif lifecycle.state is SourceConnectionStateV1.READY:
            content = self._step(
                "Telegram is ready",
                "Activation will enable only the reviewed installation generation."
                + self._history_scope,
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
        if self._reconnect is not None and lifecycle.state in {
            SourceConnectionStateV1.AUTHORITY_VERIFIED,
            SourceConnectionStateV1.SCOPE_SELECTED,
            SourceConnectionStateV1.CANARY_PASSED,
            SourceConnectionStateV1.READY,
            SourceConnectionStateV1.ACTIVE,
            SourceConnectionStateV1.HEALTHY,
            SourceConnectionStateV1.ACTION_REQUIRED,
            SourceConnectionStateV1.DISCONNECTED,
            SourceConnectionStateV1.PAUSED,
        }:
            content += (
                '<form method="post" action="/sources/telegram/setup/reconnect">'
                f"{self._csrf(csrf)}<button>Reconnect and review chats</button></form>"
            )
        if self._lifecycle_action is not None:
            if lifecycle.state in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}:
                content += (
                    '<form method="post" action="/sources/telegram/setup/pause">'
                    f"{self._csrf(csrf)}<button>Pause capture</button></form>"
                )
            if lifecycle.state in {
                SourceConnectionStateV1.ACTIVE,
                SourceConnectionStateV1.HEALTHY,
                SourceConnectionStateV1.PAUSED,
                SourceConnectionStateV1.ACTION_REQUIRED,
            }:
                content += (
                    '<form method="post" action="/sources/telegram/setup/disconnect">'
                    f"{self._csrf(csrf)}<button>Disconnect Telegram</button></form>"
                )
        return self._document(f"{error}{content}")

    def _app_page(self, csrf: str) -> str:
        reconnect = ""
        if self._reconnect is not None and self._bridge.lifecycle_snapshot.authority_reference:
            reconnect = (
                '<form method="post" action="/sources/telegram/setup/reconnect">'
                f"{self._csrf(csrf)}<button>Reconnect to correct this app</button></form>"
            )
        reuse = (
            '<form method="post" action="/sources/telegram/setup/app/reuse">'
            f"{self._csrf(csrf)}<button>Reuse the reviewed app for this account</button></form>"
            if self._app is not None and self._app.can_reuse_previous
            else ""
        )
        return (
            "<h1>Set up your Telegram API app</h1><ol><li>Use an active Telegram account "
            "you control. Open "
            '<a href="https://my.telegram.org/auth" target="_blank" '
            'rel="noopener noreferrer">my.telegram.org</a>, '
            "sign in there, then open "
            '<a href="https://my.telegram.org/apps" target="_blank" rel="noopener noreferrer">'
            "API development tools</a>.</li><li>Complete Telegram's application form, including "
            "App title and Short name, or open your existing app. Telegram currently permits "
            "one API ID per phone number; reuse that app rather than creating another.</li>"
            "<li>Copy the API ID and API hash from that same app into the fields below. "
            "These are app credentials; the account login code comes later.</li></ol>"
            "<p>Fyralis generates and protects the session encryption key. You do not need "
            "to create a key or import a session file. Save the app, then confirm its availability "
            "before choosing phone or device login. If Telegram refuses app creation, resolve "
            "that in its portal and return here with the issued values.</p>"
            '<form method="post" action="/sources/telegram/setup/app/save">'
            f"{self._csrf(csrf)}<label>API ID "
            '<input name="api_id" inputmode="numeric" required></label>'
            '<label>API hash <input name="api_hash" type="password" '
            'autocomplete="off" required></label>'
            "<button>Save app credentials</button></form>"
            '<form method="post" action="/sources/telegram/setup/app/confirm">'
            f"{self._csrf(csrf)}<button>Confirm app availability</button></form>{reuse}"
            "<p>App setup does not authorize an account or chats. "
            "Continue with account verification after confirmation.</p>"
            f"{reconnect}"
        )

    def _authorization(self, state: TelegramAuthorizationStateKindV1 | None, csrf: str) -> str:
        if state is TelegramAuthorizationStateKindV1.WAIT_OTHER_DEVICE_CONFIRMATION:
            link = html.escape(
                self._bridge.qr_login_link(
                    installation_generation=self._generation
                ).get_secret_value(),
                quote=True,
            )
            action = (
                "<p>Approve this login in an already signed-in Telegram app for the account "
                "you intend to connect. Open the link on a device with that app. This page "
                "provides a login link; it does not display a scannable QR image.</p>"
                f'<p><a class="button" href="{link}">Open Telegram</a></p>'
            )
            action += (
                '<form method="post" action="/sources/telegram/setup/connect/cancel-qr">'
                f"{self._csrf(csrf)}"
                "<p>This discards only this pending Fyralis login. "
                "Your app settings and encryption key stay the same.</p>"
                "<button>Cancel this QR login and use phone</button></form>"
            )
        elif state is TelegramAuthorizationStateKindV1.WAIT_CODE:
            action = (
                "<p>Enter the login code Telegram sent using the delivery method shown in your "
                "Telegram app or login notice. Check your signed-in Telegram app before "
                "expecting an SMS. An incorrect code can be corrected below.</p>"
                + self._secret_form("/auth/code", "Telegram code", "code", csrf)
            )
        elif state is TelegramAuthorizationStateKindV1.WAIT_PASSWORD:
            action = (
                "<p>Enter your Telegram two-step verification password. This is separate from "
                "the login code and the API hash. Correct a mistyped password below.</p>"
                + self._secret_form("/auth/password", "Two-step password", "password", csrf)
            )
        elif state is None or state is TelegramAuthorizationStateKindV1.WAIT_PHONE_NUMBER:
            csrf_field = self._csrf(csrf)
            action = (
                "<p>Choose device login with an already signed-in Telegram app, or enter your "
                "account's phone number in international format, including + and country code. "
                "Authorize only the account whose chats you will review.</p>"
                '<form method="post" action="/sources/telegram/setup/connect/qr">'
                f"{csrf_field}"
                "<button>Connect with Telegram login link</button></form>"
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
            if state is not None or self._allow_existing_session_refresh
            else ""
        )
        return (
            f"<h1>Connect Telegram</h1>{action}{refresh}"
            '<p><a href="/sources/telegram">Back to Telegram</a>. Going back does not cancel '
            "a pending login. Use Cancel on the device-login step to switch to phone. "
            "Account authorization alone does not select chats or activate ingestion.</p>"
        )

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
            + (f"<p>{html.escape(self._history_scope.strip())}</p>" if self._history_scope else "")
            + '<form method="post" action="/sources/telegram/setup/selection">'
            f"{self._csrf(csrf)}{dialogs}"
            '<label>Audience principal <input name="audience_principal_id" required></label>'
            '<label><input type="checkbox" name="direct_message_consent" value="yes"> '
            "Authorize selected private messages</label>"
            '<label><input type="checkbox" name="telegram_terms_acknowledged" value="yes" '
            "required> Confirm participant authority and Telegram terms</label>"
            "<button>Save disabled scope</button></form>"
        )

    def _step(self, title: str, copy: str, path: str, action: str, csrf: str) -> str:
        return (
            f"<h1>{html.escape(title)}</h1><p>{html.escape(copy)}</p>"
            f'<form method="post" action="/sources/telegram/setup{path}">'
            f"{self._csrf(csrf)}"
            f"<button>{html.escape(action)}</button></form>"
        )

    def _secret_form(self, path: str, label: str, name: str, csrf: str) -> str:
        return (
            f'<form method="post" action="/sources/telegram/setup{path}">'
            f"{self._csrf(csrf)}"
            f'<label>{html.escape(label)} <input type="password" name="{name}" required></label>'
            "<button>Continue</button></form>"
        )

    def _csrf(self, value: str) -> str:
        generation = (
            f'<input type="hidden" name="installation_generation" value="{self._generation}">'
            if self._require_generation
            else ""
        )
        return (
            f'<input type="hidden" name="csrf_token" '
            f'value="{html.escape(value, quote=True)}">{generation}'
        )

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
