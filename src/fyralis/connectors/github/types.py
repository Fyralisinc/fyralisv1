import hashlib
import json
import unicodedata
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, field_validator, model_validator

from fyralis.foundation import Contract, SourceInstanceId, TenantId

NonBlank = Annotated[str, Field(min_length=1, pattern=r"\S")]
PositiveInteger = Annotated[int, Field(ge=1)]


class GitHubCapabilityV1(StrEnum):
    METADATA = "metadata"
    ISSUES = "issues"
    PULL_REQUESTS = "pull_requests"
    CONTENTS = "contents"
    ACTIONS = "actions"
    CHECKS = "checks"
    STATUSES = "statuses"
    DEPLOYMENTS = "deployments"
    MEMBERS = "members"


class GitHubAccountTypeV1(StrEnum):
    ORGANIZATION = "organization"
    USER = "user"


class GitHubSecretReferenceV1(Contract):
    """Opaque external-secret locator. It never contains resolved secret bytes."""

    secret_id: Annotated[str, Field(pattern=r"^[a-z][a-z0-9+.-]*://[^\s]{1,240}$")]


class GitHubInstallationAuthorityV1(Contract):
    schema_version: Literal[1] = 1
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    enabled: bool = False
    source_type: Literal["github"] = "github"
    github_cloud_api_base_url: Literal["https://api.github.com"] = "https://api.github.com"
    github_app_id: PositiveInteger
    provider_installation_id: PositiveInteger
    provider_account_id: PositiveInteger
    provider_account_type: GitHubAccountTypeV1
    allowed_repository_ids: Annotated[
        tuple[PositiveInteger, ...], Field(min_length=1, max_length=10_000)
    ]
    approved_closed_history_days: Annotated[int, Field(ge=0, le=3_650)]
    enabled_capabilities: Annotated[tuple[GitHubCapabilityV1, ...], Field(min_length=1)]
    credential_private_key_reference: GitHubSecretReferenceV1
    webhook_secret_reference: GitHubSecretReferenceV1
    github_api_version: Annotated[str, Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")]
    normalizer_policy_version: NonBlank
    adapter_policy_version: NonBlank
    graph_policy_version: NonBlank

    @field_validator("tenant_id", "source_instance_id", "connector_installation_id")
    @classmethod
    def normalize_local_identity(cls, value: str) -> str:
        normalized = unicodedata.normalize("NFC", value)
        if not normalized.strip():
            raise ValueError("GitHub installation identity cannot be blank")
        return normalized

    @field_validator("allowed_repository_ids", mode="before")
    @classmethod
    def repositories_are_unique_and_sorted(cls, value: object) -> object:
        if isinstance(value, (list, tuple)) and all(type(item) is int for item in value):
            if len(value) != len(set(value)):
                raise ValueError("allowed GitHub repository IDs must be unique")
            return tuple(sorted(value))
        return value

    @field_validator("enabled_capabilities", mode="before")
    @classmethod
    def capabilities_are_unique_and_sorted(cls, value: object) -> object:
        if isinstance(value, (list, tuple)):
            if all(isinstance(item, GitHubCapabilityV1) for item in value):
                enum_values = tuple(value)
                if len(enum_values) != len(set(enum_values)):
                    raise ValueError("enabled GitHub capabilities must be unique")
                return tuple(sorted(enum_values, key=lambda item: item.value))
            strings = [
                item.value if isinstance(item, GitHubCapabilityV1) else item for item in value
            ]
            if all(isinstance(item, str) for item in strings):
                if len(strings) != len(set(strings)):
                    raise ValueError("enabled GitHub capabilities must be unique")
                return tuple(sorted(strings))
        return value

    @model_validator(mode="after")
    def metadata_is_always_enabled(self) -> "GitHubInstallationAuthorityV1":
        if GitHubCapabilityV1.METADATA not in self.enabled_capabilities:
            raise ValueError("GitHub metadata capability is required")
        return self


class GitHubResourceKindV1(StrEnum):
    REPOSITORY = "repository"
    ISSUE = "issue"
    ISSUE_COMMENT = "issue_comment"
    PULL_REQUEST = "pull_request"
    PULL_REQUEST_REVIEW = "pull_request_review"
    PULL_REQUEST_REVIEW_COMMENT = "pull_request_review_comment"
    TIMELINE_EVENT = "timeline_event"
    COMMIT = "commit"
    WORKFLOW_RUN = "workflow_run"
    CHECK_RUN = "check_run"
    DEPLOYMENT = "deployment"
    DEPLOYMENT_STATUS = "deployment_status"
    RELEASE = "release"


class GitHubWorkRecordModeV1(StrEnum):
    MUTABLE_SNAPSHOT = "mutable_snapshot"
    IMMUTABLE_EVENT = "immutable_event"


class GitHubMcpIdentityAliasV1(Contract):
    """Permanent continuation from an MCP composite identity to a native biography."""

    schema_version: Literal["github-mcp-identity-alias-v1"] = "github-mcp-identity-alias-v1"
    repository_id: PositiveInteger
    resource_kind: Literal["issue", "pull_request"]
    resource_number: PositiveInteger
    native_provider_resource_id: PositiveInteger

    @property
    def lookup_key(self) -> tuple[int, str, int]:
        return self.repository_id, self.resource_kind, self.resource_number


class GitHubPullFileStatusV1(StrEnum):
    ADDED = "added"
    REMOVED = "removed"
    MODIFIED = "modified"
    RENAMED = "renamed"
    COPIED = "copied"
    CHANGED = "changed"
    UNCHANGED = "unchanged"


def _normalize_repository_path(value: str) -> str:
    normalized = unicodedata.normalize("NFC", value)
    parts = normalized.split("/")
    if (
        not normalized
        or normalized.startswith("/")
        or "\\" in normalized
        or "\x00" in normalized
        or any(part in {"", ".", ".."} for part in parts)
    ):
        raise ValueError("GitHub changed-file path must be repository-relative")
    return normalized


class GitHubPullCommitReferenceV1(Contract):
    repository_id: PositiveInteger | None
    ref: Annotated[str, Field(min_length=1, max_length=4096)]
    commit_sha: Annotated[str, Field(pattern=r"^[0-9a-f]{40}$")]

    @field_validator("ref")
    @classmethod
    def normalize_ref(cls, value: str) -> str:
        normalized = unicodedata.normalize("NFC", value)
        if not normalized.strip():
            raise ValueError("GitHub pull ref cannot be blank")
        return normalized


class GitHubPullChangedFileV1(Contract):
    path: Annotated[str, Field(min_length=1, max_length=4096)]
    previous_path: Annotated[str, Field(min_length=1, max_length=4096)] | None
    status: GitHubPullFileStatusV1
    blob_sha: Annotated[str, Field(pattern=r"^[0-9a-f]{40}$")] | None
    additions: Annotated[int, Field(ge=0)]
    deletions: Annotated[int, Field(ge=0)]
    changes: Annotated[int, Field(ge=0)]

    @field_validator("path", "previous_path")
    @classmethod
    def normalize_path(cls, value: str | None) -> str | None:
        return None if value is None else _normalize_repository_path(value)

    @model_validator(mode="after")
    def status_and_counts_are_consistent(self) -> "GitHubPullChangedFileV1":
        if (self.status is GitHubPullFileStatusV1.RENAMED) != (self.previous_path is not None):
            raise ValueError("only a renamed GitHub file has a previous path")
        if self.changes != self.additions + self.deletions:
            raise ValueError("GitHub changed-file counts do not balance")
        return self


class GitHubPullCodeContextV1(Contract):
    """Provider-grounded PR-to-commit/file facts; never Evidence or graph edges by itself."""

    schema_version: Literal[1] = 1
    installation_generation: PositiveInteger
    target_repository_id: PositiveInteger
    provider_pull_request_id: PositiveInteger
    pull_number: PositiveInteger
    provider_updated_at: AwareDatetime
    base: GitHubPullCommitReferenceV1
    head: GitHubPullCommitReferenceV1
    head_is_target_repository: bool
    merged_commit_sha: Annotated[str, Field(pattern=r"^[0-9a-f]{40}$")] | None
    provider_changed_file_count: Annotated[int, Field(ge=0, le=3000)]
    changed_files: Annotated[tuple[GitHubPullChangedFileV1, ...], Field(max_length=3000)]

    @field_validator("changed_files", mode="before")
    @classmethod
    def accept_json_files(cls, value: object) -> object:
        return tuple(value) if isinstance(value, list) else value

    @field_validator("changed_files")
    @classmethod
    def sort_and_reject_duplicate_paths(
        cls, value: tuple[GitHubPullChangedFileV1, ...]
    ) -> tuple[GitHubPullChangedFileV1, ...]:
        paths = [item.path for item in value]
        if len(paths) != len(set(paths)):
            raise ValueError("GitHub pull repeated a changed-file path")
        return tuple(sorted(value, key=lambda item: item.path))

    @model_validator(mode="after")
    def target_and_file_count_are_exact(self) -> "GitHubPullCodeContextV1":
        if self.base.repository_id != self.target_repository_id:
            raise ValueError("GitHub pull base is not the target repository")
        if self.head_is_target_repository != (self.head.repository_id == self.target_repository_id):
            raise ValueError("GitHub pull head repository classification does not match")
        if self.provider_changed_file_count != len(self.changed_files):
            raise ValueError("GitHub pull changed-file count does not match")
        return self


def github_pull_code_context_canonical_bytes_v1(context: GitHubPullCodeContextV1) -> bytes:
    relationship = context.model_dump(mode="json")
    # Provider revision controls conflict handling, but is not part of the stable relationship.
    relationship.pop("provider_updated_at")
    return json.dumps(
        relationship,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def derive_github_pull_code_context_digest_v1(context: GitHubPullCodeContextV1) -> str:
    return hashlib.sha256(github_pull_code_context_canonical_bytes_v1(context)).hexdigest()


class GitHubActorKindV1(StrEnum):
    USER = "user"
    BOT = "bot"
    MANNEQUIN = "mannequin"
    ORGANIZATION = "organization"
    UNKNOWN = "unknown"


class GitHubRepositoryRelationshipV1(StrEnum):
    REPOSITORY_IS_PRIMARY_SUBJECT = "repository_is_primary_subject"
    ISSUE_BELONGS_TO_REPOSITORY = "issue_belongs_to_repository"
    COMMENT_BELONGS_TO_REPOSITORY = "comment_belongs_to_repository"
    PR_TARGETS_REPOSITORY = "pr_targets_repository"
    REVIEW_BELONGS_TO_REPOSITORY = "review_belongs_to_repository"
    REVIEW_COMMENT_BELONGS_TO_REPOSITORY = "review_comment_belongs_to_repository"
    TIMELINE_EVENT_BELONGS_TO_REPOSITORY = "timeline_event_belongs_to_repository"
    COMMIT_BELONGS_TO_REPOSITORY = "commit_belongs_to_repository"
    RUN_EXECUTES_FOR_REPOSITORY = "run_executes_for_repository"
    DEPLOYMENT_TARGETS_REPOSITORY = "deployment_targets_repository"
    RELEASE_BELONGS_TO_REPOSITORY = "release_belongs_to_repository"


class GitHubPrimaryRepositoryClaimV1(Contract):
    claim_kind: Literal["source_grounded_primary_object"] = "source_grounded_primary_object"
    relationship: GitHubRepositoryRelationshipV1
    object_kind: Literal["repository"] = "repository"
    reference_namespace: Literal["github.repository.id"] = "github.repository.id"
    reference_value: PositiveInteger


class GitHubActorReferenceV1(Contract):
    actor_kind: GitHubActorKindV1
    reference_namespace: Literal["github.user.id"] = "github.user.id"
    reference_value: PositiveInteger


_RELATIONSHIP_BY_KIND: dict[GitHubResourceKindV1, GitHubRepositoryRelationshipV1] = {
    GitHubResourceKindV1.REPOSITORY: GitHubRepositoryRelationshipV1.REPOSITORY_IS_PRIMARY_SUBJECT,
    GitHubResourceKindV1.ISSUE: GitHubRepositoryRelationshipV1.ISSUE_BELONGS_TO_REPOSITORY,
    GitHubResourceKindV1.ISSUE_COMMENT: (
        GitHubRepositoryRelationshipV1.COMMENT_BELONGS_TO_REPOSITORY
    ),
    GitHubResourceKindV1.PULL_REQUEST: GitHubRepositoryRelationshipV1.PR_TARGETS_REPOSITORY,
    GitHubResourceKindV1.PULL_REQUEST_REVIEW: (
        GitHubRepositoryRelationshipV1.REVIEW_BELONGS_TO_REPOSITORY
    ),
    GitHubResourceKindV1.PULL_REQUEST_REVIEW_COMMENT: (
        GitHubRepositoryRelationshipV1.REVIEW_COMMENT_BELONGS_TO_REPOSITORY
    ),
    GitHubResourceKindV1.TIMELINE_EVENT: (
        GitHubRepositoryRelationshipV1.TIMELINE_EVENT_BELONGS_TO_REPOSITORY
    ),
    GitHubResourceKindV1.COMMIT: GitHubRepositoryRelationshipV1.COMMIT_BELONGS_TO_REPOSITORY,
    GitHubResourceKindV1.WORKFLOW_RUN: GitHubRepositoryRelationshipV1.RUN_EXECUTES_FOR_REPOSITORY,
    GitHubResourceKindV1.CHECK_RUN: GitHubRepositoryRelationshipV1.RUN_EXECUTES_FOR_REPOSITORY,
    GitHubResourceKindV1.DEPLOYMENT: GitHubRepositoryRelationshipV1.DEPLOYMENT_TARGETS_REPOSITORY,
    GitHubResourceKindV1.DEPLOYMENT_STATUS: (
        GitHubRepositoryRelationshipV1.DEPLOYMENT_TARGETS_REPOSITORY
    ),
    GitHubResourceKindV1.RELEASE: GitHubRepositoryRelationshipV1.RELEASE_BELONGS_TO_REPOSITORY,
}

_SOURCE_KEY_PREFIX_BY_KIND: dict[GitHubResourceKindV1, str] = {
    GitHubResourceKindV1.REPOSITORY: "repository",
    GitHubResourceKindV1.ISSUE: "issue",
    GitHubResourceKindV1.ISSUE_COMMENT: "issue-comment",
    GitHubResourceKindV1.PULL_REQUEST: "pull-request",
    GitHubResourceKindV1.PULL_REQUEST_REVIEW: "pull-review",
    GitHubResourceKindV1.PULL_REQUEST_REVIEW_COMMENT: "pull-review-comment",
    GitHubResourceKindV1.TIMELINE_EVENT: "timeline-event",
    GitHubResourceKindV1.COMMIT: "commit",
    GitHubResourceKindV1.WORKFLOW_RUN: "workflow-run",
    GitHubResourceKindV1.CHECK_RUN: "check-run",
    GitHubResourceKindV1.DEPLOYMENT: "deployment",
    GitHubResourceKindV1.DEPLOYMENT_STATUS: "deployment-status",
    GitHubResourceKindV1.RELEASE: "release",
}

_IMMUTABLE_EVENT_KINDS = frozenset(
    {
        GitHubResourceKindV1.TIMELINE_EVENT,
        GitHubResourceKindV1.COMMIT,
        GitHubResourceKindV1.WORKFLOW_RUN,
        GitHubResourceKindV1.CHECK_RUN,
        GitHubResourceKindV1.DEPLOYMENT_STATUS,
    }
)


class GitHubWorkRecordV1(Contract):
    """Deterministic provider semantic record; it is not Evidence or a normalized envelope."""

    schema_version: Literal[1] = 1
    resource_kind: GitHubResourceKindV1
    record_mode: GitHubWorkRecordModeV1
    provider_resource_id: NonBlank
    source_item_key: NonBlank
    repository_id: PositiveInteger
    revision_key: NonBlank
    semantic_content: NonBlank
    source_created_at: AwareDatetime | None
    source_updated_at: AwareDatetime | None
    source_locator: NonBlank
    actor: GitHubActorReferenceV1 | None
    primary_repository_claim: GitHubPrimaryRepositoryClaimV1
    source_attributes: tuple[tuple[NonBlank, str], ...]

    @field_validator("provider_resource_id", "source_item_key", "revision_key", "semantic_content")
    @classmethod
    def normalize_text(cls, value: str) -> str:
        return unicodedata.normalize("NFC", value)

    @field_validator("semantic_content")
    @classmethod
    def content_is_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("GitHub semantic content cannot be blank")
        return value

    @field_validator("source_attributes", mode="before")
    @classmethod
    def attributes_accept_json_pairs(cls, value: object) -> object:
        if isinstance(value, list):
            return tuple(tuple(item) if isinstance(item, list) else item for item in value)
        return value

    @field_validator("source_attributes")
    @classmethod
    def normalize_sort_and_reserve_attributes(
        cls, values: tuple[tuple[str, str], ...]
    ) -> tuple[tuple[str, str], ...]:
        normalized = tuple(
            (unicodedata.normalize("NFC", key), unicodedata.normalize("NFC", value))
            for key, value in values
        )
        keys = [key for key, _ in normalized]
        if len(keys) != len(set(keys)):
            raise ValueError("GitHub source attribute keys must be unique")
        if any(key.casefold().startswith("source_primary_") for key in keys):
            raise ValueError("GitHub source attributes cannot use the source_primary namespace")
        return tuple(sorted(normalized, key=lambda item: item[0]))

    @model_validator(mode="after")
    def identities_and_semantics_are_correlated(self) -> "GitHubWorkRecordV1":
        expected_mode = (
            GitHubWorkRecordModeV1.IMMUTABLE_EVENT
            if self.resource_kind in _IMMUTABLE_EVENT_KINDS
            else GitHubWorkRecordModeV1.MUTABLE_SNAPSHOT
        )
        if self.record_mode is not expected_mode:
            raise ValueError("GitHub resource kind and record mode do not match")
        if self.resource_kind is GitHubResourceKindV1.COMMIT:
            if len(self.provider_resource_id) != 40 or any(
                character not in "0123456789abcdef" for character in self.provider_resource_id
            ):
                raise ValueError(
                    "GitHub commit identity must be a 40-character lowercase commit SHA"
                )
            expected_key = f"commit/{self.provider_resource_id}"
        elif (
            self.resource_kind
            in {
                GitHubResourceKindV1.ISSUE,
                GitHubResourceKindV1.PULL_REQUEST,
            }
            and ":" in self.provider_resource_id
        ):
            parts = self.provider_resource_id.split(":")
            if len(parts) != 2 or not all(_positive_decimal(part) for part in parts):
                raise ValueError("GitHub V2 work identity must be repository ID and number")
            expected_key = (
                f"{_SOURCE_KEY_PREFIX_BY_KIND[self.resource_kind]}-v2/{parts[0]}/{parts[1]}"
            )
        else:
            if not _positive_decimal(self.provider_resource_id):
                raise ValueError(
                    "GitHub resource identity must be a canonical positive ASCII decimal "
                    "database ID"
                )
            expected_key = (
                f"{_SOURCE_KEY_PREFIX_BY_KIND[self.resource_kind]}/{self.provider_resource_id}"
            )
        if self.source_item_key != expected_key:
            raise ValueError("GitHub source item key does not match the resource identity")
        if self.primary_repository_claim.reference_value != self.repository_id:
            raise ValueError("GitHub primary Repository claim must match the record repository")
        expected_relationship = _RELATIONSHIP_BY_KIND[self.resource_kind]
        if self.primary_repository_claim.relationship is not expected_relationship:
            raise ValueError(
                "GitHub primary Repository relationship does not match the resource kind"
            )
        if (
            self.source_created_at is not None
            and self.source_updated_at is not None
            and self.source_updated_at < self.source_created_at
        ):
            raise ValueError("GitHub source updated time cannot precede its created time")
        return self


def _positive_decimal(value: str) -> bool:
    return value.isascii() and value.isdecimal() and not value.startswith("0")
