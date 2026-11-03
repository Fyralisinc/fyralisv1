from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, cast

import pytest

from fyralis.app.notion_ingestion_capability import NotionV3AggregateCapability
from fyralis.connectors import (
    AcquisitionInstallationV1,
    NotionDataSourceAuthorityV1,
    NotionInstallationAuthorityV1,
    NotionTrustedDataSourceV1,
    NotionTrustedPageV1,
)
from fyralis.evidence import DocumentEntitlement, EntitlementCapability
from fyralis.foundation import AccessLabel, PrincipalContext, PrincipalId, TenantId
from fyralis.ingestion import AuthorityAssertionV1

NOW = datetime(2026, 11, 3, 18, 0, tzinfo=UTC)
TENANT = TenantId("tenant-notion")


def _assertion(*, installation_id: str = "notion-pages") -> AuthorityAssertionV1:
    return AuthorityAssertionV1(
        tenant_id=TENANT,
        source_instance_id="notion:synthetic",
        connector_installation_id=installation_id,
        installation_generation=3,
        source_type="notion",
    )


def _installation(*, installation_id: str = "notion-pages") -> AcquisitionInstallationV1:
    return AcquisitionInstallationV1(
        tenant_id=TENANT,
        source_instance_id="notion:synthetic",
        connector_installation_id=installation_id,
        installation_generation=3,
        source_type="notion",
        authority_digest="a" * 64,
        credential_reference="secret://synthetic/notion/token",
        enabled=True,
    )


def _page_authority(*, enabled: bool = True) -> NotionInstallationAuthorityV1:
    return NotionInstallationAuthorityV1(
        enabled=enabled,
        tenant_id=TENANT,
        source_instance_id="notion:synthetic",
        connector_installation_id="notion-pages",
        installation_generation=3,
        workspace_id="workspace-synthetic",
        selected_pages=(
            NotionTrustedPageV1(
                page_id="page-atlas",
                display_name="Atlas",
                access=AccessLabel(
                    tenant_id=TENANT,
                    required_compartments=frozenset({"notion.page:page-atlas"}),
                ),
            ),
        ),
    )


def _data_source_authority() -> NotionDataSourceAuthorityV1:
    return NotionDataSourceAuthorityV1(
        enabled=True,
        tenant_id=TENANT,
        source_instance_id="notion:synthetic",
        connector_installation_id="notion-data-sources",
        installation_generation=3,
        workspace_id="workspace-synthetic",
        selected_data_sources=(
            NotionTrustedDataSourceV1(
                data_source_id="data-source-atlas",
                display_name="Atlas tracker",
                access=AccessLabel(
                    tenant_id=TENANT,
                    required_compartments=frozenset({"notion.data_source:data-source-atlas"}),
                ),
            ),
        ),
    )


def _principal() -> PrincipalContext:
    return PrincipalContext(
        tenant_id=TENANT,
        principal_id=PrincipalId("notion-projector"),
        policy_version=1,
        compartments=frozenset({"notion.page:page-atlas"}),
    )


def _entitlement() -> DocumentEntitlement:
    return DocumentEntitlement(
        capability=EntitlementCapability.FINE_GRAINED,
        allowed_principal_ids=("notion-projector",),
        source_acl_version="notion-synthetic-v1",
        observed_at=NOW,
    )


def test_page_capability_reloads_authority_and_authorization_before_projection() -> None:
    events: list[object] = []
    authority = _page_authority()
    receipt = cast(Any, SimpleNamespace(kind="page-receipt"))

    class Store:
        def load_pages(self, assertion: AuthorityAssertionV1) -> NotionInstallationAuthorityV1:
            events.append(("load-authority", assertion))
            return authority

        def load_data_sources(self, assertion: AuthorityAssertionV1) -> NotionDataSourceAuthorityV1:
            raise AssertionError(f"wrong authority family: {assertion}")

    class Pages:
        def project_latest(self, **values: object) -> object:
            events.append(("project-page", values))
            return receipt

    capability = NotionV3AggregateCapability(
        authority_store=Store(),
        pages=cast(Any, Pages()),
        data_sources=cast(Any, object()),
        page_authorization=lambda loaded, page_id: (
            events.append(("authorize-page", loaded, page_id)) or (_entitlement(), _principal())
        ),
        data_source_authorization=lambda _loaded, _data_source_id: (_principal(), {}),
        source_registrar=lambda loaded: events.append(("register-source", loaded)),
    )
    installation = _installation()
    assertion = _assertion()

    assert (
        capability.project_page(
            installation=installation,
            assertion=assertion,
            page_id="page-atlas",
        )
        is receipt
    )
    assert events == [
        ("load-authority", assertion),
        ("authorize-page", authority, "page-atlas"),
        ("register-source", authority),
        (
            "project-page",
            {
                "installation": installation,
                "authority": authority,
                "page_id": "page-atlas",
                "entitlement": _entitlement(),
                "principal": _principal(),
            },
        ),
    ]


