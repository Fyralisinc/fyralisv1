from __future__ import annotations

import base64
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionSnapshotV1,
    SourceConnectionStateV1,
    SourceConnectionTransitionReceiptV1,
)
from fyralis.app.source_oauth_state import MemorySourceOAuthStateStoreV1
from fyralis.app.source_onboarding_github_runtime import (
    GitHubOnboardingPolicyV1,
    GitHubSourceOnboardingRuntimeConfigV1,
    compose_github_source_onboarding_runtime_v1,
)
from fyralis.connectors.github import (
    GitHubAccountTypeV1,
    GitHubCapabilityV1,
    GitHubInstallationAuthorityV1,
    GitHubSecretReferenceV1,
)
from fyralis.connectors.http import SourceHttpLimitsV1
from fyralis.foundation import FrozenClock

NOW = datetime(2026, 11, 7, 10, 0, tzinfo=UTC)
ORIGIN = "https://fyralis.example"


class _Store:
    """Provider-free durable-store double preserved across runtime reconstruction."""

    def __init__(self) -> None:
        self.snapshot: SourceConnectionSnapshotV1 | None = None
        self.receipts: tuple[SourceConnectionTransitionReceiptV1, ...] = ()
        self.states = MemorySourceOAuthStateStoreV1()
        self.generations: dict[
            int, tuple[SourceConnectionSnapshotV1, tuple[SourceConnectionTransitionReceiptV1, ...]]
        ] = {}

    def latest_generation(self, *, connector_installation_id, minimum_generation):  # type: ignore[no-untyped-def]
        return max([minimum_generation, *self.generations])

    def start_successor(self, *, connector_installation_id, predecessor_generation):  # type: ignore[no-untyped-def]
        prior = self.load(
            connector_installation_id=connector_installation_id,
            installation_generation=predecessor_generation,
        )
        assert prior is not None and prior.snapshot.state is SourceConnectionStateV1.DISCONNECTED
        generation = predecessor_generation + 1
        if generation not in self.generations:
            new = SourceConnectionLifecycleV1(
                connector_installation_id=connector_installation_id,
                installation_generation=generation,
                canary_item_limit=prior.snapshot.canary_item_limit,
            )
            self.generations[generation] = (new.snapshot, ())
        return self.load(
            connector_installation_id=connector_installation_id, installation_generation=generation
        )

    def oauth_state_store(self, **_kwargs):  # type: ignore[no-untyped-def]
        return self.states

    def load(
        self, *, connector_installation_id: str, installation_generation: int
    ) -> SourceConnectionLifecycleV1 | None:
        if installation_generation in self.generations:
            snapshot, receipts = self.generations[installation_generation]
            return SourceConnectionLifecycleV1.restore(
                snapshot=snapshot, receipts=receipts, commit_transition=self.commit_transition
            )
        if self.snapshot is None:
            return None
        assert self.snapshot.connector_installation_id == connector_installation_id
        assert self.snapshot.installation_generation == installation_generation
        return SourceConnectionLifecycleV1.restore(
            snapshot=self.snapshot,
            receipts=self.receipts,
            commit_transition=self.commit_transition,
        )

    def commit_transition(
        self,
        previous: SourceConnectionSnapshotV1,
        replacement: SourceConnectionSnapshotV1,
        receipt: SourceConnectionTransitionReceiptV1,
    ) -> None:
        if previous.installation_generation in self.generations:
            self.snapshot, self.receipts = self.generations[previous.installation_generation]
        if self.snapshot is not None:
            assert previous == self.snapshot
        else:
            assert previous.state is SourceConnectionStateV1.SETUP
        assert receipt.sequence == len(self.receipts) + 1
        self.snapshot = replacement
        self.receipts += (receipt,)
        self.generations[replacement.installation_generation] = (self.snapshot, self.receipts)


class _Response:
    def __init__(self, body: bytes, *, status: int = 200) -> None:
        self._body = body
        self.status = status

    def __enter__(self) -> _Response:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self, size: int = -1) -> bytes:
        return self._body[:size]


