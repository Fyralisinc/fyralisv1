from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import subprocess
import tempfile
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from pydantic import Field, SecretStr, field_validator

from fyralis.app.notion_app_credentials import NotionAppCredentialsV1
from fyralis.app.slack_app_credentials import SlackAppCredentialsV1
from fyralis.app.source_oauth_state import SourceOAuthStateError, SourceOAuthStateStoreV1
from fyralis.connectors import EnvironmentSecretReferenceV1, validate_trial_base_url
from fyralis.foundation import Clock, Contract, SystemClock

TrialOAuthProvider = Literal["slack", "notion"]
OAuthClientId = Annotated[str, Field(min_length=1, max_length=512, pattern=r"^[A-Za-z0-9._-]+$")]
OptionalWorkspaceId = Annotated[str, Field(min_length=1, max_length=1024)] | None

SLACK_TOKEN_VARIABLE = "FYRALIS_COMPANY_SLACK_USER_TOKEN"
NOTION_TOKEN_VARIABLE = "FYRALIS_COMPANY_NOTION_TOKEN"
NOTION_REFRESH_TOKEN_VARIABLE = "FYRALIS_COMPANY_NOTION_REFRESH_TOKEN"
JIRA_TOKEN_VARIABLE = "FYRALIS_COMPANY_JIRA_API_TOKEN"
SLACK_REQUIRED_USER_SCOPES = (
    "channels:history",
    "channels:read",
    "files:read",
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
        "_metadata": {"major_version": 2},
        "display_information": {
            "name": "Fyralis",
            "description": "Read-only, user-authorized company knowledge ingestion",
        },
        "oauth_config": {
            "redirect_urls": [f"{base_url}/oauth/slack/callback"],
            "scopes": {"user": list(SLACK_REQUIRED_USER_SCOPES)},
        },
        "settings": {
            "event_subscriptions": {
                "request_url": f"{base_url}/webhooks/slack",
                "user_events": ["message.channels", "app_uninstalled", "tokens_revoked"],
            },
            "org_deploy_enabled": False,
            "socket_mode_enabled": False,
            "token_rotation_enabled": True,
        },
    }


class TrialOAuthError(Exception):
    """Safe onboarding failure; messages never contain credentials or provider bodies."""


_SLACK_EXCHANGE_FAILURES = {
    "invalid_client_id": "client_id_invalid",
    "bad_client_secret": "client_secret_invalid",
    "bad_redirect_uri": "redirect_mismatch",
    "invalid_code": "code_invalid",
    "access_denied": "authorization_denied",
    "missing_scope": "user_scopes_missing",
    "no_scopes": "user_scopes_missing",
    "ratelimited": "exchange_unavailable",
    "service_unavailable": "exchange_unavailable",
    "internal_error": "exchange_unavailable",
}
_SLACK_AUTHORIZATION_MESSAGES = {
    "state_invalid": (
        "OAuth state is invalid or already used, or has expired. Do not reload the callback."
    ),
    "code_invalid": "Slack rejected an invalid or already used authorization code.",
    "client_id_invalid": "Slack rejected the client ID. Check Basic Information → App Credentials.",
    "client_secret_invalid": (
        "Slack rejected the client secret. Check Basic Information → App Credentials and update "
        "the deployment's protected OAuth client-secret reference, then restart the deployment."
    ),
    "client_secret_unavailable": (
        "The deployment's OAuth client-secret reference is unavailable. Configure the app's "
        "Client Secret from Basic Information → App Credentials and restart the deployment."
    ),
    "redirect_mismatch": (
        "Slack rejected the redirect URI. In OAuth & Permissions → Redirect URLs, register "
        "the exact callback URL displayed in setup, including its hostname and port."
    ),
    "authorization_denied": "Slack denied authorization. Check workspace app approval and access.",
    "rotation_required": (
        "Slack did not return a rotating user-token grant with a refresh token and positive "
        "token lifetime. Enable token rotation in the Slack app's OAuth & Permissions settings."
    ),
    "user_scopes_missing": (
        "Slack did not grant all required user scopes. "
        "Check OAuth & Permissions → User Token Scopes."
    ),
    "workspace_mismatch": (
        "Slack authorized an unexpected workspace. Select the reviewed workspace."
    ),
    "exchange_unavailable": "Slack's authorization exchange is temporarily unavailable.",
    "exchange_failed": "Slack's authorization exchange failed without a recognized safe diagnosis.",
}