def test_data_source_capability_inherits_one_resource_entitlement_for_rows() -> None:
    authority = _data_source_authority()
    entitlement = _entitlement()
    receipt = cast(Any, SimpleNamespace(kind="row-receipt"))
    calls: list[dict[str, object]] = []

    class Store:
        def load_pages(self, assertion: AuthorityAssertionV1) -> NotionInstallationAuthorityV1:
            raise AssertionError(f"wrong authority family: {assertion}")

        def load_data_sources(self, assertion: AuthorityAssertionV1) -> NotionDataSourceAuthorityV1:
            return authority

    class DataSources:
        def project_latest(self, **values: object) -> tuple[object, ...]:
            calls.append(values)
            return (receipt,)

    capability = NotionV3AggregateCapability(
        authority_store=Store(),
        pages=cast(Any, object()),
        data_sources=cast(Any, DataSources()),
        page_authorization=lambda _loaded, _page_id: (_entitlement(), _principal()),
        data_source_authorization=lambda loaded, data_source_id: (
            _principal(),
            entitlement,
        ),
        source_registrar=lambda loaded: calls.append({"registered": loaded}),
    )
    installation = _installation(installation_id="notion-data-sources")

    assert capability.project_data_source(
        installation=installation,
        assertion=_assertion(installation_id="notion-data-sources"),
        data_source_id="data-source-atlas",
    ) == (receipt,)
    assert calls == [
        {"registered": authority},
        {
            "installation": installation,
            "authority": authority,
            "data_source_id": "data-source-atlas",
            "entitlements": entitlement,
            "principal": _principal(),
        },
    ]


def test_capability_rejects_untrusted_identity_before_authority_or_access_lookup() -> None:
    class Forbidden:
        def __getattr__(self, name: str) -> Any:
            raise AssertionError(f"untrusted work reached {name}")

    capability = NotionV3AggregateCapability(
        authority_store=cast(Any, Forbidden()),
        pages=cast(Any, Forbidden()),
        data_sources=cast(Any, Forbidden()),
        page_authorization=cast(Any, Forbidden()),
        data_source_authorization=cast(Any, Forbidden()),
        source_registrar=cast(Any, Forbidden()),
    )

    with pytest.raises(ValueError, match="installation identity"):
        capability.project_page(
            installation=_installation(),
            assertion=_assertion(installation_id="different-installation"),
            page_id="page-atlas",
        )


def test_capability_rejects_inactive_authority_before_access_lookup() -> None:
    class Store:
        def load_pages(self, _assertion: AuthorityAssertionV1) -> NotionInstallationAuthorityV1:
            return _page_authority(enabled=False)

        def load_data_sources(
            self, _assertion: AuthorityAssertionV1
        ) -> NotionDataSourceAuthorityV1:
            raise AssertionError("wrong authority family")

    def forbidden(*_args: object) -> Any:
        raise AssertionError("inactive authority reached authorization or projection")

    capability = NotionV3AggregateCapability(
        authority_store=Store(),
        pages=cast(Any, forbidden),
        data_sources=cast(Any, forbidden),
        page_authorization=forbidden,
        data_source_authorization=forbidden,
        source_registrar=forbidden,
    )

    with pytest.raises(ValueError, match="inactive"):
        capability.project_page(
            installation=_installation(),
            assertion=_assertion(),
            page_id="page-atlas",
        )


def test_capability_rejects_mismatched_loaded_authority_before_access_lookup() -> None:
    class Store:
        def load_pages(self, _assertion: AuthorityAssertionV1) -> NotionInstallationAuthorityV1:
            return _page_authority().model_copy(update={"source_instance_id": "notion:other"})

        def load_data_sources(
            self, _assertion: AuthorityAssertionV1
        ) -> NotionDataSourceAuthorityV1:
            raise AssertionError("wrong authority family")

    def forbidden(*_args: object) -> Any:
        raise AssertionError("mismatched authority reached authorization or projection")

    capability = NotionV3AggregateCapability(
        authority_store=Store(),
        pages=cast(Any, forbidden),
        data_sources=cast(Any, forbidden),
        page_authorization=forbidden,
        data_source_authorization=forbidden,
        source_registrar=forbidden,
    )

    with pytest.raises(ValueError, match="loaded authority identity"):
        capability.project_page(
            installation=_installation(),
            assertion=_assertion(),
            page_id="page-atlas",
        )


def test_capability_requires_source_registration_after_authorization_before_projection() -> None:
    authority = _page_authority()
    events: list[str] = []

    class Store:
        def load_pages(self, _assertion: AuthorityAssertionV1) -> NotionInstallationAuthorityV1:
            events.append("authority")
            return authority

        def load_data_sources(
            self, _assertion: AuthorityAssertionV1
        ) -> NotionDataSourceAuthorityV1:
            raise AssertionError("wrong authority family")

    class Pages:
        def project_latest(self, **_values: object) -> object:
            events.append("projection")
            return object()

    def register(_authority: object) -> None:
        events.append("register")
        raise RuntimeError("source descriptor conflict")

    capability = NotionV3AggregateCapability(
        authority_store=Store(),
        pages=cast(Any, Pages()),
        data_sources=cast(Any, object()),
        page_authorization=lambda _loaded, _page_id: (
            events.append("authorization") or (_entitlement(), _principal())
        ),
        data_source_authorization=lambda _loaded, _data_source_id: (_principal(), _entitlement()),
        source_registrar=register,
    )

    with pytest.raises(RuntimeError, match="descriptor conflict"):
        capability.project_page(
            installation=_installation(),
            assertion=_assertion(),
            page_id="page-atlas",
        )

    assert events == ["authority", "authorization", "register"]
