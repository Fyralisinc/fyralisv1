from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any, cast

import pytest

from fyralis.app.notion_ingestion_capability import NotionV3AggregateCapability
from fyralis.app.notion_installation_authority import (
    PostgresNotionInstallationAuthorityStore,
    notion_authority_digest_v1,
)
from fyralis.app.notion_single_operator_authorization import (
    NotionSingleOperatorAuthorizationConflict,
    NotionSingleOperatorAuthorizationUnavailable,
    NotionSingleOperatorAuthorizationV1,
    PostgresNotionSingleOperatorAuthorizationStore,
    notion_resource_compartment_v1,
)
from fyralis.connectors import (
    NotionDataSourceAuthorityV1,
    NotionInstallationAuthorityV1,
    NotionTrustedDataSourceV1,
    NotionTrustedPageV1,
)
from fyralis.connectors.runtime import AcquisitionInstallationV1, PostgresAcquisitionState
from fyralis.evidence import DocumentEntitlement, EntitlementCapability
from fyralis.foundation import AccessLabel, PrincipalContext
from fyralis.ingestion import AuthorityAssertionV1

NOW = datetime(2026, 11, 3, 20, 0, tzinfo=UTC)


def _pages(*, generation: int = 4, enabled: bool = True) -> NotionInstallationAuthorityV1:
    return NotionInstallationAuthorityV1(
        enabled=enabled,
        tenant_id="tenant-notion-operator",
        source_instance_id="notion:operator-pages",
        connector_installation_id="notion-operator-pages",
        installation_generation=generation,
        workspace_id="workspace-synthetic",
        selected_pages=(
            NotionTrustedPageV1(
                page_id="page-atlas",
                display_name="Atlas",
                access=AccessLabel(
                    tenant_id="tenant-notion-operator",
                    required_compartments=frozenset({"notion.page:page-atlas"}),
                ),
            ),
        ),
    )


def _data_sources() -> NotionDataSourceAuthorityV1:
    return NotionDataSourceAuthorityV1(
        enabled=True,
        tenant_id="tenant-notion-operator",
        source_instance_id="notion:operator-data-sources",
        connector_installation_id="notion-operator-data-sources",
        installation_generation=7,
        workspace_id="workspace-synthetic",
        selected_data_sources=(
            NotionTrustedDataSourceV1(
                data_source_id="data-source-atlas",
                display_name="Atlas tracker",
                access=AccessLabel(
                    tenant_id="tenant-notion-operator",
                    required_compartments=frozenset({"notion.data_source:data-source-atlas"}),
                ),
            ),
        ),
    )


def _register(connection_factory, authority) -> None:
    PostgresAcquisitionState(connection_factory).register_installation(
        _installation(authority), now=NOW
    )
    PostgresNotionInstallationAuthorityStore(connection_factory).record(authority, recorded_at=NOW)


def _installation(authority) -> AcquisitionInstallationV1:
    return AcquisitionInstallationV1(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        source_type="notion",
        authority_digest=notion_authority_digest_v1(authority),
        credential_reference="secret://synthetic/notion",
        enabled=authority.enabled,
    )


def _assignment(authority, *, resource_id: str, principal_id: str = "local-operator"):
    return NotionSingleOperatorAuthorizationV1(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        authority_kind="pages"
        if isinstance(authority, NotionInstallationAuthorityV1)
        else "data_sources",
        resource_id=resource_id,
        principal_id=principal_id,
        policy_version=1,
        observed_at=NOW,
    )


