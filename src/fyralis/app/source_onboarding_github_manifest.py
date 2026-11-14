"""Guided GitHub App Manifest acquisition for administrator onboarding."""

from __future__ import annotations

import json
import re
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from types import MappingProxyType
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, OpenerDirector, ProxyHandler, Request, build_opener

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from pydantic import SecretStr

from fyralis.app.source_oauth_state import (
    SourceOAuthStateError,
    SourceOAuthStateStoreV1,
)
from fyralis.connectors.github import GitHubAccountTypeV1, GitHubCapabilityV1
from fyralis.foundation import Clock, SystemClock

_ORGANIZATION_LOGIN = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")
_MAX_RESPONSE_BYTES = 1_048_576
_PERMISSION_BY_CAPABILITY = MappingProxyType(
    {
        GitHubCapabilityV1.ACTIONS: "actions",
        GitHubCapabilityV1.CHECKS: "checks",
        GitHubCapabilityV1.CONTENTS: "contents",
        GitHubCapabilityV1.DEPLOYMENTS: "deployments",
        GitHubCapabilityV1.ISSUES: "issues",
        GitHubCapabilityV1.MEMBERS: "members",
        GitHubCapabilityV1.METADATA: "metadata",
        GitHubCapabilityV1.PULL_REQUESTS: "pull_requests",
        GitHubCapabilityV1.STATUSES: "statuses",
    }
)
_EVENTS = (
    "issue_comment",
    "issues",
    "pull_request",
    "pull_request_review",
    "pull_request_review_comment",
    "push",
    "repository",
)


class GitHubAppManifestError(RuntimeError):
    """Secret-safe GitHub App Manifest acquisition failure."""


@dataclass(frozen=True, slots=True)
class GitHubAppManifestStartV1:
    registration_url: str
    state: str
    manifest_json: str


@dataclass(frozen=True, slots=True)
class GitHubAppManifestGrantV1:
    github_app_id: int
    app_slug: str
    app_html_url: str
    owner_id: int
    owner_login: str
    owner_type: GitHubAccountTypeV1
    private_key: SecretStr
    webhook_secret: SecretStr


