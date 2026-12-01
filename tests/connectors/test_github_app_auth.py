import json
from datetime import UTC, datetime, timedelta
from email.message import Message
from io import BytesIO
from urllib.error import HTTPError
from urllib.request import Request

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from pydantic import SecretStr

from fyralis.connectors.github import (
    GitHubAcquisitionConflict,
    GitHubAcquisitionError,
    GitHubAppInstallationDiscoveryConfigV1,
    GitHubAppPrivateKeyV1,
    GitHubAppTokenExchangeConfigV1,
    GitHubCloudAcquisitionConfigV1,
    GitHubRepositoryDiscoveryTokenConfigV1,
    GitHubRuntimeCredentialV1,
    discover_github_app_installation_v1,
    discover_github_installation_repositories_v1,
    discover_github_repositories_v1,
    mint_github_installation_token_v1,
    mint_github_repository_discovery_token_v1,
    uninstall_github_app_v1,
)
from fyralis.connectors.github.types import (
    GitHubAccountTypeV1,
    GitHubCapabilityV1,
    GitHubInstallationAuthorityV1,
    GitHubSecretReferenceV1,
)
from fyralis.connectors.http import SourceHttpLimitsV1
from fyralis.foundation import FrozenClock

NOW = datetime(2026, 9, 16, 12, 30, tzinfo=UTC)


def authority(**changes: object) -> GitHubInstallationAuthorityV1:
    values: dict[str, object] = {
        "tenant_id": "tenant-synthetic",
        "source_instance_id": "github:synthetic",
        "connector_installation_id": "installation-synthetic",
        "installation_generation": 7,
        "enabled": True,
        "github_app_id": 2001,
        "provider_installation_id": 3001,
        "provider_account_id": 7001,
        "provider_account_type": GitHubAccountTypeV1.ORGANIZATION,
        "allowed_repository_ids": (501, 902),
        "approved_closed_history_days": 365,
        "enabled_capabilities": (
            GitHubCapabilityV1.CONTENTS,
            GitHubCapabilityV1.ISSUES,
            GitHubCapabilityV1.METADATA,
            GitHubCapabilityV1.PULL_REQUESTS,
        ),
        "credential_private_key_reference": GitHubSecretReferenceV1(
            secret_id="vault://synthetic/github/key"
        ),
        "webhook_secret_reference": GitHubSecretReferenceV1(
            secret_id="vault://synthetic/github/webhook"
        ),
        "github_api_version": "2022-11-28",
        "normalizer_policy_version": "github-normalizer-v1",
        "adapter_policy_version": "github-adapter-v1",
        "graph_policy_version": "github-graph-v1",
    }
    values.update(changes)
    return GitHubInstallationAuthorityV1(**values)


@pytest.fixture(scope="module")
def key_pair() -> tuple[SecretStr, bytes]:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = private_key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    public_pem = private_key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return SecretStr(private_pem.decode("ascii")), public_pem


class Response:
    def __init__(self, body: bytes, *, status: int = 200) -> None:
        self._body = body
        self.status = status

    def __enter__(self) -> "Response":
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self, size: int = -1) -> bytes:
        return self._body[:size]


class RecordingOpener:
    def __init__(self, outcomes: list[bytes | tuple[int, bytes] | Exception]) -> None:
        self.outcomes = outcomes
        self.requests: list[Request] = []

    def open(self, request: Request, *, timeout: float) -> Response:
        del timeout
        self.requests.append(request)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        if isinstance(outcome, tuple):
            return Response(outcome[1], status=outcome[0])
        return Response(outcome)


def configuration(**changes: object) -> GitHubAppTokenExchangeConfigV1:
    values: dict[str, object] = {
        "authority": authority(),
        "http_limits": SourceHttpLimitsV1(
            request_timeout_seconds=2,
            max_attempts=2,
            max_retry_after_seconds=5,
            max_response_bytes=16_384,
        ),
    }
    values.update(changes)
    return GitHubAppTokenExchangeConfigV1(**values)


def cloud_configuration(**changes: object) -> GitHubCloudAcquisitionConfigV1:
    values: dict[str, object] = {
        "authority": authority(allowed_repository_ids=(501,)),
        "http_limits": SourceHttpLimitsV1(
            request_timeout_seconds=2,
            max_attempts=2,
            max_retry_after_seconds=5,
            max_response_bytes=16_384,
        ),
        "page_size": 100,
        "max_pages": 2,
        "max_resources": 10,
        "max_requests": 4,
    }
    values.update(changes)
    return GitHubCloudAcquisitionConfigV1(**values)


