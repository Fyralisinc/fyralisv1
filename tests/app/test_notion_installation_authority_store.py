from __future__ import annotations

from datetime import UTC, datetime

import pytest

from fyralis.app.notion_installation_authority import (
    NotionAuthorityConflict,
    NotionAuthorityUnavailable,
    PostgresNotionInstallationAuthorityStore,
    notion_authority_digest_v1,
    trusted_notion_authority_v1,
)
from fyralis.connectors import (
    NotionDataSourceAuthorityV1,
    NotionInstallationAuthorityV1,
    NotionTrustedDataSourceV1,
    NotionTrustedPageV1,
)
from fyralis.connectors.runtime import AcquisitionInstallationV1, PostgresAcquisitionState
from fyralis.foundation import AccessLabel
from fyralis.ingestion import AuthorityAssertionV1

NOW = datetime(2026, 11, 3, 13, 0, tzinfo=UTC)


def _pages(*, generation: int = 2) -> NotionInstallationAuthorityV1:
    return NotionInstallationAuthorityV1(
        enabled=True,
        tenant_id="tenant-notion-authority",
        source_instance_id="notion:pages",
        connector_installation_id="notion-pages-installation",
        installation_generation=generation,
        workspace_id="workspace-synthetic",
        selected_pages=(
            NotionTrustedPageV1(
                page_id="page-atlas",
                display_name="Atlas",
                access=AccessLabel(
                    tenant_id="tenant-notion-authority",
                    required_compartments=frozenset({"notion.page:atlas"}),
                ),
            ),
        ),
    )


def _data_sources(*, generation: int = 3) -> NotionDataSourceAuthorityV1:
    return NotionDataSourceAuthorityV1(
        enabled=True,
        tenant_id="tenant-notion-authority",
        source_instance_id="notion:data-sources",
        connector_installation_id="notion-data-sources-installation",
        installation_generation=generation,
        workspace_id="workspace-synthetic",
        selected_data_sources=(
            NotionTrustedDataSourceV1(
                data_source_id="data-source-atlas",
                display_name="Atlas tracker",
                access=AccessLabel(
                    tenant_id="tenant-notion-authority",
                    required_compartments=frozenset({"notion.data_source:atlas"}),
                ),
            ),
        ),
    )


def _register(connection_factory, authority) -> None:
    PostgresAcquisitionState(connection_factory).register_installation(
        AcquisitionInstallationV1(
            tenant_id=authority.tenant_id,
            source_instance_id=authority.source_instance_id,
            connector_installation_id=authority.connector_installation_id,
            installation_generation=authority.installation_generation,
            source_type="notion",
            authority_digest=notion_authority_digest_v1(authority),
            credential_reference="secret://synthetic/notion",
            enabled=authority.enabled,
        ),
        now=NOW,
    )


def _assertion(authority) -> AuthorityAssertionV1:
    return AuthorityAssertionV1(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        source_type="notion",
    )


@pytest.mark.parametrize("authority", (_pages(), _data_sources()))
def test_notion_authority_restarts_without_credentials(connection_factory, authority) -> None:
    _register(connection_factory, authority)
    store = PostgresNotionInstallationAuthorityStore(connection_factory)
    store.record(authority, recorded_at=NOW)
    store.record(authority, recorded_at=NOW)

    loaded = PostgresNotionInstallationAuthorityStore(connection_factory).load(
        _assertion(authority)
    )

    assert loaded == authority
    with connection_factory() as connection:
        payload = connection.execute(
            "SELECT authority_payload::text FROM connector_runtime.notion_installation_authorities "
            "WHERE source_instance_id = %s",
            (authority.source_instance_id,),
        ).fetchone()
    assert payload is not None
    assert "secret://" not in payload[0]
    assert "token" not in payload[0]


def test_notion_authority_kind_and_same_generation_scope_are_immutable(connection_factory) -> None:
    authority = _pages()
    _register(connection_factory, authority)
    store = PostgresNotionInstallationAuthorityStore(connection_factory)
    store.record(authority, recorded_at=NOW)
    changed = authority.model_copy(
        update={
            "selected_pages": (
                authority.selected_pages[0].model_copy(update={"display_name": "Changed"}),
            )
        }
    )

    with pytest.raises(NotionAuthorityConflict, match="generation"):
        store.record(changed, recorded_at=NOW)


def test_notion_authority_load_is_current_tenant_and_kind_fenced(connection_factory) -> None:
    authority = _data_sources()
    _register(connection_factory, authority)
    store = PostgresNotionInstallationAuthorityStore(connection_factory)
    store.record(authority, recorded_at=NOW)

    with pytest.raises(NotionAuthorityUnavailable):
        store.load(_assertion(authority).model_copy(update={"tenant_id": "tenant-other"}))
    with pytest.raises(NotionAuthorityConflict, match="kind"):
        store.load_pages(_assertion(authority))
    assert store.load_data_sources(_assertion(authority)) == authority


@pytest.mark.parametrize(
    ("authority", "kind", "resource_id"),
    ((_pages(), "pages", "page-atlas"), (_data_sources(), "data_sources", "data-source-atlas")),
)
def test_notion_authority_derives_exact_section_scope(authority, kind, resource_id) -> None:
    trusted = trusted_notion_authority_v1(authority)

    assert trusted.installation.source_type == "notion"
    assert trusted.authority_kind == kind
    assert trusted.allowed_resource_ids == (resource_id,)
    assert trusted.accepted_resource_access[0].resource_id == resource_id
    assert trusted.accepted_resource_access[0].access.tenant_id == authority.tenant_id
