from __future__ import annotations

import json
import base64
from urllib.parse import parse_qs, urlsplit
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


class _OAuthGrantControl:
    """Authored grant control; real OAuth transport/nonce checks have their own tests."""
    token = "synthetic-jira-token"
    count = 0
    def begin(self):
        self.count += 1
        self.state = str(self.count)
        return "https://auth.example.invalid/authorize?state=" + self.state
    def complete(self, *, state, code):
        assert state == self.state and code == "provider-code"
        return JiraOAuthGrantV1(
            token_bundle=SecretStr(json.dumps({"schema_version": "jira-oauth-token-pair-v1",
                "access_token": self.token, "refresh_token": "synthetic-refresh", "token_type": "Bearer", "expires_in": 3600})),
            sites=(JiraOAuthSiteV1(cloud_id="cloud-synthetic", name="Synthetic Jira", site_url="https://synthetic.atlassian.net"),),
        )


def _authorize(bridge, *, installation_generation, site_url, account_email, api_token):
    # Retain all lifecycle/custody/canary/restart assertions through the current OAuth API.
    # The old fields are fixture inputs only; no manual credential route is reintroduced.
    bridge._oauth.token = api_token.get_secret_value()
    state = parse_qs(urlsplit(bridge.begin_oauth(installation_generation=installation_generation)).query)["state"][0]
    sites = bridge.complete_oauth(installation_generation=installation_generation, state=state, code="provider-code")
    assert sites[0].site_url == site_url
    return bridge.select_site(installation_generation=installation_generation, cloud_id=sites[0].cloud_id)


def _bridge(
    tmp_path: Path,
    base_url: str,
    *,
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
        raw = json.loads(merge_patch)["data"][target.secret_key]
        projected.write_bytes(base64.b64decode(raw))
        projected.chmod(0o600)
    store = KubernetesSourceCredentialStoreV1(
        targets={
            "jira": KubernetesSecretTargetV1(
                namespace="fyralis", secret_name="jira-source"
            )
        },
        patch_secret=patch_secret,
    )
    return JiraSourceOnboardingBridgeV1(
        lifecycle=lifecycle,
        credential_entry=SourceOnboardingCredentialEntryV1(
            source_key="jira", lifecycle=lifecycle, store=store
        ),
        resolve_secret=lambda _reference: SecretStr(projected.read_text()),
        oauth=_OAuthGrantControl(),
        tenant_id="tenant-acme",
        source_instance_id="jira:synthetic",
        credential_variable_name="FYRALIS_SOURCE_CREDENTIAL",
        disabled_configuration_path=(tmp_path / "disabled" / "jira-installation.json").resolve(),
        activation_directory=(tmp_path / "active").resolve(),
        provider_free_base_url=base_url,
        persist_setup_context=(
            postgres_store.save_jira_setup_context
            if postgres_store is not None
            else None
        ),
        load_setup_context=(
            postgres_store.load_jira_setup_context
            if postgres_store is not None
            else None
        ),
    )


def _durable_lifecycle(
    store: PostgresSourceConnectionStoreV1,
) -> SourceConnectionLifecycleV1:
    return SourceConnectionLifecycleV1(
        connector_installation_id="jira-acme",
        installation_generation=3,
        canary_item_limit=2,
        commit_transition=store.commit_transition,
    )


def _restart(
    store: PostgresSourceConnectionStoreV1,
) -> SourceConnectionLifecycleV1:
    lifecycle = store.load(
        connector_installation_id="jira-acme",
        installation_generation=3,
    )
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
        (200, {}, (FIXTURES / "myself.json").read_bytes()),
        (200, {}, projects),
    ]