def token_response(**changes: object) -> bytes:
    value: dict[str, object] = {
        "token": "ghs_synthetic-installation-token",
        "expires_at": (NOW + timedelta(minutes=60)).isoformat().replace("+00:00", "Z"),
        "permissions": {
            "contents": "read",
            "issues": "read",
            "metadata": "read",
            "pull_requests": "read",
        },
        "repository_selection": "selected",
        "repositories": [{"id": 902}, {"id": 501}],
    }
    value.update(changes)
    return json.dumps(value).encode()


def installation_response(**changes: object) -> bytes:
    value: dict[str, object] = {
        "id": 3001,
        "app_id": 2001,
        "account": {"id": 7001, "login": "synthetic-org", "type": "Organization"},
        "repository_selection": "selected",
        "permissions": {
            "contents": "read",
            "issues": "read",
            "metadata": "read",
            "pull_requests": "read",
        },
        "events": [
            "issue_comment",
            "issues",
            "pull_request",
            "pull_request_review",
            "pull_request_review_comment",
            "push",
            "repository",
        ],
        "suspended_at": None,
    }
    value.update(changes)
    return json.dumps([value]).encode()


def installation_configuration(**changes: object) -> GitHubAppInstallationDiscoveryConfigV1:
    values: dict[str, object] = {
        "app_id": 2001,
        "owner_id": 7001,
        "owner_type": GitHubAccountTypeV1.ORGANIZATION,
        "enabled_capabilities": (
            GitHubCapabilityV1.CONTENTS,
            GitHubCapabilityV1.ISSUES,
            GitHubCapabilityV1.METADATA,
            GitHubCapabilityV1.PULL_REQUESTS,
        ),
        "http_limits": SourceHttpLimitsV1(
            request_timeout_seconds=2,
            max_attempts=2,
            max_retry_after_seconds=5,
            max_response_bytes=16_384,
        ),
    }
    values.update(changes)
    return GitHubAppInstallationDiscoveryConfigV1(**values)


def test_mints_generation_bound_selected_repository_token(
    key_pair: tuple[SecretStr, bytes],
) -> None:
    private_key, public_key = key_pair
    opener = RecordingOpener([token_response()])

    result = mint_github_installation_token_v1(
        configuration(),
        GitHubAppPrivateKeyV1(private_key=private_key),
        current_authority=authority,
        clock=FrozenClock(NOW),
        opener=opener,
    )

    assert result.installation_generation == 7
    assert result.repository_ids == (501, 902)
    assert result.expires_at == NOW + timedelta(minutes=60)
    assert isinstance(result.credential, GitHubRuntimeCredentialV1)
    assert result.credential.secret.get_secret_value().startswith("ghs_")
    assert "synthetic-installation-token" not in repr(result)

    request = opener.requests[0]
    assert request.full_url == "https://api.github.com/app/installations/3001/access_tokens"
    assert request.get_method() == "POST"
    assert request.headers["X-github-api-version"] == "2022-11-28"
    assert request.headers["Accept"] == "application/vnd.github+json"
    assert json.loads(request.data or b"") == {
        "permissions": {
            "contents": "read",
            "issues": "read",
            "metadata": "read",
            "pull_requests": "read",
        },
        "repository_ids": [501, 902],
    }
    encoded = request.headers["Authorization"].removeprefix("Bearer ")
    claims = jwt.decode(
        encoded,
        public_key,
        algorithms=["RS256"],
        options={"verify_exp": False, "verify_iat": False},
    )
    assert claims == {
        "exp": int((NOW + timedelta(minutes=9)).timestamp()),
        "iat": int((NOW - timedelta(seconds=60)).timestamp()),
        "iss": "2001",
    }


def test_discovers_exact_selected_repository_installation_from_app_authority(
    key_pair: tuple[SecretStr, bytes],
) -> None:
    opener = RecordingOpener([installation_response()])

    result = discover_github_app_installation_v1(
        installation_configuration(),
        GitHubAppPrivateKeyV1(private_key=key_pair[0]),
        clock=FrozenClock(NOW),
        opener=opener,
    )

    assert result.installation_id == 3001
    assert result.account_id == 7001
    assert result.account_login == "synthetic-org"
    assert result.account_type is GitHubAccountTypeV1.ORGANIZATION
    request = opener.requests[0]
    assert request.full_url == "https://api.github.com/app/installations?per_page=100&page=1"
    assert request.get_method() == "GET"
    encoded = request.headers["Authorization"].removeprefix("Bearer ")
    claims = jwt.decode(
        encoded,
        key_pair[1],
        algorithms=["RS256"],
        options={"verify_exp": False, "verify_iat": False},
    )
    assert claims["iss"] == "2001"


