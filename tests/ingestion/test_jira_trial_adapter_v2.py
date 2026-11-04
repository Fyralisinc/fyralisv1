from pathlib import Path

import pytest

from fyralis.evidence import EvidenceKind, RevisionCapability, SourceDescriptor
from fyralis.foundation import AccessLabel
from fyralis.ingestion import (
    APPEND_COMMAND_DOMAIN_V1,
    AccessAssertionV1,
    AdaptedEvidenceCommandV1,
    AuthorityAssertionV1,
    EvidenceSnapshotEnvelopeV1,
    EvidenceSnapshotPayloadV1,
    JiraCommentObservationPayloadV2,
    JiraIssueObservationPayloadV2,
    NormalizedEnvelopeV1,
    NormalizedObservationV2,
    NormalizedRecordKindV1,
    ProducerVersionsV1,
    RawLineageV1,
    SourceGroundedPrimaryObjectClaimV1,
    TrustedJiraAuthorityV1,
    TrustedJiraProjectAccessV1,
    TrustedSourceAuthorityV1,
    adapt_jira_snapshot_v1,
    adapt_trial_jira_evidence_v2,
    derive_evidence_append_command_v1,
    deserialize_normalized_observation_v2,
    trial_source_descriptor_v2,
)

FIXTURES = Path(__file__).parent / "fixtures" / "jira" / "trial_observation_v2"


def _observation(name: str) -> NormalizedObservationV2:
    return deserialize_normalized_observation_v2((FIXTURES / name).read_bytes().rstrip(b"\n"))


def test_jira_issue_adapter_preserves_stable_identity_and_exact_grounding_mentions() -> None:
    value = _observation("jira_issue.json")
    assert isinstance(value.payload, JiraIssueObservationPayloadV2)
    candidate = adapt_trial_jira_evidence_v2(
        value, AccessLabel(tenant_id=value.authority_assertion.tenant_id)
    )

    assert candidate.kind == EvidenceKind.TICKET
    assert candidate.source_item_key == "jira:issue:20001"
    assert candidate.revision_key == value.provider_revision_id
    assert "Safety Platform" in candidate.content
    assert "SAFE-1 Café deployment" in candidate.content
    assert value.payload.reporter.display_name in candidate.content
    assert value.payload.assignee.display_name in candidate.content
    assert "jira:user:account-reporter" in candidate.content
    assert "jira:user:account-assignee" in candidate.content
    assert dict(candidate.attributes)["source_primary_reference_value"] == "10001"


def test_jira_comment_adapter_is_separate_message_evidence() -> None:
    value = _observation("jira_comment.json")
    assert isinstance(value.payload, JiraCommentObservationPayloadV2)
    candidate = adapt_trial_jira_evidence_v2(
        value, AccessLabel(tenant_id=value.authority_assertion.tenant_id)
    )

    assert candidate.kind == EvidenceKind.MESSAGE
    assert candidate.source_item_key == "jira:comment:30001"
    assert value.payload.author is not None
    assert value.payload.author.display_name in candidate.content
    assert "jira:user:account-commenter" in candidate.content
    assert value.payload.body in candidate.content


def test_jira_comment_adapter_does_not_invent_an_actor_for_anonymous_comment() -> None:
    value = _observation("jira_comment.json")
    assert isinstance(value.payload, JiraCommentObservationPayloadV2)
    anonymous = NormalizedObservationV2.model_validate(
        {
            **value.model_dump(mode="python"),
            "payload": value.payload.model_copy(update={"author": None}),
            "author_locator": None,
        },
        strict=True,
    )

    candidate = adapt_trial_jira_evidence_v2(
        anonymous, AccessLabel(tenant_id=anonymous.authority_assertion.tenant_id)
    )

    assert candidate.author_locator is None
    assert "Jira commenter:" not in candidate.content
    assert value.payload.body in candidate.content


def test_jira_trial_adapter_rejects_access_and_reserved_attribute_collisions() -> None:
    value = _observation("jira_issue.json")
    with pytest.raises(ValueError, match="tenants"):
        adapt_trial_jira_evidence_v2(value, AccessLabel(tenant_id="another-tenant"))
    forged = value.model_copy(update={"attributes": (("source_primary_reference_value", "x"),)})
    with pytest.raises(ValueError, match="reserved"):
        adapt_trial_jira_evidence_v2(
            forged, AccessLabel(tenant_id=value.authority_assertion.tenant_id)
        )