def test_jira_machine_credential_route_reaches_disabled_canary_and_activation(
    tmp_path: Path,
) -> None:
    responses = [
        *_discovery_responses(),
        (200, {}, (FIXTURES / "myself.json").read_bytes()),
        (200, {}, (FIXTURES / "issues_page_1.json").read_bytes()),
    ]
    with mock_source(responses) as (base_url, requests):
        bridge = _bridge(tmp_path, base_url)
        assert _authorize(bridge,
            installation_generation=3,
            site_url="https://synthetic.atlassian.net",
            account_email="owner@example.invalid",
            api_token=SecretStr("synthetic-jira-token"),
        ) == ("10001", "10002")
        assert bridge.inventory is not None
        assert bridge.inventory.account_display_name == "Maya Owner"
        bridge.select_projects(
            installation_generation=3,
            project_ids=("10001",),
        )
        assert bridge.run_canary(installation_generation=3) == 1
        bridge.mark_ready(installation_generation=3)
        bridge.activate(installation_generation=3)

    assert bridge.lifecycle.snapshot.state is SourceConnectionStateV1.ACTIVE
    assert [path for path, _authorization in requests] == [
        "/rest/api/3/myself",
        "/rest/api/3/project/search?startAt=0&maxResults=50",
        "/rest/api/3/myself",
        "/rest/api/3/search/jql",
    ]
    disabled = json.loads(
        (tmp_path / "disabled" / "jira-installation.json").read_text(encoding="utf-8")
    )
    active = json.loads(
        (tmp_path / "active" / "jira-installation.json").read_text(encoding="utf-8")
    )
    assert disabled["enabled"] is False
    assert active["enabled"] is True
    assert disabled["allowed_project_ids"] == ["10001"]
    rendered = json.dumps([disabled, active]) + bridge.lifecycle.snapshot.model_dump_json()
    assert "synthetic-jira-token" not in rendered


def test_jira_rejects_undiscovered_selection_and_activation_before_review(
    tmp_path: Path,
) -> None:
    with mock_source(_discovery_responses()) as (base_url, _requests):
        bridge = _bridge(tmp_path, base_url)
        _authorize(bridge,
            installation_generation=3,
            site_url="https://synthetic.atlassian.net",
            account_email="owner@example.invalid",
            api_token=SecretStr("synthetic-jira-token"),
        )

    with pytest.raises(ValueError, match="was not discovered"):
        bridge.select_projects(
            installation_generation=3,
            project_ids=("99999",),
        )
    with pytest.raises(TrialOnboardingError, match="reviewed"):
        bridge.activate(installation_generation=3)


def test_jira_failed_authority_can_replace_credential_before_verification(
    tmp_path: Path,
) -> None:
    with mock_source(
        [(401, {}, b""), *_discovery_responses()]
    ) as (base_url, _requests):
        bridge = _bridge(tmp_path, base_url)
        with pytest.raises(TrialOnboardingError, match="verification failed"):
            _authorize(bridge,
                installation_generation=3,
                site_url="https://synthetic.atlassian.net",
                account_email="owner@example.invalid",
                api_token=SecretStr("wrong-token"),
            )
        assert bridge.lifecycle.snapshot.state is SourceConnectionStateV1.AUTHORIZATION_READY
        assert _authorize(bridge,
            installation_generation=3,
            site_url="https://synthetic.atlassian.net",
            account_email="owner@example.invalid",
            api_token=SecretStr("replacement-token"),
        ) == ("10001", "10002")