def test_mints_unscoped_discovery_token_then_derives_complete_repository_inventory(
    key_pair: tuple[SecretStr, bytes],
) -> None:
    token = token_response()
    token_payload = json.loads(token)
    token_payload.pop("repositories")
    opener = RecordingOpener(
        [
            json.dumps(token_payload).encode(),
            json.dumps(
                {
                    "total_count": 2,
                    "repositories": [
                        {
                            "id": 902,
                            "name": "second",
                            "full_name": "synthetic-org/second",
                            "owner": {"id": 7001, "type": "Organization"},
                        },
                        {
                            "id": 501,
                            "name": "first",
                            "full_name": "synthetic-org/first",
                            "owner": {"id": 7001, "type": "Organization"},
                        },
                    ],
                }
            ).encode(),
        ]
    )
    credential = mint_github_repository_discovery_token_v1(
        GitHubRepositoryDiscoveryTokenConfigV1(
            app_id=2001,
            installation_id=3001,
            enabled_capabilities=authority().enabled_capabilities,
            http_limits=configuration().http_limits,
        ),
        GitHubAppPrivateKeyV1(private_key=key_pair[0]),
        clock=FrozenClock(NOW),
        opener=opener,
    )
    result = discover_github_installation_repositories_v1(
        cloud_configuration(authority=authority(allowed_repository_ids=(501,))),
        credential,
        opener=opener,
    )

    assert [item.repository_id for item in result.repositories] == [501, 902]
    assert result.ignored_repository_ids == ()
    token_request = opener.requests[0]
    assert json.loads(token_request.data or b"{}") == {
        "permissions": {
            "contents": "read",
            "issues": "read",
            "metadata": "read",
            "pull_requests": "read",
        }
    }
    assert opener.requests[1].full_url.startswith(
        "https://api.github.com/installation/repositories?"
    )


def test_repository_discovery_token_and_inventory_fail_closed_on_broad_or_oversized_scope(
    key_pair: tuple[SecretStr, bytes],
) -> None:
    broad = token_response(repository_selection="all")
    with pytest.raises(GitHubAcquisitionError, match="reviewed installation"):
        mint_github_repository_discovery_token_v1(
            GitHubRepositoryDiscoveryTokenConfigV1(
                app_id=2001,
                installation_id=3001,
                enabled_capabilities=authority().enabled_capabilities,
                http_limits=configuration().http_limits,
            ),
            GitHubAppPrivateKeyV1(private_key=key_pair[0]),
            clock=FrozenClock(NOW),
            opener=RecordingOpener([broad]),
        )

    response = json.dumps(
        {
            "total_count": 2,
            "repositories": [
                {
                    "id": 501,
                    "name": "first",
                    "full_name": "synthetic-org/first",
                    "owner": {"id": 7001, "type": "Organization"},
                }
            ],
        }
    ).encode()
    with pytest.raises(GitHubAcquisitionError, match="resource bound"):
        discover_github_installation_repositories_v1(
            cloud_configuration(max_resources=1),
            GitHubRuntimeCredentialV1(secret=SecretStr("ghs_discovery")),
            opener=RecordingOpener([response]),
        )


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (installation_response(app_id=9999), "differs from the reviewed manifest"),
        (installation_response(repository_selection="all"), "reviewed manifest"),
        (installation_response(suspended_at="2026-11-14T00:00:00Z"), "reviewed manifest"),
        (
            installation_response(permissions={"contents": "write", "metadata": "read"}),
            "reviewed manifest",
        ),
        (installation_response(events=["issues"]), "reviewed manifest"),
        (
            installation_response(
                account={"id": 7002, "login": "other-org", "type": "Organization"}
            ),
            "exactly one active",
        ),
    ],
)
def test_installation_discovery_rejects_owner_or_effective_authority_drift(
    key_pair: tuple[SecretStr, bytes], response: bytes, message: str
) -> None:
    with pytest.raises(GitHubAcquisitionError, match=message):
        discover_github_app_installation_v1(
            installation_configuration(),
            GitHubAppPrivateKeyV1(private_key=key_pair[0]),
            clock=FrozenClock(NOW),
            opener=RecordingOpener([response]),
        )


