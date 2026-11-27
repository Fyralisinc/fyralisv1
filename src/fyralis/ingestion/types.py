import hashlib
import json
import unicodedata
from enum import StrEnum
from typing import Annotated, Final, Literal

from pydantic import (
    AwareDatetime,
    ConfigDict,
    Field,
    RootModel,
    ValidationInfo,
    field_validator,
    model_validator,
)

from fyralis.evidence import EvidenceCandidate, EvidenceKind, RevisionCapability
from fyralis.foundation import AccessLabel, Contract, SourceInstanceId, TenantId

NonBlank = Annotated[str, Field(min_length=1, pattern=r"\S")]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
PositiveInteger = Annotated[int, Field(ge=1)]
NonNegativeInteger = Annotated[int, Field(ge=0)]
EvidenceKindV1 = Literal[
    EvidenceKind.MESSAGE,
    EvidenceKind.DOCUMENT,
    EvidenceKind.TICKET,
    EvidenceKind.EVENT,
]
RevisionCapabilityV1 = Literal[
    RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    RevisionCapability.PATCH_PREDECESSOR_CHAIN,
    RevisionCapability.IMMUTABLE_EVENT,
]
JiraNativeSignalTypeV1 = Literal[
    "issue_tracker.issue.fields.description",
    "jira.issue.snapshot",
    "jira.comment.body",
]
TICKET_EVIDENCE_KIND_V1: Final = EvidenceKind.TICKET
MESSAGE_EVIDENCE_KIND_V1: Final = EvidenceKind.MESSAGE
DOCUMENT_EVIDENCE_KIND_V1: Final = EvidenceKind.DOCUMENT
EVENT_EVIDENCE_KIND_V1: Final = EvidenceKind.EVENT
FULL_SNAPSHOT_TOTAL_ORDER_V1: Final = RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER
DOCUMENT_PROJECTION_COMMAND_DOMAIN_V1: Final = "fyralis.document.project.v1"


class NormalizedRecordKindV1(StrEnum):
    EVIDENCE_SNAPSHOT = "evidence_snapshot"
    DOCUMENT_PROJECTION = "document_projection"
    ACCESS_TRANSITION = "access_transition"
    ITEM_LIFECYCLE_TRANSITION = "item_lifecycle_transition"
    PROJECT_LIFECYCLE_TRANSITION = "project_lifecycle_transition"


class AuthorityAssertionV1(Contract):
    """Producer assertions retained for audit; never trusted consumer authority."""

    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    source_type: NonBlank

    @field_validator("tenant_id", "source_instance_id")
    @classmethod
    def asserted_identity_is_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("asserted identity cannot be blank")
        return value


class RawLineageV1(Contract):
    raw_object_key: NonBlank
    raw_content_digest_algorithm: Literal["sha256"]
    raw_content_digest: Sha256Hex
    raw_topic: NonBlank
    partition: NonNegativeInteger
    offset: NonNegativeInteger
    ingress_kind: NonBlank
    delivery_id: NonBlank | None


class ProducerVersionsV1(Contract):
    connector_version: NonBlank
    parser_version: NonBlank
    normalizer_version: NonBlank


class AccessStateV1(StrEnum):
    TENANT_VISIBLE = "tenant_visible"
    RESTRICTED = "restricted"
    PRIVATE = "private"
    REVOKED = "revoked"
    UNKNOWN = "unknown"


class AccessAssertionV1(Contract):
    """Concrete producer arrival-access assertion, pending trusted verification."""

    tenant_id: TenantId
    required_compartments: frozenset[NonBlank]

    @field_validator("tenant_id")
    @classmethod
    def asserted_tenant_is_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("asserted tenant cannot be blank")
        return value

    @field_validator("required_compartments", mode="before")
    @classmethod
    def reject_normalized_compartment_collisions(
        cls, value: object, info: ValidationInfo
    ) -> object:
        if isinstance(value, (list, tuple, set, frozenset)) and all(
            isinstance(item, str) for item in value
        ):
            normalized = [unicodedata.normalize("NFC", item) for item in value]
            if len(normalized) != len(set(normalized)):
                raise ValueError("compartments collide after NFC normalization")
            if info.mode == "json" and isinstance(value, list):
                return frozenset(normalized)
        return value

    @field_validator("required_compartments")
    @classmethod
    def normalize_compartments(cls, compartments: frozenset[str]) -> frozenset[str]:
        normalized = [unicodedata.normalize("NFC", item) for item in compartments]
        if len(normalized) != len(set(normalized)):
            raise ValueError("compartments collide after NFC normalization")
        return frozenset(normalized)