class _Opener:
    def __init__(self, outcomes: list[bytes | tuple[int, bytes]]) -> None:
        self.outcomes = outcomes
        self.requests: list[Request] = []

    def open(self, request: Request, *, timeout: float) -> _Response:
        del timeout
        self.requests.append(request)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, tuple):
            return _Response(outcome[1], status=outcome[0])
        return _Response(outcome)


def _pem() -> bytes:
    key = rsa.generate_private_key(public_exponent=65_537, key_size=2048)
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )


def _reference(namespace: str, name: str, key: str) -> GitHubSecretReferenceV1:
    return GitHubSecretReferenceV1(secret_id=f"secret://kubernetes/{namespace}/{name}/{key}")


def _authority() -> GitHubInstallationAuthorityV1:
    return GitHubInstallationAuthorityV1(
        tenant_id="tenant-atlas",
        source_instance_id="github:atlas",
        connector_installation_id="github-atlas",
        installation_generation=2,
        enabled=False,
        github_app_id=1001,
        provider_installation_id=2001,
        provider_account_id=3001,
        provider_account_type=GitHubAccountTypeV1.ORGANIZATION,
        allowed_repository_ids=(501, 902),
        approved_closed_history_days=365,
        enabled_capabilities=(
            GitHubCapabilityV1.CONTENTS,
            GitHubCapabilityV1.ISSUES,
            GitHubCapabilityV1.METADATA,
            GitHubCapabilityV1.PULL_REQUESTS,
        ),
        credential_private_key_reference=_reference(
            "fyralis", "github-private-key", "private-key.pem"
        ),
        webhook_secret_reference=_reference("fyralis", "github-webhook", "webhook-secret"),
        github_api_version="2022-11-28",
        normalizer_policy_version="github-normalizer-v1",
        adapter_policy_version="github-adapter-v1",
        graph_policy_version="github-graph-v1",
    )


def _config(tmp_path: Path) -> GitHubSourceOnboardingRuntimeConfigV1:
    private_root = tmp_path / "mounted-private"
    webhook_root = tmp_path / "mounted-webhook"
    private_root.mkdir()
    webhook_root.mkdir()
    (private_root / "private-key.pem").write_bytes(_pem())
    (webhook_root / "webhook-secret").write_text("synthetic-webhook-secret")
    return GitHubSourceOnboardingRuntimeConfigV1(
        authority=_authority(),
        http_limits=SourceHttpLimitsV1(
            request_timeout_seconds=2,
            max_attempts=1,
            max_retry_after_seconds=0,
            max_response_bytes=64 * 1024,
        ),
        canary_item_limit=1,
        page_size=100,
        max_pages=2,
        max_requests=4,
        private_key_namespace="fyralis",
        private_key_secret_name="github-private-key",
        private_key_mount_root=private_root,
        webhook_namespace="fyralis",
        webhook_secret_name="github-webhook",
        webhook_mount_root=webhook_root,
        disabled_authority_path=tmp_path / "disabled/github-installation.json",
        activation_directory=tmp_path / "active",
    )


def _token(repository_ids: tuple[int, ...]) -> bytes:
    return json.dumps(
        {
            "token": "ghs_runtime_secret",
            "expires_at": (NOW + timedelta(minutes=60)).isoformat().replace("+00:00", "Z"),
            "permissions": {
                "contents": "read",
                "issues": "read",
                "metadata": "read",
                "pull_requests": "read",
            },
            "repository_selection": "selected",
            "repositories": [{"id": value} for value in reversed(repository_ids)],
        }
    ).encode()


def _work_page() -> bytes:
    return json.dumps(
        [
            {
                "id": 701,
                "number": 1,
                "title": "Design partner canary",
                "body": "Bounded work content",
                "state": "open",
                "labels": [],
                "user": {"id": 8, "login": "admin", "type": "User"},
                "created_at": "2026-11-01T10:00:00Z",
                "updated_at": "2026-11-07T10:00:00Z",
            }
        ]
    ).encode()