def test_page_assignment_restarts_as_one_exact_operator_without_secret(
    connection_factory,
) -> None:
    authority = _pages()
    _register(connection_factory, authority)
    assignment = _assignment(authority, resource_id="page-atlas")
    store = PostgresNotionSingleOperatorAuthorizationStore(connection_factory)
    store.record(assignment, authority=authority)
    store.record(assignment, authority=authority)

    entitlement, principal = PostgresNotionSingleOperatorAuthorizationStore(
        connection_factory
    ).load_page(authority, "page-atlas")

    assert principal.tenant_id == authority.tenant_id
    assert principal.principal_id == "local-operator"
    assert principal.policy_version == 1
    assert principal.compartments == frozenset({"notion.page:page-atlas"})
    assert entitlement.capability is EntitlementCapability.FINE_GRAINED
    assert entitlement.allowed_principal_ids == ("local-operator",)
    assert entitlement.allowed_group_ids == ()
    assert not entitlement.tenant_visible
    assert entitlement.source_acl_version is not None
    with connection_factory() as connection:
        stored = connection.execute(
            "SELECT to_jsonb(item)::text "
            "FROM connector_runtime.notion_single_operator_authorizations AS item"
        ).fetchone()
    assert stored is not None
    assert "secret://" not in stored[0]
    assert "token" not in stored[0]


def test_data_source_assignment_gives_every_row_one_inherited_audience(
    connection_factory,
) -> None:
    authority = _data_sources()
    _register(connection_factory, authority)
    assignment = _assignment(authority, resource_id="data-source-atlas")
    store = PostgresNotionSingleOperatorAuthorizationStore(connection_factory)
    store.record(assignment, authority=authority)

    principal, entitlement = store.load_data_source(authority, "data-source-atlas")

    assert principal.compartments == frozenset({"notion.data_source:data-source-atlas"})
    assert entitlement.allowed_principal_ids == ("local-operator",)
    assert entitlement.source_acl_version is not None


def test_aggregate_capability_binds_restarted_operator_store(connection_factory) -> None:
    authority = _pages()
    _register(connection_factory, authority)
    authorization = PostgresNotionSingleOperatorAuthorizationStore(connection_factory)
    authorization.record(_assignment(authority, resource_id="page-atlas"), authority=authority)
    calls: list[dict[str, object]] = []
    receipt = cast(Any, SimpleNamespace(kind="page-receipt"))

    class Pages:
        def project_latest(self, **values: object) -> object:
            calls.append(values)
            return receipt

    restarted = PostgresNotionSingleOperatorAuthorizationStore(connection_factory)
    capability = NotionV3AggregateCapability(
        authority_store=PostgresNotionInstallationAuthorityStore(connection_factory),
        pages=cast(Any, Pages()),
        data_sources=cast(Any, object()),
        page_authorization=restarted.load_page,
        data_source_authorization=restarted.load_data_source,
        source_registrar=lambda _authority: None,
    )
    installation = _installation(authority)

    assert (
        capability.project_page(
            installation=installation,
            assertion=AuthorityAssertionV1(
                tenant_id=authority.tenant_id,
                source_instance_id=authority.source_instance_id,
                connector_installation_id=authority.connector_installation_id,
                installation_generation=authority.installation_generation,
                source_type="notion",
            ),
            page_id="page-atlas",
        )
        is receipt
    )
    assert cast(PrincipalContext, calls[0]["principal"]).principal_id == "local-operator"
    assert cast(DocumentEntitlement, calls[0]["entitlement"]).allowed_principal_ids == (
        "local-operator",
    )


def test_assignment_is_immutable_and_exact_resource_fenced(connection_factory) -> None:
    authority = _pages()
    _register(connection_factory, authority)
    store = PostgresNotionSingleOperatorAuthorizationStore(connection_factory)
    assignment = _assignment(authority, resource_id="page-atlas")
    store.record(assignment, authority=authority)

    with pytest.raises(NotionSingleOperatorAuthorizationConflict, match="different"):
        store.record(
            assignment.model_copy(update={"principal_id": "different-operator"}),
            authority=authority,
        )
    with pytest.raises(NotionSingleOperatorAuthorizationUnavailable, match="selected"):
        store.record(
            assignment.model_copy(update={"resource_id": "page-outside"}),
            authority=authority,
        )
    with pytest.raises(NotionSingleOperatorAuthorizationUnavailable):
        store.load_page(authority, "page-outside")


