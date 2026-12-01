from __future__ import annotations

from urllib.parse import urlencode

import pytest
from pydantic import SecretStr

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionGenerationError,
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
)
from fyralis.app.source_onboarding import TrialOnboardingError
from fyralis.app.source_onboarding_admin_http import (
    SourceOnboardingAdminHttpApp,
    SourceOnboardingAdminHttpResponse,
)
from fyralis.app.source_onboarding_github import GitHubSourceOnboardingBridgeV1
from fyralis.app.source_onboarding_github_guided import GitHubGuidedSourceOnboardingV1
from fyralis.app.source_onboarding_github_http import GitHubSourceOnboardingHttpApp
from fyralis.app.source_onboarding_github_manifest import (
    GitHubAppManifestGrantV1,
    GitHubAppManifestStartV1,
    GitHubAppRegistrationContextV1,
)
from fyralis.connectors.github import (
    GitHubAccountTypeV1,
    GitHubCapabilityV1,
    GitHubDiscoveredRepositoryV1,
    GitHubDiscoveryResultV1,
    GitHubInstallationAuthorityV1,
    GitHubSecretReferenceV1,
)

ORIGIN = "https://fyralis.example"


def _reference(key: str) -> GitHubSecretReferenceV1:
    return GitHubSecretReferenceV1(secret_id=f"secret://kubernetes/fyralis/github-atlas/{key}")


def _context() -> GitHubAppRegistrationContextV1:
    return GitHubAppRegistrationContextV1(
        connector_installation_id="github-atlas",
        installation_generation=2,
        github_app_id=101,
        app_slug="fyralis-atlas",
        app_html_url="https://github.com/apps/fyralis-atlas",
        owner_id=202,
        owner_login="atlas",
        owner_type=GitHubAccountTypeV1.ORGANIZATION,
        private_key_reference=_reference("private-key.pem"),
        webhook_secret_reference=_reference("webhook-secret"),
    )


def _authority() -> GitHubInstallationAuthorityV1:
    return GitHubInstallationAuthorityV1(
        tenant_id="tenant-atlas",
        source_instance_id="github:atlas",
        connector_installation_id="github-atlas",
        installation_generation=2,
        enabled=False,
        github_app_id=101,
        provider_installation_id=303,
        provider_account_id=202,
        provider_account_type=GitHubAccountTypeV1.ORGANIZATION,
        allowed_repository_ids=(501, 902),
        approved_closed_history_days=365,
        enabled_capabilities=(
            GitHubCapabilityV1.CONTENTS,
            GitHubCapabilityV1.ISSUES,
            GitHubCapabilityV1.METADATA,
        ),
        credential_private_key_reference=_reference("private-key.pem"),
        webhook_secret_reference=_reference("webhook-secret"),
        github_api_version="2022-11-28",
        normalizer_policy_version="github-normalizer-v1",
        adapter_policy_version="github-adapter-v1",
        graph_policy_version="github-graph-v1",
    )


def _discovery() -> GitHubDiscoveryResultV1:
    return GitHubDiscoveryResultV1(
        installation_generation=2,
        repositories=tuple(
            GitHubDiscoveredRepositoryV1(
                repository_id=value,
                name=f"repo-{value}",
                full_name=f"atlas/repo-{value}",
                owner_id=202,
                owner_type=GitHubAccountTypeV1.ORGANIZATION,
            )
            for value in (501, 902)
        ),
        ignored_repository_ids=(),
    )


class _Manifest:
    def __init__(self) -> None:
        self.organization_logins: list[str | None] = []
        self.completions: list[tuple[str, str]] = []

    def begin(self, *, organization_login: str | None) -> GitHubAppManifestStartV1:
        self.organization_logins.append(organization_login)
        return GitHubAppManifestStartV1(
            registration_url=(
                "https://github.com/organizations/atlas/settings/apps/new"
                if organization_login
                else "https://github.com/settings/apps/new"
            ),
            state="manifest-state",
            manifest_json='{"name":"Fyralis Atlas"}',
        )

    def complete(self, *, state: str, code: str) -> GitHubAppManifestGrantV1:
        self.completions.append((state, code))
        return GitHubAppManifestGrantV1(
            github_app_id=101,
            app_slug="fyralis-atlas",
            app_html_url="https://github.com/apps/fyralis-atlas",
            owner_id=202,
            owner_login="atlas",
            owner_type=GitHubAccountTypeV1.ORGANIZATION,
            private_key=SecretStr("generated-private-key"),
            webhook_secret=SecretStr("generated-webhook-secret"),
        )

    def deny(self, *, state: str) -> None:
        raise RuntimeError(state)


