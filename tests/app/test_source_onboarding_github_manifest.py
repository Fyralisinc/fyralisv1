from __future__ import annotations

import base64
import json
from datetime import UTC, datetime, timedelta
from urllib.error import URLError
from urllib.parse import unquote, urlsplit
from urllib.request import Request

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from fyralis.app.source_oauth_state import MemorySourceOAuthStateStoreV1
from fyralis.app.source_onboarding_credential_custody import (
    KubernetesSecretTargetV1,
    SourceCredentialCustodyError,
)
from fyralis.app.source_onboarding_github_manifest import (
    GitHubAppManifestCoordinatorV1,
    GitHubAppManifestCustodyV1,
    GitHubAppManifestError,
    GitHubAppRegistrationContextV1,
)
from fyralis.connectors.github import (
    GitHubAccountTypeV1,
    GitHubCapabilityV1,
    GitHubSecretReferenceV1,
)
from fyralis.foundation import FrozenClock

NOW = datetime(2026, 11, 14, 12, 0, tzinfo=UTC)


class _Response:
    def __init__(self, body: bytes, *, status: int = 201) -> None:
        self.body = body
        self.status = status

    def __enter__(self) -> _Response:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self, size: int = -1) -> bytes:
        return self.body if size < 0 else self.body[:size]


class _Opener:
    def __init__(self, outcomes: list[bytes | tuple[int, bytes] | Exception]) -> None:
        self.outcomes = outcomes
        self.requests: list[tuple[Request, float]] = []

    def open(self, request: Request, *, timeout: float) -> _Response:
        self.requests.append((request, timeout))
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        if isinstance(outcome, tuple):
            return _Response(outcome[1], status=outcome[0])
        return _Response(outcome)


def _payload(**changes: object) -> bytes:
    key = rsa.generate_private_key(public_exponent=65_537, key_size=2048)
    pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    value: dict[str, object] = {
        "id": 101,
        "slug": "fyralis-atlas",
        "html_url": "https://github.com/apps/fyralis-atlas",
        "pem": pem,
        "webhook_secret": "generated-webhook-secret",
        "owner": {"id": 202, "login": "atlas", "type": "Organization"},
        "permissions": {"contents": "read", "issues": "read", "metadata": "read"},
        "events": [
            "issue_comment",
            "issues",
            "pull_request",
            "pull_request_review",
            "pull_request_review_comment",
            "push",
            "repository",
        ],
        # GitHub returns OAuth client credentials too. Fyralis deliberately ignores them because
        # app-JWT installation access does not need user OAuth or this additional secret family.
        "client_id": "Iv1.not-custodied",
        "client_secret": "not-custodied",
    }
    value.update(changes)
    return json.dumps(value).encode()


def _coordinator(
    *,
    opener: _Opener,
    states: MemorySourceOAuthStateStoreV1 | None = None,
    clock: FrozenClock | None = None,
) -> GitHubAppManifestCoordinatorV1:
    return GitHubAppManifestCoordinatorV1(
        public_base_url="https://fyralis.example",
        app_name="Fyralis Atlas",
        enabled_capabilities=(
            GitHubCapabilityV1.CONTENTS,
            GitHubCapabilityV1.ISSUES,
            GitHubCapabilityV1.METADATA,
        ),
        states=states or MemorySourceOAuthStateStoreV1(),
        clock=clock or FrozenClock(NOW),
        token_factory=lambda: "one-use-manifest-state",
        opener=opener,
    )


