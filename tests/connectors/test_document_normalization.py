import hashlib
from datetime import UTC, datetime

import pytest

from fyralis.connectors import (
    DocumentNormalizationError,
    DocumentNormalizationPolicy,
    normalize_document,
)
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


def _occurrence(
    blocks: tuple[DocumentBlock, ...],
    *,
    revision: str = "r1",
    deleted: bool = False,
) -> DocumentOccurrence:
    tenant = TenantId("tenant-a")
    return DocumentOccurrence(
        tenant_id=tenant,
        source_instance_id=SourceInstanceId("docs"),
        document_key="operating-plan",
        revision_key=revision,
        revision_order=int(revision[1:]),
        title="Operating Plan",
        source_locator="https://docs.example/operating-plan",
        mime_type="application/vnd.example.document",
        source_updated_at=datetime(2026, 8, 12, tzinfo=UTC),
        access=AccessLabel(tenant_id=tenant),
        entitlement=DocumentEntitlement(
            capability=EntitlementCapability.FINE_GRAINED,
            allowed_principal_ids=("reader",),
            observed_at=datetime(2026, 8, 12, tzinfo=UTC),
        ),
        is_deleted=deleted,
        raw_content_digest=_digest(revision),
        blocks=blocks,
    )


def _blocks() -> tuple[DocumentBlock, ...]:
    return (
        DocumentBlock(
            kind=DocumentBlockKind.HEADING,
            text="Functions",
            native_block_id="heading-functions",
            heading_level=1,
        ),
        DocumentBlock(
            kind=DocumentBlockKind.HEADING,
            text="Support",
            native_block_id="heading-support",
            heading_level=2,
        ),
        DocumentBlock(
            kind=DocumentBlockKind.PARAGRAPH,
            text="Support plans to hire twelve people.",
            native_block_id="support-hiring",
        ),
        DocumentBlock(
            kind=DocumentBlockKind.HEADING,
            text="Sales",
            native_block_id="heading-sales",
            heading_level=2,
        ),
        DocumentBlock(
            kind=DocumentBlockKind.PARAGRAPH,
            text="Sales plans to hire eight people.",
            native_block_id="sales-hiring",
        ),
    )


def _prior(result: object) -> tuple[PriorDocumentSection, ...]:
    sections = result.sections  # type: ignore[attr-defined]
    return tuple(
        PriorDocumentSection(
            section_key=section.section_key,
            ordinal=section.ordinal,
            heading_path=section.heading_path,
            content_digest=section.content_digest,
            native_block_ids=section.native_block_ids,
        )
        for section in sections
    )


def test_normalization_is_deterministic_and_preserves_heading_context() -> None:
    occurrence = _occurrence(_blocks())
    first = normalize_document(occurrence)
    second = normalize_document(occurrence)

    assert first == second
    assert len(first.sections) == 2
    assert first.sections[0].content.startswith("# Functions\n## Support")
    assert first.sections[0].native_block_ids == ("support-hiring",)
    assert first.normalized_content_digest == second.normalized_content_digest


def test_default_policy_digest_remains_backward_compatible() -> None:
    assert DocumentNormalizationPolicy().digest == (
        "8d5b5acff7a2977bb43f0078eb343611274bddeda5a889cbdbf0e880ba285e57"
    )


def test_opt_in_native_boundaries_localize_one_block_revision() -> None:
    policy = DocumentNormalizationPolicy(
        policy_id="notion-native-stable-v1",
        stable_native_boundaries=True,
        max_native_blocks_per_section=32,
    )
    blocks = tuple(
        DocumentBlock(
            kind=DocumentBlockKind.PARAGRAPH,
            text=f"Stable source block {index:03d} with bounded content.",
            native_block_id=f"native-{index:03d}",
        )
        for index in range(300)
    )
    first = normalize_document(_occurrence(blocks), policy=policy)
    changed = list(blocks)
    changed[150] = changed[150].model_copy(
        update={"text": "Stable source block 150 with corrected bounded content."}
    )
    second = normalize_document(
        _occurrence(tuple(changed), revision="r2"),
        prior_sections=_prior(first),
        policy=policy,
    )

    assert len(first.sections) == len(second.sections)
    assert (
        sum(
            section.alignment is DocumentAlignment.DETERMINISTIC_STRUCTURAL
            for section in second.sections
        )
        == 1
    )
    assert (
        sum(section.alignment is DocumentAlignment.NATIVE_EXACT for section in second.sections)
        == len(second.sections) - 1
    )
    assert all(len(section.native_block_ids) <= 32 for section in second.sections)

    inserted = (
        *blocks[:150],
        DocumentBlock(
            kind=DocumentBlockKind.PARAGRAPH,
            text="One newly inserted native block.",
            native_block_id="native-inserted",
        ),
        *blocks[150:],
    )
    after_insert = normalize_document(
        _occurrence(inserted, revision="r2"),
        prior_sections=_prior(first),
        policy=policy,
    )
    assert (
        sum(
            section.alignment is DocumentAlignment.NATIVE_EXACT for section in after_insert.sections
        )
        >= len(after_insert.sections) - 7
    )
    assert len(after_insert.removed_prior_section_keys) <= 3