class SourceGroundedPrimaryObjectClaimV1(Contract):
    """Source-native primary relationship, distinct from a literal text mention."""

    claim_kind: Literal["source_grounded_primary_object"]
    relationship: Literal[
        "issue_belongs_to_project",
        "repository_is_primary_subject",
        "issue_belongs_to_repository",
        "comment_belongs_to_repository",
        "pr_targets_repository",
        "review_belongs_to_repository",
        "review_comment_belongs_to_repository",
        "message_belongs_to_channel",
        "file_shared_in_channel",
        "document_is_notion_page",
        "document_is_google_drive_file",
        "meeting_is_fireflies_transcript",
        "document_is_gmail_message_occurrence",
        "document_is_gmail_attachment_occurrence",
        "document_is_google_calendar_event_copy",
        "message_belongs_to_telegram_dialog",
        "document_is_telegram_media_occurrence",
        "message_belongs_to_discord_channel",
        "message_belongs_to_signal_conversation",
        "alert_is_grafana_occurrence",
        "annotation_is_grafana_occurrence",
        "document_is_hibob_employee_profile",
        "document_is_ashby_job_record",
        "resource_is_aws_tagged_resource",
        "document_is_figma_file",
        "board_is_miro_board",
        "item_belongs_to_miro_board",
        "record_belongs_to_synthetic_erp_resource",
        "record_belongs_to_sap_b1_resource",
    ]
    object_kind: Literal["project", "repository", "document", "meeting", "other"]
    reference_namespace: Literal[
        "jira.project.id",
        "github.repository.id",
        "slack.channel.id",
        "notion.page.id",
        "google_drive.file.id",
        "fireflies.transcript.id",
        "gmail.mailbox_message.identity.v1",
        "gmail.mailbox_attachment.identity.v1",
        "google_calendar.event_copy.identity.v1",
        "telegram.dialog.identity.v1",
        "telegram.dialog.identity.v2",
        "telegram.media.identity.v1",
        "discord.channel.identity.v1",
        "signal.conversation.identity.v1",
        "grafana.alert.occurrence.identity.v1",
        "grafana.annotation.identity.v1",
        "hibob.employee.id",
        "ashby.job.id",
        "aws.resource.arn",
        "figma.file.key",
        "miro.board.id",
        "erp_synthetic.resource.identity.v1",
        "sap_b1.resource.identity.v1",
    ]
    reference_value: NonBlank

    @model_validator(mode="after")
    def source_contract_is_correlated(self) -> "SourceGroundedPrimaryObjectClaimV1":
        if self.reference_namespace == "sap_b1.resource.identity.v1":
            if (
                self.object_kind != "other"
                or self.relationship != "record_belongs_to_sap_b1_resource"
            ):
                raise ValueError("SAP primary Object claim fields do not match")
            return self
        if self.reference_namespace == "erp_synthetic.resource.identity.v1":
            if (
                self.object_kind != "other"
                or self.relationship != "record_belongs_to_synthetic_erp_resource"
            ):
                raise ValueError("synthetic ERP primary Object claim fields do not match")
            return self
        if self.reference_namespace == "jira.project.id":
            if self.object_kind != "project" or self.relationship != "issue_belongs_to_project":
                raise ValueError("Jira primary Object claim fields do not match")
            return self
        if self.reference_namespace == "slack.channel.id":
            if self.object_kind != "other" or self.relationship not in {
                "message_belongs_to_channel",
                "file_shared_in_channel",
            }:
                raise ValueError("Slack primary Object claim fields do not match")
            return self
        if self.reference_namespace == "notion.page.id":
            if self.object_kind != "document" or self.relationship != "document_is_notion_page":
                raise ValueError("Notion primary Object claim fields do not match")
            return self
        if self.reference_namespace == "google_drive.file.id":
            if (
                self.object_kind != "document"
                or self.relationship != "document_is_google_drive_file"
            ):
                raise ValueError("Google Drive primary Object claim fields do not match")
            return self
        if self.reference_namespace == "fireflies.transcript.id":
            if (
                self.object_kind != "meeting"
                or self.relationship != "meeting_is_fireflies_transcript"
            ):
                raise ValueError("Fireflies primary Object claim fields do not match")
            return self
        if self.reference_namespace == "gmail.mailbox_message.identity.v1":
            if (
                self.object_kind != "document"
                or self.relationship != "document_is_gmail_message_occurrence"
            ):
                raise ValueError("Gmail primary Object claim fields do not match")
            return self
        if self.reference_namespace == "gmail.mailbox_attachment.identity.v1":
            if (
                self.object_kind != "document"
                or self.relationship != "document_is_gmail_attachment_occurrence"
            ):
                raise ValueError("Gmail attachment primary Object claim fields do not match")
            return self
        if self.reference_namespace == "google_calendar.event_copy.identity.v1":
            if (
                self.object_kind != "other"
                or self.relationship != "document_is_google_calendar_event_copy"
            ):
                raise ValueError("Google Calendar primary Object claim fields do not match")
            return self
        if self.reference_namespace in {
            "telegram.dialog.identity.v1",
            "telegram.dialog.identity.v2",
        }:
            if (
                self.object_kind != "other"
                or self.relationship != "message_belongs_to_telegram_dialog"
            ):
                raise ValueError("Telegram primary Object claim fields do not match")
            return self
        if self.reference_namespace == "telegram.media.identity.v1":
            if (
                self.object_kind != "document"
                or self.relationship != "document_is_telegram_media_occurrence"
            ):
                raise ValueError("Telegram media primary Object claim fields do not match")
            return self
        if self.reference_namespace == "discord.channel.identity.v1":
            if (
                self.object_kind != "other"
                or self.relationship != "message_belongs_to_discord_channel"
            ):
                raise ValueError("Discord primary Object claim fields do not match")
            return self
        if self.reference_namespace == "signal.conversation.identity.v1":
            if (
                self.object_kind != "other"
                or self.relationship != "message_belongs_to_signal_conversation"
            ):
                raise ValueError("Signal primary Object claim fields do not match")
            return self
        if self.reference_namespace == "grafana.alert.occurrence.identity.v1":
            if self.object_kind != "other" or self.relationship != "alert_is_grafana_occurrence":
                raise ValueError("Grafana alert primary Object claim fields do not match")
            return self
        if self.reference_namespace == "grafana.annotation.identity.v1":
            if (
                self.object_kind != "other"
                or self.relationship != "annotation_is_grafana_occurrence"
            ):
                raise ValueError("Grafana annotation primary Object claim fields do not match")
            return self
        if self.reference_namespace == "hibob.employee.id":
            if (
                self.object_kind != "document"
                or self.relationship != "document_is_hibob_employee_profile"
            ):
                raise ValueError("HiBob employee primary Object claim fields do not match")
            return self
        if self.reference_namespace == "ashby.job.id":
            if (
                self.object_kind != "document"
                or self.relationship != "document_is_ashby_job_record"
            ):
                raise ValueError("Ashby job primary Object claim fields do not match")
            return self
        if self.reference_namespace == "aws.resource.arn":
            if (
                self.object_kind != "other"
                or self.relationship != "resource_is_aws_tagged_resource"
            ):
                raise ValueError("AWS resource primary Object claim fields do not match")
            return self
        if self.reference_namespace == "figma.file.key":
            if self.object_kind != "document" or self.relationship != "document_is_figma_file":
                raise ValueError("Figma file primary Object claim fields do not match")
            return self
        if self.reference_namespace == "miro.board.id":
            if self.object_kind != "other" or self.relationship not in {
                "board_is_miro_board",
                "item_belongs_to_miro_board",
            }:
                raise ValueError("Miro board primary Object claim fields do not match")
            return self
        if self.object_kind != "repository" or self.relationship not in {
            "repository_is_primary_subject",
            "issue_belongs_to_repository",
            "comment_belongs_to_repository",
            "pr_targets_repository",
            "review_belongs_to_repository",
            "review_comment_belongs_to_repository",
        }:
            raise ValueError("GitHub primary Object claim fields do not match")
        if (
            not self.reference_value.isascii()
            or not self.reference_value.isdecimal()
            or self.reference_value.startswith("0")
        ):
            raise ValueError("GitHub Repository reference must be a positive ASCII decimal")
        return self


