import html
import ipaddress
import secrets
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from http.server import ThreadingHTTPServer
from typing import Protocol
from urllib.parse import parse_qs, urlsplit

from pydantic import SecretStr

from fyralis.app.bounded_ingestion_http import (
    BoundedIngestionHttpServer,
    CompleteHeadersRequestHandler,
)
from fyralis.app.source_onboarding import TrialOnboardingError
from fyralis.app.trial_onboarding import (
    TrialOnboardingSaveResultV1,
    TrialOnboardingSnapshotV1,
)
from fyralis.app.trial_onboarding_oauth import (
    TrialOAuthError,
    TrialOAuthProvider,
)
from fyralis.connectors import validate_trial_base_url


class _OnboardingService(Protocol):
    def begin(self, provider: TrialOAuthProvider) -> str: ...

    def complete(
        self, provider: TrialOAuthProvider, *, state: str, code: str
    ) -> TrialOnboardingSnapshotV1: ...

    def deny(self, provider: TrialOAuthProvider, *, state: str, error: str) -> None: ...

    def snapshot(self) -> TrialOnboardingSnapshotV1: ...

    def save_selection(
        self,
        *,
        slack_conversation_ids: frozenset[str],
        notion_page_ids: frozenset[str],
    ) -> TrialOnboardingSaveResultV1: ...


@dataclass(frozen=True)
class TrialHttpResponse:
    status: int
    headers: dict[str, str] = field(repr=False)
    body: bytes