class _Custody:
    def __init__(self) -> None:
        self.contexts: list[GitHubAppRegistrationContextV1] = []

    def put(self, *, grant, context):  # type: ignore[no-untyped-def]
        del grant
        self.contexts.append(context)
        return context.private_key_reference, context.webhook_secret_reference


def _guided() -> tuple[GitHubGuidedSourceOnboardingV1, _Manifest, _Custody, list[object]]:
    lifecycle = SourceConnectionLifecycleV1(
        connector_installation_id="github-atlas",
        installation_generation=2,
        canary_item_limit=1,
    )
    manifest = _Manifest()
    custody = _Custody()
    persisted: list[object] = []

    def build_bridge(
        candidate: GitHubInstallationAuthorityV1,
        first: GitHubDiscoveryResultV1 | None,
    ) -> GitHubSourceOnboardingBridgeV1:
        return GitHubSourceOnboardingBridgeV1(
            lifecycle=lifecycle,
            authority_template=candidate,
            verify_installation=lambda _authority: first or _discovery(),
            run_bounded_canary=lambda _authority, limit: limit,
            persist_authority=lambda authority: persisted.append(authority),
        )

    guided = GitHubGuidedSourceOnboardingV1(
        lifecycle=lifecycle,
        manifest=manifest,  # type: ignore[arg-type]
        custody=custody,  # type: ignore[arg-type]
        build_context=lambda _grant: _context(),
        load_context=lambda: None,
        discover_candidate=lambda _context: (_authority(), _discovery()),
        persist_candidate=lambda authority: persisted.append(("candidate", authority)),
        load_candidate=_authority,
        build_bridge=build_bridge,
    )
    return guided, manifest, custody, persisted


def test_guided_controller_custodies_then_derives_candidate_before_existing_lifecycle() -> None:
    guided, manifest, custody, persisted = _guided()
    start = guided.begin_manifest(organization_login="atlas")
    assert start.state == "manifest-state"
    guided.complete_manifest(state=start.state, code="conversion-code")
    assert manifest.completions == [("manifest-state", "conversion-code")]
    assert custody.contexts == [_context()]
    assert guided.lifecycle.snapshot.state is SourceConnectionStateV1.SETUP

    assert guided.connect(installation_generation=2) == (501, 902)
    assert persisted[0] == ("candidate", _authority())
    assert guided.lifecycle.snapshot.state is SourceConnectionStateV1.AUTHORITY_VERIFIED
    assert guided.inventory is not None

    assert guided.select_repositories(installation_generation=2, repository_ids=(501,)) == (501,)
    assert guided.run_canary(installation_generation=2) == 1
    guided.mark_ready(installation_generation=2)
    enabled = guided.activate(installation_generation=2)
    assert enabled.enabled is True
    assert enabled.allowed_repository_ids == (501,)


