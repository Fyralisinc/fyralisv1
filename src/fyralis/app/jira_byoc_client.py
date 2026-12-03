"""BYOC-only Jira OAuth adapter: access leases and grant references, never publisher secrets."""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import ssl
from collections.abc import Callable
from datetime import timedelta
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, HTTPSHandler, ProxyHandler, Request, build_opener

from pydantic import SecretStr

from fyralis.app.jira_byoc_types import JiraBrokerAccessV1, JiraByocBrokerConfigV1
from fyralis.app.source_oauth_credential_manager import SourceOAuthCredentialRefreshTransientError
from fyralis.app.source_oauth_state import SourceOAuthStateError, SourceOAuthStateStoreV1
from fyralis.app.source_onboarding_jira_oauth import (
    JiraOAuthError,
    JiraOAuthGrantV1,
    JiraOAuthSiteV1,
)
from fyralis.foundation import Clock, SystemClock


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        return None


class JiraBrokerOAuthCoordinatorV1:
    def __init__(
        self,
        *,
        configuration: JiraByocBrokerConfigV1,
        credential: Callable[[], str],
        tenant_id: str,
        connector_id: str,
        generation: int,
        origin: str,
        states: SourceOAuthStateStoreV1,
        clock: Clock | None = None,
    ) -> None:
        self._config, self._credential = configuration, credential
        self._tenant, self._connector, self._generation = tenant_id, connector_id, generation
        self._origin, self._states, self._clock = origin.rstrip("/"), states, clock or SystemClock()
        context = (
            ssl.create_default_context(cafile=str(configuration.ca_certificate_path))
            if configuration.ca_certificate_path is not None
            else ssl.create_default_context()
        )
        self._opener = build_opener(ProxyHandler({}), _NoRedirect(), HTTPSHandler(context=context))

    def _verifier(self, state: str) -> str:
        material = (
            f"jira-byoc-v1:{self._tenant}:{self._connector}:"
            f"{self._generation}:{self._origin}:{state}"
        )
        return hmac.new(self._credential().encode(), material.encode(), hashlib.sha256).hexdigest()

    def begin(self) -> str:
        state = secrets.token_urlsafe(32)
        self._states.issue(state, expires_at=self._clock.now() + timedelta(minutes=10))
        result = self._request(
            "begin",
            {
                "generation": self._generation,
                "return_state": state,
                "challenge": hashlib.sha256(self._verifier(state).encode()).hexdigest(),
            },
        )
        url = result.get("authorization_url")
        if (
            not isinstance(url, str)
            or urlsplit(url).scheme != "https"
            or urlsplit(url).hostname != "auth.atlassian.com"
        ):
            raise JiraOAuthError("Jira authorization service returned an invalid provider URL")
        return url

    def _consume(self, state: str) -> None:
        try:
            self._states.consume(state, now=self._clock.now())
        except SourceOAuthStateError:
            raise JiraOAuthError(
                "Jira authorization state is invalid; start fresh authorization"
            ) from None

    def deny(self, *, state: str) -> None:
        self._consume(state)
        raise JiraOAuthError("Jira authorization was denied")

    def complete(self, *, state: str, code: str) -> JiraOAuthGrantV1:
        self._consume(state)
        lease = self._lease(
            self._request(
                "redeem",
                {"generation": self._generation, "code": code, "verifier": self._verifier(state)},
            )
        )
        return JiraOAuthGrantV1(token_bundle=lease.encoded(), sites=self._sites(lease))

    def _lease(
        self, payload: dict[str, object], *, allow_expired: bool = False
    ) -> JiraBrokerAccessV1:
        try:
            lease = JiraBrokerAccessV1.model_validate_json(json.dumps(payload))
        except ValueError:
            raise JiraOAuthError(
                "Jira authorization service returned invalid credentials"
            ) from None
        if (
            lease.tenant_id,
            lease.connector_installation_id,
            lease.deployment_id,
            lease.installation_generation,
        ) != (
            self._tenant,
            self._connector,
            self._config.deployment_id,
            self._generation,
        ) or (not allow_expired and lease.expires_at <= self._clock.now().timestamp()):
            raise JiraOAuthError("Jira access credential binding is stale or invalid")
        return lease

    def _sites(self, lease: JiraBrokerAccessV1) -> tuple[JiraOAuthSiteV1, ...]:
        return tuple(JiraOAuthSiteV1(s.cloud_id, s.name, s.site_url) for s in lease.sites)

    def discover_sites(self, token_bundle: SecretStr) -> tuple[JiraOAuthSiteV1, ...]:
        lease = self._lease(json.loads(token_bundle.get_secret_value()))
        current = self._lease(
            self._request(
                "token",
                {
                    "generation": self._generation,
                    "grant_id": lease.grant_id,
                    "known_revision": lease.revision,
                    "force_refresh": False,
                },
            )
        )
        return self._sites(current)

    def refresh(self, token_bundle: SecretStr) -> SecretStr:
        # An expired mounted access token may still identify a refreshable broker grant.
        payload = json.loads(token_bundle.get_secret_value())
        lease = self._lease(payload, allow_expired=True)
        return self._lease(
            self._request(
                "token",
                {
                    "generation": self._generation,
                    "grant_id": lease.grant_id,
                    "known_revision": lease.revision,
                    "force_refresh": True,
                },
            )
        ).encoded()

    def retire(self) -> None:
        self._request("retire", {"generation": self._generation})

    def _request(self, action: str, payload: dict[str, object]) -> dict[str, object]:
        secret = self._credential()
        if (
            len(secret) < 32
            or len(secret) > 4096
            or any(ord(c) < 33 or ord(c) > 126 for c in secret)
        ):
            raise JiraOAuthError("Jira deployment enrollment credential is unavailable")
        request = Request(
            self._config.base_url + "/v1/jira/" + action,
            data=json.dumps(payload).encode(),
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "Authorization": "Bearer " + secret,
                "X-Fyralis-Deployment": self._config.deployment_id,
            },
        )
        try:
            with self._opener.open(request, timeout=30) as response:
                raw = response.read(65537)
        except HTTPError as error:
            if error.code in {409, 429, 500, 502, 503, 504}:
                raise SourceOAuthCredentialRefreshTransientError(
                    "Jira authorization service temporarily unavailable"
                ) from None
            raise JiraOAuthError(
                "Jira authorization service requires fresh authorization or enrollment correction"
            ) from None
        except (OSError, URLError, TimeoutError):
            raise SourceOAuthCredentialRefreshTransientError(
                "Jira authorization service transport unavailable"
            ) from None
        try:
            if len(raw) > 65536:
                raise ValueError
            value = json.loads(raw)
            if not isinstance(value, dict):
                raise ValueError
            return value
        except (ValueError, TypeError):
            raise JiraOAuthError("Jira authorization service response invalid") from None
