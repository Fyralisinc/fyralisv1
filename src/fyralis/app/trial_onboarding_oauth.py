import base64
import json
import os
import secrets
import tempfile
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from pydantic import Field, SecretStr, field_validator

from fyralis.connectors import EnvironmentSecretReferenceV1, validate_trial_base_url
from fyralis.foundation import Clock, Contract, SystemClock

TrialOAuthProvider = Literal["slack", "notion"]
OAuthClientId = Annotated[str, Field(min_length=1, max_length=512, pattern=r"^[A-Za-z0-9._-]+$")]
OptionalWorkspaceId = Annotated[str, Field(min_length=1, max_length=1024)] | None

SLACK_TOKEN_VARIABLE = "FYRALIS_COMPANY_SLACK_USER_TOKEN"
NOTION_TOKEN_VARIABLE = "FYRALIS_COMPANY_NOTION_TOKEN"
SLACK_REQUIRED_USER_SCOPES = (
    "channels:history",
    "channels:read",
    "groups:history",
    "groups:read",
    "im:history",
    "im:read",
    "mpim:history",
    "mpim:read",
    "team:read",
    "users:read",
)


def slack_trial_manifest_v1(public_base_url: str) -> dict[str, object]:
    base_url = validate_trial_base_url(public_base_url)
    return {
        "display_information": {"name": "Fyralis Trial"},
        "oauth_config": {
            "redirect_urls": [f"{base_url}/oauth/slack/callback"],
            "scopes": {"user": list(SLACK_REQUIRED_USER_SCOPES)},
        },
        "settings": {
            "org_deploy_enabled": False,
            "socket_mode_enabled": False,
            "token_rotation_enabled": False,
        },
    }


class TrialOAuthError(Exception):
    """Safe onboarding failure; messages never contain credentials or provider bodies."""


class TrialOAuthSettingsV1(Contract):
    public_base_url: str
    slack_authorize_origin: str = "https://slack.com"
    slack_api_origin: str = "https://slack.com"
    slack_client_id: OAuthClientId
    slack_client_secret_reference: EnvironmentSecretReferenceV1
    expected_slack_workspace_id: OptionalWorkspaceId = None
    notion_authorize_origin: str = "https://api.notion.com"
    notion_api_origin: str = "https://api.notion.com"
    notion_client_id: OAuthClientId
    notion_client_secret_reference: EnvironmentSecretReferenceV1
    expected_notion_workspace_id: OptionalWorkspaceId = None
    state_ttl_seconds: int = 600

    @field_validator(
        "public_base_url",
        "slack_authorize_origin",
        "slack_api_origin",
        "notion_authorize_origin",
        "notion_api_origin",
    )
    @classmethod
    def validate_origin(cls, value: str) -> str:
        return validate_trial_base_url(value)

    @field_validator("state_ttl_seconds")
    @classmethod
    def validate_state_ttl(cls, value: int) -> int:
        if not 60 <= value <= 1800:
            raise ValueError("OAuth state TTL must be between 60 and 1800 seconds")
        return value


@dataclass(frozen=True)
class _OAuthState:
    provider: TrialOAuthProvider
    expires_at: datetime


class TrialOAuthStateStore:
    def __init__(
        self,
        *,
        clock: Clock | None = None,
        token_factory: Callable[[], str] | None = None,
    ) -> None:
        self._clock = clock or SystemClock()
        self._token_factory = token_factory or (lambda: secrets.token_urlsafe(32))
        self._states: dict[str, _OAuthState] = {}
        self._issued: set[str] = set()
        self._lock = threading.Lock()

    def issue(self, provider: TrialOAuthProvider, *, ttl: timedelta) -> str:
        token = self._token_factory()
        with self._lock:
            if not token or len(token) > 1024 or token in self._issued:
                raise TrialOAuthError("could not issue unique OAuth state")
            self._states[token] = _OAuthState(provider, self._clock.now() + ttl)
            self._issued.add(token)
        return token

    def consume(self, provider: TrialOAuthProvider, token: str) -> None:
        with self._lock:
            state = self._states.get(token)
            if state is None:
                raise TrialOAuthError("OAuth state is invalid or already used")
            if state.provider != provider:
                raise TrialOAuthError("OAuth state does not match provider")
            del self._states[token]
        if self._clock.now() >= state.expires_at:
            raise TrialOAuthError("OAuth state expired")