class SlackOAuthAuthorizationError(TrialOAuthError):
    """Finite callback diagnosis; untrusted provider text is never retained for display."""

    def __init__(self, code: str, *, missing_scopes: frozenset[str] = frozenset()) -> None:
        self.code = code if code in _SLACK_AUTHORIZATION_MESSAGES else "exchange_failed"
        self.missing_scopes = tuple(sorted(set(SLACK_REQUIRED_USER_SCOPES) & missing_scopes))
        message = _SLACK_AUTHORIZATION_MESSAGES[self.code]
        if self.missing_scopes:
            message += " Missing user scopes: " + ", ".join(self.missing_scopes) + "."
        message += " Return to setup and start a new authorization."
        self.safe_message = message
        super().__init__(message)


class NotionOAuthAuthorizationError(TrialOAuthError):
    """Finite actionable OAuth failures; arbitrary provider text is never exposed."""

    def __init__(self, code: Literal["invalid_client", "invalid_grant", "invalid_request"]) -> None:
        self.code = code
        super().__init__(
            {
                "invalid_client": (
                    "Notion rejected this app's Client ID or Client secret. "
                    "Correct app setup and start fresh authorization."
                ),
                "invalid_grant": (
                    "Notion authorization is expired or does not match this app and callback. "
                    "Start fresh authorization."
                ),
                "invalid_request": (
                    "Check the exact redirect URI in Notion app Configuration, "
                    "then start fresh authorization."
                ),
            }[code]
        )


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
        durable_stores: Mapping[TrialOAuthProvider, SourceOAuthStateStoreV1] | None = None,
    ) -> None:
        self._clock = clock or SystemClock()
        self._token_factory = token_factory or (lambda: secrets.token_urlsafe(32))
        self._states: dict[str, _OAuthState] = {}
        self._issued: set[str] = set()
        self._lock = threading.Lock()
        self._durable_stores = dict(durable_stores or {})
        if self._durable_stores and set(self._durable_stores) != {"slack", "notion"}:
            raise ValueError("durable OAuth state stores must cover Slack and Notion")

    def issue(self, provider: TrialOAuthProvider, *, ttl: timedelta, binding: str = "") -> str:
        token = self._token_factory()
        durable = self._durable_stores.get(provider)
        if durable is not None:
            if not token or len(token) > 1024:
                raise TrialOAuthError("could not issue unique OAuth state")
            try:
                durable.issue(
                    state=self._bound_key(token, binding), expires_at=self._clock.now() + ttl
                )
            except SourceOAuthStateError as error:
                raise TrialOAuthError("could not issue unique OAuth state") from error
            return token
        with self._lock:
            if not token or len(token) > 1024 or token in self._issued:
                raise TrialOAuthError("could not issue unique OAuth state")
            self._states[self._bound_key(token, binding)] = _OAuthState(
                provider, self._clock.now() + ttl
            )
            self._issued.add(token)
        return token

    def consume(self, provider: TrialOAuthProvider, token: str, *, binding: str = "") -> None:
        durable = self._durable_stores.get(provider)
        if durable is not None:
            try:
                durable.consume(state=self._bound_key(token, binding), now=self._clock.now())
            except SourceOAuthStateError as error:
                raise TrialOAuthError("OAuth state is invalid, expired, or already used") from error
            return
        with self._lock:
            key = self._bound_key(token, binding)
            state = self._states.get(key)
            if state is None:
                raise TrialOAuthError("OAuth state is invalid or already used")
            if state.provider != provider:
                raise TrialOAuthError("OAuth state does not match provider")
            del self._states[key]
        if self._clock.now() >= state.expires_at:
            raise TrialOAuthError("OAuth state expired")

    @staticmethod
    def _bound_key(token: str, binding: str) -> str:
        return (
            token if not binding else hashlib.sha256((token + ":" + binding).encode()).hexdigest()
        )


