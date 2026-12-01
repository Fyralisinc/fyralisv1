"""Replayed complete page custody cannot bypass mixed-resource overlap rejection."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from fyralis.app.notion_ingestion import NotionPageIngestionService
from fyralis.app.notion_installation_authority import notion_authority_digest_v1
from fyralis.connectors.notion.managed_acquisition import managed_notion_acquisition_installation_v2
from fyralis.connectors.notion.managed_types import ManagedNotionAuthorityV2
from fyralis.connectors.notion.types import NotionTrustedDataSourceV1
from fyralis.evidence import DocumentEntitlement, EntitlementCapability
from fyralis.foundation import AccessLabel, PrincipalContext
from tests.connectors.test_notion_v3_document_replay import (
    AUTHORITY,
    _capture_with_raw,
    _complete_capture,
    _custody_receipts,
)


def test_managed_page_replay_rejects_selected_data_source_parent_before_publication():
    parent = ManagedNotionAuthorityV2(
        maximum_rows_per_data_source=20,
        **{
            key: getattr(AUTHORITY, key)
            for key in (
                "enabled",
                "tenant_id",
                "source_instance_id",
                "connector_installation_id",
                "installation_generation",
                "workspace_id",
                "selected_pages",
            )
        },
        selected_data_sources=(
            NotionTrustedDataSourceV1(
                data_source_id="table-reviewed",
                display_name="Reviewed table",
                access=AccessLabel(tenant_id=AUTHORITY.tenant_id),
            ),
        ),
    )
    captures = list(_complete_capture())
    for index in (0, len(captures) - 1):
        delivery, raw = captures[index]
        payload = json.loads(raw)
        payload["parent"] = {"type": "data_source_id", "data_source_id": "table-reviewed"}
        captures[index] = _capture_with_raw(delivery, json.dumps(payload).encode())
    objects, receipts = _custody_receipts(tuple(captures))

    class Acquisition:
        def completed_attempts_between_latest_fences(self, *_args, **_kwargs):
            return tuple(SimpleNamespace(receipt=receipt) for receipt in receipts)

    class Forbidden:
        def __getattr__(self, name):
            raise AssertionError(f"overlapping replay reached publication: {name}")

    service = NotionPageIngestionService(Acquisition(), objects, Forbidden(), Forbidden())
    with pytest.raises(ValueError, match="Select a row through its data source"):
        service.project_managed_latest(
            installation=managed_notion_acquisition_installation_v2(
                parent,
                authority_digest=notion_authority_digest_v1(parent),
                credential_reference="secret://synthetic/notion",
            ),
            authority=parent,
            page_id="page-root",
            entitlement=DocumentEntitlement(
                capability=EntitlementCapability.FINE_GRAINED,
                allowed_principal_ids=("notion-ingestion",),
                observed_at=receipts[-1].captured_at,
            ),
            principal=PrincipalContext(
                tenant_id=parent.tenant_id, principal_id="notion-ingestion", policy_version=1
            ),
        )