class TrialSecretStore:
    """Private, local token store for a disposable trial session."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.Lock()

    def put(self, variable_name: str, value: SecretStr) -> None:
        EnvironmentSecretReferenceV1(variable_name=variable_name)
        with self._lock:
            tokens = self._read_tokens()
            secret = value.get_secret_value()
            current = tokens.get(variable_name)
            if current is not None and current != secret:
                raise TrialOAuthError("secret store already contains a different token")
            tokens[variable_name] = secret
            self._write(tokens)

    def resolve(self, variable_name: str) -> SecretStr:
        with self._lock:
            token = self._read_tokens().get(variable_name)
        if token is None:
            raise TrialOAuthError("requested trial credential is not stored")
        return SecretStr(token)

    def _read_tokens(self) -> dict[str, str]:
        if not self._path.exists():
            return {}
        if self._path.is_symlink() or not self._path.is_file():
            raise TrialOAuthError("trial secret store is not a regular file")
        if self._path.stat().st_mode & 0o077:
            raise TrialOAuthError("trial secret store permissions are too broad")

        def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
            result: dict[str, object] = {}
            for name, value in pairs:
                if name in result:
                    raise ValueError("duplicate field")
                result[name] = value
            return result

        try:
            payload = json.loads(self._path.read_bytes(), object_pairs_hook=reject_duplicates)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
            raise TrialOAuthError("trial secret store is unreadable") from error
        if (
            type(payload) is not dict
            or set(payload) != {"schema_version", "tokens"}
            or payload.get("schema_version") != "trial-oauth-secrets-v1"
            or type(payload.get("tokens")) is not dict
            or any(
                type(name) is not str or type(token) is not str
                for name, token in payload["tokens"].items()
            )
        ):
            raise TrialOAuthError("trial secret store is malformed")
        return dict(payload["tokens"])

    def _write(self, tokens: dict[str, str]) -> None:
        raw = (
            json.dumps(
                {"schema_version": "trial-oauth-secrets-v1", "tokens": tokens},
                sort_keys=True,
                separators=(",", ":"),
            )
            + "\n"
        ).encode()
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.parent.chmod(0o700)
        descriptor, temporary = tempfile.mkstemp(
            prefix=f".{self._path.name}.", dir=self._path.parent
        )
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self._path)
            self._path.chmod(0o600)
            directory = os.open(self._path.parent, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)


class TrialOAuthConnectionV1(Contract):
    provider: TrialOAuthProvider
    external_installation_id: str
    external_user_id: str | None
    workspace_name: str | None
    token_variable_name: str
    granted_scopes: tuple[str, ...]


class _NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        return None


class TrialOAuthCoordinator:
    def __init__(
        self,
        settings: TrialOAuthSettingsV1,
        states: TrialOAuthStateStore,
        secrets_store: TrialSecretStore,
    ) -> None:
        self._settings = settings
        self._states = states
        self._secrets = secrets_store
        self._opener = build_opener(ProxyHandler({}), _NoRedirects())

    def begin(self, provider: TrialOAuthProvider) -> str:
        state = self._states.issue(
            provider, ttl=timedelta(seconds=self._settings.state_ttl_seconds)
        )
        redirect_uri = self._redirect_uri(provider)
        if provider == "slack":
            query = {
                "client_id": self._settings.slack_client_id,
                "redirect_uri": redirect_uri,
                "state": state,
                "user_scope": ",".join(SLACK_REQUIRED_USER_SCOPES),
            }
            return f"{self._settings.slack_authorize_origin}/oauth/v2/authorize?{urlencode(query)}"
        query = {
            "client_id": self._settings.notion_client_id,
            "owner": "user",
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "state": state,
        }
        return f"{self._settings.notion_authorize_origin}/v1/oauth/authorize?{urlencode(query)}"

    def complete(
        self,
        provider: TrialOAuthProvider,
        *,
        state: str,
        code: str,
    ) -> TrialOAuthConnectionV1:
        self._states.consume(provider, state)
        if not code or len(code) > 4096:
            raise TrialOAuthError("provider returned an empty authorization code")
        if provider == "slack":
            return self._complete_slack(code)
        return self._complete_notion(code)

    def deny(self, provider: TrialOAuthProvider, *, state: str, error: str) -> None:
        self._states.consume(provider, state)
        del error
        raise TrialOAuthError("provider authorization was denied")

    def _complete_slack(self, code: str) -> TrialOAuthConnectionV1:
        secret = self._environment_secret(self._settings.slack_client_secret_reference)
        payload = self._post(
            f"{self._settings.slack_api_origin}/api/oauth.v2.access",
            urlencode(
                {
                    "client_id": self._settings.slack_client_id,
                    "client_secret": secret,
                    "code": code,
                    "redirect_uri": self._redirect_uri("slack"),
                }
            ).encode(),
            {"Content-Type": "application/x-www-form-urlencoded"},
        )
        if payload.get("ok") is not True:
            raise TrialOAuthError("Slack rejected the authorization exchange")
        team = self._object(payload.get("team"), "Slack team")
        user = self._object(payload.get("authed_user"), "Slack authorizing user")
        workspace_id = self._string(team.get("id"), "Slack workspace ID")
        if (
            self._settings.expected_slack_workspace_id is not None
            and workspace_id != self._settings.expected_slack_workspace_id
        ):
            raise TrialOAuthError("Slack authorized an unexpected workspace")
        user_id = self._string(user.get("id"), "Slack authorizing user ID")
        user_token = self._string(user.get("access_token"), "Slack user token")
        granted = frozenset(
            item.strip()
            for item in self._string(user.get("scope"), "Slack scopes").split(",")
            if item.strip()
        )
        if not frozenset(SLACK_REQUIRED_USER_SCOPES) <= granted:
            raise TrialOAuthError("Slack did not grant all required user scopes")
        self._secrets.put(SLACK_TOKEN_VARIABLE, SecretStr(user_token))
        name = self._optional_string(team.get("name"), "Slack workspace name")
        return TrialOAuthConnectionV1(
            provider="slack",
            external_installation_id=workspace_id,
            external_user_id=user_id,
            workspace_name=name,
            token_variable_name=SLACK_TOKEN_VARIABLE,
            granted_scopes=tuple(sorted(granted)),
        )

    def _complete_notion(self, code: str) -> TrialOAuthConnectionV1:
        secret = self._environment_secret(self._settings.notion_client_secret_reference)
        authorization = base64.b64encode(
            f"{self._settings.notion_client_id}:{secret}".encode()
        ).decode()
        payload = self._post(
            f"{self._settings.notion_api_origin}/v1/oauth/token",
            json.dumps(
                {
                    "code": code,
                    "grant_type": "authorization_code",
                    "redirect_uri": self._redirect_uri("notion"),
                },
                sort_keys=True,
                separators=(",", ":"),
            ).encode(),
            {"Authorization": f"Basic {authorization}", "Content-Type": "application/json"},
        )
        if payload.get("token_type") != "bearer":
            raise TrialOAuthError("Notion returned an unsupported token type")
        workspace_id = self._string(payload.get("workspace_id"), "Notion workspace ID")
        if (
            self._settings.expected_notion_workspace_id is not None
            and workspace_id != self._settings.expected_notion_workspace_id
        ):
            raise TrialOAuthError("Notion authorized an unexpected workspace")
        token = self._string(payload.get("access_token"), "Notion access token")
        self._secrets.put(NOTION_TOKEN_VARIABLE, SecretStr(token))
        name = self._optional_string(payload.get("workspace_name"), "Notion workspace name")
        return TrialOAuthConnectionV1(
            provider="notion",
            external_installation_id=workspace_id,
            external_user_id=None,
            workspace_name=name,
            token_variable_name=NOTION_TOKEN_VARIABLE,
            granted_scopes=(),
        )

    def _post(self, url: str, body: bytes, headers: Mapping[str, str]) -> dict[str, object]:
        request = Request(
            url,
            data=body,
            method="POST",
            headers={"Accept": "application/json", **headers},
        )
        try:
            with self._opener.open(request, timeout=30) as response:
                raw = response.read(1_048_577)
        except HTTPError as error:
            raise TrialOAuthError(f"provider exchange failed (HTTP {error.code})") from error
        except (TimeoutError, URLError) as error:
            raise TrialOAuthError("provider exchange transport failed") from error
        if len(raw) > 1_048_576:
            raise TrialOAuthError("provider exchange response exceeded byte bound")
        return self._json_object(raw)

    def _redirect_uri(self, provider: TrialOAuthProvider) -> str:
        return f"{self._settings.public_base_url}/oauth/{provider}/callback"

    @staticmethod
    def _environment_secret(reference: EnvironmentSecretReferenceV1) -> str:
        value = os.environ.get(reference.variable_name)
        if not value or len(value) > 4096:
            raise TrialOAuthError("OAuth client secret reference is not available")
        return value

    @staticmethod
    def _json_object(raw: bytes) -> dict[str, object]:
        def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
            result: dict[str, object] = {}
            for key, value in pairs:
                if key in result:
                    raise ValueError("duplicate field")
                result[key] = value
            return result

        try:
            value = json.loads(raw, object_pairs_hook=reject_duplicates)
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
            raise TrialOAuthError("provider exchange returned malformed JSON") from error
        if type(value) is not dict:
            raise TrialOAuthError("provider exchange returned a non-object response")
        return value

    @staticmethod
    def _object(value: object, name: str) -> dict[str, object]:
        if type(value) is not dict:
            raise TrialOAuthError(f"provider returned malformed {name}")
        return value

    @staticmethod
    def _string(value: object, name: str) -> str:
        if type(value) is not str or not value or len(value) > 4096:
            raise TrialOAuthError(f"provider returned malformed {name}")
        return value

    @staticmethod
    def _optional_string(value: object, name: str) -> str | None:
        if value is None:
            return None
        return TrialOAuthCoordinator._string(value, name)


__all__ = [
    "NOTION_TOKEN_VARIABLE",
    "SLACK_REQUIRED_USER_SCOPES",
    "SLACK_TOKEN_VARIABLE",
    "TrialOAuthConnectionV1",
    "TrialOAuthCoordinator",
    "TrialOAuthError",
    "TrialOAuthSettingsV1",
    "TrialOAuthStateStore",
    "TrialSecretStore",
    "slack_trial_manifest_v1",
]
