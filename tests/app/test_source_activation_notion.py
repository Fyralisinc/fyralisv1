from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import cast

import pytest
from psycopg import Connection
from pydantic import SecretStr

from fyralis.app.notion_installation_authority import (
    PostgresNotionInstallationAuthorityStore,
)
from fyralis.app.source_activation_notion import (
    NotionActivationBindingProviderV1,
    NotionNativeAcquisitionRunnerV1,
)
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.connectors.http import (
    EnvironmentSecretReferenceV1,
    SourceHttpLimitsV1,
    SourceRuntimeCredentialV1,
)
from fyralis.connectors.notion import (
    NotionAcquisitionError,
    NotionInstallationAuthorityV1,
    NotionInstallationConfigV1,
    NotionTrialLimitsV1,
    NotionTrustedPageV1,
)
from fyralis.connectors.runtime import (
    AcquisitionInstallationV1,
    AcquisitionResourceV1,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
)
from fyralis.foundation import AccessLabel, SourceInstanceId, TenantId
from fyralis.ingestion import AuthorityAssertionV1
from tests.connectors.test_source_http import mock_source

NOW = datetime(2026, 11, 8, tzinfo=UTC)


class State:
    def __init__(self) -> None:
        self.installations: list[AcquisitionInstallationV1] = []
        self.resources: list[AcquisitionResourceV1] = []

    def register_installation(
        self, installation: AcquisitionInstallationV1, *, now: datetime
    ) -> None:
        self.installations.append(installation)

    def registered_resource(
        self,
        _installation: AcquisitionInstallationV1,
        *,
        resource_id: str,
        lane: object,
    ) -> AcquisitionResourceV1 | None:
        return next(
            (
                item
                for item in self.resources
                if item.resource_id == resource_id and item.lane is lane
            ),
            None,
        )

    def register_resource(self, resource: AcquisitionResourceV1, *, now: datetime) -> None:
        self.resources.append(resource)


class Authorities:
    def __init__(self) -> None:
        self.values: list[NotionInstallationAuthorityV1] = []

    def record(self, authority: NotionInstallationAuthorityV1, *, recorded_at: datetime) -> None:
        assert recorded_at == NOW
        self.values.append(authority)


def _artifact(*, enabled: bool = True) -> NotionInstallationConfigV1:
    return NotionInstallationConfigV1(
        tenant_id=TenantId("tenant-a"),
        source_instance_id=SourceInstanceId("trial-notion-workspace-a"),
        connector_installation_id="trial-notion-workspace-a",
        installation_generation=4,
        enabled=enabled,
        base_url="https://api.notion.com",
        expected_workspace_identity="workspace-a",
        credential_reference=EnvironmentSecretReferenceV1(variable_name="NOTION_OAUTH_BUNDLE"),
        allowed_page_ids=frozenset({"page-one", "page-two"}),
        selected_pages=(
            NotionTrustedPageV1(
                page_id="page-one",
                display_name="Company handbook",
                access=AccessLabel(tenant_id=TenantId("tenant-a")),
            ),
            NotionTrustedPageV1(
                page_id="page-two",
                display_name="Private roadmap",
                access=AccessLabel(
                    tenant_id=TenantId("tenant-a"),
                    required_compartments=frozenset({"team:product"}),
                ),
            ),
        ),
        notion_version="2022-06-28",
        http_limits=SourceHttpLimitsV1(),
        limits=NotionTrialLimitsV1(),
    )


def _lifecycle(
    *, scope_ids: tuple[str, ...] = ("page-one", "page-two")
) -> SourceConnectionLifecycleV1:
    value = SourceConnectionLifecycleV1(
        connector_installation_id="trial-notion-workspace-a",
        installation_generation=4,
        canary_item_limit=10,
    )
    value.record_authorization_ready(
        installation_generation=4,
        secret_reference=SourceSecretReferenceV1(secret_id="secret://notion/a"),
    )
    value.record_authority_verified(installation_generation=4, authority_reference="workspace-a")
    value.record_scope_selected(installation_generation=4, scope_ids=scope_ids)
    value.record_bounded_canary_passed(installation_generation=4, item_count=2)
    value.record_ready(installation_generation=4)
    value.activate(installation_generation=4)
    return value


def _provider(
    state: State,
    authorities: Authorities,
    load_enabled: Callable[[], NotionInstallationConfigV1 | None],
    *,
    lifecycle: SourceConnectionLifecycleV1 | None = None,
) -> NotionActivationBindingProviderV1:
    return NotionActivationBindingProviderV1(
        state=cast(PostgresAcquisitionState, state),
        authorities=cast(PostgresNotionInstallationAuthorityStore, authorities),
        record_ingestion_authorization=lambda **_kwargs: None,
        load_enabled=load_enabled,
        load_lifecycle=lambda _artifact: lifecycle,
        resolve_credential=lambda: SourceRuntimeCredentialV1(
            secret=SecretStr("notion-access-token")
        ),
        credential_reference="secret://kubernetes/fyralis/notion/credential",
        objects=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
        owner_id="notion-worker-a",
        provider_free_base_url="http://127.0.0.1:43123",
        now=lambda: NOW,
    )