class TrustedSourceAuthorityV1(Contract):
    """Installation identity reloaded by a trusted caller, never built from an envelope."""

    active: bool
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    source_type: NonBlank

    @field_validator("tenant_id", "source_instance_id")
    @classmethod
    def trusted_identity_is_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("trusted identity cannot be blank")
        return value


class TrustedNativeChatReferenceV1(Contract):
    """Reloaded access for one selected Telegram, Discord, or Signal conversation."""

    reference_namespace: Literal[
        "telegram.dialog.identity.v1",
        "telegram.dialog.identity.v2",
        "discord.channel.identity.v1",
        "signal.conversation.identity.v1",
    ]
    reference_value: NonBlank
    access: AccessLabel


class TrustedNativeChatAuthorityV1(Contract):
    """Trusted selected-conversation scope for the three native chat transports."""

    installation: TrustedSourceAuthorityV1
    authority_digest: Sha256Hex
    accepted_references: tuple[TrustedNativeChatReferenceV1, ...]

    @field_validator("accepted_references")
    @classmethod
    def references_are_unique_and_sorted(
        cls, values: tuple[TrustedNativeChatReferenceV1, ...]
    ) -> tuple[TrustedNativeChatReferenceV1, ...]:
        keys = tuple((value.reference_namespace, value.reference_value) for value in values)
        if len(keys) != len(set(keys)):
            raise ValueError("native chat references must be unique")
        return tuple(
            sorted(values, key=lambda value: (value.reference_namespace, value.reference_value))
        )

    @model_validator(mode="after")
    def scope_matches_source_and_tenant(self) -> "TrustedNativeChatAuthorityV1":
        expected_namespaces = {
            "telegram": {"telegram.dialog.identity.v1", "telegram.dialog.identity.v2"},
            "discord": {"discord.channel.identity.v1"},
            "signal": {"signal.conversation.identity.v1"},
        }.get(self.installation.source_type)
        if expected_namespaces is None:
            raise ValueError("unsupported native chat source authority")
        if not self.accepted_references:
            raise ValueError("native chat authority requires a selected conversation")
        for reference in self.accepted_references:
            if (
                reference.reference_namespace not in expected_namespaces
                or reference.access.tenant_id != self.installation.tenant_id
            ):
                raise ValueError("native chat reference differs from installation authority")
        return self


