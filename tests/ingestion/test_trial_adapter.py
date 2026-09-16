import hashlib
from datetime import UTC, datetime

from fyralis.evidence import DocumentBlockKind, EntitlementCapability, EvidenceKind
from fyralis.foundation import AccessLabel
from fyralis.ingestion import (
    NormalizedObservationV1,
    NotionBlockObservationV1,
    NotionDocumentObservationPayloadV1,
    RawObjectLineageV1,
    SourceContainerClaimV1,
    TrialSourceAuthorityAssertionV1,
    adapt_trial_notion_document_v1,
    adapt_trial_slack_evidence_v1,
    trial_source_descriptor_v1,
)
from tests.ingestion.test_trial_observation import observation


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


def test_slack_trial_adapter_is_stable_and_keeps_wire_lineage_out_of_evidence_content() -> None:
    value = observation()
    candidate = adapt_trial_slack_evidence_v1(
        value, AccessLabel(tenant_id=value.authority_assertion.tenant_id)
    )

    assert candidate.kind == EvidenceKind.MESSAGE
    assert candidate.source_item_key == value.immutable_event_id
    assert candidate.revision_key == value.provider_revision_id
    assert candidate.content == (
        "Slack channel: launches\nSlack actor: slack:user:U1\n\nLaunch café ✓"
    )
    assert value.raw_objects[0].content_digest not in candidate.content
    assert ("trial_container_namespace", "slack.channel.id") in candidate.attributes


def test_notion_trial_adapter_preserves_structure_and_commits_all_raw_lineage() -> None:
    value = notion_observation()
    occurrence = adapt_trial_notion_document_v1(
        value, AccessLabel(tenant_id=value.authority_assertion.tenant_id)
    )

    assert occurrence.document_key == value.immutable_event_id
    assert occurrence.revision_order == 1
    assert occurrence.entitlement.capability == EntitlementCapability.COARSE_ORGANIZATION
    assert occurrence.blocks[0].kind == DocumentBlockKind.HEADING
    assert occurrence.blocks[0].text == "Launch plan\nNotion last editor: notion:user:U1"
    assert occurrence.blocks[1].heading_level == 2
    expected_raw_digest = hashlib.sha256(
        b'[["bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",321]]'
    ).hexdigest()
    assert occurrence.raw_content_digest == expected_raw_digest


def test_trial_source_descriptors_use_existing_revision_semantics() -> None:
    slack = trial_source_descriptor_v1(observation())
    notion = trial_source_descriptor_v1(notion_observation())

    assert slack.revision_capability.value == "immutable_event"
    assert notion.revision_capability.value == "full_snapshot_total_order"