class TrialSecretStore:
    """GPG-encrypted local token vault for a disposable trial session."""

    def __init__(
        self,
        path: Path,
        *,
        passphrase: SecretStr,
        gpg_executable: str = "gpg",
    ) -> None:
        raw_passphrase = passphrase.get_secret_value()
        if not 16 <= len(raw_passphrase) <= 4096:
            raise TrialOAuthError("credential-vault passphrase length is invalid")
        if not gpg_executable or os.path.sep in gpg_executable:
            raise TrialOAuthError("credential-vault encryption command is invalid")
        self._path = path
        self._passphrase = passphrase
        self._gpg_executable = gpg_executable
        self._lock = threading.Lock()

    @classmethod
    def from_environment(
        cls,
        path: Path,
        *,
        passphrase_reference: str = "FYRALIS_TRIAL_VAULT_PASSPHRASE",
    ) -> TrialSecretStore:
        passphrase = os.environ.get(passphrase_reference)
        if not passphrase:
            raise TrialOAuthError("credential-vault passphrase reference is not available")
        return cls(path, passphrase=SecretStr(passphrase))

    def put(self, variable_name: str, value: SecretStr) -> None:
        EnvironmentSecretReferenceV1(variable_name=variable_name)
        with self._lock:
            tokens = self._read_tokens()
            secret = value.get_secret_value()
            if not secret or len(secret) > 16_384:
                raise TrialOAuthError("provider credential length is invalid")
            current = tokens.get(variable_name)
            if current is not None and current != secret:
                raise TrialOAuthError("secret store already contains a different token")
            if current == secret:
                return
            tokens[variable_name] = secret
            self._write(tokens)

    def bind_installation(self, provider: TrialOAuthProvider, workspace_id: str) -> None:
        """Bind provider custody after OAuth reports the authoritative workspace.

        The local encrypted store is not partitioned by installation. Deployed stores override
        this hook so the credential write is fenced by the provider-reported installation ID.
        """

        del provider, workspace_id

    def put_notion_tokens(
        self,
        access_token: SecretStr,
        refresh_token: SecretStr,
        *,
        workspace_id: str | None = None,
        bot_id: str | None = None,
    ) -> None:
        """Keep verified OAuth identity in encrypted custody, preserving legacy token reads."""
        self.put(
            NOTION_TOKEN_VARIABLE,
            notion_token_bundle_v1(
                access_token.get_secret_value(),
                refresh_token.get_secret_value(),
                workspace_id=workspace_id,
                bot_id=bot_id,
            ),
        )
        self.put(NOTION_REFRESH_TOKEN_VARIABLE, refresh_token)

    def notion_identity(self) -> tuple[str, str] | None:
        with self._lock:
            raw = self._read_tokens().get(NOTION_TOKEN_VARIABLE)
        if raw is None or not raw.startswith("{"):
            return None
        return notion_identity_from_bundle_v1(SecretStr(raw))

    def resolve(self, variable_name: str) -> SecretStr:
        EnvironmentSecretReferenceV1(variable_name=variable_name)
        with self._lock:
            token = self._read_tokens().get(variable_name)
        if token is None:
            raise TrialOAuthError("requested trial credential is not stored")
        if variable_name == NOTION_TOKEN_VARIABLE and token.startswith("{"):
            return notion_access_token_from_bundle(SecretStr(token))
        return SecretStr(token)

    def variable_names(self) -> tuple[str, ...]:
        with self._lock:
            return tuple(sorted(self._read_tokens()))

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

        if self._path.stat().st_size > 1_048_576:
            raise TrialOAuthError("trial credential vault exceeded byte bound")
        try:
            decrypted = self._crypt(self._path.read_bytes(), decrypt=True)
            payload = json.loads(decrypted, object_pairs_hook=reject_duplicates)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
            raise TrialOAuthError("trial credential vault is unreadable") from error
        if (
            type(payload) is not dict
            or set(payload) != {"schema_version", "tokens"}
            or payload.get("schema_version") != "trial-credential-vault-v1"
            or type(payload.get("tokens")) is not dict
            or any(
                type(name) is not str or type(token) is not str
                for name, token in payload["tokens"].items()
            )
        ):
            raise TrialOAuthError("trial credential vault is malformed")
        return dict(payload["tokens"])

    def _write(self, tokens: dict[str, str]) -> None:
        raw = (
            json.dumps(
                {"schema_version": "trial-credential-vault-v1", "tokens": tokens},
                sort_keys=True,
                separators=(",", ":"),
            )
            + "\n"
        ).encode()
        encrypted = self._crypt(raw, decrypt=False)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        if self._path.parent.is_symlink() or not self._path.parent.is_dir():
            raise TrialOAuthError("trial credential-vault directory is invalid")
        self._path.parent.chmod(0o700)
        descriptor, temporary = tempfile.mkstemp(
            prefix=f".{self._path.name}.", dir=self._path.parent
        )
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(encrypted)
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

    def _crypt(self, payload: bytes, *, decrypt: bool) -> bytes:
        passphrase = self._passphrase.get_secret_value().encode()
        read_descriptor, write_descriptor = os.pipe()
        try:
            passphrase_bytes = passphrase + b"\n"
            if os.write(write_descriptor, passphrase_bytes) != len(passphrase_bytes):
                raise TrialOAuthError("credential-vault passphrase transfer failed")
        finally:
            os.close(write_descriptor)
        action = ["--decrypt"] if decrypt else ["--symmetric", "--cipher-algo", "AES256"]
        try:
            result = subprocess.run(
                [
                    self._gpg_executable,
                    "--no-options",
                    "--batch",
                    "--yes",
                    "--no-tty",
                    "--pinentry-mode",
                    "loopback",
                    "--passphrase-fd",
                    str(read_descriptor),
                    *action,
                ],
                input=payload,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                check=False,
                pass_fds=(read_descriptor,),
            )
        except OSError as error:
            operation = "decrypted" if decrypt else "encrypted"
            raise TrialOAuthError(f"trial credential vault could not be {operation}") from error
        finally:
            os.close(read_descriptor)
        if result.returncode != 0 or not result.stdout:
            operation = "decrypted" if decrypt else "encrypted"
            raise TrialOAuthError(f"trial credential vault could not be {operation}")
        return result.stdout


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
        *,
        resolve_client_secret: Callable[[EnvironmentSecretReferenceV1], str] | None = None,
        notion_app: Callable[[], NotionAppCredentialsV1] | None = None,
        slack_app: Callable[[], SlackAppCredentialsV1] | None = None,
        clock: Clock | None = None,
    ) -> None:
        self._settings = settings
        self._notion_app = notion_app
        self._slack_app = slack_app
        self._states = states
        self._secrets = secrets_store
        self._resolve_client_secret = resolve_client_secret or self._environment_secret
        self._clock = clock or SystemClock()
        self._opener = build_opener(ProxyHandler({}), _NoRedirects())

    def begin(self, provider: TrialOAuthProvider) -> str:
        app = self._notion_app() if provider == "notion" and self._notion_app else None
        slack_app = self._slack_app() if provider == "slack" and self._slack_app else None
        state = self._states.issue(
            provider,
            ttl=timedelta(seconds=self._settings.state_ttl_seconds),
            binding=slack_app.binding
            if slack_app is not None
            else ""
            if app is None
            else app.binding,
        )
        redirect_uri = self._redirect_uri(provider)
        if provider == "slack":
            query = {
                "client_id": self._settings.slack_client_id
                if slack_app is None
                else slack_app.client_id,
                "redirect_uri": redirect_uri,
                "state": state,
                "user_scope": ",".join(SLACK_REQUIRED_USER_SCOPES),
            }
            return f"{self._settings.slack_authorize_origin}/oauth/v2/authorize?{urlencode(query)}"
        query = {
            "client_id": self._settings.notion_client_id if app is None else app.client_id,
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
        app = self._notion_app() if provider == "notion" and self._notion_app else None
        slack_app = self._slack_app() if provider == "slack" and self._slack_app else None
        self._consume_state(
            provider,
            state,
            binding=slack_app.binding
            if slack_app is not None
            else ""
            if app is None
            else app.binding,
        )
        if not code or len(code) > 4096:
            if provider == "slack":
                raise SlackOAuthAuthorizationError("code_invalid")
            raise TrialOAuthError("provider returned an empty authorization code")
        if provider == "slack":
            return self._complete_slack(code, app=slack_app)
        return self._complete_notion(code, app=app)

    def deny(self, provider: TrialOAuthProvider, *, state: str, error: str) -> None:
        self._consume_state(provider, state)
        del error
        if provider == "slack":
            raise SlackOAuthAuthorizationError("authorization_denied")
        raise TrialOAuthError("provider authorization was denied")

    def _consume_state(
        self, provider: TrialOAuthProvider, state: str, *, binding: str | None = None
    ) -> None:
        try:
            self._states.consume(
                provider,
                state,
                binding=binding
                if binding is not None
                else (
                    self._notion_app().binding
                    if provider == "notion" and self._notion_app
                    else self._slack_app().binding
                    if provider == "slack" and self._slack_app
                    else ""
                ),
            )
        except TrialOAuthError as error:
            if provider == "slack":
                raise SlackOAuthAuthorizationError("state_invalid") from error
            raise

    def _complete_slack(
        self, code: str, *, app: SlackAppCredentialsV1 | None = None
    ) -> TrialOAuthConnectionV1:
        try:
            client_id, secret = self._slack_client(app=app)
        except TrialOAuthError as error:
            raise SlackOAuthAuthorizationError("client_secret_unavailable") from error
        payload = self._post(
            f"{self._settings.slack_api_origin}/api/oauth.v2.access",
            urlencode(
                {
                    "client_id": client_id,
                    "client_secret": secret,
                    "code": code,
                    "redirect_uri": self._redirect_uri("slack"),
                }
            ).encode(),
            {"Content-Type": "application/x-www-form-urlencoded"},
        )
        if payload.get("ok") is not True:
            provider_error = payload.get("error")
            safe_code = (
                _SLACK_EXCHANGE_FAILURES.get(provider_error, "exchange_failed")
                if isinstance(provider_error, str)
                else "exchange_failed"
            )
            raise SlackOAuthAuthorizationError(safe_code)
        team = self._object(payload.get("team"), "Slack team")
        user = self._object(payload.get("authed_user"), "Slack authorizing user")
        workspace_id = self._string(team.get("id"), "Slack workspace ID")
        expected_workspace = (
            app.expected_workspace_id
            if app is not None and app.expected_workspace_id is not None
            else self._settings.expected_slack_workspace_id
        )
        if expected_workspace is not None and workspace_id != expected_workspace:
            raise SlackOAuthAuthorizationError("workspace_mismatch")
        user_id = self._string(user.get("id"), "Slack authorizing user ID")
        user_token = self._string(user.get("access_token"), "Slack user token")
        refresh_value = user.get("refresh_token")
        expires_in = user.get("expires_in")
        if (
            not isinstance(refresh_value, str)
            or not refresh_value
            or type(expires_in) is not int
            or expires_in <= 0
        ):
            raise SlackOAuthAuthorizationError("rotation_required")
        refresh_token = self._string(refresh_value, "Slack refresh token")
        granted = frozenset(
            item.strip()
            for item in self._string(user.get("scope"), "Slack scopes").split(",")
            if item.strip()
        )
        missing_scopes = frozenset(SLACK_REQUIRED_USER_SCOPES) - granted
        if missing_scopes:
            raise SlackOAuthAuthorizationError("user_scopes_missing", missing_scopes=missing_scopes)
        if app is not None:
            self._slack_client(app=app)  # Recheck before staging an exchanged grant.
        self._secrets.bind_installation("slack", workspace_id)
        self._secrets.put(
            SLACK_TOKEN_VARIABLE,
            _slack_token_bundle(
                user_token,
                refresh_token,
                expires_in=expires_in,
                issued_at=self._clock.now(),
            ),
        )
        name = self._optional_string(team.get("name"), "Slack workspace name")
        return TrialOAuthConnectionV1(
            provider="slack",
            external_installation_id=workspace_id,
            external_user_id=user_id,
            workspace_name=name,
            token_variable_name=SLACK_TOKEN_VARIABLE,
            granted_scopes=tuple(sorted(granted)),
        )

    def _complete_notion(
        self, code: str, *, app: NotionAppCredentialsV1 | None = None
    ) -> TrialOAuthConnectionV1:
        client_id, secret = self._notion_client(app=app)
        authorization = base64.b64encode(f"{client_id}:{secret}".encode()).decode()
        payload = self._post_notion(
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
        if (
            app is not None
            and app.expected_workspace_id is not None
            and workspace_id != app.expected_workspace_id
        ):
            raise TrialOAuthError(
                "Notion authorized an unexpected workspace. Select the reviewed workspace."
            )
        token = self._string(payload.get("access_token"), "Notion access token")
        refresh_token = self._string(payload.get("refresh_token"), "Notion refresh token")
        bot_id = self._string(payload.get("bot_id"), "Notion authorization bot ID")
        name = self._optional_string(payload.get("workspace_name"), "Notion workspace name")
        # A concurrent explicit SETUP correction must never stage an old app's grant
        # under the newly reviewed client pair, even if exchange already completed.
        if app is not None:
            self._notion_client(app=app)
        self._secrets.bind_installation("notion", workspace_id)
        self._secrets.put_notion_tokens(
            SecretStr(token), SecretStr(refresh_token), workspace_id=workspace_id, bot_id=bot_id
        )
        return TrialOAuthConnectionV1(
            provider="notion",
            external_installation_id=workspace_id,
            external_user_id=None,
            workspace_name=name,
            token_variable_name=NOTION_TOKEN_VARIABLE,
            granted_scopes=(),
        )

    def refresh(self, token_bundle: SecretStr) -> SecretStr:
        """Rotate a Slack or Notion bundle, inferred from its versioned schema."""

        payload = _token_bundle_payload(token_bundle)
        schema = payload.get("schema_version")
        if schema == "slack-oauth-user-token-bundle-v1":
            return self._refresh_slack(payload)
        if schema == "notion-oauth-token-pair-v1":
            return self._refresh_notion(payload)
        raise TrialOAuthError("stored OAuth token bundle is malformed")

    def revoke_notion(self, access_token: SecretStr) -> None:
        """Revoke this access token; deleting the customer-owned connection is separate."""
        client_id, secret = self._notion_client()
        authorization = base64.b64encode(f"{client_id}:{secret}".encode()).decode()
        payload = self._post_notion(
            f"{self._settings.notion_api_origin}/v1/oauth/revoke",
            json.dumps({"token": access_token.get_secret_value()}, separators=(",", ":")).encode(),
            {
                "Authorization": f"Basic {authorization}",
                "Content-Type": "application/json",
                "Notion-Version": "2025-09-03",
            },
        )
        self._string(payload.get("request_id"), "Notion revocation receipt")
        if payload.get("error") is not None or payload.get("object") == "error":
            raise TrialOAuthError("Notion token revocation was not confirmed")

    def uninstall_slack(self, access_token: SecretStr) -> None:
        """Remove the complete Slack workspace installation and all associated tokens."""

        app = self._slack_app() if self._slack_app is not None else None
        client_id, secret = self._slack_client(app=app)
        payload = self._post(
            f"{self._settings.slack_api_origin}/api/apps.uninstall",
            urlencode(
                {
                    "client_id": client_id,
                    "client_secret": secret,
                }
            ).encode(),
            {
                "Authorization": f"Bearer {access_token.get_secret_value()}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
        )
        if app is not None:
            self._slack_client(app=app)
        if payload.get("ok") is True:
            return
        raise TrialOAuthError("Slack rejected the app uninstall")

    def _refresh_slack(self, bundle: Mapping[str, object]) -> SecretStr:
        app = self._slack_app() if self._slack_app is not None else None
        client_id, secret = self._slack_client(app=app)
        payload = self._post(
            f"{self._settings.slack_api_origin}/api/oauth.v2.access",
            urlencode(
                {
                    "client_id": client_id,
                    "client_secret": secret,
                    "grant_type": "refresh_token",
                    "refresh_token": self._string(
                        bundle.get("refresh_token"), "Slack refresh token"
                    ),
                }
            ).encode(),
            {"Content-Type": "application/x-www-form-urlencoded"},
        )
        if payload.get("ok") is not True:
            raise TrialOAuthError("Slack rejected the token refresh")
        if payload.get("token_type") == "user":
            if payload.get("authed_user") is not None:
                raise TrialOAuthError("Slack returned an ambiguous user-token refresh")
            user = payload
        elif "authed_user" in payload:
            if any(
                key in payload
                for key in ("token_type", "access_token", "refresh_token", "expires_in")
            ):
                raise TrialOAuthError("Slack returned an ambiguous user-token refresh")
            user = self._object(payload["authed_user"], "Slack refresh user")
            if user.get("token_type", "user") != "user":
                raise TrialOAuthError("Slack returned an unsupported refresh token type")
        else:
            raise TrialOAuthError("Slack returned an unsupported refresh token type")
        expires_in = user.get("expires_in")
        if type(expires_in) is not int or expires_in <= 0:
            raise TrialOAuthError("Slack returned a malformed token lifetime")
        if app is not None:
            self._slack_client(app=app)
        return _slack_token_bundle(
            self._string(user.get("access_token"), "Slack user token"),
            self._string(user.get("refresh_token"), "Slack refresh token"),
            expires_in=expires_in,
            issued_at=self._clock.now(),
        )

    def _refresh_notion(self, bundle: Mapping[str, object]) -> SecretStr:
        client_id, secret = self._notion_client()
        authorization = base64.b64encode(f"{client_id}:{secret}".encode()).decode()
        payload = self._post_notion(
            f"{self._settings.notion_api_origin}/v1/oauth/token",
            json.dumps(
                {
                    "grant_type": "refresh_token",
                    "refresh_token": self._string(
                        bundle.get("refresh_token"), "Notion refresh token"
                    ),
                },
                sort_keys=True,
                separators=(",", ":"),
            ).encode(),
            {"Authorization": f"Basic {authorization}", "Content-Type": "application/json"},
        )
        if payload.get("token_type") != "bearer":
            raise TrialOAuthError("Notion returned an unsupported refresh response")
        previous_identity = notion_identity_from_bundle_v1(SecretStr(json.dumps(dict(bundle))))
        workspace_id: str | None
        bot_id: str | None
        if previous_identity is not None:
            workspace_id, bot_id = previous_identity
            if (
                payload.get("workspace_id", workspace_id) != workspace_id
                or payload.get("bot_id", bot_id) != bot_id
            ):
                raise TrialOAuthError("Notion refresh identity differs from its authorization")
        else:
            workspace_id = (
                None
                if payload.get("workspace_id") is None
                else self._string(payload.get("workspace_id"), "Notion workspace ID")
            )
            bot_id = (
                None
                if payload.get("bot_id") is None
                else self._string(payload.get("bot_id"), "Notion bot ID")
            )
        return notion_token_bundle_v1(
            self._string(payload.get("access_token"), "Notion access token"),
            self._string(payload.get("refresh_token"), "Notion refresh token"),
            workspace_id=workspace_id,
            bot_id=bot_id,
        )

    def _slack_client(self, *, app: SlackAppCredentialsV1 | None = None) -> tuple[str, str]:
        if self._slack_app is not None:
            current = self._slack_app()
            if app is not None and current.binding != app.binding:
                raise TrialOAuthError(
                    "Slack app changed during authorization; start fresh authorization."
                )
            if current.redirect_uri != self._redirect_uri("slack"):
                raise TrialOAuthError("Slack app callback differs from this deployment")
            return current.client_id, current.client_secret.get_secret_value()
        return (
            self._settings.slack_client_id,
            self._resolve_client_secret(self._settings.slack_client_secret_reference),
        )

    def _notion_client(self, *, app: NotionAppCredentialsV1 | None = None) -> tuple[str, str]:
        if self._notion_app is not None:
            current = self._notion_app()
            if app is not None and current.binding != app.binding:
                raise TrialOAuthError(
                    "Notion app changed during authorization. Start fresh authorization."
                )
            app = app or current
            if app.redirect_uri != self._redirect_uri("notion"):
                raise TrialOAuthError("Notion app callback differs from this deployment")
            return app.client_id, app.client_secret.get_secret_value()
        return (
            self._settings.notion_client_id,
            self._resolve_client_secret(self._settings.notion_client_secret_reference),
        )

    def _post_notion(self, url: str, body: bytes, headers: Mapping[str, str]) -> dict[str, object]:
        return self._post(url, body, headers, notion=True)

    def _post(
        self, url: str, body: bytes, headers: Mapping[str, str], *, notion: bool = False
    ) -> dict[str, object]:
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
            if notion and error.code in {400, 401}:
                raw_error = error.read(1_048_577)
                if len(raw_error) <= 1_048_576:
                    try:
                        payload = self._json_object(raw_error)
                        code = payload.get("error")
                        # Notion documents both OAuth's error and its REST error envelope.
                        documented_code = (
                            payload.get("code") if payload.get("object") == "error" else None
                        )
                        if code is None:
                            code = documented_code
                        elif documented_code is not None and documented_code != code:
                            code = None
                    except TrialOAuthError:
                        code = None
                    if code == "invalid_client":
                        raise NotionOAuthAuthorizationError("invalid_client") from None
                    if code == "invalid_grant":
                        raise NotionOAuthAuthorizationError("invalid_grant") from None
                    if code == "invalid_request":
                        raise NotionOAuthAuthorizationError("invalid_request") from None
            raise TrialOAuthError(f"provider exchange failed (HTTP {error.code})") from None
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


def _token_bundle_payload(bundle: SecretStr) -> dict[str, object]:
    try:
        value = json.loads(bundle.get_secret_value())
    except (AttributeError, json.JSONDecodeError, UnicodeDecodeError) as error:
        raise TrialOAuthError("stored OAuth token bundle is malformed") from error
    if type(value) is not dict:
        raise TrialOAuthError("stored OAuth token bundle is malformed")
    return value


def _slack_token_bundle(
    access_token: str,
    refresh_token: str,
    *,
    expires_in: int,
    issued_at: datetime,
) -> SecretStr:
    issued = issued_at.astimezone(UTC)
    return SecretStr(
        json.dumps(
            {
                "access_token": access_token,
                "expires_at": (issued + timedelta(seconds=expires_in))
                .isoformat()
                .replace("+00:00", "Z"),
                "expires_in": expires_in,
                "issued_at": issued.isoformat().replace("+00:00", "Z"),
                "refresh_token": refresh_token,
                "schema_version": "slack-oauth-user-token-bundle-v1",
                "token_type": "Bearer",
            },
            sort_keys=True,
            separators=(",", ":"),
        )
    )


def notion_token_bundle_v1(
    access_token: str,
    refresh_token: str,
    *,
    workspace_id: str | None = None,
    bot_id: str | None = None,
) -> SecretStr:
    payload = {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "schema_version": "notion-oauth-token-pair-v1",
    }
    if workspace_id is not None or bot_id is not None:
        payload["workspace_id"] = TrialOAuthCoordinator._string(workspace_id, "Notion workspace ID")
        payload["bot_id"] = TrialOAuthCoordinator._string(bot_id, "Notion bot ID")
    return SecretStr(json.dumps(payload, sort_keys=True, separators=(",", ":")))


def notion_identity_from_bundle_v1(bundle: SecretStr) -> tuple[str, str] | None:
    payload = _token_bundle_payload(bundle)
    if payload.get("schema_version") != "notion-oauth-token-pair-v1":
        raise TrialOAuthError("stored Notion OAuth token bundle is malformed")
    if payload.get("workspace_id") is None and payload.get("bot_id") is None:
        return None
    return (
        TrialOAuthCoordinator._string(payload.get("workspace_id"), "Notion workspace ID"),
        TrialOAuthCoordinator._string(payload.get("bot_id"), "Notion bot ID"),
    )


def slack_access_token_from_bundle(bundle: SecretStr) -> SecretStr:
    payload = _token_bundle_payload(bundle)
    if payload.get("schema_version") != "slack-oauth-user-token-bundle-v1":
        raise TrialOAuthError("stored Slack OAuth token bundle is malformed")
    return SecretStr(TrialOAuthCoordinator._string(payload.get("access_token"), "Slack token"))


def slack_token_bundle_expiration(bundle: SecretStr, _now: datetime) -> datetime:
    payload = _token_bundle_payload(bundle)
    value = payload.get("expires_at")
    if (
        payload.get("schema_version") != "slack-oauth-user-token-bundle-v1"
        or type(value) is not str
    ):
        raise TrialOAuthError("stored Slack OAuth token bundle is malformed")
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise TrialOAuthError("stored Slack OAuth token bundle is malformed") from error
    if result.tzinfo is None or result.utcoffset() is None:
        raise TrialOAuthError("stored Slack OAuth token bundle is malformed")
    return result


def notion_access_token_from_bundle(bundle: SecretStr) -> SecretStr:
    payload = _token_bundle_payload(bundle)
    if payload.get("schema_version") != "notion-oauth-token-pair-v1":
        raise TrialOAuthError("stored Notion OAuth token bundle is malformed")
    return SecretStr(TrialOAuthCoordinator._string(payload.get("access_token"), "Notion token"))


def notion_token_bundle_expiration(bundle: SecretStr, _now: datetime) -> datetime:
    """Notion does not publish token expiry; authentication failure forces rotation."""

    notion_access_token_from_bundle(bundle)
    return datetime.max.replace(tzinfo=UTC)


__all__ = [
    "NOTION_REFRESH_TOKEN_VARIABLE",
    "NOTION_TOKEN_VARIABLE",
    "SLACK_REQUIRED_USER_SCOPES",
    "SLACK_TOKEN_VARIABLE",
    "SlackOAuthAuthorizationError",
    "TrialOAuthConnectionV1",
    "TrialOAuthCoordinator",
    "TrialOAuthError",
    "TrialOAuthSettingsV1",
    "TrialOAuthStateStore",
    "TrialSecretStore",
    "notion_access_token_from_bundle",
    "notion_identity_from_bundle_v1",
    "notion_token_bundle_expiration",
    "notion_token_bundle_v1",
    "slack_access_token_from_bundle",
    "slack_token_bundle_expiration",
    "slack_trial_manifest_v1",
]