class _NoRedirects(HTTPRedirectHandler):
    def redirect_request(
        self,
        req: Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> None:
        return None


class GitHubAppManifestCoordinatorV1:
    """Create one customer-owned GitHub App without asking for generated credentials."""

    def __init__(
        self,
        *,
        public_base_url: str,
        app_name: str,
        enabled_capabilities: tuple[GitHubCapabilityV1, ...],
        states: SourceOAuthStateStoreV1,
        clock: Clock | None = None,
        token_factory: Callable[[], str] | None = None,
        opener: OpenerDirector | Any | None = None,
        github_origin: str = "https://github.com",
        api_origin: str = "https://api.github.com",
        state_ttl: timedelta = timedelta(minutes=55),
        request_timeout_seconds: float = 30,
    ) -> None:
        public_origin = self._exact_https_origin(public_base_url)
        github_web_origin = self._exact_https_origin(github_origin)
        github_api_origin = self._exact_https_origin(api_origin)
        if (
            not app_name.strip()
            or len(app_name) > 100
            or not enabled_capabilities
            or len(enabled_capabilities) != len(set(enabled_capabilities))
            or GitHubCapabilityV1.METADATA not in enabled_capabilities
            or not timedelta(minutes=1) <= state_ttl <= timedelta(hours=1)
            or request_timeout_seconds <= 0
        ):
            raise ValueError("GitHub App Manifest settings are invalid")
        self._public_base_url = public_origin
        self._app_name = app_name.strip()
        self._capabilities = tuple(sorted(enabled_capabilities, key=lambda item: item.value))
        self._states = states
        self._clock = clock or SystemClock()
        self._token_factory = token_factory or (lambda: secrets.token_urlsafe(32))
        self._github_origin = github_web_origin
        self._api_origin = github_api_origin
        self._state_ttl = state_ttl
        self._timeout = request_timeout_seconds
        self._opener = opener or build_opener(ProxyHandler({}), _NoRedirects())

    @property
    def redirect_url(self) -> str:
        return f"{self._public_base_url}/sources/github/setup/manifest/callback"

    def begin(self, *, organization_login: str | None) -> GitHubAppManifestStartV1:
        if organization_login is not None and _ORGANIZATION_LOGIN.fullmatch(
            organization_login
        ) is None:
            raise GitHubAppManifestError("GitHub organization login is invalid")
        state = self._token_factory()
        if type(state) is not str or not state or len(state) > 1024:
            raise GitHubAppManifestError("could not issue GitHub App Manifest state")
        try:
            self._states.issue(state, expires_at=self._clock.now() + self._state_ttl)
        except SourceOAuthStateError as error:
            raise GitHubAppManifestError(
                "could not issue unique GitHub App Manifest state"
            ) from error
        manifest = {
            "default_events": list(_EVENTS),
            "default_permissions": self._permissions(),
            "hook_attributes": {
                "active": True,
                "url": f"{self._public_base_url}/webhooks/github",
            },
            "name": self._app_name,
            "public": False,
            "redirect_url": self.redirect_url,
            "url": self._public_base_url,
        }
        if organization_login is None:
            registration_url = f"{self._github_origin}/settings/apps/new"
        else:
            registration_url = (
                f"{self._github_origin}/organizations/"
                f"{quote(organization_login, safe='')}/settings/apps/new"
            )
        return GitHubAppManifestStartV1(
            registration_url=registration_url,
            state=state,
            manifest_json=json.dumps(
                manifest, ensure_ascii=True, sort_keys=True, separators=(",", ":")
            ),
        )

    def complete(self, *, state: str, code: str) -> GitHubAppManifestGrantV1:
        try:
            self._states.consume(state, now=self._clock.now())
        except SourceOAuthStateError as error:
            raise GitHubAppManifestError(
                "GitHub App Manifest state is invalid or already used"
            ) from error
        if not code or len(code) > 4096:
            raise GitHubAppManifestError("GitHub returned an invalid manifest code")
        request = Request(
            f"{self._api_origin}/app-manifests/{quote(code, safe='')}/conversions",
            data=b"",
            method="POST",
            headers={
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )
        try:
            with self._opener.open(request, timeout=self._timeout) as response:
                status = getattr(response, "status", None)
                if status is None:
                    status = response.getcode()
                raw = response.read(_MAX_RESPONSE_BYTES + 1)
        except HTTPError as error:
            raise GitHubAppManifestError(
                f"GitHub App Manifest conversion failed (HTTP {error.code})"
            ) from error
        except (TimeoutError, URLError) as error:
            raise GitHubAppManifestError(
                "GitHub App Manifest conversion transport failed"
            ) from error
        if status != 201:
            raise GitHubAppManifestError(
                f"GitHub App Manifest conversion failed (HTTP {status})"
            )
        if type(raw) is not bytes or len(raw) > _MAX_RESPONSE_BYTES:
            raise GitHubAppManifestError("GitHub App Manifest response exceeded byte bound")
        payload = self._closed_json(raw)
        permissions = payload.get("permissions")
        events = payload.get("events")
        if permissions != self._permissions() or (
            type(events) is not list
            or any(type(item) is not str for item in events)
            or tuple(sorted(events)) != _EVENTS
        ):
            raise GitHubAppManifestError(
                "GitHub App permissions or event subscriptions differ from the reviewed manifest"
            )
        owner = payload.get("owner")
        if type(owner) is not dict:
            raise GitHubAppManifestError("GitHub returned malformed app ownership")
        app_id = self._positive_integer(payload.get("id"), "app identity")
        owner_id = self._positive_integer(owner.get("id"), "owner identity")
        owner_login = self._string(owner.get("login"), "owner login", maximum=512)
        owner_type_raw = self._string(owner.get("type"), "owner type", maximum=32)
        try:
            owner_type = GitHubAccountTypeV1(owner_type_raw.casefold())
        except ValueError as error:
            raise GitHubAppManifestError("GitHub returned unsupported app ownership") from error
        private_key = self._string(payload.get("pem"), "private key", maximum=65_536)
        webhook_secret = self._string(
            payload.get("webhook_secret"), "webhook secret", maximum=65_536
        )
        try:
            parsed_key = serialization.load_pem_private_key(
                private_key.encode(), password=None
            )
        except (TypeError, ValueError) as error:
            raise GitHubAppManifestError("GitHub returned malformed app private key") from error
        if not isinstance(parsed_key, rsa.RSAPrivateKey):
            raise GitHubAppManifestError("GitHub returned malformed app private key")
        return GitHubAppManifestGrantV1(
            github_app_id=app_id,
            app_slug=self._string(payload.get("slug"), "app slug", maximum=512),
            app_html_url=self._app_url(payload.get("html_url")),
            owner_id=owner_id,
            owner_login=owner_login,
            owner_type=owner_type,
            private_key=SecretStr(private_key),
            webhook_secret=SecretStr(webhook_secret),
        )

    def deny(self, *, state: str) -> None:
        try:
            self._states.consume(state, now=self._clock.now())
        except SourceOAuthStateError as error:
            raise GitHubAppManifestError(
                "GitHub App Manifest state is invalid or already used"
            ) from error
        raise GitHubAppManifestError("GitHub App creation was cancelled")

    def _permissions(self) -> dict[str, str]:
        return {
            _PERMISSION_BY_CAPABILITY[capability]: "read"
            for capability in self._capabilities
        }

    @staticmethod
    def _closed_json(raw: bytes) -> dict[str, object]:
        def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
            value: dict[str, object] = {}
            for name, item in pairs:
                if name in value:
                    raise ValueError("duplicate JSON field")
                value[name] = item
            return value

        try:
            value = json.loads(raw, object_pairs_hook=reject_duplicates)
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
            raise GitHubAppManifestError("GitHub returned malformed manifest JSON") from error
        if type(value) is not dict:
            raise GitHubAppManifestError("GitHub returned malformed manifest JSON")
        return value

    @staticmethod
    def _positive_integer(value: object, label: str) -> int:
        if type(value) is not int or value < 1:
            raise GitHubAppManifestError(f"GitHub returned malformed {label}")
        return value

    @staticmethod
    def _string(value: object, label: str, *, maximum: int) -> str:
        if type(value) is not str or not value.strip() or len(value.encode()) > maximum:
            raise GitHubAppManifestError(f"GitHub returned malformed {label}")
        return value

    def _app_url(self, value: object) -> str:
        if (
            type(value) is not str
            or not value.startswith(f"{self._github_origin}/apps/")
            or len(value) > 4096
        ):
            raise GitHubAppManifestError("GitHub returned malformed app URL")
        return value

    @staticmethod
    def _exact_https_origin(value: str) -> str:
        parsed = urlsplit(value)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("GitHub App Manifest origin is invalid")
        _ = parsed.port
        return value.rstrip("/")


__all__ = [
    "GitHubAppManifestCoordinatorV1",
    "GitHubAppManifestError",
    "GitHubAppManifestGrantV1",
    "GitHubAppManifestStartV1",
]
