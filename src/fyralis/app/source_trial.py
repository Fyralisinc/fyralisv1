import hashlib
import json
import os
import tempfile
from collections import deque
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, Literal, cast

from psycopg import Connection
from psycopg.rows import dict_row
from pydantic import AwareDatetime, Field, field_validator, model_validator

from fyralis.app.compose import compose_runtime
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.connectors import (
    TrialObservationSpool,
    TrialObservationSpoolManifestV1,
    normalize_document,
)
from fyralis.evidence import (
    DocumentOccurrence,
    Evidence,
    EvidenceCandidate,
    EvidenceLedger,
    NormalizedDocumentRevision,
    PriorDocumentSection,
)
from fyralis.foundation import (
    AccessLabel,
    Clock,
    Contract,
    EvidenceId,
    HandleKind,
    ObjectId,
    PrincipalContext,
    PrincipalId,
    RunHandle,
    SystemClock,
    TenantId,
)
from fyralis.ingestion import (
    FirefliesTranscriptObservationPayloadV1,
    NormalizedObservationV1,
    NotionDocumentObservationPayloadV1,
    NotionDocumentObservationPayloadV2,
    SlackMessageObservationPayloadV1,
    TrustedGitHubAuthorityV1,
    WebDocumentObservationPayloadV1,
    adapt_trial_fireflies_transcript_v1,
    adapt_trial_notion_document_v1,
    adapt_trial_notion_document_v2,
    adapt_trial_slack_evidence_v1,
    adapt_trial_web_document_v1,
    observation_identity_digest_v1,
    trial_source_descriptor_v1,
)
from fyralis.objects import (
    AddAliasRequest,
    BindEvidenceRequest,
    IdentityModel,
    Mention,
    NativeIdentityClaim,
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
    ResolutionKind,
    SourceReferenceInput,
    admit_native_identity,
)
from fyralis.providers import (
    BudgetedModelAdapter,
    CodexCliConfig,
    CodexCliProvider,
    CompanyTrialProvider,
    PhysicalCallLimitExceeded,
)
from fyralis.semantic_loop import (
    INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
    INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    STATE_ONLY_PROMPT_VERSION,
    STATE_ONLY_PROTOCOL_VERSION,
    NoChangeCall,
    RunCapability,
    SemanticExecutionConfig,
    SemanticModel,
    SemanticTurnRequest,
    SemanticTurnResponse,
)
from fyralis.workflows import (
    AssimilationBatchWorkResult,
    DocumentRouteCoordinator,
)

ConnectionFactory = Callable[[], Connection[Any]]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
TrialSourceTypeV1 = Literal["slack", "notion", "fireflies", "web"]

_CURRENT_TRIAL_THINK_CONTRACTS = frozenset(
    {
        (STATE_ONLY_PROMPT_VERSION, STATE_ONLY_PROTOCOL_VERSION),
        (
            INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
            INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
        ),
    }
)
_READABLE_TRIAL_THINK_CONTRACTS = _CURRENT_TRIAL_THINK_CONTRACTS | {
    (
        "semantic-object-state-only-v135-issued-source-grounding",
        INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    ),
    (
        "semantic-object-state-only-v134-issued-source-grounding",
        INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    ),
    (
        "semantic-object-state-only-v133-issued-source-grounding",
        INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    ),
    ("semantic-object-state-only-v115-company-fallback", STATE_ONLY_PROTOCOL_VERSION),
    (
        "semantic-object-state-only-v124-company-fallback",
        INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    ),
    ("semantic-object-state-only-v113-source-materiality-rendered", STATE_ONLY_PROTOCOL_VERSION),
    ("semantic-object-state-only-v123-direct-decisions", INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION),
    (
        "semantic-object-state-only-v114-native-materiality-rendered",
        INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    ),
    ("semantic-object-state-only-v112-source-materiality", STATE_ONLY_PROTOCOL_VERSION),
    (
        "semantic-object-state-only-v113-native-materiality",
        INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    ),
    ("semantic-object-state-only-v111-repair-digest", STATE_ONLY_PROTOCOL_VERSION),
    (
        "semantic-object-state-only-v112-native-batch-repair",
        INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    ),
    ("semantic-object-state-only-v110-repair-guidance", STATE_ONLY_PROTOCOL_VERSION),
    (
        "semantic-object-state-only-v111-native-repair-guidance",
        INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    ),
    ("semantic-object-state-only-v109-goal-context-review", STATE_ONLY_PROTOCOL_VERSION),
    (
        "semantic-object-state-only-v110-native-goal-context-review",
        INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    ),
    ("semantic-object-state-only-v102-complete-staging-schema", STATE_ONLY_PROTOCOL_VERSION),
    (
        "semantic-object-state-only-v108-native-canonical-staging",
        INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    ),
    (
        "semantic-object-state-only-v107-native-focused-search",
        INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    ),
    (
        "semantic-object-state-only-v106-native-direct-passages",
        INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    ),
    (
        "semantic-object-state-only-v105-native-complete-passages",
        INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    ),
    (
        "semantic-object-state-only-v104-native-source-navigation",
        INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    ),
    (
        "semantic-object-state-only-v103-native-complete-staging-schema",
        INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    ),
    ("semantic-object-state-only-v100-expandable-identity", STATE_ONLY_PROTOCOL_VERSION),
    (
        "semantic-object-state-only-v101-native-expandable-identity",
        INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    ),
    ("semantic-object-state-only-v98-compact-staging-schema", STATE_ONLY_PROTOCOL_VERSION),
    (
        "semantic-object-state-only-v99-native-compact-staging-schema",
        INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    ),
    ("semantic-object-state-only-v94-mechanical-staging", STATE_ONLY_PROTOCOL_VERSION),
    ("semantic-object-state-only-v96-recoverable-staging", STATE_ONLY_PROTOCOL_VERSION),
    (
        "semantic-object-state-only-v97-native-recoverable-staging",
        INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    ),
    (
        "semantic-object-state-only-v95-native-mechanical-staging",
        INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    ),
    ("semantic-object-state-only-v92-canonical-staging", STATE_ONLY_PROTOCOL_VERSION),
    (
        "semantic-object-state-only-v93-native-canonical-staging",
        INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    ),
    ("semantic-object-state-only-v88-goal-grounding-review", STATE_ONLY_PROTOCOL_VERSION),
    (
        "semantic-object-state-only-v89-native-goal-grounding-review",
        INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    ),
    ("semantic-object-state-only-v86-required-pursuit-assessment", STATE_ONLY_PROTOCOL_VERSION),
    (
        "semantic-object-state-only-v87-native-required-pursuit-assessment",
        INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    ),
    ("semantic-object-state-only-v84-independent-pursuit-review", STATE_ONLY_PROTOCOL_VERSION),
    (
        "semantic-object-state-only-v85-native-independent-pursuit-review",
        INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    ),
    ("semantic-object-state-only-v82-proposed-goals", STATE_ONLY_PROTOCOL_VERSION),
    (
        "semantic-object-state-only-v83-native-proposed-goals",
        INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    ),
    ("semantic-object-state-only-v79-plural-perspectives", STATE_ONLY_PROTOCOL_VERSION),
    ("semantic-object-state-only-v80-compact-envelope", STATE_ONLY_PROTOCOL_VERSION),
    (
        "semantic-object-state-only-v81-native-compact-envelope",
        INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    ),
}


class TrialSourceImportError(RuntimeError):
    pass


class TrialImportLimitsV1(Contract):
    max_observations: Annotated[int, Field(ge=1, le=10_000_000)] = 2_000_000
    max_evidence: Annotated[int, Field(ge=1, le=20_000_000)] = 5_000_000
    cohort_size: Annotated[int, Field(ge=1, le=10_000)] = 25
    assimilation_batch_size: Annotated[int, Field(ge=1, le=100)] = 10
    import_workers: Annotated[int, Field(ge=1, le=32)] = 1

    @model_validator(mode="after")
    def cohort_fits_evidence_bound(self) -> "TrialImportLimitsV1":
        if self.cohort_size > self.max_evidence:
            raise ValueError("trial cohort cannot exceed the Evidence bound")
        return self


class TrialActorLabelV1(Contract):
    author_locator: str
    canonical_name: str
    aliases: tuple[str, ...] = ()

    @model_validator(mode="after")
    def nonblank_values(self) -> "TrialActorLabelV1":
        if not self.author_locator.strip() or not self.canonical_name.strip():
            raise ValueError("trial actor locator and canonical name cannot be blank")
        if any(not value.strip() for value in self.aliases):
            raise ValueError("trial actor aliases cannot be blank")
        return self


class TrialEntitySeedV1(Contract):
    kind: ObjectKind
    canonical_name: str
    aliases: tuple[str, ...] = ()

    @model_validator(mode="after")
    def nonblank_values(self) -> "TrialEntitySeedV1":
        if not self.canonical_name.strip() or any(not value.strip() for value in self.aliases):
            raise ValueError("trial entity names and aliases cannot be blank")
        return self


class TrialGroundingCatalogV1(Contract):
    schema_version: Literal["trial-grounding-catalog-v1"] = "trial-grounding-catalog-v1"
    actor_labels: tuple[TrialActorLabelV1, ...] = ()
    entities: tuple[TrialEntitySeedV1, ...] = ()

    @model_validator(mode="after")
    def unique_actor_locators(self) -> "TrialGroundingCatalogV1":
        locators = [item.author_locator for item in self.actor_labels]
        if len(locators) != len(set(locators)):
            raise ValueError("trial actor labels require unique source locators")
        return self

    @property
    def digest(self) -> str:
        return _digest(self.model_dump(mode="json"))


class TrialSpoolInputV1(Contract):
    source_type: TrialSourceTypeV1
    source_instance_id: str
    capture_digest: Sha256Hex
    spool_digest: Sha256Hex
    observation_count: Annotated[int, Field(ge=1)]


class TrialSourceImportSummaryV1(Contract):
    source_type: TrialSourceTypeV1
    source_instance_id: str
    observation_count: Annotated[int, Field(ge=1)]
    evidence_count: Annotated[int, Field(ge=0)]
    evidence_characters: Annotated[int, Field(ge=0)]
    evidence_utf8_bytes: Annotated[int, Field(ge=0)]
    metadata_observation_count: Annotated[int, Field(ge=0)] = Field(
        default=0, exclude_if=lambda value: value == 0
    )
    earliest_source_at: AwareDatetime
    latest_source_at: AwareDatetime

    @model_validator(mode="after")
    def metadata_counts(self) -> "TrialSourceImportSummaryV1":
        if self.metadata_observation_count > self.observation_count:
            raise ValueError("metadata-only observations exceed source observations")
        if not self.evidence_count and self.metadata_observation_count != self.observation_count:
            raise ValueError("zero Evidence requires explicit metadata-only observations")
        if bool(self.evidence_count) != bool(self.evidence_characters) or bool(
            self.evidence_count
        ) != bool(self.evidence_utf8_bytes):
            raise ValueError("source Evidence sizes do not match body membership")
        return self


class TrialCohortMemberV1(Contract):
    source_type: TrialSourceTypeV1
    evidence_id: EvidenceId
    evidence_sequence: Annotated[int, Field(ge=1)]
    source_updated_at: AwareDatetime | None

    @field_validator("source_updated_at")
    @classmethod
    def utc_source_time(cls, value: datetime | None) -> datetime | None:
        return None if value is None else value.astimezone(UTC)


class _TrialCanonicalImportReceiptBase(Contract):
    tenant_id: TenantId
    inputs: tuple[TrialSpoolInputV1, ...]
    observation_count: Annotated[int, Field(ge=1)]
    evidence_count: Annotated[int, Field(ge=0)]
    object_count: Annotated[int, Field(ge=0)]
    binding_count: Annotated[int, Field(ge=0)]
    metadata_observation_count: Annotated[int, Field(ge=0)] = Field(
        default=0, exclude_if=lambda value: value == 0
    )
    released_document_routes: Annotated[int, Field(ge=0)]
    pending_routes: Annotated[int, Field(ge=0)]
    planned_batches: Annotated[int, Field(ge=0)]
    published_evidence_count: Annotated[int, Field(ge=0)] = Field(
        default=0, exclude_if=lambda value: value == 0
    )
    historical_evidence_count: Literal[0] = Field(default=0, exclude_if=lambda value: value == 0)
    evidence_ids: tuple[EvidenceId, ...] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    assimilation_batch_size: Annotated[int, Field(ge=1, le=100)]
    evidence_characters: Annotated[int, Field(ge=0)]
    evidence_utf8_bytes: Annotated[int, Field(ge=0)]
    trigger_token_upper_bound: Annotated[int, Field(ge=0)]
    source_summaries: tuple[TrialSourceImportSummaryV1, ...]
    cohort: tuple[TrialCohortMemberV1, ...]
    skip_accounting: tuple[str, ...]
    truncation_accounting: tuple[str, ...]
    corpus_digest: Sha256Hex

    def _common_counts_are_coherent(self) -> None:
        if sum(item.metadata_observation_count for item in self.source_summaries) != (
            self.metadata_observation_count
        ):
            raise ValueError("metadata-only observation counts do not add up")
        if not self.evidence_count and (
            self.metadata_observation_count != self.observation_count
            or any(
                (
                    self.binding_count,
                    self.evidence_characters,
                    self.evidence_utf8_bytes,
                    self.trigger_token_upper_bound,
                    self.planned_batches,
                )
            )
        ):
            raise ValueError("zero Evidence requires honest metadata-only/no-model-work counts")
        if self.pending_routes + self.published_evidence_count != self.evidence_count:
            raise ValueError("trial import requires one pending route per Evidence")
        if self.evidence_ids is not None and (
            len(self.evidence_ids) != self.evidence_count
            or len(set(self.evidence_ids)) != self.evidence_count
        ):
            raise ValueError("trial receipt requires exact unique Evidence membership")
        if sum(item.observation_count for item in self.source_summaries) != self.observation_count:
            raise ValueError("trial source observation counts do not add up")
        if sum(item.evidence_count for item in self.source_summaries) != self.evidence_count:
            raise ValueError("trial source Evidence counts do not add up")
        if len(self.cohort) > self.evidence_count:
            raise ValueError("trial cohort cannot exceed imported Evidence")


class TrialCanonicalImportReceiptV1(_TrialCanonicalImportReceiptBase):
    schema_version: Literal["trial-canonical-import-v1"] = "trial-canonical-import-v1"

    @model_validator(mode="after")
    def counts_are_coherent(self) -> "TrialCanonicalImportReceiptV1":
        self._common_counts_are_coherent()
        if not all((self.evidence_count, self.object_count, self.binding_count)):
            raise ValueError("historical V1 receipts require positive body/identity counts")
        if self.binding_count != self.evidence_count:
            raise ValueError("V1 trial import requires one binding per Evidence")
        return self