@pytest.mark.postgres
def test_jira_context_is_durable_before_credential_lifecycle_can_advance(
    tmp_path: Path,
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    store = PostgresSourceConnectionStoreV1(connection_factory, tenant_id="tenant-acme")
    interrupted = _durable_lifecycle(store)
    store.save_jira_setup_context(
        interrupted.snapshot,
        "https://synthetic.atlassian.net",
        "cloud-synthetic",
    )

    restarted_lifecycle = _restart(store)
    assert restarted_lifecycle.snapshot.state is SourceConnectionStateV1.SETUP
    assert store.load_jira_setup_context("jira-acme", 3) == (
        "https://synthetic.atlassian.net",
        "cloud-synthetic",
    )
    with mock_source(_discovery_responses()) as (base_url, requests):
        restarted = _bridge(
            tmp_path,
            base_url,
            lifecycle=restarted_lifecycle,
            postgres_store=store,
        )
        _authorize(restarted,
            installation_generation=3,
            site_url="https://synthetic.atlassian.net",
            account_email="owner@example.invalid",
            api_token=SecretStr("synthetic-jira-token"),
        )

    assert restarted.lifecycle.snapshot.state is SourceConnectionStateV1.AUTHORITY_VERIFIED
    assert len(requests) == 2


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
        _authorize(restarted,
            installation_generation=3,
            site_url="https://synthetic.atlassian.net",
            account_email="owner@example.invalid",
            api_token=SecretStr("synthetic-jira-token"),
        )

    assert restarted.lifecycle.snapshot.state is SourceConnectionStateV1.AUTHORITY_VERIFIED
    assert len(requests) == 2


@pytest.mark.postgres
def test_jira_restart_at_authority_verified_rediscovers_from_non_secret_context(
    tmp_path: Path,
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    store = PostgresSourceConnectionStoreV1(connection_factory, tenant_id="tenant-acme")
    with mock_source([*_discovery_responses(), *_discovery_responses()]) as (
        base_url,
        requests,
    ):
        first = _bridge(
            tmp_path,
            base_url,
            lifecycle=_durable_lifecycle(store),
            postgres_store=store,
        )
        _authorize(first,
            installation_generation=3,
            site_url="https://synthetic.atlassian.net",
            account_email="owner@example.invalid",
            api_token=SecretStr("synthetic-jira-token"),
        )

        restarted = _bridge(
            tmp_path,
            base_url,
            lifecycle=_restart(store),
            postgres_store=store,
        )

    assert restarted.lifecycle.snapshot.state is SourceConnectionStateV1.AUTHORITY_VERIFIED
    assert restarted.inventory is not None
    assert tuple(item.project_id for item in restarted.inventory.projects) == (
        "10001",
        "10002",
    )
    assert len(requests) == 4
    assert store.load_jira_setup_context("jira-acme", 3) == (
        "https://synthetic.atlassian.net",
        "cloud-synthetic",
    )
    with connection_factory() as connection:
        stored = connection.execute(
            """
            SELECT to_jsonb(context)
            FROM connector_runtime.jira_source_onboarding_contexts AS context
            WHERE tenant_id = 'tenant-acme'
              AND connector_installation_id = 'jira-acme'
              AND installation_generation = 3
            """
        ).fetchone()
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
    assert "synthetic-jira-token" not in json.dumps(stored_context)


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
            tmp_path,
            base_url,
            lifecycle=_durable_lifecycle(store),
            postgres_store=store,
        )
        _authorize(first,
            installation_generation=3,
            site_url="https://synthetic.atlassian.net",
            account_email="owner@example.invalid",
            api_token=SecretStr("synthetic-jira-token"),
        )
        first.select_projects(installation_generation=3, project_ids=("10001",))

        restarted = _bridge(
            tmp_path,
            base_url,
            lifecycle=_restart(store),
            postgres_store=store,
        )
        assert restarted.run_canary(installation_generation=3) == 1

    assert restarted.lifecycle.snapshot.state is SourceConnectionStateV1.CANARY_PASSED
    assert len(requests) == 4
    assert store.load_jira_setup_context("jira-acme", 3) is None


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
        _authorize(first,
            installation_generation=3,
            site_url="https://synthetic.atlassian.net",
            account_email="owner@example.invalid",
            api_token=SecretStr("synthetic-jira-token"),
        )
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
    assert len(requests) == 4
    assert json.loads(
        (tmp_path / "active" / "jira-installation.json").read_text(encoding="utf-8")
    )["enabled"] is True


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
            tmp_path,
            base_url,
            lifecycle=_durable_lifecycle(store),
            postgres_store=store,
        )
        _authorize(first,
            installation_generation=3,
            site_url="https://synthetic.atlassian.net",
            account_email="owner@example.invalid",
            api_token=SecretStr("synthetic-jira-token"),
        )
        first.select_projects(installation_generation=3, project_ids=("10001",))
        first.run_canary(installation_generation=3)
        first.mark_ready(installation_generation=3)
        first.activate(installation_generation=3)

        restarted = _bridge(
            tmp_path,
            base_url,
            lifecycle=_restart(store),
            postgres_store=store,
        )

    assert restarted.lifecycle.snapshot.state is SourceConnectionStateV1.ACTIVE
    assert len(requests) == 4

    (tmp_path / "active" / "jira-installation.json").unlink()
    with pytest.raises(TrialOnboardingError, match="configuration is unavailable"):
        _bridge(
            tmp_path,
            base_url,
            lifecycle=_restart(store),
            postgres_store=store,
        )