def test_guided_http_posts_exact_manifest_and_handles_authenticated_callback() -> None:
    guided, manifest, custody, _persisted = _guided()
    app = GitHubSourceOnboardingHttpApp(
        guided,
        installation_generation=2,
        origin=ORIGIN,
        manifest_setup=guided,
    )
    page = app.handle("GET", "/", {}, b"", csrf_token="csrf")
    assert page.status == 200
    assert b"Create a private GitHub App" in page.body

    response = app.handle(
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
    assert response.headers["X-Fyralis-Form-Action"] == "https://github.com"
    assert b'action="https://github.com/organizations/atlas/settings/apps/new"' in response.body
    assert b'name="manifest" value="{&quot;name&quot;:&quot;Fyralis Atlas&quot;}"' in response.body
    assert manifest.organization_logins == ["atlas"]

    callback = app.handle(
        "GET",
        "/manifest/callback?state=manifest-state&code=conversion-code",
        {},
        b"",
        csrf_token="csrf",
    )
    assert callback.status == 303
    assert custody.contexts == [_context()]
    installed = app.handle("GET", "/", {}, b"", csrf_token="csrf")
    assert b"https://github.com/apps/fyralis-atlas/installations/new" in installed.body


def test_admin_shell_allows_only_the_reviewed_github_manifest_form_origin() -> None:
    response = SourceOnboardingAdminHttpApp._secure_mounted_response(
        SourceOnboardingAdminHttpResponse(
            status=200,
            headers={
                "Content-Type": "text/html; charset=utf-8",
                "X-Fyralis-Form-Action": "https://github.com",
            },
            body=b"<html><head></head><body></body></html>",
        )
    )
    assert "X-Fyralis-Form-Action" not in response.headers
    assert "form-action 'self' https://github.com" in response.headers["Content-Security-Policy"]

    rejected = SourceOnboardingAdminHttpApp._secure_mounted_response(
        SourceOnboardingAdminHttpResponse(
            status=200,
            headers={
                "Content-Type": "text/html; charset=utf-8",
                "X-Fyralis-Form-Action": "https://attacker.example",
            },
            body=b"<html><head></head><body></body></html>",
        )
    )
    assert rejected.headers["Content-Security-Policy"].find("attacker.example") == -1


def test_stale_generation_cannot_discover_or_persist_candidate() -> None:
    guided, _manifest, _custody, persisted = _guided()
    guided._load_context = _context
    calls: list[object] = []
    guided._discover_candidate = lambda context: (
        calls.append(context) or _authority(),
        _discovery(),
    )
    with pytest.raises(SourceConnectionGenerationError):
        guided.connect(installation_generation=1)
    assert calls == []
    assert persisted == []
    assert guided.lifecycle.snapshot.state is SourceConnectionStateV1.SETUP


def test_saved_registration_recovers_and_discovery_failure_can_be_corrected() -> None:
    guided, manifest, custody, persisted = _guided()
    guided._load_context = _context
    attempts = 0

    def discover(context):  # type: ignore[no-untyped-def]
        nonlocal attempts
        attempts += 1
        assert context == _context()
        if attempts == 1:
            raise TrialOnboardingError("Install the App for the reviewed organization")
        return _authority(), _discovery()

    guided._discover_candidate = discover
    with pytest.raises(TrialOnboardingError, match="Install the App"):
        guided.connect(installation_generation=2)
    assert persisted == []
    assert guided.lifecycle.snapshot.state is SourceConnectionStateV1.SETUP
    assert guided.connect(installation_generation=2) == (501, 902)
    assert guided.lifecycle.snapshot.state is SourceConnectionStateV1.AUTHORITY_VERIFIED
    assert manifest.completions == []
    assert custody.contexts == []


@pytest.mark.parametrize(
    "change", [{"installation_generation": 3}, {"connector_installation_id": "github-other"}]
)
def test_foreign_saved_registration_is_rejected_before_discovery(change) -> None:  # type: ignore[no-untyped-def]
    guided, _manifest, _custody, persisted = _guided()
    guided._load_context = lambda: _context().model_copy(update=change)
    with pytest.raises(TrialOnboardingError, match="current generation"):
        guided.connect(installation_generation=2)
    assert persisted == []


@pytest.mark.parametrize(
    "change",
    [
        {"github_app_id": 999},
        {"provider_account_id": 999},
        {"enabled": True},
        {"allowed_repository_ids": (501,)},
    ],
)
def test_discovered_candidate_must_match_saved_registration_before_persistence(change) -> None:  # type: ignore[no-untyped-def]
    guided, _manifest, _custody, persisted = _guided()
    guided._load_context = _context
    guided._discover_candidate = lambda _context: (
        _authority().model_copy(update=change),
        _discovery(),
    )
    with pytest.raises(TrialOnboardingError, match="registration authority"):
        guided.connect(installation_generation=2)
    assert persisted == []
    assert guided.lifecycle.snapshot.state is SourceConnectionStateV1.SETUP