def test_installation_discovery_retries_and_enforces_page_bound(
    key_pair: tuple[SecretStr, bytes],
) -> None:
    failure = HTTPError(
        "https://api.github.com/app/installations",
        503,
        "unavailable",
        Message(),
        BytesIO(b"provider-secret"),
    )
    sleeps: list[float] = []
    result = discover_github_app_installation_v1(
        installation_configuration(),
        GitHubAppPrivateKeyV1(private_key=key_pair[0]),
        clock=FrozenClock(NOW),
        opener=RecordingOpener([failure, installation_response()]),
        sleep=sleeps.append,
    )
    assert result.installation_id == 3001
    assert sleeps == [1.0]

    one = json.loads(installation_response())[0]
    with pytest.raises(GitHubAcquisitionError, match="page bound"):
        discover_github_app_installation_v1(
            installation_configuration(page_size=1, max_pages=1),
            GitHubAppPrivateKeyV1(private_key=key_pair[0]),
            clock=FrozenClock(NOW),
            opener=RecordingOpener([json.dumps([one]).encode()]),
        )


def test_uninstalls_exact_installation_with_app_jwt(
    key_pair: tuple[SecretStr, bytes],
) -> None:
    private_key, _ = key_pair
    opener = RecordingOpener([(202, b"")])

    uninstall_github_app_v1(
        configuration(),
        GitHubAppPrivateKeyV1(private_key=private_key),
        current_authority=authority,
        clock=FrozenClock(NOW),
        opener=opener,
    )

    request = opener.requests[0]
    assert request.full_url == "https://api.github.com/app/installations/3001"
    assert request.get_method() == "DELETE"
    assert request.data is None
    assert request.headers["Authorization"].startswith("Bearer ")


def test_cloud_configuration_uses_exact_origin_and_existing_discovery_client() -> None:
    response = json.dumps(
        {
            "total_count": 1,
            "repositories": [
                {
                    "id": 501,
                    "name": "atlas-api",
                    "full_name": "synthetic-org/atlas-api",
                    "owner": {"id": 7001, "type": "Organization"},
                }
            ],
        }
    ).encode()
    opener = RecordingOpener([response])
    configuration = cloud_configuration()

    result = discover_github_repositories_v1(
        configuration,
        GitHubRuntimeCredentialV1(secret=SecretStr("ghs_synthetic-installation-token")),
        opener=opener,
    )

    assert configuration.base_url == "https://api.github.com"
    assert [item.repository_id for item in result.repositories] == [501]
    request = opener.requests[0]
    assert request.full_url.startswith("https://api.github.com/installation/repositories?")
    assert request.headers["Authorization"] == "Bearer ghs_synthetic-installation-token"


def test_fails_closed_before_network_when_disabled_or_authority_changes(
    key_pair: tuple[SecretStr, bytes],
) -> None:
    private_key, _ = key_pair
    opener = RecordingOpener([token_response()])
    with pytest.raises(GitHubAcquisitionError, match="disabled"):
        mint_github_installation_token_v1(
            configuration(authority=authority(enabled=False)),
            GitHubAppPrivateKeyV1(private_key=private_key),
            current_authority=authority,
            clock=FrozenClock(NOW),
            opener=opener,
        )
    assert opener.requests == []


def test_rejects_generation_change_after_exchange_and_provider_repository_limit(
    key_pair: tuple[SecretStr, bytes],
) -> None:
    private_key, _ = key_pair
    calls = 0

    def changing_authority() -> GitHubInstallationAuthorityV1:
        nonlocal calls
        calls += 1
        return authority(installation_generation=7 if calls == 1 else 8)

    with pytest.raises(GitHubAcquisitionConflict, match="during token mint"):
        mint_github_installation_token_v1(
            configuration(),
            GitHubAppPrivateKeyV1(private_key=private_key),
            current_authority=changing_authority,
            clock=FrozenClock(NOW),
            opener=RecordingOpener([token_response()]),
        )

    oversized_authority = authority(allowed_repository_ids=tuple(range(1, 502)))
    opener = RecordingOpener([token_response()])
    with pytest.raises(GitHubAcquisitionError, match="provider bound"):
        mint_github_installation_token_v1(
            configuration(authority=oversized_authority),
            GitHubAppPrivateKeyV1(private_key=private_key),
            current_authority=lambda: oversized_authority,
            clock=FrozenClock(NOW),
            opener=opener,
        )
    assert opener.requests == []

    with pytest.raises(GitHubAcquisitionConflict, match="authority changed"):
        mint_github_installation_token_v1(
            configuration(),
            GitHubAppPrivateKeyV1(private_key=private_key),
            current_authority=lambda: authority(installation_generation=8),
            clock=FrozenClock(NOW),
            opener=opener,
        )
    assert opener.requests == []