def test_jira_trial_descriptor_uses_full_snapshot_revision_semantics() -> None:
    descriptor = trial_source_descriptor_v2(_observation("jira_issue.json"))
    assert descriptor.source_type == "jira"
    assert descriptor.revision_capability == RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER


def test_trial_and_production_jira_adapters_match_when_contracts_overlap() -> None:
    value = _observation("jira_issue.json")
    access = AccessLabel(tenant_id=value.authority_assertion.tenant_id)
    trial_candidate = adapt_trial_jira_evidence_v2(value, access)
    installation = TrustedSourceAuthorityV1(
        active=True,
        tenant_id=value.authority_assertion.tenant_id,
        source_instance_id=value.authority_assertion.source_instance_id,
        connector_installation_id=value.authority_assertion.connector_installation_id,
        installation_generation=value.authority_assertion.installation_generation,
        source_type="jira",
    )
    authority = TrustedJiraAuthorityV1(
        installation=installation,
        allowed_project_ids=frozenset({value.container_claim.reference_value}),
        accepted_project_access=(
            TrustedJiraProjectAccessV1(
                project_id=value.container_claim.reference_value,
                access=access,
            ),
        ),
        native_signal_type="jira.issue.snapshot",
    )
    command = derive_evidence_append_command_v1(installation, trial_candidate)
    root = EvidenceSnapshotEnvelopeV1(
        schema_version=1,
        record_kind=NormalizedRecordKindV1.EVIDENCE_SNAPSHOT,
        authority_assertion=AuthorityAssertionV1(
            tenant_id=installation.tenant_id,
            source_instance_id=installation.source_instance_id,
            connector_installation_id=installation.connector_installation_id,
            installation_generation=installation.installation_generation,
            source_type="jira",
        ),
        raw_lineage=RawLineageV1(
            raw_object_key="sanitized/jira-issue.json",
            raw_content_digest_algorithm="sha256",
            raw_content_digest="a" * 64,
            raw_topic="sanitized.jira",
            partition=0,
            offset=0,
            ingress_kind="trial_file",
            delivery_id=None,
        ),
        producer_versions=ProducerVersionsV1(
            connector_version="trial-jira-v2",
            parser_version="trial-jira-v2",
            normalizer_version=value.normalizer_version,
        ),
        command_domain=APPEND_COMMAND_DOMAIN_V1,
        command_id_assertion=str(command.command_id),
        normalized_at=value.source_updated_at,
        payload=EvidenceSnapshotPayloadV1(
            operation="upsert_snapshot",
            source_item_key=trial_candidate.source_item_key,
            revision_key=trial_candidate.revision_key,
            predecessor_revision_key=trial_candidate.predecessor_revision_key,
            revision_order=trial_candidate.revision_order,
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
            kind=trial_candidate.kind,
            content=trial_candidate.content,
            source_created_at=trial_candidate.source_created_at,
            source_updated_at=trial_candidate.source_updated_at,
            author_locator=trial_candidate.author_locator,
            source_locator=trial_candidate.source_locator,
            access_assertion=AccessAssertionV1(
                tenant_id=access.tenant_id,
                required_compartments=access.required_compartments,
            ),
            attributes=value.attributes,
            primary_object_claim=SourceGroundedPrimaryObjectClaimV1(
                claim_kind="source_grounded_primary_object",
                relationship="issue_belongs_to_project",
                object_kind="project",
                reference_namespace="jira.project.id",
                reference_value=value.container_claim.reference_value,
            ),
        ),
    )
    result = adapt_jira_snapshot_v1(
        NormalizedEnvelopeV1(root=root),
        authority=authority,
        active_descriptor=SourceDescriptor.model_validate(
            trial_source_descriptor_v2(value).model_dump(mode="python"), strict=True
        ),
    )

    assert isinstance(result, AdaptedEvidenceCommandV1)
    assert result.candidate == trial_candidate