def test_reordering_under_same_heading_reuses_native_section_identity() -> None:
    first = normalize_document(_occurrence(_blocks()))
    reordered = (_blocks()[0], *_blocks()[3:], *_blocks()[1:3])
    second = normalize_document(
        _occurrence(tuple(reordered), revision="r2"),
        prior_sections=_prior(first),
    )

    by_native = {section.native_block_ids[0]: section for section in second.sections}
    prior_by_native = {section.native_block_ids[0]: section for section in first.sections}
    assert by_native["support-hiring"].section_key == prior_by_native["support-hiring"].section_key
    assert by_native["support-hiring"].alignment == DocumentAlignment.NATIVE_EXACT
    assert by_native["support-hiring"].ordinal != prior_by_native["support-hiring"].ordinal


def test_reparenting_identical_body_is_a_semantic_content_revision() -> None:
    first = normalize_document(_occurrence(_blocks()))
    changed = list(_blocks())
    changed[1] = changed[1].model_copy(update={"text": "Customer Success"})
    second = normalize_document(
        _occurrence(tuple(changed), revision="r2"),
        prior_sections=_prior(first),
    )

    support = next(
        section for section in second.sections if section.native_block_ids == ("support-hiring",)
    )
    old = first.sections[0]
    assert support.section_key == old.section_key
    assert support.content_digest != old.content_digest
    assert support.alignment == DocumentAlignment.DETERMINISTIC_STRUCTURAL


def test_long_paragraph_splits_without_overlap_or_overflow() -> None:
    policy = DocumentNormalizationPolicy(target_characters=300, hard_max_characters=400)
    long_text = " ".join(f"sentence-{index}." for index in range(200))
    result = normalize_document(
        _occurrence(
            (
                DocumentBlock(
                    kind=DocumentBlockKind.PARAGRAPH,
                    text=long_text,
                    native_block_id="long",
                ),
            )
        ),
        policy=policy,
    )

    assert len(result.sections) > 1
    assert all(len(section.content) <= 400 for section in result.sections)
    reconstructed = " ".join(section.content for section in result.sections)
    assert reconstructed.replace("\n\n", " ") == long_text


def test_duplicate_prior_content_without_native_ids_fails_safe_to_new_identity() -> None:
    content = "Repeated policy language."
    seed = normalize_document(
        _occurrence((DocumentBlock(kind=DocumentBlockKind.PARAGRAPH, text=content),))
    )
    digest = seed.sections[0].content_digest
    prior = (
        PriorDocumentSection(
            section_key="old-a",
            ordinal=1,
            heading_path=(),
            content_digest=digest,
        ),
        PriorDocumentSection(
            section_key="old-b",
            ordinal=2,
            heading_path=(),
            content_digest=digest,
        ),
    )
    result = normalize_document(
        _occurrence((DocumentBlock(kind=DocumentBlockKind.PARAGRAPH, text=content),)),
        prior_sections=prior,
    )

    assert result.sections[0].alignment == DocumentAlignment.AMBIGUOUS_NEW
    assert result.sections[0].section_key not in {"old-a", "old-b"}


def test_deleted_revision_has_no_sections_and_removes_every_prior_section() -> None:
    first = normalize_document(_occurrence(_blocks()))
    deleted = normalize_document(
        _occurrence((), revision="r2", deleted=True),
        prior_sections=_prior(first),
    )

    assert deleted.sections == ()
    assert deleted.removed_prior_section_keys == tuple(
        section.section_key for section in first.sections
    )


def test_incomplete_occurrence_is_not_canonicalizable() -> None:
    occurrence = _occurrence(_blocks()).model_copy(update={"is_complete": False})
    with pytest.raises(DocumentNormalizationError, match="incomplete"):
        normalize_document(occurrence)


def test_half_million_word_document_is_bounded_without_truncation() -> None:
    word_count = 500_000
    result = normalize_document(
        _occurrence(
            (
                DocumentBlock(
                    kind=DocumentBlockKind.PARAGRAPH,
                    text="policy " * word_count,
                    native_block_id="large-body",
                ),
            )
        )
    )

    assert len(result.sections) < 10_000
    assert all(len(section.content) <= 8_000 for section in result.sections)
    assert sum(len(section.content.split()) for section in result.sections) == word_count