@pytest.mark.parametrize(
    "response,match",
    [
        (token_response(repository_selection="all"), "repository selection"),
        (token_response(repositories=[{"id": 501}]), "repository set"),
        (
            token_response(
                permissions={
                    "contents": "write",
                    "issues": "read",
                    "metadata": "read",
                    "pull_requests": "read",
                }
            ),
            "permission set",
        ),
        (
            token_response(expires_at=(NOW + timedelta(hours=3)).isoformat()),
            "expiration",
        ),
    ],
)
def test_rejects_ambiguous_or_overbroad_token_authority(
    key_pair: tuple[SecretStr, bytes], response: bytes, match: str
) -> None:
    opener = RecordingOpener([response])
    with pytest.raises(GitHubAcquisitionError, match=match):
        mint_github_installation_token_v1(
            configuration(),
            GitHubAppPrivateKeyV1(private_key=key_pair[0]),
            current_authority=authority,
            clock=FrozenClock(NOW),
            opener=opener,
        )


def test_retries_server_failure_without_leaking_provider_body_or_key(
    key_pair: tuple[SecretStr, bytes],
) -> None:
    headers = Message()
    provider_body = b"provider-secret-body"
    failure = HTTPError(
        "https://api.github.com/app/installations/3001/access_tokens",
        503,
        "unavailable",
        headers,
        BytesIO(provider_body),
    )
    opener = RecordingOpener([failure, token_response()])
    sleeps: list[float] = []
    result = mint_github_installation_token_v1(
        configuration(),
        GitHubAppPrivateKeyV1(private_key=key_pair[0]),
        current_authority=authority,
        clock=FrozenClock(NOW),
        opener=opener,
        sleep=sleeps.append,
    )
    assert result.installation_generation == 7
    assert sleeps == [1.0]
    assert provider_body.decode() not in repr(result)
    assert key_pair[0].get_secret_value() not in repr(result)


def test_rejects_malformed_private_key_and_duplicate_json_without_secret_leak(
    key_pair: tuple[SecretStr, bytes],
) -> None:
    opener = RecordingOpener([token_response()])
    with pytest.raises(GitHubAcquisitionError, match="private key") as raised:
        mint_github_installation_token_v1(
            configuration(),
            GitHubAppPrivateKeyV1(private_key=SecretStr("not-a-private-key")),
            current_authority=authority,
            clock=FrozenClock(NOW),
            opener=opener,
        )
    assert "not-a-private-key" not in repr(raised.value)
    assert opener.requests == []

    duplicate = (
        b'{"token":"first","token":"second","expires_at":"2026-09-16T13:30:00Z",'
        b'"permissions":{},"repository_selection":"selected","repositories":[]}'
    )
    with pytest.raises(GitHubAcquisitionError, match="malformed JSON"):
        mint_github_installation_token_v1(
            configuration(),
            GitHubAppPrivateKeyV1(private_key=key_pair[0]),
            current_authority=authority,
            clock=FrozenClock(NOW),
            opener=RecordingOpener([duplicate]),
        )


def test_rejects_oversized_token_response(key_pair: tuple[SecretStr, bytes]) -> None:
    configuration_value = configuration(
        http_limits=SourceHttpLimitsV1(
            request_timeout_seconds=2,
            max_attempts=1,
            max_retry_after_seconds=0,
            max_response_bytes=1024,
        )
    )
    with pytest.raises(GitHubAcquisitionError, match="byte bound"):
        mint_github_installation_token_v1(
            configuration_value,
            GitHubAppPrivateKeyV1(private_key=key_pair[0]),
            current_authority=authority,
            clock=FrozenClock(NOW),
            opener=RecordingOpener([b"{" + b"x" * 1024]),
        )


def test_token_deadline_and_transient_exhaustion_are_typed_without_retrying_early():
    from urllib.error import HTTPError
    from urllib.request import Request

    from fyralis.connectors.github.auth import _post_token_request
    from fyralis.connectors.github.errors import GitHubAcquisitionUnavailable
    from fyralis.connectors.http import SourceHttpLimitsV1

    class Limited:
        def open(self, *args, **kwargs):
            raise HTTPError(
                "https://api.github.com/test", 429, "limited", {"Retry-After": "240"}, None
            )

    with pytest.raises(GitHubAcquisitionUnavailable) as error:
        _post_token_request(
            Request("https://api.github.com/test"),
            SourceHttpLimitsV1(max_attempts=1, max_retry_after_seconds=300),
            opener=Limited(),
            sleep=lambda _seconds: None,
        )
    assert error.value.retry_after_seconds >= 240