def _repositories(repository_ids: tuple[int, ...]) -> bytes:
    return json.dumps(
        {
            "total_count": len(repository_ids),
            "repositories": [
                {
                    "id": value,
                    "name": f"repo-{value}",
                    "full_name": f"atlas/repo-{value}",
                    "owner": {"id": 3001, "type": "Organization"},
                }
                for value in repository_ids
            ],
        }
    ).encode()


def _post(app, path: str, **fields: str) -> None:  # type: ignore[no-untyped-def]
    payload = {"csrf_token": "csrf", "generation": "2", **fields}
    response = app.handle(
        "POST",
        path,
        {"origin": ORIGIN, "content-type": "application/x-www-form-urlencoded"},
        urlencode(payload, doseq=True).encode(),
        csrf_token="csrf",
    )
    assert response.status == 303, response.body.decode()


def test_runtime_uses_mounted_secrets_native_reads_and_restarts_exactly(
    tmp_path: Path,
) -> None:
    config = _config(tmp_path)
    opener = _Opener(
        [
            _token((501, 902)),
            _repositories((501, 902)),
            _token((501,)),
            _work_page(),
            _token((501, 902)),
            _repositories((501, 902)),
        ]
    )
    store = _Store()
    patches: list[str] = []

    def patch_secret(*, target, merge_patch):  # type: ignore[no-untyped-def]
        patches.append(target.secret_key)
        raw = base64.b64decode(json.loads(merge_patch)["data"][target.secret_key])
        root = (
            config.private_key_mount_root
            if target == config.private_key_target()
            else config.webhook_mount_root
        )
        (root / target.secret_key).write_bytes(raw)

    runtime = compose_github_source_onboarding_runtime_v1(
        config,
        origin=ORIGIN,
        store=store,  # type: ignore[arg-type]
        opener=opener,
        clock=FrozenClock(NOW),
        sleep=lambda _delay: None,
        patch_secret=patch_secret,
    )

    _post(runtime.mounted_app, "/connect")
    _post(runtime.mounted_app, "/selection", repository_id="501")
    _post(runtime.mounted_app, "/canary")
    assert runtime.binding.lifecycle.snapshot.canary_item_count == 1
    _post(runtime.mounted_app, "/ready")
    _post(runtime.mounted_app, "/activate")

    assert runtime.binding.lifecycle.snapshot.state is SourceConnectionStateV1.ACTIVE
    disabled = GitHubInstallationAuthorityV1.model_validate_json(
        config.disabled_authority_path.read_bytes(), strict=True
    )
    enabled_path = config.activation_directory / "github-installation.json"
    enabled = GitHubInstallationAuthorityV1.model_validate_json(
        enabled_path.read_bytes(), strict=True
    )
    assert disabled.enabled is False and disabled.allowed_repository_ids == (501,)
    assert enabled.enabled is True and enabled.allowed_repository_ids == (501,)
    assert config.disabled_authority_path.stat().st_mode & 0o077 == 0
    assert enabled_path.stat().st_mode & 0o077 == 0

    restarted = compose_github_source_onboarding_runtime_v1(
        config,
        origin=ORIGIN,
        store=store,  # type: ignore[arg-type]
        opener=opener,
        clock=FrozenClock(NOW),
        sleep=lambda _delay: None,
        patch_secret=patch_secret,
    )
    assert restarted.binding.lifecycle.snapshot.state is SourceConnectionStateV1.ACTIVE
    assert opener.outcomes == []

    assert [request.get_method() for request in opener.requests] == [
        "POST",
        "GET",
        "POST",
        "GET",
        "POST",
        "GET",
    ]
    assert json.loads(opener.requests[2].data or b"{}")["repository_ids"] == [501]

    stored_text = config.disabled_authority_path.read_text() + enabled_path.read_text()
    assert "PRIVATE KEY" not in stored_text
    assert "ghs_runtime_secret" not in stored_text
    assert store.snapshot is not None
    durable_text = store.snapshot.model_dump_json() + "".join(
        receipt.model_dump_json() for receipt in store.receipts
    )
    assert "ghs_runtime_secret" not in durable_text

    opener.outcomes.append((202, b""))
    _post(restarted.mounted_app, "/disconnect")
    assert restarted.binding.lifecycle.snapshot.state is SourceConnectionStateV1.DISCONNECTED
    assert opener.requests[-1].get_method() == "DELETE"
    assert patches == ["private-key.pem", "webhook-secret"]
    assert (config.private_key_mount_root / "private-key.pem").read_text().startswith("revoked-")
    assert (config.webhook_mount_root / "webhook-secret").read_text().startswith("revoked-")
    disconnected = compose_github_source_onboarding_runtime_v1(
        config,
        origin=ORIGIN,
        store=store,  # type: ignore[arg-type]
        opener=opener,
        clock=FrozenClock(NOW),
        sleep=lambda _delay: None,
        patch_secret=patch_secret,
    )
    assert disconnected.binding.lifecycle.snapshot.state is SourceConnectionStateV1.DISCONNECTED
    assert opener.outcomes == []