def test_provider_records_typed_page_authority_and_preserves_access() -> None:
    state = State()
    authorities = Authorities()
    artifact = _artifact()
    provider = _provider(state, authorities, lambda: artifact, lifecycle=_lifecycle())

    first = provider()
    second = provider()

    assert len(first) == len(second) == 1
    assert first[0].runner is second[0].runner
    assert len(state.installations) == len(authorities.values) == 1
    assert authorities.values[0].selected_pages[1].access.required_compartments == frozenset(
        {"team:product"}
    )
    assert [item.resource_id for item in state.resources] == [
        "page/page-one/metadata",
        "page/page-two/metadata",
    ]


def test_provider_rejects_review_mismatch_disabled_and_artifact_mutation() -> None:
    with pytest.raises(NotionAcquisitionError, match="disabled"):
        _provider(
            State(), Authorities(), lambda: _artifact(enabled=False), lifecycle=_lifecycle()
        )()

    current = [_artifact()]
    provider = _provider(State(), Authorities(), lambda: current[0], lifecycle=_lifecycle())
    binding = provider()[0]
    current[0] = current[0].model_copy(update={"notion_version": "2025-09-03"})
    runner = cast(NotionNativeAcquisitionRunnerV1, binding.runner)
    with pytest.raises(NotionAcquisitionError, match="generation changed"):
        runner.worker.client.assert_current_authority()

    mismatched = _artifact().model_copy(update={"expected_workspace_identity": "workspace-other"})
    with pytest.raises(NotionAcquisitionError, match="reviewed lifecycle authority"):
        _provider(State(), Authorities(), lambda: mismatched, lifecycle=_lifecycle())()


@pytest.mark.postgres
def test_provider_records_authority_that_normalization_can_reload(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    state = PostgresAcquisitionState(connection_factory)
    authorities = PostgresNotionInstallationAuthorityStore(connection_factory)
    artifact = _artifact()
    provider = NotionActivationBindingProviderV1(
        state=state,
        authorities=authorities,
        record_ingestion_authorization=lambda **_kwargs: None,
        load_enabled=lambda: artifact,
        load_lifecycle=lambda _artifact: _lifecycle(),
        resolve_credential=lambda: SourceRuntimeCredentialV1(
            secret=SecretStr("notion-access-token")
        ),
        credential_reference="secret://kubernetes/fyralis/notion/credential",
        objects=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
        owner_id="notion-worker-a",
        provider_free_base_url="http://127.0.0.1:43123",
        now=lambda: NOW,
    )

    assert len(provider()) == 1
    loaded = authorities.load_pages(
        AuthorityAssertionV1(
            tenant_id=artifact.tenant_id,
            source_instance_id=artifact.source_instance_id,
            connector_installation_id=artifact.connector_installation_id,
            installation_generation=artifact.installation_generation,
            source_type="notion",
        )
    )
    assert loaded.workspace_id == "workspace-a"
    assert loaded.selected_pages[1].access.required_compartments == frozenset({"team:product"})


@pytest.mark.postgres
def test_initial_sync_waits_for_recursively_discovered_resources(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    me = b'{"object":"user","type":"bot","bot":{"workspace_id":"workspace-a"}}'
    page = b'{"object":"page","id":"page-one"}'
    blocks = b'{"object":"list","results":[],"has_more":false,"next_cursor":null}'
    with mock_source([(200, {}, me), (200, {}, page), (200, {}, blocks)]) as (
        base_url,
        requests,
    ):
        artifact = _artifact().model_copy(
            update={
                "allowed_page_ids": frozenset({"page-one"}),
                "selected_pages": (_artifact().selected_pages[0],),
            }
        )
        lifecycle = _lifecycle(scope_ids=("page-one",))
        state = PostgresAcquisitionState(connection_factory)
        clock = [NOW]
        provider = NotionActivationBindingProviderV1(
            state=state,
            authorities=PostgresNotionInstallationAuthorityStore(connection_factory),
            record_ingestion_authorization=lambda **_kwargs: None,
            load_enabled=lambda: artifact,
            load_lifecycle=lambda _artifact: lifecycle,
            resolve_credential=lambda: SourceRuntimeCredentialV1(
                secret=SecretStr("notion-access-token")
            ),
            credential_reference="secret://kubernetes/fyralis/notion/credential",
            objects=InMemoryRawObjectStore(),
            broker=InMemoryRawBroker(),
            owner_id="notion-worker-a",
            provider_free_base_url=base_url,
            now=lambda: clock[0],
        )
        runner = cast(NotionNativeAcquisitionRunnerV1, provider()[0].runner)
        completed: list[bool] = []

        runner.process_once(on_initial_backfill_complete=lambda: completed.append(True))
        assert completed == []
        clock[0] = NOW.replace(microsecond=1)
        runner.process_once(on_initial_backfill_complete=lambda: completed.append(True))

    assert [path.split("?", 1)[0] for path, _ in requests] == [
        "/v1/users/me",
        "/v1/pages/page-one",
        "/v1/blocks/page-one/children",
    ]
    assert completed == [True], tuple(
        (resource.resource_id, state.cursor(runner.installation, resource).model_dump())
        for resource in state.registered_resources(runner.installation)
    )
