"""Jira Cloud OAuth setup mounted behind the shared Sources hub."""

from __future__ import annotations

import html
import secrets
from collections.abc import Callable, Mapping
from urllib.parse import parse_qs, urlsplit

from pydantic import SecretStr

from fyralis.app.jira_publisher_app import JiraPublisherAppStoreV1
from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_oauth_credential_manager import SourceOAuthCredentialRefreshTransientError
from fyralis.app.source_onboarding import TrialOnboardingError
from fyralis.app.source_onboarding_admin_http import SourceOnboardingAdminHttpResponse
from fyralis.app.source_onboarding_credential_custody import (
    SourceCredentialCustodyError,
    SourceCredentialProjectionPendingError,
)
from fyralis.app.source_onboarding_jira import (
    JiraAdministratorRequiredError,
    JiraCredentialHandoffBusyError,
    JiraSourceOnboardingBridgeV1,
)
from fyralis.app.source_onboarding_jira_oauth import JIRA_OAUTH_SCOPES, JiraOAuthError
from fyralis.app.source_onboarding_jira_refresh import JiraOAuthRefreshError

_FORM_CONTENT_TYPE = "application/x-www-form-urlencoded"
_MAX_FORM_BYTES = 65_536


class JiraSourceOnboardingHttpApp:
    """Secret-safe Jira forms sharing the hub's authenticated operator session."""

    def __init__(
        self,
        bridge: JiraSourceOnboardingBridgeV1,
        *,
        installation_generation: int,
        origin: str | None = None,
        reconnect: Callable[[], None] | None = None,
        review_current_grant: Callable[[], None] | None = None,
        publisher_app: JiraPublisherAppStoreV1 | None = None,
        byoc_authorization: bool = False,
    ) -> None:
        if type(installation_generation) is not int or installation_generation < 1:
            raise ValueError("Jira onboarding installation generation is invalid")
        self._bridge = bridge
        self._generation = installation_generation
        self._origin = origin.rstrip("/") if origin is not None else None
        self._reconnect = reconnect
        self._review_current_grant = review_current_grant
        self._publisher_app = publisher_app
        self._byoc_authorization = byoc_authorization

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
        if method == "GET" and parsed.path == "/oauth/start" and not parsed.query:
            try:
                return self._redirect(
                    self._bridge.begin_oauth(installation_generation=self._generation)
                )
            except SourceOAuthCredentialRefreshTransientError:
                return self._html(
                    503,
                    self._page(
                        csrf_token,
                        failure=(
                            "Jira authorization service is temporarily unavailable. "
                            "Retry shortly; do not enter publisher credentials."
                        ),
                    ),
                )
            except (JiraOAuthError, TrialOnboardingError, SourceCredentialCustodyError, ValueError):
                return self._html(
                    400,
                    self._page(
                        csrf_token,
                        failure=(
                            (
                                "Jira authorization did not start. Ask the deployment operator "
                                "to verify authorization-service enrollment, then retry."
                            )
                            if self._byoc_authorization
                            else (
                                "Jira authorization did not start. Configure or reuse the "
                                "Fyralis publisher app, wait for Secret projection and retry."
                            )
                        ),
                    ),
                )
        if method == "GET" and parsed.path == "/" and not parsed.query:
            return self._html(200, self._page(csrf_token))
        if (
            method == "POST"
            and parsed.path
            in {
                "/site",
                "/selection",
                "/canary",
                "/ready",
                "/activate",
                "/reconnect",
                "/review-grant",
                "/publisher/save",
                "/publisher/reuse",
            }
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
                "/site": common | {"cloud_id"},
                "/selection": common | {"resource_id"},
                "/canary": common,
                "/ready": common,
                "/activate": common,
                "/reconnect": common,
                "/review-grant": common,
                "/publisher/save": common | {"client_id", "client_secret"},
                "/publisher/reuse": common,
            }[path]
            if set(form) != expected:
                raise ValueError("Jira source form fields are invalid")
            if not secrets.compare_digest(self._one(form, "csrf_token"), csrf_token):
                return self._text(403, "csrf token required\n")
            generation = int(self._one(form, "generation"))
            if generation != self._generation:
                raise ValueError("Jira source generation is stale")
            self._apply(path, form)
        except SourceOAuthCredentialRefreshTransientError:
            return self._html(
                503,
                self._page(
                    csrf_token,
                    failure=(
                        "Jira authorization service is temporarily unavailable. "
                        "Retry shortly; this action has not activated ingestion."
                    ),
                ),
            )
        except JiraOAuthRefreshError:
            return self._html(
                400,
                self._page(
                    csrf_token,
                    failure=(
                        "Jira credential refresh could not complete. Wait for any current refresh "
                        "and retry, or reauthorize with Atlassian if the grant needs renewal. "
                        "Review has not enabled a successor."
                    ),
                ),
            )
        except JiraCredentialHandoffBusyError:
            return self._html(
                400,
                self._page(
                    csrf_token,
                    failure=(
                        "Jira credential handoff is pending. Wait for the current credential "
                        "refresh or Secret projection, then retry reconnect "
                        "or current grant review."
                    ),
                ),
            )
        except JiraAdministratorRequiredError:
            return self._html(
                400,
                self._page(
                    csrf_token,
                    failure=(
                        "Reconnect Jira with an account that has the Administer Jira permission. "
                        "This installation remains disabled."
                    ),
                ),
            )
        except SourceCredentialProjectionPendingError:
            return self._html(
                400,
                self._page(
                    csrf_token,
                    failure=(
                        "The credential mount has not updated yet. Wait for the Secret projection, "
                        "then retry this step. This installation remains disabled."
                    ),
                ),
            )
        except (
            SourceCredentialCustodyError,
            JiraOAuthError,
            TrialOnboardingError,
            UnicodeDecodeError,
            ValueError,
        ):
            return self._html(
                400,
                self._page(
                    csrf_token,
                    failure=(
                        "Current Jira grant review failed safely. Restore the previous account "
                        "and project access or reauthorize with Atlassian, then retry review. "
                        "Review has not enabled a successor."
                        if path in {"/reconnect", "/review-grant"}
                        else (
                            "Jira work sample validation failed. Keep this source disabled, "
                            "review provider access and the preserved canary diagnostics, "
                            "then retry Run bounded canary. This action did not activate ingestion."
                            if path == "/canary"
                            else (
                                "Publisher app setup did not complete. Correct the Client ID and "
                                "secret, save, wait for protected projection and retry "
                                "authorization. "
                                "App changes after authorization require reviewed reconnect."
                                if path.startswith("/publisher/")
                                else "Jira setup failed safely."
                            )
                        )
                    ),
                ),
            )
        return self._redirect("/sources/jira/setup")

    def _apply(self, path: str, form: Mapping[str, list[str]]) -> None:
        if path.startswith("/publisher/"):
            if self._publisher_app is None:
                raise ValueError("Publisher app configuration is unavailable.")
            if path == "/publisher/reuse":
                self._publisher_app.reuse()
            else:
                self._publisher_app.save(
                    client_id=self._one(form, "client_id"),
                    client_secret=SecretStr(self._one(form, "client_secret")),
                )
            return
        if path in {"/reconnect", "/review-grant"}:
            callback = self._reconnect if path == "/reconnect" else self._review_current_grant
            if callback is None:
                raise TrialOnboardingError("Jira current grant review is unavailable")
            callback()
            return
        if path == "/site":
            self._bridge.select_site(
                installation_generation=self._generation,
                cloud_id=self._one(form, "cloud_id"),
            )
            return
        if path == "/selection":
            project_ids = tuple(sorted(set(form.get("resource_id", ()))))
            if not project_ids:
                raise ValueError("at least one Jira project is required")
            self._bridge.select_projects(
                installation_generation=self._generation,
                project_ids=project_ids,
            )
            return
        if path == "/canary":
            # A double-click or browser resubmission must not relabel a durable pass as
            # validation failure or repeat its provider reads. Form/CSRF/generation checks
            # have already run; only the unchanged passed step is safe to redisplay.
            if self._bridge.lifecycle.snapshot.state is SourceConnectionStateV1.CANARY_PASSED:
                return
            self._bridge.run_canary(installation_generation=self._generation)
            return
        if path == "/ready":
            self._bridge.mark_ready(installation_generation=self._generation)
            return
        if path == "/activate":
            self._bridge.activate(installation_generation=self._generation)
            return
        raise ValueError("Jira source action is unavailable")

    def _page(self, csrf_token: str, *, failure: str | None = None) -> str:
        snapshot = self._bridge.lifecycle.snapshot
        failure_html = f'<p class="error">{html.escape(failure)}</p>' if failure is not None else ""
        if snapshot.state in {
            SourceConnectionStateV1.SETUP,
        }:
            content = self._connect(csrf_token)
            if self._review_current_grant is not None:
                content += self._step(
                    "Review current Jira grant",
                    "Reuse the previously approved account and projects.",
                    "/review-grant",
                    "Review current grant",
                    csrf_token,
                )
        elif snapshot.state is SourceConnectionStateV1.AUTHORIZATION_READY:
            content = self._site_selection(csrf_token)
            if self._review_current_grant is not None:
                content += self._step(
                    "Retry current grant review",
                    "This installation remains disabled.",
                    "/review-grant",
                    "Retry review",
                    csrf_token,
                )
        elif snapshot.state is SourceConnectionStateV1.AUTHORITY_VERIFIED:
            content = self._selection(csrf_token)
        elif snapshot.state is SourceConnectionStateV1.SCOPE_SELECTED:
            content = self._step(
                "Jira project scope saved",
                "The installation is disabled. Run one bounded native issue read.",
                "/canary",
                "Run bounded canary",
                csrf_token,
            )
        elif snapshot.state is SourceConnectionStateV1.CANARY_PASSED:
            content = self._step(
                "Jira canary passed",
                f"The disabled canary returned {snapshot.canary_item_count} issue(s).",
                "/ready",
                "Approve this result",
                csrf_token,
            )
        elif snapshot.state is SourceConnectionStateV1.READY:
            content = self._step(
                "Jira is ready",
                "Activation enables only this reviewed account, project scope and generation.",
                "/activate",
                "Activate Jira",
                csrf_token,
            )
        elif snapshot.state in {
            SourceConnectionStateV1.ACTIVE,
            SourceConnectionStateV1.HEALTHY,
            SourceConnectionStateV1.ACTION_REQUIRED,
        }:
            needs_review = snapshot.state is SourceConnectionStateV1.ACTION_REQUIRED
            content = (
                "<h1>Jira ingestion needs review</h1>"
                "<p>Acquisition has stopped for this generation.</p>"
                if needs_review
                else "<h1>Jira connected</h1><p>Initial native acquisition may now run.</p>"
            )
            guidance = (
                " If capture reached its configured ceiling, select fewer projects or ask the "
                "deployment operator to narrow the backfill window. Existing limits stay in place."
                if needs_review
                else ""
            )
            if self._reconnect is not None:
                content += self._step(
                    "Reconnect and review Jira",
                    "Fence this generation and review the current grant in a disabled successor. "
                    "A fresh canary and approval are required before ingestion restarts."
                    + guidance,
                    "/reconnect",
                    "Reconnect and review current grant",
                    csrf_token,
                )
        else:
            content = "<h1>Jira needs attention</h1><p>Review it from the Sources hub.</p>"
        return self._document(f"{failure_html}{content}")

    def _connect(self, csrf_token: str) -> str:
        ready = True
        if self._publisher_app is not None:
            try:
                self._publisher_app.load()
            except SourceCredentialCustodyError:
                ready = False
        content = (
            "<h1>Connect Jira</h1>"
            "<p>Authorize the Fyralis app. No Jira URL, email or API token is required.</p>"
            "<p>Use an account with the Administer Jira global permission.</p>"
            "<p>The grant reads only Jira sites, projects and issues visible to the authorizing "
            "Atlassian user; Jira administrator status does not bypass issue security.</p>"
            + (
                '<p><a class="button" href="/sources/jira/setup/oauth/start">'
                "Continue with Atlassian</a></p>"
                if ready
                else (
                    "<p>The Fyralis publisher app must be configured and projected "
                    "before authorization.</p>"
                )
            )
            + '<p><a href="https://developer.atlassian.com/cloud/jira/platform/oauth-2-3lo-apps/" '
            'target="_blank" rel="noopener noreferrer">How Atlassian 3LO access works</a>.</p>'
        )
        if self._byoc_authorization:
            return content + (
                "<p>Authorization is handled by Fyralis. Jira content is acquired "
                "directly into your cloud. Fyralis retains the refresh grant and provides "
                "short-lived access credentials; no publisher secret is stored here.</p>"
            )
        callback = (self._origin or "") + "/oauth/jira/callback"
        content += (
            "<details><summary>Fyralis app publisher configuration</summary>"
            "<p>Company administrators do not create a separate 3LO app or provide its secret. "
            "They authorize the published Fyralis integration above.</p>"
            "<p>Only the Fyralis app publisher configures the distributable integration in "
            '<a href="https://developer.atlassian.com/console/myapps/" target="_blank" '
            'rel="noopener noreferrer">Atlassian developer console</a>. '
            "Enable Jira API permissions "
            "<code>read:jira-work</code> and <code>read:jira-user</code>; request "
            "<code>offline_access</code> for rotating refresh tokens. Configure OAuth 2.0 (3LO), "
            "distribution/sharing and the exact callback:</p>"
            f"<pre>{html.escape(callback)}</pre>"
            f"<pre>{html.escape(' '.join(JIRA_OAUTH_SCOPES))}</pre>"
            "<p>Production publisher registration/distribution and the direct deployment callback "
            "model still require policy qualification. A local test app is "
            "not production approval.</p>"
        )
        if self._publisher_app is not None:
            content += (
                '<form method="post" action="/sources/jira/setup/publisher/save">'
                f"{self._hidden(csrf_token)}"
                '<label>Fyralis publisher Client ID<input name="client_id" required></label>'
                '<label>Publisher Client secret<input name="client_secret" type="password" '
                'autocomplete="new-password" required></label>'
                "<button>Save publisher app</button></form>"
                '<form method="post" action="/sources/jira/setup/publisher/reuse">'
                f"{self._hidden(csrf_token)}<button>Reuse mounted publisher app</button></form>"
                "<p>After saving, wait for protected credential projection and "
                "retry authorization. "
                "App changes after authorization require reviewed reconnect.</p>"
            )
        return content + "</details>"

    def _site_selection(self, csrf_token: str) -> str:
        if not self._bridge.sites:
            return (
                "<h1>Reconnect Jira</h1>"
                "<p>The authorization can be restarted safely.</p>"
                '<p><a class="button" href="/sources/jira/setup/oauth/start">'
                "Continue with Atlassian</a></p>"
            )
        options = "".join(
            '<label class="resource"><input type="radio" name="cloud_id" '
            f'value="{html.escape(site.cloud_id, quote=True)}" required>'
            f"{html.escape(site.name)} — {html.escape(site.site_url)}</label>"
            for site in self._bridge.sites
        )
        return (
            "<h1>Select Jira site</h1>"
            "<p>Choose the Jira Cloud site Fyralis may read.</p>"
            '<form method="post" action="/sources/jira/setup/site">'
            f"{self._hidden(csrf_token)}{options}"
            '<button type="submit">Discover projects</button></form>'
        )

    def _callback(self, query: str) -> SourceOnboardingAdminHttpResponse:
        try:
            values = parse_qs(query, keep_blank_values=False, strict_parsing=True, max_num_fields=4)
            state = self._one(values, "state")
            error = self._optional_one(values, "error")
            allowed = {"state", "error"} if error is not None else {"state", "code"}
            if set(values) != allowed:
                raise ValueError("Jira OAuth callback fields are invalid")
            if error is not None:
                self._bridge.deny_oauth(installation_generation=self._generation, state=state)
            self._bridge.complete_oauth(
                installation_generation=self._generation,
                state=state,
                code=self._one(values, "code"),
            )
        except SourceCredentialProjectionPendingError:
            return self._text(
                409,
                "credential projection pending; restart authorization after propagation\n",
            )
        except SourceOAuthCredentialRefreshTransientError:
            return self._text(
                503,
                "Jira authorization service is unavailable. "
                "Start fresh authorization from setup when it recovers.\n",
            )
        except (
            SourceCredentialCustodyError,
            JiraOAuthError,
            TrialOnboardingError,
            UnicodeDecodeError,
            ValueError,
        ):
            return self._text(
                400,
                "Jira authorization could not complete. "
                "Start fresh authorization from setup; no ingestion was activated.\n",
            )
        return self._redirect("/sources/jira/setup")

    def _selection(self, csrf_token: str) -> str:
        inventory = self._bridge.inventory
        if inventory is None:
            raise TrialOnboardingError("Jira discovery evidence is unavailable")
        options = "".join(
            '<label class="resource"><input type="checkbox" name="resource_id" '
            f'value="{html.escape(item.project_id, quote=True)}">'
            f"{html.escape(item.project_key)} — {html.escape(item.display_name)}</label>"
            for item in inventory.projects
        )
        return (
            "<h1>Select Jira projects</h1>"
            f"<p>Verified account: {html.escape(inventory.account_display_name)}</p>"
            '<form method="post" action="/sources/jira/setup/selection">'
            f"{self._hidden(csrf_token)}{options}"
            '<button type="submit">Save project scope</button></form>'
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
            f'<form method="post" action="/sources/jira/setup{action}">'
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
            raise ValueError("Jira source form exceeded byte bound")
        return parse_qs(
            body.decode("utf-8"),
            keep_blank_values=False,
            strict_parsing=True,
            max_num_fields=16,
        )

    @staticmethod
    def _one(form: Mapping[str, list[str]], name: str) -> str:
        values = form.get(name)
        if values is None or len(values) != 1 or not values[0]:
            raise ValueError(f"Jira source field {name} is invalid")
        return values[0]

    @staticmethod
    def _optional_one(form: Mapping[str, list[str]], name: str) -> str | None:
        values = form.get(name)
        if values is None:
            return None
        if len(values) != 1 or not values[0]:
            raise ValueError(f"Jira source field {name} is invalid")
        return values[0]

    @staticmethod
    def _document(content: str) -> str:
        return (
            '<!doctype html><html><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            "<title>Fyralis — Jira setup</title></head><body>"
            '<p><a href="/sources/jira">Back to Jira</a></p>'
            f"{content}</body></html>"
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


__all__ = ["JiraSourceOnboardingHttpApp"]
