from __future__ import annotations

import base64
import json
from collections.abc import Callable
from pathlib import Path
from typing import cast

import pytest
from psycopg import Connection
from pydantic import SecretStr

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding import TrialOnboardingError
from fyralis.app.source_onboarding_credential_custody import (
    KubernetesSecretTargetV1,
    KubernetesSourceCredentialStoreV1,
    SourceOnboardingCredentialEntryV1,
)
from fyralis.app.source_onboarding_jira import JiraSourceOnboardingBridgeV1
from fyralis.app.source_onboarding_jira_oauth import JiraOAuthGrantV1, JiraOAuthSiteV1
from tests.connectors.test_source_http import mock_source

FIXTURES = Path(__file__).parents[1] / "connectors" / "fixtures" / "jira" / "trial_v2"
TOKEN_BUNDLE = SecretStr(
    json.dumps(
        {
            "access_token": "synthetic-jira-token",
            "expires_at": "2030-01-01T01:00:00Z",
            "expires_in": 3600,
            "issued_at": "2030-01-01T00:00:00Z",
            "refresh_token": "synthetic-jira-refresh",
            "schema_version": "jira-oauth-token-pair-v1",
            "token_type": "Bearer",
        },
        sort_keys=True,
        separators=(",", ":"),
    )
)
SITE = JiraOAuthSiteV1(
    cloud_id="cloud-123",
    name="Synthetic Jira",
    site_url="https://synthetic.atlassian.net",
)


class StubJiraOAuth:
    token_bundle = TOKEN_BUNDLE

    def begin(self) -> str:
        return "https://auth.atlassian.invalid/authorize?state=one-use-state"

    def complete(self, *, state: str, code: str) -> JiraOAuthGrantV1:
        assert (state, code) == ("one-use-state", "provider-code")
        return JiraOAuthGrantV1(token_bundle=self.token_bundle, sites=(SITE,))

    def deny(self, *, state: str) -> None:
        assert state == "one-use-state"
        raise RuntimeError("authorization denied")


def _bridge(
    tmp_path: Path,
    base_url: str,
    *,
    oauth: StubJiraOAuth | None = None,
    lifecycle: SourceConnectionLifecycleV1 | None = None,
    postgres_store: PostgresSourceConnectionStoreV1 | None = None,
) -> JiraSourceOnboardingBridgeV1:
    lifecycle = lifecycle or SourceConnectionLifecycleV1(
        connector_installation_id="jira-acme",
        installation_generation=3,
        canary_item_limit=2,
    )
    projected = tmp_path / "projected-jira-token"

    def patch_secret(*, target, merge_patch):
        projected.write_bytes(base64.b64decode(json.loads(merge_patch)["data"][target.secret_key]))
        projected.chmod(0o600)

    credential_store = KubernetesSourceCredentialStoreV1(
        targets={"jira": KubernetesSecretTargetV1(namespace="fyralis", secret_name="jira-source")},
        patch_secret=patch_secret,
    )
    return JiraSourceOnboardingBridgeV1(
        lifecycle=lifecycle,
        credential_entry=SourceOnboardingCredentialEntryV1(
            source_key="jira", lifecycle=lifecycle, store=credential_store
        ),
        resolve_secret=lambda _reference: SecretStr(projected.read_text()),
        tenant_id="tenant-acme",
        source_instance_id="jira:synthetic",
        credential_variable_name="FYRALIS_SOURCE_CREDENTIAL",
        disabled_configuration_path=(tmp_path / "disabled" / "jira-installation.json").resolve(),
        activation_directory=(tmp_path / "active").resolve(),
        oauth=cast(object, oauth or StubJiraOAuth()),
        provider_free_base_url=base_url,
        persist_setup_context=(
            postgres_store.save_jira_setup_context if postgres_store is not None else None
        ),
        load_setup_context=(
            postgres_store.load_jira_setup_context if postgres_store is not None else None
        ),
    )


def _authorize(bridge: JiraSourceOnboardingBridgeV1) -> tuple[str, ...]:
    assert bridge.begin_oauth(installation_generation=3).startswith(
        "https://auth.atlassian.invalid/"
    )
    assert bridge.complete_oauth(
        installation_generation=3,
        state="one-use-state",
        code="provider-code",
    ) == (SITE,)
    return bridge.select_site(installation_generation=3, cloud_id=SITE.cloud_id)


