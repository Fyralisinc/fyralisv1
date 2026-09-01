from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import Field, model_validator

from fyralis.foundation import Contract, EvidenceId, PropositionId, RunId, TenantId
from fyralis.retrieval import RetrievalSnapshot
from fyralis.semantic_loop import SemanticRunOutcome

NonEmpty = Annotated[str, Field(min_length=1)]


class ReconciliationStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETE = "complete"
    FAILED = "failed"


class ReconciliationTriggerKind(StrEnum):
    SOURCE_REVISION = "source_revision"
    BINDING_CORRECTION = "binding_correction"
    OBJECT_MERGE = "object_merge"


class ReconciliationTargetStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SETTLED = "settled"
    FAILED = "failed"


class ReconciliationAttemptStatus(StrEnum):
    RUNNING = "running"
    RETRYABLE = "retryable"
    SETTLED = "settled"
    FAILED = "failed"


class ReconciliationAttempt(Contract):
    attempt_number: Annotated[int, Field(ge=1)]
    generation: Annotated[int, Field(ge=1)]
    semantic_run_id: RunId
    status: ReconciliationAttemptStatus
    retrieval_snapshot: RetrievalSnapshot | None = None
    outcome: SemanticRunOutcome | None = None
    error_code: str | None = None
    started_at: datetime
    finished_at: datetime | None = None

    @model_validator(mode="after")
    def status_shape(self) -> "ReconciliationAttempt":
        if self.status == ReconciliationAttemptStatus.RUNNING:
            if (
                self.outcome is not None
                or self.error_code is not None
                or self.finished_at is not None
            ):
                raise ValueError("running reconciliation attempts cannot have a result")
        elif self.finished_at is None:
            raise ValueError("terminal reconciliation attempts require finished_at")
        elif self.status == ReconciliationAttemptStatus.SETTLED:
            if self.outcome is None or self.error_code is not None:
                raise ValueError("settled reconciliation attempts require only an outcome")
        elif self.error_code is None:
            raise ValueError("unsettled reconciliation attempts require an error code")
        return self


class ReconciliationTarget(Contract):
    impact_root_id: PropositionId
    proposition_id: PropositionId
    expected_version: Annotated[int, Field(ge=1)]
    required_generation: Annotated[int, Field(ge=1)]
    settled_generation: Annotated[int, Field(ge=1)] | None = None
    status: ReconciliationTargetStatus
    current_attempt: Annotated[int, Field(ge=0)] = 0
    last_outcome: SemanticRunOutcome | None = None
    last_error_code: str | None = None
    updated_at: datetime
    settled_at: datetime | None = None

    @model_validator(mode="after")
    def status_shape(self) -> "ReconciliationTarget":
        if self.status == ReconciliationTargetStatus.SETTLED:
            if (
                self.settled_generation != self.required_generation
                or self.last_outcome is None
                or self.last_error_code is not None
                or self.settled_at is None
            ):
                raise ValueError("settled reconciliation target requires a current outcome")
        elif self.settled_generation is not None or self.settled_at is not None:
            raise ValueError("only settled reconciliation targets have settlement fields")
        elif self.status == ReconciliationTargetStatus.FAILED:
            if self.last_error_code is None:
                raise ValueError("failed reconciliation target requires an error code")
        elif self.last_outcome is not None:
            raise ValueError("pending reconciliation target cannot retain a terminal outcome")
        return self


class ReconciliationScope(Contract):
    scope_id: NonEmpty
    tenant_id: TenantId
    trigger_kind: ReconciliationTriggerKind
    subject_key: NonEmpty
    old_head_evidence_id: EvidenceId | None = None
    new_head_evidence_id: EvidenceId | None = None
    binding_id: str | None = None
    merge_id: str | None = None
    instruction: NonEmpty
    generation: Annotated[int, Field(ge=1)]
    status: ReconciliationStatus
    targets: tuple[ReconciliationTarget, ...]
    last_error_code: str | None = None
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None = None

    @model_validator(mode="after")
    def status_shape(self) -> "ReconciliationScope":
        source_shape = (
            self.old_head_evidence_id is not None
            and self.new_head_evidence_id is not None
            and self.binding_id is None
            and self.merge_id is None
        )
        binding_shape = (
            self.old_head_evidence_id is None
            and self.new_head_evidence_id is None
            and self.binding_id is not None
            and self.merge_id is None
        )
        merge_shape = (
            self.old_head_evidence_id is None
            and self.new_head_evidence_id is None
            and self.binding_id is None
            and self.merge_id is not None
        )
        expected_shape = {
            ReconciliationTriggerKind.SOURCE_REVISION: source_shape,
            ReconciliationTriggerKind.BINDING_CORRECTION: binding_shape,
            ReconciliationTriggerKind.OBJECT_MERGE: merge_shape,
        }[self.trigger_kind]
        if not expected_shape:
            raise ValueError("reconciliation trigger fields do not match trigger kind")
        current_targets = tuple(
            target for target in self.targets if target.required_generation == self.generation
        )
        if self.status == ReconciliationStatus.COMPLETE:
            if self.completed_at is None or self.last_error_code is not None:
                raise ValueError("complete reconciliation scope requires clean completion")
            if any(
                target.status != ReconciliationTargetStatus.SETTLED for target in current_targets
            ):
                raise ValueError("complete reconciliation scope cannot have unsettled targets")
        elif self.completed_at is not None:
            raise ValueError("incomplete reconciliation scope cannot have completed_at")
        elif self.status == ReconciliationStatus.FAILED and self.last_error_code is None:
            raise ValueError("failed reconciliation scope requires an error code")
        return self


