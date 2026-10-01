from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import UTC, datetime

import pytest
from psycopg import Connection

from fyralis.app.notion_documents import (
    NotionAuthorityRestrictionService,
    NotionDocumentLifecycleService,
    NotionDocumentProjectionService,
)
from fyralis.connectors import adapt_notion_page_tombstone_v1
from fyralis.connectors.notion import (
    NotionInstallationAuthorityV1,
    NotionResourcePageV1,
    NotionTrustedPageV1,
    bind_notion_resource_delivery_v1,
    restrictive_notion_authority_delta_v1,
)
from fyralis.connectors.runtime import RawCaptureMessageV2, RawDeliveryV1
from fyralis.evidence import (
    DocumentEntitlement,
    EntitlementCapability,
    EvidenceLedger,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.foundation import AccessLabel, FrozenClock, PrincipalContext, PrincipalId
from fyralis.objects import ObjectRegistry
from tests.app.test_notion_document_projection import _adaptation


def _authority(tenant: str) -> NotionInstallationAuthorityV1:
    return NotionInstallationAuthorityV1(
        enabled=True,
        tenant_id=tenant,
        source_instance_id="notion:synthetic",
        connector_installation_id="notion-installation-synthetic",
        installation_generation=2,
        workspace_id="notion-workspace-synthetic",
        selected_pages=(
            NotionTrustedPageV1(
                page_id="page-root",
                display_name="Synthetic root",
                access=AccessLabel(
                    tenant_id=tenant,
                    required_compartments=frozenset({"notion-page-root"}),
                ),
            ),
        ),
    )


def _metadata(authority: NotionInstallationAuthorityV1, *, archived: bool) -> NotionResourcePageV1:
    raw = json.dumps(
        {
            "archived": archived,
            "created_time": "2024-01-01T00:00:00.000Z",
            "id": "page-root",
            "in_trash": False,
            "last_edited_time": "2026-09-02T00:00:00.000Z",
            "object": "page",
            "properties": {},
            "url": "https://notion.invalid/page-root",
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    page = NotionResourcePageV1(
        installation_generation=2,
        resource_kind="notion_page_metadata",
        resource_id="page/page-root/metadata",
        request_cursor=None,
        next_cursor=None,
        complete=True,
        raw_response=raw,
        raw_digest=hashlib.sha256(raw).hexdigest(),
    )
    message = RawCaptureMessageV2(
        schema_version="raw-capture-message-v2",
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=2,
        capture_id="d" * 32,
        ingress_kind="notion_poll",
        resource_kind=page.resource_kind,
        resource_id=page.resource_id,
        stream_name="fyralis.v1.raw.notion",
        object_key=f"raw/v2/{page.raw_digest}",
        object_content_digest=page.raw_digest,
        object_content_length=len(raw),
    )
    return bind_notion_resource_delivery_v1(
        page,
        RawDeliveryV1(
            stream_name="fyralis.v1.raw.notion",
            partition=0,
            offset=20,
            message=json.dumps(
                message.model_dump(mode="json"), sort_keys=True, separators=(",", ":")
            ).encode(),
        ),
        authority=authority,
    )


def _entitlement() -> DocumentEntitlement:
    return DocumentEntitlement(
        capability=EntitlementCapability.UNAVAILABLE,
        source_acl_version="notion-archived-v2",
        observed_at=datetime(2026, 9, 2, 0, 0, 1, tzinfo=UTC),
    )


def test_explicit_archived_metadata_hides_sections_and_complete_revision_restores(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: str,
) -> None:
    clock = FrozenClock(instant)
    evidence = EvidenceLedger(connection_factory, clock=clock)
    objects = ObjectRegistry(connection_factory, evidence, clock=clock)
    evidence.register_source(
        SourceDescriptor(
            tenant_id=tenant,
            source_instance_id="notion:synthetic",
            descriptor_version=1,
            source_type="notion",
            semantic_role="company knowledge document",
            authority_notes="provider-free governed Notion capture",
            freshness_notes="complete revision-consistent page inventory",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )
    principal = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("notion-reader"),
        compartments=frozenset({"notion-page-root"}),
        policy_version=1,
    )
    projected = NotionDocumentProjectionService(evidence, objects).project(
        _adaptation(tenant), principal=principal, command_id="notion-page-root-r1"
    )
    tombstone = adapt_notion_page_tombstone_v1(
        _metadata(_authority(tenant), archived=True),
        authority=_authority(tenant),
        entitlement=_entitlement(),
        predecessor_revision_key="2026-09-01T00:00:00.000000+00:00",
    )

    first = NotionDocumentLifecycleService(evidence).project_tombstone(
        tombstone, command_id="notion-page-root-archived-v2"
    )
    replay = NotionDocumentLifecycleService(evidence).project_tombstone(
        tombstone, command_id="notion-page-root-archived-v2"
    )

    assert replay == first
    assert first.document.section_count == 0
    assert first.document.removed_sections == 1
    assert first.capture_inventory_digest == tombstone.capture_inventory_digest
    assert (
        evidence.document_manifest(tenant, "notion:synthetic", "notion:page:page-root", principal)
        is None
    )
    assert (
        evidence.visible_evidence_ids(
            tenant,
            frozenset(item.evidence_id for item in projected.document.inserted_evidence),
            principal,
        )
        == frozenset()
    )
    base = _adaptation(tenant)
    restored_entitlement = base.occurrence.entitlement.model_copy(
        update={
            "source_acl_version": "notion-restored-v3",
            "observed_at": datetime(2026, 9, 3, 0, 0, 1, tzinfo=UTC),
        }
    )
    restored_occurrence = base.occurrence.model_copy(
        update={
            "revision_key": "2026-09-03T00:00:00.000000+00:00",
            "predecessor_revision_key": "2026-09-02T00:00:00.000000+00:00",
            "revision_order": 1_788_393_600_000_000,
            "source_updated_at": datetime(2026, 9, 3, tzinfo=UTC),
            "entitlement": restored_entitlement,
            "raw_content_digest": hashlib.sha256(b"restored-complete-inventory").hexdigest(),
        }
    )
    restored = base.model_copy(
        update={
            "occurrence": restored_occurrence,
            "capture_inventory_digest": hashlib.sha256(b"restored-inventory").hexdigest(),
        }
    )

    restored_receipt = NotionDocumentProjectionService(evidence, objects).project(
        restored, principal=principal, command_id="notion-page-root-restored-v3"
    )

    manifest = evidence.document_manifest(
        tenant, "notion:synthetic", "notion:page:page-root", principal
    )
    assert manifest is not None
    assert manifest.revision_key == "2026-09-03T00:00:00.000000+00:00"
    assert restored_receipt.document_object_id == projected.document_object_id
    assert evidence.visible_evidence_ids(
        tenant,
        frozenset(item.evidence_id for item in restored_receipt.document.inserted_evidence),
        principal,
    ) == frozenset(item.evidence_id for item in restored_receipt.document.inserted_evidence)


def test_active_metadata_cannot_be_used_as_a_tombstone(tenant: str) -> None:
    authority = _authority(tenant)

    with pytest.raises(ValueError, match="Notion page metadata is not an explicit tombstone"):
        adapt_notion_page_tombstone_v1(
            _metadata(authority, archived=False),
            authority=authority,
            entitlement=_entitlement(),
            predecessor_revision_key="2026-09-01T00:00:00.000000+00:00",
        )


def test_tombstone_rejects_generation_drift(tenant: str) -> None:
    authority = _authority(tenant)
    changed = authority.model_copy(update={"installation_generation": 3})

    with pytest.raises(
        ValueError, match="Notion tombstone does not match current installation generation"
    ):
        adapt_notion_page_tombstone_v1(
            _metadata(authority, archived=True),
            authority=changed,
            entitlement=_entitlement(),
            predecessor_revision_key="2026-09-01T00:00:00.000000+00:00",
        )


def test_selected_page_removal_revokes_visibility_without_claiming_deletion(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: str,
) -> None:
    clock = FrozenClock(instant)
    evidence = EvidenceLedger(connection_factory, clock=clock)
    objects = ObjectRegistry(connection_factory, evidence, clock=clock)
    evidence.register_source(
        SourceDescriptor(
            tenant_id=tenant,
            source_instance_id="notion:synthetic",
            descriptor_version=1,
            source_type="notion",
            semantic_role="company knowledge document",
            authority_notes="provider-free governed Notion capture",
            freshness_notes="complete revision-consistent page inventory",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )
    principal = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("notion-reader"),
        compartments=frozenset({"notion-page-root"}),
        policy_version=1,
    )
    projected = NotionDocumentProjectionService(evidence, objects).project(
        _adaptation(tenant), principal=principal, command_id="notion-page-root-r1"
    )
    prior = _authority(tenant).model_copy(
        update={
            "selected_pages": (
                *_authority(tenant).selected_pages,
                NotionTrustedPageV1(
                    page_id="page-other",
                    display_name="Other",
                    access=AccessLabel(tenant_id=tenant),
                ),
            )
        }
    )
    current = prior.model_copy(update={"selected_pages": (prior.selected_pages[1],)})
    restriction = restrictive_notion_authority_delta_v1(
        prior, current, observed_at=datetime(2026, 9, 3, tzinfo=UTC)
    )

    first = NotionAuthorityRestrictionService(evidence).apply(restriction)
    replay = NotionAuthorityRestrictionService(evidence).apply(restriction)

    assert replay == first
    assert restriction.revoked_page_ids == ("page-root",)
    assert first.unknown_page_ids == ()
    assert len(first.entitlement_receipts) == 1
    assert (
        evidence.visible_evidence_ids(
            tenant,
            frozenset(item.evidence_id for item in projected.document.inserted_evidence),
            principal,
        )
        == frozenset()
    )
    with connection_factory() as connection:
        head = connection.execute(
            """SELECT is_active FROM evidence.document_heads
               WHERE tenant_id=%s AND source_instance_id='notion:synthetic'
                 AND document_key='notion:page:page-root'""",
            (tenant,),
        ).fetchone()
    assert head == (True,)


def test_authority_generation_change_revokes_every_prior_page(tenant: str) -> None:
    prior = _authority(tenant)
    current = prior.model_copy(update={"installation_generation": 3})

    restriction = restrictive_notion_authority_delta_v1(
        prior, current, observed_at=datetime(2026, 9, 3, tzinfo=UTC)
    )

    assert restriction.revoked_page_ids == ("page-root",)
    assert restriction.policy_changed_page_ids == ()


def test_broader_compartment_policy_does_not_rewrite_old_stricter_evidence(tenant: str) -> None:
    prior = _authority(tenant)
    current_page = prior.selected_pages[0].model_copy(
        update={"access": AccessLabel(tenant_id=tenant)}
    )
    current = prior.model_copy(update={"selected_pages": (current_page,)})

    restriction = restrictive_notion_authority_delta_v1(
        prior, current, observed_at=datetime(2026, 9, 3, tzinfo=UTC)
    )

    assert restriction.revoked_page_ids == ()
    assert restriction.policy_changed_page_ids == ()


def test_narrower_compartment_policy_parks_old_broader_evidence(tenant: str) -> None:
    prior = _authority(tenant)
    current_page = prior.selected_pages[0].model_copy(
        update={
            "access": AccessLabel(
                tenant_id=tenant,
                required_compartments=frozenset({"notion-page-root", "restricted"}),
            )
        }
    )
    current = prior.model_copy(update={"selected_pages": (current_page,)})

    restriction = restrictive_notion_authority_delta_v1(
        prior, current, observed_at=datetime(2026, 9, 3, tzinfo=UTC)
    )

    assert restriction.revoked_page_ids == ()
    assert restriction.policy_changed_page_ids == ("page-root",)


def test_authority_restriction_rejects_identity_drift_and_tampering(
    tenant: str,
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
) -> None:
    prior = _authority(tenant)
    wrong = prior.model_copy(update={"source_instance_id": "notion:other"})
    with pytest.raises(ValueError, match="identities do not match"):
        restrictive_notion_authority_delta_v1(
            prior, wrong, observed_at=datetime(2026, 9, 3, tzinfo=UTC)
        )
    restriction = restrictive_notion_authority_delta_v1(
        prior,
        prior.model_copy(update={"installation_generation": 3}),
        observed_at=datetime(2026, 9, 3, tzinfo=UTC),
    ).model_copy(update={"restriction_digest": "0" * 64})
    with pytest.raises(ValueError, match="digest does not match"):
        NotionAuthorityRestrictionService(
            EvidenceLedger(connection_factory, clock=FrozenClock(instant))
        ).apply(restriction)