@pytest.mark.parametrize(
    "backend", ["memory", pytest.param("postgres", marks=pytest.mark.postgres)]
)
def test_guided_runtime_registration_restart_discovery_and_activation(
    tmp_path: Path,
    request: pytest.FixtureRequest,
    backend: str,
) -> None:
    from tests.app.test_source_onboarding_github_manifest import _payload

    legacy = _config(tmp_path)
    policy_fields = set(GitHubOnboardingPolicyV1.model_fields)
    policy = GitHubOnboardingPolicyV1.model_validate(
        {key: value for key, value in _authority().model_dump().items() if key in policy_fields}
    )
    values = legacy.model_dump()
    values.update(
        authority=None,
        policy=policy,
        webhook_secret_name=legacy.private_key_secret_name,
        webhook_mount_root=legacy.private_key_mount_root,
    )
    config = GitHubSourceOnboardingRuntimeConfigV1.model_validate(values)
    if backend == "postgres":
        from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1

        store = PostgresSourceConnectionStoreV1(
            request.getfixturevalue("connection_factory"), tenant_id="tenant-atlas"
        )
    else:
        store = _Store()
    pem = _pem().decode()
    opener = _Opener(
        [
            (
                201,
                _payload(
                    permissions={
                        "contents": "read",
                        "issues": "read",
                        "metadata": "read",
                        "pull_requests": "read",
                    },
                    id=1001,
                    pem=pem,
                    owner={"id": 3001, "login": "atlas", "type": "Organization"},
                ),
            )
        ]
    )
    patches: list[bytes] = []
    delay_projection = True

    def patch_secret(*, target, merge_patch):  # type: ignore[no-untyped-def]
        patches.append(merge_patch)
        if not delay_projection:
            for key, value in json.loads(merge_patch)["data"].items():
                (config.private_key_mount_root / key).write_bytes(base64.b64decode(value))

    def compose():  # type: ignore[no-untyped-def]
        return compose_github_source_onboarding_runtime_v1(
            config,
            origin=ORIGIN,
            store=store,
            opener=opener,  # type: ignore[arg-type]
            clock=FrozenClock(NOW),
            patch_secret=patch_secret,
            sleep=lambda _: None,
        )

    runtime = compose()
    response = runtime.mounted_app.handle(
        "POST",
        "/manifest",
        {"origin": ORIGIN, "content-type": "application/x-www-form-urlencoded"},
        urlencode(
            {
                "csrf_token": "csrf",
                "generation": "2",
                "owner_kind": "organization",
                "organization_login": "atlas",
            }
        ).encode(),
        csrf_token="csrf",
    )
    assert response.status == 200
    import re

    state = re.search(r'name="state" value="([^"]+)"', response.body.decode())
    assert state is not None
    callback = runtime.mounted_app.handle(
        "GET",
        "/manifest/callback?" + urlencode({"state": state.group(1), "code": "code"}),
        {},
        b"",
        csrf_token="csrf",
    )
    assert callback.status == 303
    assert len(patches) == 1
    pending = runtime.mounted_app.handle(
        "POST",
        "/connect",
        {"origin": ORIGIN, "content-type": "application/x-www-form-urlencoded"},
        urlencode({"csrf_token": "csrf", "generation": "2"}).encode(),
        csrf_token="csrf",
    )
    assert pending.status == 400
    assert b"still updating in Kubernetes" in pending.body
    assert b"do not need to recreate" in pending.body
    assert opener.outcomes == []
    assert runtime.binding.current_lifecycle().snapshot.state is SourceConnectionStateV1.SETUP
    assert not config.disabled_authority_path.with_name("github-candidate.json").exists()
    delay_projection = False
    for key, value in json.loads(patches[0])["data"].items():
        (config.private_key_mount_root / key).write_bytes(base64.b64decode(value))
    runtime = compose()
    assert (
        b"installations/new"
        in runtime.mounted_app.handle("GET", "/", {}, b"", csrf_token="csrf").body
    )
    events = [
        "issue_comment",
        "issues",
        "pull_request",
        "pull_request_review",
        "pull_request_review_comment",
        "push",
        "repository",
    ]
    opener.outcomes.append(b"[]")
    missing_installation = runtime.mounted_app.handle(
        "POST",
        "/connect",
        {"origin": ORIGIN, "content-type": "application/x-www-form-urlencoded"},
        urlencode({"csrf_token": "csrf", "generation": "2"}).encode(),
        csrf_token="csrf",
    )
    assert missing_installation.status == 400
    assert b"organization owner must approve" in missing_installation.body
    assert b"installations/new" in missing_installation.body
    assert runtime.binding.current_lifecycle().snapshot.state is SourceConnectionStateV1.SETUP
    assert not config.disabled_authority_path.with_name("github-candidate.json").exists()
    opener.outcomes.extend(
        [
            json.dumps(
                [
                    {
                        "id": 2001,
                        "app_id": 1001,
                        "account": {"id": 3001, "login": "atlas", "type": "Organization"},
                        "repository_selection": "selected",
                        "suspended_at": None,
                        "permissions": {
                            "contents": "read",
                            "issues": "read",
                            "metadata": "read",
                            "pull_requests": "read",
                        },
                        "events": events,
                    }
                ]
            ).encode(),
            _token((501, 902)),
            _repositories((501, 902)),
            _token((501,)),
            _work_page(),
        ]
    )
    _post(runtime.mounted_app, "/connect")
    _post(runtime.mounted_app, "/selection", repository_id="501")
    _post(runtime.mounted_app, "/canary")
    _post(runtime.mounted_app, "/ready")
    _post(runtime.mounted_app, "/activate")
    assert runtime.binding.lifecycle.snapshot.state is SourceConnectionStateV1.ACTIVE
    opener.outcomes.extend([_token((501, 902)), _repositories((501, 902))])
    restarted = compose()
    assert restarted.binding.lifecycle.snapshot.state is SourceConnectionStateV1.ACTIVE
    assert opener.outcomes == []

    external = store.load(connector_installation_id="github-atlas", installation_generation=2)
    assert external is not None
    external.require_action(installation_generation=2)
    page = restarted.mounted_app.handle("GET", "/", {}, b"", csrf_token="csrf")
    assert page.status == 200 and b"Retry GitHub uninstall" in page.body
    assert (
        restarted.binding.current_lifecycle().snapshot.state
        is SourceConnectionStateV1.ACTION_REQUIRED
    )

    opener.outcomes.append((202, b""))
    _post(restarted.mounted_app, "/disconnect")
    old = store.load(connector_installation_id="github-atlas", installation_generation=2)
    assert old is not None and old.snapshot.state is SourceConnectionStateV1.DISCONNECTED
    _post(restarted.mounted_app, "/reconnect")
    from fyralis.app.source_onboarding_admin import SourceOnboardingAdminService

    hub = SourceOnboardingAdminService(bindings={"github": restarted.binding})
    assert hub.get_source("github").generation == 3
    with pytest.raises(ValueError):
        old.activate(installation_generation=2)
    successor = compose()
    assert successor.binding.current_lifecycle().snapshot.installation_generation == 3
    assert successor.binding.current_lifecycle().snapshot.state is SourceConnectionStateV1.SETUP
    assert (
        store.start_successor(
            connector_installation_id="github-atlas", predecessor_generation=2
        ).snapshot.installation_generation
        == 3
    )

    def post_new(path: str, **extra: str):  # type: ignore[no-untyped-def]
        return successor.mounted_app.handle(
            "POST",
            path,
            {"origin": ORIGIN, "content-type": "application/x-www-form-urlencoded"},
            urlencode({"csrf_token": "csrf", "generation": "3", **extra}).encode(),
            csrf_token="csrf",
        )

    assert (
        successor.mounted_app.handle(
            "POST",
            "/activate",
            {"origin": ORIGIN, "content-type": "application/x-www-form-urlencoded"},
            urlencode({"csrf_token": "csrf", "generation": "2"}).encode(),
            csrf_token="csrf",
        ).status
        == 400
    )
    response = post_new("/manifest", owner_kind="organization", organization_login="atlas")
    assert response.status == 200
    state = re.search(r'name="state" value="([^"]+)"', response.body.decode())
    assert state is not None
    opener.outcomes.append(
        (
            201,
            _payload(
                id=1001,
                pem=_pem().decode(),
                owner={"id": 3001, "login": "atlas", "type": "Organization"},
                permissions={
                    "contents": "read",
                    "issues": "read",
                    "metadata": "read",
                    "pull_requests": "read",
                },
            ),
        )
    )
    assert (
        successor.mounted_app.handle(
            "GET",
            "/manifest/callback?" + urlencode({"state": state.group(1), "code": "successor-code"}),
            {},
            b"",
            csrf_token="csrf",
        ).status
        == 303
    )
    successor = compose()
    opener.outcomes.extend(
        [
            json.dumps(
                [
                    {
                        "id": 2002,
                        "app_id": 1001,
                        "account": {"id": 3001, "login": "atlas", "type": "Organization"},
                        "repository_selection": "selected",
                        "suspended_at": None,
                        "permissions": {
                            "contents": "read",
                            "issues": "read",
                            "metadata": "read",
                            "pull_requests": "read",
                        },
                        "events": events,
                    }
                ]
            ).encode(),
            _token((501, 902)),
            _repositories((501, 902)),
            _token((501,)),
            _work_page(),
        ]
    )
    for path, extra in [
        ("/connect", {}),
        ("/selection", {"repository_id": "501"}),
        ("/canary", {}),
        ("/ready", {}),
        ("/activate", {}),
    ]:
        assert post_new(path, **extra).status == 303
    opener.outcomes.extend([_token((501, 902)), _repositories((501, 902))])
    successor = compose()
    assert successor.binding.current_lifecycle().snapshot.state is SourceConnectionStateV1.ACTIVE
    assert successor.binding.current_lifecycle().snapshot.installation_generation == 3
    assert (
        store.load(
            connector_installation_id="github-atlas", installation_generation=2
        ).snapshot.state
        is SourceConnectionStateV1.DISCONNECTED
    )
    assert (config.for_generation(3).activation_directory / "github-installation.json").is_file()
    assert opener.outcomes == []


def test_runtime_config_rejects_secret_reference_or_provider_bound_mismatch(
    tmp_path: Path,
) -> None:
    config = _config(tmp_path)
    with pytest.raises(ValueError, match="deployment boundary"):
        GitHubSourceOnboardingRuntimeConfigV1.model_validate(
            config.model_copy(
                update={
                    "authority": config.authority.model_copy(
                        update={
                            "credential_private_key_reference": GitHubSecretReferenceV1(
                                secret_id="secret://kubernetes/other/key/private-key.pem"
                            )
                        }
                    )
                }
            ).model_dump(mode="python"),
            strict=True,
        )

    repositories = tuple(range(1, 502))
    with pytest.raises(ValueError, match="deployment boundary"):
        GitHubSourceOnboardingRuntimeConfigV1.model_validate(
            config.model_copy(
                update={
                    "authority": config.authority.model_copy(
                        update={"allowed_repository_ids": repositories}
                    )
                }
            ).model_dump(mode="python"),
            strict=True,
        )