class ReconciliationWorkResult(Contract):
    scope: ReconciliationScope
    target: ReconciliationTarget | None = None
    outcome: SemanticRunOutcome | None = None
    replayed: bool = False


class ReconciliationTelemetry(Contract):
    tenant_id: TenantId
    total_scopes: Annotated[int, Field(ge=0)]
    pending_scopes: Annotated[int, Field(ge=0)]
    running_scopes: Annotated[int, Field(ge=0)]
    complete_scopes: Annotated[int, Field(ge=0)]
    failed_scopes: Annotated[int, Field(ge=0)]
    unsettled_targets: Annotated[int, Field(ge=0)]

    @model_validator(mode="after")
    def counts_balance(self) -> "ReconciliationTelemetry":
        if self.total_scopes != (
            self.pending_scopes + self.running_scopes + self.complete_scopes + self.failed_scopes
        ):
            raise ValueError("reconciliation scope counts must balance")
        return self


class WorkflowResult(Contract):
    workflow_id: NonEmpty
    status: NonEmpty
    terminal_outcome: NonEmpty


class AssimilationStatus(StrEnum):
    RUNNING = "running"
    RETRYABLE = "retryable"
    COMPLETE = "complete"
    FAILED = "failed"


class AssimilationAttempt(Contract):
    attempt_number: Annotated[int, Field(ge=1)]
    semantic_run_id: RunId
    status: AssimilationStatus
    retrieval_snapshot: RetrievalSnapshot | None = None
    outcome: SemanticRunOutcome | None = None
    error_code: str | None = None
    started_at: datetime
    finished_at: datetime | None = None

    @model_validator(mode="after")
    def status_shape(self) -> "AssimilationAttempt":
        if self.status == AssimilationStatus.RUNNING:
            if (
                self.outcome is not None
                or self.error_code is not None
                or self.finished_at is not None
            ):
                raise ValueError("running assimilation attempts cannot have a result")
        elif self.finished_at is None:
            raise ValueError("settled assimilation attempts require finished_at")
        elif self.outcome is None and self.error_code is None:
            raise ValueError("settled assimilation attempts require an outcome or error code")
        return self


class AssimilationJob(Contract):
    workflow_id: NonEmpty
    tenant_id: TenantId
    event_id: NonEmpty
    evidence_id: EvidenceId
    status: AssimilationStatus
    current_attempt: AssimilationAttempt
    terminal_outcome: SemanticRunOutcome | None = None
    last_error_code: str | None = None
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None = None

    @model_validator(mode="after")
    def status_shape(self) -> "AssimilationJob":
        if self.current_attempt.status != self.status:
            raise ValueError("assimilation job and current attempt statuses must match")
        if self.status in {AssimilationStatus.RUNNING, AssimilationStatus.RETRYABLE}:
            if self.terminal_outcome is not None or self.completed_at is not None:
                raise ValueError("nonterminal assimilation jobs cannot have a terminal result")
        elif self.completed_at is None:
            raise ValueError("terminal assimilation jobs require completed_at")
        elif self.status == AssimilationStatus.COMPLETE and self.terminal_outcome is None:
            raise ValueError("complete assimilation jobs require a Semantic outcome")
        elif (
            self.status == AssimilationStatus.FAILED
            and self.terminal_outcome is None
            and self.last_error_code is None
        ):
            raise ValueError("failed assimilation jobs require an outcome or error code")
        return self


class AssimilationWorkResult(Contract):
    job: AssimilationJob
    acknowledged: bool
    replayed: bool = False

    @model_validator(mode="after")
    def acknowledgement_is_terminal(self) -> "AssimilationWorkResult":
        terminal = self.job.status in {AssimilationStatus.COMPLETE, AssimilationStatus.FAILED}
        if self.acknowledged != terminal:
            raise ValueError("only terminal assimilation jobs may be acknowledged")
        return self


