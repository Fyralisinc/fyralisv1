"""Server-rendered machine-credential setup behind the shared Sources session."""

from __future__ import annotations

import html
import logging
from collections.abc import Callable, Mapping, Sequence
from urllib.parse import parse_qs

from pydantic import SecretStr

from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_onboarding_admin_http import SourceOnboardingAdminHttpResponse
from fyralis.app.source_onboarding_credential_custody import SourceCredentialProjectionPendingError
from fyralis.app.source_onboarding_machine import (
    MachineCredentialFieldV1,
    MachineCredentialSourceOnboardingBridgeV1,
)
from fyralis.connectors.figma import FigmaQuotaBlocked

_MAX_FORM_BYTES = 65_536
_LOGGER = logging.getLogger(__name__)

_PREPARATION = {
    "fireflies": (
        "Sign in to the Fireflies account whose transcripts you may ingest. Open Developer "
        "settings using the link below and create or copy its API key.",
        "Confirm which transcripts are visible under this key. Verification does not establish "
        "access to every transcript in the team.",
        "Copy the API key and the requested account details below. Select the exact "
        "transcripts after verification; webhook setup remains a separate provider step.",
    ),
    "grafana": (
        "Open your own Grafana instance and the intended organization. An organization "
        "administrator can open Administration → Users and access → Service accounts.",
        "Create a dedicated service account with the Viewer role, not Admin. Add a service "
        "account token and choose an expiration suitable for your rotation policy.",
        "Copy the token and your Grafana instance URL below. Service accounts belong to one "
        "organization; this setup does not use a Grafana Cloud telemetry access-policy token.",
    ),
    "ashby": (
        "Ask an Organization Admin to open Admin → Integrations → API Credentials in your "
        "Ashby organization and create a dedicated API key.",
        "Grant Jobs Read (jobsRead) only for this current-jobs connection. Do not add recruiting "
        "write permissions. Confidential jobs require separate provider access.",
        "Copy the key and organization details below. The connector uses API version "
        "2026-01-01; review the visible jobs after verification.",
    ),
    "hibob": (
        "Ask a Bob administrator to create a dedicated API service user and copy its "
        "service-user ID and token.",
        "Create a permission group, add that service user, and grant View on only the "
        "employee fields you intend to ingest. Configure Access data for the intended audience.",
        "For inactive employees, review and remove any Employed-only audience restriction. "
        "Copy the company ID, service-user ID and token below; sensitive fields requiring "
        "Edit are outside this read-only setup.",
    ),
    "figma": (
        "For production, ask your plan administrator to create a plan access token in the "
        "Figma admin console. Give it a name, select the intended resources and set its expiry.",
        "Grant file_content:read and folders:read plus webhooks:read and webhooks:write for "
        "the managed subscriptions. Copy the token once and the requested plan details below.",
        "A personal access token is for qualification only and covers its user's visible "
        "selected resources, not the organization. Do not retry quota failures before the "
        "provider Retry-After deadline; changing tokens does not restore quota.",
    ),
    "aws": (
        "Download the generated CloudFormation template below and review its customer-account "
        "role and trust policy before creating the stack in your AWS account.",
        "Keep the generated customer-specific external ID in that trust policy. Fyralis uses "
        "its workload identity; do not create or paste AWS access keys.",
        "Copy the stack's RoleArn output into the role field below. The connector discovers "
        "enabled regions and inventory returned by the Resource Groups Tagging API, not "
        "never-tagged resources.",
    ),
}


class _RequiredSetupField(ValueError):
    """Only a configured UI label may cross this input-feedback boundary."""

    def __init__(self, label: str) -> None:
        self.label = label
        super().__init__("required source setup field is missing")