def _durable_lifecycle(store: PostgresSourceConnectionStoreV1) -> SourceConnectionLifecycleV1:
    return SourceConnectionLifecycleV1(
        connector_installation_id="jira-acme",
        installation_generation=3,
        canary_item_limit=2,
        commit_transition=store.commit_transition,
    )


def _restart(store: PostgresSourceConnectionStoreV1) -> SourceConnectionLifecycleV1:
    lifecycle = store.load(connector_installation_id="jira-acme", installation_generation=3)
    assert lifecycle is not None
    return lifecycle


def _discovery_responses() -> list[tuple[int, dict[str, str], bytes]]:
    projects = json.dumps(
        {
            "isLast": True,
            "maxResults": 50,
            "startAt": 0,
            "total": 2,
            "values": [
                {
                    "id": "10002",
                    "key": "OPS",
                    "name": "Operations",
                    "projectTypeKey": "service_desk",
                },
                {
                    "id": "10001",
                    "key": "ATL",
                    "name": "Atlas Engineering",
                    "projectTypeKey": "software",
                },
            ],
        },
        separators=(",", ":"),
    ).encode()
    return [
        (200, {}, b'{"permissions":{"ADMINISTER":{"havePermission":true}}}'),
        (200, {}, (FIXTURES / "myself.json").read_bytes()),
        (200, {}, projects),
    ]


def test_jira_oauth_reaches_disabled_canary_and_activation(tmp_path: Path) -> None:
    responses = [
        *_discovery_responses(),
        (200, {}, (FIXTURES / "myself.json").read_bytes()),
        (200, {}, (FIXTURES / "issues_page_1.json").read_bytes()),
    ]
    with mock_source(responses) as (base_url, requests):
        bridge = _bridge(tmp_path, base_url)
        assert _authorize(bridge) == ("10001", "10002")
        assert bridge.inventory is not None
        assert bridge.inventory.account_display_name == "Maya Owner"
        bridge.select_projects(installation_generation=3, project_ids=("10001",))
        assert bridge.run_canary(installation_generation=3) == 1
        bridge.mark_ready(installation_generation=3)
        bridge.activate(installation_generation=3)

    assert bridge.lifecycle.snapshot.state is SourceConnectionStateV1.ACTIVE
    assert [path for path, _authorization in requests] == [
        "/rest/api/3/mypermissions?permissions=ADMINISTER",
        "/rest/api/3/myself",
        "/rest/api/3/project/search?startAt=0&maxResults=50",
        "/rest/api/3/myself",
        "/rest/api/3/search/jql",
    ]
    disabled = json.loads((tmp_path / "disabled" / "jira-installation.json").read_text())
    active = json.loads((tmp_path / "active" / "jira-installation.json").read_text())
    assert disabled["enabled"] is False
    assert active["enabled"] is True
    assert disabled["allowed_project_ids"] == ["10001"]
    rendered = json.dumps([disabled, active]) + bridge.lifecycle.snapshot.model_dump_json()
    assert "synthetic-jira-token" not in rendered
    assert "synthetic-jira-refresh" not in rendered


def test_jira_rejects_undiscovered_selection_and_activation_before_review(tmp_path: Path) -> None:
    with mock_source(_discovery_responses()) as (base_url, _requests):
        bridge = _bridge(tmp_path, base_url)
        _authorize(bridge)
    with pytest.raises(ValueError, match="was not discovered"):
        bridge.select_projects(installation_generation=3, project_ids=("99999",))
    with pytest.raises(TrialOnboardingError, match="reviewed"):
        bridge.activate(installation_generation=3)