class TrialCanonicalImportReceiptV2(_TrialCanonicalImportReceiptBase):
    schema_version: Literal["trial-canonical-import-v2"] = "trial-canonical-import-v2"
    container_binding_count: Annotated[int, Field(ge=0)]
    actor_binding_count: Annotated[int, Field(ge=0)]
    entity_binding_count: Annotated[int, Field(ge=0)]
    grounding_catalog_digest: Sha256Hex

    @model_validator(mode="after")
    def counts_are_coherent(self) -> "TrialCanonicalImportReceiptV2":
        self._common_counts_are_coherent()
        if self.container_binding_count != self.evidence_count:
            raise ValueError("V2 trial import requires one container binding per Evidence")
        if self.binding_count != (
            self.container_binding_count + self.actor_binding_count + self.entity_binding_count
        ):
            raise ValueError("V2 trial import binding categories do not balance")
        return self


class TrialCanonicalImportReceiptV3(Contract):
    """Content-free Jira trial import and grounding proof."""

    schema_version: Literal["trial-canonical-import-v3"] = "trial-canonical-import-v3"
    tenant_id: TenantId
    source_type: Literal["jira"] = "jira"
    source_instance_id: str
    observation_count: Annotated[int, Field(ge=1)]
    issue_observation_count: Annotated[int, Field(ge=0)]
    comment_observation_count: Annotated[int, Field(ge=0)]
    evidence_count: Annotated[int, Field(ge=1)]
    object_count: Annotated[int, Field(ge=1)]
    binding_count: Annotated[int, Field(ge=1)]
    container_binding_count: Annotated[int, Field(ge=1)]
    issue_binding_count: Annotated[int, Field(ge=1)]
    actor_binding_count: Annotated[int, Field(ge=0)]
    entity_binding_count: Annotated[int, Field(ge=0)]
    restricted_comment_count: Annotated[int, Field(ge=0)]
    deferred_content_count: Annotated[int, Field(ge=0)]
    pending_routes: Annotated[int, Field(ge=0)]
    planned_batches: Annotated[int, Field(ge=0)]
    historical_evidence_count: Annotated[int, Field(ge=0)] = Field(
        default=0, exclude_if=lambda value: value == 0
    )
    published_evidence_count: Annotated[int, Field(ge=0)] = Field(
        default=0, exclude_if=lambda value: value == 0
    )
    evidence_ids: tuple[EvidenceId, ...] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    assimilation_batch_size: Annotated[int, Field(ge=1, le=100)]
    corpus_digest: Sha256Hex

    @model_validator(mode="after")
    def counts_are_coherent(self) -> "TrialCanonicalImportReceiptV3":
        if self.observation_count != self.issue_observation_count + self.comment_observation_count:
            raise ValueError("Jira observation categories do not balance")
        if self.evidence_count != self.observation_count:
            raise ValueError("Jira trial import requires one Evidence per observation")
        if (
            self.pending_routes + self.historical_evidence_count + self.published_evidence_count
            != self.evidence_count
        ):
            raise ValueError("Jira import must account for routed and historical Evidence")
        if not self.pending_routes and self.planned_batches:
            raise ValueError("historical-only Jira import cannot plan model work")
        if self.evidence_ids is not None and (
            len(set(self.evidence_ids)) != self.evidence_count
            or len(self.evidence_ids) != self.evidence_count
        ):
            raise ValueError("Jira receipt requires exact unique Evidence membership")
        if self.historical_evidence_count and self.evidence_ids is None:
            raise ValueError("historical Jira imports require exact Evidence membership")
        if self.container_binding_count != self.evidence_count:
            raise ValueError("Jira trial import requires one Project binding per Evidence")
        if self.issue_binding_count != self.evidence_count:
            raise ValueError("Jira trial import requires one issue binding per Evidence")
        if self.binding_count != (
            self.container_binding_count
            + self.issue_binding_count
            + self.actor_binding_count
            + self.entity_binding_count
        ):
            raise ValueError("Jira trial import binding categories do not balance")
        return self


class TrialCanonicalImportReceiptV4(Contract):
    """Content-free GitHub import, exact grounding and readiness proof."""

    schema_version: Literal["trial-canonical-import-v4"] = "trial-canonical-import-v4"
    tenant_id: TenantId
    source_type: Literal["github"] = "github"
    source_instance_id: str
    connector_installation_id: str
    installation_generation: Annotated[int, Field(ge=1)]
    repository_ids: tuple[Annotated[int, Field(ge=1)], ...]
    required_compartments: tuple[str, ...]
    access_authority_digest: Sha256Hex
    evidence_count: Annotated[int, Field(ge=0)]
    object_count: Annotated[int, Field(ge=0)]
    binding_count: Annotated[int, Field(ge=0)]
    repository_binding_count: Annotated[int, Field(ge=0)]
    actor_binding_count: Annotated[int, Field(ge=0)]
    ready_routes: Annotated[int, Field(ge=0)]
    planned_batches: Annotated[int, Field(ge=0)]
    assimilation_batch_size: Annotated[int, Field(ge=1, le=100)]
    corpus_digest: Sha256Hex

    @model_validator(mode="after")
    def counts_are_coherent(self) -> "TrialCanonicalImportReceiptV4":
        if not self.repository_ids or self.repository_ids != tuple(
            sorted(set(self.repository_ids))
        ):
            raise ValueError("GitHub import Repository IDs must be unique and sorted")
        if self.required_compartments != tuple(sorted(set(self.required_compartments))):
            raise ValueError("GitHub import compartments must be unique and sorted")
        if self.repository_binding_count != self.evidence_count:
            raise ValueError("GitHub import requires one Repository binding per Evidence")
        if self.binding_count != self.repository_binding_count + self.actor_binding_count:
            raise ValueError("GitHub import binding categories do not balance")
        if self.ready_routes != self.evidence_count:
            raise ValueError("GitHub import requires one ready route per Evidence")
        if self.evidence_count == 0 and any(
            (
                self.object_count,
                self.binding_count,
                self.repository_binding_count,
                self.actor_binding_count,
                self.ready_routes,
                self.planned_batches,
            )
        ):
            raise ValueError("GitHub zero-work import requires every work count to be zero")
        expected_batches = (
            self.evidence_count + self.assimilation_batch_size - 1
        ) // self.assimilation_batch_size
        if self.planned_batches != expected_batches:
            raise ValueError("GitHub import planned batches do not match Evidence")
        return self


class CompanySourceImportReceiptV1(Contract):
    schema_version: Literal["company-source-import-v1"] = "company-source-import-v1"
    tenant_id: TenantId
    source_instance_ids: tuple[str, ...]
    input_digest: Sha256Hex
    evidence_ids: tuple[EvidenceId, ...]
    import_digests: tuple[Sha256Hex, ...]
    binding_count: Annotated[int, Field(ge=0)]
    evidence_count: Annotated[int, Field(ge=0)]
    metadata_observation_count: Annotated[int, Field(ge=0)] = Field(
        default=0, exclude_if=lambda value: value == 0
    )
    historical_evidence_count: Annotated[int, Field(ge=0)] = Field(
        default=0, exclude_if=lambda value: value == 0
    )
    published_evidence_count: Annotated[int, Field(ge=0)] = Field(
        default=0, exclude_if=lambda value: value == 0
    )
    assimilation_batch_size: Annotated[int, Field(ge=2, le=100)]
    corpus_digest: Sha256Hex

    @model_validator(mode="after")
    def exact_membership(self) -> "CompanySourceImportReceiptV1":
        if not self.evidence_count and (not self.metadata_observation_count or self.binding_count):
            raise ValueError("zero company Evidence requires explicit metadata-only observations")
        if len(set(self.evidence_ids)) != self.evidence_count:
            raise ValueError("company receipt requires exact unique Evidence membership")
        if len(self.evidence_ids) != self.evidence_count or not self.source_instance_ids:
            raise ValueError("company receipt has incomplete membership")
        if self.historical_evidence_count + self.published_evidence_count > self.evidence_count:
            raise ValueError("company historical count exceeds imported Evidence")
        return self


@dataclass
class _MutableSourceSummary:
    source_type: TrialSourceTypeV1
    source_instance_id: str
    observation_count: int = 0
    evidence_count: int = 0
    metadata_observation_count: int = 0
    evidence_characters: int = 0
    evidence_utf8_bytes: int = 0
    earliest_source_at: datetime | None = None
    latest_source_at: datetime | None = None


@dataclass(frozen=True)
class _ImportTask:
    observation: NormalizedObservationV1
    reference: SourceReferenceInput
    actor_reference: SourceReferenceInput | None
    claims: tuple[NativeIdentityClaim, ...]
    grounding_candidates: tuple[RunHandle, ...]


@dataclass(frozen=True)
class _ImportResult:
    observation: NormalizedObservationV1
    evidence: tuple[Evidence, ...]
    document_route_id: str | None
    container_object_id: ObjectId | None
    actor_object_id: ObjectId | None
    additional_document_route_ids: tuple[str, ...] = ()


def _digest(value: object) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def _github_access_authority_digest(
    authority: TrustedGitHubAuthorityV1, repository_ids: tuple[int, ...]
) -> str:
    authority = _validated_github_authority(authority)
    selected = {
        item.repository_id: tuple(sorted(item.access.required_compartments))
        for item in authority.accepted_repository_access
        if item.repository_id in repository_ids
    }
    if set(selected) != set(repository_ids):
        raise TrialSourceImportError(
            "current GitHub access does not cover every imported Repository"
        )
    installation = authority.installation
    return _digest(
        {
            "tenant_id": str(installation.tenant_id),
            "source_instance_id": str(installation.source_instance_id),
            "connector_installation_id": installation.connector_installation_id,
            "installation_generation": installation.installation_generation,
            "repositories": [
                {"repository_id": repository_id, "required_compartments": selected[repository_id]}
                for repository_id in repository_ids
            ],
        }
    )


def _validated_github_authority(
    authority: TrustedGitHubAuthorityV1,
) -> TrustedGitHubAuthorityV1:
    if type(authority) is not TrustedGitHubAuthorityV1:
        raise TrialSourceImportError("GitHub authority has an invalid runtime type")
    try:
        return TrustedGitHubAuthorityV1.model_validate(
            authority.model_dump(mode="python"), strict=True
        )
    except ValueError as error:
        raise TrialSourceImportError("GitHub authority is invalid") from error


def _command(kind: str, value: object) -> str:
    return f"source-trial-v1-{kind}-{_digest(value)[:32]}"


def _retain_import_receipt[ImportReceipt: Contract](
    path: Path, receipt: ImportReceipt
) -> ImportReceipt:
    """Keep immutable import-time proof after rechecking source/control/grounding now."""
    if path.exists():
        existing = type(receipt).model_validate_json(path.read_bytes())
        mutable = {"pending_routes", "planned_batches", "published_evidence_count"}
        previous = existing.model_dump(mode="json", exclude=mutable)
        current = receipt.model_dump(mode="json", exclude=mutable)
        if previous.get("evidence_ids") is None:
            current.pop("evidence_ids", None)
        if previous != current:
            raise TrialSourceImportError(
                "trial import receipt belongs to different verified inputs"
            )
        return existing
    _atomic_receipt(path, receipt)
    return receipt