class TrustedBoundedSourceAuthorityV1(Contract):
    """Reloaded scope for the five bounded native V1 source capabilities."""

    installation: TrustedSourceAuthorityV1
    authority_digest: Sha256Hex
    required_compartments: frozenset[NonBlank]
    allowed_primary_references: tuple[NonBlank, ...]
    scope_attributes: tuple[tuple[NonBlank, NonBlank], ...]

    @field_validator("required_compartments", mode="before")
    @classmethod
    def reject_normalized_compartment_collisions(
        cls, value: object, info: ValidationInfo
    ) -> object:
        if isinstance(value, (list, tuple, set, frozenset)) and all(
            isinstance(item, str) for item in value
        ):
            normalized = [unicodedata.normalize("NFC", item) for item in value]
            if len(normalized) != len(set(normalized)):
                raise ValueError("bounded source compartments collide after normalization")
            if info.mode == "json" and isinstance(value, list):
                return frozenset(normalized)
        return value

    @field_validator("required_compartments")
    @classmethod
    def compartments_are_nonempty(cls, values: frozenset[str]) -> frozenset[str]:
        if not values:
            raise ValueError("bounded source authority requires an access compartment")
        return frozenset(unicodedata.normalize("NFC", value) for value in values)

    @field_validator("allowed_primary_references")
    @classmethod
    def references_are_unique_and_sorted(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        normalized = tuple(unicodedata.normalize("NFC", value) for value in values)
        if len(normalized) != len(set(normalized)):
            raise ValueError("bounded source references must be unique")
        return tuple(sorted(normalized))

    @field_validator("scope_attributes")
    @classmethod
    def scope_is_unique_and_sorted(
        cls, values: tuple[tuple[str, str], ...]
    ) -> tuple[tuple[str, str], ...]:
        normalized = tuple(
            (unicodedata.normalize("NFC", key), unicodedata.normalize("NFC", value))
            for key, value in values
        )
        keys = [key for key, _value in normalized]
        if len(keys) != len(set(keys)):
            raise ValueError("bounded source scope keys must be unique")
        return tuple(sorted(normalized))

    @model_validator(mode="after")
    def source_is_one_of_the_bounded_native_set(self) -> "TrustedBoundedSourceAuthorityV1":
        if self.installation.source_type not in {"ashby", "aws", "figma", "hibob", "miro"}:
            raise ValueError("unsupported bounded native source authority")
        return self


class TrustedJiraProjectAccessV1(Contract):
    project_id: NonBlank
    access: AccessLabel

    @field_validator("project_id")
    @classmethod
    def normalize_project_id(cls, value: str) -> str:
        return unicodedata.normalize("NFC", value)


class TrustedJiraAuthorityV1(Contract):
    """Reloaded Jira installation scope and accepted project access for pure adaptation."""

    installation: TrustedSourceAuthorityV1
    allowed_project_ids: Annotated[frozenset[NonBlank], Field(min_length=1)]
    accepted_project_access: tuple[TrustedJiraProjectAccessV1, ...]
    native_signal_type: JiraNativeSignalTypeV1 | None

    @field_validator("allowed_project_ids", mode="before")
    @classmethod
    def reject_normalized_project_id_collisions(cls, value: object, info: ValidationInfo) -> object:
        if isinstance(value, (list, tuple, set, frozenset)) and all(
            isinstance(item, str) for item in value
        ):
            normalized = [unicodedata.normalize("NFC", item) for item in value]
            if len(normalized) != len(set(normalized)):
                raise ValueError("project IDs collide after NFC normalization")
            if info.mode == "json" and isinstance(value, list):
                return frozenset(normalized)
        return value

    @field_validator("allowed_project_ids")
    @classmethod
    def normalize_project_ids(cls, values: frozenset[str]) -> frozenset[str]:
        return frozenset(unicodedata.normalize("NFC", value) for value in values)

    @field_validator("accepted_project_access")
    @classmethod
    def accepted_projects_are_unique_and_sorted(
        cls, values: tuple[TrustedJiraProjectAccessV1, ...]
    ) -> tuple[TrustedJiraProjectAccessV1, ...]:
        project_ids = [value.project_id for value in values]
        if len(project_ids) != len(set(project_ids)):
            raise ValueError("accepted Jira project access must be unique")
        return tuple(sorted(values, key=lambda value: value.project_id))

    @model_validator(mode="after")
    def accepted_access_is_bound_to_the_installation(self) -> "TrustedJiraAuthorityV1":
        if self.installation.source_type != "jira":
            raise ValueError("trusted Jira authority requires Jira source type")
        for item in self.accepted_project_access:
            if item.project_id not in self.allowed_project_ids:
                raise ValueError("accepted Jira project access must be allowlisted")
            if item.access.tenant_id != self.installation.tenant_id:
                raise ValueError("trusted Jira project access must match the installation tenant")
        return self


class TrustedGitHubRepositoryAccessV1(Contract):
    repository_id: PositiveInteger
    access: AccessLabel


class TrustedGitHubAuthorityV1(Contract):
    """Reloaded GitHub installation scope and accepted Repository access."""

    installation: TrustedSourceAuthorityV1
    allowed_repository_ids: Annotated[tuple[PositiveInteger, ...], Field(min_length=1)]
    accepted_repository_access: tuple[TrustedGitHubRepositoryAccessV1, ...]

    @field_validator("allowed_repository_ids", mode="before")
    @classmethod
    def repositories_are_unique_and_sorted(cls, value: object) -> object:
        if isinstance(value, (list, tuple)) and all(type(item) is int for item in value):
            if len(value) != len(set(value)):
                raise ValueError("trusted GitHub Repository IDs must be unique")
            return tuple(sorted(value))
        return value

    @field_validator("accepted_repository_access")
    @classmethod
    def accepted_repositories_are_unique_and_sorted(
        cls, values: tuple[TrustedGitHubRepositoryAccessV1, ...]
    ) -> tuple[TrustedGitHubRepositoryAccessV1, ...]:
        repository_ids = [value.repository_id for value in values]
        if len(repository_ids) != len(set(repository_ids)):
            raise ValueError("accepted GitHub Repository access must be unique")
        return tuple(sorted(values, key=lambda value: value.repository_id))

    @model_validator(mode="after")
    def accepted_access_is_bound_to_installation(self) -> "TrustedGitHubAuthorityV1":
        if self.installation.source_type != "github":
            raise ValueError("trusted GitHub authority requires GitHub source type")
        for item in self.accepted_repository_access:
            if item.repository_id not in self.allowed_repository_ids:
                raise ValueError("accepted GitHub Repository access must be allowlisted")
            if item.access.tenant_id != self.installation.tenant_id:
                raise ValueError("trusted GitHub Repository access must match installation tenant")
        return self


class TrustedSlackChannelAccessV1(Contract):
    channel_id: NonBlank
    access: AccessLabel
    conversation_kind: Literal[
        "public_channel", "private_channel", "direct_message", "group_direct_message"
    ] = "public_channel"

    @field_validator("channel_id")
    @classmethod
    def normalize_channel_id(cls, value: str) -> str:
        return unicodedata.normalize("NFC", value)


class TrustedSlackAuthorityV1(Contract):
    """Reloaded Slack workspace scope and accepted public-channel access."""

    installation: TrustedSourceAuthorityV1
    workspace_id: NonBlank
    allowed_channel_ids: Annotated[tuple[NonBlank, ...], Field(min_length=1)]
    accepted_channel_access: tuple[TrustedSlackChannelAccessV1, ...]

    @field_validator("allowed_channel_ids")
    @classmethod
    def channels_are_unique_and_sorted(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        normalized = tuple(unicodedata.normalize("NFC", value) for value in values)
        if len(normalized) != len(set(normalized)):
            raise ValueError("trusted Slack channel IDs must be unique")
        return tuple(sorted(normalized))

    @field_validator("accepted_channel_access")
    @classmethod
    def accepted_channels_are_unique_and_sorted(
        cls, values: tuple[TrustedSlackChannelAccessV1, ...]
    ) -> tuple[TrustedSlackChannelAccessV1, ...]:
        identifiers = [value.channel_id for value in values]
        if len(identifiers) != len(set(identifiers)):
            raise ValueError("accepted Slack channel access must be unique")
        return tuple(sorted(values, key=lambda value: value.channel_id))

    @model_validator(mode="after")
    def accepted_access_is_bound_to_installation(self) -> "TrustedSlackAuthorityV1":
        if self.installation.source_type != "slack":
            raise ValueError("trusted Slack authority requires Slack source type")
        for item in self.accepted_channel_access:
            if item.channel_id not in self.allowed_channel_ids:
                raise ValueError("accepted Slack channel access must be allowlisted")
            if item.access.tenant_id != self.installation.tenant_id:
                raise ValueError("trusted Slack channel access must match installation tenant")
            if item.conversation_kind != "public_channel" and not item.access.required_compartments:
                raise ValueError("trusted restricted Slack access must be non-empty")
        return self


class TrustedNotionResourceAccessV1(Contract):
    resource_id: NonBlank
    access: AccessLabel

    @field_validator("resource_id")
    @classmethod
    def normalize_resource_id(cls, value: str) -> str:
        return unicodedata.normalize("NFC", value)


class TrustedNotionAuthorityV1(Contract):
    """Reloaded selected-page or selected-data-source scope for Notion sections."""

    installation: TrustedSourceAuthorityV1
    workspace_id: NonBlank
    authority_kind: Literal["pages", "data_sources"]
    allowed_resource_ids: Annotated[tuple[NonBlank, ...], Field(min_length=1)]
    accepted_resource_access: tuple[TrustedNotionResourceAccessV1, ...]

    @field_validator("allowed_resource_ids")
    @classmethod
    def resources_are_unique_and_sorted(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        normalized = tuple(unicodedata.normalize("NFC", value) for value in values)
        if len(normalized) != len(set(normalized)):
            raise ValueError("trusted Notion resource IDs must be unique")
        return tuple(sorted(normalized))

    @field_validator("accepted_resource_access")
    @classmethod
    def accepted_resources_are_unique_and_sorted(
        cls, values: tuple[TrustedNotionResourceAccessV1, ...]
    ) -> tuple[TrustedNotionResourceAccessV1, ...]:
        identifiers = [value.resource_id for value in values]
        if len(identifiers) != len(set(identifiers)):
            raise ValueError("accepted Notion resource access must be unique")
        return tuple(sorted(values, key=lambda value: value.resource_id))

    @model_validator(mode="after")
    def accepted_access_is_bound_to_installation(self) -> "TrustedNotionAuthorityV1":
        if self.installation.source_type != "notion":
            raise ValueError("trusted Notion authority requires Notion source type")
        for item in self.accepted_resource_access:
            if item.resource_id not in self.allowed_resource_ids:
                raise ValueError("accepted Notion resource access must be allowlisted")
            if item.access.tenant_id != self.installation.tenant_id:
                raise ValueError("trusted Notion access must match installation tenant")
        return self


class TrustedGrafanaAuthorityV1(Contract):
    """Reloaded Grafana installation scope before current audience qualification."""

    installation: TrustedSourceAuthorityV1
    organization_id: PositiveInteger
    authority_digest: Sha256Hex
    selected_dashboard_uids: tuple[NonBlank, ...]
    selected_alert_rule_uids: tuple[NonBlank, ...]

    @field_validator("selected_dashboard_uids", "selected_alert_rule_uids")
    @classmethod
    def resources_are_unique_and_sorted(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        normalized = tuple(unicodedata.normalize("NFC", value) for value in values)
        if len(normalized) != len(set(normalized)):
            raise ValueError("trusted Grafana resource UIDs must be unique")
        return tuple(sorted(normalized))

    @model_validator(mode="after")
    def authority_is_bound_to_grafana(self) -> "TrustedGrafanaAuthorityV1":
        if self.installation.source_type != "grafana":
            raise ValueError("trusted Grafana authority requires Grafana source type")
        if not self.selected_dashboard_uids and not self.selected_alert_rule_uids:
            raise ValueError("trusted Grafana authority requires a selected resource")
        return self


class EvidenceSnapshotPayloadV1(Contract):
    operation: Literal["upsert_snapshot"]
    source_item_key: NonBlank
    revision_key: NonBlank
    predecessor_revision_key: NonBlank | None
    revision_order: NonNegativeInteger | None
    revision_capability: RevisionCapabilityV1
    kind: EvidenceKindV1
    content: NonBlank
    source_created_at: AwareDatetime | None
    source_updated_at: AwareDatetime | None
    author_locator: str | None
    source_locator: NonBlank
    access_assertion: AccessAssertionV1
    attributes: tuple[tuple[str, str], ...]
    primary_object_claim: SourceGroundedPrimaryObjectClaimV1

    @field_validator("attributes")
    @classmethod
    def normalize_and_sort_map_like_attributes(
        cls, attributes: tuple[tuple[str, str], ...]
    ) -> tuple[tuple[str, str], ...]:
        normalized = tuple(
            (unicodedata.normalize("NFC", key), unicodedata.normalize("NFC", value))
            for key, value in attributes
        )
        keys = [key for key, _ in normalized]
        if len(keys) != len(set(keys)):
            raise ValueError("normalized attribute keys must be unique")
        return tuple(sorted(normalized, key=lambda item: item[0]))

    @model_validator(mode="after")
    def content_is_not_blank(self) -> "EvidenceSnapshotPayloadV1":
        if not self.content.strip():
            raise ValueError("normalized Evidence content cannot be blank")
        return self


class AccessScopeKindV1(StrEnum):
    INSTALLATION = "installation"
    PROJECT = "project"
    ITEM = "item"


class AccessTransitionPayloadV1(Contract):
    scope_kind: AccessScopeKindV1
    scope_reference_namespace: NonBlank
    scope_reference_value: NonBlank
    authority_version: PositiveInteger
    access_state: AccessStateV1
    access_digest: Sha256Hex


class ItemLifecycleTransitionKindV1(StrEnum):
    DELETED = "deleted"
    RETRACTED = "retracted"
    MOVED = "moved"


class ItemLifecycleTransitionPayloadV1(Contract):
    source_item_key: NonBlank
    transition_kind: ItemLifecycleTransitionKindV1
    authority_version: PositiveInteger
    destination_primary_object_claim: SourceGroundedPrimaryObjectClaimV1 | None

    @model_validator(mode="after")
    def destination_matches_transition(self) -> "ItemLifecycleTransitionPayloadV1":
        has_destination = self.destination_primary_object_claim is not None
        moved = self.transition_kind == ItemLifecycleTransitionKindV1.MOVED
        if moved and not has_destination:
            raise ValueError("a moved item requires a destination primary Object claim")
        if not moved and has_destination:
            raise ValueError("only a moved item may carry a destination primary Object claim")
        return self


class ProjectLifecycleTransitionKindV1(StrEnum):
    REMOVED = "removed"
    RESTORED = "restored"


class ProjectLifecycleTransitionPayloadV1(Contract):
    project_reference_namespace: NonBlank
    project_reference_value: NonBlank
    transition_kind: ProjectLifecycleTransitionKindV1
    authority_version: PositiveInteger


DocumentProjectionContractV1 = Literal[
    "fireflies.transcript.document.v1",
    "gmail.message.document.v1",
    "google_calendar.event.document.v1",
    "google_drive.document.v1",
    "google_drive.mixed_content.v1",
]


class DocumentProjectionPayloadV1(Contract):
    """Canonical transport for one already-normalized source document adaptation."""

    projection_contract: DocumentProjectionContractV1
    projection_json: Annotated[str, Field(min_length=2, max_length=20_000_000)]
    projection_digest: Sha256Hex

    @model_validator(mode="after")
    def projection_is_canonical_and_digest_bound(self) -> "DocumentProjectionPayloadV1":
        try:
            value = json.loads(
                self.projection_json,
                object_pairs_hook=_reject_projection_duplicate_keys,
                parse_constant=_reject_projection_non_finite,
            )
        except json.JSONDecodeError as error:
            raise ValueError("document projection payload must be JSON") from error
        if not isinstance(value, dict):
            raise ValueError("document projection payload must be a JSON object")
        canonical = json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        if canonical != self.projection_json:
            raise ValueError("document projection payload must use canonical JSON")
        if hashlib.sha256(canonical.encode("utf-8")).hexdigest() != self.projection_digest:
            raise ValueError("document projection payload digest does not match")
        return self


class AdaptedEvidenceCommandV1(Contract):
    """Pure verified handoff; the Evidence ledger still recomputes the candidate digest."""

    candidate: EvidenceCandidate
    candidate_digest: Sha256Hex
    primary_object_claim: SourceGroundedPrimaryObjectClaimV1
    command_id: Annotated[str, Field(pattern=r"^evappend_v1_[a-f0-9]{64}$")]
    command_basis_digest: Sha256Hex
    custody_fence_compartments: frozenset[NonBlank] = frozenset()

    @model_validator(mode="after")
    def custody_fence_is_exact_candidate_access(self) -> "AdaptedEvidenceCommandV1":
        if self.custody_fence_compartments and (
            self.candidate.access.required_compartments != self.custody_fence_compartments
        ):
            raise ValueError("custody fence must exactly match candidate access")
        return self


NormalizedPayloadV1 = (
    EvidenceSnapshotPayloadV1
    | DocumentProjectionPayloadV1
    | AccessTransitionPayloadV1
    | ItemLifecycleTransitionPayloadV1
    | ProjectLifecycleTransitionPayloadV1
)


class _NormalizedEnvelopeHeaderV1(Contract):
    schema_version: Literal[1]
    authority_assertion: AuthorityAssertionV1
    raw_lineage: RawLineageV1
    producer_versions: ProducerVersionsV1
    command_domain: NonBlank
    command_id_assertion: NonBlank
    normalized_at: AwareDatetime


class EvidenceSnapshotEnvelopeV1(_NormalizedEnvelopeHeaderV1):
    record_kind: Literal[NormalizedRecordKindV1.EVIDENCE_SNAPSHOT]
    payload: EvidenceSnapshotPayloadV1

    @model_validator(mode="after")
    def asserted_access_tenant_matches_header(self) -> "EvidenceSnapshotEnvelopeV1":
        if self.payload.access_assertion.tenant_id != self.authority_assertion.tenant_id:
            raise ValueError("snapshot access and authority assertions must name one tenant")
        return self


class DocumentProjectionEnvelopeV1(_NormalizedEnvelopeHeaderV1):
    record_kind: Literal[NormalizedRecordKindV1.DOCUMENT_PROJECTION]
    payload: DocumentProjectionPayloadV1


class AccessTransitionEnvelopeV1(_NormalizedEnvelopeHeaderV1):
    record_kind: Literal[NormalizedRecordKindV1.ACCESS_TRANSITION]
    payload: AccessTransitionPayloadV1


class ItemLifecycleTransitionEnvelopeV1(_NormalizedEnvelopeHeaderV1):
    record_kind: Literal[NormalizedRecordKindV1.ITEM_LIFECYCLE_TRANSITION]
    payload: ItemLifecycleTransitionPayloadV1


class ProjectLifecycleTransitionEnvelopeV1(_NormalizedEnvelopeHeaderV1):
    record_kind: Literal[NormalizedRecordKindV1.PROJECT_LIFECYCLE_TRANSITION]
    payload: ProjectLifecycleTransitionPayloadV1


NormalizedEnvelopeVariantV1 = Annotated[
    EvidenceSnapshotEnvelopeV1
    | DocumentProjectionEnvelopeV1
    | AccessTransitionEnvelopeV1
    | ItemLifecycleTransitionEnvelopeV1
    | ProjectLifecycleTransitionEnvelopeV1,
    Field(discriminator="record_kind"),
]


class NormalizedEnvelopeV1(RootModel[NormalizedEnvelopeVariantV1]):
    """Strict v1 envelope; narrow ``root`` to a public variant for correlated typing."""

    model_config = ConfigDict(frozen=True, strict=True)

    @property
    def schema_version(self) -> Literal[1]:
        return self.root.schema_version

    @property
    def record_kind(self) -> NormalizedRecordKindV1:
        return self.root.record_kind

    @property
    def authority_assertion(self) -> AuthorityAssertionV1:
        return self.root.authority_assertion

    @property
    def raw_lineage(self) -> RawLineageV1:
        return self.root.raw_lineage

    @property
    def producer_versions(self) -> ProducerVersionsV1:
        return self.root.producer_versions

    @property
    def command_domain(self) -> str:
        return self.root.command_domain

    @property
    def command_id_assertion(self) -> str:
        return self.root.command_id_assertion

    @property
    def normalized_at(self) -> AwareDatetime:
        return self.root.normalized_at

    @property
    def payload(self) -> NormalizedPayloadV1:
        return self.root.payload


def _reject_projection_duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    value: dict[str, object] = {}
    for key, item in pairs:
        if key in value:
            raise ValueError(f"duplicate document projection field: {key}")
        value[key] = item
    return value


def _reject_projection_non_finite(value: str) -> None:
    raise ValueError(f"non-finite document projection number is forbidden: {value}")