class TrialOnboardingWebApp:
    def __init__(
        self,
        service: _OnboardingService,
        *,
        public_base_url: str,
        operator_access_token: SecretStr,
        session_token_factory: Callable[[], str] | None = None,
    ) -> None:
        self._service = service
        self._public_base_url = validate_trial_base_url(public_base_url)
        self._operator_token = operator_access_token
        self._operator_token_available = True
        self._session_token_factory = session_token_factory or (lambda: secrets.token_urlsafe(32))
        self._session_token: str | None = None
        self._session_lock = threading.Lock()
        self._saved_selection: (
            tuple[TrialOnboardingSaveResultV1, frozenset[str], frozenset[str]] | None
        ) = None

    def handle(
        self,
        method: str,
        target: str,
        headers: Mapping[str, str],
        body: bytes,
    ) -> TrialHttpResponse:
        parsed = urlsplit(target)
        if parsed.path == "/healthz" and method == "GET":
            return self._response(200, b"ok\n", content_type="text/plain; charset=utf-8")
        if parsed.path == "/" and method == "GET":
            access = self._single(parse_qs(parsed.query), "access", required=False)
            if access is not None:
                return self._bootstrap(access)
            if not self._authenticated(headers):
                return self._response(401, b"operator authentication required\n")
            return self._response(200, self._home(), content_type="text/html; charset=utf-8")
        if parsed.path in {"/oauth/slack/start", "/oauth/notion/start"} and method == "GET":
            if not self._authenticated(headers):
                return self._response(401, b"operator authentication required\n")
            provider = self._provider_from_path(parsed.path)
            return self._redirect(self._service.begin(provider))
        if (
            parsed.path
            in {
                "/oauth/slack/callback",
                "/oauth/notion/callback",
            }
            and method == "GET"
        ):
            provider = self._provider_from_path(parsed.path)
            query = parse_qs(parsed.query)
            try:
                state_value = self._single(query, "state")
                if state_value is None:
                    raise ValueError("callback state is required")
                error = self._single(query, "error", required=False)
                if error is not None:
                    self._service.deny(provider, state=state_value, error=error)
                code_value = self._single(query, "code")
                if code_value is None:
                    raise ValueError("callback code is required")
                self._service.complete(provider, state=state_value, code=code_value)
            except (TrialOAuthError, TrialOnboardingError, ValueError):
                return self._response(400, b"onboarding callback failed safely\n")
            return self._redirect("/")
        if parsed.path == "/selection" and method == "POST":
            if not self._authenticated(headers):
                return self._response(401, b"operator authentication required\n")
            if headers.get("Origin") != self._public_base_url:
                return self._response(403, b"request origin rejected\n")
            if headers.get("Content-Type") != "application/x-www-form-urlencoded":
                return self._response(415, b"unsupported request content type\n")
            if len(body) > 1_048_576:
                return self._response(413, b"selection request exceeded byte bound\n")
            slack_ids: frozenset[str] = frozenset()
            notion_ids: frozenset[str] = frozenset()
            try:
                form = parse_qs(
                    body.decode("utf-8"),
                    keep_blank_values=False,
                    max_num_fields=20_000,
                )
                slack_ids = frozenset(form.get("slack", ()))
                notion_ids = frozenset(form.get("notion", ()))
                result = self._service.save_selection(
                    slack_conversation_ids=slack_ids,
                    notion_page_ids=notion_ids,
                )
            except (UnicodeDecodeError, ValueError, TrialOnboardingError) as error:
                if not slack_ids and not notion_ids:
                    message = (
                        "Choose at least one listed Slack conversation or Notion page, then save."
                    )
                elif isinstance(error, TrialOnboardingError) and "different bytes" in str(error):
                    message = (
                        "A disabled configuration already exists with different selections. "
                        "It is unchanged. Ask the trial operator to review those files "
                        "before starting another selection."
                    )
                else:
                    message = (
                        "Choose only resources listed on this page, then save again. "
                        "Reconnect the source if a required resource is missing."
                    )
                return self._response(
                    400,
                    self._home(error=message, slack_ids=slack_ids, notion_ids=notion_ids),
                    content_type="text/html; charset=utf-8",
                )
            with self._session_lock:
                # Feedback belongs to this disposable operator session, never a new file/store.
                self._saved_selection = (result, slack_ids, notion_ids)
            return self._redirect("/")
        return self._response(404, b"not found\n")

    def _bootstrap(self, access: str) -> TrialHttpResponse:
        expected = self._operator_token.get_secret_value()
        with self._session_lock:
            if (
                not self._operator_token_available
                or not access
                or not secrets.compare_digest(access, expected)
            ):
                return self._response(401, b"operator authentication required\n")
            session = self._session_token_factory()
            if not session:
                return self._response(500, b"could not create operator session\n")
            self._operator_token_available = False
            self._session_token = session
        response = self._redirect("/")
        response.headers["Set-Cookie"] = (
            f"fyralis_trial_session={session}; Path=/; Secure; HttpOnly; SameSite=Strict"
        )
        return response

    def _authenticated(self, headers: Mapping[str, str]) -> bool:
        with self._session_lock:
            expected = self._session_token
        if expected is None:
            return False
        cookies: dict[str, str] = {}
        for item in headers.get("Cookie", "").split(";"):
            name, separator, value = item.strip().partition("=")
            if separator:
                cookies[name] = value
        actual = cookies.get("fyralis_trial_session", "")
        return bool(actual) and secrets.compare_digest(actual, expected)

    def _home(
        self,
        *,
        error: str | None = None,
        slack_ids: frozenset[str] = frozenset(),
        notion_ids: frozenset[str] = frozenset(),
    ) -> bytes:
        snapshot = self._service.snapshot()
        with self._session_lock:
            saved = self._saved_selection
        parts = [
            '<!doctype html><html lang="en"><head><meta charset=utf-8>',
            '<meta name="viewport" content="width=device-width,initial-scale=1">',
            "<title>Fyralis trial onboarding</title></head><body>",
            "<main>",
            "<h1>Trial setup saved</h1>" if saved else "<h1>Connect data sources</h1>",
        ]
        if error:
            parts.append(f'<p role="alert">{html.escape(error)}</p>')
        if saved is not None:
            result, saved_slack, saved_notion = saved
            parts.extend(
                [
                    "<section aria-labelledby=selection-saved><h2 id=selection-saved>"
                    "Disabled trial configurations saved</h2>",
                    "<p>This save has not run source capture, ingestion or activation. "
                    "These configuration files remain disabled.</p>",
                ]
            )
            if result.slack_configuration_path is not None:
                parts.append("<h3>Selected Slack conversations</h3><ul>")
                for item in snapshot.slack.conversations if snapshot.slack else ():
                    if item.conversation_id in saved_slack:
                        parts.append(
                            f"<li>{html.escape(item.display_name)} ({html.escape(item.kind)}) "
                            f"— {html.escape(item.conversation_id)}</li>"
                        )
                parts.append("</ul>")
            if result.notion_configuration_path is not None:
                parts.append("<h3>Selected Notion pages</h3><ul>")
                for page in snapshot.notion.pages if snapshot.notion else ():
                    if page.page_id in saved_notion:
                        parts.append(
                            f"<li>{html.escape(page.display_name)} "
                            f"— {html.escape(page.page_id)}</li>"
                        )
                parts.append("</ul>")
            parts.append("<h3>Saved files</h3><ul>")
            for path in (result.slack_configuration_path, result.notion_configuration_path):
                if path is not None:
                    parts.append(f"<li>{html.escape(path.name)}</li>")
            parts.extend(
                [
                    "</ul><p>Review the protected configuration files before separately "
                    "authorizing "
                    "any capture or activation. This setup is a one-time selection, not an editor "
                    "for an existing configuration.</p>",
                    "<p>Stop this setup service and its temporary tunnel when your review "
                    "is complete."
                    "</p></section></main></body></html>",
                ]
            )
            return "".join(parts).encode()
        parts.extend(
            [
                '<p><a href="/oauth/slack/start">Connect Slack</a> ',
                '<a href="/oauth/notion/start">Connect Notion</a></p>',
                '<form method="post" action="/selection"><h2>Slack conversations</h2>',
            ]
        )
        if snapshot.slack is None:
            parts.append("<p>Slack is not connected.</p>")
        else:
            parts.append(f"<p>{html.escape(snapshot.slack.workspace_name or 'Slack')}</p>")
            for slack_item in snapshot.slack.conversations:
                parts.append(
                    '<label><input type="checkbox" name="slack" '
                    f'value="{html.escape(slack_item.conversation_id, quote=True)}"'
                    f"{' checked' if slack_item.conversation_id in slack_ids else ''}>"
                    f"{html.escape(slack_item.display_name)} "
                    f"({html.escape(slack_item.kind)})</label><br>"
                )
        parts.append("<h2>Notion pages</h2>")
        if snapshot.notion is None:
            parts.append("<p>Notion is not connected.</p>")
        else:
            parts.append(f"<p>{html.escape(snapshot.notion.workspace_name or 'Notion')}</p>")
            for notion_item in snapshot.notion.pages:
                parts.append(
                    '<label><input type="checkbox" name="notion" '
                    f'value="{html.escape(notion_item.page_id, quote=True)}"'
                    f"{' checked' if notion_item.page_id in notion_ids else ''}>"
                    f"{html.escape(notion_item.display_name)}</label><br>"
                )
        parts.append('<button type="submit">Save disabled trial configuration</button></form>')
        parts.append("</main></body></html>")
        return "".join(parts).encode()

    @staticmethod
    def _single(values: dict[str, list[str]], name: str, *, required: bool = True) -> str | None:
        found = values.get(name, [])
        if len(found) != 1 or not found[0] or len(found[0]) > 4096:
            if not required and not found:
                return None
            raise ValueError(f"query requires exactly one {name}")
        return found[0]

    @staticmethod
    def _provider_from_path(path: str) -> TrialOAuthProvider:
        return "slack" if path.startswith("/oauth/slack/") else "notion"

    @staticmethod
    def _redirect(location: str) -> TrialHttpResponse:
        return TrialHttpResponse(
            status=303,
            headers={
                "Cache-Control": "no-store",
                "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
                "Location": location,
                "Referrer-Policy": "no-referrer",
                "X-Content-Type-Options": "nosniff",
            },
            body=b"",
        )

    @staticmethod
    def _response(
        status: int, body: bytes, *, content_type: str = "text/plain; charset=utf-8"
    ) -> TrialHttpResponse:
        return TrialHttpResponse(
            status=status,
            headers={
                "Cache-Control": "no-store",
                "Content-Security-Policy": (
                    "default-src 'none'; form-action 'self'; frame-ancestors 'none'"
                ),
                "Content-Type": content_type,
                "Referrer-Policy": "no-referrer",
                "X-Content-Type-Options": "nosniff",
            },
            body=body,
        )


