"""Miro OAuth setup mounted behind the shared Sources hub."""

from __future__ import annotations

import html
import logging
import secrets
from collections.abc import Callable, Mapping
from urllib.parse import parse_qs, urlsplit

from pydantic import SecretStr

from fyralis.app.miro_app_credentials import MiroAppConfigurationError, MiroAppProjectionPending
from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_oauth_credential_manager import SourceOAuthCredentialRefreshError
from fyralis.app.source_onboarding_admin_http import SourceOnboardingAdminHttpResponse
from fyralis.app.source_onboarding_credential_custody import (
    SourceCredentialCustodyError,
    SourceCredentialProjectionPendingError,
)
from fyralis.app.source_onboarding_machine import MachineCredentialSourceOnboardingBridgeV1
from fyralis.app.source_onboarding_machine_http import MachineCredentialSourceOnboardingHttpApp
from fyralis.app.source_onboarding_miro_canary import MiroPreviewCanaryReceiptV1
from fyralis.app.source_onboarding_miro_oauth import MiroOAuthCoordinatorV1, MiroOAuthError
from fyralis.connectors.http import SourceHttpError
from fyralis.connectors.miro import MiroRejected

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
        client_id: str | None = None,
        validate_current: Callable[[], None] = lambda: None,
        validate_generation: Callable[[], None] = lambda: None,
        credential_failure: Callable[[Exception], None] = lambda error: None,
        client_secret_reference: str | None = "MIRO_CLIENT_SECRET",
        app_preflight: Callable[[], str | None] = lambda: None,
        app_configure: Callable[..., None] | None = None,
        app_reuse: Callable[[], None] | None = None,
        reviewed_page_bound: Callable[[], int | None] = lambda: None,
        validate_canary: Callable[[], None] = lambda: None,
        preview_receipt: Callable[[], MiroPreviewCanaryReceiptV1 | None] = lambda: None,
        preview_failure: Callable[[], str | None] = lambda: None,
    ) -> None:
        if app_configure is None and (client_id is None or not client_id.strip()):
            raise ValueError("Miro OAuth client ID is required")
        self._bridge = bridge
        self._common = common_app
        self._oauth = oauth
        self._generation = installation_generation
        self._origin = origin.rstrip("/")
        self._client_id = client_id
        self._validate_current = validate_current
        self._validate_generation = validate_generation
        self._credential_failure = credential_failure
        self._client_secret_reference = client_secret_reference
        self._app_preflight = app_preflight
        self._app_configure = app_configure
        self._app_reuse = app_reuse
        self._reviewed_page_bound = reviewed_page_bound
        self._validate_canary = validate_canary
        self._preview_receipt = preview_receipt
        self._preview_failure = preview_failure
        self._reconnect: Callable[[], None] | None = None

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
        if method.upper() == "GET" and parsed.path == "/app-manifest" and not parsed.query:
            return SourceOnboardingAdminHttpResponse(
                200,
                {
                    "Content-Type": "application/yaml",
                    "Cache-Control": "no-store",
                    "Content-Disposition": 'attachment; filename="fyralis-miro-app.yaml"',
                },
                self._app_manifest().encode(),
            )
        if parsed.path in {"/app/configure", "/app/reuse"}:
            if method.upper() != "POST" or parsed.query:
                return self._text(405, "Miro app setup requires POST without query\n")
            return self._app_setup(parsed.path, headers, body, csrf_token=csrf_token)
        if method.upper() == "GET" and parsed.path == "/oauth/start" and not parsed.query:
            try:
                if self._bridge.lifecycle.snapshot.state is SourceConnectionStateV1.SETUP:
                    problem = self._app_preflight()
                    if problem is not None:
                        return self._html(409, self._connect_page(problem, csrf_token=csrf_token))
                self._authorize_setup()
                return self._redirect(self._oauth.begin())
            except (MiroAppConfigurationError, MiroAppProjectionPending) as error:
                return self._html(409, self._connect_page(str(error), csrf_token=csrf_token))
            except (MiroOAuthError, ValueError):
                return self._html(
                    400,
                    self._connect_page("Miro authorization failed safely.", csrf_token=csrf_token),
                )
        if method.upper() == "GET" and parsed.path == "/oauth/callback":
            return self._callback(parsed.query)
        if (
            method.upper() == "POST"
            and not parsed.query
            and parsed.path
            in {
                "/verify",
                "/recover",
                "/reconnect",
                "/selection",
                "/canary",
                "/ready",
                "/activate",
                "/disconnect",
            }
        ):
            return self._post(parsed.path, headers, body, csrf_token=csrf_token)
        if method.upper() == "POST":
            return self._text(404, "Miro setup route not found\n")
        if (
            method.upper() == "GET"
            and parsed.path == "/"
            and not parsed.query
            and self._bridge.lifecycle.snapshot.state
            in {
                SourceConnectionStateV1.ACTION_REQUIRED,
                SourceConnectionStateV1.DISCONNECTED,
            }
        ):
            return self._html(200, self._reconnect_page(csrf_token))
        if (
            method.upper() == "GET"
            and parsed.path == "/"
            and not parsed.query
            and self._bridge.lifecycle.snapshot.state
            in {SourceConnectionStateV1.SETUP, SourceConnectionStateV1.AUTHORIZATION_READY}
        ):
            if self._bridge.lifecycle.snapshot.state is SourceConnectionStateV1.AUTHORIZATION_READY:
                return self._html(200, self._pending_page(csrf_token))
            return self._html(200, self._connect_page(csrf_token=csrf_token))
        response = self._common.handle(method, path, headers, body, csrf_token=csrf_token)
        if method.upper() == "GET" and parsed.path == "/" and not parsed.query:
            return self._html(response.status, self._review_page(csrf_token))
        return response

    def _app_setup(
        self, path: str, headers: Mapping[str, str], body: bytes, *, csrf_token: str
    ) -> SourceOnboardingAdminHttpResponse:
        headers = {name.lower(): value for name, value in headers.items()}
        if self._app_configure is None:
            return self._text(404, "Guided Miro app setup is not configured\n")
        if not csrf_token or headers.get("origin") != self._origin:
            return self._text(403, "authenticated same-origin operator required\n")
        if (
            headers.get("content-type", "").partition(";")[0].lower().strip()
            != "application/x-www-form-urlencoded"
        ):
            return self._text(415, "form content type required\n")
        try:
            if len(body) > 1_048_576:
                raise ValueError
            values = parse_qs(
                body.decode("utf-8"), keep_blank_values=False, strict_parsing=True, max_num_fields=4
            )
            expected = {"csrf_token", "generation"}
            if path == "/app/configure":
                expected |= {"client_id", "client_secret"}
            if set(values) != expected:
                raise ValueError
            if not secrets.compare_digest(self._one(values, "csrf_token"), csrf_token):
                return self._text(403, "csrf token required\n")
            if int(self._one(values, "generation")) != self._generation:
                raise ValueError
            self._validate_generation()
            if self._bridge.lifecycle.snapshot.state is not SourceConnectionStateV1.SETUP:
                raise MiroAppConfigurationError(
                    "Start reviewed reconnect before changing the Miro app."
                )
            if path == "/app/reuse":
                if self._app_reuse is None:
                    raise ValueError
                self._app_reuse()
            else:
                self._app_configure(
                    client_id=self._one(values, "client_id"),
                    client_secret=SecretStr(self._one(values, "client_secret")),
                )
        except (MiroAppConfigurationError, MiroAppProjectionPending) as error:
            return self._html(409, self._connect_page(str(error), csrf_token=csrf_token))
        except SourceCredentialCustodyError:
            return self._html(
                409,
                self._connect_page(
                    "The dedicated Miro app Secret could not be updated. "
                    "Ask the deployment administrator to provision its configured target "
                    "and exact onboarding PATCH permission, then save again. "
                    "No authorization was started.",
                    csrf_token=csrf_token,
                ),
            )
        except (ValueError, UnicodeDecodeError):
            return self._html(
                400,
                self._connect_page(
                    "App setup was rejected safely. Reopen current setup and enter "
                    "the provider-issued "
                    "Client ID and Client secret. Submitted secrets are never displayed.",
                    csrf_token=csrf_token,
                ),
            )
        return self._redirect("/sources/miro/setup")

    def _callback(self, query: str) -> SourceOnboardingAdminHttpResponse:
        stage = "query_decode"
        field_shape: tuple[tuple[str, int], ...] = ()
        try:
            self._authorize_setup()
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
            self._authorize_setup()
            self._bridge.submit_deferred(
                installation_generation=self._generation,
                credential=grant.token_bundle,
                setup_values={"team_id": grant.team_id, "user_id": grant.user_id},
            )
        except MiroAppProjectionPending:
            return self._html(
                409,
                "<p>Miro app projection is pending. Wait for the protected mount, "
                'then <a href="/sources/miro/setup">return to setup</a> '
                "and start fresh authorization. "
                "Do not reload this callback.</p>",
            )
        except MiroAppConfigurationError as error:
            return self._html(400, self._connect_page(str(error)))
        except SourceCredentialProjectionPendingError:
            return self._html(
                409,
                "<p>The grant is stored and the credential mount is updating. "
                'Do not authorize again. <a href="/sources/miro/setup">Return to Miro setup</a> '
                "and retry verification after propagation.</p>",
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
            if self._bridge.lifecycle.snapshot.state is not SourceConnectionStateV1.SETUP:
                return self._html(
                    400,
                    "<p>This OAuth attempt is no longer current. The stored grant remains "
                    'unchanged. <a href="/sources/miro/setup">Return to Miro setup</a> '
                    "to continue verification or review reconnect.</p>",
                )
            message = (
                str(error)
                if isinstance(error, MiroOAuthError)
                else "Miro callback validation failed safely."
            )
            return self._html(
                400, self._connect_page(message + " Start a fresh Miro authorization from setup.")
            )
        return self._redirect("/sources/miro/setup")

    def _authorize_setup(self) -> None:
        self._validate_current()
        if self._bridge.lifecycle.snapshot.state is not SourceConnectionStateV1.SETUP:
            raise MiroOAuthError(
                "This grant is already stored or fenced; return to setup and use Reconnect"
            )

    def _post(
        self, path: str, headers: Mapping[str, str], body: bytes, *, csrf_token: str
    ) -> SourceOnboardingAdminHttpResponse:
        headers = {name.lower(): value for name, value in headers.items()}
        if headers.get("origin") != self._origin:
            return self._text(403, "request origin rejected\n")
        if (
            headers.get("content-type", "").partition(";")[0].strip().lower()
            != "application/x-www-form-urlencoded"
        ):
            return self._text(415, "form content type required\n")
        try:
            if len(body) > 65_536:
                raise ValueError("form exceeded byte bound")
            values = parse_qs(
                body.decode("utf-8"),
                keep_blank_values=False,
                strict_parsing=True,
                max_num_fields=104,
            )
            permitted = (
                {"csrf_token", "generation", "resource_id"}
                if path == "/selection"
                else {"csrf_token", "generation"}
            )
            if not set(values) <= permitted or not {"csrf_token", "generation"} <= set(values):
                raise ValueError("Miro form fields are invalid")
            if not secrets.compare_digest(self._one(values, "csrf_token"), csrf_token):
                return self._text(403, "csrf token required\n")
            if int(self._one(values, "generation")) != self._generation:
                raise ValueError("Miro source generation is stale")
            self._validate_generation()
            if path == "/reconnect":
                if self._reconnect is None:
                    raise ValueError("Miro reconnect is unavailable")
                self._reconnect()
            elif path == "/recover":
                self._bridge.reverify_selected_scope(installation_generation=self._generation)
            else:
                self._validate_current()
                if path == "/verify":
                    self._bridge.verify_submitted(installation_generation=self._generation)
                else:
                    # Reuse the existing lifecycle/provider actions; Miro owns its closed HTTP
                    # input and typed errors so programming/database failures are not swallowed.
                    if path in {"/ready", "/activate"}:
                        self._validate_canary()
                    self._common._apply(path, values)
        except MiroAppProjectionPending as error:
            return self._html(409, self._pending_page(csrf_token, failure=str(error)))
        except MiroAppConfigurationError as error:
            self._credential_failure(error)
            return self._html(409, self._reconnect_page(csrf_token))
        except SourceCredentialProjectionPendingError:
            return self._html(
                409,
                self._pending_page(
                    csrf_token,
                    "The credential mount is still updating. Wait, then retry verification; "
                    "do not authorize again.",
                ),
            )
        except (SourceHttpError, SourceOAuthCredentialRefreshError) as error:
            self._credential_failure(error)
            if self._bridge.lifecycle.snapshot.state is SourceConnectionStateV1.ACTION_REQUIRED:
                return self._html(409, self._reconnect_page(csrf_token))
            return self._html(
                409,
                self._review_page(
                    csrf_token,
                    failure="Miro could not complete this read. Wait, then retry this step.",
                ),
            )
        except MiroRejected as error:
            return self._html(400, self._review_page(csrf_token, failure=str(error)))
        except (UnicodeDecodeError, ValueError, MiroOAuthError):
            return self._html(
                400,
                self._reconnect_page(csrf_token)
                if self._bridge.lifecycle.snapshot.state
                in {
                    SourceConnectionStateV1.ACTION_REQUIRED,
                    SourceConnectionStateV1.DISCONNECTED,
                }
                else self._review_page(
                    csrf_token,
                    failure="Miro setup could not complete. Review the current generation, "
                    "authority and selected boards, then retry. If a bounded read cannot finish, "
                    "use Reconnect and select fewer or smaller boards. "
                    "This does not establish complete inventory.",
                ),
            )
        return self._redirect("/sources/miro/setup")

    def _review_page(self, csrf_token: str, *, failure: str | None = None) -> str:
        state = self._bridge.lifecycle.snapshot.state
        if state is SourceConnectionStateV1.AUTHORIZATION_READY:
            return self._pending_page(csrf_token, failure)
        if state is SourceConnectionStateV1.SETUP:
            return self._connect_page(failure)
        invalid = self._preview_failure()
        if invalid is not None:
            return (
                "<!doctype html><html><head><title>Miro preview needs review</title></head><body>"
                "<h1>Miro preview needs review</h1><p>"
                + html.escape(invalid)
                + "</p>"
                + self._reconnect_form(csrf_token)
                + "</body></html>"
            )
        content = self._common._page(csrf_token, failure=failure)
        preview = self._preview_receipt()
        if preview is not None and state in {
            SourceConnectionStateV1.CANARY_PASSED,
            SourceConnectionStateV1.READY,
        }:
            content = content.replace(
                "</body>",
                "<p>Sealed local parser preview: "
                + str(preview.item_count)
                + " item(s) from board "
                + html.escape(preview.sampled_board_id)
                + ", within the reviewed limit "
                + str(preview.item_limit)
                + ". One item page was sampled; "
                + (
                    "more provider pages remain. "
                    if preview.provider_has_more
                    else "no continuation was returned. "
                )
                + "This is not a complete board capture. No preview content was published; "
                "the source remains disabled until approval and activation.</p></body>",
            )
        elif state is SourceConnectionStateV1.SCOPE_SELECTED:
            content = content.replace(
                "</body>",
                "<p>Miro needs a configured preview limit of 10 to 100. The preview samples "
                "one selected board and one bounded item page, validates current parser output "
                "and seals local custody without publishing content.</p></body>",
            )
        bound = self._reviewed_page_bound()
        notice = (
            ""
            if bound is None
            else (
                f"<p>Reviewed production bound: at most {bound} pages per native cycle. "
                "A clipped or failed bounded read does not establish complete inventory. "
                "Leave a board disabled if it cannot finish within this reviewed bound.</p>"
            )
        )
        return content.replace("</body>", notice + self._reconnect_form(csrf_token) + "</body>")

    def _reconnect_form(self, csrf_token: str) -> str:
        return (
            '<form method="post" action="/sources/miro/setup/reconnect">'
            f'<input type="hidden" name="csrf_token" value="{html.escape(csrf_token, quote=True)}">'
            f'<input type="hidden" name="generation" value="{self._generation}">'
            "<p>Reconnect retires this local grant and starts a disabled successor. "
            "Authorize the same reviewed team, "
            "select boards explicitly, then run a fresh canary and approve activation.</p>"
            '<button type="submit">Reconnect Miro</button></form>'
        )

    def _reconnect_page(self, csrf_token: str) -> str:
        recovery = ""
        if self._bridge.can_recover:
            recovery = (
                "<p>Verify the same identity and boards again using the current grant, "
                "then review a fresh bounded preview before activation.</p>"
                '<form method="post" action="/sources/miro/setup/recover">'
                '<input type="hidden" name="csrf_token" '
                f'value="{html.escape(csrf_token, quote=True)}">'
                f'<input type="hidden" name="generation" value="{self._generation}">'
                '<button type="submit">Verify same boards again</button></form>'
            )
        return (
            '<!doctype html><html><head><meta charset="utf-8">'
            "<title>Miro reconnect</title></head><body>"
            "<h1>Miro needs attention</h1><p>This source remains fenced. "
            "Acquisition stays disabled until verification and review complete.</p>"
            + recovery
            + self._reconnect_form(csrf_token)
            + "</body></html>"
        )

    def _app_manifest(self) -> str:
        return (
            "appName: Fyralis\n"
            "sdkVersion: SDK_V2\n"
            "redirectUris:\n"
            f"  - {self._origin}/oauth/miro/callback\n"
            "scopes:\n"
            "  - boards:read\n"
        )

    def _connect_page(self, failure: str | None = None, *, csrf_token: str = "") -> str:
        error = f'<p class="error">{html.escape(failure)}</p>' if failure else ""
        callback = f"{self._origin}/oauth/miro/callback"
        manifest = self._app_manifest()
        guided = ""
        if self._app_configure is not None and csrf_token:
            hidden = (
                '<input type="hidden" name="csrf_token" '
                f'value="{html.escape(csrf_token, quote=True)}">'
                f'<input type="hidden" name="generation" value="{self._generation}">'
            )
            guided = (
                "<h2>2. Save the customer-owned app</h2><p>The Client secret goes directly to its "
                "dedicated deployment Secret and is never shown again. Saving is not provider "
                "verification; successful fresh authorization verifies the callback.</p>"
                '<form method="post" action="/sources/miro/setup/app/configure">'
                + hidden
                + '<label>OAuth Client ID<input name="client_id" required '
                'maxlength="512" autocomplete="off"></label>'
                '<label>OAuth Client secret<input type="password" name="client_secret" required '
                'maxlength="4096" autocomplete="new-password"></label>'
                '<button type="submit">Save app credentials</button></form>'
            )
            if self._app_reuse is not None:
                guided += (
                    '<form method="post" action="/sources/miro/setup/app/reuse">'
                    + hidden
                    + '<button type="submit">Reuse the previous reviewed app</button></form>'
                    "<p>Reuse requires reviewed reconnect and retirement of the previous grant. "
                    "Fresh consent, board selection and approval are still required.</p>"
                )
        problem = (
            self._app_preflight()
            if self._bridge.lifecycle.snapshot.state is SourceConnectionStateV1.SETUP
            else None
        )
        connect = (
            f'<p class="error">{html.escape(problem)}</p>'
            if problem is not None
            else '<p><a class="button" href="/sources/miro/setup/oauth/start">Connect Miro</a></p>'
        )
        custody = (
            "Enter the provider-issued Client ID and Client secret in the protected form below. "
            "Do not paste an access token, team ID, user ID or board ID."
            if self._app_configure is not None
            else "Keep the Client secret in the Fyralis deployment secret; "
            "never paste it into this page."
        )
        legacy = (
            ""
            if self._app_configure is not None
            else "<p>Store the Client secret in protected deployment reference "
            f"<code>{html.escape(self._client_secret_reference or '')}</code>, "
            "then roll this onboarding workload. "
            "This legacy page does not write deployment secrets.</p>"
            + f"<p>Expected Client ID: <code>{html.escape(self._client_id or '')}</code></p>"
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
            '<section class="provider-setup-guide"><h2>1. Prepare the customer-owned Miro app</h2>'
            "<p>This deployment uses a customer-owned app. In Miro Your apps, create or open "
            "the app with <b>Expire user authorization token</b> selected at creation, "
            "paste this exact manifest, and "
            "confirm the Client ID. Token lifetime cannot be changed after app creation; "
            "replace a non-expiring app before connecting. "
            f"{custody}</p>"
            '<p><a href="https://miro.com/app/settings/user-profile/apps" target="_blank" '
            'rel="noopener noreferrer">Open Miro Your apps</a> · '
            '<a href="https://developers.miro.com/docs/app-manifest" target="_blank" '
            'rel="noopener noreferrer">Manifest reference</a></p>'
            '<p><a href="/sources/miro/setup/app-manifest">'
            "Download the exact Miro app manifest</a></p>"
            f"<pre>{html.escape(manifest)}</pre>"
            f"{legacy}<p>Exact OAuth callback: <code>{html.escape(callback)}</code></p></section>"
            f"{guided}"
            f"<h2>3. Authorize Miro</h2>{connect}"
            "<p>For installation outside the Developer team, use the app settings Share app "
            "installation URL and any required team approval. Marketplace publication is optional. "
            '<a href="https://developers.miro.com/docs/deploy-a-miro-app" target="_blank" '
            'rel="noopener noreferrer">Official distribution instructions</a>.</p>'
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
            "<details><summary>Correct app permissions or replace this grant</summary>"
            "<p>If verification rejects the grant, confirm the app requests only boards:read "
            "and was created with expiring user authorization tokens, then use reviewed reconnect "
            "for fresh consent. A delayed mount only needs verification again.</p>"
            + self._reconnect_form(csrf_token)
            + "</details></body></html>"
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
            headers={"Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store"},
            body=value.encode(),
        )

    @staticmethod
    def _text(status: int, value: str) -> SourceOnboardingAdminHttpResponse:
        return SourceOnboardingAdminHttpResponse(
            status=status,
            headers={"Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store"},
            body=value.encode(),
        )

    @staticmethod
    def _redirect(location: str) -> SourceOnboardingAdminHttpResponse:
        return SourceOnboardingAdminHttpResponse(
            status=303, headers={"Location": location, "Cache-Control": "no-store"}, body=b""
        )


__all__ = ["MiroSourceOnboardingHttpApp"]