def test_assignment_requires_deterministic_resource_compartment(connection_factory) -> None:
    authority = _pages().model_copy(
        update={
            "selected_pages": (
                _pages()
                .selected_pages[0]
                .model_copy(update={"access": AccessLabel(tenant_id="tenant-notion-operator")}),
            )
        }
    )
    _register(connection_factory, authority)
    store = PostgresNotionSingleOperatorAuthorizationStore(connection_factory)

    with pytest.raises(NotionSingleOperatorAuthorizationConflict, match="compartment"):
        store.record(_assignment(authority, resource_id="page-atlas"), authority=authority)

    assert notion_resource_compartment_v1("pages", "page-atlas") == ("notion.page:page-atlas")


def test_pause_or_generation_change_revokes_loaded_assignment(connection_factory) -> None:
    authority = _pages()
    _register(connection_factory, authority)
    store = PostgresNotionSingleOperatorAuthorizationStore(connection_factory)
    store.record(_assignment(authority, resource_id="page-atlas"), authority=authority)
    state = PostgresAcquisitionState(connection_factory)

    state.set_paused(
        _installation(authority),
        paused=True,
        operator_id="synthetic-operator",
        reason="operator_pause",
        now=NOW,
    )
    with pytest.raises(NotionSingleOperatorAuthorizationUnavailable, match="inactive"):
        store.load_page(authority, "page-atlas")

    state.set_paused(
        _installation(authority),
        paused=False,
        operator_id="synthetic-operator",
        reason="operator_resume",
        now=NOW,
    )
    changed_generation = _pages(generation=5)
    state.register_installation(
        _installation(changed_generation),
        now=NOW,
    )
    with pytest.raises(NotionSingleOperatorAuthorizationUnavailable):
        store.load_page(authority, "page-atlas")


def test_authorization_receipt_reloads_across_timezones_and_rejects_tampering(connection_factory):
    authority = _pages()
    _register(connection_factory, authority)
    assignment = _assignment(authority, resource_id="page-atlas")
    western = assignment.model_copy(
        update={"observed_at": assignment.observed_at.astimezone(timezone(timedelta(hours=-8)))}
    )

    def store(zone):
        def connect():
            connection = connection_factory()
            connection.execute("SELECT set_config('TimeZone', %s, false)", (zone,))
            connection.commit()
            return connection

        return PostgresNotionSingleOperatorAuthorizationStore(connect)

    def legacy_digest(value):
        body = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
        return hashlib.sha256(body).hexdigest()

    utc, nepal = store("UTC"), store("Asia/Kathmandu")
    nepal.record(western, authority=authority)
    canonical = legacy_digest(assignment.model_dump(mode="json"))
    assert utc.load_page(authority, "page-atlas") == nepal.load_page(authority, "page-atlas")
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT authorization_digest FROM connector_runtime.notion_single_operator_authorizations"
        ).fetchone() == (canonical,)

    # The pre-consolidation writer hashed the original offset and stored only a timestamptz.
    original = western.model_dump(mode="json")
    historical = legacy_digest(original)
    with connection_factory() as connection:
        connection.execute(
            "UPDATE connector_runtime.notion_single_operator_authorizations SET authorization_digest=%s",
            (historical,),
        )
    for reader in (utc, nepal):
        reader.record(assignment, authority=authority)
        entitlement, principal = reader.load_page(authority, "page-atlas")
        assert principal.principal_id == assignment.principal_id
        assert entitlement.source_acl_version == "notion-single-operator-v1:" + legacy_digest(
            {"authorization": original, "required_compartments": ["notion.page:page-atlas"]}
        )
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT authorization_digest FROM connector_runtime.notion_single_operator_authorizations"
        ).fetchone() == (historical,)
        connection.execute(
            "UPDATE connector_runtime.notion_single_operator_authorizations SET policy_version=2"
        )
    with pytest.raises(NotionSingleOperatorAuthorizationConflict, match="digest"):
        nepal.load_page(authority, "page-atlas")