def test_manifest_flow_derives_app_owner_and_generated_credentials() -> None:
    opener = _Opener([_payload()])
    coordinator = _coordinator(opener=opener)

    start = coordinator.begin(organization_login="atlas")
    assert start.registration_url == (
        "https://github.com/organizations/atlas/settings/apps/new"
    )
    assert start.state == "one-use-manifest-state"
    assert json.loads(start.manifest_json) == {
        "default_events": [
            "issue_comment",
            "issues",
            "pull_request",
            "pull_request_review",
            "pull_request_review_comment",
            "push",
            "repository",
        ],
        "default_permissions": {
            "contents": "read",
            "issues": "read",
            "metadata": "read",
        },
        "hook_attributes": {
            "active": True,
            "url": "https://fyralis.example/webhooks/github",
        },
        "name": "Fyralis Atlas",
        "public": False,
        "redirect_url": (
            "https://fyralis.example/sources/github/setup/manifest/callback"
        ),
        "url": "https://fyralis.example",
    }

    grant = coordinator.complete(state=start.state, code="temporary/code")
    assert grant.github_app_id == 101
    assert grant.app_slug == "fyralis-atlas"
    assert grant.owner_id == 202
    assert grant.owner_login == "atlas"
    assert grant.owner_type is GitHubAccountTypeV1.ORGANIZATION
    assert grant.private_key.get_secret_value().startswith("-----BEGIN PRIVATE KEY-----")
    assert grant.webhook_secret.get_secret_value() == "generated-webhook-secret"

    request, timeout = opener.requests[0]
    assert request.get_method() == "POST"
    assert request.data == b""
    assert timeout == 30
    assert unquote(urlsplit(request.full_url).path) == (
        "/app-manifests/temporary/code/conversions"
    )
    assert request.headers["X-github-api-version"] == "2022-11-28"

    with pytest.raises(GitHubAppManifestError, match="already used"):
        coordinator.complete(state=start.state, code="another-code")
    assert opener.outcomes == []


def test_manifest_conversion_custodies_credentials_and_restart_context_atomically() -> None:
    opener = _Opener([_payload()])
    coordinator = _coordinator(opener=opener)
    state = coordinator.begin(organization_login="atlas").state
    grant = coordinator.complete(state=state, code="code")
    private_target = KubernetesSecretTargetV1(
        namespace="fyralis", secret_name="github-atlas", secret_key="private-key.pem"
    )
    webhook_target = KubernetesSecretTargetV1(
        namespace="fyralis", secret_name="github-atlas", secret_key="webhook-secret"
    )
    context_target = KubernetesSecretTargetV1(
        namespace="fyralis", secret_name="github-atlas", secret_key="registration.json"
    )
    patches: list[bytes] = []
    custody = GitHubAppManifestCustodyV1(
        private_key_target=private_target,
        webhook_secret_target=webhook_target,
        context_target=context_target,
        patch_secret=lambda **values: patches.append(values["merge_patch"]),
    )
    context = GitHubAppRegistrationContextV1(
        connector_installation_id="github-atlas",
        installation_generation=2,
        github_app_id=grant.github_app_id,
        app_slug=grant.app_slug,
        app_html_url=grant.app_html_url,
        owner_id=grant.owner_id,
        owner_login=grant.owner_login,
        owner_type=grant.owner_type,
        private_key_reference=GitHubSecretReferenceV1(
            secret_id="secret://kubernetes/fyralis/github-atlas/private-key.pem"
        ),
        webhook_secret_reference=GitHubSecretReferenceV1(
            secret_id="secret://kubernetes/fyralis/github-atlas/webhook-secret"
        ),
    )

    assert custody.put(grant=grant, context=context) == (
        context.private_key_reference,
        context.webhook_secret_reference,
    )
    assert len(patches) == 1
    patch = json.loads(patches[0])
    restored = GitHubAppRegistrationContextV1.model_validate_json(
        base64.b64decode(patch["data"]["registration.json"]), strict=True
    )
    assert restored == context
    assert base64.b64decode(patch["data"]["private-key.pem"]) == (
        grant.private_key.get_secret_value().encode()
    )
    assert base64.b64decode(patch["data"]["webhook-secret"]) == (
        grant.webhook_secret.get_secret_value().encode()
    )
    assert grant.private_key.get_secret_value().encode() not in patches[0]
    assert grant.webhook_secret.get_secret_value().encode() not in patches[0]


