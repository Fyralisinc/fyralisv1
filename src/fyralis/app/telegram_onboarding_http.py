from __future__ import annotations

import html
import json
from collections.abc import Callable
from dataclasses import dataclass
from http.server import ThreadingHTTPServer
from urllib.parse import parse_qs

from pydantic import SecretStr

from fyralis.app.bounded_ingestion_http import (
    BoundedIngestionHttpServer,
    CompleteHeadersRequestHandler,
)
from fyralis.app.telegram_onboarding import (
    TelegramOnboardingError,
    TelegramOnboardingService,
    TelegramOnboardingSnapshotV1,
)
from fyralis.connectors import (
    TelegramAuthorizationStateKindV1,
    TelegramChatKindV1,
    TelegramDialogSelectionPolicyV1,
    TelegramInstallationConfigV1,
)
from fyralis.foundation import PrincipalId


@dataclass(frozen=True)
class TelegramOnboardingHttpResponse:
    status: int
    headers: dict[str, str]
    body: bytes


class TelegramOnboardingHttpApp:
    """Small loopback UI; TDLib remains the only Telegram provider boundary."""

    def __init__(
        self,
        service: TelegramOnboardingService,
        *,
        on_activation: Callable[[TelegramInstallationConfigV1], None] | None = None,
    ) -> None:
        self._service = service
        self._on_activation = on_activation

    def handle(
        self,
        method: str,
        path: str,
        body: bytes = b"",
    ) -> TelegramOnboardingHttpResponse:
        try:
            if method == "GET" and path == "/api/status":
                return self._json(200, self._service.snapshot().model_dump(mode="json"))
            if method == "GET" and path == "/":
                return self._html(200, self._page(self._service.snapshot()))
            if method != "POST":
                return self._text(404, "not found")
            form = self._form(body)
            self._csrf(form)
            if path == "/telegram/connect/qr":
                self._service.connect_with_qr()
            elif path == "/telegram/connect/phone":
                self._service.connect_with_phone(SecretStr(self._one(form, "phone_number")))
            elif path == "/telegram/auth/code":
                self._service.submit_code(SecretStr(self._one(form, "code")))
            elif path == "/telegram/auth/password":
                self._service.submit_password(SecretStr(self._one(form, "password")))
            elif path == "/telegram/refresh":
                self._service.refresh()
            elif path == "/telegram/activate":
                self._activate(form)
            else:
                return self._text(404, "not found")
            return self._redirect("/")
        except (TelegramOnboardingError, ValueError) as error:
            return self._html(400, self._page(self._service.snapshot(), failure=str(error)))

    def _activate(self, form: dict[str, list[str]]) -> None:
        snapshot = self._service.snapshot()
        selected = tuple(sorted(int(value) for value in form.get("dialog_id", ())))
        known = {item.chat_id for item in snapshot.dialogs}
        if not selected or any(item not in known for item in selected):
            raise TelegramOnboardingError("Telegram dialog selection is invalid")
        policy = TelegramDialogSelectionPolicyV1(
            explicitly_included_dialog_ids=selected,
            explicitly_excluded_dialog_ids=tuple(sorted(known - set(selected))),
        )
        installation = self._service.activate(
            policy=policy,
            direct_message_consent=form.get("direct_message_consent") == ["yes"],
            non_private_allowed_principal_ids=(
                PrincipalId(self._one(form, "audience_principal_id")),
            ),
            telegram_terms_acknowledged=form.get("telegram_terms_acknowledged") == ["yes"],
        )
        if self._on_activation is not None:
            self._on_activation(installation)

    def _page(self, snapshot: TelegramOnboardingSnapshotV1, *, failure: str | None = None) -> str:
        csrf = html.escape(self._service.csrf_token)
        error = f'<p class="error">{html.escape(failure)}</p>' if failure is not None else ""
        if snapshot.phase == "disconnected":
            content = f"""<h1>Connect Telegram</h1>
<p>Fyralis uses your Telegram user account through official TDLib. It never asks you to add a bot to every chat.</p>
<form method="post" action="/telegram/connect/qr"><input type="hidden" name="csrf_token" value="{csrf}"><button>Connect with QR</button></form>
<form method="post" action="/telegram/connect/phone"><input type="hidden" name="csrf_token" value="{csrf}"><label>Phone number <input name="phone_number" autocomplete="tel" required></label><button>Use phone</button></form>"""
        elif snapshot.phase == "authenticating":
            content = self._authentication(snapshot, csrf)
        elif snapshot.phase == "selecting_scope":
            content = self._selection(snapshot, csrf)
        elif snapshot.phase == "connected":
            content = "<h1>Telegram connected</h1><p>The authority-bound installation is ready for the acquisition runtime.</p>"
        else:
            content = "<h1>Telegram needs attention</h1><p>Restart the connection using a fresh TDLib session.</p>"
        return f"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Fyralis · Telegram</title><style>
