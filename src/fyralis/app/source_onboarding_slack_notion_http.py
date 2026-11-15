"""Slack and Notion OAuth setup mounted behind the shared Sources hub."""

from __future__ import annotations

import html
import json
import re
import secrets
from collections.abc import Callable, Mapping
from urllib.parse import parse_qs, urlsplit

from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_onboarding import TrialOnboardingError
from fyralis.app.source_onboarding_admin_http import SourceOnboardingAdminHttpResponse
from fyralis.app.source_onboarding_credential_custody import SourceCredentialProjectionPendingError
from fyralis.app.source_onboarding_slack_notion import SlackNotionSourceOnboardingBridgeV1
from fyralis.app.trial_onboarding_oauth import (
    SlackOAuthAuthorizationError,
    TrialOAuthError,
    TrialOAuthProvider,
    slack_trial_manifest_v1,
)

_MAX_FORM_BYTES = 1_048_576
_FORM_CONTENT_TYPE = "application/x-www-form-urlencoded"
_COMPARTMENT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


class SlackNotionSourceOnboardingHttpApp:
    """Provider-specific OAuth and selection forms sharing the hub operator session."""

    def __init__(
        self,
        bridge: SlackNotionSourceOnboardingBridgeV1,
        *,
        provider: TrialOAuthProvider,
        installation_generation: int,
        origin: str | None = None,
        slack_signing_secret_location: str | None = None,
        reconnect: Callable[[], None] | None = None,
    ) -> None:
        if provider not in {"slack", "notion"}:
            raise ValueError("source OAuth provider is unsupported")
        if type(installation_generation) is not int or installation_generation < 1:
            raise ValueError("source onboarding installation generation is invalid")
        self._bridge = bridge
        self._provider = provider
        self._generation = installation_generation
        self._origin = origin.rstrip("/") if origin is not None else None
        self._slack_signing_secret_location = slack_signing_secret_location
        self._reconnect = reconnect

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
        method = method.upper()
        parsed = urlsplit(path)
        if method == "GET" and parsed.path == "/oauth/callback":
            return self._callback(parsed.query)
        if method == "GET" and parsed.path == "/oauth/start":
            try:
                location = self._bridge.begin_oauth(
                    self._provider,
                    installation_generation=self._generation,
                )
            except (TrialOAuthError, TrialOnboardingError, ValueError):
                return self._html(
                    400,
                    self._page(csrf_token, failure="Authorization failed safely."),
                )
            return self._redirect(location)
        if method == "GET" and parsed.path == "/app-manifest" and not parsed.query:
            if self._provider != "slack" or self._origin is None:
                return self._text(404, "source app manifest is unavailable\n")
            payload = (
                json.dumps(
                    slack_trial_manifest_v1(self._origin),
                    indent=2,
                    sort_keys=True,
                )
                + "\n"
            ).encode()
            return SourceOnboardingAdminHttpResponse(
                status=200,
                headers={
                    "Content-Type": "application/json; charset=utf-8",
                    "Content-Disposition": 'attachment; filename="fyralis-slack-app-manifest.json"',
                    "Cache-Control": "no-store",
                },
                body=payload,
            )
        if method == "GET" and parsed.path == "/" and not parsed.query:
            return self._html(200, self._page(csrf_token))
        if (
            method == "POST"
            and parsed.path
            in {
                "/verify",
                "/selection",
                "/canary",
                "/ready",
                "/activate",
                "/disconnect",
                "/reconnect",
            }
            and not parsed.query
        ):
            return self._action(parsed.path, headers, body, csrf_token=csrf_token)
        return self._text(404, "source setup route not found\n")

    def _callback(self, query: str) -> SourceOnboardingAdminHttpResponse:
        try:
            values = parse_qs(
                query,
                keep_blank_values=False,
                strict_parsing=True,
                max_num_fields=4,
            )
            state = self._one(values, "state")
            error = self._optional_one(values, "error")
            allowed = {"state", "error"} if error is not None else {"state", "code"}
            if set(values) != allowed:
                raise ValueError("OAuth callback fields are invalid")
            if error is not None:
                self._bridge.deny_oauth(
                    self._provider,
                    installation_generation=self._generation,
                    state=state,
                    error=error,
                )
                return self._text(400, "authorization was denied safely\n")
            self._bridge.complete_oauth(
                self._provider,
                installation_generation=self._generation,
                state=state,
                code=self._one(values, "code"),
            )
        except SourceCredentialProjectionPendingError:
            return self._html(
                409,
                self._document(
                    "<h1>Credential projection pending</h1>"
                    "<p>The deployment has not mounted the saved credential yet. Wait briefly, "
                    "then return to setup and retry verification. Keep the existing authorization; "
                    "do not authorize again or reload this callback.</p>"
                    f'<p><a class="button" href="/sources/{self._provider}/setup">'
                    "Return to setup</a></p>"
                ),
            )
        except SlackOAuthAuthorizationError as error:
            return self._callback_failure(error)
        except (TrialOAuthError, TrialOnboardingError, UnicodeDecodeError, ValueError):
            return self._callback_failure()
        except Exception:
            # Provider/custody extensions must not render exception text or response bodies.
            if self._provider != "slack":
                raise
            return self._callback_failure()
        return self._redirect(f"/sources/{self._provider}/setup")

    def _callback_failure(
        self, error: SlackOAuthAuthorizationError | None = None
    ) -> SourceOnboardingAdminHttpResponse:
        if self._provider != "slack":
            return self._text(400, "source callback failed safely\n")
        safe = error or SlackOAuthAuthorizationError("exchange_failed")
        callback = (
            f"<p>Exact callback: <code>{html.escape(self._origin)}/oauth/slack/callback</code>.</p>"
            if safe.code == "redirect_mismatch" and self._origin is not None
            else ""
        )
        return self._html(
            400,
            self._document(
                "<h1>Slack authorization needs correction</h1>"
                f"<p>Failure code: <code>{html.escape(safe.code)}</code>.</p>"
                f"<p>{html.escape(safe.safe_message)}</p>{callback}"
                "<p>Return to setup and start a new authorization with Connect Slack. "
                "This callback cannot be reused; a new authorization creates "
                "fresh one-use state.</p>"
                '<p><a class="button" href="/sources/slack/setup">Return to Slack setup</a></p>'
            ),
        )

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
        if headers.get("content-type", "").partition(";")[0].strip().lower() != _FORM_CONTENT_TYPE:
            return self._text(415, "form content type required\n")
        try:
            form = self._form(body)
            expected_fields = {"csrf_token", "generation"}
            actual_fields = set(form)
            if path == "/selection":
                expected_fields.add("resource_id")
                invalid = actual_fields - expected_fields
                if any(not name.startswith("access.") for name in invalid):
                    raise ValueError("source selection fields are invalid")
            elif path == "/disconnect" and self._provider == "notion":
                expected_fields.add("provider_cleanup_confirmed")
                if actual_fields != expected_fields:
                    raise ValueError("source disconnect fields are invalid")
            elif actual_fields != expected_fields:
                raise ValueError("source selection fields are invalid")
            if path == "/selection" and not expected_fields <= actual_fields:
                raise ValueError("source selection fields are invalid")
            if not secrets.compare_digest(self._one(form, "csrf_token"), csrf_token):
                return self._text(403, "csrf token required\n")
            if int(self._one(form, "generation")) != self._generation:
                raise ValueError("source selection generation is stale")
            if (
                path == "/disconnect"
                and self._provider == "notion"
                and self._one(form, "provider_cleanup_confirmed") != "yes"
            ):
                raise ValueError("Notion connection removal is not confirmed")
            self._apply(path, form)
        except SourceCredentialProjectionPendingError:
            return self._html(
                409,
                self._page(
                    csrf_token,
                    failure=(
                        "Credential projection is pending. The deployment has not mounted "
                        "the saved credential yet. Wait briefly, then retry verification below. "
                        "Your existing "
                        "authorization is retained; do not authorize again."
                    ),
                ),
            )
        except (TrialOAuthError, TrialOnboardingError, UnicodeDecodeError, ValueError):
            failure = "Resource selection failed safely."
            if self._provider == "slack" and path == "/reconnect":
                failure = (
                    "Reconnect could not complete safely. If an existing credential refresh is "
                    "in flight, wait briefly and retry Start reviewed reconnect. "
                    "A stopped generation will remain fenced; no successor is enabled "
                    "automatically."
                )
            if self._provider == "slack" and path in {"/canary", "/activate"}:
                failure = (
                    "Slack review failed safely. Check the configured distinct Signing Secret "
                    "and credential projection, then retry. If the Signing Secret is missing, "
                    "copy it from Basic Information → App Credentials into this deployment's "
                    "configured secret reference and restart the onboarding deployment. "
                    "Do not use the OAuth client secret as the Signing Secret."
                )
                if self._slack_signing_secret_location is not None:
                    failure += f" Protected target: {self._slack_signing_secret_location}."
            return self._html(
                400,
                self._page(csrf_token, failure=failure),
            )
        return self._redirect(f"/sources/{self._provider}/setup")

    def _apply(self, path: str, form: Mapping[str, list[str]]) -> None:
        if path == "/reconnect":
            if self._provider != "slack" or self._reconnect is None:
                raise ValueError("source reconnect is unavailable")
            self._reconnect()
            return
        if path == "/verify":
            self._bridge.verify_authority(
                self._provider,
                installation_generation=self._generation,
            )
            return
        if path == "/selection":
            resource_ids = frozenset(form.get("resource_id", ()))
            if not resource_ids:
                raise ValueError("at least one source resource is required")
            if self._provider == "slack":
                restricted_compartments = {
                    name.removeprefix("access."): self._compartments(values)
                    for name, values in form.items()
                    if name.startswith("access.")
                }
                self._bridge.save_slack_selection(
                    installation_generation=self._generation,
                    conversation_ids=resource_ids,
                    restricted_compartments=restricted_compartments,
                )
            else:
                page_compartments = {
                    name.removeprefix("access."): self._compartments(values)
                    for name, values in form.items()
                    if name.startswith("access.")
                }
                self._bridge.save_notion_selection(
                    installation_generation=self._generation,
                    page_ids=resource_ids,
                    page_compartments=page_compartments,
                )
            return
        if path == "/canary":
            self._bridge.run_canary(
                self._provider,
                installation_generation=self._generation,
            )
            return
        if path == "/ready":
            self._bridge.mark_ready(
                self._provider,
                installation_generation=self._generation,
            )
            return
        if path == "/activate":
            self._bridge.activate(
                self._provider,
                installation_generation=self._generation,
            )
            return
        if path == "/disconnect":
            self._bridge.disconnect(
                self._provider,
                installation_generation=self._generation,
            )
            return
        raise ValueError("source setup action is unavailable")

    def _page(self, csrf_token: str, *, failure: str | None = None) -> str:
        failure_html = f'<p class="error">{html.escape(failure)}</p>' if failure is not None else ""
        try:
            lifecycle = self._bridge.lifecycle(self._provider).snapshot
        except TrialOnboardingError:
            lifecycle = None
        if lifecycle is None:
            coverage = (
                "This member grant discovers only conversations visible to the authorizing "
                "Slack member; it is not an Enterprise Discovery API grant."
                if self._provider == "slack"
                else "Notion exposes only pages and data sources explicitly shared with the "
                "integration; workspace-owner approval does not grant the whole workspace."
            )
            callback = (
                f"{self._origin}/oauth/{self._provider}/callback"
                if self._origin is not None
                else f"/oauth/{self._provider}/callback"
            )
            if self._provider == "slack":
                local_origin = urlsplit(self._origin or "").hostname in {
                    "localhost",
                    "127.0.0.1",
                    "::1",
                }
                event_setup = (
                    "<li>This local deployment supports browser OAuth and selected-conversation "
                    "polling. Slack cannot deliver Events API requests to this computer's "
                    "loopback address. Leave event URL verification pending until a reachable "
                    "public HTTPS endpoint is configured; the generated manifest's event URL "
                    "is not a verified live webhook.</li>"
                    if local_origin
                    else (
                        f"<li>In <b>Event Subscriptions</b>, verify the generated request URL "
                        f"<code>{html.escape(self._origin or '')}/webhooks/slack</code>.</li>"
                    )
                )
                provider_setup = (
                    '<ol><li><a href="https://api.slack.com/apps?new_app=1" target="_blank" '
                    'rel="noopener noreferrer">Create the customer-owned Slack app</a> from '
                    "a manifest, or update your existing customer-owned internal app after "
                    "confirming its ownership and installation workspace.</li>"
                    '<li><a href="/sources/slack/setup/app-manifest">Download the generated '
                    "Fyralis manifest</a> and paste it into Slack. It enables rotating user tokens "
                    "and only the displayed read scopes.</li>"
                    f"<li>Confirm the redirect URL is <code>{html.escape(callback)}</code>, then "
                    "use that exact hostname and port throughout setup. "
                    "Copy the client ID, client secret, and the distinct Signing Secret from "
                    '<a href="https://api.slack.com/apps" target="_blank" '
                    'rel="noopener noreferrer">Basic Information → App Credentials</a> '
                    "into this deployment's configured "
                    "secret references and restart the onboarding deployment after updating "
                    "them. Setup can open before the Signing Secret is supplied; the bounded "
                    "canary and activation require it.</li>"
                    + (
                        "<li>Protected Signing Secret target: "
                        f"<code>{html.escape(self._slack_signing_secret_location)}</code>. "
                        "An operator must update the deployment secret store and roll out the "
                        "deployment; this page does not collect app secrets.</li>"
                        if self._slack_signing_secret_location is not None
                        else ""
                    )
                    + f"{event_setup}</ol>"
                    "<p>The manifest subscribes to <code>message.channels</code>, "
                    "<code>app_uninstalled</code> and <code>tokens_revoked</code>. "
                    "Public message edits/deletes require a verified Events API endpoint. "
                    "Private channels and direct messages use member-authorized polling; "
                    "edits/deletes to earlier private messages and file lifecycle events "
                    "are not covered by this event handler.</p>"
                    "<p>If this app already has an older grant, add <code>files:read</code> to "
                    "its user scopes and authorize again using Connect Slack above. Existing "
                    "tokens do not gain the new scope automatically. Review the discovered "
                    "conversations and explicitly assign access compartments for private "
                    "channels and direct messages before the bounded canary and approval.</p>"
                    '<p><a href="https://api.slack.com/authentication/rotation" target="_blank" '
                    'rel="noopener noreferrer">Open Slack token rotation documentation</a>.</p>'
                    '<p><a href="https://docs.slack.dev/authentication/'
                    'verifying-requests-from-slack/" '
                    'target="_blank" rel="noopener noreferrer">Open Slack request-signing '
                    "documentation</a>.</p>"
                    '<p><a href="https://docs.slack.dev/apis/events-api/using-http-request-urls" '
                    'target="_blank" rel="noopener noreferrer">Open Slack Events API request URL '
                    "instructions</a>.</p>"
                )
                instructions = "https://api.slack.com/authentication/oauth-v2"
            else:
                provider_setup = (
                    '<ol><li><a href="https://app.notion.com/profile/integrations" '
                    'target="_blank" rel="noopener noreferrer">Create the customer-owned Notion '
                    "OAuth integration</a>.</li>"
                    "<li>Choose its permanent installation scope before creation; this setting "
                    "cannot be changed later.</li>"
                    f"<li>Set the redirect URI to <code>{html.escape(callback)}</code>, then copy "
                    "the client ID and client secret into this deployment's configured secret "
                    "references.</li><li>During authorization, explicitly select every page or "
                    "data source Fyralis may discover.</li></ol>"
                )
                instructions = "https://developers.notion.com/guides/authorization/overview"
            connect = (
                f'<p><a class="button" href="/sources/{self._provider}/setup/oauth/start">'
                f"Connect {html.escape(self._provider.title())}</a></p>"
            )
            content = (
                f"<h1>Connect {html.escape(self._provider.title())}</h1>"
                "<p>Configure the customer-owned provider app, authorize it, then review the "
                "exact resources Fyralis discovered.</p>"
                f"<p>{html.escape(coverage)}</p>"
                f"{connect if self._provider == 'slack' else ''}"
                f"{provider_setup}"
                f"{connect if self._provider != 'slack' else ''}"
                f'<p><a href="{instructions}" target="_blank" rel="noopener noreferrer">'
                f"Open official {html.escape(self._provider.title())} authorization "
                "instructions</a>.</p>"
            )
        elif lifecycle.state is SourceConnectionStateV1.AUTHORIZATION_READY:
            content = self._step(
                f"{self._provider.title()} authorization saved",
                "The credential is in custody. Continue after the mounted projection is ready; "
                "provider authorization will not be repeated.",
                "/verify",
                "Verify authority and discover resources",
                csrf_token,
            )
        elif lifecycle.state is SourceConnectionStateV1.AUTHORITY_VERIFIED:
            content = self._resource_selection(csrf_token)
        elif lifecycle.state is SourceConnectionStateV1.SCOPE_SELECTED:
            if self._bridge.lifecycle_callbacks_bound:
                content = self._step(
                    f"{self._provider.title()} scope saved",
                    "The installation is disabled. Run one bounded native canary.",
                    "/canary",
                    "Run bounded canary",
                    csrf_token,
                )
            else:
                content = (
                    f"<h1>{html.escape(self._provider.title())} scope saved</h1>"
                    "<p>The installation remains disabled. Its bounded native canary must be bound "
                    "and reviewed before activation is available.</p>"
                )
        elif lifecycle.state is SourceConnectionStateV1.CANARY_PASSED:
            content = self._step(
                f"{self._provider.title()} canary passed",
                f"The disabled canary returned {lifecycle.canary_item_count} item(s).",
                "/ready",
                "Approve this result",
                csrf_token,
            )
        elif lifecycle.state is SourceConnectionStateV1.READY:
            content = self._step(
                f"{self._provider.title()} is ready",
                "Activation will enable only the reviewed installation generation.",
                "/activate",
                f"Activate {self._provider.title()}",
                csrf_token,
            )
        elif lifecycle.state in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}:
            provider_cleanup = (
                "Fyralis will call Slack apps.uninstall to remove the complete workspace "
                "installation and revoke all associated tokens."
                if self._provider == "slack"
                else "First remove the Fyralis connection from the selected pages and workspace "
                "in Notion Settings > Connections; Notion exposes no OAuth uninstall API."
            )
            instructions = (
                "https://docs.slack.dev/reference/methods/apps.uninstall/"
                if self._provider == "slack"
                else "https://www.notion.com/help/add-and-manage-connections-with-the-api"
            )
            content = (
                f"<h1>{html.escape(self._provider.title())} connected</h1>"
                "<p>Initial native acquisition may now run.</p>"
                f"<p>{html.escape(provider_cleanup)} "
                f'<a href="{html.escape(instructions, quote=True)}" target="_blank" '
                'rel="noopener noreferrer">Open official disconnect instructions</a>.</p>'
                + (
                    (
                        self._notion_disconnect_step(csrf_token)
                        if self._provider == "notion"
                        else self._step(
                            "Disconnect source",
                            "Permanently fence this generation and retire its stored OAuth token "
                            "pair. Reconnect through a separately reviewed successor generation.",
                            "/disconnect",
                            f"Disconnect {self._provider.title()}",
                            csrf_token,
                        )
                    )
                    if self._bridge.can_disconnect
                    else ""
                )
            )
        elif lifecycle.state is SourceConnectionStateV1.DISCONNECTED:
            content = (
                f"<h1>{html.escape(self._provider.title())} disconnected</h1>"
                "<p>This generation is permanently stopped. Reconnect with a new generation and "
                "repeat authorization, scope review and canary approval.</p>"
                + self._step(
                    "Retire local credentials",
                    "Replace the disconnected generation's OAuth pair with unusable values. This "
                    "is safe to repeat after a custody failure.",
                    "/disconnect",
                    "Retire local credentials again",
                    csrf_token,
                )
            )
        elif lifecycle.state is SourceConnectionStateV1.ACTION_REQUIRED:
            content = self._step(
                f"{self._provider.title()} needs attention",
                (
                    "Acquisition is fenced. Use Start reviewed reconnect below to authorize "
                    "a fresh Slack grant and repeat scope/canary approval. To remove the app "
                    "instead, retry provider cleanup."
                    if self._provider == "slack" and self._reconnect is not None
                    else "Acquisition is fenced. Retry provider cleanup before completing "
                    "disconnect."
                ),
                "/disconnect",
                "Retry provider cleanup",
                csrf_token,
            )
        else:
            content = (
                f"<h1>{html.escape(self._provider.title())} needs attention</h1>"
                "<p>Review this source from the Sources hub.</p>"
            )
        if self._provider == "slack" and self._reconnect is not None and lifecycle is not None:
            content += self._step(
                "Reconnect Slack",
                "Stop this generation without uninstalling the Slack app. Authorize a fresh "
                "grant for the same workspace, explicitly select resources and approve a new "
                "bounded canary. Previous selection and receipts remain preserved; no successor "
                "is enabled automatically.",
                "/reconnect",
                "Start reviewed reconnect",
                csrf_token,
            )
        return self._document(f"{failure_html}{content}")

    def _resource_selection(self, csrf_token: str) -> str:
        snapshot = self._bridge.snapshot
        options: tuple[tuple[str, str, str], ...]
        if self._provider == "slack":
            if snapshot.slack is None:
                raise TrialOnboardingError("Slack discovery evidence is unavailable")
            authority = snapshot.slack.workspace_name or snapshot.slack.workspace_id
            options = tuple(
                (item.conversation_id, item.display_name, item.kind)
                for item in snapshot.slack.conversations
            )
        else:
            if snapshot.notion is None:
                raise TrialOnboardingError("Notion discovery evidence is unavailable")
            authority = snapshot.notion.workspace_name or snapshot.notion.workspace_identity
            options = tuple(
                (item.page_id, item.display_name, "page") for item in snapshot.notion.pages
            )
        resources = ""
        for resource_id, display_name, kind in options:
            resources += (
                '<label class="resource"><input type="checkbox" name="resource_id" '
                f'value="{html.escape(resource_id, quote=True)}"> '
                f"<b>{html.escape(display_name)}</b> · {html.escape(kind)}</label>"
            )
            if self._provider == "slack" and kind != "public_channel":
                resources += (
                    "<label>Access compartments (comma-separated employee/team IDs) "
                    f'<input name="access.{html.escape(resource_id, quote=True)}" '
                    'placeholder="team:engineering,employee:U123"></label>'
                )
            elif self._provider == "notion":
                resources += (
                    "<label>Access classification (<code>company-wide</code> or comma-separated "
                    "employee/team IDs) "
                    f'<input name="access.{html.escape(resource_id, quote=True)}" '
                    'placeholder="company-wide"></label>'
                )
        access_copy = (
            "<p>Public channels are company-wide. Every selected private channel or direct "
            "message requires explicit employee/team compartments; Fyralis will preserve them "
            "on every normalized record.</p>"
            if self._provider == "slack"
            else (
                "<p>Notion sharing grants the integration access, not every employee. Classify "
                "each selected page as company-wide or with exact employee/team compartments; "
                "Fyralis will preserve that label on every normalized section.</p>"
            )
        )
        return (
            f"<h1>Choose {html.escape(self._provider.title())} resources</h1>"
            f"<p>Verified authority: <b>{html.escape(authority)}</b></p>"
            f"{access_copy}"
            f'<form method="post" action="/sources/{self._provider}/setup/selection">'
            f'<input type="hidden" name="csrf_token" value="{html.escape(csrf_token, quote=True)}">'
            f'<input type="hidden" name="generation" value="{self._generation}">'
            f"{resources}<button>Save disabled scope</button></form>"
        )

    @staticmethod
    def _compartments(values: list[str]) -> frozenset[str]:
        if len(values) != 1:
            raise ValueError("Slack access compartments must be supplied once")
        if values[0].strip() == "company-wide":
            return frozenset()
        result = frozenset(item.strip() for item in values[0].split(",") if item.strip())
        if (
            not result
            or len(result) > 100
            or any(_COMPARTMENT.fullmatch(item) is None for item in result)
        ):
            raise ValueError("Slack access compartment is malformed")
        return result

    def _step(self, title: str, copy: str, path: str, action: str, csrf_token: str) -> str:
        return (
            f"<h1>{html.escape(title)}</h1><p>{html.escape(copy)}</p>"
            f'<form method="post" action="/sources/{self._provider}/setup{path}">'
            f'<input type="hidden" name="csrf_token" '
            f'value="{html.escape(csrf_token, quote=True)}">'
            f'<input type="hidden" name="generation" value="{self._generation}">'
            f"<button>{html.escape(action)}</button></form>"
        )

    def _notion_disconnect_step(self, csrf_token: str) -> str:
        return (
            "<h1>Disconnect source</h1>"
            "<p>Permanently fence this generation and retire its stored OAuth token pair. "
            "Reconnect through a separately reviewed successor generation.</p>"
            f'<form method="post" action="/sources/{self._provider}/setup/disconnect">'
            f'<input type="hidden" name="csrf_token" '
            f'value="{html.escape(csrf_token, quote=True)}">'
            f'<input type="hidden" name="generation" value="{self._generation}">'
            '<label><input type="checkbox" name="provider_cleanup_confirmed" value="yes" '
            "required> I removed the Fyralis connection in Notion Settings &gt; "
            "Connections.</label>"
            "<button>Disconnect Notion</button></form>"
        )

    @staticmethod
    def _form(body: bytes) -> dict[str, list[str]]:
        if len(body) > _MAX_FORM_BYTES:
            raise ValueError("source selection exceeded byte bound")
        return parse_qs(
            body.decode("utf-8"),
            keep_blank_values=False,
            strict_parsing=True,
            max_num_fields=20_002,
        )

    @staticmethod
    def _one(values: Mapping[str, list[str]], name: str) -> str:
        found = values.get(name, [])
        if len(found) != 1 or not found[0].strip() or len(found[0]) > 4096:
            raise ValueError(f"source setup requires exactly one {name}")
        return found[0]

    @classmethod
    def _optional_one(cls, values: Mapping[str, list[str]], name: str) -> str | None:
        if name not in values:
            return None
        return cls._one(values, name)

    def _document(self, content: str) -> str:
        provider = html.escape(self._provider.title())
        return (
            '<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>Fyralis · {provider} setup</title><style>"
            "body{font:16px system-ui;max-width:760px;margin:40px auto;padding:0 20px}"
            "form{margin:16px 0}.resource,label{display:block;padding:8px 0}"
            "button,.button{padding:8px 12px}.error{background:#fee;padding:10px}"
            "</style></head><body>"
            f'<p><a href="/sources/{self._provider}">Back to {provider}</a></p>'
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
            "Content-Security-Policy": (
                "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; "
                "frame-ancestors 'none'"
            ),
            "Content-Type": content_type,
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
        }


__all__ = ["SlackNotionSourceOnboardingHttpApp"]
