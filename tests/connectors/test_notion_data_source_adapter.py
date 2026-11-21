from __future__ import annotations

import json
from datetime import UTC, datetime

import psycopg
import pytest

from fyralis.app.notion_documents import (
    NotionDocumentLifecycleService,
    NotionDocumentProjectionReceiptV1,
    NotionDocumentProjectionService,
)
from fyralis.connectors import (
    adapt_notion_data_source_row_capture_v1,
    adapt_notion_data_source_row_tombstone_v1,
    normalize_notion_document_v1,
)
from fyralis.connectors.notion import (
    build_notion_data_source_capture_inventory_v1,
    build_notion_data_source_property_capture_inventory_v1,
    build_notion_data_source_row_capture_inventory_v1,
    prepare_notion_data_source_property_capture_v1,
)
from fyralis.connectors.notion.coverage import NotionUnsupportedCoverage
from fyralis.evidence import (
    DocumentBlockKind,
    DocumentEntitlement,
    EntitlementCapability,
    EvidenceLedger,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId
from fyralis.objects import ObjectRegistry, ResolutionKind, SourceReferenceInput
from tests.connectors.test_notion_data_source_inventory import (
    AUTHORITY,
    _bound,
    _capture,
    _list,
    _row,
)


def _entitlement() -> DocumentEntitlement:
    return DocumentEntitlement(
        capability=EntitlementCapability.FINE_GRAINED,
        allowed_principal_ids=("notion-reader",),
        source_acl_version="synthetic-data-source-acl-v1",
        observed_at=datetime(2026, 9, 2, 0, 0, 1, tzinfo=UTC),
    )


def _property_pages(row: dict[str, object], *, first_order: int):
    properties = row["properties"]
    assert isinstance(properties, dict)
    pages = []
    for raw in properties.values():
        assert isinstance(raw, dict)
        property_type = raw["type"]
        if property_type not in {"people", "rich_text", "title"}:
            continue
        property_id = raw["id"]
        values = raw[property_type]
        assert isinstance(property_id, str)
        assert isinstance(values, list)
        payload = {
            "object": "list",
            "has_more": False,
            "next_cursor": None,
            "results": [
                {
                    "object": "property_item",
                    "id": property_id,
                    "type": property_type,
                    property_type: value,
                }
                for value in values
            ],
            "property_item": {
                "id": property_id,
                "type": property_type,
                property_type: {},
                "next_url": None,
            },
        }
        pages.append(
            _bound(
                (f"data_source/data-source-atlas/page/row-one/item/{property_type}/{property_id}"),
                "notion_data_source_property_items",
                json.dumps(payload, sort_keys=True, separators=(",", ":")).encode(),
                order=first_order + len(pages),
            )
        )
    return tuple(pages)


def _prepared_properties(
    data_source,
    query_pages,
    property_pages,
    closing,
):
    inventory = build_notion_data_source_property_capture_inventory_v1(
        data_source,
        query_pages,
        property_pages,
        closing,
        authority=AUTHORITY,
        row_page_id="row-one",
    )
    return prepare_notion_data_source_property_capture_v1(
        inventory,
        data_source,
        query_pages,
        property_pages,
        closing,
        authority=AUTHORITY,
    )


def _row_tombstone(*, archived: bool = True):
    row = _row()
    row["archived"] = archived
    row["last_edited_time"] = "2026-09-03T00:00:00.000Z"
    metadata = _bound(
        "data_source/data-source-atlas/page/row-one/metadata",
        "notion_data_source_page_metadata",
        json.dumps(row, sort_keys=True, separators=(",", ":")).encode(),
        order=20,
    )
    return adapt_notion_data_source_row_tombstone_v1(
        metadata,
        authority=AUTHORITY,
        entitlement=DocumentEntitlement(
            capability=EntitlementCapability.UNAVAILABLE,
            source_acl_version="synthetic-row-archived-v2",
            observed_at=datetime(2026, 9, 3, 0, 0, 1, tzinfo=UTC),
        ),
        predecessor_revision_key="2026-09-02T00:00:00.000000+00:00",
    )


def _adaptation(row_override: dict[str, object] | None = None):
    query_pages, block_pages, _closing = _capture()
    captured_row = _row() if row_override is None else row_override
    if row_override is not None:
        query_pages = (
            _bound(
                "data_source/data-source-atlas/query",
                "notion_data_source_query",
                _list([row_override], next_cursor="query-next"),
                order=1,
                next_cursor="query-next",
            ),
            query_pages[1],
        )
    property_pages = _property_pages(captured_row, first_order=5)
    closing = _bound(
        "data_source/data-source-atlas/page/row-one/metadata",
        "notion_data_source_page_metadata",
        json.dumps(captured_row, sort_keys=True, separators=(",", ":")).encode(),
        order=5 + len(property_pages),
    )
    data_source = build_notion_data_source_capture_inventory_v1(
        query_pages,
        authority=AUTHORITY,
        data_source_id="data-source-atlas",
    )
    row = build_notion_data_source_row_capture_inventory_v1(
        data_source,
        query_pages,
        block_pages,
        closing,
        authority=AUTHORITY,
        row_page_id="row-one",
    )
    prepared_properties = _prepared_properties(data_source, query_pages, property_pages, closing)
    return adapt_notion_data_source_row_capture_v1(
        row,
        data_source,
        query_pages,
        block_pages,
        closing,
        authority=AUTHORITY,
        entitlement=_entitlement(),
        property_capture=prepared_properties,
    )


def test_complete_row_becomes_deterministic_canonical_document() -> None:
    adapted = _adaptation()

    assert adapted.occurrence.document_key == "notion:page:row-one"
    assert adapted.occurrence.title == "Ship Atlas"
    assert adapted.occurrence.mime_type == "application/vnd.notion.database-row"
    assert adapted.occurrence.access == AUTHORITY.selected_data_sources[0].access
    assert adapted.data_source_inventory_digest is not None
    assert adapted.property_inventory_digest is not None
    assert adapted.primary_object_claim.reference_namespace == "notion.page.id"
    assert adapted.primary_object_claim.reference_value == "row-one"
    assert tuple(block.kind for block in adapted.occurrence.blocks) == (
        DocumentBlockKind.HEADING,
        DocumentBlockKind.CODE,
        DocumentBlockKind.PARAGRAPH,
    )
    assert '"Name"' in adapted.occurrence.blocks[1].text
    assert adapted.occurrence.blocks[2].text == "Dependency approved."
    assert adapted.occurrence.blocks[2].parent_native_block_id == "block-parent"
    normalized = normalize_notion_document_v1(adapted.occurrence)
    assert normalized.sections
    assert "Ship Atlas" in normalized.sections[0].content


def test_complete_property_capture_replaces_truncated_query_values() -> None:
    query_pages, block_pages, _closing = _capture()
    row = _row(title="Ship…")
    query_pages = (
        _bound(
            "data_source/data-source-atlas/query",
            "notion_data_source_query",
            _list([row], next_cursor="query-next"),
            order=1,
            next_cursor="query-next",
        ),
        query_pages[1],
    )
    property_pages = _property_pages(_row(title="Ship Atlas"), first_order=5)
    closing = _bound(
        "data_source/data-source-atlas/page/row-one/metadata",
        "notion_data_source_page_metadata",
        json.dumps(row, sort_keys=True, separators=(",", ":")).encode(),
        order=6,
    )
    data_source = build_notion_data_source_capture_inventory_v1(
        query_pages, authority=AUTHORITY, data_source_id="data-source-atlas"
    )
    row_inventory = build_notion_data_source_row_capture_inventory_v1(
        data_source,
        query_pages,
        block_pages,
        closing,
        authority=AUTHORITY,
        row_page_id="row-one",
    )
    prepared_properties = _prepared_properties(data_source, query_pages, property_pages, closing)

    adapted = adapt_notion_data_source_row_capture_v1(
        row_inventory,
        data_source,
        query_pages,
        block_pages,
        closing,
        authority=AUTHORITY,
        entitlement=_entitlement(),
        property_capture=prepared_properties,
    )

    assert adapted.occurrence.title == "Ship Atlas"
    assert '"plain_text":"Ship Atlas"' in adapted.occurrence.blocks[1].text
    assert "Ship…" not in adapted.occurrence.blocks[1].text


def test_row_adapter_rejects_overlapping_descendant_delivery_offsets() -> None:
    query_pages, block_pages, closing = _capture()
    property_pages = _property_pages(_row(), first_order=3)
    data_source = build_notion_data_source_capture_inventory_v1(
        query_pages, authority=AUTHORITY, data_source_id="data-source-atlas"
    )
    row_inventory = build_notion_data_source_row_capture_inventory_v1(
        data_source,
        query_pages,
        block_pages,
        closing,
        authority=AUTHORITY,
        row_page_id="row-one",
    )
    prepared_properties = _prepared_properties(data_source, query_pages, property_pages, closing)

    with pytest.raises(ValueError, match="delivery offsets overlap"):
        adapt_notion_data_source_row_capture_v1(
            row_inventory,
            data_source,
            query_pages,
            block_pages,
            closing,
            authority=AUTHORITY,
            entitlement=_entitlement(),
            property_capture=prepared_properties,
        )


def test_row_recapture_delivery_volatility_does_not_change_canonical_occurrence() -> None:
    query_pages, block_pages, closing = _capture()
    shifted_query = tuple(
        _bound(
            page.resource_id,
            page.resource_kind,
            page.raw_response,
            order=page.delivery_order + 10,
            request_cursor=page.request_cursor,
            next_cursor=page.next_cursor,
        )
        for page in query_pages
    )
    shifted_blocks = tuple(
        _bound(
            page.resource_id,
            page.resource_kind,
            page.raw_response,
            order=page.delivery_order + 10,
            request_cursor=page.request_cursor,
            next_cursor=page.next_cursor,
        )
        for page in block_pages
    )
    shifted_properties = _property_pages(_row(), first_order=15)
    shifted_closing = _bound(
        closing.resource_id,
        closing.resource_kind,
        closing.raw_response,
        order=16,
    )
    data_source = build_notion_data_source_capture_inventory_v1(
        shifted_query,
        authority=AUTHORITY,
        data_source_id="data-source-atlas",
    )
    row = build_notion_data_source_row_capture_inventory_v1(
        data_source,
        shifted_query,
        shifted_blocks,
        shifted_closing,
        authority=AUTHORITY,
        row_page_id="row-one",
    )
    prepared_properties = _prepared_properties(
        data_source, shifted_query, shifted_properties, shifted_closing
    )
    recaptured = adapt_notion_data_source_row_capture_v1(
        row,
        data_source,
        shifted_query,
        shifted_blocks,
        shifted_closing,
        authority=AUTHORITY,
        entitlement=_entitlement(),
        property_capture=prepared_properties,
    )

    original = _adaptation()
    assert recaptured.capture_inventory_digest != original.capture_inventory_digest
    assert recaptured.occurrence == original.occurrence


def test_row_adapter_rejects_unaccepted_property_families_without_silent_loss() -> None:
    query_pages, block_pages, _closing = _capture()
    row = _row()
    properties = row["properties"]
    assert isinstance(properties, dict)
    properties["Button"] = {"id": "button", "type": "button", "button": {}}
    first = _bound(
        "data_source/data-source-atlas/query",
        "notion_data_source_query",
        _list([row], next_cursor="query-next"),
        order=1,
        next_cursor="query-next",
    )
    query_pages = (first, query_pages[1])
    property_pages = _property_pages(row, first_order=5)
    closing = _bound(
        "data_source/data-source-atlas/page/row-one/metadata",
        "notion_data_source_page_metadata",
        json.dumps(row, sort_keys=True, separators=(",", ":")).encode(),
        order=5 + len(property_pages),
    )
    data_source = build_notion_data_source_capture_inventory_v1(
        query_pages,
        authority=AUTHORITY,
        data_source_id="data-source-atlas",
    )
    inventory = build_notion_data_source_row_capture_inventory_v1(
        data_source,
        query_pages,
        block_pages,
        closing,
        authority=AUTHORITY,
        row_page_id="row-one",
    )
    prepared_properties = _prepared_properties(data_source, query_pages, property_pages, closing)

    with pytest.raises(NotionUnsupportedCoverage, match="property type button"):
        adapt_notion_data_source_row_capture_v1(
            inventory,
            data_source,
            query_pages,
            block_pages,
            closing,
            authority=AUTHORITY,
            entitlement=_entitlement(),
            property_capture=prepared_properties,
        )


@pytest.mark.parametrize(
    "formula",
    [
        {"type": "number", "number": 16},
        {"type": "string", "string": "Ready"},
        {"type": "boolean", "boolean": True},
        {"type": "date", "date": {"start": "2026-09-15", "end": None, "time_zone": None}},
        {"type": "number", "number": None},
    ],
)
def test_formula_scalar_is_provider_returned_without_dependency_grants(formula):
    row = _row()
    row["properties"]["Computed"] = {"id": "calc", "type": "formula", "formula": formula}
    adaptation = _adaptation(row)
    properties = next(
        block
        for block in adaptation.occurrence.blocks
        if block.native_block_id == "notion-properties:row-one"
    )
    assert json.loads(properties.text)["Computed"]["value"] == formula
    assert adaptation.primary_object_claim.reference_value == "row-one"
    assert (
        dict(adaptation.occurrence.attributes)["notion_formula_evaluation"] == "provider_returned"
    )


@pytest.mark.parametrize(
    "formula",
    [
        {"type": "number", "number": 16, "string": "conflict"},
        {"type": "boolean", "boolean": "true"},
        {"type": "date", "date": {"start": "not-a-date", "end": None, "time_zone": None}},
        {"type": "number", "number": float("inf")},
    ],
)
def test_formula_malformed_scalar_remains_hard(formula):
    row = _row()
    row["properties"]["Computed"] = {"id": "calc", "type": "formula", "formula": formula}
    with pytest.raises(ValueError) as error:
        _adaptation(row)
    assert not isinstance(error.value, NotionUnsupportedCoverage)


def test_provider_unsupported_formula_remains_actionable():
    row = _row()
    row["properties"]["Computed"] = {
        "id": "calc",
        "type": "formula",
        "formula": {"type": "unsupported", "unsupported": {}},
    }
    with pytest.raises(NotionUnsupportedCoverage):
        _adaptation(row)


def test_only_explicit_archived_or_trashed_row_metadata_becomes_a_tombstone() -> None:
    tombstone = _row_tombstone()

    assert tombstone.occurrence.is_deleted is True
    assert tombstone.occurrence.document_key == "notion:page:row-one"
    assert tombstone.occurrence.mime_type == "application/vnd.notion.database-row"
    assert tombstone.occurrence.access == AUTHORITY.selected_data_sources[0].access
    with pytest.raises(ValueError, match="not an explicit tombstone"):
        _row_tombstone(archived=False)


def test_row_projection_reuses_document_evidence_object_path(
    connection_factory,
    postgres_database_url: str,
    instant: datetime,
) -> None:
    clock = FrozenClock(instant)
    evidence = EvidenceLedger(connection_factory, clock=clock)
    objects = ObjectRegistry(connection_factory, evidence, clock=clock)
    evidence.register_source(
        SourceDescriptor(
            tenant_id=AUTHORITY.tenant_id,
            source_instance_id=AUTHORITY.source_instance_id,
            descriptor_version=1,
            source_type="notion",
            semantic_role="company knowledge document",
            authority_notes="provider-free selected Notion data source",
            freshness_notes="complete revision-fenced database row",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )
    principal = PrincipalContext(
        tenant_id=AUTHORITY.tenant_id,
        principal_id=PrincipalId("notion-reader"),
        compartments=frozenset({"notion-atlas"}),
        policy_version=1,
    )
    service = NotionDocumentProjectionService(evidence, objects)
    adapted = _adaptation()

    first = service.project(adapted, principal=principal, command_id="notion-row-one-r1")
    replay = service.project(adapted, principal=principal, command_id="notion-row-one-r1")

    assert replay == first
    assert first.data_source_inventory_digest == adapted.data_source_inventory_digest
    assert first.property_inventory_digest == adapted.property_inventory_digest
    inconsistent = first.model_dump(mode="python")
    inconsistent["property_inventory_digest"] = None
    with pytest.raises(ValueError, match="data-source receipt lineage is inconsistent"):
        NotionDocumentProjectionReceiptV1.model_validate(inconsistent, strict=True)
    assert first.document.section_count >= 1
    assert first.binding_ids
    resolved = objects.resolve_source_reference(
        AUTHORITY.tenant_id,
        SourceReferenceInput(
            source_instance_id=AUTHORITY.source_instance_id,
            namespace="notion.page.id",
            value="row-one",
        ),
        principal,
    )
    assert resolved is not None
    binding = objects.get_binding(AUTHORITY.tenant_id, first.binding_ids[0], principal)
    assert binding is not None
    assert binding.resolution_kind is ResolutionKind.RESOLVED
    with psycopg.connect(postgres_database_url) as connection:
        status = connection.execute(
            "SELECT status FROM evidence.document_route_outbox WHERE tenant_id = %s",
            (AUTHORITY.tenant_id,),
        ).fetchone()
    assert status == ("pending",)


def test_explicit_row_tombstone_hides_projected_sections(
    connection_factory,
    instant: datetime,
) -> None:
    clock = FrozenClock(instant)
    evidence = EvidenceLedger(connection_factory, clock=clock)
    objects = ObjectRegistry(connection_factory, evidence, clock=clock)
    evidence.register_source(
        SourceDescriptor(
            tenant_id=AUTHORITY.tenant_id,
            source_instance_id=AUTHORITY.source_instance_id,
            descriptor_version=1,
            source_type="notion",
            semantic_role="company knowledge document",
            authority_notes="provider-free selected Notion data source",
            freshness_notes="complete revision-fenced database row",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )
    principal = PrincipalContext(
        tenant_id=AUTHORITY.tenant_id,
        principal_id=PrincipalId("notion-reader"),
        compartments=frozenset({"notion-atlas"}),
        policy_version=1,
    )
    projected = NotionDocumentProjectionService(evidence, objects).project(
        _adaptation(), principal=principal, command_id="notion-row-one-r1"
    )

    receipt = NotionDocumentLifecycleService(evidence).project_tombstone(
        _row_tombstone(), command_id="notion-row-one-archived-v2"
    )

    assert receipt.document.section_count == 0
    assert (
        evidence.document_manifest(
            AUTHORITY.tenant_id,
            AUTHORITY.source_instance_id,
            "notion:page:row-one",
            principal,
        )
        is None
    )
    assert (
        evidence.visible_evidence_ids(
            AUTHORITY.tenant_id,
            frozenset(item.evidence_id for item in projected.document.inserted_evidence),
            principal,
        )
        == frozenset()
    )