def _atomic_receipt(path: Path, receipt: Contract) -> None:
    raw = (
        json.dumps(
            receipt.model_dump(mode="json"),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.parent.chmod(0o700)
    if path.exists():
        if path.read_bytes() != raw:
            raise TrialSourceImportError("trial import receipt path contains different bytes")
        return
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        path.chmod(0o600)
        directory = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _exact_receipt_bytes(path: Path, expected_digest: str, label: str) -> bytes:
    if len(expected_digest) != 64 or any(
        item not in "0123456789abcdef" for item in expected_digest
    ):
        raise TrialSourceImportError(f"{label} digest is not SHA-256")
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected_digest:
        raise TrialSourceImportError(f"{label} digest does not match")
    return raw


def _source_instant(value: NormalizedObservationV1) -> datetime:
    instant = value.source_updated_at or value.source_created_at
    if instant is None:
        raise TrialSourceImportError("trial observation has no source time")
    return instant


def _bounded_parallel_results(
    tasks: Iterable[_ImportTask],
    worker: Callable[[_ImportTask], _ImportResult],
    workers: int,
) -> Iterator[_ImportResult]:
    if workers == 1:
        for task in tasks:
            yield worker(task)
        return
    iterator = iter(tasks)
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="source-trial-import") as pool:
        pending: deque[Future[_ImportResult]] = deque()
        for _ in range(workers * 2):
            try:
                pending.append(pool.submit(worker, next(iterator)))
            except StopIteration:
                break
        while pending:
            yield pending.popleft().result()
            with suppress(StopIteration):
                pending.append(pool.submit(worker, next(iterator)))


class TrialSourceImporterV1:
    """Local-only canonical import; it never composes a model or Think worker."""

    def __init__(
        self,
        connect: ConnectionFactory,
        *,
        clock: Clock | None = None,
        after_stage: Callable[[str], None] | None = None,
    ) -> None:
        self._connect = connect
        self._clock = clock or SystemClock()
        self._after_stage = after_stage or (lambda _: None)

    def run(
        self,
        spools: tuple[TrialObservationSpool, ...],
        receipt_path: Path,
        *,
        limits: TrialImportLimitsV1 | None = None,
        grounding_catalog: TrialGroundingCatalogV1 | None = None,
    ) -> TrialCanonicalImportReceiptV2:
        selected = limits or TrialImportLimitsV1()
        catalog = grounding_catalog or TrialGroundingCatalogV1()
        ordered, inputs, tenant_id, summaries, expected_evidence = self._preflight(spools, selected)
        evidence = EvidenceLedger(self._connect, clock=self._clock)
        objects = ObjectRegistry(self._connect, evidence, clock=self._clock)
        principal = PrincipalContext(
            tenant_id=tenant_id,
            principal_id=PrincipalId("source-trial-importer"),
            policy_version=1,
        )
        access = AccessLabel(tenant_id=tenant_id)
        grounding_candidates = self._register_grounding_objects(
            ordered,
            tenant_id,
            evidence,
            objects,
            catalog,
        )
        corpus = hashlib.sha256()
        evidence_count = 0
        imported_ids: list[str] = []
        expected_document_routes: set[str] = set()
        cohort_candidates: dict[str, list[TrialCohortMemberV1]] = {}

        containers: set[ObjectId] = set()
        actors: set[ObjectId] = set()
        tasks = self._import_tasks(ordered, catalog, grounding_candidates)

        def worker(task: _ImportTask) -> _ImportResult:
            return self._import_one(task, access, principal, evidence, objects)

        for imported in _bounded_parallel_results(tasks, worker, selected.import_workers):
            value = imported.observation
            if imported.container_object_id is not None:
                containers.add(imported.container_object_id)
            if imported.actor_object_id is not None:
                actors.add(imported.actor_object_id)
            if imported.document_route_id is not None:
                expected_document_routes.add(imported.document_route_id)
            expected_document_routes.update(imported.additional_document_route_ids)
            for item in imported.evidence:
                corpus.update(item.stable_payload_digest.encode())
                evidence_count += 1
                imported_ids.append(str(item.evidence_id))
                candidates = cohort_candidates.setdefault(value.source_type, [])
                if len(candidates) < selected.cohort_size:
                    candidates.append(
                        TrialCohortMemberV1(
                            source_type=value.source_type,
                            evidence_id=item.evidence_id,
                            evidence_sequence=item.evidence_sequence,
                            source_updated_at=item.candidate.source_updated_at,
                        )
                    )
        if evidence_count != expected_evidence:
            raise TrialSourceImportError("canonical Evidence count differs from preflight")
        self._release_document_routes(tenant_id, expected_document_routes, evidence)
        (
            pending_routes,
            binding_count,
            container_binding_count,
            actor_binding_count,
            entity_binding_count,
            published_evidence_count,
        ) = self._audit_ready_import(tenant_id, tuple(imported_ids))
        cohort = self._cohort(cohort_candidates, selected.cohort_size)
        source_summaries = tuple(self._freeze_summary(item) for item in summaries.values())
        receipt = TrialCanonicalImportReceiptV2(
            tenant_id=tenant_id,
            inputs=inputs,
            observation_count=sum(item.observation_count for item in inputs),
            evidence_count=evidence_count,
            metadata_observation_count=sum(
                item.metadata_observation_count for item in source_summaries
            ),
            object_count=(
                len(containers) + len(actors) + len({item.token for item in grounding_candidates})
            ),
            binding_count=binding_count,
            container_binding_count=container_binding_count,
            actor_binding_count=actor_binding_count,
            entity_binding_count=entity_binding_count,
            grounding_catalog_digest=catalog.digest,
            released_document_routes=len(expected_document_routes),
            pending_routes=pending_routes,
            published_evidence_count=published_evidence_count,
            evidence_ids=tuple(EvidenceId(value) for value in imported_ids),
            planned_batches=(pending_routes + selected.assimilation_batch_size - 1)
            // selected.assimilation_batch_size,
            assimilation_batch_size=selected.assimilation_batch_size,
            evidence_characters=sum(item.evidence_characters for item in source_summaries),
            evidence_utf8_bytes=sum(item.evidence_utf8_bytes for item in source_summaries),
            trigger_token_upper_bound=sum(item.evidence_utf8_bytes for item in source_summaries),
            source_summaries=source_summaries,
            cohort=cohort,
            skip_accounting=tuple(
                sorted(
                    f"{manifest.source_type}:{item}"
                    for _, manifest in ordered
                    for item in manifest.skips
                )
            ),
            truncation_accounting=tuple(
                sorted(
                    f"{manifest.source_type}:{item}"
                    for _, manifest in ordered
                    for item in manifest.truncations
                )
            ),
            corpus_digest=corpus.hexdigest(),
        )
        return _retain_import_receipt(receipt_path, receipt)

    def _preflight(
        self,
        spools: tuple[TrialObservationSpool, ...],
        limits: TrialImportLimitsV1,
    ) -> tuple[
        tuple[tuple[TrialObservationSpool, TrialObservationSpoolManifestV1], ...],
        tuple[TrialSpoolInputV1, ...],
        TenantId,
        dict[str, _MutableSourceSummary],
        int,
    ]:
        if not spools:
            raise TrialSourceImportError("trial import requires at least one sealed spool")
        ordered = tuple(
            sorted(
                ((spool, spool.verified_manifest()) for spool in spools),
                key=lambda item: (
                    str(item[1].authority.source_instance_id),
                    item[1].capture_digest,
                ),
            )
        )
        if len({item[1].capture_digest for item in ordered}) != len(ordered):
            raise TrialSourceImportError("trial import contains a duplicate capture")
        tenants = {item[1].authority.tenant_id for item in ordered}
        if len(tenants) != 1:
            raise TrialSourceImportError("trial import cannot cross tenants")
        tenant_id = next(iter(tenants))
        observation_count = sum(item[1].record_count for item in ordered)
        if observation_count > limits.max_observations:
            raise TrialSourceImportError("trial observation bound exceeded")
        summaries: dict[str, _MutableSourceSummary] = {}
        evidence_count = 0
        for spool, manifest in ordered:
            if manifest.record_count == 0 or manifest.source_type not in {
                "slack",
                "notion",
                "fireflies",
                "web",
            }:
                raise TrialSourceImportError("trial spool is empty or has an unsupported source")
            source_key = str(manifest.authority.source_instance_id)
            summary = _MutableSourceSummary(manifest.source_type, source_key)
            if source_key in summaries:
                raise TrialSourceImportError("trial import repeats a source instance")
            summaries[source_key] = summary
            for value in spool.iter_verified():
                if value.source_type != manifest.source_type:
                    raise TrialSourceImportError("trial observation source does not match spool")
                if value.author_locator is not None:
                    self._actor_reference(value)
                instant = _source_instant(value)
                summary.observation_count += 1
                summary.earliest_source_at = (
                    instant
                    if summary.earliest_source_at is None
                    else min(summary.earliest_source_at, instant)
                )
                summary.latest_source_at = (
                    instant
                    if summary.latest_source_at is None
                    else max(summary.latest_source_at, instant)
                )
                access = AccessLabel(tenant_id=tenant_id)
                if isinstance(value.payload, SlackMessageObservationPayloadV1):
                    contents: tuple[str, ...] = (
                        adapt_trial_slack_evidence_v1(value, access).content,
                    )
                elif isinstance(value.payload, NotionDocumentObservationPayloadV1):
                    normalized = normalize_document(adapt_trial_notion_document_v1(value, access))
                    contents = tuple(section.content for section in normalized.sections)
                elif isinstance(value.payload, NotionDocumentObservationPayloadV2):
                    evidence = EvidenceLedger(self._connect, clock=self._clock)
                    normalized, prior = self._notion_revision(
                        value, access, evidence, self._connect
                    )
                    previous = {section.section_key: section.content_digest for section in prior}
                    contents = tuple(
                        section.content
                        for section in normalized.sections
                        if previous.get(section.section_key) != section.content_digest
                    )
                    if not contents:
                        summary.metadata_observation_count += 1
                elif isinstance(value.payload, FirefliesTranscriptObservationPayloadV1):
                    normalized = normalize_document(
                        adapt_trial_fireflies_transcript_v1(value, access)
                    )
                    contents = tuple(section.content for section in normalized.sections)
                elif isinstance(value.payload, WebDocumentObservationPayloadV1):
                    normalized = normalize_document(adapt_trial_web_document_v1(value, access))
                    contents = tuple(section.content for section in normalized.sections)
                else:
                    raise TrialSourceImportError("unsupported trial observation payload")
                summary.evidence_count += len(contents)
                summary.evidence_characters += sum(len(content) for content in contents)
                summary.evidence_utf8_bytes += sum(len(content.encode()) for content in contents)
                evidence_count += len(contents)
                if evidence_count > limits.max_evidence:
                    raise TrialSourceImportError("trial Evidence bound exceeded")
        inputs = tuple(
            TrialSpoolInputV1(
                source_type=manifest.source_type,
                source_instance_id=str(manifest.authority.source_instance_id),
                capture_digest=manifest.capture_digest,
                spool_digest=manifest.spool_digest,
                observation_count=manifest.record_count,
            )
            for _, manifest in ordered
        )
        return ordered, inputs, tenant_id, summaries, evidence_count

    def _register_grounding_objects(
        self,
        ordered: tuple[tuple[TrialObservationSpool, TrialObservationSpoolManifestV1], ...],
        tenant_id: TenantId,
        evidence: EvidenceLedger,
        objects: ObjectRegistry,
        catalog: TrialGroundingCatalogV1,
    ) -> tuple[RunHandle, ...]:
        registered_sources: set[str] = set()
        for spool, _manifest in ordered:
            for value in spool.iter_verified():
                descriptor = trial_source_descriptor_v1(value)
                source_key = str(descriptor.source_instance_id)
                if source_key not in registered_sources:
                    evidence.register_source(descriptor)
                    registered_sources.add(source_key)

        candidates: list[RunHandle] = []
        for ordinal, seed in enumerate(catalog.entities):
            mutation = objects.register(
                RegisterObjectRequest(
                    tenant_id=tenant_id,
                    kind=seed.kind,
                    canonical_name=seed.canonical_name,
                ),
                _command(
                    "register-catalog-entity",
                    [str(tenant_id), ordinal, seed.model_dump(mode="json")],
                ),
            )
            self._add_aliases(objects, tenant_id, mutation.object.object_id, seed.aliases)
            candidates.append(
                RunHandle(kind=HandleKind.OBJECT, token=str(mutation.object.object_id))
            )
        return tuple(candidates)

    @staticmethod
    def _add_aliases(
        objects: ObjectRegistry,
        tenant_id: TenantId,
        object_id: ObjectId,
        aliases: tuple[str, ...],
    ) -> None:
        for alias in aliases:
            objects.add_alias(
                AddAliasRequest(tenant_id=tenant_id, object_id=object_id, alias=alias),
                _command("add-trial-alias", [str(object_id), alias]),
            )

    def _import_tasks(
        self,
        ordered: tuple[tuple[TrialObservationSpool, TrialObservationSpoolManifestV1], ...],
        catalog: TrialGroundingCatalogV1,
        grounding_candidates: tuple[RunHandle, ...],
    ) -> Iterator[_ImportTask]:
        actor_labels = {item.author_locator: item for item in catalog.actor_labels}
        for spool, _manifest in ordered:
            for value in spool.iter_verified():
                reference = self._reference(value)
                actor_reference = (
                    None if value.author_locator is None else self._actor_reference(value)
                )
                claims = [
                    NativeIdentityClaim(
                        kind=ObjectKind(value.container_claim.object_kind),
                        canonical_name=value.container_claim.display_name,
                        source_reference=reference,
                    )
                ]
                if value.author_locator is not None and actor_reference is not None:
                    label = actor_labels.get(value.author_locator)
                    claims.append(
                        NativeIdentityClaim(
                            kind=ObjectKind.PERSON,
                            canonical_name=value.author_locator
                            if label is None
                            else label.canonical_name,
                            source_reference=actor_reference,
                            aliases=(
                                value.author_locator,
                                *(() if label is None else label.aliases),
                            ),
                            additional_references=(
                                SourceReferenceInput(
                                    source_instance_id=value.authority_assertion.source_instance_id,
                                    namespace="author",
                                    value=value.author_locator,
                                ),
                            ),
                        )
                    )
                yield _ImportTask(
                    value, reference, actor_reference, tuple(claims), grounding_candidates
                )

    def _import_one(
        self,
        task: _ImportTask,
        access: AccessLabel,
        principal: PrincipalContext,
        evidence: EvidenceLedger,
        objects: ObjectRegistry,
    ) -> _ImportResult:
        value = task.observation
        if isinstance(value.payload, NotionDocumentObservationPayloadV2):
            return self._import_notion_revision(task, access, principal)
        identity = observation_identity_digest_v1(value)
        if value.normalizer_version == "notion-offline-normalizer-v2":
            identity = hashlib.sha256(f"{identity}:{value.normalizer_version}".encode()).hexdigest()
        document_route_id: str | None = None
        imported: tuple[Evidence, ...]
        source_proof: EvidenceCandidate | NormalizedDocumentRevision
        if isinstance(value.payload, SlackMessageObservationPayloadV1):
            source_proof = adapt_trial_slack_evidence_v1(value, access)
            result = evidence.append(
                source_proof,
                _command("append-evidence", identity),
            )
            imported = (result.evidence,)
        elif isinstance(value.payload, NotionDocumentObservationPayloadV1):
            source_proof = normalize_document(adapt_trial_notion_document_v1(value, access))
            document = evidence.append_document_revision(
                source_proof,
                _command("append-document", identity),
            )
            imported = document.inserted_evidence
            document_route_id = document.route_event_id
        elif isinstance(value.payload, FirefliesTranscriptObservationPayloadV1):
            source_proof = normalize_document(adapt_trial_fireflies_transcript_v1(value, access))
            document = evidence.append_document_revision(
                source_proof,
                _command("append-document", identity),
            )
            imported = document.inserted_evidence
            document_route_id = document.route_event_id
        elif isinstance(value.payload, WebDocumentObservationPayloadV1):
            source_proof = normalize_document(adapt_trial_web_document_v1(value, access))
            document = evidence.append_document_revision(
                source_proof,
                _command("append-document", identity),
            )
            imported = document.inserted_evidence
            document_route_id = document.route_event_id
        else:
            raise TrialSourceImportError("unsupported trial observation payload")
        return self._admit_imported(
            task, principal, objects, imported, source_proof, document_route_id
        )

    def _admit_imported(
        self,
        task: _ImportTask,
        principal: PrincipalContext,
        objects: ObjectRegistry,
        imported: tuple[Evidence, ...],
        source_proof: EvidenceCandidate | NormalizedDocumentRevision,
        document_route_id: str | None,
    ) -> _ImportResult:
        value = task.observation
        self._after_stage("evidence_appended")
        container_id: ObjectId | None = None
        actor_id: ObjectId | None = None
        for item in imported:
            admitted = tuple(
                admit_native_identity(
                    objects,
                    item,
                    principal,
                    claim,
                    _command("native-identity-v1", [str(item.evidence_id), ordinal]),
                    source_proof=source_proof,
                ).object.object_id
                for ordinal, claim in enumerate(task.claims)
            )
            container_id = admitted[0]
            actor_id = admitted[1] if len(admitted) > 1 else None
            self._bind_all(item, task, principal, objects, container_id, actor_id)
        if container_id is None:
            if not isinstance(value.payload, NotionDocumentObservationPayloadV2):
                raise TrialSourceImportError(
                    "source observation produced no native identity Evidence"
                )
            # Metadata-only deletion/no-op updates do not invent proof for a new
            # Object. Reuse an already authorized source identity when available.
            known = objects.resolve_source_reference(
                value.authority_assertion.tenant_id, task.reference, principal
            )
            container_id = None if known is None else known.object_id
        return _ImportResult(value, imported, document_route_id, container_id, actor_id)

    @staticmethod
    def _notion_revision(
        value: NormalizedObservationV1,
        access: AccessLabel,
        evidence: EvidenceLedger,
        connect: ConnectionFactory,
    ) -> tuple[NormalizedDocumentRevision, tuple[PriorDocumentSection, ...]]:
        return TrialSourceImporterV1._document_revision(
            adapt_trial_notion_document_v2(value, access), evidence, connect
        )

    @staticmethod
    def _document_revision(
        occurrence: DocumentOccurrence,
        evidence: EvidenceLedger,
        connect: ConnectionFactory,
    ) -> tuple[NormalizedDocumentRevision, tuple[PriorDocumentSection, ...]]:
        with connect() as connection:
            # Replay normalization against the original predecessor, even when a
            # later source revision is already current. Immutable receipts must match.
            existing = connection.execute(
                "SELECT predecessor_revision_key FROM evidence.document_revisions "
                "WHERE tenant_id=%s AND source_instance_id=%s AND document_key=%s "
                "AND revision_key=%s",
                (
                    str(occurrence.tenant_id),
                    str(occurrence.source_instance_id),
                    occurrence.document_key,
                    occurrence.revision_key,
                ),
            ).fetchone()
            head = (
                None
                if existing is not None
                else connection.execute(
                    "SELECT current_revision_key FROM evidence.document_heads "
                    "WHERE tenant_id=%s AND source_instance_id=%s AND document_key=%s",
                    (
                        str(occurrence.tenant_id),
                        str(occurrence.source_instance_id),
                        occurrence.document_key,
                    ),
                ).fetchone()
            )
        predecessor = existing[0] if existing is not None else None if head is None else head[0]
        occurrence = occurrence.model_copy(update={"predecessor_revision_key": predecessor})
        prior = (
            ()
            if predecessor is None
            else evidence.prior_document_sections(
                occurrence.tenant_id,
                occurrence.source_instance_id,
                occurrence.document_key,
                predecessor,
            )
        )
        return normalize_document(occurrence, prior_sections=prior), prior

    def _import_notion_revision(
        self, task: _ImportTask, access: AccessLabel, principal: PrincipalContext
    ) -> _ImportResult:
        value = task.observation
        assert isinstance(value.payload, NotionDocumentObservationPayloadV2)
        tenant = value.authority_assertion.tenant_id
        source = value.authority_assertion.source_instance_id
        identity = _digest([observation_identity_digest_v1(value), value.normalizer_version])
        # New native head, explicit legacy supersession and native identity are one
        # page-local save. Existing stores retain their own locks/CAS/savepoints.
        with self._connect() as connection, connection.transaction():
            connection.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
                (f"trial-notion-page:{tenant}:{source}:{value.payload.page_id}",),
            )

            @contextmanager
            def borrowed() -> Iterator[Connection[Any]]:
                yield connection

            connect = cast(ConnectionFactory, borrowed)
            evidence = EvidenceLedger(connect, clock=self._clock)
            objects = ObjectRegistry(connect, evidence, clock=self._clock)
            normalized, _ = self._notion_revision(value, access, evidence, connect)
            document = evidence.append_document_revision(
                normalized, _command("append-notion-v2-document", identity)
            )
            extra_routes = []
            # Match the exact historical adapter key against its native revision
            # and source-trial ingest receipt, never a prefix/URL/title guess.
            # Document Evidence intentionally omits trial-only payload attributes.
            with connection.cursor(row_factory=dict_row) as cursor:
                legacy = cursor.execute(
                    "SELECT head.document_key,head.current_revision_key,head.is_active "
                    "FROM evidence.document_heads head WHERE head.tenant_id=%s "
                    "AND head.source_instance_id=%s AND head.document_key<>%s "
                    "AND EXISTS (SELECT 1 FROM evidence.document_revisions revision "
                    "JOIN evidence.document_ingest_receipts receipt "
                    "USING(tenant_id,source_instance_id,document_key,revision_key) "
                    "WHERE revision.tenant_id=head.tenant_id "
                    "AND revision.source_instance_id=head.source_instance_id "
                    "AND revision.document_key=head.document_key "
                    "AND receipt.command_id LIKE 'source-trial-v1-append-document-%%' "
                    "AND (head.document_key=('notion:' || %s || ':' || revision.revision_key) "
                    "OR head.document_key=('notion:' || %s || ':' || revision.revision_key "
                    "|| ':notion-offline-normalizer-v2'))) "
                    "ORDER BY head.document_key",
                    (
                        str(tenant),
                        str(source),
                        normalized.occurrence.document_key,
                        value.payload.page_id,
                        value.payload.page_id,
                    ),
                ).fetchall()
            for old in legacy:
                retired_key = f"trial-notion-v2-supersession:{value.provider_revision_id}"
                replay = connection.execute(
                    "SELECT 1 FROM evidence.document_revisions WHERE tenant_id=%s "
                    "AND source_instance_id=%s AND document_key=%s AND revision_key=%s",
                    (str(tenant), str(source), old["document_key"], retired_key),
                ).fetchone()
                if not old["is_active"] and replay is None:
                    continue
                retirement = normalized.occurrence.model_copy(
                    update={
                        "document_key": old["document_key"],
                        "revision_key": retired_key,
                        "is_deleted": True,
                        "blocks": (),
                        "attributes": (
                            *normalized.occurrence.attributes,
                            ("trial_document_transition", "legacy_identity_supersession"),
                        ),
                    }
                )
                retired, _ = self._document_revision(retirement, evidence, connect)
                receipt = evidence.append_document_revision(
                    retired, _command("supersede-notion-v1", [identity, old["document_key"]])
                )
                if receipt.route_event_id is not None:
                    extra_routes.append(receipt.route_event_id)
            self._after_stage("notion_legacy_superseded")
            result = self._admit_imported(
                task,
                principal,
                objects,
                document.inserted_evidence,
                normalized,
                document.route_event_id,
            )
            return _ImportResult(
                result.observation,
                result.evidence,
                result.document_route_id,
                result.container_object_id,
                result.actor_object_id,
                tuple(extra_routes),
            )

    @staticmethod
    def _reference(value: NormalizedObservationV1) -> SourceReferenceInput:
        return SourceReferenceInput(
            source_instance_id=value.authority_assertion.source_instance_id,
            namespace=value.container_claim.reference_namespace,
            value=value.container_claim.reference_value,
        )

    @staticmethod
    def _actor_reference(value: NormalizedObservationV1) -> SourceReferenceInput:
        locator = value.author_locator
        if locator is None:
            raise TrialSourceImportError("actor source reference requires an author locator")
        expected_prefix = f"{value.source_type}:user:"
        if not locator.startswith(expected_prefix) or not locator[len(expected_prefix) :]:
            raise TrialSourceImportError("trial author locator has an unsupported source shape")
        return SourceReferenceInput(
            source_instance_id=value.authority_assertion.source_instance_id,
            namespace=f"{value.source_type}.user.id",
            value=locator[len(expected_prefix) :],
        )

    @classmethod
    def _bind_all(
        cls,
        evidence: Evidence,
        task: _ImportTask,
        principal: PrincipalContext,
        objects: ObjectRegistry,
        container_object_id: ObjectId,
        actor_object_id: ObjectId | None,
    ) -> None:
        observation = task.observation
        name = observation.container_claim.display_name
        start = evidence.candidate.content.find(name)
        if start < 0:
            raise TrialSourceImportError("source-container name is absent from Evidence content")
        cls._bind_exact_source(
            evidence,
            observation,
            Mention(text=name, start=start, end=start + len(name)),
            task.reference,
            container_object_id,
            "trial-source-reference-v1",
            principal,
            objects,
        )
        reserved = [(start, start + len(name))]
        if task.actor_reference is not None and actor_object_id is not None:
            actor = observation.author_locator
            assert actor is not None
            actor_start = evidence.candidate.content.find(actor)
            if actor_start < 0:
                raise TrialSourceImportError("source actor is absent from Evidence content")
            cls._bind_exact_source(
                evidence,
                observation,
                Mention(text=actor, start=actor_start, end=actor_start + len(actor)),
                task.actor_reference,
                actor_object_id,
                "trial-actor-source-reference-v1",
                principal,
                objects,
            )
            reserved.append((actor_start, actor_start + len(actor)))
        if not task.grounding_candidates:
            return
        grounding = objects.ground(
            observation.authority_assertion.tenant_id,
            evidence.candidate.content,
            task.grounding_candidates,
        )
        for resolution in grounding.resolutions:
            if resolution.kind != ResolutionKind.RESOLVED or any(
                resolution.mention.start < end and start < resolution.mention.end
                for start, end in reserved
            ):
                continue
            object_id = ObjectId(resolution.object_handles[0].token)
            result = objects.bind(
                BindEvidenceRequest(
                    tenant_id=observation.authority_assertion.tenant_id,
                    evidence_id=evidence.evidence_id,
                    mention=resolution.mention,
                    resolver_version="trial-exact-catalog-v1",
                    principal=principal,
                ),
                _command(
                    "bind-catalog-entity",
                    [
                        str(evidence.evidence_id),
                        resolution.mention.start,
                        resolution.mention.end,
                        str(object_id),
                    ],
                ),
            )
            if result.binding.resolution_kind == ResolutionKind.UNRESOLVED:
                raise TrialSourceImportError("catalog binding unexpectedly became unresolved")

    @staticmethod
    def _bind_exact_source(
        evidence: Evidence,
        observation: NormalizedObservationV1,
        mention: Mention,
        reference: SourceReferenceInput,
        object_id: ObjectId,
        resolver_version: str,
        principal: PrincipalContext,
        objects: ObjectRegistry,
    ) -> None:
        result = objects.bind(
            BindEvidenceRequest(
                tenant_id=observation.authority_assertion.tenant_id,
                evidence_id=evidence.evidence_id,
                mention=mention,
                resolver_version=resolver_version,
                principal=principal,
                source_reference=reference,
            ),
            _command(
                "bind-evidence-source",
                [str(evidence.evidence_id), reference.namespace, reference.value],
            ),
        )
        if result.binding.resolution_kind != ResolutionKind.RESOLVED or tuple(
            map(str, result.binding.object_ids)
        ) != (str(object_id),):
            raise TrialSourceImportError("source-reference binding did not resolve exactly")

    def _release_document_routes(
        self,
        tenant_id: TenantId,
        expected: set[str],
        evidence: EvidenceLedger,
    ) -> None:
        if not expected:
            return
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT event_id FROM evidence.document_route_outbox "
                "WHERE tenant_id = %s AND event_id=ANY(%s::text[])",
                (str(tenant_id), sorted(expected)),
            ).fetchall()
        if {str(row[0]) for row in rows} != expected:
            raise TrialSourceImportError("database contains an unexpected document route")
        coordinator = DocumentRouteCoordinator(evidence, clock=self._clock)
        while coordinator.run_once(
            tenant_id, "source-trial-document-release", limit=100, event_ids=tuple(sorted(expected))
        ):
            pass

    def _audit_ready_import(
        self, tenant_id: TenantId, evidence_ids: tuple[str, ...]
    ) -> tuple[int, int, int, int, int, int]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT route.status,
                       count(binding.binding_id) FILTER (
                           WHERE decision.resolution_kind = 'resolved'
                             AND decision.resolver_version IN (
                                 'trial-source-reference-v1','trial-actor-source-reference-v1',
                                 'trial-exact-catalog-v1'
                             )
                       ) AS binding_count,
                       count(binding.binding_id) FILTER (
                           WHERE decision.resolution_kind = 'resolved'
                             AND decision.resolver_version = 'trial-source-reference-v1'
                       ) AS container_count,
                       count(binding.binding_id) FILTER (
                           WHERE decision.resolution_kind = 'resolved'
                             AND decision.resolver_version = 'trial-actor-source-reference-v1'
                       ) AS actor_count,
                       count(binding.binding_id) FILTER (
                           WHERE decision.resolution_kind = 'resolved'
                             AND decision.resolver_version = 'trial-exact-catalog-v1'
                       ) AS entity_count
                FROM evidence.route_outbox AS route
                LEFT JOIN objects.current_evidence_bindings AS binding
                  ON binding.tenant_id = route.tenant_id
                 AND binding.evidence_id = route.evidence_id
                LEFT JOIN objects.evidence_binding_decisions AS decision
                  ON decision.tenant_id = binding.tenant_id
                 AND decision.binding_id = binding.binding_id
                WHERE route.tenant_id = %s AND route.evidence_id = ANY(%s::text[])
                  AND route.reassessment_of_event_id IS NULL
                GROUP BY route.event_id, route.status
                """,
                (str(tenant_id), list(evidence_ids)),
            ).fetchall()
        if len(rows) != len(evidence_ids):
            raise TrialSourceImportError("canonical route count differs from imported Evidence")
        if any(
            row[0] not in {"pending", "published"} or int(row[2]) != 1 or int(row[1]) < 1
            for row in rows
        ):
            raise TrialSourceImportError(
                "trial Evidence is not pending with an exact source-container binding"
            )
        return (
            sum(row[0] == "pending" for row in rows),
            sum(int(row[1]) for row in rows),
            sum(int(row[2]) for row in rows),
            sum(int(row[3]) for row in rows),
            sum(int(row[4]) for row in rows),
            sum(row[0] == "published" for row in rows),
        )

    @staticmethod
    def _cohort(
        values: dict[str, list[TrialCohortMemberV1]], limit: int
    ) -> tuple[TrialCohortMemberV1, ...]:
        queues = {key: list(items) for key, items in sorted(values.items())}
        result: list[TrialCohortMemberV1] = []
        while len(result) < limit and any(queues.values()):
            for key in queues:
                if queues[key] and len(result) < limit:
                    result.append(queues[key].pop(0))
        return tuple(result)

    @staticmethod
    def _freeze_summary(value: _MutableSourceSummary) -> TrialSourceImportSummaryV1:
        if value.earliest_source_at is None or value.latest_source_at is None:
            raise TrialSourceImportError("trial source summary is empty")
        return TrialSourceImportSummaryV1(
            source_type=value.source_type,
            source_instance_id=value.source_instance_id,
            observation_count=value.observation_count,
            evidence_count=value.evidence_count,
            metadata_observation_count=value.metadata_observation_count,
            evidence_characters=value.evidence_characters,
            evidence_utf8_bytes=value.evidence_utf8_bytes,
            earliest_source_at=value.earliest_source_at,
            latest_source_at=value.latest_source_at,
        )


class TrialThinkControlsV1(Contract):
    schema_version: Literal["trial-think-controls-v1"] = "trial-think-controls-v1"
    understanding_contract: Literal["state-only-v1", "company-v1"] = "state-only-v1"
    execution_mode: Literal["native", "rebased"] = "native"
    assimilation_batch_size: Annotated[int, Field(ge=2, le=100)] = 10
    prefix_evidence_count: Annotated[int, Field(ge=1)] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    packing_character_limit: Annotated[int, Field(ge=1)] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    rendered_prompt_character_limit: Annotated[int, Field(ge=1, le=300_000)] = 60_000
    maximum_stage_batches: Annotated[int, Field(ge=1)] | None = None
    semantic_config: SemanticExecutionConfig = SemanticExecutionConfig(
        prompt_version=STATE_ONLY_PROMPT_VERSION,
        protocol_version=STATE_ONLY_PROTOCOL_VERSION,
    )

    @model_validator(mode="after")
    def uses_supported_state_only_contract(self) -> "TrialThinkControlsV1":
        if (
            self.packing_character_limit is not None
            and self.packing_character_limit > self.semantic_config.bootstrap_max_characters
        ):
            raise ValueError("packing limit cannot exceed the live bootstrap budget")
        versions = (
            self.semantic_config.prompt_version,
            self.semantic_config.protocol_version,
        )
        if versions not in _READABLE_TRIAL_THINK_CONTRACTS:
            raise ValueError("trial Think must use a supported State-only prompt and protocol")
        if self.understanding_contract == "company-v1" and (
            self.semantic_config.protocol_version != INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION
        ):
            raise ValueError("company understanding requires the native conversation protocol")
        if self.execution_mode == "rebased" and self.understanding_contract != "company-v1":
            raise ValueError("rebased mode requires company understanding")
        return self


class TrialThinkBatchPlanV1(Contract):
    ordinal: Annotated[int, Field(ge=1)]
    route_event_ids: tuple[str, ...]
    evidence_ids: tuple[EvidenceId, ...]
    trigger_characters: Annotated[int, Field(ge=1)]
    trigger_utf8_bytes: Annotated[int, Field(ge=1)]

    @model_validator(mode="after")
    def exact_nonempty_membership(self) -> "TrialThinkBatchPlanV1":
        if not self.route_event_ids or len(self.route_event_ids) != len(self.evidence_ids):
            raise ValueError("trial Think batch requires matching route and Evidence IDs")
        if len(set(self.route_event_ids)) != len(self.route_event_ids) or len(
            set(self.evidence_ids)
        ) != len(self.evidence_ids):
            raise ValueError("trial Think batch members must be unique")
        return self


class TrialThinkBatchPlanV2(TrialThinkBatchPlanV1):
    mandatory_context_characters: Annotated[int, Field(ge=1)]


class _TrialThinkPreflightBase(Contract):
    tenant_id: TenantId
    corpus_digest: Sha256Hex
    import_receipt_digest: Sha256Hex
    evidence_count: Annotated[int, Field(ge=1)]
    binding_count: Annotated[int, Field(ge=1)]
    pending_route_count: Annotated[int, Field(ge=1)]
    controls: TrialThinkControlsV1
    batches: tuple[TrialThinkBatchPlanV1, ...]
    maximum_physical_calls_per_batch: Annotated[int, Field(ge=1)]
    physical_call_ceiling: Annotated[int, Field(ge=1)]
    maximum_rendered_prompt_characters: Annotated[int, Field(ge=1)]
    estimated_input_token_ceiling: Annotated[int, Field(ge=1)]
    membership_digest: Sha256Hex

    @model_validator(mode="after")
    def complete_plan(self) -> "_TrialThinkPreflightBase":
        members = tuple(item for batch in self.batches for item in batch.evidence_ids)
        routes = tuple(item for batch in self.batches for item in batch.route_event_ids)
        if not self.batches or len(members) != self.evidence_count:
            raise ValueError("trial Think plan must cover every Evidence exactly once")
        if len(set(members)) != len(members) or len(set(routes)) != len(routes):
            raise ValueError("trial Think plan contains duplicate members")
        if (
            self.pending_route_count != self.evidence_count
            or self.binding_count < self.evidence_count
        ):
            raise ValueError("trial Think requires complete pending-route and binding coverage")
        if tuple(item.ordinal for item in self.batches) != tuple(range(1, len(self.batches) + 1)):
            raise ValueError("trial Think batch ordinals must be contiguous")
        if self.physical_call_ceiling != len(self.batches) * self.maximum_physical_calls_per_batch:
            raise ValueError("trial Think physical-call ceiling does not match the batch plan")
        return self


class TrialThinkPreflightV1(_TrialThinkPreflightBase):
    schema_version: Literal["trial-think-preflight-v1"] = "trial-think-preflight-v1"


class TrialThinkPreflightV2(_TrialThinkPreflightBase):
    schema_version: Literal["trial-think-preflight-v2"] = "trial-think-preflight-v2"
    batches: tuple[TrialThinkBatchPlanV2, ...]


class TrialThinkNoWorkReceiptV1(Contract):
    """Verified metadata-only or already routed inputs need no model allowance."""

    schema_version: Literal["trial-think-no-work-v1"] = "trial-think-no-work-v1"
    tenant_id: TenantId
    corpus_digest: Sha256Hex
    import_receipt_digest: Sha256Hex
    historical_evidence_count: Annotated[int, Field(ge=0)] = Field(
        default=0, exclude_if=lambda value: value == 0
    )
    published_evidence_count: Annotated[int, Field(ge=0)] = Field(
        default=0, exclude_if=lambda value: value == 0
    )
    metadata_observation_count: Annotated[int, Field(ge=0)] = Field(
        default=0, exclude_if=lambda value: value == 0
    )
    pending_route_count: Literal[0] = 0
    physical_call_ceiling: Literal[0] = 0
    physical_calls: Literal[0] = 0
    model_calls_external: Literal[0] = 0
    completed_batches: Literal[0] = 0
    batches: tuple[()] = ()
    reason: Literal[
        "historical_evidence_only", "already_published", "no_pending_routes", "metadata_only"
    ]

    @model_validator(mode="after")
    def accounted_no_work(self) -> "TrialThinkNoWorkReceiptV1":
        if (
            self.historical_evidence_count
            + self.published_evidence_count
            + self.metadata_observation_count
            < 1
        ):
            raise ValueError("no-work receipt requires preserved Evidence or metadata observations")
        if self.reason == "metadata_only" and (
            not self.metadata_observation_count
            or self.historical_evidence_count
            or self.published_evidence_count
        ):
            raise ValueError("metadata-only work cannot claim historical/published Evidence")
        return self


class TrialThinkPreflightV3(_TrialThinkPreflightBase):
    schema_version: Literal["trial-think-preflight-v3"] = "trial-think-preflight-v3"
    source_type: Literal["github"] = "github"
    batches: tuple[TrialThinkBatchPlanV2, ...]
    source_instance_id: str
    repository_ids: tuple[Annotated[int, Field(ge=1)], ...]
    principal_compartments: tuple[str, ...]
    access_authority_digest: Sha256Hex

    @model_validator(mode="after")
    def access_scope_is_canonical(self) -> "TrialThinkPreflightV3":
        if self.repository_ids != tuple(sorted(set(self.repository_ids))):
            raise ValueError("GitHub Think Repository IDs must be unique and sorted")
        if self.principal_compartments != tuple(sorted(set(self.principal_compartments))):
            raise ValueError("GitHub Think compartments must be unique and sorted")
        return self


def _read_think_preflight(
    path: Path, expected_digest: str, *, github_authority: TrustedGitHubAuthorityV1 | None = None
) -> TrialThinkPreflightV2 | TrialThinkPreflightV3 | TrialThinkNoWorkReceiptV1:
    raw = _exact_receipt_bytes(path, expected_digest, "Think preflight receipt")
    value = json.loads(raw)
    if isinstance(value, dict) and value.get("schema_version") == "trial-think-no-work-v1":
        return TrialThinkNoWorkReceiptV1.model_validate_json(raw)
    return _validated_think_plan(raw, github_authority=github_authority, operation="Think")


class TrialThinkCallReceiptV1(Contract):
    ordinal: Annotated[int, Field(ge=1)]
    semantic_run_id: str
    semantic_phase: str
    semantic_request_characters: Annotated[int, Field(ge=1)]
    rendered_prompt_characters: Annotated[int, Field(ge=1)]
    response_schema_characters: Annotated[int, Field(ge=0)] = 0
    effective_input_characters: Annotated[int, Field(ge=0)] = 0
    estimated_input_tokens: Annotated[int, Field(ge=1)]
    estimated_output_tokens: Annotated[int, Field(ge=0)]
    token_counts_are_estimates: bool = True
    reported_input_tokens: Annotated[int, Field(ge=0)] | None = None
    reported_cached_input_tokens: Annotated[int, Field(ge=0)] | None = None
    reported_output_tokens: Annotated[int, Field(ge=0)] | None = None
    reported_reasoning_output_tokens: Annotated[int, Field(ge=0)] | None = None
    succeeded: bool
    response_kind: str | None = None
    error_type: str | None = None
    failure_category: str | None = None


class TrialScriptedThinkReceiptV1(Contract):
    schema_version: Literal["trial-scripted-think-receipt-v1"] = "trial-scripted-think-receipt-v1"
    tenant_id: TenantId
    corpus_digest: Sha256Hex
    preflight_digest: Sha256Hex
    requested_batch_limit: Annotated[int, Field(ge=1)]
    attempted_batches: Annotated[int, Field(ge=0)]
    completed_batches: Annotated[int, Field(ge=0)]
    retryable_batches: Annotated[int, Field(ge=0)]
    failed_batches: Annotated[int, Field(ge=0)]
    physical_calls: Annotated[int, Field(ge=0)]
    processed_batch_ids: tuple[str, ...]
    remaining_planned_batches: Annotated[int, Field(ge=0)]
    calls: tuple[TrialThinkCallReceiptV1, ...]
    provider_kind: Literal["provider-free-no-change-v1"] = "provider-free-no-change-v1"
    model_calls_external: Literal[0] = 0
    state_effect_count: Literal[0] = 0

    @model_validator(mode="after")
    def exact_accounting(self) -> "TrialScriptedThinkReceiptV1":
        if self.attempted_batches != (
            self.completed_batches + self.retryable_batches + self.failed_batches
        ):
            raise ValueError("trial scripted batch accounting does not balance")
        if self.physical_calls != len(self.calls):
            raise ValueError("trial scripted call accounting does not balance")
        if len(self.processed_batch_ids) != self.attempted_batches:
            raise ValueError("trial scripted batch IDs do not match attempts")
        return self


class TrialLiveThinkReceiptV1(Contract):
    schema_version: Literal["trial-live-think-receipt-v1"] = "trial-live-think-receipt-v1"
    tenant_id: TenantId
    corpus_digest: Sha256Hex
    preflight_digest: Sha256Hex
    data_egress_acknowledged: Literal[True]
    maximum_batches: Literal[1] = 1
    maximum_physical_calls: Literal[5] = 5
    attempted_batches: Annotated[int, Field(ge=0, le=1)]
    completed_batches: Annotated[int, Field(ge=0, le=1)]
    retryable_batches: Annotated[int, Field(ge=0, le=1)]
    failed_batches: Annotated[int, Field(ge=0, le=1)]
    physical_calls: Annotated[int, Field(ge=0, le=5)]
    processed_batch_ids: tuple[str, ...]
    remaining_planned_batches: Annotated[int, Field(ge=0)]
    calls: tuple[TrialThinkCallReceiptV1, ...]
    provider_kind: Literal["codex-cli-v1"] = "codex-cli-v1"
    model: str
    reasoning_effort: str
    model_calls_external: Annotated[int, Field(ge=0, le=5)]
    state_effect_count: Annotated[int, Field(ge=0)]

    @model_validator(mode="after")
    def exact_accounting(self) -> "TrialLiveThinkReceiptV1":
        if self.attempted_batches != (
            self.completed_batches + self.retryable_batches + self.failed_batches
        ):
            raise ValueError("trial live batch accounting does not balance")
        if self.physical_calls != len(self.calls):
            raise ValueError("trial live call accounting does not balance")
        if self.model_calls_external != self.physical_calls:
            raise ValueError("trial live external-call accounting does not balance")
        if len(self.processed_batch_ids) != self.attempted_batches:
            raise ValueError("trial live batch IDs do not match attempts")
        return self


class TrialThinkFailureReceiptV1(Contract):
    schema_version: Literal["trial-think-failure-v1"] = "trial-think-failure-v1"
    tenant_id: TenantId
    preflight_digest: Sha256Hex
    batch_ordinal: int
    route_event_ids: tuple[str, ...]
    evidence_ids: tuple[EvidenceId, ...]
    error_type: str
    calls: tuple[TrialThinkCallReceiptV1, ...]


class TrialLiveThinkReceiptV2(Contract):
    schema_version: Literal["trial-live-think-receipt-v2"] = "trial-live-think-receipt-v2"
    tenant_id: TenantId
    corpus_digest: Sha256Hex
    preflight_digest: Sha256Hex
    data_egress_acknowledged: Literal[True]
    acknowledged_physical_call_ceiling: Annotated[int, Field(ge=1)]
    requested_batch_limit: Annotated[int, Field(ge=1)] | None
    maximum_physical_calls: Annotated[int, Field(ge=1)]
    attempted_batches: Annotated[int, Field(ge=0)]
    completed_batches: Annotated[int, Field(ge=0)]
    # None means an old receipt did not distinguish semantic coverage.
    semantic_successful_batches: Annotated[int, Field(ge=0)] | None = None
    abstained_batches: Annotated[int, Field(ge=0)] | None = None
    partial_batches: Annotated[int, Field(ge=0)] | None = None
    retryable_batches: Annotated[int, Field(ge=0)]
    failed_batches: Annotated[int, Field(ge=0)]
    cumulative_reserved_calls: Annotated[int, Field(ge=0)] | None = None
    physical_calls: Annotated[int, Field(ge=0)]
    processed_batch_ids: tuple[str, ...]
    remaining_planned_batches: Annotated[int, Field(ge=0)]
    calls: tuple[TrialThinkCallReceiptV1, ...]
    provider_kind: Literal["codex-cli-v1"] = "codex-cli-v1"
    model: str
    reasoning_effort: str
    model_calls_external: Annotated[int, Field(ge=0)]
    state_effect_count: Annotated[int, Field(ge=0)]
    # Derived from published State/Goal operations, not a model no-change judgment.
    # None distinguishes historical receipts that did not include this audit.
    uncited_evidence_ids: tuple[EvidenceId, ...] | None = None

    @model_validator(mode="after")
    def exact_accounting(self) -> "TrialLiveThinkReceiptV2":
        if (self.semantic_successful_batches is None) != (self.abstained_batches is None):
            raise ValueError("semantic coverage counts must be supplied together")
        if self.semantic_successful_batches is not None and (
            self.semantic_successful_batches
            + (self.abstained_batches or 0)
            + (self.partial_batches or 0)
            != self.completed_batches
        ):
            raise ValueError("semantic coverage does not balance with completed executions")
        if self.attempted_batches != (
            self.completed_batches + self.retryable_batches + self.failed_batches
        ):
            raise ValueError("trial live batch accounting does not balance")
        if self.physical_calls != len(self.calls) or self.model_calls_external != len(self.calls):
            raise ValueError("trial live call accounting does not balance")
        if len(self.processed_batch_ids) != self.attempted_batches:
            raise ValueError("trial live batch IDs do not match attempts")
        if (
            self.cumulative_reserved_calls is not None
            and self.cumulative_reserved_calls > self.acknowledged_physical_call_ceiling
        ):
            raise ValueError("cumulative reservations exceed the approved preflight ceiling")
        if self.acknowledged_physical_call_ceiling < self.maximum_physical_calls:
            raise ValueError("trial live physical-call acknowledgment is below this run's maximum")
        return self


class TrialThinkPlannerV1:
    """Freeze the currently pending, exactly grounded trial corpus without claiming work."""

    def __init__(self, connect: ConnectionFactory) -> None:
        self._connect = connect

    def freeze(
        self,
        import_receipt_path: Path,
        import_receipt_digest: str,
        controls: TrialThinkControlsV1,
        receipt_path: Path,
        *,
        github_authority: TrustedGitHubAuthorityV1 | None = None,
    ) -> TrialThinkPreflightV2 | TrialThinkPreflightV3 | TrialThinkNoWorkReceiptV1:
        receipt_bytes = _exact_receipt_bytes(
            import_receipt_path,
            import_receipt_digest,
            "import receipt",
        )
        receipt_value = json.loads(receipt_bytes)
        if not isinstance(receipt_value, dict):
            raise TrialSourceImportError("trial import receipt must be a JSON object")
        schema_version = receipt_value.get("schema_version")
        if schema_version == "trial-canonical-import-v1":
            imported: (
                _TrialCanonicalImportReceiptBase
                | TrialCanonicalImportReceiptV3
                | TrialCanonicalImportReceiptV4
                | CompanySourceImportReceiptV1
            ) = TrialCanonicalImportReceiptV1.model_validate_json(receipt_bytes)
        elif schema_version == "trial-canonical-import-v2":
            imported = TrialCanonicalImportReceiptV2.model_validate_json(receipt_bytes)
        elif schema_version == "trial-canonical-import-v3":
            imported = TrialCanonicalImportReceiptV3.model_validate_json(receipt_bytes)
        elif schema_version == "trial-canonical-import-v4":
            imported = TrialCanonicalImportReceiptV4.model_validate_json(receipt_bytes)
        elif schema_version == "company-source-import-v1":
            imported = CompanySourceImportReceiptV1.model_validate_json(receipt_bytes)
        else:
            raise TrialSourceImportError("trial import receipt version is unsupported")
        if controls.assimilation_batch_size != imported.assimilation_batch_size:
            raise TrialSourceImportError("Think and import batch sizes differ")
        historical_count = (
            imported.historical_evidence_count
            if isinstance(imported, (TrialCanonicalImportReceiptV3, CompanySourceImportReceiptV1))
            else 0
        )
        expected_routes = imported.evidence_count - historical_count
        if (
            controls.prefix_evidence_count is not None
            and controls.prefix_evidence_count > expected_routes
        ):
            raise TrialSourceImportError("Think prefix exceeds the imported Evidence count")
        source_instance_id = (
            imported.source_instance_id
            if isinstance(imported, (TrialCanonicalImportReceiptV3, TrialCanonicalImportReceiptV4))
            else None
        )
        is_jira = isinstance(imported, TrialCanonicalImportReceiptV3)
        is_github = isinstance(imported, TrialCanonicalImportReceiptV4)
        is_company = isinstance(imported, CompanySourceImportReceiptV1)
        if isinstance(imported, TrialCanonicalImportReceiptV4):
            if imported.evidence_count == 0:
                raise TrialSourceImportError("zero-work import cannot activate Think")
            if github_authority is None:
                raise TrialSourceImportError(
                    "GitHub Think requires current GitHub access authority"
                )
            installation = github_authority.installation
            if (
                installation.source_instance_id != imported.source_instance_id
                or installation.connector_installation_id != imported.connector_installation_id
                or installation.installation_generation != imported.installation_generation
                or _github_access_authority_digest(github_authority, imported.repository_ids)
                != imported.access_authority_digest
            ):
                raise TrialSourceImportError(
                    "GitHub Think current GitHub access does not match import"
                )
        fallback_id = controls.semantic_config.company_state_owner_object_id
        if controls.understanding_contract == "company-v1" and fallback_id is None:
            raise TrialSourceImportError("company Think requires a company State owner Object")
        exact_ids = (
            None
            if isinstance(imported, TrialCanonicalImportReceiptV4)
            else (
                list(map(str, imported.evidence_ids)) if imported.evidence_ids is not None else None
            )
        )
        with self._connect() as connection:
            if exact_ids is None:
                legacy_sources = (
                    [imported.source_instance_id]
                    if isinstance(imported, TrialCanonicalImportReceiptV3)
                    else [
                        item.source_instance_id
                        for item in cast(_TrialCanonicalImportReceiptBase, imported).inputs
                    ]
                )
                inventory = connection.execute(
                    "SELECT evidence_id FROM evidence.items WHERE tenant_id=%s "
                    "AND source_instance_id=ANY(%s) ORDER BY evidence_id",
                    (str(imported.tenant_id), legacy_sources),
                ).fetchall()
                if len(inventory) != imported.evidence_count:
                    raise TrialSourceImportError(
                        "legacy import receipt lacks exact membership after source inventory changed"
                    )
                exact_ids = [str(row[0]) for row in inventory]
            statuses = connection.execute(
                "SELECT item.evidence_id,route.event_id,route.status, "
                "item.historical_no_semantic_route,item.revision_order, "
                "head.current_head_evidence_id,head.current_head_revision_order "
                "FROM evidence.items item JOIN evidence.source_items head "
                "ON head.tenant_id=item.tenant_id "
                "AND head.source_instance_id=item.source_instance_id "
                "AND head.source_item_key=item.source_item_key "
                "LEFT JOIN evidence.route_outbox route ON route.tenant_id=item.tenant_id "
                "AND route.evidence_id=item.evidence_id AND route.reassessment_of_event_id IS NULL "
                "WHERE item.tenant_id=%s AND item.evidence_id=ANY(%s)",
                (str(imported.tenant_id), exact_ids),
            ).fetchall()
            if len(statuses) != imported.evidence_count:
                raise TrialSourceImportError("import readiness lost exact Evidence membership")
            current_historical = current_published = current_pending = 0
            for identity, event, status, suppressed, order, head, head_order in statuses:
                if event is None:
                    if not (
                        suppressed
                        and order is not None
                        and head != identity
                        and head_order is not None
                        and head_order > order
                    ):
                        raise TrialSourceImportError("current Evidence lost its required route")
                    current_historical += 1
                elif status == "published":
                    current_published += 1
                elif status == "pending":
                    current_pending += 1
                else:
                    raise TrialSourceImportError("import route is neither pending nor published")
            if current_historical != historical_count:
                raise TrialSourceImportError("historical import suppression no longer matches")
            expected_routes = current_pending
            published_count = current_published
            if fallback_id is not None:
                owner = connection.execute(
                    "SELECT object_kind FROM objects.objects WHERE tenant_id=%s AND object_id=%s",
                    (str(imported.tenant_id), str(fallback_id)),
                ).fetchone()
                if owner is None or owner[0] != ObjectKind.ORGANIZATION.value:
                    raise TrialSourceImportError(
                        "company State owner must be an existing organization in this tenant"
                    )
            rows = connection.execute(
                """
                SELECT route.event_id,
                       route.evidence_id,
                       item.content,
                       item.source_locator,
                       item.source_instance_id,
                       item.source_descriptor_version,
                       descriptor.source_type,
                       descriptor.semantic_role,
                       descriptor.authority_notes,
                       descriptor.freshness_notes,
                       ARRAY(
                           SELECT DISTINCT binding_object.object_id
                           FROM objects.current_evidence_bindings AS current_binding
                           JOIN objects.evidence_binding_decisions AS binding_decision
                             ON binding_decision.tenant_id = current_binding.tenant_id
                            AND binding_decision.binding_id = current_binding.binding_id
                           JOIN objects.evidence_binding_objects AS binding_object
                             ON binding_object.tenant_id = binding_decision.tenant_id
                            AND binding_object.binding_id = binding_decision.binding_id
                           WHERE current_binding.tenant_id = route.tenant_id
                             AND current_binding.evidence_id = route.evidence_id
                             AND binding_decision.resolution_kind = 'resolved'
                           ORDER BY binding_object.object_id
                       ) AS object_ids,
                       COALESCE((
                           SELECT sum(
                               length(binding_decision.mention_text)
                               + 64
                               + 40 * (
                                   SELECT count(*)
                                   FROM objects.evidence_binding_objects AS reference_object
                                   WHERE reference_object.tenant_id = binding_decision.tenant_id
                                     AND reference_object.binding_id = binding_decision.binding_id
                               )
                           )
                           FROM objects.current_evidence_bindings AS reference_binding
                           JOIN objects.evidence_binding_decisions AS binding_decision
                             ON binding_decision.tenant_id = reference_binding.tenant_id
                            AND binding_decision.binding_id = reference_binding.binding_id
                           WHERE reference_binding.tenant_id = route.tenant_id
                             AND reference_binding.evidence_id = route.evidence_id
                             AND binding_decision.resolution_kind = 'resolved'
                       ), 0) AS reference_cost
                FROM evidence.route_outbox AS route
                JOIN evidence.items AS item
                  ON item.tenant_id = route.tenant_id
                 AND item.evidence_id = route.evidence_id
                JOIN evidence.source_descriptors AS descriptor
                  ON descriptor.tenant_id = item.tenant_id
                 AND descriptor.source_instance_id = item.source_instance_id
                 AND descriptor.descriptor_version = item.source_descriptor_version
                WHERE route.tenant_id = %s
                  AND (%s::text IS NULL OR item.source_instance_id = %s)
                  AND (%s::text[] IS NULL OR item.evidence_id = ANY(%s::text[]))
                  AND route.status = 'pending'
                  AND route.reassessment_of_event_id IS NULL
                  AND route.semantic_route = 'assimilate'
                  AND (
                    (
                      NOT %s
                      AND route.route_readiness_policy IS NULL
                    )
                    OR
                    (
                      %s
                      AND route.route_readiness_policy = 'source_ingestion_v1'
                      AND EXISTS (
                        SELECT 1
                        FROM evidence.route_readiness AS github_readiness
                        WHERE github_readiness.tenant_id = route.tenant_id
                          AND github_readiness.route_event_id = route.event_id
                          AND github_readiness.readiness_policy = 'source_ingestion_v1'
                          AND github_readiness.current_decision = 'READY_FOR_THINK'
                      )
                    )
                  )
                  AND (
                    (
                      NOT %s
                      AND EXISTS (
                        SELECT 1
                        FROM objects.current_evidence_bindings AS required_binding
                        JOIN objects.evidence_binding_decisions AS required_decision
                          ON required_decision.tenant_id = required_binding.tenant_id
                         AND required_decision.binding_id = required_binding.binding_id
                        WHERE required_binding.tenant_id = route.tenant_id
                          AND required_binding.evidence_id = route.evidence_id
                          AND required_decision.resolution_kind = 'resolved'
                          AND required_decision.resolver_version = 'trial-source-reference-v1'
                      )
                    )
                    OR
                    (
                      %s
                      AND EXISTS (
                        SELECT 1
                        FROM objects.current_evidence_bindings AS project_binding
                        JOIN objects.evidence_binding_decisions AS project_decision
                          ON project_decision.tenant_id = project_binding.tenant_id
                         AND project_decision.binding_id = project_binding.binding_id
                        WHERE project_binding.tenant_id = route.tenant_id
                          AND project_binding.evidence_id = route.evidence_id
                          AND project_decision.resolution_kind = 'resolved'
                          AND project_decision.resolver_version =
                              'trial-jira-project-source-reference-v1'
                      )
                      AND EXISTS (
                        SELECT 1
                        FROM objects.current_evidence_bindings AS issue_binding
                        JOIN objects.evidence_binding_decisions AS issue_decision
                          ON issue_decision.tenant_id = issue_binding.tenant_id
                         AND issue_decision.binding_id = issue_binding.binding_id
                        WHERE issue_binding.tenant_id = route.tenant_id
                          AND issue_binding.evidence_id = route.evidence_id
                          AND issue_decision.resolution_kind = 'resolved'
                          AND issue_decision.resolver_version =
                              'trial-jira-issue-source-reference-v1'
                      )
                    )
                    OR
                    (
                      %s
                      AND EXISTS (
                        SELECT 1
                        FROM objects.current_evidence_bindings AS repository_binding
                        JOIN objects.evidence_binding_decisions AS repository_decision
                          ON repository_decision.tenant_id = repository_binding.tenant_id
                         AND repository_decision.binding_id = repository_binding.binding_id
                        WHERE repository_binding.tenant_id = route.tenant_id
                          AND repository_binding.evidence_id = route.evidence_id
                          AND repository_decision.resolution_kind = 'resolved'
                          AND repository_decision.resolver_version =
                              'trial-github-repository-source-reference-v1'
                      )
                    )
                  )
                ORDER BY route.created_at, route.event_id
                """,
                (
                    str(imported.tenant_id),
                    source_instance_id,
                    source_instance_id,
                    exact_ids,
                    exact_ids,
                    is_github,
                    is_github,
                    is_jira or is_github,
                    is_jira or is_company,
                    is_github,
                ),
            ).fetchall()
            object_rows = connection.execute(
                """
                SELECT object.object_id,
                       length(object.canonical_name)
                         + length(object.object_kind)
                         + COALESCE(sum(length(alias.alias)), 0) AS character_cost
                FROM objects.objects AS object
                LEFT JOIN objects.object_aliases AS alias
                  ON alias.tenant_id = object.tenant_id
                 AND alias.object_id = object.object_id
                WHERE object.tenant_id = %s
                GROUP BY object.object_id, object.canonical_name, object.object_kind
                """,
                (str(imported.tenant_id),),
            ).fetchall()
        if len(rows) != expected_routes:
            raise TrialSourceImportError("Think preflight does not cover the imported Evidence")
        if not rows:
            no_work = TrialThinkNoWorkReceiptV1(
                tenant_id=imported.tenant_id,
                corpus_digest=imported.corpus_digest,
                import_receipt_digest=import_receipt_digest,
                historical_evidence_count=historical_count,
                published_evidence_count=published_count,
                metadata_observation_count=getattr(imported, "metadata_observation_count", 0),
                reason=(
                    "metadata_only"
                    if not imported.evidence_count
                    else "historical_evidence_only"
                    if historical_count and not published_count
                    else "already_published"
                    if published_count and not historical_count
                    else "no_pending_routes"
                ),
            )
            _atomic_receipt(receipt_path, no_work)
            return no_work
        if (
            isinstance(imported, CompanySourceImportReceiptV1)
            and len(imported.source_instance_ids) > 1
        ):
            source_queues: dict[str, deque[Any]] = {}
            for row in rows:
                source_queues.setdefault(str(row[4]), deque()).append(row)
            balanced_rows: list[Any] = []
            while any(source_queues.values()):
                for source in sorted(source_queues):
                    if source_queues[source]:
                        balanced_rows.append(source_queues[source].popleft())
            rows = balanced_rows
        batches: list[TrialThinkBatchPlanV2] = []
        object_costs = {str(row[0]): int(row[1]) for row in object_rows}
        size = controls.assimilation_batch_size
        packing_limit = (
            controls.packing_character_limit or controls.semantic_config.bootstrap_max_characters
        )
        offset = 0
        while offset < len(rows):
            selected: list[Any] = []
            mandatory_context_characters = 0
            while offset + len(selected) < len(rows) and len(selected) < size:
                if (
                    controls.prefix_evidence_count is not None
                    and offset < controls.prefix_evidence_count <= offset + len(selected)
                ):
                    break
                current = rows[offset + len(selected)]
                candidate = [*selected, current]
                candidate_source_costs = {
                    (str(row[4]), int(row[5])): sum(len(str(row[index])) for index in range(6, 10))
                    for row in candidate
                }
                candidate_object_ids = {
                    str(object_id) for row in candidate for object_id in row[10]
                }
                candidate_characters = (
                    sum(len(str(row[2])) + len(str(row[3])) for row in candidate)
                    + sum(int(row[11]) for row in candidate)
                    + sum(candidate_source_costs.values())
                    + sum(object_costs[object_id] for object_id in candidate_object_ids)
                )
                if candidate_characters > packing_limit:
                    if not selected:
                        raise TrialSourceImportError(
                            "trial Think Evidence exceeds its configured mandatory bootstrap "
                            f"limit: Evidence {current[1]} requires {candidate_characters}, "
                            f"configured packing limit {packing_limit}"
                        )
                    break
                selected = candidate
                mandatory_context_characters = candidate_characters
            batches.append(
                TrialThinkBatchPlanV2(
                    ordinal=len(batches) + 1,
                    route_event_ids=tuple(str(row[0]) for row in selected),
                    evidence_ids=tuple(EvidenceId(str(row[1])) for row in selected),
                    trigger_characters=sum(len(str(row[2])) for row in selected),
                    trigger_utf8_bytes=sum(len(str(row[2]).encode()) for row in selected),
                    mandatory_context_characters=mandatory_context_characters,
                )
            )
            offset += len(selected)
        per_batch = (
            1
            + controls.semantic_config.max_protocol_corrections
            + controls.semantic_config.max_semantic_repairs
        )
        if controls.execution_mode == "rebased":
            from fyralis.app.semantic_workspace import MAX_TURNS

            per_batch = MAX_TURNS
        if controls.semantic_config.protocol_version != INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION:
            per_batch += controls.semantic_config.max_search_rounds
        ceiling = len(batches) * per_batch
        membership = [
            [batch.ordinal, list(batch.route_event_ids), list(map(str, batch.evidence_ids))]
            for batch in batches
        ]
        maximum_rendered = ceiling * controls.rendered_prompt_character_limit
        estimated_input = ceiling * ((controls.rendered_prompt_character_limit + 3) // 4)
        membership_digest = _digest(membership)
        if isinstance(imported, TrialCanonicalImportReceiptV4):
            receipt: TrialThinkPreflightV2 | TrialThinkPreflightV3 = TrialThinkPreflightV3(
                tenant_id=imported.tenant_id,
                corpus_digest=imported.corpus_digest,
                import_receipt_digest=import_receipt_digest,
                evidence_count=expected_routes,
                binding_count=imported.binding_count,
                pending_route_count=expected_routes,
                controls=controls,
                batches=tuple(batches),
                maximum_physical_calls_per_batch=per_batch,
                physical_call_ceiling=ceiling,
                maximum_rendered_prompt_characters=maximum_rendered,
                estimated_input_token_ceiling=estimated_input,
                membership_digest=membership_digest,
                source_instance_id=imported.source_instance_id,
                repository_ids=imported.repository_ids,
                principal_compartments=imported.required_compartments,
                access_authority_digest=imported.access_authority_digest,
            )
        else:
            receipt = TrialThinkPreflightV2(
                tenant_id=imported.tenant_id,
                corpus_digest=imported.corpus_digest,
                import_receipt_digest=import_receipt_digest,
                evidence_count=expected_routes,
                binding_count=imported.binding_count,
                pending_route_count=expected_routes,
                controls=controls,
                batches=tuple(batches),
                maximum_physical_calls_per_batch=per_batch,
                physical_call_ceiling=ceiling,
                maximum_rendered_prompt_characters=maximum_rendered,
                estimated_input_token_ceiling=estimated_input,
                membership_digest=membership_digest,
            )
        _atomic_receipt(receipt_path, receipt)
        return receipt


class _ProviderFreeNoChangeModel:
    def __init__(self) -> None:
        self._renderer = CodexCliProvider(CodexCliConfig())

    def render_prompt(self, request: SemanticTurnRequest) -> str:
        return self._renderer.render_prompt(request)

    def render_payload(self, request: SemanticTurnRequest) -> dict[str, object]:
        return self._renderer.render_payload(request)

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        return SemanticTurnResponse(
            calls=(NoChangeCall(reason="provider-free trial drain records no State change"),)
        )


def _validated_think_plan(
    raw: bytes,
    *,
    github_authority: TrustedGitHubAuthorityV1 | None,
    operation: str,
) -> TrialThinkPreflightV2 | TrialThinkPreflightV3:
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise TrialSourceImportError("Think preflight receipt must be a JSON object")
    if value.get("schema_version") != "trial-think-preflight-v3":
        return TrialThinkPreflightV2.model_validate_json(raw)
    plan = TrialThinkPreflightV3.model_validate_json(raw)
    if (
        github_authority is None
        or _github_access_authority_digest(github_authority, plan.repository_ids)
        != plan.access_authority_digest
    ):
        raise TrialSourceImportError(f"{operation} current GitHub access does not match")
    return plan


def _pending_think_batches(
    connect: ConnectionFactory,
    plan: TrialThinkPreflightV2 | TrialThinkPreflightV3,
    *,
    allow_failed: bool = False,
) -> tuple[TrialThinkBatchPlanV2, ...]:
    event_ids = tuple(item for batch in plan.batches for item in batch.route_event_ids)
    with connect() as connection:
        failed = connection.execute(
            """SELECT 1 FROM workflow_assimilation.batches b
               JOIN workflow_assimilation.batch_members m
               ON b.tenant_id=m.tenant_id AND b.batch_id=m.batch_id
               WHERE b.tenant_id=%s AND m.event_id=ANY(%s) AND (b.status='failed'
                    OR b.terminal_outcome->'goal_rejection'->>'error_code' IS NOT NULL) LIMIT 1""",
            (str(plan.tenant_id), list(event_ids)),
        ).fetchone()
        if failed and not allow_failed:
            raise TrialSourceImportError(
                "frozen plan has a terminal failed batch or partial result; inspect its receipt"
            )
        rows = connection.execute(
            """
            SELECT event_id, status
            FROM evidence.route_outbox
            WHERE tenant_id = %s AND event_id = ANY(%s::text[])
            """,
            (str(plan.tenant_id), list(event_ids)),
        ).fetchall()
        durable_rows = connection.execute(
            """SELECT m.event_id, m.evidence_id, b.batch_id, b.status,
                      b.terminal_outcome->>'disposition',
                      (SELECT count(*) FROM workflow_assimilation.batch_members all_members
                       WHERE all_members.tenant_id=b.tenant_id
                         AND all_members.batch_id=b.batch_id)
               FROM workflow_assimilation.batch_members m
               JOIN workflow_assimilation.batches b
                 ON b.tenant_id=m.tenant_id AND b.batch_id=m.batch_id
               WHERE m.tenant_id=%s AND m.event_id=ANY(%s::text[])""",
            (str(plan.tenant_id), list(event_ids)),
        ).fetchall()
    durable = {str(row[0]): row[1:] for row in durable_rows}
    statuses = {str(row[0]): str(row[1]) for row in rows}
    if set(statuses) != set(event_ids):
        raise TrialSourceImportError("trial Think preflight routes are missing")
    pending: list[TrialThinkBatchPlanV2] = []
    published_seen = True
    for batch in plan.batches:
        batch_statuses = {statuses[item] for item in batch.route_event_ids}
        if len(batch_statuses) != 1 or not batch_statuses <= {"pending", "processing", "published"}:
            raise TrialSourceImportError("trial Think batch has partial or leased state")
        status = next(iter(batch_statuses))
        if status == "published":
            proof = [durable.get(event_id) for event_id in batch.route_event_ids]
            if (
                any(row is None for row in proof)
                or len({row[1] for row in proof if row is not None}) != 1
                or any(
                    row is not None
                    and (
                        not (
                            (
                                row[2] == "complete"
                                and row[3]
                                in {
                                    "completed_with_writes",
                                    "completed_with_investigations",
                                    "completed_no_change",
                                    "abstained_no_write",
                                }
                            )
                            or (allow_failed and row[2] == "failed" and row[3] is not None)
                        )
                        or row[4] != len(batch.route_event_ids)
                    )
                    for row in proof
                )
                or {str(row[0]) for row in proof if row is not None} != set(batch.evidence_ids)
            ):
                raise TrialSourceImportError(
                    "published trial batch lacks exact durable completion membership"
                )
            if not allow_failed and any(
                row is not None and row[3] == "abstained_no_write" for row in proof
            ):
                raise TrialSourceImportError(
                    "frozen plan contains an unresolved abstention; use explicit reassessment"
                )
            if not published_seen:
                raise TrialSourceImportError("trial Think published batches are not a prefix")
        else:
            published_seen = False
            pending.append(batch)
    return tuple(pending)


class TrialScriptedThinkControllerV1:
    """Exercise the real assimilation path with a local no-change model and hard caps."""

    def __init__(self, connect: ConnectionFactory, *, clock: Clock | None = None) -> None:
        self._connect = connect
        self._clock = clock or SystemClock()

    def run(
        self,
        preflight_receipt_path: Path,
        preflight_receipt_digest: str,
        receipt_path: Path,
        *,
        batch_limit: int,
        github_authority: TrustedGitHubAuthorityV1 | None = None,
    ) -> TrialScriptedThinkReceiptV1 | TrialThinkNoWorkReceiptV1:
        plan = _read_think_preflight(
            preflight_receipt_path, preflight_receipt_digest, github_authority=github_authority
        )
        if isinstance(plan, TrialThinkNoWorkReceiptV1):
            _atomic_receipt(receipt_path, plan)
            return plan
        if (
            plan.controls.semantic_config.prompt_version,
            plan.controls.semantic_config.protocol_version,
        ) not in _CURRENT_TRIAL_THINK_CONTRACTS:
            raise TrialSourceImportError(
                "historical Think prompt is readable but cannot execute under the current runtime"
            )
        if batch_limit < 1 or (
            plan.controls.maximum_stage_batches is not None
            and batch_limit > plan.controls.maximum_stage_batches
        ):
            raise TrialSourceImportError("scripted batch limit exceeds the frozen stage control")
        pending_batches = _pending_think_batches(self._connect, plan)
        selected = pending_batches[:batch_limit]
        physical_limit = len(selected) * plan.maximum_physical_calls_per_batch
        model = BudgetedModelAdapter(
            _ProviderFreeNoChangeModel(),
            physical_call_limit=physical_limit,
            rendered_prompt_character_limit=plan.controls.rendered_prompt_character_limit,
        )
        application = compose_runtime(
            self._connect,
            model,
            clock=self._clock,
            semantic_config=plan.controls.semantic_config,
            assimilation_batch_size=plan.controls.assimilation_batch_size,
        )
        principal = PrincipalContext(
            tenant_id=plan.tenant_id,
            principal_id=PrincipalId("source-trial-scripted-think"),
            compartments=(
                frozenset(plan.principal_compartments)
                if isinstance(plan, TrialThinkPreflightV3)
                else frozenset()
            ),
            policy_version=1,
        )
        results = []
        for batch in selected:
            result = application.assimilation.run_frozen_batch(
                plan.tenant_id, principal, "source-trial-scripted-think", batch.route_event_ids
            )
            results.append(result)
            if (
                not result.acknowledged
                or result.batch.status.value != "complete"
                or (
                    result.batch.terminal_outcome is not None
                    and result.batch.terminal_outcome.goal_rejection is not None
                )
            ):
                break
        if any(not isinstance(item, AssimilationBatchWorkResult) for item in results):
            raise TrialSourceImportError("scripted Think did not use fixed-count batches")
        batch_results = tuple(
            item for item in results if isinstance(item, AssimilationBatchWorkResult)
        )
        expected = tuple(frozenset(batch.evidence_ids) for batch in selected)
        actual = tuple(
            frozenset(member.evidence_id for member in item.batch.members) for item in batch_results
        )
        if actual != expected[: len(actual)]:
            raise TrialSourceImportError("scripted Think claimed different frozen batch members")
        if any(item.semantic_run_id is None for item in model.records):
            raise TrialSourceImportError("scripted Think call lacks a semantic run ID")
        calls = tuple(
            TrialThinkCallReceiptV1(
                ordinal=item.ordinal,
                semantic_run_id=str(item.semantic_run_id),
                semantic_phase=item.semantic_phase,
                semantic_request_characters=item.semantic_request_characters,
                rendered_prompt_characters=item.rendered_prompt_characters,
                response_schema_characters=item.response_schema_characters,
                effective_input_characters=item.effective_input_characters,
                estimated_input_tokens=item.usage.input_tokens,
                estimated_output_tokens=item.usage.output_tokens,
                token_counts_are_estimates=item.token_counts_are_estimates,
                reported_input_tokens=item.reported_input_tokens,
                reported_cached_input_tokens=item.reported_cached_input_tokens,
                reported_output_tokens=item.reported_output_tokens,
                reported_reasoning_output_tokens=item.reported_reasoning_output_tokens,
                succeeded=item.succeeded,
                response_kind=item.response_kind,
                error_type=item.error_type,
                failure_category=item.failure_category,
            )
            for item in model.records
        )
        complete = sum(
            item.acknowledged and item.batch.status.value == "complete" for item in batch_results
        )
        retryable = sum(item.batch.status.value == "retryable" for item in batch_results)
        failed = sum(
            item.acknowledged and item.batch.status.value == "failed" for item in batch_results
        )
        if complete + retryable + failed != len(batch_results):
            raise TrialSourceImportError("scripted Think returned an unaccounted batch status")
        semantic_run_ids = [item.semantic_run_id for item in calls]
        with self._connect() as connection:
            state_effect_row = connection.execute(
                """
                SELECT count(*)
                FROM semantic_runs.object_local_state_effects
                WHERE tenant_id = %s AND semantic_run_id = ANY(%s::text[])
                """,
                (str(plan.tenant_id), semantic_run_ids),
            ).fetchone()
        if state_effect_row is None:
            raise TrialSourceImportError("scripted Think State audit returned no row")
        state_effect_count = int(state_effect_row[0])
        if state_effect_count:
            raise TrialSourceImportError("provider-free scripted Think created a State effect")
        receipt = TrialScriptedThinkReceiptV1(
            tenant_id=plan.tenant_id,
            corpus_digest=plan.corpus_digest,
            preflight_digest=preflight_receipt_digest,
            requested_batch_limit=batch_limit,
            attempted_batches=len(batch_results),
            completed_batches=complete,
            retryable_batches=retryable,
            failed_batches=failed,
            physical_calls=len(calls),
            processed_batch_ids=tuple(item.batch.batch_id for item in batch_results),
            remaining_planned_batches=len(
                _pending_think_batches(self._connect, plan, allow_failed=True)
            ),
            calls=calls,
        )
        _atomic_receipt(receipt_path, receipt)
        if retryable or failed:
            raise TrialSourceImportError(
                "scripted Think stage did not complete; receipt was written"
            )
        return receipt


def _reserve_company_call(
    connect: ConnectionFactory, tenant_id: TenantId, preflight_digest: str, call_limit: int
) -> None:
    with connect() as connection, connection.transaction():
        connection.execute(
            "INSERT INTO workflow_assimilation.company_call_budgets "
            "(tenant_id,preflight_digest,call_limit) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
            (str(tenant_id), preflight_digest, call_limit),
        )
        row = connection.execute(
            "UPDATE workflow_assimilation.company_call_budgets "
            "SET reserved_calls=reserved_calls+1 WHERE tenant_id=%s AND preflight_digest=%s "
            "AND call_limit=%s AND reserved_calls<call_limit RETURNING reserved_calls",
            (str(tenant_id), preflight_digest, call_limit),
        ).fetchone()
        if row is None:
            raise PhysicalCallLimitExceeded("frozen preflight cumulative call allowance exhausted")


class TrialLiveThinkControllerV1:
    """Drain an explicitly acknowledged frozen trial plan through the selected Codex lane."""

    def __init__(
        self,
        connect: ConnectionFactory,
        *,
        config: CodexCliConfig | None = None,
        model: SemanticModel | None = None,
        clock: Clock | None = None,
    ) -> None:
        self._connect = connect
        self._clock = clock or SystemClock()
        self._config = config or CodexCliConfig()
        self._model = model or CodexCliProvider(self._config)
        self._injected_model = model

    def run(
        self,
        preflight_receipt_path: Path,
        preflight_receipt_digest: str,
        receipt_path: Path,
        *,
        data_egress_acknowledged: bool,
        acknowledged_physical_call_ceiling: int,
        batch_limit: int | None = None,
        github_authority: TrustedGitHubAuthorityV1 | None = None,
    ) -> TrialLiveThinkReceiptV2 | TrialThinkNoWorkReceiptV1:
        plan = _read_think_preflight(
            preflight_receipt_path, preflight_receipt_digest, github_authority=github_authority
        )
        if isinstance(plan, TrialThinkNoWorkReceiptV1):
            _atomic_receipt(receipt_path, plan)
            return plan
        if not data_egress_acknowledged:
            raise TrialSourceImportError("external model data egress was not acknowledged")
        if (
            plan.controls.semantic_config.prompt_version,
            plan.controls.semantic_config.protocol_version,
        ) not in _CURRENT_TRIAL_THINK_CONTRACTS:
            raise TrialSourceImportError(
                "historical Think prompt is readable but cannot execute under the current runtime"
            )
        expected_model_version = f"{self._config.model}:{self._config.reasoning_effort}"
        if plan.controls.semantic_config.provider_id == "codex-cli-v1" and (
            plan.controls.semantic_config.model_version != expected_model_version
        ):
            raise TrialSourceImportError(
                "live Think model and reasoning effort differ from the frozen preflight"
            )
        pending_batches = _pending_think_batches(self._connect, plan)
        if not pending_batches:
            raise TrialSourceImportError("live Think preflight has no pending batch")
        if batch_limit is not None and batch_limit < 1:
            raise TrialSourceImportError("live Think batch limit must be positive")
        selected = pending_batches if batch_limit is None else pending_batches[:batch_limit]
        if acknowledged_physical_call_ceiling != plan.physical_call_ceiling:
            raise TrialSourceImportError("live Think physical-call ceiling was not acknowledged")
        physical_call_ceiling = len(selected) * plan.maximum_physical_calls_per_batch
        company = plan.controls.understanding_contract == "company-v1"
        model: Any
        if company:
            if self._injected_model is not None and not isinstance(
                self._injected_model, CompanyTrialProvider
            ):
                raise TrialSourceImportError("company trial requires physical transport accounting")
            model = self._injected_model or CompanyTrialProvider(
                self._config,
                call_limit=physical_call_ceiling,
                character_limit=plan.controls.rendered_prompt_character_limit,
                artifact_directory=receipt_path.with_suffix(".calls"),
            )
            model.reserve_call = lambda: _reserve_company_call(
                self._connect, plan.tenant_id, preflight_receipt_digest, plan.physical_call_ceiling
            )
        else:
            model = BudgetedModelAdapter(
                self._model,
                physical_call_limit=physical_call_ceiling,
                rendered_prompt_character_limit=plan.controls.rendered_prompt_character_limit,
            )
        application = compose_runtime(
            self._connect,
            model,
            clock=self._clock,
            identity_model=cast(IdentityModel, model) if company else None,
            normal_write_capabilities=frozenset(
                {RunCapability.SEARCH, RunCapability.OBJECT_STATE, RunCapability.GOAL}
            )
            if company
            else None,
            semantic_config=plan.controls.semantic_config,
            assimilation_batch_size=plan.controls.assimilation_batch_size,
        )
        joint = (
            SharedIdentityBatchRunner(
                application,
                model,
                plan.controls.semantic_config,
                execution_mode=plan.controls.execution_mode,
            )
            if company
            else None
        )
        principal = PrincipalContext(
            tenant_id=plan.tenant_id,
            principal_id=PrincipalId("source-trial-live-think"),
            compartments=(
                frozenset(plan.principal_compartments)
                if isinstance(plan, TrialThinkPreflightV3)
                else frozenset()
            ),
            policy_version=1,
        )
        results = []
        for batch in selected:
            try:
                result = (
                    joint.run(principal, batch.evidence_ids, route_event_ids=batch.route_event_ids)
                    if joint is not None
                    else application.assimilation.run_frozen_batch(
                        plan.tenant_id, principal, "source-trial-live-think", batch.route_event_ids
                    )
                )
            except BaseException as error:
                try:
                    _atomic_receipt(
                        receipt_path.with_suffix(".failure.json"),
                        TrialThinkFailureReceiptV1(
                            tenant_id=plan.tenant_id,
                            preflight_digest=preflight_receipt_digest,
                            batch_ordinal=batch.ordinal,
                            route_event_ids=batch.route_event_ids,
                            evidence_ids=batch.evidence_ids,
                            error_type=type(error).__name__,
                            calls=tuple(
                                TrialThinkCallReceiptV1(
                                    ordinal=r.ordinal,
                                    semantic_run_id=r.semantic_run_id or "unknown",
                                    semantic_phase=r.semantic_phase,
                                    semantic_request_characters=r.semantic_request_characters,
                                    rendered_prompt_characters=r.rendered_prompt_characters,
                                    response_schema_characters=r.response_schema_characters,
                                    effective_input_characters=r.effective_input_characters,
                                    estimated_input_tokens=r.usage.input_tokens,
                                    estimated_output_tokens=r.usage.output_tokens,
                                    token_counts_are_estimates=r.token_counts_are_estimates,
                                    reported_input_tokens=r.reported_input_tokens,
                                    reported_cached_input_tokens=r.reported_cached_input_tokens,
                                    reported_output_tokens=r.reported_output_tokens,
                                    reported_reasoning_output_tokens=r.reported_reasoning_output_tokens,
                                    succeeded=r.succeeded,
                                    error_type=r.error_type,
                                )
                                for r in model.records
                            ),
                        ),
                    )
                except BaseException as receipt_error:
                    error.add_note(
                        "Trial failure receipt also failed: " + type(receipt_error).__name__
                    )
                raise
            results.append(result)
            if not result.acknowledged or result.batch.status.value != "complete":
                break
        if any(not isinstance(item, AssimilationBatchWorkResult) for item in results):
            raise TrialSourceImportError("live Think did not use a fixed-count batch")
        batch_results = tuple(
            item for item in results if isinstance(item, AssimilationBatchWorkResult)
        )
        expected = tuple(frozenset(batch.evidence_ids) for batch in selected)
        actual = tuple(
            frozenset(member.evidence_id for member in item.batch.members) for item in batch_results
        )
        if actual != expected[: len(actual)]:
            raise TrialSourceImportError("live Think claimed different frozen batch members")
        if any(item.semantic_run_id is None for item in model.records):
            raise TrialSourceImportError("live Think call lacks a semantic run ID")
        calls = tuple(
            TrialThinkCallReceiptV1(
                ordinal=item.ordinal,
                semantic_run_id=str(item.semantic_run_id),
                semantic_phase=item.semantic_phase,
                semantic_request_characters=item.semantic_request_characters,
                rendered_prompt_characters=item.rendered_prompt_characters,
                response_schema_characters=item.response_schema_characters,
                effective_input_characters=item.effective_input_characters,
                estimated_input_tokens=item.usage.input_tokens,
                estimated_output_tokens=item.usage.output_tokens,
                token_counts_are_estimates=item.token_counts_are_estimates,
                reported_input_tokens=item.reported_input_tokens,
                reported_cached_input_tokens=item.reported_cached_input_tokens,
                reported_output_tokens=item.reported_output_tokens,
                reported_reasoning_output_tokens=item.reported_reasoning_output_tokens,
                succeeded=item.succeeded,
                response_kind=item.response_kind,
                error_type=item.error_type,
                failure_category=item.failure_category,
            )
            for item in model.records
        )
        complete = sum(
            item.acknowledged and item.batch.status.value == "complete" for item in batch_results
        )
        retryable = sum(item.batch.status.value == "retryable" for item in batch_results)
        failed = sum(
            item.acknowledged and item.batch.status.value == "failed" for item in batch_results
        )
        if complete + retryable + failed != len(batch_results):
            raise TrialSourceImportError("live Think returned an unaccounted batch status")
        semantic_run_ids = [item.semantic_run_id for item in calls]
        with self._connect() as connection:
            state_effect_row = connection.execute(
                """
                SELECT count(*)
                FROM semantic_runs.object_local_state_effects
                WHERE tenant_id = %s AND semantic_run_id = ANY(%s::text[])
                """,
                (str(plan.tenant_id), semantic_run_ids),
            ).fetchone()
        if state_effect_row is None:
            raise TrialSourceImportError("live Think State audit returned no row")
        with self._connect() as connection:
            cited_rows = connection.execute(
                """
                SELECT DISTINCT evidence_id FROM (
                    SELECT unnest(supporting_evidence_ids) AS evidence_id
                    FROM semantic_runs.object_local_state_effects
                    WHERE tenant_id = %s AND semantic_run_id = ANY(%s::text[])
                    UNION
                    SELECT jsonb_array_elements_text(
                        record->'operation_evidence_ids'
                    ) AS evidence_id
                    FROM semantic_runs.goal_versions
                    WHERE tenant_id = %s AND semantic_run_id = ANY(%s::text[])
                ) AS published_citations
                """,
                (str(plan.tenant_id), semantic_run_ids, str(plan.tenant_id), semantic_run_ids),
            ).fetchall()
        cited_ids = {str(row[0]) for row in cited_rows}
        uncited_ids = tuple(
            EvidenceId(evidence_id)
            for evidence_id in sorted(
                str(member.evidence_id)
                for item in batch_results
                for member in item.batch.members
                if str(member.evidence_id) not in cited_ids
            )
        )
        with self._connect() as connection:
            budget_row = connection.execute(
                "SELECT reserved_calls FROM workflow_assimilation.company_call_budgets "
                "WHERE tenant_id=%s AND preflight_digest=%s",
                (str(plan.tenant_id), preflight_receipt_digest),
            ).fetchone()
        receipt = TrialLiveThinkReceiptV2(
            tenant_id=plan.tenant_id,
            corpus_digest=plan.corpus_digest,
            preflight_digest=preflight_receipt_digest,
            data_egress_acknowledged=True,
            acknowledged_physical_call_ceiling=acknowledged_physical_call_ceiling,
            requested_batch_limit=batch_limit,
            maximum_physical_calls=physical_call_ceiling,
            attempted_batches=len(batch_results),
            completed_batches=complete,
            abstained_batches=sum(
                item.batch.terminal_outcome is not None
                and item.batch.terminal_outcome.disposition.value == "abstained_no_write"
                for item in batch_results
            ),
            partial_batches=sum(
                item.batch.status.value == "complete"
                and item.batch.terminal_outcome is not None
                and item.batch.terminal_outcome.goal_rejection is not None
                for item in batch_results
            ),
            semantic_successful_batches=sum(
                item.batch.terminal_outcome is not None
                and item.batch.terminal_outcome.goal_rejection is None
                and item.batch.terminal_outcome.disposition.value
                in {"completed_with_writes", "completed_with_investigations", "completed_no_change"}
                for item in batch_results
            ),
            retryable_batches=retryable,
            failed_batches=failed,
            physical_calls=len(calls),
            cumulative_reserved_calls=None if budget_row is None else int(budget_row[0]),
            processed_batch_ids=tuple(item.batch.batch_id for item in batch_results),
            remaining_planned_batches=len(
                _pending_think_batches(self._connect, plan, allow_failed=True)
            ),
            calls=calls,
            model=self._config.model,
            reasoning_effort=self._config.reasoning_effort,
            model_calls_external=len(calls),
            state_effect_count=int(state_effect_row[0]),
            uncited_evidence_ids=uncited_ids,
        )
        _atomic_receipt(receipt_path, receipt)
        if retryable or failed or receipt.abstained_batches or receipt.partial_batches:
            raise TrialSourceImportError("live Think canary did not complete; receipt was written")
        return receipt
