from enum import StrEnum
from typing import Literal, Protocol

from fyralis.evidence import SourceDescriptor
from fyralis.foundation import Contract
from fyralis.ingestion.types import (
    AdaptedEvidenceCommandV1,
    NormalizedEnvelopeV1,
    TrustedJiraAuthorityV1,
)


class AdapterRejectionReasonV1(StrEnum):
    UNSUPPORTED_RECORD_KIND = "unsupported_record_kind"
    INACTIVE_INSTALLATION = "inactive_installation"
    AUTHORITY_ASSERTION_MISMATCH = "authority_assertion_mismatch"
    STALE_INSTALLATION_GENERATION = "stale_installation_generation"
    SOURCE_DESCRIPTOR_MISMATCH = "source_descriptor_mismatch"
    UNSUPPORTED_EVIDENCE_KIND = "unsupported_evidence_kind"
    PRIMARY_PROJECT_NOT_ALLOWLISTED = "primary_project_not_allowlisted"
    PRIMARY_PROJECT_ACCESS_NOT_ACCEPTED = "primary_project_access_not_accepted"
    PRIMARY_REPOSITORY_NOT_ALLOWLISTED = "primary_repository_not_allowlisted"
    PRIMARY_REPOSITORY_ACCESS_NOT_ACCEPTED = "primary_repository_access_not_accepted"
    PRIMARY_CHANNEL_NOT_ALLOWLISTED = "primary_channel_not_allowlisted"
    PRIMARY_CHANNEL_ACCESS_NOT_ACCEPTED = "primary_channel_access_not_accepted"
    PRIMARY_NOTION_RESOURCE_NOT_ALLOWLISTED = "primary_notion_resource_not_allowlisted"
    PRIMARY_NOTION_RESOURCE_ACCESS_NOT_ACCEPTED = (
        "primary_notion_resource_access_not_accepted"
    )
    PRIMARY_OBJECT_CLAIM_MISMATCH = "primary_object_claim_mismatch"
    ACCESS_ASSERTION_MISMATCH = "access_assertion_mismatch"
    RESERVED_ATTRIBUTE_NAMESPACE_COLLISION = "reserved_attribute_namespace_collision"
    NATIVE_SIGNAL_SEMANTICS_MISMATCH = "native_signal_semantics_mismatch"
    COMMAND_DOMAIN_MISMATCH = "command_domain_mismatch"
    COMMAND_ASSERTION_MISMATCH = "command_assertion_mismatch"


class RejectedNormalizedEnvelopeV1(Contract):
    outcome: Literal["rejected"] = "rejected"
    reason: AdapterRejectionReasonV1


JiraAdapterResultV1 = AdaptedEvidenceCommandV1 | RejectedNormalizedEnvelopeV1
GitHubAdapterResultV1 = AdaptedEvidenceCommandV1 | RejectedNormalizedEnvelopeV1
SlackAdapterResultV1 = AdaptedEvidenceCommandV1 | RejectedNormalizedEnvelopeV1
GrafanaAdapterResultV1 = AdaptedEvidenceCommandV1 | RejectedNormalizedEnvelopeV1
NotionAdapterResultV1 = AdaptedEvidenceCommandV1 | RejectedNormalizedEnvelopeV1


class JiraSnapshotAdapterV1(Protocol):
    def __call__(
        self,
        envelope: NormalizedEnvelopeV1,
        *,
        authority: TrustedJiraAuthorityV1,
        active_descriptor: SourceDescriptor,
    ) -> JiraAdapterResultV1: ...