def test_jira_failed_authority_can_reauthorize_before_verification(tmp_path: Path) -> None:
    oauth = StubJiraOAuth()
    oauth.token_bundle = SecretStr(
        TOKEN_BUNDLE.get_secret_value().replace("synthetic-jira-token", "wrong-token")
    )
    with mock_source([(401, {}, b""), *_discovery_responses()]) as (base_url, requests):
        bridge = _bridge(tmp_path, base_url, oauth=oauth)
        bridge.complete_oauth(
            installation_generation=3, state="one-use-state", code="provider-code"
        )
        with pytest.raises(TrialOnboardingError, match="verification failed"):
            bridge.select_site(installation_generation=3, cloud_id=SITE.cloud_id)
        assert bridge.lifecycle.snapshot.state is SourceConnectionStateV1.AUTHORIZATION_READY
        oauth.token_bundle = TOKEN_BUNDLE
        assert _authorize(bridge) == ("10001", "10002")
    assert [auth for _, auth in requests] == [
        "Bearer wrong-token",
        *(["Bearer synthetic-jira-token"] * 3),
    ]


@pytest.mark.postgres
def test_jira_restart_at_authority_verified_rediscovers_from_non_secret_context(
    tmp_path: Path,
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    store = PostgresSourceConnectionStoreV1(connection_factory, tenant_id="tenant-acme")
    with mock_source([*_discovery_responses(), *_discovery_responses()]) as (base_url, requests):
        first = _bridge(
            tmp_path, base_url, lifecycle=_durable_lifecycle(store), postgres_store=store
        )
        _authorize(first)
        restarted = _bridge(tmp_path, base_url, lifecycle=_restart(store), postgres_store=store)

    assert restarted.lifecycle.snapshot.state is SourceConnectionStateV1.AUTHORITY_VERIFIED
    assert restarted.inventory is not None
    assert tuple(item.project_id for item in restarted.inventory.projects) == ("10001", "10002")
    assert len(requests) == 6
    assert store.load_jira_setup_context("jira-acme", 3) == (SITE.site_url, SITE.cloud_id)
    with connection_factory() as connection:
        stored = connection.execute("""
            SELECT to_jsonb(context)
            FROM connector_runtime.jira_source_onboarding_contexts AS context
            WHERE tenant_id = 'tenant-acme'
              AND connector_installation_id = 'jira-acme'
              AND installation_generation = 3
        """).fetchone()
    assert stored is not None
    assert isinstance(stored[0], dict)
    stored_context = cast(dict[str, object], stored[0])
    assert set(stored_context) == {
        "tenant_id",
        "connector_installation_id",
        "installation_generation",
        "site_url",
        "account_email",
    }
    assert stored_context["site_url"] == SITE.site_url
    assert stored_context["account_email"] == SITE.cloud_id
    assert "synthetic-jira" not in json.dumps(stored_context)


@pytest.mark.postgres
def test_jira_restart_at_scope_selected_uses_exact_disabled_configuration(
    tmp_path: Path,
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    store = PostgresSourceConnectionStoreV1(connection_factory, tenant_id="tenant-acme")
    responses = [
        *_discovery_responses(),
        (200, {}, (FIXTURES / "myself.json").read_bytes()),
        (200, {}, (FIXTURES / "issues_page_1.json").read_bytes()),
    ]
    with mock_source(responses) as (base_url, requests):
        first = _bridge(
            tmp_path, base_url, lifecycle=_durable_lifecycle(store), postgres_store=store
        )
        _authorize(first)
        first.select_projects(installation_generation=3, project_ids=("10001",))
        restarted = _bridge(tmp_path, base_url, lifecycle=_restart(store), postgres_store=store)
        assert restarted.run_canary(installation_generation=3) == 1

    assert restarted.lifecycle.snapshot.state is SourceConnectionStateV1.CANARY_PASSED
    assert len(requests) == 5
    assert store.load_jira_setup_context("jira-acme", 3) is None


@pytest.mark.postgres
def test_jira_restart_at_active_requires_exact_enabled_configuration(
    tmp_path: Path,
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    store = PostgresSourceConnectionStoreV1(connection_factory, tenant_id="tenant-acme")
    responses = [
        *_discovery_responses(),
        (200, {}, (FIXTURES / "myself.json").read_bytes()),
        (200, {}, (FIXTURES / "issues_page_1.json").read_bytes()),
    ]
    with mock_source(responses) as (base_url, requests):
        first = _bridge(
            tmp_path, base_url, lifecycle=_durable_lifecycle(store), postgres_store=store
        )
        _authorize(first)
        first.select_projects(installation_generation=3, project_ids=("10001",))
        first.run_canary(installation_generation=3)
        first.mark_ready(installation_generation=3)
        first.activate(installation_generation=3)
        restarted = _bridge(tmp_path, base_url, lifecycle=_restart(store), postgres_store=store)

    assert restarted.lifecycle.snapshot.state is SourceConnectionStateV1.ACTIVE
    assert len(requests) == 5
    (tmp_path / "active" / "jira-installation.json").unlink()
    with pytest.raises(TrialOnboardingError, match="configuration is unavailable"):
        _bridge(tmp_path, base_url, lifecycle=_restart(store), postgres_store=store)


@pytest.mark.postgres
def test_jira_context_is_durable_before_credential_lifecycle_can_advance(
    tmp_path: Path,
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    store = PostgresSourceConnectionStoreV1(connection_factory, tenant_id="tenant-acme")
    interrupted = _durable_lifecycle(store)
    store.save_jira_setup_context(
        interrupted.snapshot,
        SITE.site_url,
        SITE.cloud_id,
    )

    restarted_lifecycle = _restart(store)
    assert restarted_lifecycle.snapshot.state is SourceConnectionStateV1.SETUP
    assert store.load_jira_setup_context("jira-acme", 3) == (
        SITE.site_url,
        SITE.cloud_id,
    )
    with mock_source(_discovery_responses()) as (base_url, requests):
        restarted = _bridge(
            tmp_path,
            base_url,
            lifecycle=restarted_lifecycle,
            postgres_store=store,
        )
        _authorize(restarted)

    assert restarted.lifecycle.snapshot.state is SourceConnectionStateV1.AUTHORITY_VERIFIED
    assert len(requests) == 3


@pytest.mark.postgres
def test_jira_restart_with_authorization_but_no_context_requires_resubmission(
    tmp_path: Path,
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    store = PostgresSourceConnectionStoreV1(connection_factory, tenant_id="tenant-acme")
    interrupted = _durable_lifecycle(store)
    interrupted.record_authorization_ready(
        installation_generation=3,
        secret_reference=SourceSecretReferenceV1(
            secret_id="secret://kubernetes/fyralis/jira-source/credential"
        ),
    )
    assert store.load_jira_setup_context("jira-acme", 3) is None

    with mock_source(_discovery_responses()) as (base_url, requests):
        restarted = _bridge(
            tmp_path,
            base_url,
            lifecycle=_restart(store),
            postgres_store=store,
        )
        assert restarted.lifecycle.snapshot.state.value == "authorization_ready"
        assert restarted.inventory is None
        assert requests == []
        _authorize(restarted)

    assert restarted.lifecycle.snapshot.state is SourceConnectionStateV1.AUTHORITY_VERIFIED
    assert len(requests) == 3


@pytest.mark.postgres
def test_jira_restart_at_ready_activates_exact_disabled_configuration(
    tmp_path: Path,
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    store = PostgresSourceConnectionStoreV1(connection_factory, tenant_id="tenant-acme")
    responses = [
        *_discovery_responses(),
        (200, {}, (FIXTURES / "myself.json").read_bytes()),
        (200, {}, (FIXTURES / "issues_page_1.json").read_bytes()),
    ]
    with mock_source(responses) as (base_url, requests):
        first = _bridge(
            tmp_path,
            base_url,
            lifecycle=_durable_lifecycle(store),
            postgres_store=store,
        )
        _authorize(first)
        first.select_projects(installation_generation=3, project_ids=("10001",))
        first.run_canary(installation_generation=3)
        first.mark_ready(installation_generation=3)

        restarted = _bridge(
            tmp_path,
            base_url,
            lifecycle=_restart(store),
            postgres_store=store,
        )
        restarted.activate(installation_generation=3)

    assert restarted.lifecycle.snapshot.state is SourceConnectionStateV1.ACTIVE
    assert len(requests) == 5
    assert (
        json.loads((tmp_path / "active" / "jira-installation.json").read_text(encoding="utf-8"))[
            "enabled"
        ]
        is True
    )
