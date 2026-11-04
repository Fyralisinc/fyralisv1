"""Shared scenario builders; contains no test cases."""

from datetime import UTC, datetime

from fyralis.ingestion import (
    NormalizedObservationV1,
    NotionBlockObservationV1,
    NotionDocumentObservationPayloadV1,
    RawObjectLineageV1,
    SourceContainerClaimV1,
    TrialSourceAuthorityAssertionV1,
)


def notion_observation() -> NormalizedObservationV1:
    updated = datetime(2026, 9, 1, tzinfo=UTC)
    revision = updated.isoformat(timespec="microseconds")
    return NormalizedObservationV1(
        source_type="notion",
        authority_assertion=TrialSourceAuthorityAssertionV1(
            tenant_id="tenant-café",
            source_instance_id="notion:synthetic",
            connector_installation_id="notion-installation-synthetic",
            installation_generation=2,
        ),
        provider_item_id="page-root",
        provider_revision_id=revision,
        immutable_event_id=f"notion:page-root:{revision}",
        payload=NotionDocumentObservationPayloadV1(
            page_id="page-root",
            title="Launch plan",
            blocks=(
                NotionBlockObservationV1(
                    block_id="heading",
                    parent_block_id=None,
                    kind="heading",
                    text="Timeline",
                    heading_level=1,
                ),
                NotionBlockObservationV1(
                    block_id="paragraph",
                    parent_block_id=None,
                    kind="paragraph",
                    text="Launch in October.",
                ),
            ),
            truncated=False,
        ),
        source_created_at=datetime(2024, 1, 1, tzinfo=UTC),
        source_updated_at=updated,
        author_locator="notion:user:U1",
        source_locator="https://notion.invalid/page-root",
        container_claim=SourceContainerClaimV1(
            reference_namespace="notion.page.id",
            reference_value="page-root",
            display_name="Launch plan",
            object_kind="document",
        ),
        attributes=(("notion_page_id", "page-root"),),
        raw_objects=(
            RawObjectLineageV1(
                object_key="raw/" + "b" * 64 + ".json",
                content_digest="b" * 64,
                content_length=321,
            ),
        ),
        normalizer_version="trial-notion-normalizer-v1",
    )
