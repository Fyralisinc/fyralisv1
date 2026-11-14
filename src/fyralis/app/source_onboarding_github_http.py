"""GitHub App setup flow mounted behind the authenticated Sources hub."""

from __future__ import annotations

import html
import secrets
from collections.abc import Mapping
from urllib.parse import parse_qs

from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_onboarding import TrialOnboardingError
from fyralis.app.source_onboarding_admin_http import SourceOnboardingAdminHttpResponse
from fyralis.app.source_onboarding_github import GitHubSourceOnboardingBridgeV1

_FORM = "application/x-www-form-urlencoded"
_MAX_FORM_BYTES = 131_072


class GitHubSourceOnboardingHttpApp:
    def __init__(
        self,
        bridge: GitHubSourceOnboardingBridgeV1,
        *,
        installation_generation: int,
        origin: str | None = None,
    ) -> None:
        self._bridge = bridge
        self._generation = installation_generation
        self._origin = origin.rstrip("/") if origin is not None else None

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
        if method.upper() == "GET" and path == "/":
            return self._html(200, self._page(csrf_token))
        if method.upper() != "POST":
            return self._text(404, "source setup route not found\n")
        if self._origin is not None and headers.get("origin") != self._origin:
            return self._text(403, "request origin rejected\n")
        if headers.get("content-type", "").partition(";")[0].strip().lower() != _FORM:
            return self._text(415, "form content type required\n")
        try:
            form = self._form(body)
            if not secrets.compare_digest(self._one(form, "csrf_token"), csrf_token):
                return self._text(403, "csrf token required\n")
            if int(self._one(form, "generation")) != self._generation:
                raise ValueError("stale generation")
            self._apply(path, form)
        except (TrialOnboardingError, TypeError, ValueError, PermissionError):
            return self._html(400, self._page(csrf_token, failure="GitHub setup failed safely."))
        return self._redirect("/sources/github/setup")

    def _apply(self, path: str, form: Mapping[str, list[str]]) -> None:
        if path == "/connect":
            self._exact_fields(form, {"csrf_token", "generation"})
            self._bridge.connect(installation_generation=self._generation)
        elif path == "/selection":
            self._exact_fields(form, {"csrf_token", "generation", "repository_id"})
            values = form.get("repository_id", [])
            self._bridge.select_repositories(
                installation_generation=self._generation,
                repository_ids=tuple(int(value) for value in values),
            )
        elif path == "/canary":
            self._exact_fields(form, {"csrf_token", "generation"})
            self._bridge.run_canary(installation_generation=self._generation)
        elif path == "/ready":
            self._exact_fields(form, {"csrf_token", "generation"})
            self._bridge.mark_ready(installation_generation=self._generation)
        elif path == "/activate":
            self._exact_fields(form, {"csrf_token", "generation"})
            self._bridge.activate(installation_generation=self._generation)
        elif path == "/disconnect":
            self._exact_fields(form, {"csrf_token", "generation"})
            self._bridge.disconnect(installation_generation=self._generation)
        else:
            raise ValueError("unsupported action")

    def _page(self, csrf: str, *, failure: str | None = None) -> str:
        snapshot = self._bridge.lifecycle.snapshot
        error = f'<p class="error">{html.escape(failure)}</p>' if failure else ""
        if snapshot.state in {
            SourceConnectionStateV1.SETUP,
            SourceConnectionStateV1.AUTHORIZATION_READY,
        }:
            content = self._step(
                "Connect GitHub",
                "Install the configured read-only GitHub App first, then verify its exact "
                "account and repositories.",
                "/connect",
                "Verify GitHub App installation",
                csrf,
            )
            content += (
                '<p><a href="https://docs.github.com/en/apps/using-github-apps/'
                'installing-your-own-github-app" target="_blank" rel="noopener noreferrer">'
                "Open GitHub App installation instructions</a>.</p>"
            )
        elif snapshot.state is SourceConnectionStateV1.AUTHORITY_VERIFIED:
            inventory = self._bridge.inventory
            if inventory is None:
                raise ValueError("GitHub inventory is unavailable")
            choices = "".join(
                '<label class="resource"><input type="checkbox" name="repository_id" '
                f'value="{item.repository_id}"> {html.escape(item.full_name)}</label>'
                for item in inventory.repositories
            )
            content = (
                "<h1>Select GitHub repositories</h1>"
                '<form method="post" action="/sources/github/setup/selection">'
                f"{self._hidden(csrf)}{choices}"
                "<button>Save disabled repository scope</button></form>"
            )
        elif snapshot.state is SourceConnectionStateV1.SCOPE_SELECTED:
            content = self._step(
                "GitHub scope saved",
                "Run one bounded native repository canary while disabled.",
                "/canary",
                "Run bounded canary",
                csrf,
            )
        elif snapshot.state is SourceConnectionStateV1.CANARY_PASSED:
            content = self._step(
                "GitHub canary passed",
                f"The disabled canary returned {snapshot.canary_item_count} item(s).",
                "/ready",
                "Approve this result",
                csrf,
            )
        elif snapshot.state is SourceConnectionStateV1.READY:
            content = self._step(
                "GitHub is ready",
                "Activation enables only this reviewed installation generation and "
                "repository scope.",
                "/activate",
                "Activate GitHub",
                csrf,
            )
        elif snapshot.state in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}:
            content = (
                "<h1>GitHub connected</h1><p>Initial native acquisition may now run.</p>"
                '<p>Fyralis can uninstall this exact GitHub App installation through the '
                '<a href="https://docs.github.com/en/rest/apps/apps#delete-an-installation-for-'
                'the-authenticated-app" target="_blank" rel="noopener noreferrer">official '
                "GitHub API</a>. This revokes its repository access without deleting the "
                "customer-owned app registration.</p>"
                + (
                    self._step(
                        "Disconnect GitHub",
                        "Uninstall the reviewed account installation, permanently fence this "
                        "generation and retire its mounted private key and webhook secret.",
                        "/disconnect",
                        "Uninstall and disconnect GitHub",
                        csrf,
                    )
                    if self._bridge.can_disconnect
                    else ""
                )
            )
        elif snapshot.state is SourceConnectionStateV1.ACTION_REQUIRED:
            content = self._step(
                "GitHub cleanup needs attention",
                "Acquisition and webhook ingress are fenced. Retry the exact installation "
                "uninstall before local credential retirement.",
                "/disconnect",
                "Retry GitHub uninstall",
                csrf,
            )
        elif snapshot.state is SourceConnectionStateV1.DISCONNECTED:
            content = self._step(
                "GitHub disconnected",
                "This generation is permanently stopped. Repeat local credential retirement if "
                "needed; reconnect requires a separately reviewed successor generation.",
                "/disconnect",
                "Retire local credentials again",
                csrf,
            )
        else:
            content = "<h1>GitHub needs attention</h1><p>Review it from the Sources hub.</p>"
        return self._document(error + content)

    def _step(self, title: str, copy: str, action: str, label: str, csrf: str) -> str:
        return (
            f"<h1>{html.escape(title)}</h1><p>{html.escape(copy)}</p>"
            f'<form method="post" action="/sources/github/setup{action}">'
            f"{self._hidden(csrf)}<button>{html.escape(label)}</button></form>"
        )

    def _hidden(self, csrf: str) -> str:
        return (
            f'<input type="hidden" name="csrf_token" value="{html.escape(csrf, quote=True)}">'
            f'<input type="hidden" name="generation" value="{self._generation}">'
        )

    @staticmethod
    def _form(body: bytes) -> dict[str, list[str]]:
        if len(body) > _MAX_FORM_BYTES:
            raise ValueError("form too large")
        return parse_qs(
            body.decode(), keep_blank_values=False, strict_parsing=True, max_num_fields=600
        )

    @staticmethod
    def _one(form: Mapping[str, list[str]], name: str) -> str:
        values = form.get(name)
        if values is None or len(values) != 1 or not values[0]:
            raise ValueError("invalid field")
        return values[0]

    @staticmethod
    def _exact_fields(form: Mapping[str, list[str]], allowed: set[str]) -> None:
        if set(form) != allowed:
            raise ValueError("unexpected form fields")

    @staticmethod
    def _document(content: str) -> str:
        return (
            '<!doctype html><html><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            "<title>Fyralis — GitHub setup</title></head><body>"
            '<p><a href="/sources/github">Back to GitHub</a></p>' + content + "</body></html>"
        )

    @staticmethod
    def _html(status: int, value: str) -> SourceOnboardingAdminHttpResponse:
        return SourceOnboardingAdminHttpResponse(
            status=status, headers={"Content-Type": "text/html; charset=utf-8"}, body=value.encode()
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


__all__ = ["GitHubSourceOnboardingHttpApp"]
