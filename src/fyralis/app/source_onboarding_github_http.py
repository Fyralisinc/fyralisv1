"""GitHub App setup flow mounted behind the authenticated Sources hub."""

from __future__ import annotations

import html
import secrets
from collections.abc import Callable, Mapping
from typing import Protocol
from urllib.parse import parse_qs, urlsplit

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
)
from fyralis.app.source_onboarding import TrialOnboardingError
from fyralis.app.source_onboarding_admin_http import SourceOnboardingAdminHttpResponse
from fyralis.app.source_onboarding_credential_custody import SourceCredentialProjectionPendingError
from fyralis.app.source_onboarding_github import GitHubOnboardingInventoryV1
from fyralis.app.source_onboarding_github_manifest import (
    GitHubAppManifestStartV1,
    GitHubAppRegistrationContextV1,
)
from fyralis.connectors import GitHubInstallationAuthorityV1
from fyralis.connectors.github.errors import GitHubAcquisitionError

_FORM = "application/x-www-form-urlencoded"
_MAX_FORM_BYTES = 131_072


class GitHubOnboardingController(Protocol):
    lifecycle: SourceConnectionLifecycleV1

    @property
    def inventory(self) -> GitHubOnboardingInventoryV1 | None: ...

    @property
    def can_disconnect(self) -> bool: ...

    @property
    def can_recover(self) -> bool: ...

    def connect(self, *, installation_generation: int) -> tuple[int, ...]: ...

    def recover(self, *, installation_generation: int) -> None: ...

    def select_repositories(
        self, *, installation_generation: int, repository_ids: tuple[int, ...]
    ) -> tuple[int, ...]: ...

    def run_canary(self, *, installation_generation: int) -> int: ...

    def mark_ready(self, *, installation_generation: int) -> None: ...

    def activate(self, *, installation_generation: int) -> GitHubInstallationAuthorityV1: ...

    def disconnect(self, *, installation_generation: int) -> None: ...


class GitHubManifestSetup(Protocol):
    @property
    def registration_context(self) -> GitHubAppRegistrationContextV1 | None: ...

    def begin_manifest(self, *, organization_login: str | None) -> GitHubAppManifestStartV1: ...

    def complete_manifest(self, *, state: str, code: str) -> None: ...

    def deny_manifest(self, *, state: str) -> None: ...


