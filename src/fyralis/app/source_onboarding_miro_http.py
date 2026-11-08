"""Miro OAuth setup mounted behind the shared Sources hub."""

from __future__ import annotations

import html
import logging
import secrets
from collections.abc import Mapping
from urllib.parse import parse_qs, urlsplit

from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_onboarding_admin_http import SourceOnboardingAdminHttpResponse
from fyralis.app.source_onboarding_credential_custody import SourceCredentialProjectionPendingError
from fyralis.app.source_onboarding_machine import MachineCredentialSourceOnboardingBridgeV1
from fyralis.app.source_onboarding_machine_http import MachineCredentialSourceOnboardingHttpApp
from fyralis.app.source_onboarding_miro_oauth import MiroOAuthCoordinatorV1, MiroOAuthError

_LOGGER = logging.getLogger(__name__)


class MiroSourceOnboardingHttpApp:
    """One-click OAuth entry followed by the common reviewed-scope lifecycle."""

    def __init__(
        self,
        bridge: MachineCredentialSourceOnboardingBridgeV1,
        common_app: MachineCredentialSourceOnboardingHttpApp,
        oauth: MiroOAuthCoordinatorV1,
        *,
        installation_generation: int,
        origin: str,
        client_id: str,
    ) -> None:
        if not client_id.strip():
            raise ValueError("Miro OAuth client ID is required")
        self._bridge = bridge
        self._common = common_app
        self._oauth = oauth
        self._generation = installation_generation
        self._origin = origin.rstrip("/")
        self._client_id = client_id

    @staticmethod
    def allows_unauthenticated(method: str, path: str) -> bool:
        parsed = urlsplit(path)
        return method.upper() == "GET" and parsed.path == "/oauth/callback"

    def handle(
        self,
        method: str,
        path: str,
        headers: Mapping[str, str],
        body: bytes,
        *,
        csrf_token: str,
    ) -> SourceOnboardingAdminHttpResponse:
        parsed = urlsplit(path)
        if method.upper() == "GET" and parsed.path == "/oauth/start" and not parsed.query:
            try:
                return self._redirect(self._oauth.begin())
            except (MiroOAuthError, ValueError):
                return self._html(400, self._connect_page("Miro authorization failed safely."))
        if method.upper() == "GET" and parsed.path == "/oauth/callback":
            return self._callback(parsed.query)
        if method.upper() == "POST" and parsed.path == "/verify" and not parsed.query:
            return self._verify(headers, body, csrf_token=csrf_token)
        if (
            method.upper() == "GET"
            and parsed.path == "/"
            and not parsed.query
            and self._bridge.lifecycle.snapshot.state
            in {SourceConnectionStateV1.SETUP, SourceConnectionStateV1.AUTHORIZATION_READY}
        ):
            if self._bridge.lifecycle.snapshot.state is SourceConnectionStateV1.AUTHORIZATION_READY:
                return self._html(200, self._pending_page(csrf_token))
            return self._html(200, self._connect_page())
        return self._common.handle(method, path, headers, body, csrf_token=csrf_token)

    def _callback(self, query: str) -> SourceOnboardingAdminHttpResponse:
        stage = "query_decode"
        field_shape: tuple[tuple[str, int], ...] = ()
        try:
            values = parse_qs(query, keep_blank_values=False, strict_parsing=True, max_num_fields=5)
            field_shape = tuple(sorted((name, len(items)) for name, items in values.items()))
            stage = "state_validation"
            state = self._one(values, "state")
            stage = "error_validation"
            error = self._optional_one(values, "error")
            expected = {"state", "error", "client_id"}
            success_shapes = (
                {"state", "code", "client_id"},
                {"state", "code", "client_id", "team_id"},
                {"state", "code", "client_id", "team_id", "user_id"},
            )
            stage = "field_shape_validation"
            if (error is not None and set(values) != expected) or (
                error is None and set(values) not in success_shapes
            ):
                raise ValueError("Miro OAuth callback fields are invalid")
            if error is not None:
                stage = "denial"
                self._oauth.deny(state=state)
            stage = "exchange"
            grant = self._oauth.complete(
                state=state,
                code=self._one(values, "code"),
                callback_client_id=self._one(values, "client_id"),
                callback_team_id=self._optional_one(values, "team_id"),
                callback_user_id=self._optional_one(values, "user_id"),
            )
            stage = "custody_and_authority"
            self._bridge.submit_deferred(
                installation_generation=self._generation,
                credential=grant.token_bundle,
                setup_values={"team_id": grant.team_id, "user_id": grant.user_id},
            )
        except SourceCredentialProjectionPendingError:
            return self._text(
                409,
                "credential projection pending; return to Miro setup and authorize again after "
                "propagation\n",
            )
        except (MiroOAuthError, UnicodeDecodeError, ValueError) as error:
            reason = (
                str(error) if isinstance(error, MiroOAuthError) else "callback validation failed"
            )
            _LOGGER.warning(
                "Miro callback failed safely at %s (%s: %s); field_shape=%s",
                stage,
                type(error).__name__,
                reason,
                field_shape,
            )
            return self._text(400, "Miro callback failed safely\n")
        return self._redirect("/sources/miro/setup")

    def _verify(
        self,
        headers: Mapping[str, str],
        body: bytes,
        *,
        csrf_token: str,
    ) -> SourceOnboardingAdminHttpResponse:
        if headers.get("origin") != self._origin:
            return self._text(403, "request origin rejected\n")
        if headers.get("content-type", "").partition(";")[0].strip().lower() != (
            "application/x-www-form-urlencoded"
        ):
            return self._text(415, "form content type required\n")
        try:
            values = parse_qs(
                body.decode("utf-8"),
                keep_blank_values=False,
                strict_parsing=True,
                max_num_fields=4,
            )
            if set(values) != {"csrf_token", "generation"}:
                raise ValueError("Miro verify form fields are invalid")
            if not secrets.compare_digest(self._one(values, "csrf_token"), csrf_token):
                return self._text(403, "csrf token required\n")
            if int(self._one(values, "generation")) != self._generation:
                raise ValueError("Miro source generation is stale")
            self._bridge.verify_submitted(installation_generation=self._generation)
        except SourceCredentialProjectionPendingError:
            return self._html(
                409,
                self._pending_page(
                    csrf_token,
                    failure="The credential mount is still updating. Wait, then try again.",
                ),
            )
        except (UnicodeDecodeError, ValueError):
            return self._html(
                400,
                self._pending_page(csrf_token, failure="Miro verification failed safely."),
            )
        return self._redirect("/sources/miro/setup")

    def _connect_page(self, failure: str | None = None) -> str:
        error = f'<p class="error">{html.escape(failure)}</p>' if failure else ""
        callback = f"{self._origin}/oauth/miro/callback"
        manifest = (
            "appName: Fyralis\n"
            "sdkVersion: SDK_V2\n"
            "redirectUris:\n"
            f"  - {callback}\n"
            "scopes:\n"
            "  - boards:read"
        )
        return (
            '<!doctype html><html><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            "<title>Fyralis — Miro setup</title></head><body>"
            '<p><a href="/sources/miro">Back to Miro</a></p>'
            f"{error}<h1>Connect Miro</h1>"
            "<p>Authorize the Miro team and Fyralis will discover the boards visible to the "
            "authorizing user. Team administrator status does not expose private boards that user "
            "cannot access.</p>"
            "<details><summary>Customer-owned Miro app configuration</summary>"
            "<p>This deployment uses a customer-owned app. In Miro Your apps, create or open "
            "the app, enable expiring user authorization tokens, paste this exact manifest, and "
            "confirm the Client ID below. Keep the Client secret only in the Fyralis deployment "
            "secret; never paste it into this page.</p>"
            '<p><a href="https://miro.com/app/settings/user-profile/apps" target="_blank" '
            'rel="noopener noreferrer">Open Miro Your apps</a> · '
            '<a href="https://developers.miro.com/docs/app-manifest" target="_blank" '
            'rel="noopener noreferrer">Manifest reference</a></p>'
            f"<pre>{html.escape(manifest)}</pre>"
            f"<p>Expected Client ID: <code>{html.escape(self._client_id)}</code><br>"
            f"Exact OAuth callback: <code>{html.escape(callback)}</code></p></details>"
            '<p><a class="button" href="/sources/miro/setup/oauth/start">Connect Miro</a></p>'
            '<p><a href="https://developers.miro.com/docs/getting-started-with-oauth" '
            'target="_blank" rel="noopener noreferrer">How Miro authorization works</a>.</p>'
            "</body></html>"
        )

    def _pending_page(self, csrf_token: str, failure: str | None = None) -> str:
        error = f'<p class="error">{html.escape(failure)}</p>' if failure else ""
        return (
            '<!doctype html><html><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            "<title>Fyralis — Miro setup</title></head><body>"
            '<p><a href="/sources/miro">Back to Miro</a></p>'
            f"{error}<h1>Finish Miro verification</h1>"
            "<p>The grant is stored and this source remains disabled. Continue after the "
            "Kubernetes Secret mount has updated.</p>"
            '<form method="post" action="/sources/miro/setup/verify">'
            f'<input type="hidden" name="csrf_token" value="{html.escape(csrf_token, quote=True)}">'
            f'<input type="hidden" name="generation" value="{self._generation}">'
            '<button type="submit">Verify team and discover boards</button></form>'
            "</body></html>"
        )

    @staticmethod
    def _one(values: Mapping[str, list[str]], name: str) -> str:
        items = values.get(name)
        if items is None or len(items) != 1 or not items[0]:
            raise ValueError("invalid OAuth callback field")
        return items[0]

    @staticmethod
    def _optional_one(values: Mapping[str, list[str]], name: str) -> str | None:
        items = values.get(name)
        if items is None:
            return None
        if len(items) != 1 or not items[0]:
            raise ValueError("invalid OAuth callback field")
        return items[0]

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
            status=303, headers={"Location": location}, body=b""
        )


__all__ = ["MiroSourceOnboardingHttpApp"]
