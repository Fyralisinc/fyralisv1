"""Trusted Scientific Learning admission and durable synthesized State writing."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Any, Literal, cast

from psycopg import Connection
from psycopg.rows import dict_row
from pydantic import (
    Field,
    SerializerFunctionWrapHandler,
    field_validator,
    model_serializer,
    model_validator,
)

from fyralis.foundation import (
    Clock,
    Contract,
    EvidenceId,
    ObjectId,
    PrincipalContext,
    RunId,
    SystemClock,
    TenantId,
)
from fyralis.semantic_loop.errors import SemanticJournalError, SemanticRunConflict
from fyralis.semantic_loop.object_states import (
    CapabilityAssessment,
    ObjectLocalStateCloseDisposition,
    ObjectLocalStateConflict,
    ObjectLocalStateEffect,
    ObjectLocalStateEntryMutation,
    ObjectLocalStateFormationContext,
    ObjectLocalStateReceipt,
    ObjectLocalStateRecord,
    ObjectLocalStateStore,
    _current_evidence_visible,
    _entry_support_closure,
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
    object_local_state_entry_id,
    object_local_state_entry_version_id,
    state_evidence_capacity,
)

from .learning_assessment import LearningMeaningAssessment, assess_learning_meaning

Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
NonEmpty = Annotated[str, Field(min_length=1)]
SHADOW_LEARNING_VERSION: Literal["shadow-learning-v2"] = "shadow-learning-v2"
SCIENTIFIC_SHADOW_LEARNING_VERSION: Literal["shadow-learning-v3"] = "shadow-learning-v3"
LEARNING_RUNTIME_VERSION: Literal["learning-runtime-v2"] = "learning-runtime-v2"
LEARNING_PROMPT_VERSION: Literal["learning-prompt-v2"] = "learning-prompt-v2"
ConnectionFactory = Callable[[], Connection[Any]]


class LearningSourceMetadata(Contract):
    """Original record dates and locator; never an inferred business effective date."""

    evidence_id: NonEmpty
    source_created_at: datetime | None = None
    source_updated_at: datetime | None = None
    source_locator: NonEmpty


class LearningStateEntryVersion(Contract):
    """One immutable State-entry version inside a selected trajectory."""

    object_id: ObjectId
    state_version: Annotated[int, Field(ge=1)]
    state_effect_digest: Digest
    entry_version_id: NonEmpty
    predecessor_entry_version_id: NonEmpty | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    dimension: Annotated[str, Field(min_length=1, max_length=200)] | None = None
    statement: Annotated[str, Field(min_length=1)]
    source_lineage_ids: tuple[str, ...] = Field(default=(), exclude_if=lambda value: not value)
    source_metadata: tuple[LearningSourceMetadata, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )


class LearningTrajectory(Contract):
    """An Object-history container; its legacy episode_id does not certify a business case."""

    trajectory_id: NonEmpty
    episode_id: NonEmpty
    access_scope_digest: Digest
    context_truncated: bool = False
    # Selection bounds neighborhood entries; explicit source versions and explicit
    # Search expansions must not be discarded by a presentation-container ceiling.
    entries: Annotated[tuple[LearningStateEntryVersion, ...], Field(min_length=1)]

    @model_serializer(mode="wrap")
    def preserve_untruncated_wire_bytes(
        self, handler: SerializerFunctionWrapHandler
    ) -> dict[str, Any]:
        result = cast(dict[str, Any], handler(self))
        if not self.context_truncated:
            result.pop("context_truncated", None)
        return result

    @model_validator(mode="after")
    def ordered_unique_entries(self) -> LearningTrajectory:
        keys = tuple(
            (str(item.object_id), item.state_version, item.entry_version_id)
            for item in self.entries
        )
        if keys != tuple(sorted(set(keys))):
            raise ValueError("Learning trajectory entries must be unique and ordered")
        return self


class LearningCounterexampleReview(Contract):
    """Trusted record of which bounded trajectories were checked against a candidate structure."""

    reviewed_trajectory_ids: Annotated[tuple[NonEmpty, ...], Field(min_length=1)]
    counterexample_trajectory_ids: Annotated[tuple[NonEmpty, ...], Field()] = ()
    falsification_test_trajectory_ids: Annotated[tuple[NonEmpty, ...], Field()] = ()
    alternative_explanations_considered: Annotated[
        tuple[Annotated[str, Field(min_length=1, max_length=500)], ...], Field(max_length=8)
    ] = ()

    @model_validator(mode="after")
    def coherent_review(self) -> LearningCounterexampleReview:
        for values in (
            self.reviewed_trajectory_ids,
            self.counterexample_trajectory_ids,
            self.falsification_test_trajectory_ids,
        ):
            if values != tuple(sorted(set(values))):
                raise ValueError("Learning counterexample trajectory references must be ordered")
        if not set(self.counterexample_trajectory_ids) <= set(self.reviewed_trajectory_ids):
            raise ValueError("Learning counterexamples must have been reviewed")
        if not set(self.falsification_test_trajectory_ids) <= set(self.reviewed_trajectory_ids):
            raise ValueError("Learning falsification tests must have been reviewed")
        return self


class ActiveSynthesizedEntry(Contract):
    """One active synthesized meaning exposed only for duplicate checks."""

    owner_object_id: ObjectId
    entry_version_id: NonEmpty
    capability: CapabilityAssessment | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    dimension: Annotated[str, Field(min_length=1, max_length=200)] | None = None
    statement: Annotated[str, Field(min_length=1)]


class ShadowLearningContext(Contract):
    """One access-scoped and bounded input frozen before a shadow proposal is assessed."""

    access_scope_digest: Digest
    assessment_provenance: Literal["all_assessed"] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    assessment: LearningMeaningAssessment | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    assessment_operation: Literal["add", "revise", "close"] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    trajectories: Annotated[tuple[LearningTrajectory, ...], Field(min_length=1)]
    eligible_owner_ids_nearest_first: Annotated[
        tuple[ObjectId, ...], Field(min_length=1, max_length=8)
    ]
    counterexample_review: LearningCounterexampleReview
    active_synthesized_entries: Annotated[
        tuple[ActiveSynthesizedEntry, ...], Field(max_length=16)
    ] = ()

    @model_validator(mode="after")
    def coherent_context(self) -> ShadowLearningContext:
        if (self.assessment is None) != (self.assessment_operation is None):
            raise ValueError("Learning assessment and operation must be supplied together")
        if self.assessment is None and len(self.trajectories) < 2:
            raise ValueError("Legacy Learning requires multiple histories")
        trajectory_ids = tuple(item.trajectory_id for item in self.trajectories)
        if trajectory_ids != tuple(sorted(set(trajectory_ids))):
            raise ValueError("Learning trajectories must be unique and ordered")
        if len(self.eligible_owner_ids_nearest_first) != len(
            set(self.eligible_owner_ids_nearest_first)
        ):
            raise ValueError("Learning owner candidates must be unique")
        known_trajectories = set(trajectory_ids)
        if any(item.access_scope_digest != self.access_scope_digest for item in self.trajectories):
            raise ValueError("Learning trajectories must share the frozen access scope")
        if not set(self.counterexample_review.reviewed_trajectory_ids) <= known_trajectories:
            raise ValueError("Counterexample review references an unknown trajectory")
        active_ids = tuple(item.entry_version_id for item in self.active_synthesized_entries)
        if active_ids != tuple(sorted(set(active_ids))):
            raise ValueError("Active synthesized entries must be unique and ordered")
        return self


class ShadowLearningProposal(Contract):
    """One proposed synthesized meaning; it is never itself a State write."""

    candidate_id: NonEmpty
    capability: CapabilityAssessment | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    dimension: Annotated[str, Field(min_length=1, max_length=200)] | None = None
    statement: Annotated[str, Field(min_length=1)]
    owner_object_id: ObjectId
    target_entry_version_id: str | None = None
    basis_trajectory_ids: Annotated[tuple[NonEmpty, ...], Field(min_length=1)]
    basis_entry_version_ids: Annotated[tuple[NonEmpty, ...], Field(min_length=1, max_length=64)]
    counterexample_review_digest: Digest
    addressed_counterexample_trajectory_ids: Annotated[tuple[NonEmpty, ...], Field()] = ()
    falsification_test_trajectory_ids: Annotated[tuple[NonEmpty, ...], Field()] = ()

    @model_validator(mode="after")
    def ordered_references(self) -> ShadowLearningProposal:
        for values in (
            self.basis_trajectory_ids,
            self.basis_entry_version_ids,
            self.addressed_counterexample_trajectory_ids,
            self.falsification_test_trajectory_ids,
        ):
            if values != tuple(sorted(set(values))):
                raise ValueError("Learning proposal references must be unique and ordered")
        return self


ShadowLearningRejection = Literal[
    "capability_requires_meaning_assessment",
    "unknown_basis_trajectory",
    "basis_entry_mismatch",
    "overlapping_basis_entries",
    "insufficient_independent_episodes",
    "counterexample_review_mismatch",
    "missing_independent_counterexample_search",
    "counterexample_not_addressed",
    "wrong_natural_owner",
    "duplicate_active_synthesized_meaning",
]


class ShadowLearningReceipt(Contract):
    """Digest-bound result of trusted shadow admission; ``would_write`` is always false."""

    shadow_learning_version: Literal[
        "shadow-learning-v1",
        "shadow-learning-v2",
        "shadow-learning-v3",
        "shadow-learning-v4",
        "shadow-learning-v5",
    ] = SHADOW_LEARNING_VERSION
    candidate_id: NonEmpty
    context_digest: Digest
    proposal_digest: Digest
    disposition: Literal["candidate", "rejected"]
    rejection_reasons: tuple[str, ...]
    natural_owner_id: ObjectId
    independent_episode_count: Annotated[int, Field(ge=0)] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    assessed_grounding_case_count: Annotated[int, Field(ge=0)] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    basis_trajectory_ids: tuple[NonEmpty, ...]
    basis_entry_version_ids: tuple[NonEmpty, ...]
    reviewed_counterexample_trajectory_ids: tuple[NonEmpty, ...]
    found_counterexample_trajectory_ids: tuple[NonEmpty, ...]
    reviewed_falsification_test_trajectory_ids: tuple[NonEmpty, ...] = ()
    would_write: Literal[False] = False
    receipt_digest: Digest

    @model_validator(mode="after")
    def coherent_receipt(self) -> ShadowLearningReceipt:
        if self.shadow_learning_version in {"shadow-learning-v4", "shadow-learning-v5"}:
            if (
                self.independent_episode_count is not None
                or self.assessed_grounding_case_count is None
            ):
                raise ValueError("v4/v5 record model-assessed cases, not certified independence")
        elif (
            self.independent_episode_count is None or self.assessed_grounding_case_count is not None
        ):
            raise ValueError("Historical receipt requires its original episode count")
        if (self.disposition == "candidate") != (not self.rejection_reasons):
            raise ValueError("Shadow Learning disposition must agree with rejection reasons")
        if self.receipt_digest != _receipt_digest(self):
            raise ValueError("Shadow Learning receipt digest does not match")
        return self


class LearningStateTransition(Contract):
    """One explicitly invoked synthesized transition that already passed trusted admission."""

    observed_through_sequence: Annotated[int, Field(ge=0)] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    observed_object_ids: tuple[ObjectId, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )
    tenant_id: TenantId
    learning_invocation_id: RunId
    principal: PrincipalContext
    context: ShadowLearningContext
    proposal: ShadowLearningProposal
    admission_receipt: ShadowLearningReceipt
    effect: ObjectLocalStateEffect

    @model_validator(mode="after")
    def admitted_transition(self) -> LearningStateTransition:
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("Learning Principal and tenant must match")
        if assess_shadow_learning_candidate(self.context, self.proposal) != self.admission_receipt:
            raise ValueError("Learning transition changed its trusted admission")
        if self.admission_receipt.disposition != "candidate":
            raise ValueError("rejected Learning cannot write synthesized State")
        if self.effect.effect_ordinal != 1 or len(self.effect.entry_mutations) != 1:
            raise ValueError("one Learning invocation applies exactly one State transition")
        mutation = self.effect.entry_mutations[0]
        if (
            self.context.assessment_operation is not None
            and mutation.operation != self.context.assessment_operation
        ):
            raise ValueError("Learning transition changed its assessed operation")
        if self.effect.object_id != self.admission_receipt.natural_owner_id:
            raise ValueError("Learning transition changed its natural owner")
        if self.effect.access_scope_digest != self.context.access_scope_digest:
            raise ValueError("Learning transition changed its access scope")
        if mutation.formation_mode != "synthesized":
            raise ValueError("Learning transition requires synthesized formation")
        if mutation.learning_receipt_digest != self.admission_receipt.receipt_digest:
            raise ValueError("Learning transition changed its receipt lineage")
        if mutation.basis_state_entry_version_ids != self.admission_receipt.basis_entry_version_ids:
            raise ValueError("Learning transition changed its State basis")
        if mutation.dimension != self.proposal.dimension:
            raise ValueError("Learning transition changed its admitted dimension")
        if (
            self.proposal.dimension is not None
            and mutation.predecessor_version_id != self.proposal.target_entry_version_id
        ):
            raise ValueError("Learning transition changed its admitted lifecycle target")
        if (
            mutation.operation in {"add", "revise"}
            and mutation.statement != self.proposal.statement
        ):
            raise ValueError("Learning transition changed its admitted statement")
        if mutation.operation != "close" and mutation.capability != self.proposal.capability:
            raise ValueError("Learning transition changed its admitted capability")
        formation = self.effect.formation_context
        if (
            formation.formation_mode != "synthesized"
            or formation.learning_receipt_digest != self.admission_receipt.receipt_digest
            or formation.turn_request_digest != self.admission_receipt.proposal_digest
        ):
            raise ValueError("Learning transition formation does not match its admission")
        return self


class LearningStateWriteOutcome(Contract):
    """Durable acknowledgement for one provider-free Learning invocation."""

    tenant_id: TenantId
    learning_invocation_id: RunId
    admission_receipt_digest: Digest
    object_state_receipt: ObjectLocalStateReceipt
    completed_at: datetime
    replayed: bool = False


class LearningModelRequest(Contract):
    """One frozen bounded cohort presented to the Learning model."""

    learning_runtime_version: Literal["learning-runtime-v1", "learning-runtime-v2"] = (
        LEARNING_RUNTIME_VERSION
    )
    prompt_version: Literal["learning-prompt-v1", "learning-prompt-v2"] = LEARNING_PROMPT_VERSION
    learning_run_id: RunId
    trajectories: Annotated[tuple[LearningTrajectory, ...], Field(min_length=1)]
    eligible_owner_ids_nearest_first: Annotated[
        tuple[ObjectId, ...], Field(min_length=1, max_length=8)
    ]
    active_synthesized_entries: Annotated[
        tuple[ActiveSynthesizedEntry, ...], Field(max_length=16)
    ] = ()

    @model_validator(mode="after")
    def frozen_selection(self) -> LearningModelRequest:
        trajectory_ids = tuple(item.trajectory_id for item in self.trajectories)
        if trajectory_ids != tuple(sorted(set(trajectory_ids))):
            raise ValueError("Learning model trajectories must be unique and ordered")
        scopes = {item.access_scope_digest for item in self.trajectories}
        if len(scopes) != 1:
            raise ValueError("Learning model trajectories must share one access scope")
        if len(self.eligible_owner_ids_nearest_first) != len(
            set(self.eligible_owner_ids_nearest_first)
        ):
            raise ValueError("Learning model owner candidates must be unique")
        return self


class LearningModelOutput(Contract):
    """Strict semantic decision returned by one Learning model call."""

    assessment: LearningMeaningAssessment | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    decision: Literal["no_candidate", "transition"]
    operation: Literal["add", "revise", "close"] | None = None
    capability: CapabilityAssessment | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    dimension: Annotated[str, Field(min_length=1, max_length=200)] | None = None
    statement: Annotated[str, Field(min_length=1)] | None = None
    owner_object_id: ObjectId | None = None
    target_entry_version_id: str | None = None
    basis_trajectory_ids: Annotated[tuple[NonEmpty, ...], Field()] = ()
    basis_entry_version_ids: Annotated[tuple[NonEmpty, ...], Field(max_length=64)] = ()
    counterexample_trajectory_ids: Annotated[tuple[NonEmpty, ...], Field()] = ()
    close_disposition: ObjectLocalStateCloseDisposition | None = None
    close_reason: Annotated[str, Field(min_length=1)] | None = None
    reason: Annotated[str, Field(min_length=1)]

    @field_validator(
        "basis_trajectory_ids",
        "basis_entry_version_ids",
        "counterexample_trajectory_ids",
        mode="before",
    )
    @classmethod
    def canonicalize_references(cls, value: object) -> object:
        if isinstance(value, (list, tuple)) and all(isinstance(item, str) for item in value):
            return tuple(sorted(value))
        return value

    @model_validator(mode="after")
    def complete_decision(self) -> LearningModelOutput:
        for values in (
            self.basis_trajectory_ids,
            self.basis_entry_version_ids,
            self.counterexample_trajectory_ids,
        ):
            if len(values) != len(set(values)):
                raise ValueError("Learning model references must be unique")
        proposal_fields = (
            self.capability,
            self.operation,
            self.dimension,
            self.statement,
            self.owner_object_id,
            self.target_entry_version_id,
            self.basis_trajectory_ids,
            self.basis_entry_version_ids,
            self.counterexample_trajectory_ids,
            self.close_disposition,
            self.close_reason,
        )
        if self.decision == "no_candidate":
            if any(proposal_fields):
                raise ValueError("no_candidate must leave every transition field empty")
            return self
        if (
            self.operation is None
            or self.dimension is None
            or self.statement is None
            or self.owner_object_id is None
        ):
            raise ValueError(
                "Learning transition requires operation, dimension, statement and owner"
            )
        minimum = 2 if self.assessment is None else 1
        if len(self.basis_trajectory_ids) < minimum or len(self.basis_entry_version_ids) < minimum:
            raise ValueError("Learning transition requires multiple trajectory and State bases")
        if self.operation == "add":
            if self.target_entry_version_id is not None:
                raise ValueError("Learning add cannot target an existing entry")
            if self.close_disposition is not None or self.close_reason is not None:
                raise ValueError("Learning add cannot carry closure fields")
        elif self.operation == "revise":
            if self.target_entry_version_id is None:
                raise ValueError("Learning revise requires an active synthesized target")
            if self.close_disposition is not None or self.close_reason is not None:
                raise ValueError("Learning revise cannot carry closure fields")
        else:
            if self.target_entry_version_id is None:
                raise ValueError("Learning close requires an active synthesized target")
            if self.close_disposition is None or self.close_reason is None:
                raise ValueError("Learning close requires disposition and reason")
        return self


class LearningRunRequest(Contract):
    """Explicit incremental Learning execution; scheduling remains caller-owned."""

    tenant_id: TenantId
    learning_run_id: RunId
    learning_scope: NonEmpty
    principal: PrincipalContext
    min_meaningful_transitions: Annotated[int, Field(ge=2, le=64)] = 3
    max_meaningful_transitions: Annotated[int, Field(ge=3, le=64)] = 64

    @model_validator(mode="after")
    def coherent_request(self) -> LearningRunRequest:
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("Learning run Principal and tenant must match")
        if self.min_meaningful_transitions > self.max_meaningful_transitions:
            raise ValueError("Learning transition threshold exceeds its batch limit")
        return self


class LearningRunIndeterminate(RuntimeError):
    """A provider call may have completed without a durable response."""


class PostgresLearningStateWriter:
    """Journal and apply one already-admitted synthesized State transition."""

    def __init__(
        self,
        connect: ConnectionFactory,
        object_states: ObjectLocalStateStore,
        *,
        clock: Clock | None = None,
    ) -> None:
        self._connect = connect
        self._object_states = object_states
        self._clock = clock or SystemClock()

    def apply(self, transition: LearningStateTransition) -> LearningStateWriteOutcome:
        request_digest = _digest(transition.model_dump(mode="json"))
        config_digest = _digest({"learning_version": SHADOW_LEARNING_VERSION})
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            now = self._clock.now()
            cursor.execute(
                """
                INSERT INTO semantic_runs.runs (
                    tenant_id, semantic_run_id, mode, request_digest, context_digest,
                    config_digest, provider_id, model_version, prompt_version,
                    protocol_version, retrieval_version, visible_handles, status,
                    created_at, updated_at
                ) VALUES (
                    %s, %s, 'learning', %s, %s, %s, 'provider-free', 'none', 'none',
                    %s, 'preselected-state-trajectories', '[]'::jsonb, 'active', %s, %s
                )
                ON CONFLICT (tenant_id, semantic_run_id) DO NOTHING
                """,
                (
                    str(transition.tenant_id),
                    str(transition.learning_invocation_id),
                    request_digest,
                    transition.admission_receipt.context_digest,
                    config_digest,
                    SHADOW_LEARNING_VERSION,
                    now,
                    now,
                ),
            )
            cursor.execute(
                """
                SELECT mode, request_digest, context_digest, config_digest, status,
                       terminal_outcome
                FROM semantic_runs.runs
                WHERE tenant_id = %s AND semantic_run_id = %s
                FOR UPDATE
                """,
                (str(transition.tenant_id), str(transition.learning_invocation_id)),
            )
            row = cursor.fetchone()
            if row is None:
                raise SemanticJournalError("Learning invocation receipt is missing")
            expected = (
                "learning",
                request_digest,
                transition.admission_receipt.context_digest,
                config_digest,
            )
            actual = (
                row["mode"],
                row["request_digest"],
                row["context_digest"],
                row["config_digest"],
            )
            if actual != expected:
                raise SemanticRunConflict("Learning invocation replay changed its transition")
            if row["status"] == "completed":
                outcome = LearningStateWriteOutcome.model_validate_json(
                    json.dumps(row["terminal_outcome"])
                )
                return outcome.model_copy(update={"replayed": True})

        state_receipt = self._object_states.apply_effects(
            transition.tenant_id,
            transition.learning_invocation_id,
            transition.principal,
            (transition.effect,),
            write_authority="synthesized",
            observed_through_sequence=transition.observed_through_sequence,
            observed_object_ids=transition.observed_object_ids,
        )
        outcome = LearningStateWriteOutcome(
            tenant_id=transition.tenant_id,
            learning_invocation_id=transition.learning_invocation_id,
            admission_receipt_digest=transition.admission_receipt.receipt_digest,
            object_state_receipt=state_receipt,
            completed_at=self._clock.now(),
        )
        with self._connect() as connection, connection.transaction():
            row = connection.execute(
                """
                SELECT mode, request_digest, status, terminal_outcome
                FROM semantic_runs.runs
                WHERE tenant_id = %s AND semantic_run_id = %s
                FOR UPDATE
                """,
                (str(transition.tenant_id), str(transition.learning_invocation_id)),
            ).fetchone()
            if row is None:
                raise SemanticJournalError("Learning invocation receipt is missing")
            if row[0] != "learning" or row[1] != request_digest:
                raise SemanticRunConflict("Learning invocation changed before acknowledgement")
            if row[2] == "completed":
                existing = LearningStateWriteOutcome.model_validate_json(json.dumps(row[3]))
                if existing.model_dump(exclude={"completed_at", "replayed"}) != outcome.model_dump(
                    exclude={"completed_at", "replayed"}
                ):
                    raise SemanticRunConflict("terminal Learning outcome changed")
                return existing.model_copy(update={"replayed": True})
            connection.execute(
                """
                UPDATE semantic_runs.runs
                SET status = 'completed', terminal_outcome = %s::jsonb, updated_at = %s
                WHERE tenant_id = %s AND semantic_run_id = %s
                """,
                (
                    outcome.model_dump_json(),
                    outcome.completed_at,
                    str(transition.tenant_id),
                    str(transition.learning_invocation_id),
                ),
            )
        return outcome


def counterexample_review_digest(review: LearningCounterexampleReview) -> str:
    """Bind a proposal to the exact trusted counterexample review it was shown."""

    payload = review.model_dump(mode="json")
    if not review.falsification_test_trajectory_ids:
        payload.pop("falsification_test_trajectory_ids")
    return _digest(payload)


def learning_trajectory_from_state_records(
    *,
    trajectory_id: str,
    episode_id: str,
    access_scope_digest: str,
    records: tuple[ObjectLocalStateRecord, ...],
) -> LearningTrajectory:
    """Project exact visible State-entry versions from already-authorized history records."""

    if not records:
        raise ValueError("Learning trajectory requires at least one State record")
    keys = tuple((str(item.object_id), item.state_version) for item in records)
    if keys != tuple(sorted(set(keys))):
        raise ValueError("Learning State records must be unique and ordered")
    if any(item.state_contract_version != 2 for item in records):
        raise ValueError("Learning trajectories require State-entry records")
    entries = tuple(
        sorted(
            (
                LearningStateEntryVersion(
                    object_id=record.object_id,
                    state_version=record.state_version,
                    state_effect_digest=record.effect_digest,
                    entry_version_id=entry.entry_version_id,
                    predecessor_entry_version_id=entry.predecessor_version_id,
                    dimension=entry.dimension,
                    statement=entry.statement,
                )
                for record in records
                for entry in record.active_entries
                if entry.dimension is not None
            ),
            key=lambda item: (str(item.object_id), item.state_version, item.entry_version_id),
        )
    )
    if not entries:
        raise ValueError("Learning trajectory requires a visible active State entry")
    return LearningTrajectory(
        trajectory_id=trajectory_id,
        episode_id=episode_id,
        access_scope_digest=access_scope_digest,
        entries=entries,
    )


def assess_shadow_learning_candidate(
    context: ShadowLearningContext,
    proposal: ShadowLearningProposal,
) -> ShadowLearningReceipt:
    """Assess one proposal structurally and return a non-writing, replayable receipt."""

    if context.assessment is not None:
        return _assess_meaning_candidate(context, proposal)

    trajectories = {item.trajectory_id: item for item in context.trajectories}
    selected = tuple(
        trajectories[trajectory_id]
        for trajectory_id in proposal.basis_trajectory_ids
        if trajectory_id in trajectories
    )
    reasons: list[ShadowLearningRejection] = []
    if proposal.capability is not None:
        reasons.append("capability_requires_meaning_assessment")
    if len(selected) != len(proposal.basis_trajectory_ids):
        reasons.append("unknown_basis_trajectory")

    expected_entry_ids = tuple(
        sorted({entry.entry_version_id for item in selected for entry in item.entries})
    )
    if proposal.basis_entry_version_ids != expected_entry_ids:
        reasons.append("basis_entry_mismatch")

    selected_entry_ids = [{entry.entry_version_id for entry in item.entries} for item in selected]
    if any(
        left & right
        for ordinal, left in enumerate(selected_entry_ids)
        for right in selected_entry_ids[ordinal + 1 :]
    ):
        reasons.append("overlapping_basis_entries")

    independent_episode_count = len({item.episode_id for item in selected})
    if independent_episode_count < 2:
        reasons.append("insufficient_independent_episodes")

    review = context.counterexample_review
    if proposal.counterexample_review_digest != counterexample_review_digest(review):
        reasons.append("counterexample_review_mismatch")
    explicit_falsification_tests = set(proposal.falsification_test_trajectory_ids)
    if explicit_falsification_tests:
        has_falsification_test = explicit_falsification_tests == set(
            review.falsification_test_trajectory_ids
        )
    else:
        has_falsification_test = bool(
            set(review.reviewed_trajectory_ids) - set(proposal.basis_trajectory_ids)
        )
    if not has_falsification_test:
        reasons.append("missing_independent_counterexample_search")
    if set(proposal.addressed_counterexample_trajectory_ids) != set(
        review.counterexample_trajectory_ids
    ):
        reasons.append("counterexample_not_addressed")

    natural_owner_id = context.eligible_owner_ids_nearest_first[0]
    if proposal.owner_object_id != natural_owner_id:
        reasons.append("wrong_natural_owner")

    duplicate = (
        any(
            item.owner_object_id == natural_owner_id
            and _normalize(item.statement) == _normalize(proposal.statement)
            for item in context.active_synthesized_entries
        )
        if proposal.dimension is None
        else any(
            item.owner_object_id == natural_owner_id
            and item.entry_version_id != proposal.target_entry_version_id
            and item.dimension is not None
            and _normalize(item.dimension) == _normalize(proposal.dimension)
            for item in context.active_synthesized_entries
        )
    )
    if duplicate:
        reasons.append("duplicate_active_synthesized_meaning")

    receipt_version = (
        SCIENTIFIC_SHADOW_LEARNING_VERSION
        if proposal.falsification_test_trajectory_ids
        else ("shadow-learning-v1" if proposal.dimension is None else SHADOW_LEARNING_VERSION)
    )
    provisional = ShadowLearningReceipt.model_construct(
        shadow_learning_version=receipt_version,
        candidate_id=proposal.candidate_id,
        context_digest=_digest(_shadow_context_payload(context, legacy=proposal.dimension is None)),
        proposal_digest=_digest(_shadow_proposal_payload(proposal)),
        disposition="candidate" if not reasons else "rejected",
        rejection_reasons=tuple(reasons),
        natural_owner_id=natural_owner_id,
        independent_episode_count=independent_episode_count,
        basis_trajectory_ids=proposal.basis_trajectory_ids,
        basis_entry_version_ids=proposal.basis_entry_version_ids,
        reviewed_counterexample_trajectory_ids=review.reviewed_trajectory_ids,
        found_counterexample_trajectory_ids=review.counterexample_trajectory_ids,
        reviewed_falsification_test_trajectory_ids=review.falsification_test_trajectory_ids,
        would_write=False,
        receipt_digest="0" * 64,
    )
    return ShadowLearningReceipt(
        **provisional.model_dump(exclude={"receipt_digest"}),
        receipt_digest=_receipt_digest(provisional),
    )


def _assess_meaning_candidate(
    context: ShadowLearningContext, proposal: ShadowLearningProposal
) -> ShadowLearningReceipt:
    """Versioned admission replays clause references and authority, not semantic truth."""
    assert context.assessment is not None and context.assessment_operation is not None
    observed = {
        entry.entry_version_id: entry.statement
        for history in context.trajectories
        for entry in history.entries
    }
    target = next(
        (
            entry
            for entry in context.active_synthesized_entries
            if entry.entry_version_id == proposal.target_entry_version_id
        ),
        None,
    )
    result = assess_learning_meaning(
        context.assessment,
        observed_statements=observed,
        related_entry_ids=frozenset(observed)
        | frozenset(entry.entry_version_id for entry in context.active_synthesized_entries),
        owner_ids=frozenset(context.eligible_owner_ids_nearest_first),
        operation=context.assessment_operation,
        target_entry_version_id=proposal.target_entry_version_id,
        target_owner_id=target.owner_object_id if target else None,
        include_assessed_provenance=context.assessment_provenance == "all_assessed",
    )
    reasons = list(result.rejection_reasons)
    expected_histories = tuple(
        sorted(
            history.trajectory_id
            for history in context.trajectories
            if any(
                entry.entry_version_id in result.basis_entry_version_ids
                for entry in history.entries
            )
        )
    )
    if (
        proposal.basis_entry_version_ids != result.basis_entry_version_ids
        or proposal.basis_trajectory_ids != expected_histories
    ):
        reasons.append("basis_entry_mismatch")
    if (
        target is not None
        and target.capability is not None
        and proposal.capability is None
        and context.assessment_operation != "close"
    ):
        reasons.append("capability_revision_requires_assessment")
    owner = target.owner_object_id if target else context.assessment.owner_object_id
    if proposal.owner_object_id != owner:
        reasons.append("learning_assessed_owner_changed")
    if target is not None and proposal.dimension != target.dimension:
        reasons.append("learning_lifecycle_dimension_changed")
    if proposal.counterexample_review_digest != counterexample_review_digest(
        context.counterexample_review
    ):
        reasons.append("counterexample_review_mismatch")
    if context.assessment_operation != "close" and any(
        entry.entry_version_id != proposal.target_entry_version_id
        and entry.owner_object_id == proposal.owner_object_id
        and (
            (
                entry.dimension is not None
                and proposal.dimension is not None
                and _normalize(entry.dimension) == _normalize(proposal.dimension)
            )
            or _normalize(entry.statement) == _normalize(proposal.statement)
        )
        for entry in context.active_synthesized_entries
    ):
        reasons.append("duplicate_active_synthesized_meaning")
    provisional = ShadowLearningReceipt.model_construct(
        shadow_learning_version=(
            "shadow-learning-v5"
            if context.assessment_provenance == "all_assessed"
            else "shadow-learning-v4"
        ),
        candidate_id=proposal.candidate_id,
        context_digest=_digest(_shadow_context_payload(context, legacy=False)),
        proposal_digest=_digest(_shadow_proposal_payload(proposal)),
        disposition="rejected" if reasons else "candidate",
        rejection_reasons=tuple(sorted(set(reasons))),
        natural_owner_id=proposal.owner_object_id,
        independent_episode_count=None,
        assessed_grounding_case_count=result.assessed_grounding_case_count,
        basis_trajectory_ids=proposal.basis_trajectory_ids,
        basis_entry_version_ids=proposal.basis_entry_version_ids,
        reviewed_counterexample_trajectory_ids=context.counterexample_review.reviewed_trajectory_ids,
        found_counterexample_trajectory_ids=context.counterexample_review.counterexample_trajectory_ids,
        reviewed_falsification_test_trajectory_ids=context.counterexample_review.falsification_test_trajectory_ids,
        would_write=False,
        receipt_digest="0" * 64,
    )
    return ShadowLearningReceipt(
        **provisional.model_dump(exclude={"receipt_digest"}),
        receipt_digest=_receipt_digest(provisional),
    )


def make_shadow_learning_state_mutation(
    *,
    context: ShadowLearningContext,
    proposal: ShadowLearningProposal,
    receipt: ShadowLearningReceipt,
    owner_object_id: ObjectId,
    operation_ordinal: int,
    operation: Literal["add", "revise", "close"],
    dimension: str,
    entry_id: str,
    entry_version: int,
    entry_version_id: str,
    statement: str | None,
    basis_evidence_ids: tuple[EvidenceId, ...],
    grounded_object_ids: tuple[ObjectId, ...],
    predecessor_version_id: str | None,
    close_disposition: ObjectLocalStateCloseDisposition | None,
    close_reason: str | None,
) -> ObjectLocalStateEntryMutation:
    """Build one synthesized mutation only from the exact admitted shadow candidate."""

    if assess_shadow_learning_candidate(context, proposal) != receipt:
        raise ValueError("synthesized State mutation changed its Learning admission")
    if receipt.disposition != "candidate":
        raise ValueError("rejected shadow Learning cannot write synthesized State")
    if owner_object_id != receipt.natural_owner_id:
        raise ValueError("synthesized State mutation changed its natural owner")
    if context.assessment_operation is not None and operation != context.assessment_operation:
        raise ValueError("synthesized State changed its assessed operation")
    if operation in {"add", "revise"} and statement != proposal.statement:
        raise ValueError("synthesized State mutation changed its admitted statement")
    if dimension != proposal.dimension:
        raise ValueError("synthesized State mutation changed its admitted dimension")
    if predecessor_version_id != proposal.target_entry_version_id:
        raise ValueError("synthesized State mutation changed its admitted lifecycle target")
    if operation == "add" and proposal.target_entry_version_id is not None:
        raise ValueError("synthesized State add cannot target an existing entry")
    if operation in {"revise", "close"} and proposal.target_entry_version_id is None:
        raise ValueError("synthesized State lifecycle change requires its admitted target")
    if operation == "close" and statement is not None:
        raise ValueError("synthesized State closure cannot repeat a statement")
    if owner_object_id not in grounded_object_ids:
        raise ValueError("synthesized State mutation must ground its natural owner")
    return make_object_local_state_entry_mutation(
        operation_ordinal=operation_ordinal,
        operation=operation,
        dimension=dimension,
        entry_id=entry_id,
        entry_version=entry_version,
        entry_version_id=entry_version_id,
        statement=statement,
        basis_evidence_ids=basis_evidence_ids,
        grounded_object_ids=grounded_object_ids,
        capability=proposal.capability if operation != "close" else None,
        formation_mode="synthesized",
        basis_state_entry_version_ids=receipt.basis_entry_version_ids,
        learning_receipt_digest=receipt.receipt_digest,
        predecessor_version_id=predecessor_version_id,
        close_disposition=close_disposition,
        close_reason=close_reason,
    )


def _admit_learning_output(
    request: LearningModelRequest,
    output: LearningModelOutput,
    *,
    falsification_test_trajectory_ids: tuple[str, ...] = (),
) -> tuple[ShadowLearningContext, ShadowLearningProposal, ShadowLearningReceipt]:
    assert (
        output.owner_object_id is not None
        and output.dimension is not None
        and output.statement is not None
    )
    known_trajectories = tuple(item.trajectory_id for item in request.trajectories)
    if not set(output.counterexample_trajectory_ids) <= set(known_trajectories):
        raise ValueError("Learning output referenced an unissued counterexample trajectory")
    review = LearningCounterexampleReview(
        reviewed_trajectory_ids=tuple(sorted(known_trajectories)),
        counterexample_trajectory_ids=output.counterexample_trajectory_ids,
        falsification_test_trajectory_ids=falsification_test_trajectory_ids,
    )
    context = ShadowLearningContext(
        access_scope_digest=request.trajectories[0].access_scope_digest,
        assessment=output.assessment,
        assessment_provenance="all_assessed" if output.assessment is not None else None,
        assessment_operation=output.operation if output.assessment is not None else None,
        trajectories=request.trajectories,
        eligible_owner_ids_nearest_first=request.eligible_owner_ids_nearest_first,
        counterexample_review=review,
        active_synthesized_entries=request.active_synthesized_entries,
    )
    # Current assessed writes derive citation lineage from exact selected clauses. Models
    # need not duplicate that selection in legacy basis fields; admission checks each quote.
    cited_basis = (
        tuple(
            sorted(
                {
                    ref.entry_version_id
                    for case in output.assessment.cases
                    for ref in case.observations
                }
            )
        )
        if output.assessment is not None
        else output.basis_entry_version_ids
    )
    cited_histories = (
        tuple(
            sorted(
                history.trajectory_id
                for history in request.trajectories
                if any(entry.entry_version_id in cited_basis for entry in history.entries)
            )
        )
        if output.assessment is not None
        else output.basis_trajectory_ids
    )
    proposal = ShadowLearningProposal(
        candidate_id=f"{request.learning_run_id}:candidate",
        dimension=output.dimension,
        statement=output.statement,
        capability=output.capability,
        owner_object_id=output.owner_object_id,
        target_entry_version_id=output.target_entry_version_id,
        basis_trajectory_ids=cited_histories,
        basis_entry_version_ids=cited_basis,
        counterexample_review_digest=counterexample_review_digest(review),
        addressed_counterexample_trajectory_ids=output.counterexample_trajectory_ids,
        falsification_test_trajectory_ids=falsification_test_trajectory_ids,
    )
    return context, proposal, assess_shadow_learning_candidate(context, proposal)


def _normalize(value: str) -> str:
    return " ".join(value.casefold().split())


def _shadow_context_payload(
    context: ShadowLearningContext,
    *,
    legacy: bool,
) -> dict[str, Any]:
    payload = context.model_dump(mode="json")
    if not context.counterexample_review.falsification_test_trajectory_ids:
        payload["counterexample_review"].pop("falsification_test_trajectory_ids")
    if not legacy:
        return payload
    for trajectory in payload["trajectories"]:
        for entry in trajectory["entries"]:
            entry.pop("dimension", None)
    for entry in payload["active_synthesized_entries"]:
        entry.pop("dimension", None)
    return payload


def _shadow_proposal_payload(proposal: ShadowLearningProposal) -> dict[str, Any]:
    payload = proposal.model_dump(mode="json")
    if not proposal.falsification_test_trajectory_ids:
        payload.pop("falsification_test_trajectory_ids")
    if proposal.dimension is None:
        payload.pop("dimension", None)
        payload.pop("target_entry_version_id", None)
    return payload


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _receipt_digest(receipt: ShadowLearningReceipt) -> str:
    payload = receipt.model_dump(mode="json", exclude={"receipt_digest"})
    if receipt.shadow_learning_version in {"shadow-learning-v1", "shadow-learning-v2"}:
        payload.pop("reviewed_falsification_test_trajectory_ids")
    return _digest(payload)


def build_learning_state_transition(
    connect: ConnectionFactory,
    request: LearningRunRequest,
    output: LearningModelOutput,
    context: ShadowLearningContext,
    proposal: ShadowLearningProposal,
    receipt: ShadowLearningReceipt,
) -> LearningStateTransition:
    assert (
        output.operation is not None
        and output.dimension is not None
        and output.owner_object_id is not None
    )
    with (
        connect() as connection,
        connection.transaction(),
        connection.cursor(row_factory=dict_row) as cursor,
    ):
        cursor.execute(
            """
            SELECT * FROM semantic_runs.object_local_state_entry_versions
            WHERE tenant_id = %s AND entry_version_id = ANY(%s)
            ORDER BY entry_version_id
            """,
            (str(request.tenant_id), list(receipt.basis_entry_version_ids)),
        )
        basis_rows = cursor.fetchall()
        if len(basis_rows) != len(receipt.basis_entry_version_ids):
            raise ObjectLocalStateConflict("Learning State basis is incomplete")
        if any(row["formation_mode"] != "observed" for row in basis_rows):
            raise ObjectLocalStateConflict("Learning basis must be observed State")
        support = tuple(
            _entry_support_closure(cursor, request.tenant_id, row) for row in basis_rows
        )
        basis_evidence_ids = tuple(
            sorted({item for evidence, _ in support for item in evidence}, key=str)
        )
        if len(basis_evidence_ids) > state_evidence_capacity(
            receipt.basis_entry_version_ids
        ) or not _current_evidence_visible(
            cursor,
            request.tenant_id,
            request.principal,
            basis_evidence_ids,
        ):
            raise ObjectLocalStateConflict("Learning Evidence basis is unavailable")
        grounded_object_ids = tuple(
            sorted(
                {
                    output.owner_object_id,
                    *(item for _, objects in support for item in objects),
                },
                key=str,
            )
        )
        cursor.execute(
            """
            SELECT object_version FROM objects.objects
            WHERE tenant_id = %s AND object_id = %s
            """,
            (str(request.tenant_id), str(output.owner_object_id)),
        )
        object_row = cursor.fetchone()
        if object_row is None:
            raise ObjectLocalStateConflict("Learning owner is unavailable")
        cursor.execute(
            """
            SELECT * FROM semantic_runs.object_local_state_effects
            WHERE tenant_id = %s AND object_id = %s AND access_scope_digest = %s
            ORDER BY state_version DESC LIMIT 1
            """,
            (
                str(request.tenant_id),
                str(output.owner_object_id),
                context.access_scope_digest,
            ),
        )
        current = cursor.fetchone()
        active_ids = set(() if current is None else current["active_entry_version_ids"] or ())
        predecessor = None
        if output.target_entry_version_id is not None:
            cursor.execute(
                """
                SELECT * FROM semantic_runs.object_local_state_entry_versions
                WHERE tenant_id = %s AND entry_version_id = %s
                """,
                (str(request.tenant_id), output.target_entry_version_id),
            )
            predecessor = cursor.fetchone()
            if (
                predecessor is None
                or predecessor["formation_mode"] != "synthesized"
                or predecessor["dimension"] is None
                or predecessor["object_id"] != str(output.owner_object_id)
                or predecessor["entry_version_id"] not in active_ids
            ):
                raise ObjectLocalStateConflict(
                    "Learning lifecycle target is not active synthesized State"
                )
            if predecessor["dimension"] != output.dimension:
                raise ObjectLocalStateConflict(
                    "Learning lifecycle target changed its State dimension"
                )

    operation_ordinal = 1
    if output.operation == "add":
        entry_id = object_local_state_entry_id(
            request.tenant_id,
            request.learning_run_id,
            output.owner_object_id,
            operation_ordinal,
        )
        entry_version = 1
        predecessor_id = None
    else:
        assert predecessor is not None
        entry_id = predecessor["entry_id"]
        entry_version = int(predecessor["entry_version"]) + 1
        predecessor_id = predecessor["entry_version_id"]
    entry_version_id = object_local_state_entry_version_id(
        request.tenant_id,
        request.learning_run_id,
        output.owner_object_id,
        operation_ordinal,
    )
    mutation = make_shadow_learning_state_mutation(
        context=context,
        proposal=proposal,
        receipt=receipt,
        owner_object_id=output.owner_object_id,
        operation_ordinal=operation_ordinal,
        operation=output.operation,
        dimension=output.dimension,
        entry_id=entry_id,
        entry_version=entry_version,
        entry_version_id=entry_version_id,
        statement=None if output.operation == "close" else output.statement,
        basis_evidence_ids=basis_evidence_ids,
        grounded_object_ids=grounded_object_ids,
        predecessor_version_id=predecessor_id,
        close_disposition=output.close_disposition,
        close_reason=output.close_reason,
    )
    if predecessor_id is not None:
        active_ids.remove(predecessor_id)
    if output.operation != "close":
        active_ids.add(entry_version_id)
    effect = make_object_local_state_entry_effect(
        effect_ordinal=1,
        object_id=output.owner_object_id,
        expected_object_version=int(object_row["object_version"]),
        expected_state_version=0 if current is None else int(current["state_version"]),
        expected_prior_effect_digest=None if current is None else current["effect_digest"],
        supporting_evidence_ids=basis_evidence_ids,
        grounded_object_ids=grounded_object_ids,
        entry_mutations=(mutation,),
        active_entry_version_ids=tuple(active_ids),
        access_scope_digest=context.access_scope_digest,
        formation_context=ObjectLocalStateFormationContext(
            turn_request_digest=receipt.proposal_digest,
            formation_mode="synthesized",
            learning_receipt_digest=receipt.receipt_digest,
            model_evidence_ids=(),
        ),
    )
    return LearningStateTransition(
        tenant_id=request.tenant_id,
        learning_invocation_id=request.learning_run_id,
        principal=request.principal,
        context=context,
        proposal=proposal,
        admission_receipt=receipt,
        effect=effect,
    )
