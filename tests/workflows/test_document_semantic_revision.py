import hashlib
from datetime import UTC, datetime

from fyralis.connectors import normalize_document
from fyralis.evidence import (
    DocumentAlignment,
    DocumentBlock,
    DocumentBlockKind,
    DocumentEntitlement,
    DocumentOccurrence,
    EntitlementCapability,
    PriorDocumentSection,
)
from fyralis.foundation import AccessLabel, SourceInstanceId, TenantId


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _occurrence(revision: int, blocks: tuple[DocumentBlock, ...]) -> DocumentOccurrence:
    tenant = TenantId("document-semantic-revision")
    return DocumentOccurrence(
        tenant_id=tenant,
        source_instance_id=SourceInstanceId("docs"),
        document_key="atlas-plan",
        revision_key=f"r{revision}",
        predecessor_revision_key=(f"r{revision - 1}" if revision > 1 else None),
        revision_order=revision,
        title="Atlas Plan",
        source_locator="docs://atlas-plan",
        mime_type="text/structured",
        source_updated_at=datetime(2026, 8, 13, revision, tzinfo=UTC),
        access=AccessLabel(tenant_id=tenant),
        entitlement=DocumentEntitlement(
            capability=EntitlementCapability.FINE_GRAINED,
            allowed_principal_ids=("reviewer",),
            observed_at=datetime(2026, 8, 13, revision, tzinfo=UTC),
        ),
        raw_content_digest=_digest(f"atlas-r{revision}"),
        blocks=blocks,
    )


def _blocks(*, deadline: str, include_forecast: bool) -> tuple[DocumentBlock, ...]:
    result = [
        DocumentBlock(
            kind=DocumentBlockKind.HEADING,
            text="Decision",
            native_block_id="heading-decision",
            heading_level=1,
        ),
        DocumentBlock(
            kind=DocumentBlockKind.PARAGRAPH,
            text="The board approved Atlas launch on November 17.",
            native_block_id="decision",
        ),
        DocumentBlock(
            kind=DocumentBlockKind.HEADING,
            text="Condition",
            native_block_id="heading-condition",
            heading_level=1,
        ),
        DocumentBlock(
            kind=DocumentBlockKind.PARAGRAPH,
            text=f"Privacy review must finish by {deadline}.",
            native_block_id="condition",
        ),
    ]
    if include_forecast:
        result.extend(
            (
                DocumentBlock(
                    kind=DocumentBlockKind.HEADING,
                    text="Perspective",
                    native_block_id="heading-perspective",
                    heading_level=1,
                ),
                DocumentBlock(
                    kind=DocumentBlockKind.PARAGRAPH,
                    text="Maya Chen expects completion by October 24.",
                    native_block_id="perspective",
                ),
            )
        )
    return tuple(result)


def _prior(revision: object) -> tuple[PriorDocumentSection, ...]:
    return tuple(
        PriorDocumentSection(
            section_key=item.section_key,
            ordinal=item.ordinal,
            heading_path=item.heading_path,
            content_digest=item.content_digest,
            native_block_ids=item.native_block_ids,
        )
        for item in revision.sections  # type: ignore[attr-defined]
    )


def test_one_changed_and_one_removed_section_have_local_revision_effects() -> None:
    first = normalize_document(
        _occurrence(1, _blocks(deadline="October 30", include_forecast=True))
    )
    second = normalize_document(
        _occurrence(2, _blocks(deadline="November 3", include_forecast=False)),
        prior_sections=_prior(first),
    )
    first_by_native = {item.native_block_ids[0]: item for item in first.sections}
    second_by_native = {item.native_block_ids[0]: item for item in second.sections}

    decision_before = first_by_native["decision"]
    decision_after = second_by_native["decision"]
    condition_before = first_by_native["condition"]
    condition_after = second_by_native["condition"]
    perspective = first_by_native["perspective"]

    assert decision_after.section_key == decision_before.section_key
    assert decision_after.content_digest == decision_before.content_digest
    assert decision_after.alignment == DocumentAlignment.NATIVE_EXACT
    assert condition_after.section_key == condition_before.section_key
    assert condition_after.content_digest != condition_before.content_digest
    assert condition_after.alignment == DocumentAlignment.DETERMINISTIC_STRUCTURAL
    assert second.removed_prior_section_keys == (perspective.section_key,)
    assert {condition_after.section_key} == {
        item.section_key
        for item in second.sections
        if item.content_digest != first_by_native[item.native_block_ids[0]].content_digest
    }
