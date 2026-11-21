"""Slack and Notion OAuth setup mounted behind the shared Sources hub."""

from __future__ import annotations

import html
import json
import re
import secrets
import uuid
from collections.abc import Callable, Mapping
from contextvars import ContextVar
from urllib.parse import parse_qs, urlencode, urlsplit

from pydantic import SecretStr

from fyralis.app.notion_app_credentials import NotionAppConfigurationError
from fyralis.app.notion_coverage_state import NotionCoverageSummaryV1
from fyralis.app.notion_webhook_setup import NotionWebhookSetupV1
from fyralis.app.slack_app_credentials import SlackAppConfigurationError, SlackAppCreationReceiptV1
from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_onboarding import NotionSelectionValidationError, TrialOnboardingError
from fyralis.app.source_onboarding_admin_http import SourceOnboardingAdminHttpResponse
from fyralis.app.source_onboarding_credential_custody import (
    SourceCredentialCustodyError,
    SourceCredentialProjectionPendingError,
)
from fyralis.app.source_onboarding_notion_canary import (
    NotionCanaryCoverageError,
    NotionCanaryReviewV2,
)
from fyralis.app.source_onboarding_slack_notion import SlackNotionSourceOnboardingBridgeV1
from fyralis.app.trial_onboarding_oauth import (
    NotionOAuthAuthorizationError,
    SlackOAuthAuthorizationError,
    TrialOAuthError,
    TrialOAuthProvider,
    slack_trial_manifest_v1,
)
from fyralis.connectors.notion import NotionAcquisitionError
from fyralis.connectors.notion.discovery import NotionDiscoveryIncompleteError
from fyralis.connectors.notion.types import NotionDiscoveredDataSourceV1
from fyralis.connectors.runtime import TrialCustodyError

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
        app_preflight: Callable[[], str | None] | None = None,
        notion_app_configure: Callable[..., None] | None = None,
        slack_app_configure: Callable[..., None] | None = None,
        slack_app_reuse: Callable[[], None] | None = None,
        slack_app_create: Callable[[SecretStr], None] | None = None,
        slack_app_creation_status: Callable[[], SlackAppCreationReceiptV1 | None] | None = None,
        slack_app_review_creation: Callable[[], None] | None = None,
        notion_app_reuse: Callable[[], None] | None = None,
        notion_canary_review: Callable[[], NotionCanaryReviewV2 | None] | None = None,
        notion_current_coverage: Callable[
            [], tuple[NotionCoverageSummaryV1 | None, Mapping[str, str]]
        ]
        | None = None,
        notion_webhook_setup: NotionWebhookSetupV1 | None = None,
        notion_webhook_operator: ContextVar[bool] | None = None,
        notion_webhook_public: bool = False,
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
        self._app_preflight = app_preflight
        self._slack_app_configure = slack_app_configure
        self._slack_app_reuse = slack_app_reuse
        self._slack_app_create = slack_app_create
        self._slack_app_creation_status = slack_app_creation_status
        self._slack_app_review_creation = slack_app_review_creation
        self._notion_app_configure = notion_app_configure
        self._notion_app_reuse = notion_app_reuse
        self._notion_canary_review = notion_canary_review
        self._notion_current_coverage = notion_current_coverage
        self._notion_webhook_setup = notion_webhook_setup
        self._notion_webhook_operator = notion_webhook_operator
        self._notion_webhook_public = notion_webhook_public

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
        if parsed.path in {"/app/configure", "/app/reuse", "/app/create", "/app/review-creation"}:
            if method != "POST" or parsed.query:
                return self._text(405, "app setup requires POST without query\n")
            return self._app_setup(parsed.path, headers, body, csrf_token=csrf_token)
        if parsed.path == "/webhook" or parsed.path.startswith("/webhook/"):
            if parsed.query:
                return self._text(400, "webhook setup query rejected\n")
            return self._webhook_handle(method, parsed.path, headers, body, csrf_token=csrf_token)
        if method == "GET" and parsed.path == "/oauth/callback":
            return self._callback(parsed.query)
        if method == "GET" and parsed.path == "/oauth/start":
            if self._app_preflight is not None:
                problem = self._app_preflight()
                if problem is not None:
                    return self._html(400, self._page(csrf_token, failure=problem))
            try:
                location = self._bridge.begin_oauth(
                    self._provider,
                    installation_generation=self._generation,
                )
            except (
                NotionAppConfigurationError,
                SlackAppConfigurationError,
                SourceCredentialProjectionPendingError,
            ) as error:
                return self._html(409, self._page(csrf_token, failure=str(error)))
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
                "/refresh-discovery",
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

    def _app_setup(
        self, path: str, headers: Mapping[str, str], body: bytes, *, csrf_token: str
    ) -> SourceOnboardingAdminHttpResponse:
        configure = (
            self._slack_app_configure if self._provider == "slack" else self._notion_app_configure
        )
        reuse = self._slack_app_reuse if self._provider == "slack" else self._notion_app_reuse
        if configure is None:
            return self._text(404, "guided app setup unavailable\n")
        if not csrf_token or self._origin is None or headers.get("origin") != self._origin:
            return self._text(403, "authenticated same-origin operator required\n")
        if headers.get("content-type", "").partition(";")[0].strip().lower() != _FORM_CONTENT_TYPE:
            return self._text(415, "form content type required\n")
        try:
            form = self._form(body)
            expected = {"csrf_token", "generation"}
            if path == "/app/configure":
                expected |= {"client_id", "client_secret"}
                if self._provider == "slack":
                    expected.add("signing_secret")
            if path == "/app/create":
                expected |= {"configuration_token", "configuration_authorized"}
            if path == "/app/review-creation":
                expected |= {"confirmed_absent"}
            if set(form) != expected:
                raise ValueError
            if not secrets.compare_digest(self._one(form, "csrf_token"), csrf_token):
                return self._text(403, "csrf token required\n")
            if int(self._one(form, "generation")) != self._generation:
                raise ValueError
            if path == "/app/create":
                if self._provider != "slack" or self._slack_app_create is None:
                    raise ValueError
                if self._one(form, "configuration_authorized") != "yes":
                    raise ValueError
                self._slack_app_create(SecretStr(self._one(form, "configuration_token")))
            elif path == "/app/review-creation":
                if self._provider != "slack" or self._slack_app_review_creation is None:
                    raise ValueError
                if self._one(form, "confirmed_absent") != "yes":
                    raise ValueError
                self._slack_app_review_creation()
            elif path == "/app/reuse":
                if reuse is None:
                    raise ValueError
                reuse()
            else:
                values = {
                    "client_id": self._one(form, "client_id"),
                    "client_secret": SecretStr(self._one(form, "client_secret")),
                }
                if self._provider == "slack":
                    values["signing_secret"] = SecretStr(self._one(form, "signing_secret"))
                configure(**values)
        except (
            NotionAppConfigurationError,
            SlackAppConfigurationError,
            SourceCredentialProjectionPendingError,
        ) as error:
            return self._html(409, self._page(csrf_token, failure=str(error)))
        except (SourceCredentialCustodyError, OSError):
            return self._html(
                409,
                self._page(
                    csrf_token,
                    failure=(
                        f"The dedicated {self._provider.title()} app Secret could not be updated. "
                        "Ask the deployment "
                        "administrator to provision its configured target and exact onboarding "
                        "PATCH "
                        "permission, then save the app again. No authorization was started."
                    ),
                ),
            )
        except (ValueError, UnicodeDecodeError):
            return self._html(
                400,
                self._page(
                    csrf_token,
                    failure=(
                        "App creation was not accepted. Enter a current configuration access token "
                        "and confirm authorization; submitted secrets are never displayed."
                        if path == "/app/create"
                        else "App setup was not accepted. Reopen current setup and enter the "
                        "provider-issued Client ID and Client secret; submitted secrets "
                        "are never displayed."
                    ),
                ),
            )
        return self._redirect(f"/sources/{self._provider}/setup")

    def _webhook_handle(
        self,
        method: str,
        path: str,
        headers: Mapping[str, str],
        body: bytes,
        *,
        csrf_token: str,
    ) -> SourceOnboardingAdminHttpResponse:
        # The Sources hub supplies this token only after authenticating the operator.
        # Callback aliases have an empty token and can never enter these operator methods.
        if self._provider != "notion":
            return self._text(404, "webhook operator setup unavailable\n")
        if not csrf_token:
            return self._text(403, "authenticated operator required\n")
        if method == "GET" and path != "/webhook":
            return self._text(405, "webhook action requires POST\n")
        if method not in {"GET", "POST"}:
            return self._text(405, "webhook method unavailable\n")
        action = path.removeprefix("/webhook/")
        if method == "POST":
            if action not in {"begin", "reveal", "confirm", "review"}:
                return self._text(404, "webhook action unavailable\n")
            if self._origin is None or headers.get("origin") != self._origin:
                return self._text(403, "request origin rejected\n")
            if (
                headers.get("content-type", "").partition(";")[0].strip().lower()
                != _FORM_CONTENT_TYPE
            ):
                return self._text(415, "form content type required\n")
            try:
                form = self._form(body)
                expected = {"csrf_token", "generation"}
                if action != "begin":
                    expected.add("candidate_digest")
                if action == "confirm":
                    expected.add("provider_verified")
                if action == "review":
                    expected.add("reviewed_pins")
                if set(form) != expected:
                    raise ValueError("webhook fields rejected")
                if not secrets.compare_digest(self._one(form, "csrf_token"), csrf_token):
                    return self._text(403, "csrf token required\n")
                if self._one(form, "generation") != str(self._generation):
                    raise ValueError("webhook generation rejected")
                if (
                    action != "begin"
                    and re.fullmatch(r"[a-f0-9]{64}", self._one(form, "candidate_digest")) is None
                ):
                    raise ValueError("webhook candidate rejected")
                if action == "confirm" and self._one(form, "provider_verified") != "yes":
                    raise ValueError("explicit provider verification required")
                if action == "review" and self._one(form, "reviewed_pins") != "yes":
                    raise ValueError("explicit pin review required")
            except (UnicodeError, ValueError):
                return self._html(
                    400,
                    self._document(
                        "<p>Webhook request rejected. Reload setup and repeat the current step.</p>"
                    ),
                )
        else:
            form = {}
        access = self._notion_webhook_operator
        if access is None or self._notion_webhook_setup is None:
            return self._html(
                200 if method == "GET" else 400, self._document(self._webhook_unavailable())
            )
        request_scope = access.set(True)
        try:
            self._bridge.validate_current_generation(
                "notion", installation_generation=self._generation
            )
            setup = self._notion_webhook_setup
            if method == "GET":
                return self._html(200, self._document(self._webhook_page(csrf_token)))
            if action == "begin":
                url = setup.begin().get_secret_value()
                return self._html(
                    200,
                    self._document(
                        "<h1>Copy this webhook URL</h1>"
                        "<p>In the Notion connection's Webhooks tab, create a subscription "
                        "using this URL. Copy it now; its plaintext value is not persisted. "
                        "Do not share it outside the connection setup. Keep this callback URL "
                        "for signed deliveries after verification.</p>"
                        "<p>Fresh setup fences the previous URL. Edit a subscription URL only "
                        "before verification; after verification, delete and recreate the "
                        "subscription. Remove the old subscription explicitly in Notion.</p>"
                        f"<p><code>{html.escape(url)}</code></p>"
                        + self._webhook_provider_links()
                        + '<p><a href="/sources/notion/setup/webhook">Check delivery</a></p>'
                    ),
                )
            candidate = self._one(form, "candidate_digest")
            if action == "reveal":
                token = setup.reveal_candidate_token(expected_candidate_digest=candidate)
                return self._html(
                    200,
                    self._document(
                        "<h1>Notion verification token</h1>"
                        "<p>Paste this credential into the connection's Verify dialog and click "
                        "Verify subscription. It also protects later event signatures. "
                        "It is shown only after this explicit authenticated request.</p>"
                        f"<p><code>{html.escape(token.get_secret_value())}</code></p>"
                        + self._webhook_provider_links()
                        + '<p><a href="/sources/notion/setup/webhook">Confirm verification</a></p>'
                    ),
                )
            if action == "confirm":
                setup.confirm_provider_verified(expected_candidate_digest=candidate)
            else:
                setup.review_probe(expected_candidate_digest=candidate)
            return self._redirect("/sources/notion/setup/webhook")
        except (ValueError, TrialOnboardingError, SourceCredentialCustodyError):
            return self._html(
                409 if action in {"reveal", "confirm", "review"} else 400,
                self._document(
                    "<h1>Webhook setup needs correction</h1>"
                    "<p>The current candidate, native source approval or protected mounted token "
                    "is not ready. Projection may still be pending: wait briefly and retry the "
                    "same step. If setup expired or source scope changed, start fresh setup; "
                    "provider authorization and polling activation do not need to repeat.</p>"
                    '<p><a href="/sources/notion/setup/webhook">Reload webhook setup</a></p>'
                ),
            )
        finally:
            access.reset(request_scope)

    @staticmethod
    def _webhook_provider_links() -> str:
        return (
            '<p><a href="https://app.notion.com/developers/connections" target="_blank" '
            'rel="noopener noreferrer">Open Notion connection settings → Webhooks</a>. '
            '<a href="https://developers.notion.com/reference/webhooks'
            '#step-2-verifying-the-subscription" '
            'target="_blank" rel="noopener noreferrer">Official verification instructions</a>.</p>'
        )

    def _webhook_unavailable(self) -> str:
        return (
            "<h1>Notion webhook setup deferred</h1>"
            "<p>Provider delivery requires a configured public HTTPS endpoint. This local-only "
            "origin cannot receive Notion callbacks. Polling and the current ingestion "
            "activation remain functional. No public endpoint is created here.</p>"
            "<p>The deployment administrator must configure the optional dedicated webhook "
            "signing Secret and public callback before this setup can begin.</p>"
            + self._webhook_provider_links()
        )

    def _webhook_form(
        self, csrf_token: str, action: str, title: str, digest: str = "", assertion: str = ""
    ) -> str:
        fields = (
            f'<input type="hidden" name="csrf_token" value="{html.escape(csrf_token, quote=True)}">'
            f'<input type="hidden" name="generation" value="{self._generation}">'
        )
        if digest:
            fields += f'<input type="hidden" name="candidate_digest" value="{digest}">'
        if assertion:
            label = (
                "I pasted the token into Notion and Notion accepted Verify subscription."
                if assertion == "provider_verified"
                else "I reviewed these signed identities for this connection."
            )
            fields += (
                f'<label><input type="checkbox" name="{assertion}" value="yes" required> '
                f"{label}</label>"
            )
        return (
            f'<form method="post" action="/sources/notion/setup/webhook/{action}">'
            f"{fields}<button>{title}</button></form>"
        )

    def _webhook_page(self, csrf_token: str) -> str:
        if not self._notion_webhook_public:
            return self._webhook_unavailable()
        setup = self._notion_webhook_setup
        if setup is None:
            return self._webhook_unavailable()
        content = (
            "<h1>Notion webhook setup</h1>"
            "<p>Webhook setup does not change selected source scope or enable ingestion. "
            "Only the current approved installation can complete these steps.</p>"
            "<p>Starting fresh fences the previous callback URL. Edit its subscription URL "
            "only before verification. After verification, delete and recreate the "
            "subscription; remove the old subscription explicitly in Notion. A new source "
            "generation or signing-token change requires fresh guided setup.</p>"
            "<p>Subscribe to the supported signals: <code>page.content_updated</code>, "
            "<code>page.properties_updated</code>, <code>data_source.content_updated</code>, "
            "and <code>data_source.schema_updated</code>. Other event families are not "
            "qualified by this handler. Individual row signals require trusted current "
            "parent binding; event-provided parent metadata does not grant access.</p>"
            + self._webhook_provider_links()
        )
        try:
            value, digest = setup.candidate()
        except ValueError:
            content += (
                "<p>No current candidate is available. Start setup after source activation. "
                "Fresh setup fences the previous nonce. Edit an unverified subscription URL; "
                "delete and recreate a verified subscription.</p>"
            )
        else:
            content += f"<p>Setup stage: <b>{html.escape(value.stage)}</b>.</p>"
            if value.stage in {"pending", "receiving"}:
                content += (
                    "<p>Waiting for Notion's verification request. After creating the "
                    "subscription, reload this page. If its URL was lost, start fresh setup.</p>"
                )
            if value.stage in {"captured", "operator_confirmed", "probe_verified"}:
                content += (
                    "<p>The verification token is in dedicated protected custody. "
                    "Its mounted projection may take time; reveal explicitly checks it.</p>"
                )
                content += self._webhook_form(
                    csrf_token, "reveal", "Reveal verification token", digest
                )
            if value.stage == "captured":
                content += self._webhook_form(
                    csrf_token,
                    "confirm",
                    "Confirm Notion accepted verification",
                    digest,
                    "provider_verified",
                )
            if value.stage == "operator_confirmed":
                content += (
                    "<p>Your confirmation is an operator assertion, not an API check. "
                    "Make an authorized change to an already selected page/table in Notion and "
                    "wait for a signed event. Reload to review its candidate identities.</p>"
                )
            if value.stage == "probe_verified":
                content += (
                    "<p>A signed installation probe was verified. Confirm that these candidate "
                    "identities belong to the subscription you configured:</p>"
                    f"<p>Integration: <code>{html.escape(value.integration_id or '')}</code>; "
                    f"subscription: <code>{html.escape(value.subscription_id or '')}</code>.</p>"
                )
                content += self._webhook_form(
                    csrf_token,
                    "review",
                    "Approve signed subscription pins",
                    digest,
                    "reviewed_pins",
                )
            if value.stage == "reviewed":
                content += (
                    "<p>Signed subscription pins are reviewed for the current installation. "
                    "Only verified in-scope events may enter durable custody; polling remains "
                    "the content acquisition owner. This page does not prove live delivery.</p>"
                )
        return content + self._webhook_form(csrf_token, "begin", "Start fresh webhook setup")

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
        except (NotionOAuthAuthorizationError, NotionAppConfigurationError) as error:
            return self._html(
                400,
                self._document(
                    "<h1>Notion app authorization needs correction</h1>"
                    f"<p>{html.escape(str(error))}</p>"
                    '<p><a href="/sources/notion/setup">Return to app setup and start '
                    "fresh authorization</a></p>"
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
            return self._html(
                400,
                self._document(
                    "<h1>Notion authorization needs correction</h1>"
                    "<p>Authorization failed safely. Return to setup and start a fresh "
                    "authorization; "
                    "this one-use callback cannot be reused.</p>"
                    '<p><a href="/sources/notion/setup">Return to Notion setup</a></p>'
                ),
            )
        safe = error or SlackOAuthAuthorizationError("exchange_failed")
        message = safe.safe_message
        if self._slack_app_configure is not None and safe.code in {
            "client_secret_invalid",
            "client_secret_unavailable",
            "client_id_invalid",
        }:
            message = (
                "Correct the provider-issued app credentials in the protected setup form, "
                "wait for Secret projection, then start fresh authorization."
            )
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
                f"<p>{html.escape(message)}</p>{callback}"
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
            elif actual_fields != expected_fields:
                raise ValueError("source selection fields are invalid")
            if path == "/selection" and not expected_fields <= actual_fields:
                raise ValueError("source selection fields are invalid")
            if not secrets.compare_digest(self._one(form, "csrf_token"), csrf_token):
                return self._text(403, "csrf token required\n")
            if int(self._one(form, "generation")) != self._generation:
                raise ValueError("source selection generation is stale")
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
        except NotionCanaryCoverageError as error:
            issue = error.issue
            detail = (
                f"Notion sample stopped at one known coverage limit in "
                f"{error.resource_display_name}: {issue.surface} type {issue.provider_type}. "
                "This bounded preview cannot validate that shape; "
                "full acquisition compatibility remains a separate check. "
                "No canary approval was recorded and no selected resource was silently omitted. "
                "Choose a supported or disposable resource, or provide a textual copy in a "
                "dedicated supported page. You do not need to delete useful company columns "
                "or media. Run a fresh canary for a supported correction within this disabled "
                "scope; changing approved selection requires Start reviewed reconnect. "
                "Additional unsupported content may remain outside this bounded sample."
            )
            if (
                issue.surface == "property"
                and issue.resource_id.startswith("data_source/")
                and len(issue.resource_id.split("/")) == 2
            ):
                detail += (
                    " This is a table-schema limit and may exclude every row of that table; "
                    "it is not limited to one sampled row."
                )
            return self._html(
                400,
                self._page(
                    csrf_token, failure=detail, notion_coverage_resource_id=issue.resource_id
                ),
            )
        except NotionSelectionValidationError as error:
            return self._html(
                400,
                self._page(
                    csrf_token,
                    failure=str(error),
                    notion_selection_form=form,
                    notion_resource_errors=error.resource_errors,
                ),
            )
        except NotionAppConfigurationError as error:
            return self._html(409, self._page(csrf_token, failure=str(error)))
        except NotionOAuthAuthorizationError as error:
            return self._html(400, self._page(csrf_token, failure=str(error)))
        except NotionAcquisitionError as error:
            failure = (
                "Notion discovery could not be verified. Check the integration's shared resources "
                "and retry verification or Refresh discovery with the retained grant. "
                "No new scope was saved."
            )
            if isinstance(error, NotionDiscoveryIncompleteError):
                failure = (
                    "Notion discovery is incomplete at the configured request bound. "
                    "Narrow the integration's shared discovery scope or retry after sharing "
                    "changes are indexed, then Refresh discovery with the retained grant. "
                    "No partial inventory was adopted."
                )
            return self._html(400, self._page(csrf_token, failure=failure))
        except (TrialOAuthError, TrialOnboardingError, UnicodeDecodeError, ValueError):
            failure = "Resource selection failed safely."
            if path == "/reconnect":
                failure = (
                    "Reconnect could not complete safely. If an existing credential refresh is "
                    "in flight, wait briefly and retry Start reviewed reconnect. "
                    "A stopped generation will remain fenced; no successor is enabled "
                    "automatically."
                )
            if self._provider == "notion" and path == "/canary":
                failure = (
                    "Notion work sample failed validation. Check that the selected page is still "
                    "shared and its sampled blocks are supported, then run the canary again. "
                    "Each explicit retry captures a fresh sample; approval remains unavailable "
                    "until it passes."
                )
            if self._provider == "notion" and path == "/disconnect":
                failure = (
                    "Notion token revocation was not confirmed. Acquisition remains fenced. "
                    "Correct the current grant or start a reviewed reconnect before retrying."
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
            if self._reconnect is None:
                raise ValueError("source reconnect is unavailable")
            self._reconnect()
            return
        if path == "/verify":
            self._bridge.verify_authority(
                self._provider,
                installation_generation=self._generation,
            )
            return
        if path == "/refresh-discovery":
            if self._provider != "notion":
                raise ValueError("source discovery refresh is unavailable")
            self._bridge.refresh_notion_discovery(installation_generation=self._generation)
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
                labels, errors = {}, {}
                for resource_id in resource_ids:
                    values = form.get(f"access.{resource_id}", [])
                    try:
                        labels[resource_id] = self._compartments(values)
                    except ValueError:
                        errors[resource_id] = (
                            "Choose company-wide or exact employee/team compartments "
                            "for this resource."
                        )
                if errors:
                    raise NotionSelectionValidationError(errors)
                self._bridge.save_notion_resources(
                    installation_generation=self._generation,
                    resource_ids=resource_ids,
                    resource_compartments=labels,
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

    def _slack_automatic_app_setup(self, csrf: str, manual: str) -> str:
        manual = manual.replace(
            "This flow does not request that broader authorization.",
            "The manual option does not use that authorization.",
        )
        hidden = (
            '<input type="hidden" name="csrf_token" value="' + html.escape(csrf, quote=True) + '">'
            f'<input type="hidden" name="generation" value="{self._generation}">'
        )
        status = None
        try:
            if self._slack_app_creation_status is not None:
                status = self._slack_app_creation_status()
        except SlackAppConfigurationError:
            return (
                '<p class="error">App creation history needs review; use manual setup below.</p>'
                + manual
            )
        app_link = (
            '<p><a href="https://api.slack.com/apps/'
            + html.escape(status.app_id, quote=True)
            + '" target="_blank" rel="noopener noreferrer">Open the recorded Slack app</a></p>'
            if status is not None and status.app_id
            else ""
        )
        if status is not None and status.phase == "request_started":
            action = (
                '<p class="setup-note">The previous request may have created an app. '
                "Check Your Apps in Slack for <b>" + html.escape(status.app_name) + "</b> "
                "before trying again. If that app exists, import "
                "its credentials through manual setup below. "
                "Fyralis will not create a duplicate.</p>"
                '<form method="post" action="/sources/slack/setup/app/review-creation">'
                + hidden
                + '<label class="resource"><input type="checkbox" name="confirmed_absent" '
                'value="yes" required>I checked Slack and confirmed no app was created.</label>'
                '<button type="submit">Confirm no app was created</button></form>'
            )
        elif status is not None and status.phase in {"created", "saved", "manual_imported"}:
            action = (
                '<p class="setup-note">Slack created the app. '
                "Its credentials are saved or awaiting "
                "custody/projection recovery. Continue with Connect Slack when ready. If saving "
                "failed, import the credentials from this exact app through manual setup below; "
                "do not create another app.</p>"
                + app_link
                + '<form method="post" action="/sources/slack/setup/app/create">'
                + hidden
                + '<input type="hidden" name="configuration_token" value="resume-existing">'
                '<input type="hidden" name="configuration_authorized" value="yes">'
                '<button type="submit">Retry saving the created app</button></form>'
            )
        else:
            action = (
                '<form method="post" action="/sources/slack/setup/app/create">'
                + hidden
                + '<label>App configuration access token<input type="password" '
                'name="configuration_token" required maxlength="4096" '
                'autocomplete="new-password"></label>'
                '<label class="resource"><input type="checkbox" name="configuration_authorized" '
                'value="yes" required>I authorize Fyralis to create one app '
                "in the selected workspace "
                "and save its credentials.</label>"
                '<button type="submit">Create Slack app and save credentials</button></form>'
            )
        return (
            '<div class="setup-columns"><section class="setup-panel setup-guide">'
            "<h2>1. Allow app creation in Slack</h2>"
            "<p>Use a configuration access token for a workspace you administer. "
            "This is separate from a bot token and from workspace data authorization.</p>"
            '<p><a class="button" href="https://api.slack.com/apps" target="_blank" '
            'rel="noopener noreferrer">Open Slack app configuration tokens</a></p>'
            "<ol><li>Under <b>Your App Configuration Tokens</b>, click <b>Generate Token</b> "
            "and choose the intended workspace.</li><li>Copy only the access token here. "
            "Do not copy its refresh token. Slack may add its Tooling Tokens Vendor app.</li></ol>"
            "<p>This authorization can manage your apps in that workspace. Fyralis uses it "
            "only for this creation request and does not save it or its refresh token. "
            "Configuration access tokens expire after 12 hours; you can revoke it in Slack "
            "after setup. Your created app is customer-owned and remains available.</p>"
            "<p>Fyralis generates the manifest and securely saves the returned Client ID, "
            "Client secret and Signing Secret automatically. Creating the app does not "
            "grant access to conversations or activate ingestion.</p></section>"
            '<section class="setup-panel setup-connect"><h2>2. Create and save automatically</h2>'
            + action
            + "<h2>3. Authorize Slack</h2><p>After credential projection is ready, "
            "click Connect Slack above and approve workspace access. Then select conversations, "
            "run the bounded canary, review and activate.</p></section></div>"
            "<details><summary>Use a manifest or import an existing app instead</summary>"
            + manual
            + "</details>"
        )

    def _page(
        self,
        csrf_token: str,
        *,
        failure: str | None = None,
        notion_selection_form: Mapping[str, list[str]] | None = None,
        notion_resource_errors: Mapping[str, str] | None = None,
        notion_coverage_resource_id: str | None = None,
    ) -> str:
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
                else "Select shared pages and database tables. A table includes its rows; "
                "board views "
                "are presentation, not separate access boundaries. Discovery is an indexed picker, "
                "not complete workspace inventory; refresh after sharing changes."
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
                creation_url = (
                    "https://api.slack.com/apps?"
                    + urlencode(
                        {
                            "new_app": "1",
                            "manifest_json": json.dumps(
                                slack_trial_manifest_v1(self._origin), separators=(",", ":")
                            ),
                        }
                    )
                    if self._origin is not None
                    else "https://api.slack.com/apps?new_app=1"
                )
                provider_setup = (
                    "<h2>1. Create your Slack app</h2>"
                    "<p>Fyralis generated the read permissions, redirect URL and token-rotation "
                    "settings. Open Slack with this manifest already filled in.</p>"
                    '<p><a class="button" href="'
                    + html.escape(creation_url, quote=True)
                    + '" target="_blank" rel="noopener noreferrer">'
                    "Create Slack app with prefilled manifest</a></p>"
                    "<ol><li>Choose the workspace you administer, review the prefilled "
                    "configuration and click Create in Slack. Keep this Fyralis tab open. "
                    "For this fresh test, use a separate app; do not reset an existing "
                    "app or token.</li>"
                    "<li>If Slack does not prefill the manifest, "
                    '<a href="/sources/slack/setup/app-manifest">'
                    "Download the generated Fyralis manifest</a> and paste it into Slack. "
                    "It enables rotating user tokens "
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
                    '<p class="setup-note">Create this app in the Notion Developer Portal. '
                    "Fyralis supplies the exact callback and read-only setup below; Notion "
                    "issues the Client ID and Client secret for you to save here.</p>"
                    '<ol><li><a href="https://app.notion.com/developers/connections" '
                    'target="_blank" rel="noopener noreferrer">Create the customer-owned Notion '
                    "OAuth integration</a>.</li>"
                    "<li>Choose its permanent installation scope before creation; this setting "
                    "cannot be changed later. For a company-owned app choose Or select 1 or more "
                    "workspaces in Notion; public distribution is optional and Marketplace review "
                    "is not needed to authorize. Enable Read content; ingestion does not need "
                    "Update content or Insert content.</li>"
                    f"<li>Set the redirect URI to <code>{html.escape(callback)}</code>, then copy "
                    "the client ID and client secret into this deployment's configured secret "
                    "references.</li><li>During authorization, explicitly share the pages Fyralis "
                    "may discover, then refresh discovery if sharing has just changed.</li></ol>"
                )
                instructions = "https://developers.notion.com/guides/authorization/overview"
            if self._provider == "slack" and self._slack_app_configure is not None:
                start = provider_setup.index("into this deployment's configured ")
                end = provider_setup.index("</li>", start)
                provider_setup = (
                    provider_setup[:start]
                    + (
                        "into the protected form below. Save them here, wait for protected Secret "
                        "projection, then Connect Slack. No deployment restart is required."
                    )
                    + provider_setup[end:]
                )
                if self._slack_signing_secret_location is not None:
                    start = provider_setup.index("<li>Protected Signing Secret target:")
                    end = provider_setup.index("</li>", start) + len("</li>")
                    provider_setup = provider_setup[:start] + provider_setup[end:]
                hidden = (
                    '<input type="hidden" name="csrf_token" '
                    f'value="{html.escape(csrf_token, quote=True)}">'
                    f'<input type="hidden" name="generation" value="{self._generation}">'
                )
                details_start = provider_setup.index("<p>The manifest subscribes")
                provider_setup = (
                    '<div class="setup-columns"><section class="setup-panel setup-guide">'
                    + provider_setup[:details_start]
                    + "<details><summary>Permissions and live update details</summary>"
                    + provider_setup[details_start:]
                    + "</details></section>"
                    '<section class="setup-panel setup-connect">'
                )
                provider_setup += (
                    "<h2>2. Copy the credentials Slack issues</h2>"
                    "<p>Open your new app in Slack under "
                    "<b>Basic Information → App Credentials</b>. "
                    "Copy its Client ID, Client secret and Signing Secret into the fields below. "
                    "Slack creates these values; its browser creation flow cannot return them "
                    "automatically to this page. Automatic app management would instead require "
                    "a separate app configuration token, which can manage your apps "
                    "in a workspace. "
                    "This flow does not request that broader authorization.</p>"
                    "<p>Secrets go directly to protected deployment Secrets and are never "
                    "displayed again. Saving does not verify the provider callback. "
                    "The Signing Secret must be distinct from the OAuth Client secret.</p>"
                    '<form method="post" action="/sources/slack/setup/app/configure">'
                    + hidden
                    + '<label>Client ID<input name="client_id" required maxlength="128" '
                    'autocomplete="off"></label>'
                    '<label>Client secret<input type="password" name="client_secret" required '
                    'maxlength="4096" autocomplete="new-password"></label>'
                    '<label>Signing Secret<input type="password" name="signing_secret" required '
                    'maxlength="4096" autocomplete="new-password"></label>'
                    '<button type="submit">Save app credentials</button></form>'
                    "<h2>3. Authorize Slack</h2>"
                    "<p>After saving, wait for the credentials to reach the deployment, then "
                    "click <b>Connect Slack</b> above. Slack will ask for your consent. "
                    "You will then choose conversations, preview the bounded sample and "
                    "explicitly activate ingestion.</p>"
                )
                if self._slack_app_reuse is not None:
                    provider_setup += (
                        '<form method="post" action="/sources/slack/setup/app/reuse">'
                        + hidden
                        + '<button type="submit">Reuse the previous reviewed app</button>'
                        "</form><p>Reuse requires reviewed reconnect and retirement of the old "
                        "grant. Authorize again and review the new resource scope.</p>"
                    )
            if self._provider == "slack" and self._slack_app_configure is not None:
                provider_setup += "</section></div>"
            if self._provider == "slack" and self._slack_app_create is not None:
                provider_setup = self._slack_automatic_app_setup(csrf_token, provider_setup)
            app_problem = self._app_preflight() if self._app_preflight is not None else None
            guided_notion = self._provider == "notion" and self._notion_app_configure is not None
            app_ready = guided_notion and app_problem is None
            if guided_notion:
                provider_setup = provider_setup.replace(
                    "the client ID and client secret into this deployment's configured secret "
                    "references.",
                    "the provider-issued OAuth client ID and Client secret into the protected "
                    "form below.",
                )
                hidden = (
                    '<input type="hidden" name="csrf_token" '
                    f'value="{html.escape(csrf_token, quote=True)}">'
                    f'<input type="hidden" name="generation" value="{self._generation}">'
                )
                provider_setup += (
                    (
                        "<h2>Change app credentials (optional)</h2>"
                        "<p>Your app credentials are already saved. Leave this form blank "
                        "to continue with Connect Notion above. Use it only to replace "
                        "the configured app.</p>"
                        if app_ready
                        else "<h2>Save this customer-owned app</h2>"
                    )
                    + "<p>The Client secret goes directly to the dedicated deployment Secret. "
                    "It is never shown again. Saving credentials does not verify the "
                    "provider callback; "
                    "successful fresh authorization does that.</p>"
                    '<form method="post" action="/sources/notion/setup/app/configure">'
                    + hidden
                    + '<label>OAuth client ID<input name="client_id" required maxlength="36" '
                    'autocomplete="off"></label>'
                    '<label>OAuth client secret<input type="password" name="client_secret" '
                    "required "
                    'maxlength="4096" autocomplete="new-password"></label>'
                    '<button type="submit">Save app credentials</button></form>'
                )
                if self._notion_app_reuse is not None:
                    provider_setup += (
                        '<form method="post" action="/sources/notion/setup/app/reuse">'
                        + hidden
                        + '<button type="submit">Reuse the previous reviewed app</button></form>'
                        "<p>Reuse is available only after reviewed reconnect retires "
                        "the old grant. "
                        "You must still authorize again and review the new resource scope.</p>"
                    )
            connect = (
                f'<p class="setup-note" role="status">{html.escape(app_problem)}</p>'
                if app_problem is not None
                else f'<p><a class="button" href="/sources/{self._provider}/setup/oauth/start">'
                f"Connect {html.escape(self._provider.title())}</a></p>"
            )
            content = (
                f"<h1>Connect {html.escape(self._provider.title())}</h1>"
                "<p>Configure the customer-owned provider app, authorize it, then review the "
                "exact resources Fyralis discovered.</p>"
                f"<p>{html.escape(coverage)}</p>"
                f"{'<p><strong>App credentials saved</strong></p>' if app_ready else ''}"
                f"{connect if self._provider == 'slack' or guided_notion else ''}"
                f"{provider_setup}"
                f"{connect if self._provider != 'slack' and not guided_notion else ''}"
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
            content = (
                self._notion_resource_selection(
                    csrf_token, notion_selection_form, notion_resource_errors
                )
                if self._provider == "notion"
                else self._resource_selection(csrf_token)
            )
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
                f"The disabled canary returned {lifecycle.canary_item_count} item(s)."
                + (
                    " Notion validates a sealed bounded page/row sample. "
                    "Partial inline properties and sampled body blocks do not establish "
                    "complete recursive or property capture. An empty sample proves "
                    "configuration only."
                    if self._provider == "notion"
                    else ""
                ),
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
                else "Fyralis revokes the current Notion access token before disconnecting. "
                "Removing "
                "the customer-owned connection remains a separate administrator action."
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
                    "a fresh grant and repeat scope/canary approval. To remove the app "
                    "instead, retry provider cleanup."
                    if self._reconnect is not None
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
        if (
            self._provider == "notion"
            and lifecycle is not None
            and lifecycle.canary_item_count is not None
            and self._notion_canary_review is not None
        ):
            try:
                review = self._notion_canary_review()
            except (NotionAcquisitionError, TrialCustodyError, OSError, ValueError):
                if lifecycle.state in {
                    SourceConnectionStateV1.CANARY_PASSED,
                    SourceConnectionStateV1.READY,
                }:
                    content = (
                        "<h1>Notion sample needs correction</h1><p>The sealed sample review "
                        "is missing, stale or changed. Approval and activation are unavailable. "
                        "Start a reviewed reconnect below and capture a fresh canary.</p>"
                    )
                else:
                    content += "<p>Stored sample coverage could not be verified.</p>"
            else:
                if review is not None:
                    content += (
                        f"<p>Canary sampled {len(review.sampled_scope_ids)} "
                        f"of {review.selected_count} "
                        f"selected resources: {review.sampled_row_count} rows and "
                        f"{review.sampled_page_block_count} page work blocks. "
                        f"Rendered {review.rendered_body_block_count} body blocks; "
                        f"{len(review.empty_data_source_ids)} table samples "
                        "returned no visible rows. "
                        "Row properties are partial inline previews. Unvisited resources and full "
                        "property/block capture are not qualified by this sample.</p>"
                    )
                    for limit in review.preview_limits:
                        content += f"<p>{html.escape(limit)}</p>"
        if self._reconnect is not None and lifecycle is not None:
            content += self._step(
                f"Reconnect {self._provider.title()}",
                "Stop this generation without removing the provider app. Authorize a fresh "
                "grant for the same workspace, explicitly select resources and approve a new "
                "bounded canary. Previous selection and receipts remain preserved; no successor "
                "is enabled automatically.",
                "/reconnect",
                "Start reviewed reconnect",
                csrf_token,
            )
        if (
            self._provider == "notion"
            and lifecycle is not None
            and lifecycle.state in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}
            and self._notion_current_coverage is not None
        ):
            content += self._current_coverage_panel()
        if self._provider == "notion":
            content += (
                '<p><a href="/sources/notion/setup/webhook">Configure Notion webhook delivery</a>. '
                "Local-only origins defer provider push setup; polling remains available.</p>"
            )
        if notion_coverage_resource_id is not None:
            failure_html += self._notion_resource_link(notion_coverage_resource_id)
        return self._document(f"{failure_html}{content}")

    @staticmethod
    def _notion_resource_link(resource_id: str) -> str:
        parts = resource_id.split("/")
        identifier = (
            parts[1]
            if len(parts) == 2 and parts[0] == "page"
            else parts[3]
            if len(parts) == 4 and parts[0] == "data_source" and parts[2] == "page"
            else None
        )
        if identifier is None:
            return ""
        try:
            value = uuid.UUID(identifier)
        except ValueError:
            return ""
        if identifier.lower() not in {str(value), value.hex}:
            return ""
        url = f"https://www.notion.so/{value.hex}"
        return (
            f' <a href="{html.escape(url, quote=True)}" target="_blank" '
            'rel="noopener noreferrer">Open affected page</a>'
        )

    def _current_coverage_panel(self) -> str:
        if self._notion_current_coverage is None:
            return ""
        summary, names = self._notion_current_coverage()
        content = "<section><h2>Current observed content coverage</h2>"
        if summary is None or summary.observed_resource_count == 0:
            return content + (
                "<p>Awaiting first complete acquisition observations. Compatibility is unknown "
                "for resources not yet observed. "
                "Activation and polling remain separate.</p></section>"
            )
        content += (
            f"<p>{summary.observed_resource_count} resource observations; "
            f"{summary.limited_resource_count} resources have "
            f"{summary.limited_issue_count} known coverage limits.</p>"
        )
        if summary.issues:
            content += "<ul>"
            for issue in summary.issues:
                parts = issue.resource_id.split("/")
                parent = "/".join(parts[:2])
                name = names.get(parent)
                if name is None:
                    raise ValueError("Notion coverage issue is outside current selected names")
                location = name
                row_label = (
                    f" · row <code>{html.escape(parts[3])}</code>" if len(parts) == 4 else ""
                )
                table_limit = (
                    " This table-schema limitation may affect every row."
                    if parts[0] == "data_source" and len(parts) == 2 and issue.surface == "property"
                    else ""
                )
                content += (
                    f"<li><b>{html.escape(location)}</b>{row_label}: "
                    f"{html.escape(issue.surface)} type "
                    f"<code>{html.escape(issue.provider_type)}</code>."
                    f"{table_limit}{self._notion_resource_link(issue.resource_id)}</li>"
                )
            content += "</ul>"
            if summary.truncated:
                content += (
                    f"<p>Showing {len(summary.issues)} of {summary.limited_issue_count} "
                    "known limits (bounded to 50).</p>"
                )
            content += (
                "<p>Affected documents are excluded from current reads while permitted peers "
                "continue. Use a supported or disposable resource, or a textual copy in a "
                "dedicated supported page; useful company columns or media need not be deleted. "
                "Changing approved scope requires Start reviewed reconnect. Corrected coverage "
                "clears only after a fresh successful complete projection.</p>"
            )
        else:
            content += "<p>No current coverage limits are reported for the observed resources.</p>"
        return content + (
            "<p>This is observed coverage only. Unvisited resources, future rows and content "
            "outside the bounded canary are not certified; zero reported limits does not prove "
            "full company Notion compatibility.</p></section>"
        )

    def _resource_selection(self, csrf_token: str) -> str:
        snapshot = self._bridge.snapshot
        if snapshot.slack is None:
            raise TrialOnboardingError("Slack discovery evidence is unavailable")
        authority = snapshot.slack.workspace_name or snapshot.slack.workspace_id
        options = tuple(
            (item.conversation_id, item.display_name, item.kind)
            for item in snapshot.slack.conversations
        )
        resources = ""
        for resource_id, display_name, kind in options:
            resources += (
                '<label class="resource"><input type="checkbox" name="resource_id" '
                f'value="{html.escape(resource_id, quote=True)}"> '
                f"<b>{html.escape(display_name)}</b> · {html.escape(kind)}</label>"
            )
            if kind != "public_channel":
                resources += (
                    "<label>Access compartments (comma-separated employee/team IDs) "
                    f'<input name="access.{html.escape(resource_id, quote=True)}" '
                    'placeholder="team:engineering,employee:U123"></label>'
                )
        access_copy = (
            "<p>Public channels are company-wide. Every selected private channel or direct "
            "message requires explicit employee/team compartments; Fyralis will preserve them "
            "on every normalized record.</p>"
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

    def _notion_resource_selection(
        self,
        csrf_token: str,
        form: Mapping[str, list[str]] | None,
        errors: Mapping[str, str] | None,
    ) -> str:
        inventory = self._bridge.snapshot.notion
        if inventory is None:
            return self._step(
                "Refresh Notion discovery",
                "Your grant and generation are retained. "
                "Refresh the indexed picker before choosing pages and tables; "
                "authorization will not repeat.",
                "/refresh-discovery",
                "Refresh discovered pages and tables",
                csrf_token,
            )
        form, errors = form or {}, errors or {}
        selected = frozenset(form.get("resource_id", ()))

        def option(identifier: str, name: str, kind: str) -> str:
            checked = " checked" if identifier in selected else ""
            value = form.get(f"access.{identifier}", [""])[0]
            issue = (
                f'<p class="error">{html.escape(errors[identifier])}</p>'
                if identifier in errors
                else ""
            )
            return (
                f'<label class="resource"><input type="checkbox" name="resource_id" '
                f'value="{html.escape(identifier, quote=True)}"{checked}> '
                f"<b>{html.escape(name)}</b> · {html.escape(kind)}</label>"
                "<label>Enter or choose an audience (company-wide or exact "
                "employee/team compartments; placeholder text is not a saved choice) "
                f'<input name="access.{html.escape(identifier, quote=True)}" '
                f'value="{html.escape(value, quote=True)}" '
                'list="notion-audience-options" placeholder="Choose or enter an audience">'
                f"</label>{issue}"
            )

        groups: dict[str, tuple[str, list[NotionDiscoveredDataSourceV1]]] = {}
        for table in inventory.data_sources:
            groups.setdefault(table.database_id, (table.database_display_name, []))[1].append(table)
        covered = set()
        content = ""
        for database_id in sorted(groups):
            title, tables = groups[database_id]
            content += f"<fieldset><legend>{html.escape(title)} · database</legend>"
            for table in sorted(tables, key=lambda item: item.data_source_id):
                content += option(
                    f"data_source:{table.data_source_id}", table.display_name, "table and its rows"
                )
                children = [
                    page
                    for page in inventory.pages
                    if page.parent_data_source_id == table.data_source_id
                ]
                if children:
                    content += (
                        "<details><summary>Individual indexed rows "
                        "(choose these only when the table is not selected)</summary>"
                    )
                    for page in children:
                        covered.add(page.page_id)
                        content += option(
                            f"page:{page.page_id}", page.display_name, "individual row page"
                        )
                    content += "</details>"
            content += "</fieldset>"
        content += "<fieldset><legend>Other shared pages</legend>"
        for page in inventory.pages:
            if page.page_id not in covered:
                content += option(f"page:{page.page_id}", page.display_name, "page")
        content += "</fieldset>"
        return (
            self._step(
                "Refresh discovered resources",
                "Sharing changes may take time to appear. "
                "Refresh discovery with the retained grant; "
                "saved scope never expands automatically.",
                "/refresh-discovery",
                "Refresh discovery",
                csrf_token,
            )
            + "<h1>Choose Notion pages and tables</h1>"
            "<p>Sharing gives this integration access, not every employee. "
            "Classify every selected resource. "
            "Select a whole table or its individual rows, not both. "
            "Newly discovered tables are never "
            "selected automatically. The bounded canary samples the selection; "
            "unvisited scope is verified "
            "during initial capture.</p>"
            f'<form method="post" action="/sources/notion/setup/selection">'
            f'<input type="hidden" name="csrf_token" value="{html.escape(csrf_token, quote=True)}">'
            f'<input type="hidden" name="generation" value="{self._generation}">'
            + '<datalist id="notion-audience-options"><option value="company-wide">'
            "Company-wide</option></datalist>"
            + content
            + '<button type="submit">Save explicit selection</button></form>'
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
            "<p>Revoke the current access token, permanently fence acquisition and retire "
            "its stored OAuth token pair. "
            "Reconnect through a separately reviewed successor generation.</p>"
            f'<form method="post" action="/sources/{self._provider}/setup/disconnect">'
            f'<input type="hidden" name="csrf_token" '
            f'value="{html.escape(csrf_token, quote=True)}">'
            f'<input type="hidden" name="generation" value="{self._generation}">'
            "<p>Removing the customer-owned connection is a separate administrator action in "
            '<a href="https://app.notion.com/developers/connections" target="_blank" '
            'rel="noopener noreferrer">Notion connection settings</a>. '
            "This token revocation does not claim connection removal.</p>"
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
