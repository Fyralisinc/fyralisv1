"""Jira Cloud machine-credential setup mounted behind the shared Sources hub."""

from __future__ import annotations

import html
import secrets
from collections.abc import Mapping
from urllib.parse import parse_qs, urlsplit

from pydantic import SecretStr

from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_onboarding import TrialOnboardingError
from fyralis.app.source_onboarding_admin_http import SourceOnboardingAdminHttpResponse
from fyralis.app.source_onboarding_credential_custody import (
    SourceCredentialCustodyError,
    SourceCredentialProjectionPendingError,
)
from fyralis.app.source_onboarding_jira import JiraSourceOnboardingBridgeV1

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
    ) -> None:
        if type(installation_generation) is not int or installation_generation < 1:
            raise ValueError("Jira onboarding installation generation is invalid")
        self._bridge = bridge
        self._generation = installation_generation
        self._origin = origin.rstrip("/") if origin is not None else None

    @staticmethod
    def allows_unauthenticated(_method: str, _path: str) -> bool:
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
        parsed = urlsplit(path)
        if method == "GET" and parsed.path == "/" and not parsed.query:
            return self._html(200, self._page(csrf_token))
        if (
            method == "POST"
            and parsed.path
            in {
                "/credentials",
                "/selection",
                "/canary",
                "/ready",
                "/activate",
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
                "/credentials": common | {"site_url", "account_email", "api_token"},
                "/selection": common | {"resource_id"},
                "/canary": common,
                "/ready": common,
                "/activate": common,
            }[path]
            if set(form) != expected:
                raise ValueError("Jira source form fields are invalid")
            if not secrets.compare_digest(self._one(form, "csrf_token"), csrf_token):
                return self._text(403, "csrf token required\n")
            generation = int(self._one(form, "generation"))
            if generation != self._generation:
                raise ValueError("Jira source generation is stale")
            self._apply(path, form)
        except SourceCredentialProjectionPendingError:
            return self._html(
                400,
                self._page(
                    csrf_token,
                    failure=(
                        "The credential mount has not updated yet. Wait for the Secret projection, "
                        "then submit the same credential again. This installation remains disabled."
                    ),
                ),
            )
        except (
            SourceCredentialCustodyError,
            TrialOnboardingError,
            UnicodeDecodeError,
            ValueError,
        ):
            return self._html(
                400,
                self._page(csrf_token, failure="Jira setup failed safely."),
            )
        return self._redirect("/sources/jira/setup")

    def _apply(self, path: str, form: Mapping[str, list[str]]) -> None:
        if path == "/credentials":
            self._bridge.submit_credentials(
                installation_generation=self._generation,
                site_url=self._one(form, "site_url"),
                account_email=self._one(form, "account_email"),
                api_token=SecretStr(self._one(form, "api_token")),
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
            SourceConnectionStateV1.AUTHORIZATION_READY,
        }:
            content = self._credentials(csrf_token)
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
        }:
            content = "<h1>Jira connected</h1><p>Initial native acquisition may now run.</p>"
        else:
            content = "<h1>Jira needs attention</h1><p>Review it from the Sources hub.</p>"
        return self._document(f"{failure_html}{content}")

    def _credentials(self, csrf_token: str) -> str:
        retry = self._bridge.lifecycle.snapshot.state is SourceConnectionStateV1.AUTHORIZATION_READY
        explanation = (
            "The previous credential could not verify the Jira account. Replace it and retry."
            if retry
            else "Enter a read-only Jira Cloud API token. Fyralis stores it before verification."
        )
        return (
            "<h1>Connect Jira</h1>"
            f"<p>{html.escape(explanation)}</p>"
            '<form method="post" action="/sources/jira/setup/credentials">'
            f"{self._hidden(csrf_token)}"
            '<label>Jira site URL<input name="site_url" type="url" '
            'placeholder="https://company.atlassian.net" required></label>'
            '<label>Account email<input name="account_email" type="email" required></label>'
            '<label>API token<input name="api_token" type="password" '
            'autocomplete="new-password" required></label>'
            '<button type="submit">Verify and discover projects</button></form>'
        )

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