def test_manifest_custody_rejects_split_secret_and_redacts_patch_failure() -> None:
    private_target = KubernetesSecretTargetV1(
        namespace="fyralis", secret_name="github-atlas", secret_key="private-key.pem"
    )
    with pytest.raises(ValueError, match="one Secret"):
        GitHubAppManifestCustodyV1(
            private_key_target=private_target,
            webhook_secret_target=KubernetesSecretTargetV1(
                namespace="fyralis", secret_name="other", secret_key="webhook-secret"
            ),
            context_target=KubernetesSecretTargetV1(
                namespace="fyralis", secret_name="github-atlas", secret_key="registration.json"
            ),
            patch_secret=lambda **_: None,
        )

    opener = _Opener([_payload()])
    coordinator = _coordinator(opener=opener)
    state = coordinator.begin(organization_login="atlas").state
    grant = coordinator.complete(state=state, code="code")
    context = GitHubAppRegistrationContextV1(
        connector_installation_id="github-atlas",
        installation_generation=2,
        github_app_id=grant.github_app_id,
        app_slug=grant.app_slug,
        app_html_url=grant.app_html_url,
        owner_id=grant.owner_id,
        owner_login=grant.owner_login,
        owner_type=grant.owner_type,
        private_key_reference=GitHubSecretReferenceV1(
            secret_id="secret://kubernetes/fyralis/github-atlas/private-key.pem"
        ),
        webhook_secret_reference=GitHubSecretReferenceV1(
            secret_id="secret://kubernetes/fyralis/github-atlas/webhook-secret"
        ),
    )

    def fail(**_: object) -> None:
        raise RuntimeError(grant.private_key.get_secret_value())

    custody = GitHubAppManifestCustodyV1(
        private_key_target=private_target,
        webhook_secret_target=KubernetesSecretTargetV1(
            namespace="fyralis", secret_name="github-atlas", secret_key="webhook-secret"
        ),
        context_target=KubernetesSecretTargetV1(
            namespace="fyralis", secret_name="github-atlas", secret_key="registration.json"
        ),
        patch_secret=fail,
    )
    with pytest.raises(SourceCredentialCustodyError) as captured:
        custody.put(grant=grant, context=context)
    assert grant.private_key.get_secret_value() not in str(captured.value)


def test_manifest_flow_supports_personal_owner_and_consumes_denial() -> None:
    coordinator = _coordinator(opener=_Opener([]))
    start = coordinator.begin(organization_login=None)
    assert start.registration_url == "https://github.com/settings/apps/new"

    with pytest.raises(GitHubAppManifestError, match="cancelled"):
        coordinator.deny(state=start.state)
    with pytest.raises(GitHubAppManifestError, match="already used"):
        coordinator.deny(state=start.state)


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        (_payload(permissions={"metadata": "read"}), "permissions or event"),
        (_payload(events=["issues"]), "permissions or event"),
        (_payload(owner={"id": 202, "login": "atlas", "type": "Enterprise"}), "ownership"),
        (_payload(pem="not-a-private-key"), "private key"),
        (_payload(id=True), "app identity"),
    ],
)
def test_manifest_flow_rejects_provider_drift(payload: bytes, message: str) -> None:
    coordinator = _coordinator(opener=_Opener([payload]))
    state = coordinator.begin(organization_login="atlas").state
    with pytest.raises(GitHubAppManifestError, match=message):
        coordinator.complete(state=state, code="code")


def test_manifest_flow_bounds_state_exchange_and_transport() -> None:
    with pytest.raises(GitHubAppManifestError, match="organization login"):
        _coordinator(opener=_Opener([])).begin(organization_login="bad/org")

    states = MemorySourceOAuthStateStoreV1()
    start_clock = FrozenClock(NOW)
    coordinator = _coordinator(opener=_Opener([]), states=states, clock=start_clock)
    state = coordinator.begin(organization_login="atlas").state
    expired = _coordinator(
        opener=_Opener([]),
        states=states,
        clock=FrozenClock(NOW + timedelta(minutes=56)),
    )
    with pytest.raises(GitHubAppManifestError, match="already used"):
        expired.complete(state=state, code="code")

    transport = _coordinator(opener=_Opener([URLError("offline")]))
    state = transport.begin(organization_login="atlas").state
    with pytest.raises(GitHubAppManifestError, match="transport"):
        transport.complete(state=state, code="code")

    oversized = _coordinator(opener=_Opener([b"x" * 1_048_577]))
    state = oversized.begin(organization_login="atlas").state
    with pytest.raises(GitHubAppManifestError, match="byte bound"):
        oversized.complete(state=state, code="code")


def test_manifest_response_rejects_duplicate_json_fields_without_leaking_secrets() -> None:
    raw = b'{"id":1,"id":2,"pem":"secret-private-key"}'
    coordinator = _coordinator(opener=_Opener([raw]))
    state = coordinator.begin(organization_login="atlas").state
    with pytest.raises(GitHubAppManifestError, match="malformed manifest JSON") as captured:
        coordinator.complete(state=state, code="code")
    assert "secret-private-key" not in str(captured.value)