def build_trial_onboarding_server(
    application: TrialOnboardingWebApp,
    *,
    host: str = "127.0.0.1",
    port: int = 0,
) -> ThreadingHTTPServer:
    try:
        address = ipaddress.ip_address(host)
    except ValueError as error:
        raise ValueError("trial onboarding must bind to a literal loopback IP") from error
    if not address.is_loopback:
        raise ValueError("trial onboarding must bind to a literal loopback IP")

    class Handler(CompleteHeadersRequestHandler):
        def do_GET(self) -> None:
            self._respond(b"")

        def do_POST(self) -> None:
            raw_length = self.headers.get("Content-Length", "")
            if not raw_length.isascii() or not raw_length.isdigit():
                self.send_error(400)
                return
            length = int(raw_length)
            if length > 1_048_576:
                self.send_error(413)
                return
            body = self.rfile.read(length)
            if len(body) != length:
                self.send_error(400, "incomplete request body; resend the complete request")
                return
            self._respond(body)

        def _respond(self, body: bytes) -> None:
            server.finish_admission()
            response = application.handle(self.command, self.path, dict(self.headers), body)
            self.send_response(response.status)
            for name, value in response.headers.items():
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(response.body)))
            self.end_headers()
            self.wfile.write(response.body)

        def log_message(self, format: str, *args: object) -> None:
            return

    server = BoundedIngestionHttpServer((host, port), Handler, None)
    return server


__all__ = [
    "TrialHttpResponse",
    "TrialOnboardingWebApp",
    "build_trial_onboarding_server",
]