class AssimilationBatchMember(Contract):
    ordinal: Annotated[int, Field(ge=1)]
    event_id: NonEmpty
    evidence_id: EvidenceId
    routed_at: datetime

    @model_validator(mode="after")
    def aware_timestamp(self) -> "AssimilationBatchMember":
        if self.routed_at.tzinfo is None:
            raise ValueError("assimilation batch member timestamp must be timezone-aware")
        return self


class AssimilationBatch(Contract):
    workflow_id: NonEmpty
    batch_id: NonEmpty
    tenant_id: TenantId
    policy_id: NonEmpty
    target_size: Annotated[int, Field(ge=1, le=100)]
    members: Annotated[tuple[AssimilationBatchMember, ...], Field(min_length=1, max_length=100)]
    status: AssimilationStatus
    current_attempt: AssimilationAttempt
    terminal_outcome: SemanticRunOutcome | None = None
    last_error_code: str | None = None
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None = None

    @model_validator(mode="after")
    def valid_batch(self) -> "AssimilationBatch":
        if tuple(item.ordinal for item in self.members) != tuple(range(1, len(self.members) + 1)):
            raise ValueError("assimilation batch member ordinals must be contiguous")
        if len({item.event_id for item in self.members}) != len(self.members):
            raise ValueError("assimilation batch event IDs must be unique")
        if len({item.evidence_id for item in self.members}) != len(self.members):
            raise ValueError("assimilation batch Evidence IDs must be unique")
        if len(self.members) > self.target_size:
            raise ValueError("assimilation batch cannot exceed its target size")
        if self.current_attempt.status != self.status:
            raise ValueError("assimilation batch and current attempt statuses must match")
        if self.status in {AssimilationStatus.RUNNING, AssimilationStatus.RETRYABLE}:
            if self.terminal_outcome is not None or self.completed_at is not None:
                raise ValueError("nonterminal assimilation batches cannot have a terminal result")
        elif self.completed_at is None:
            raise ValueError("terminal assimilation batches require completed_at")
        elif self.status == AssimilationStatus.COMPLETE and self.terminal_outcome is None:
            raise ValueError("complete assimilation batches require a Semantic outcome")
        elif (
            self.status == AssimilationStatus.FAILED
            and self.terminal_outcome is None
            and self.last_error_code is None
        ):
            raise ValueError("failed assimilation batches require an outcome or error code")
        return self


class AssimilationBatchWorkResult(Contract):
    batch: AssimilationBatch
    acknowledged: bool
    replayed: bool = False

    @model_validator(mode="after")
    def acknowledgement_is_terminal(self) -> "AssimilationBatchWorkResult":
        terminal = self.batch.status in {AssimilationStatus.COMPLETE, AssimilationStatus.FAILED}
        if self.acknowledged != terminal:
            raise ValueError("only terminal assimilation batches may be acknowledged")
        return self


class AssimilationBatchTelemetry(Contract):
    tenant_id: TenantId
    total_batches: Annotated[int, Field(ge=0)]
    running_batches: Annotated[int, Field(ge=0)]
    retryable_batches: Annotated[int, Field(ge=0)]
    completed_batches: Annotated[int, Field(ge=0)]
    failed_batches: Annotated[int, Field(ge=0)]
    total_members: Annotated[int, Field(ge=0)]
    total_attempts: Annotated[int, Field(ge=0)]

    @model_validator(mode="after")
    def counts_balance(self) -> "AssimilationBatchTelemetry":
        if self.total_batches != (
            self.running_batches
            + self.retryable_batches
            + self.completed_batches
            + self.failed_batches
        ):
            raise ValueError("assimilation batch telemetry counts must balance")
        if self.total_attempts < self.total_batches:
            raise ValueError("assimilation batches cannot have fewer attempts than batches")
        if self.total_members < self.total_batches:
            raise ValueError("assimilation batches cannot have fewer members than batches")
        return self


class AssimilationTelemetry(Contract):
    tenant_id: TenantId
    total_jobs: Annotated[int, Field(ge=0)]
    running_jobs: Annotated[int, Field(ge=0)]
    retryable_jobs: Annotated[int, Field(ge=0)]
    completed_jobs: Annotated[int, Field(ge=0)]
    failed_jobs: Annotated[int, Field(ge=0)]
    total_attempts: Annotated[int, Field(ge=0)]

    @model_validator(mode="after")
    def counts_balance(self) -> "AssimilationTelemetry":
        classified = (
            self.running_jobs + self.retryable_jobs + self.completed_jobs + self.failed_jobs
        )
        if self.total_jobs != classified:
            raise ValueError("assimilation telemetry job counts must balance")
        if self.total_attempts < self.total_jobs:
            raise ValueError("assimilation telemetry cannot have fewer attempts than jobs")
        return self