class MachineCredentialSourceOnboardingHttpApp:
    def __init__(
        self,
        bridge: MachineCredentialSourceOnboardingBridgeV1,
        *,
        source_key: str,
        source_name: str,
        credential_label: str,
        credential_help_text: str,
        credential_help_url: str,
        fields: Sequence[MachineCredentialFieldV1],
        installation_generation: int,
        origin: str,
        scope_access_notice: str | None = None,
        defer_credential_projection: bool = False,
        auxiliary_credential_label: str | None = None,
        auxiliary_credential_help_text: str | None = None,
        auxiliary_credential_help_url: str | None = None,
        fixed_credential: SecretStr | None = None,
        fixed_auxiliary_credential: SecretStr | None = None,
        setup_artifact_url: str | None = None,
        setup_artifact_label: str | None = None,
        provider_setup_url: str | None = None,
        provider_setup_label: str | None = None,
        disconnect_help_text: str | None = None,
        disconnect_help_url: str | None = None,
        connected_help_text: str | None = None,
        connected_help_url: str | None = None,
        canary_summary: Callable[[], str | None] | None = None,
        validate_canary: Callable[[], None] | None = None,
        canary_failure: Callable[[], str | None] | None = None,
    ) -> None:
        if (
            not source_key.strip()
            or not source_name.strip()
            or not credential_label.strip()
            or not credential_help_text.strip()
            or not credential_help_url.startswith("https://")
        ):
            raise ValueError("machine-credential source presentation is incomplete")
        if not fields:
            raise ValueError("machine-credential source requires setup fields")
        self._defer_credential_projection = defer_credential_projection
        self._reconnect: Callable[[], None] | None = None
        self._bridge = bridge
        self._source_key = source_key
        self._source_name = source_name
        self._credential_label = credential_label
        self._credential_help_text = credential_help_text
        self._credential_help_url = credential_help_url
        self._fields = tuple(fields)
        self._generation = installation_generation
        self._origin = origin
        self._scope_access_notice = scope_access_notice
        if not (
            (auxiliary_credential_label is None)
            == (auxiliary_credential_help_text is None)
            == (auxiliary_credential_help_url is None)
        ) or (
            auxiliary_credential_help_url is not None
            and not auxiliary_credential_help_url.startswith("https://")
        ):
            raise ValueError("auxiliary credential presentation must be complete")
        self._auxiliary_credential_label = auxiliary_credential_label
        self._auxiliary_credential_help_text = auxiliary_credential_help_text
        self._auxiliary_credential_help_url = auxiliary_credential_help_url
        if fixed_auxiliary_credential is not None and auxiliary_credential_label is None:
            raise ValueError("fixed auxiliary credential requires its presentation")
        self._fixed_auxiliary_credential = fixed_auxiliary_credential
        if (setup_artifact_url is None) != (setup_artifact_label is None):
            raise ValueError("setup artifact presentation must be complete")
        if (provider_setup_url is None) != (provider_setup_label is None) or (
            provider_setup_url is not None and not provider_setup_url.startswith("https://")
        ):
            raise ValueError("provider setup presentation must be complete")
        self._fixed_credential = fixed_credential
        self._setup_artifact_url = setup_artifact_url
        self._setup_artifact_label = setup_artifact_label
        self._provider_setup_url = provider_setup_url
        self._provider_setup_label = provider_setup_label
        if (disconnect_help_text is None) != (disconnect_help_url is None) or (
            disconnect_help_url is not None and not disconnect_help_url.startswith("https://")
        ):
            raise ValueError("disconnect presentation must be complete")
        self._disconnect_help_text = disconnect_help_text
        self._disconnect_help_url = disconnect_help_url
        if (connected_help_text is None) != (connected_help_url is None) or (
            connected_help_url is not None and not connected_help_url.startswith("https://")
        ):
            raise ValueError("connected presentation must be complete")
        self._connected_help_text = connected_help_text
        self._connected_help_url = connected_help_url
        self._canary_summary = canary_summary
        self._validate_canary = validate_canary
        self._canary_failure = canary_failure

    def allows_unauthenticated(self, _method: str, _path: str) -> bool:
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
        lowered_headers = {key.casefold(): value for key, value in headers.items()}
        if method == "GET" and path == "/":
            return self._html(200, self._page(csrf_token))
        if method != "POST" or path not in {
            "/credentials",
            "/reconnect",
            "/verify-saved",
            "/selection",
            "/canary",
            "/repeat-canary",
            "/ready",
            "/activate",
            "/disconnect",
            "/cleanup-credential",
        }:
            return self._text(404, "source setup route not found\n")
        if (path == "/reconnect" and self._reconnect is None) or (
            path == "/verify-saved"
            and self._reconnect is None
            and not self._defer_credential_projection
        ):
            return self._text(404, "source setup route not found\n")
        stage = "origin"
        try:
            if lowered_headers.get("origin") != self._origin:
                raise ValueError("source setup origin is invalid")
            stage = "content_type"
            if (
                lowered_headers.get("content-type", "").split(";", 1)[0]
                != "application/x-www-form-urlencoded"
            ):
                raise ValueError("source setup form content type is invalid")
            stage = "form"
            form = self._form(body)
            stage = "csrf"
            if self._one(form, "csrf_token") != csrf_token:
                raise ValueError("source setup CSRF token is invalid")
            stage = "generation"
            if int(self._one(form, "generation")) != self._generation:
                raise ValueError("source setup generation is stale")
            stage = "source_action"
            self._apply(path, form)
        except _RequiredSetupField as error:
            return self._html(
                400,
                self._page(
                    csrf_token,
                    failure=(
                        f"{error.label} is required. Enter it below, then verify authority again."
                    ),
                ),
            )
        except SourceCredentialProjectionPendingError:
            if not self._defer_credential_projection:
                return self._html(
                    400,
                    self._page(
                        csrf_token,
                        failure="Source setup could not complete. "
                        "Verify the supplied authority and scope.",
                    ),
                )
            message = (
                "Saved credential is waiting for Secret projection. Wait, then select "
                "Verify saved credential; no need to paste the same key again."
                if self._bridge.lifecycle.snapshot.state
                is SourceConnectionStateV1.AUTHORIZATION_READY
                else "The saved credential is waiting for Secret projection. "
                "Wait, then retry this action; no need to paste the same key again."
            )
            return self._html(202, self._page(csrf_token, failure=message))
        except Exception as error:
            _LOGGER.warning(
                "machine source onboarding failed source=%s path=%s stage=%s error_type=%s",
                self._source_key,
                path,
                stage,
                type(error).__name__,
            )
            quota_feedback = None
            if self._source_key == "figma" and isinstance(error, FigmaQuotaBlocked):
                reported = self._canary_failure() if self._canary_failure is not None else None
                quota_feedback = reported if reported == str(error) else str(error)
            return self._html(
                400,
                self._page(
                    csrf_token,
                    failure=(
                        quota_feedback
                        if quota_feedback is not None
                        else self._canary_failure()
                        if path in {"/canary", "/repeat-canary", "/ready", "/activate"}
                        and self._canary_failure is not None
                        and self._canary_failure() is not None
                        else "Saved credential could not be verified for the reviewed account. "
                        "Check its permissions or replace it below, then verify again."
                        if path == "/verify-saved" and stage == "source_action"
                        else "Source setup could not complete. "
                        "Verify the supplied authority and scope."
                    ),
                ),
            )
        return self._redirect(f"/sources/{self._source_key}/setup/")

    def _apply(self, path: str, form: Mapping[str, list[str]]) -> None:
        if path == "/reconnect":
            if self._reconnect is None:
                raise ValueError("Reviewed reconnect is unavailable")
            self._reconnect()
        elif path == "/verify-saved":
            if self._reconnect is None and not self._defer_credential_projection:
                raise ValueError("Saved machine verification is unavailable")
            self._bridge.verify_submitted(installation_generation=self._generation)
        elif path == "/credentials":
            for field in self._fields:
                if field.required:
                    self._required(form, field.name, field.label)
            if self._fixed_credential is None:
                self._required(form, "credential", self._credential_label)
            if (
                self._auxiliary_credential_label is not None
                and self._fixed_auxiliary_credential is None
            ):
                self._required(form, "auxiliary_credential", self._auxiliary_credential_label)
            values = {
                field.name: (
                    self._one(form, field.name)
                    if field.required
                    else self._optional(form, field.name)
                )
                for field in self._fields
            }
            submit = (
                self._bridge.submit_deferred
                if self._defer_credential_projection
                else self._bridge.submit
            )
            submit(
                installation_generation=self._generation,
                credential=(
                    self._fixed_credential
                    if self._fixed_credential is not None
                    else SecretStr(self._one(form, "credential"))
                ),
                setup_values=values,
                auxiliary_credential=(
                    None
                    if self._auxiliary_credential_label is None
                    else (
                        self._fixed_auxiliary_credential
                        if self._fixed_auxiliary_credential is not None
                        else SecretStr(self._one(form, "auxiliary_credential"))
                    )
                ),
            )
            if self._defer_credential_projection:
                self._bridge.verify_submitted(installation_generation=self._generation)

        elif path == "/selection":
            selected = tuple(sorted(set(form.get("resource_id", ()))))
            if not selected:
                raise ValueError("at least one source resource is required")
            self._bridge.select(
                installation_generation=self._generation,
                scope_ids=selected,
            )
        elif path == "/repeat-canary":
            self._bridge.repeat_canary(installation_generation=self._generation)
        elif path == "/canary":
            self._bridge.run_canary(installation_generation=self._generation)
        elif path == "/ready":
            if self._validate_canary is not None:
                self._validate_canary()
            self._bridge.mark_ready(installation_generation=self._generation)
        elif path == "/activate":
            if self._validate_canary is not None:
                self._validate_canary()
            self._bridge.activate(installation_generation=self._generation)
        elif path == "/disconnect":
            self._bridge.disconnect(installation_generation=self._generation)
        elif path == "/cleanup-credential":
            self._bridge.replace_cleanup_credential(
                installation_generation=self._generation,
                credential=SecretStr(self._one(form, "credential")),
            )

    def _page(self, csrf_token: str, *, failure: str | None = None) -> str:
        snapshot = self._bridge.lifecycle.snapshot
        failure_html = f'<p class="error">{html.escape(failure)}</p>' if failure else ""
        canary_failure = self._canary_failure() if self._canary_failure is not None else None
        if canary_failure is not None and snapshot.state in {
            SourceConnectionStateV1.CANARY_PASSED,
            SourceConnectionStateV1.READY,
        }:
            content = (
                self._step(
                    "Canary needs correction",
                    canary_failure,
                    "/repeat-canary",
                    "Read a fresh private sample and review again",
                    csrf_token,
                )
                if self._source_key in {"fireflies", "grafana", "figma", "ashby", "hibob"}
                else "<h1>Canary needs correction</h1><p>" + html.escape(canary_failure) + "</p>"
            )
        elif (
            snapshot.state is SourceConnectionStateV1.AUTHORIZATION_READY
            and self._defer_credential_projection
        ):
            content = (
                "<details><summary>Replace saved credential</summary>"
                + self._credentials(csrf_token)
                + "</details>"
            )
        elif snapshot.state in {
            SourceConnectionStateV1.SETUP,
            SourceConnectionStateV1.AUTHORIZATION_READY,
        }:
            content = self._credentials(csrf_token)
        elif snapshot.state is SourceConnectionStateV1.AUTHORITY_VERIFIED:
            content = self._selection(csrf_token)
        elif snapshot.state is SourceConnectionStateV1.SCOPE_SELECTED:
            content = self._step(
                "Scope saved",
                "Run one disabled bounded native read.",
                "/canary",
                "Run bounded canary",
                csrf_token,
            )
        elif snapshot.state is SourceConnectionStateV1.CANARY_PASSED:
            content = self._step(
                "Canary passed",
                (self._canary_summary() if self._canary_summary is not None else None)
                or f"The canary returned {snapshot.canary_item_count} item(s).",
                "/ready",
                "Approve this result",
                csrf_token,
            )
        elif snapshot.state is SourceConnectionStateV1.READY:
            content = self._step(
                f"{self._source_name} is ready",
                "Activation enables only this reviewed authority, scope and generation.",
                "/activate",
                f"Activate {self._source_name}",
                csrf_token,
            )
        elif snapshot.state in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}:
            disconnect_help = (
                f"<p>{html.escape(self._disconnect_help_text)} "
                f'<a href="{html.escape(self._disconnect_help_url, quote=True)}" '
                'target="_blank" rel="noopener noreferrer">Open official disconnect '
                "instructions</a>.</p>"
                if self._disconnect_help_text is not None and self._disconnect_help_url is not None
                else ""
            )
            content = (
                f"<h1>{html.escape(self._source_name)} connected</h1>"
                "<p>Initial native acquisition may now run.</p>"
                + (
                    '<section class="provider-events"><h2>Provider events after activation</h2>'
                    f"<p>{html.escape(self._connected_help_text)} "
                    f'<a href="{html.escape(self._connected_help_url, quote=True)}" '
                    'target="_blank" rel="noopener noreferrer">Open official provider event '
                    "setup</a>.</p></section>"
                    if self._connected_help_text is not None
                    and self._connected_help_url is not None
                    else ""
                )
                + disconnect_help
                + (
                    self._step(
                        "Disconnect source",
                        "Remove provider subscriptions and stop this reviewed generation. "
                        "Reconnect by creating and approving a successor generation.",
                        "/disconnect",
                        f"Disconnect {self._source_name}",
                        csrf_token,
                    )
                    if self._bridge.can_disconnect
                    else ""
                )
            )
        elif snapshot.state is SourceConnectionStateV1.DISCONNECTED:
            content = (
                f"<h1>{html.escape(self._source_name)} disconnected</h1>"
                "<p>This generation is permanently stopped. Create a new generation to "
                "reconnect and repeat authority verification, scope review and canary approval.</p>"
            )
            if self._bridge.can_retire_credentials:
                content += (
                    "<p>After local retirement succeeds, confirm the provider authorization "
                    "was revoked using the administrator instructions above. "
                    f'<a href="{html.escape(self._credential_help_url, quote=True)}" '
                    'target="_blank" rel="noopener noreferrer">Open official token '
                    "instructions</a>.</p>"
                ) + self._step(
                    "Retire local credentials",
                    "Replace the disconnected generation's stored provider credentials with "
                    "structurally valid unusable values. This is safe to repeat after a custody "
                    "failure.",
                    "/disconnect",
                    "Retire local credentials again",
                    csrf_token,
                )
        elif (
            snapshot.state is SourceConnectionStateV1.ACTION_REQUIRED
            and self._bridge.can_disconnect
        ):
            content = self._step(
                f"{self._source_name} cleanup needs attention",
                "Acquisition is fenced. Retry removal of the exact provider subscriptions; "
                "if the credential was revoked first, restore equivalent administrator authority "
                "only long enough to complete cleanup.",
                "/disconnect",
                "Retry provider cleanup",
                csrf_token,
            )
            if self._bridge.can_replace_cleanup_credential:
                content += (
                    "<p>If the prior token expired or was revoked, provide a temporary "
                    "administrator token with webhooks:write for cleanup only. Fyralis keeps "
                    "acquisition fenced and will delete only the already reviewed subscription "
                    "IDs. After storing it, wait for Secret projection and retry provider cleanup. "
                    f'<a href="{html.escape(self._credential_help_url, quote=True)}" '
                    'target="_blank" rel="noopener noreferrer">Open official token '
                    "instructions</a>.</p>"
                    f'<form method="post" action="/sources/{self._source_key}/setup/'
                    'cleanup-credential">'
                    f"{self._hidden(csrf_token)}"
                    '<label>Cleanup-only credential<input name="credential" type="password" '
                    'autocomplete="new-password" required></label>'
                    '<button type="submit">Store cleanup credential</button></form>'
                )
        else:
            content = f"<h1>{html.escape(self._source_name)} needs attention</h1>"
        if self._reconnect is not None or self._defer_credential_projection:
            if snapshot.state is SourceConnectionStateV1.AUTHORIZATION_READY:
                content = (
                    self._step(
                        "Saved credential awaits verification",
                        "Wait for Secret projection, then verify the saved credential. "
                        "Fresh provider verification, selection, canary and approval are required.",
                        "/verify-saved",
                        "Verify saved credential",
                        csrf_token,
                    )
                    + content
                )
            if self._reconnect is not None and snapshot.state in {
                SourceConnectionStateV1.ACTIVE,
                SourceConnectionStateV1.HEALTHY,
                SourceConnectionStateV1.ACTION_REQUIRED,
                SourceConnectionStateV1.DISCONNECTED,
            }:
                content += self._step(
                    "Reviewed reconnect",
                    "Remove exact managed subscriptions and retire this local generation. "
                    "A disabled successor must verify its credential and repeat "
                    "scope and canary review.",
                    "/reconnect",
                    "Start reviewed reconnect",
                    csrf_token,
                )
        if (
            self._source_key == "figma"
            and snapshot.state is SourceConnectionStateV1.ACTION_REQUIRED
        ):
            content = (
                "<p>If API quota caused this fence (HTTP 429), wait until the provider's "
                "Retry-After deadline before explicit reviewed recovery. Re-pasting the same "
                "token does not restore quota. A personal token covers only selected "
                "resources visible to its authorizing user. This generation remains fenced; "
                "no automatic retry or plan change is performed.</p>" + content
            )
        return self._document(f"{failure_html}{content}")

    def _credentials(self, csrf_token: str) -> str:
        controls = "".join(self._field(field) for field in self._fields)
        auxiliary = ""
        if self._auxiliary_credential_label is not None:
            assert self._auxiliary_credential_help_text is not None
            assert self._auxiliary_credential_help_url is not None
            auxiliary = (
                f"<p>{html.escape(self._auxiliary_credential_help_text)} "
                f'<a href="{html.escape(self._auxiliary_credential_help_url, quote=True)}" '
                'target="_blank" rel="noopener noreferrer">Open webhook instructions</a>.</p>'
                + (
                    "<p>Fyralis generates and separately stores this webhook credential.</p>"
                    if self._fixed_auxiliary_credential is not None
                    else (
                        f"<label>{html.escape(self._auxiliary_credential_label)}"
                        '<input name="auxiliary_credential" type="password" '
                        'autocomplete="new-password" required></label>'
                    )
                )
            )
        setup_artifact = (
            f'<p><a href="{html.escape(self._setup_artifact_url or "", quote=True)}" '
            f'target="_blank" rel="noopener noreferrer">'
            f"{html.escape(self._setup_artifact_label or '')}</a></p>"
            if self._setup_artifact_url is not None
            else ""
        )
        provider_setup = (
            f'<p><a href="{html.escape(self._provider_setup_url or "", quote=True)}" '
            'target="_blank" rel="noopener noreferrer">'
            f"{html.escape(self._provider_setup_label or '')}</a></p>"
            if self._provider_setup_url is not None
            else ""
        )
        credential = (
            "<p>Fyralis generated the customer-specific external ID. No AWS access key is "
            "requested or stored.</p>"
            if self._fixed_credential is not None
            else (
                f"<label>{html.escape(self._credential_label)}"
                '<input name="credential" type="password" '
                'autocomplete="new-password" required></label>'
            )
        )
        return (
            f"<h1>Connect {html.escape(self._source_name)}</h1>"
            '<section class="provider-setup-guide"><h2>1. Prepare provider access</h2><ol>'
            + "".join(
                f"<li>{html.escape(step)}</li>"
                for step in _PREPARATION.get(self._source_key, (self._credential_help_text,))
            )
            + "</ol>"
            f"<p>{html.escape(self._credential_help_text)} "
            f'<a href="{html.escape(self._credential_help_url, quote=True)}" '
            'target="_blank" rel="noopener noreferrer">Open official instructions</a>.</p>'
            + (
                f'<p class="scope-access">{html.escape(self._scope_access_notice)}</p>'
                if self._scope_access_notice
                else ""
            )
            + f"{setup_artifact}{provider_setup}</section>"
            "<h2>2. Save credentials and source details</h2>"
            "<p>Enter the values from the same provider account. Credentials are stored "
            "privately and are not filled back into this page.</p>"
            f'<form method="post" action="/sources/{self._source_key}/setup/credentials">'
            f"{self._hidden(csrf_token)}{controls}{auxiliary}"
            f"{credential}"
            "<h2>3. Verify authority</h2><p>The button saves these values and verifies provider "
            "access. It does not run a canary or activate ingestion. Review the returned "
            "resources before selecting scope.</p>"
            '<button type="submit">Verify authority and discover scope</button></form>'
        )

    def _selection(self, csrf_token: str) -> str:
        notice = (
            f'<p class="scope-access">{html.escape(self._scope_access_notice)}</p>'
            if self._scope_access_notice
            else ""
        )
        controls = "".join(
            '<label class="resource"><input type="checkbox" name="resource_id" '
            f'value="{html.escape(scope.scope_id, quote=True)}">{html.escape(scope.label)}</label>'
            for scope in self._bridge.discovered_scopes
        )
        return (
            f"<h1>Select {html.escape(self._source_name)} scope</h1>"
            f"{notice}"
            f'<form method="post" action="/sources/{self._source_key}/setup/selection">'
            f"{self._hidden(csrf_token)}{controls}"
            '<button type="submit">Save explicit scope</button></form>'
        )

    def _step(self, title: str, description: str, action: str, label: str, csrf_token: str) -> str:
        return (
            f"<h1>{html.escape(title)}</h1><p>{html.escape(description)}</p>"
            f'<form method="post" action="/sources/{self._source_key}/setup{action}">'
            f'{self._hidden(csrf_token)}<button type="submit">{html.escape(label)}</button></form>'
        )

    def _hidden(self, csrf_token: str) -> str:
        return (
            f'<input type="hidden" name="csrf_token" value="{html.escape(csrf_token, quote=True)}">'
            f'<input type="hidden" name="generation" value="{self._generation}">'
        )

    @staticmethod
    def _field(field: MachineCredentialFieldV1) -> str:
        required = " required" if field.required else ""
        if field.input_type == "checkbox":
            return (
                '<label class="confirmation"><input '
                f'name="{html.escape(field.name, quote=True)}" type="checkbox" value="yes"'
                f"{required}> {html.escape(field.label)}</label>"
            )
        if field.options:
            options = "".join(
                f'<option value="{html.escape(value, quote=True)}">{html.escape(label)}</option>'
                for value, label in field.options
            )
            return (
                f"<label>{html.escape(field.label)}"
                f'<select name="{html.escape(field.name, quote=True)}"{required}>'
                f"{options}</select></label>"
            )
        return (
            f"<label>{html.escape(field.label)}"
            f'<input name="{html.escape(field.name, quote=True)}" '
            f'type="{field.input_type}" '
            f'placeholder="{html.escape(field.placeholder, quote=True)}"{required}>'
            "</label>"
        )

    def _document(self, content: str) -> str:
        return (
            '<!doctype html><html><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>Fyralis — {html.escape(self._source_name)} setup</title></head><body>"
            f'<p><a href="/sources/{self._source_key}">'
            f"Back to {html.escape(self._source_name)}</a></p>"
            f"{content}</body></html>"
        )

    @staticmethod
    def _required(form: Mapping[str, list[str]], name: str, label: str) -> str:
        values = form.get(name, [])
        if len(values) != 1 or not values[0].strip():
            raise _RequiredSetupField(label)
        return values[0]

    @staticmethod
    def _form(body: bytes) -> dict[str, list[str]]:
        if len(body) > _MAX_FORM_BYTES:
            raise ValueError("source setup form exceeded byte bound")
        return parse_qs(
            body.decode(), keep_blank_values=False, strict_parsing=True, max_num_fields=64
        )

    @staticmethod
    def _one(form: Mapping[str, list[str]], name: str) -> str:
        values = form.get(name)
        if values is None or len(values) != 1 or not values[0]:
            raise ValueError(f"source setup field {name} is invalid")
        return values[0]

    @staticmethod
    def _optional(form: Mapping[str, list[str]], name: str) -> str:
        values = form.get(name, [""])
        if len(values) != 1:
            raise ValueError(f"source setup field {name} is invalid")
        return values[0]

    @staticmethod
    def _html(status: int, value: str) -> SourceOnboardingAdminHttpResponse:
        return SourceOnboardingAdminHttpResponse(
            status, {"Content-Type": "text/html; charset=utf-8"}, value.encode()
        )

    @staticmethod
    def _text(status: int, value: str) -> SourceOnboardingAdminHttpResponse:
        return SourceOnboardingAdminHttpResponse(
            status, {"Content-Type": "text/plain; charset=utf-8"}, value.encode()
        )

    @staticmethod
    def _redirect(location: str) -> SourceOnboardingAdminHttpResponse:
        return SourceOnboardingAdminHttpResponse(303, {"Location": location}, b"")


__all__ = ["MachineCredentialSourceOnboardingHttpApp"]