body{{font:16px system-ui;max-width:760px;margin:48px auto;padding:0 20px;color:#17202a}}form{{margin:18px 0}}label{{display:block;margin:10px 0}}button,.button{{background:#2678d9;color:white;border:0;border-radius:7px;padding:10px 15px;text-decoration:none;display:inline-block}}input[type=text],input[type=tel],input[type=password]{{padding:8px;width:min(420px,90%)}}.dialog{{padding:10px;border:1px solid #ddd;border-radius:7px}}.error{{background:#fee;padding:10px}}</style></head><body>{error}{content}</body></html>"""

    def _authentication(self, snapshot: TelegramOnboardingSnapshotV1, csrf: str) -> str:
        state = snapshot.authorization_state
        if state is TelegramAuthorizationStateKindV1.WAIT_OTHER_DEVICE_CONFIRMATION:
            link = html.escape(self._service.qr_login_link().get_secret_value(), quote=True)
            action = f'<a class="button" href="{link}">Open Telegram</a>'
        elif state is TelegramAuthorizationStateKindV1.WAIT_CODE:
            action = f'<form method="post" action="/telegram/auth/code"><input type="hidden" name="csrf_token" value="{csrf}"><label>Telegram code <input name="code" autocomplete="one-time-code" required></label><button>Continue</button></form>'
        elif state is TelegramAuthorizationStateKindV1.WAIT_PASSWORD:
            hint = html.escape(snapshot.password_hint or "")
            action = f'<form method="post" action="/telegram/auth/password"><input type="hidden" name="csrf_token" value="{csrf}"><p>Hint: {hint}</p><label>Two-step password <input type="password" name="password" autocomplete="current-password" required></label><button>Continue</button></form>'
        else:
            action = "<p>Telegram is preparing the session.</p>"
        return f"""<h1>Authorize Telegram</h1>{action}<form method="post" action="/telegram/refresh"><input type="hidden" name="csrf_token" value="{csrf}"><button>Check connection</button></form>"""

    def _selection(self, snapshot: TelegramOnboardingSnapshotV1, csrf: str) -> str:
        defaults = {item.chat_id for item in snapshot.selected_dialogs}
        dialogs = "".join(
            f'<label class="dialog"><input type="checkbox" name="dialog_id" value="{item.chat_id}" {"checked" if item.chat_id in defaults else ""} {"disabled" if item.kind is TelegramChatKindV1.SECRET else ""}> <b>{html.escape(item.title)}</b> · {item.kind.value}{" · archived" if item.archived else ""}</label>'
            for item in snapshot.dialogs
        )
        owner = html.escape(str(self._service.account_owner_principal_id))
        return f"""<h1>Choose Telegram chats</h1><p>Groups, channels and archived chats are selected by default. Private DMs require explicit consent. Secret chats are unsupported.</p><form method="post" action="/telegram/activate"><input type="hidden" name="csrf_token" value="{csrf}">{dialogs}<label>Audience principal <input type="text" name="audience_principal_id" value="{owner}" required></label><label><input type="checkbox" name="direct_message_consent" value="yes"> I authorize selected private DMs</label><label><input type="checkbox" name="telegram_terms_acknowledged" value="yes" required> I confirm current Telegram terms and participant authority for this read</label><button>Activate Telegram</button></form>"""

    def _form(self, body: bytes) -> dict[str, list[str]]:
        if len(body) > 1_048_576:
            raise TelegramOnboardingError("Telegram onboarding form is too large")
        return parse_qs(body.decode("utf-8"), keep_blank_values=False, strict_parsing=True)

    def _csrf(self, form: dict[str, list[str]]) -> None:
        if form.get("csrf_token") != [self._service.csrf_token]:
            raise TelegramOnboardingError("Telegram onboarding request is invalid")

    @staticmethod
    def _one(form: dict[str, list[str]], name: str) -> str:
        values = form.get(name)
        if values is None or len(values) != 1 or not values[0].strip():
            raise TelegramOnboardingError(f"Telegram onboarding {name} is required")
        return values[0]

    @staticmethod
    def _json(status: int, value: object) -> TelegramOnboardingHttpResponse:
        return TelegramOnboardingHttpResponse(
            status,
            {"Content-Type": "application/json", "Cache-Control": "no-store"},
            json.dumps(value, sort_keys=True, separators=(",", ":")).encode(),
        )

    @staticmethod
    def _html(status: int, value: str) -> TelegramOnboardingHttpResponse:
        return TelegramOnboardingHttpResponse(
            status,
            {"Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store"},
            value.encode(),
        )

    @staticmethod
    def _text(status: int, value: str) -> TelegramOnboardingHttpResponse:
        return TelegramOnboardingHttpResponse(
            status,
            {"Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store"},
            value.encode(),
        )

    @staticmethod
    def _redirect(location: str) -> TelegramOnboardingHttpResponse:
        return TelegramOnboardingHttpResponse(
            303,
            {"Location": location, "Cache-Control": "no-store"},
            b"",
        )


def build_telegram_onboarding_server(
    app: TelegramOnboardingHttpApp,
    *,
    host: str,
    port: int,
) -> ThreadingHTTPServer:
    if host != "127.0.0.1" or not 1 <= port <= 65_535:
        raise ValueError("Telegram onboarding must use loopback and a valid port")

    class Handler(CompleteHeadersRequestHandler):
        def do_GET(self) -> None:
            server.finish_admission()
            self._send(app.handle("GET", self.path))

        def do_POST(self) -> None:
            raw_length = self.headers.get("Content-Length")
            try:
                length = int(raw_length or "0")
            except ValueError:
                self.send_error(400)
                return
            if length < 0 or length > 1_048_576:
                self.send_error(413)
                return
            body = self.rfile.read(length)
            if len(body) != length:
                self.send_error(400, "incomplete request body; resend the complete request")
                return
            server.finish_admission()
            self._send(app.handle("POST", self.path, body))

        def _send(self, response: TelegramOnboardingHttpResponse) -> None:
            self.send_response(response.status)
            for name, value in response.headers.items():
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(response.body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; style-src 'unsafe-inline'; form-action 'self' tg:;",
            )
            self.end_headers()
            self.wfile.write(response.body)

        def log_message(self, format: str, *args: object) -> None:
            del format, args

    server = BoundedIngestionHttpServer((host, port), Handler, None)
    return server


__all__ = [
    "TelegramOnboardingHttpApp",
    "TelegramOnboardingHttpResponse",
    "build_telegram_onboarding_server",
]