class GitHubSourceOnboardingHttpApp:
    def __init__(
        self,
        bridge: GitHubOnboardingController,
        *,
        installation_generation: int,
        origin: str | None = None,
        manifest_setup: GitHubManifestSetup | None = None,
        reconnect: Callable[[], None] | None = None,
    ) -> None:
        self._bridge = bridge
        self._generation = installation_generation
        self._origin = origin.rstrip("/") if origin is not None else None
        self._manifest = manifest_setup
        self._reconnect = reconnect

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
        parsed = urlsplit(path)
        if method.upper() == "GET" and parsed.path == "/":
            return self._html(200, self._page(csrf_token))
        if method.upper() == "GET" and parsed.path == "/manifest/callback":
            return self._manifest_callback(parsed.query)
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
            if parsed.path == "/manifest":
                return self._manifest_form(form)
            self._apply(parsed.path, form)
        except (GitHubAcquisitionError, SourceCredentialProjectionPendingError) as error:
            return self._html(400, self._page(csrf_token, failure=str(error)))
        except (TrialOnboardingError, RuntimeError, TypeError, ValueError, PermissionError):
            return self._html(400, self._page(csrf_token, failure="GitHub setup failed safely."))
        return self._redirect("/sources/github/setup")

    def _manifest_form(self, form: Mapping[str, list[str]]) -> SourceOnboardingAdminHttpResponse:
        setup = self._manifest
        if setup is None:
            raise ValueError("manifest setup unavailable")
        owner_kind = self._one(form, "owner_kind")
        if owner_kind == "personal":
            self._exact_fields(form, {"csrf_token", "generation", "owner_kind"})
            organization_login = None
        elif owner_kind == "organization":
            self._exact_fields(
                form,
                {"csrf_token", "generation", "owner_kind", "organization_login"},
            )
            organization_login = self._one(form, "organization_login")
        else:
            raise ValueError("invalid GitHub App owner")
        start = setup.begin_manifest(organization_login=organization_login)
        page = self._document(
            "<h1>Create the reviewed GitHub App</h1>"
            "<p>GitHub will prefill the private read-only App, webhook URL, permissions and "
            "events. Review them, choose a unique App name if GitHub requires it, then create "
            "the App.</p>"
            f'<form method="post" action="{html.escape(start.registration_url, quote=True)}">'
            f'<input type="hidden" name="state" value="{html.escape(start.state, quote=True)}">'
            '<input type="hidden" name="manifest" value="'
            f'{html.escape(start.manifest_json, quote=True)}">'
            "<button>Create App on GitHub</button></form>"
        )
        response = self._html(200, page)
        response.headers["X-Fyralis-Form-Action"] = "https://github.com"
        return response

    def _manifest_callback(self, query: str) -> SourceOnboardingAdminHttpResponse:
        setup = self._manifest
        if setup is None:
            return self._text(404, "GitHub manifest callback not found\n")
        try:
            values = parse_qs(query, keep_blank_values=False, strict_parsing=True)
            state = self._one(values, "state")
            if set(values) == {"state", "code"}:
                setup.complete_manifest(state=state, code=self._one(values, "code"))
            elif set(values) <= {"state", "error", "error_description"} and "error" in values:
                setup.deny_manifest(state=state)
            else:
                raise ValueError("invalid GitHub manifest callback")
        except (TrialOnboardingError, RuntimeError, TypeError, ValueError, PermissionError):
            return self._html(400, self._page("", failure="GitHub App creation failed safely."))
        return self._redirect("/sources/github/setup")

    def _apply(self, path: str, form: Mapping[str, list[str]]) -> None:
        if path == "/reconnect":
            self._exact_fields(form, {"csrf_token", "generation"})
            if self._reconnect is None:
                raise ValueError("GitHub reconnect is unavailable")
            self._reconnect()
        elif path == "/connect":
            self._exact_fields(form, {"csrf_token", "generation"})
            self._bridge.connect(installation_generation=self._generation)
        elif path == "/recover":
            self._exact_fields(form, {"csrf_token", "generation"})
            self._bridge.recover(installation_generation=self._generation)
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
            context = None if self._manifest is None else self._manifest.registration_context
            if self._manifest is not None and context is None:
                content = (
                    "<h1>Create a private GitHub App</h1>"
                    "<p>A company administrator should own this App. Organization ownership is "
                    "recommended; GitHub's Manifest flow does not support enterprise-owned "
                    "Apps.</p>"
                    '<form method="post" action="/sources/github/setup/manifest">'
                    f"{self._hidden(csrf)}"
                    '<label>App owner<select name="owner_kind">'
                    '<option value="organization">Organization</option>'
                    '<option value="personal">My GitHub account</option></select></label>'
                    "<label>Organization login (required for organization ownership)"
                    '<input name="organization_login" autocomplete="off"></label>'
                    "<button>Review App configuration on GitHub</button></form>"
                )
            else:
                install = ""
                if context is not None:
                    install_url = f"{context.app_html_url}/installations/new"
                    install = (
                        f'<p><a href="{html.escape(install_url, quote=True)}" target="_blank" '
                        'rel="noopener noreferrer">Install the App and choose repositories on '
                        "GitHub</a>.</p>"
                    )
                content = install + self._step(
                    "Verify GitHub installation",
                    "Install the private read-only App for the reviewed owner, choose selected "
                    "repositories, then let Fyralis derive the installation and repository IDs.",
                    "/connect",
                    "I installed the App — verify",
                    csrf,
                )
            content += (
                '<p><a href="https://docs.github.com/en/apps/sharing-github-apps/'
                'registering-a-github-app-from-a-manifest" target="_blank" '
                'rel="noopener noreferrer">GitHub App Manifest documentation</a> · '
                '<a href="https://docs.github.com/en/apps/using-github-apps/'
                'installing-your-own-github-app" target="_blank" rel="noopener noreferrer">'
                "Installation documentation</a>.</p>"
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
                "Capture and validate a bounded page of open issues and pull requests from "
                "the first selected repository while disabled. This sample does not establish "
                "complete repository history.",
                "/canary",
                "Run bounded canary",
                csrf,
            )
        elif snapshot.state is SourceConnectionStateV1.CANARY_PASSED:
            content = self._step(
                "GitHub canary passed",
                f"The disabled canary captured and validated {snapshot.canary_item_count} "
                "work item(s). Review the bounded sample before approval.",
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
                "<p>Fyralis can uninstall this exact GitHub App installation through the "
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
        elif snapshot.state is SourceConnectionStateV1.ACTION_REQUIRED and self._bridge.can_recover:
            content = self._step(
                "GitHub needs verification",
                "Acquisition and webhook ingress are fenced. Verify the current App, permissions "
                "and reviewed repositories, then run a fresh bounded canary "
                "and approve activation. "
                "Changed installations require successor reconnect.",
                "/recover",
                "Verify existing installation for recovery",
                csrf,
            )
            if self._bridge.can_disconnect:
                content += self._step(
                    "Disconnect instead",
                    "Uninstall the exact reviewed installation and retire credentials.",
                    "/disconnect",
                    "Retry GitHub uninstall",
                    csrf,
                )
        elif snapshot.state is SourceConnectionStateV1.ACTION_REQUIRED:
            content = self._step(
                "GitHub cleanup needs attention",
                "This state cannot resume the previous scope. Finish the exact installation "
                "uninstall and credential retirement before successor reconnect.",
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
            if self._reconnect is not None:
                content += self._step(
                    "Reconnect GitHub",
                    "Create a new disabled generation, authorize a new private App, select "
                    "repositories and approve a fresh work sample.",
                    "/reconnect",
                    "Start a new GitHub connection",
                    csrf,
                )
        else:
            content = "<h1>GitHub needs attention</h1><p>Review it from the Sources hub.</p>"
        if snapshot.selected_scope_ids:
            content += (
                "<h2>Code coverage</h2><p>When code indexing is enabled, regular files larger "
                "than 1,000,000 bytes retain metadata only: path, Git SHA, size and exclusion "
                "reason. Other file content remains subject to response and total-inventory "
                "limits. A completed bounded snapshot does not mean every repository file "
                "was indexed.</p><p><a href=\"https://docs.github.com/en/rest/git/blobs"
                "?apiVersion=2022-11-28#get-a-blob\">GitHub file access documentation</a>.</p>"
            )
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
