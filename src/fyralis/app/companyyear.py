"""Application-level execution of the evaluation-only materialized CompanyYear corpus.

The runtime lane in this module accepts provider-shaped records, public entity/source catalogs,
and question prompts. Hidden facts, expected fragments, and oracle operations enter only the
post-runtime scorer. The bundled model is deliberately deterministic and provider-free: it proves
the execution path, not semantic quality, and cannot contact an external model.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import re
import resource
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import Annotated, Any

from psycopg import Connection
from psycopg.rows import dict_row
from pydantic import Field, JsonValue, model_validator

from fyralis.answering import GroundedAnswer, QuestionRequest
from fyralis.app import RuntimeApplication, compose_runtime
from fyralis.app.companyyear_bundle import (
    CorpusExecutionEvent,
    CorpusExecutionJournal,
    canary_batch_observations,
    runtime_trace_for_evidence_batch,
)
from fyralis.evaluation import (
    EARLY_ANSWERABILITY_ORDINALS,
    CanaryQualityStop,
    CanaryQualityThresholds,
    CorpusPartition,
    LongHorizonCheckpoint,
    LongHorizonEntity,
    LongHorizonFact,
    LongHorizonMaterializedCompany,
    LongHorizonMaterializedCorpus,
    LongHorizonOracleEvent,
    LongHorizonQuestion,
    LongHorizonSignal,
    LongHorizonSource,
    NativeSourceRecord,
    OracleOperation,
    RenderedPromptLimitExceeded,
    SemanticSlot,
    UsageAccounting,
    assess_canary_quality,
)
from fyralis.evidence import (
    AppendDisposition,
    SemanticRoute,
    SourceHead,
    classify_revision,
    stable_payload_digest,
)
from fyralis.foundation import (
    Contract,
    EvidenceId,
    ObjectId,
    PrincipalContext,
    PrincipalId,
    PropositionId,
    RunHandle,
    RunId,
    TenantId,
)
from fyralis.memory import MAX_MEMORY_READ_PAGE_SIZE, MemoryReader, Proposition
from fyralis.objects import (
    AddAliasRequest,
    AddSourceReferenceRequest,
    BindEvidenceRequest,
    BindingMutationResult,
    Mention,
    ObjectCommandConflict,
    ObjectKind,
    RegisterObjectRequest,
    ResolutionKind,
    SourceReferenceInput,
    normalize_alias,
)
from fyralis.retrieval import BootstrapMode, BootstrapRequest, EmbeddingTransport, RetrievalSnapshot
from fyralis.semantic_loop import (
    PROMPT_VERSION,
    PROTOCOL_VERSION,
    STATE_ONLY_PROMPT_VERSION,
    STATE_ONLY_PROTOCOL_VERSION,
    AbstainCall,
    AnswerCall,
    AnswerSegment,
    LearningModel,
    NoChangeCall,
    ObjectLocalStateCloseDisposition,
    ObjectLocalStateRevisionSupportMode,
    RememberCall,
    ReplaceCall,
    RunCapability,
    SameAsCall,
    ScientificLearningFrontierRequest,
    ScientificLearningModel,
    ScientificLearningSeedRequest,
    SearchCall,
    SemanticExecutionConfig,
    SemanticModel,
    SemanticPhase,
    SemanticTurnRequest,
    SemanticTurnResponse,
    StateEntryAdd,
    StateEntryClosure,
    StateEntryEpistemicForm,
    StateEntryKeep,
    StateEntryRevision,
    UpdateObjectStateCall,
)
from fyralis.workflows import (
    AssimilationBatchWorkResult,
    AssimilationStatus,
    AssimilationWorkResult,
    ReconciliationStatus,
)

ConnectionFactory = Callable[[], Connection[Any]]
NonEmpty = Annotated[str, Field(min_length=1)]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
_WORD = re.compile(r"[a-z0-9]+")
_QUOTED_QUESTION_CLAUSE = re.compile(r'"([^"\n]+)"')
_ISO_DATE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_LONG_DATE = re.compile(
    r"\b(january|february|march|april|may|june|july|august|september|october|"
    r"november|december)\s+(\d{1,2})(?:st|nd|rd|th)?[,]?\s+(\d{4})\b",
    re.IGNORECASE,
)
_MONTHS = {
    month: index
    for index, month in enumerate(
        (
            "january",
            "february",
            "march",
            "april",
            "may",
            "june",
            "july",
            "august",
            "september",
            "october",
            "november",
            "december",
        ),
        1,
    )
}
_PROJECT_STATUS = re.compile(
    r"\b(Project [A-F0-9]{6}) is "
    r"(queued|in review|blocked|watching|complete|needs follow-up)\b"
)
_INCIDENT_CAUSE_MARKERS = (
    "initially attributed to network saturation",
    "publicly acknowledged without a confirmed cause",
    "traced to an expired service credential rather than network saturation",
)


class CorpusExecutionError(RuntimeError):
    """The corpus could not make a trustworthy forward transition."""


class MutableCorpusClock:
    """Runtime clock advanced only to provider arrival and checkpoint boundaries."""

    def __init__(self, instant: datetime | None = None) -> None:
        self.instant = instant or datetime(2020, 1, 1, tzinfo=UTC)

    def now(self) -> datetime:
        return self.instant

    def advance_to(self, instant: datetime) -> None:
        if instant.tzinfo is None:
            raise ValueError("corpus clock requires timezone-aware instants")
        if instant < self.instant:
            raise ValueError("corpus clock cannot move backwards")
        self.instant = instant


class CorpusExecutionConfig(Contract):
    """Frozen runtime controls for one resumable corpus execution."""

    version: Annotated[int, Field(ge=1)] = 9
    assimilation_batch_size: Annotated[int, Field(ge=1, le=100)] = 10
    bootstrap_max_characters: Annotated[int, Field(ge=256, le=100_000)] = 40_000
    search_max_results: Annotated[int, Field(ge=1, le=100)] = 4
    search_max_characters: Annotated[int, Field(ge=256, le=100_000)] = 4_000
    worker_limit: Annotated[int, Field(ge=1, le=100)] = 100
    max_search_rounds: Annotated[int, Field(ge=0, le=4, exclude_if=lambda v: v == 2)] = 2
    search_before_finalization: bool = True
    provider_id: NonEmpty = "phase9-provider-free-corpus-control"
    model_version: NonEmpty = "native-runtime-mirror-v1"
    resolver_version: NonEmpty = "companyyear-exact-v1"
    live_model_enabled: bool = False
    reasoning_effort: str | None = None
    provider_timeout_seconds: Annotated[float, Field(gt=0)] = 120.0
    physical_call_limit: Annotated[int, Field(ge=0)] = 0
    continue_after_semantic_failure: bool = False
    canary_quality: CanaryQualityThresholds | None = None
    enforce_quality_stops: bool = True

    @model_validator(mode="after")
    def coherent_model_lane(self) -> CorpusExecutionConfig:
        if self.live_model_enabled:
            if self.reasoning_effort is None or self.physical_call_limit < 1:
                raise ValueError("live CompanyYear execution requires reasoning and a call limit")
        elif self.reasoning_effort is not None or self.physical_call_limit != 0:
            raise ValueError("provider-free CompanyYear execution cannot carry live-model controls")
        return self

    def digest(self) -> str:
        return _digest(self.model_dump(mode="json"))

    def semantic_config(self, *, state_only: bool = False) -> SemanticExecutionConfig:
        return SemanticExecutionConfig(
            provider_id=self.provider_id,
            model_version=self.model_version,
            prompt_version=STATE_ONLY_PROMPT_VERSION if state_only else PROMPT_VERSION,
            protocol_version=STATE_ONLY_PROTOCOL_VERSION if state_only else PROTOCOL_VERSION,
            bootstrap_max_characters=self.bootstrap_max_characters,
            max_search_rounds=self.max_search_rounds
            if state_only or self.search_before_finalization
            else 0,
            max_questions_per_search=4,
            search_max_results=self.search_max_results,
            search_max_characters=self.search_max_characters,
            max_protocol_corrections=1,
            max_semantic_repairs=1,
            max_actions_per_finalization=max(16, self.assimilation_batch_size * 4),
            max_evidence_references_per_finalization=max(64, self.assimilation_batch_size * 16),
            max_new_investigations_per_run=2,
            max_activated_investigations_per_run=3,
        )


class AssimilationBootstrapBatchEstimate(Contract):
    """Provider-free cost of one actual CompanyYear assimilation trigger neighborhood."""

    first_ordinal: Annotated[int, Field(ge=1)]
    last_ordinal: Annotated[int, Field(ge=1)]
    trigger_count: Annotated[int, Field(ge=1)]
    required_characters: Annotated[int, Field(ge=1)]
    long_document_count: Annotated[int, Field(ge=0)] = 0

    @model_validator(mode="after")
    def coherent_ordinals(self) -> AssimilationBootstrapBatchEstimate:
        if self.last_ordinal < self.first_ordinal:
            raise ValueError("bootstrap preflight ordinals must be ordered")
        return self


class CompanyYearEvidenceIdentityConflict(Contract):
    """One bounded sample of a provider revision identity carrying different immutable bytes."""

    source_instance_id: NonEmpty
    source_item_key: NonEmpty
    revision_key: NonEmpty
    first_ordinal: Annotated[int, Field(ge=1)]
    conflicting_ordinal: Annotated[int, Field(ge=1)]
    first_payload_digest: Digest
    conflicting_payload_digest: Digest

    @model_validator(mode="after")
    def ordered_occurrences(self) -> CompanyYearEvidenceIdentityConflict:
        if self.conflicting_ordinal <= self.first_ordinal:
            raise ValueError("Evidence identity conflicts must follow their first occurrence")
        return self


class CompanyYearBootstrapPreflight(Contract):
    """Compact budget report, including whether the frozen stream is ingest-executable."""

    partition: CorpusPartition
    batch_size: Annotated[int, Field(ge=1, le=100)]
    batch_count: Annotated[int, Field(ge=1)]
    trigger_count: Annotated[int, Field(ge=1)]
    maximum_required_characters: Annotated[int, Field(ge=1, le=100_000)]
    recommended_max_characters: Annotated[int, Field(ge=256, le=100_000)]
    batch_cost_digest: Digest
    long_document_batches: tuple[AssimilationBootstrapBatchEstimate, ...] = ()
    evidence_identity_conflict_count: Annotated[int, Field(ge=0)] = 0
    evidence_identity_conflict_samples: Annotated[
        tuple[CompanyYearEvidenceIdentityConflict, ...],
        Field(max_length=10),
    ] = ()
    executable: bool = True

    @model_validator(mode="after")
    def coherent_executability(self) -> CompanyYearBootstrapPreflight:
        if self.executable != (self.evidence_identity_conflict_count == 0):
            raise ValueError("CompanyYear preflight executability must reflect identity conflicts")
        if len(self.evidence_identity_conflict_samples) > self.evidence_identity_conflict_count:
            raise ValueError("Evidence conflict samples cannot exceed the conflict count")
        if self.evidence_identity_conflict_count and not self.evidence_identity_conflict_samples:
            raise ValueError("Evidence identity conflicts require at least one bounded sample")
        return self

    def fits(self, max_characters: int) -> bool:
        return self.executable and self.maximum_required_characters <= max_characters <= 100_000


class CompanyYearBootstrapPreflightError(CorpusExecutionError):
    """The frozen corpus cannot safely proceed to database or provider construction."""

    def __init__(self, message: str, preflight: CompanyYearBootstrapPreflight) -> None:
        super().__init__(message)
        self.preflight = preflight


class RuntimeQuestion(Contract):
    """Question input intentionally stripped of expected answers and fact keys."""

    question_id: NonEmpty
    after_ordinal: Annotated[int, Field(ge=1)]
    as_of: datetime
    principal_compartments: tuple[NonEmpty, ...] = ()
    question: NonEmpty


class RuntimeCheckpoint(Contract):
    """Checkpoint schedule that is safe to pass to the runtime lane."""

    checkpoint_id: NonEmpty
    after_ordinal: Annotated[int, Field(ge=1)]
    as_of: datetime
    questions: tuple[RuntimeQuestion, ...] = ()


class QuestionRuntimeObservation(Contract):
    question_id: NonEmpty
    answer_text: str | None = None
    citation_count: Annotated[int, Field(ge=0)] = 0
    cited_evidence_ids: tuple[NonEmpty, ...] = ()
    semantic_calls: Annotated[int, Field(ge=0)] = 0
    searches: Annotated[int, Field(ge=0)] = 0
    replayed: bool = False
    error_type: str | None = None
    error_message: str | None = None

    @model_validator(mode="after")
    def coherent_result(self) -> QuestionRuntimeObservation:
        if (self.answer_text is None) != (self.error_type is not None):
            raise ValueError("a question observation requires either an answer or an error")
        if (self.error_type is None) != (self.error_message is None):
            raise ValueError("question error type and message must appear together")
        return self


class CheckpointRuntimeObservation(Contract):
    checkpoint_id: NonEmpty
    after_ordinal: Annotated[int, Field(ge=1)]
    current_proposition_count: Annotated[int, Field(ge=0)]
    questions: tuple[QuestionRuntimeObservation, ...] = ()


class ExecutionCounters(Contract):
    native_records_read: Annotated[int, Field(ge=0)] = 0
    evidence_appends: Annotated[int, Field(ge=0)] = 0
    evidence_insertions: Annotated[int, Field(ge=0)] = 0
    evidence_duplicates: Annotated[int, Field(ge=0)] = 0
    assimilation_routes: Annotated[int, Field(ge=0)] = 0
    reconciliation_routes: Annotated[int, Field(ge=0)] = 0
    no_semantic_routes: Annotated[int, Field(ge=0)] = 0
    bindings_created: Annotated[int, Field(ge=0)] = 0
    bindings_ambiguous: Annotated[int, Field(ge=0)] = 0
    bindings_unresolved: Annotated[int, Field(ge=0)] = 0
    assimilation_workflows: Annotated[int, Field(ge=0)] = 0
    reconciliation_scopes: Annotated[int, Field(ge=0)] = 0
    semantic_calls: Annotated[int, Field(ge=0)] = 0
    searches: Annotated[int, Field(ge=0)] = 0
    questions: Annotated[int, Field(ge=0)] = 0
    question_errors: Annotated[int, Field(ge=0)] = 0
    assimilation_failures: Annotated[int, Field(ge=0)] = 0
    reconciliation_failures: Annotated[int, Field(ge=0)] = 0

    def plus(self, **increments: int) -> ExecutionCounters:
        values = self.model_dump()
        for key, amount in increments.items():
            if key not in values:
                raise ValueError(f"unknown execution counter {key!r}")
            if amount < 0:
                raise ValueError("execution counters cannot move backwards")
            values[key] += amount
        return ExecutionCounters.model_validate(values)


class CorpusExecutionState(Contract):
    schema_version: Annotated[int, Field(ge=1)] = 1
    execution_id: NonEmpty
    corpus_digest: Digest
    runtime_digest: Digest
    configuration_digest: Digest
    database_identity: Digest
    partition: CorpusPartition
    company_id: NonEmpty
    tenant_id: TenantId
    worker_compartments: tuple[NonEmpty, ...]
    next_ordinal: Annotated[int, Field(ge=1)] = 1
    total_ordinals: Annotated[int, Field(ge=1)]
    counters: ExecutionCounters = ExecutionCounters()
    checkpoints: tuple[CheckpointRuntimeObservation, ...] = ()
    quality_stop: CanaryQualityStop | None = None
    started_at: datetime
    updated_at: datetime
    completed_at: datetime | None = None

    @model_validator(mode="after")
    def coherent_position(self) -> CorpusExecutionState:
        if self.next_ordinal > self.total_ordinals + 1:
            raise ValueError("execution cursor exceeds the corpus")
        if self.completed_at is not None and self.next_ordinal != self.total_ordinals + 1:
            raise ValueError("only a fully consumed corpus can be complete")
        if self.completed_at is not None and self.quality_stop is not None:
            raise ValueError("a quality-stopped corpus cannot be complete")
        return self


class QuestionScore(Contract):
    question_id: NonEmpty
    required_fragments_found: Annotated[int, Field(ge=0)]
    required_fragment_count: Annotated[int, Field(ge=1)]
    forbidden_fragments_found: Annotated[int, Field(ge=0)]
    citation_count: Annotated[int, Field(ge=0)]
    semantic_slots_found: Annotated[int, Field(ge=0)] = 0
    semantic_slot_count: Annotated[int, Field(ge=0)] = 0
    passed: bool
    error_type: str | None = None


class CheckpointScore(Contract):
    checkpoint_id: NonEmpty
    after_ordinal: Annotated[int, Field(ge=1)]
    current_facts_matched: Annotated[int, Field(ge=0)]
    current_fact_count: Annotated[int, Field(ge=0)]
    current_facts_exact_matched: Annotated[int, Field(ge=0)] = 0
    stale_oracle_meanings_present: Annotated[int, Field(ge=0)]
    questions: tuple[QuestionScore, ...] = ()
    passed: bool


class StateCheckpointScore(CheckpointScore):
    scorer_version: NonEmpty = "companyyear-state-beliefs-v1"
    active_state_entry_count: Annotated[int, Field(ge=0)]


class CorpusExecutionReceipt(Contract):
    schema_version: Annotated[int, Field(ge=1)] = 1
    kind: NonEmpty = "phase9-companyyear-runtime-execution"
    execution_id: NonEmpty
    corpus_digest: Digest
    runtime_digest: Digest
    configuration_digest: Digest
    database_identity: Digest
    partition: CorpusPartition
    company_id: NonEmpty
    tenant_id: TenantId
    total_ordinals: Annotated[int, Field(ge=1)]
    next_ordinal: Annotated[int, Field(ge=1)]
    completed: bool
    counters: ExecutionCounters
    checkpoints: tuple[CheckpointScore, ...]
    quality_stop: CanaryQualityStop | None = None
    provider_id: NonEmpty
    model_version: NonEmpty
    external_model_calls: Annotated[int, Field(ge=0)] = 0
    live_llm_tests_run: bool = False
    system_quality_claim: bool = False
    oracle_access_phase: NonEmpty = "post-runtime-scoring-only"
    started_at: datetime
    finished_at: datetime
    model_usage: UsageAccounting = UsageAccounting()
    model_call_log_path: str | None = None
    physical_call_limit: Annotated[int, Field(ge=0)] = 0

    def digest(self) -> str:
        return _digest(self.model_dump(mode="json"))


class ProviderFreeCorpusModel:
    """Mechanical cited control model for exercising the real Semantic Loop.

    Its legacy mirror lane searches once when configured, mirrors each unseen trigger into Memory,
    uses exact semantic equality for corroboration, replaces directly affected revision targets,
    and answers from the best retrieved current Proposition. Its State-only lane mechanically
    maintains the latest visible Project status and the frozen demo's incident-cause lineage,
    originating entries only from signal types that allow native facts. It does not classify
    speech acts from free text. Its
    evidence-only scale lane emits no canonical semantic writes and answers from Retrieval. No lane
    is an oracle or a live-model quality baseline.
    """

    def __init__(
        self,
        *,
        search_before_finalization: bool = True,
        memory_writes: bool = True,
    ) -> None:
        self._search_before_finalization = search_before_finalization
        self._memory_writes = memory_writes

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        state_only = (
            RunCapability.OBJECT_STATE in request.capabilities
            and RunCapability.MEMORY_EDIT not in request.capabilities
        )
        if not self._memory_writes and request.mode.value != "question" and not state_only:
            return SemanticTurnResponse(
                calls=(
                    NoChangeCall(
                        reason=(
                            "Provider-free scale control leaves semantic interpretation in "
                            "Evidence; live semantic quality is qualified separately."
                        )
                    ),
                )
            )
        if request.mode.value == "question" and _best_question_state_entry(request) is not None:
            return self._answer(request)
        if (
            self._search_before_finalization
            and request.phase == SemanticPhase.INVESTIGATION
            and not request.search_results
            and request.remaining_search_rounds > 0
        ):
            return SemanticTurnResponse(
                calls=(SearchCall(questions=(self._search_question(request),)),)
            )
        if state_only:
            return self._maintain_object_state(request)
        if request.mode.value == "assimilate":
            return self._assimilate(request)
        if request.mode.value == "reconcile":
            return self._reconcile(request)
        return self._answer(request)

    @staticmethod
    def _maintain_object_state(request: SemanticTurnRequest) -> SemanticTurnResponse:
        evidence = {item.handle: item for item in request.context.visible_evidence}
        native_fact_types = {
            item.signal_type
            for item in request.signal_types
            if item.epistemic_ceiling == "governing_fact"
        }
        targets = set(request.object_state_target_handles)
        objects = {
            item.canonical_name: item.handle
            for item in request.context.resolved_objects
            if item.handle in targets
        }
        latest_status: dict[RunHandle, tuple[str, str, RunHandle, datetime | None, bool]] = {}
        latest_cause: dict[RunHandle, tuple[str, RunHandle, datetime | None, bool]] = {}
        for evidence_handle in request.context.trigger.evidence_handles:
            item = evidence.get(evidence_handle)
            if item is None:
                continue
            flags = set(item.quality_flags)
            explicit_revision = item.predecessor_revision_key is not None
            if "stale_replica" in flags or (
                "ambiguous_event_time" in flags and not explicit_revision
            ):
                continue
            effective_at = (
                None
                if "ambiguous_event_time" in flags
                else item.source_updated_at or item.source_created_at
            )
            for project_name, status in _PROJECT_STATUS.findall(item.content):
                object_handle = objects.get(project_name)
                if object_handle is not None:
                    prior = latest_status.get(object_handle)
                    if prior is None or (
                        effective_at is not None and (prior[3] is None or effective_at >= prior[3])
                    ):
                        latest_status[object_handle] = (
                            project_name,
                            status,
                            evidence_handle,
                            effective_at,
                            explicit_revision,
                        )
            if any(marker in item.content for marker in _INCIDENT_CAUSE_MARKERS):
                statement = item.content.removeprefix("Corroborating operational reference: ")
                for object_name, object_handle in objects.items():
                    if not object_name.startswith("Product ") or object_name not in statement:
                        continue
                    cause_prior = latest_cause.get(object_handle)
                    if cause_prior is None or (
                        effective_at is not None
                        and (cause_prior[2] is None or effective_at >= cause_prior[2])
                    ):
                        latest_cause[object_handle] = (
                            statement,
                            evidence_handle,
                            effective_at,
                            explicit_revision,
                        )

        states = {state.object_handle: state for state in request.object_local_states}
        calls: list[UpdateObjectStateCall] = []
        for object_handle, (
            project_name,
            status,
            evidence_handle,
            effective_at,
            explicit_revision,
        ) in sorted(latest_status.items(), key=lambda item: item[1][0]):
            state = states.get(object_handle)
            existing = next(
                (
                    entry
                    for entry in (() if state is None else state.entries)
                    if entry.dimension == "execution status"
                    or (
                        entry.dimension is None
                        and entry.statement.startswith(f"{project_name} ")
                        and "latest visible Evidence" in entry.statement
                    )
                ),
                None,
            )
            if effective_at is None and (existing is None or not explicit_revision):
                continue
            if (
                effective_at is not None
                and existing is not None
                and existing.effective_at is not None
                and effective_at < existing.effective_at
            ):
                continue
            if status == "complete":
                if existing is not None:
                    calls.append(
                        UpdateObjectStateCall(
                            object=object_handle,
                            close=(
                                StateEntryClosure(
                                    entry=existing.entry,
                                    disposition=ObjectLocalStateCloseDisposition.RESOLVED,
                                    reason=(
                                        f"{project_name} is complete according to the latest "
                                        "visible Evidence, so its prior status is no longer "
                                        "current."
                                    ),
                                    basis_evidence_handles=(evidence_handle,),
                                ),
                            ),
                        )
                    )
                continue
            statement = "Attributed report: " + (
                f"{project_name} currently needs follow-up according to the latest visible "
                "Evidence."
                if status == "needs follow-up"
                else (
                    f"{project_name} is currently {status} according to the latest visible "
                    "Evidence."
                )
            )
            if existing is None:
                if evidence[evidence_handle].signal_type not in native_fact_types:
                    continue
                calls.append(
                    UpdateObjectStateCall(
                        object=object_handle,
                        add=(
                            StateEntryAdd(
                                dimension="execution status",
                                epistemic_form=StateEntryEpistemicForm.ATTRIBUTED_REPORT,
                                statement=statement,
                                basis_evidence_handles=(evidence_handle,),
                            ),
                        ),
                    )
                )
            elif existing.statement != statement:
                calls.append(
                    UpdateObjectStateCall(
                        object=object_handle,
                        revise=(
                            StateEntryRevision(
                                entry=existing.entry,
                                support_mode=ObjectLocalStateRevisionSupportMode.REPLACE,
                                epistemic_form=StateEntryEpistemicForm.ATTRIBUTED_REPORT,
                                statement=statement,
                                basis_evidence_handles=(evidence_handle,),
                            ),
                        ),
                    )
                )
        for object_handle, (
            statement,
            evidence_handle,
            effective_at,
            explicit_revision,
        ) in sorted(latest_cause.items(), key=lambda item: item[1][0]):
            statement = f"Attributed report: {statement}"
            state = states.get(object_handle)
            existing = next(
                (
                    entry
                    for entry in (() if state is None else state.entries)
                    if entry.dimension == "availability incident cause attribution"
                ),
                None,
            )
            if effective_at is None and (existing is None or not explicit_revision):
                continue
            if (
                effective_at is not None
                and existing is not None
                and existing.effective_at is not None
                and effective_at < existing.effective_at
            ):
                continue
            if existing is None:
                if evidence[evidence_handle].signal_type not in native_fact_types:
                    continue
                calls.append(
                    UpdateObjectStateCall(
                        object=object_handle,
                        add=(
                            StateEntryAdd(
                                dimension="availability incident cause attribution",
                                epistemic_form=StateEntryEpistemicForm.ATTRIBUTED_REPORT,
                                statement=statement,
                                basis_evidence_handles=(evidence_handle,),
                            ),
                        ),
                    )
                )
            elif existing.statement != statement:
                calls.append(
                    UpdateObjectStateCall(
                        object=object_handle,
                        revise=(
                            StateEntryRevision(
                                entry=existing.entry,
                                support_mode=ObjectLocalStateRevisionSupportMode.REPLACE,
                                epistemic_form=StateEntryEpistemicForm.ATTRIBUTED_REPORT,
                                statement=statement,
                                basis_evidence_handles=(evidence_handle,),
                            ),
                        ),
                    )
                )
        return _provider_free_state_response(request, tuple(calls))

    @staticmethod
    def _search_question(request: SemanticTurnRequest) -> str:
        if request.context.trigger.question:
            return request.context.trigger.question[:1_000]
        evidence = {item.handle: item for item in request.context.visible_evidence}
        snippets = [
            evidence[handle].content
            for handle in request.context.trigger.evidence_handles
            if handle in evidence
        ]
        if snippets:
            return ("What current company understanding is affected by: " + snippets[0])[:1_000]
        return "What current company understanding is affected by this reconciliation?"

    @staticmethod
    def _assimilate(request: SemanticTurnRequest) -> SemanticTurnResponse:
        evidence = {item.handle: item for item in request.context.visible_evidence}
        current = _all_current_propositions(request)
        mutable = set(request.mutable_proposition_handles)
        actions: list[RememberCall | SameAsCall] = []
        for handle in request.context.trigger.evidence_handles:
            item = evidence[handle]
            normalized = _normalized_meaning(item.content)
            equivalent = next(
                (
                    proposition
                    for proposition in current
                    if proposition.handle in mutable
                    and _normalized_meaning(proposition.meaning) == normalized
                ),
                None,
            )
            if equivalent is None:
                actions.append(RememberCall(statement=f"{item.content} ⟦{handle.token}⟧"))
            else:
                actions.append(SameAsCall(target=equivalent.handle, evidence_handles=(handle,)))
        return _actions(actions)

    @staticmethod
    def _reconcile(request: SemanticTurnRequest) -> SemanticTurnResponse:
        trigger = request.context.trigger.evidence_handle
        if trigger is None:
            return SemanticTurnResponse(
                calls=(NoChangeCall(reason="No provider revision Evidence was issued."),)
            )
        evidence = {item.handle: item for item in request.context.visible_evidence}
        item = evidence[trigger]
        mutable = set(request.mutable_proposition_handles)
        targets = [
            proposition
            for proposition in request.context.directly_affected_propositions
            if proposition.handle in mutable and proposition.is_current
        ]
        if not targets:
            return _actions((RememberCall(statement=f"{item.content} ⟦{trigger.token}⟧"),))
        return _actions(
            tuple(
                ReplaceCall(
                    target=target.handle,
                    statement=f"{item.content} ⟦{trigger.token}⟧",
                )
                for target in targets
            )
        )

    @staticmethod
    def _answer(request: SemanticTurnRequest) -> SemanticTurnResponse:
        question = request.context.trigger.question or ""
        state_entry = _best_question_state_entry(request)
        if state_entry is not None:
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text=state_entry.statement,
                                factual=True,
                                citation_handles=state_entry.supporting_evidence_handles,
                                state_entry_version_ids=(state_entry.entry_version_id,)
                                if state_entry.entry_version_id
                                else (),
                            ),
                        ),
                        coverage_statement="Answer is limited to authorized active Object State.",
                    ),
                )
            )
        propositions = _all_current_propositions(request)
        if propositions:
            best = max(
                propositions,
                key=lambda item: _stable_text_score(question, item.meaning),
            )
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text=best.meaning,
                                factual=True,
                                citation_handles=(best.basis_evidence_handles[0],),
                            ),
                        ),
                        coverage_statement="Answer is limited to the retrieved current Memory.",
                    ),
                )
            )
        evidence = _all_visible_evidence(request)
        if "root cause" in question.casefold() and not any(
            any(marker in item.content for marker in _INCIDENT_CAUSE_MARKERS) for item in evidence
        ):
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text="The current incident root cause is not yet established.",
                                factual=False,
                            ),
                        ),
                        coverage_statement=(
                            "No authorized current causal attribution was available."
                        ),
                    ),
                )
            )
        if evidence:
            required_clauses = _exact_evidence_question_clauses(question)
            if required_clauses:
                evidence = tuple(
                    item
                    for item in evidence
                    if all(
                        clause in _normalized_meaning(item.content) for clause in required_clauses
                    )
                )
                if not evidence:
                    return SemanticTurnResponse(
                        calls=(
                            AbstainCall(
                                reason=(
                                    "No retrieved visible Evidence contains every quoted clause."
                                )
                            ),
                        )
                    )
                state_support = {
                    handle
                    for state in request.object_local_states
                    for entry in state.entries
                    for handle in entry.supporting_evidence_handles
                }
            else:
                state_support = set()
            best_evidence = max(
                evidence,
                key=lambda item: (
                    item.handle in state_support,
                    *_stable_text_score(question, item.content),
                    item.source_updated_at or item.source_created_at or item.recorded_at,
                    item.source_locator,
                ),
            )
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text=best_evidence.content,
                                factual=True,
                                citation_handles=(best_evidence.handle,),
                            ),
                        ),
                        coverage_statement="Answer is limited to the retrieved visible Evidence.",
                    ),
                )
            )
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(
                        AnswerSegment(
                            text="The retrieved context does not support a factual answer.",
                            factual=False,
                        ),
                    ),
                    coverage_statement="No supporting Evidence or Memory was retrieved.",
                ),
            )
        )


class CompanyYearCorpusExecutor:
    """Resumable native-record driver over the authoritative PostgreSQL composition."""

    def __init__(
        self,
        connect: ConnectionFactory,
        application: RuntimeApplication,
        clock: MutableCorpusClock,
        config: CorpusExecutionConfig,
    ) -> None:
        self._connect = connect
        self._application = application
        self._clock = clock
        self._config = config

    @classmethod
    def compose(
        cls,
        connect: ConnectionFactory,
        *,
        config: CorpusExecutionConfig | None = None,
        clock: MutableCorpusClock | None = None,
        model: SemanticModel | None = None,
        normal_write_capabilities: frozenset[RunCapability] | None = None,
        learning_model: LearningModel | None = None,
        scientific_learning_model: ScientificLearningModel | None = None,
        state_embedding_transport: EmbeddingTransport | None = None,
    ) -> CompanyYearCorpusExecutor:
        frozen = config or CorpusExecutionConfig()
        corpus_clock = clock or MutableCorpusClock()
        write_capabilities = (
            normal_write_capabilities
            if normal_write_capabilities is not None
            else frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE})
        )
        selected_model = model or ProviderFreeCorpusModel(
            search_before_finalization=frozen.search_before_finalization,
            memory_writes=RunCapability.MEMORY_EDIT in write_capabilities,
        )
        state_only = (
            RunCapability.OBJECT_STATE in write_capabilities
            and RunCapability.MEMORY_EDIT not in write_capabilities
        )
        application = compose_runtime(
            connect,
            selected_model,
            clock=corpus_clock,
            semantic_config=frozen.semantic_config(state_only=state_only),
            assimilation_batch_size=frozen.assimilation_batch_size,
            normal_write_capabilities=write_capabilities,
            learning_model=learning_model,
            scientific_learning_model=scientific_learning_model,
            state_embedding_transport=state_embedding_transport,
        )
        return cls(connect, application, corpus_clock, frozen)

    @property
    def application(self) -> RuntimeApplication:
        return self._application

    def execute_runtime(
        self,
        corpus_dir: Path,
        corpus: LongHorizonMaterializedCorpus,
        company: LongHorizonMaterializedCompany,
        schedule: tuple[RuntimeCheckpoint, ...],
        *,
        runtime_digest: str,
        database_identity: str,
        state_path: Path,
        execution_id: str,
        max_records: int | None = None,
        journal_path: Path | None = None,
    ) -> CorpusExecutionState:
        """Execute only runtime-visible records and safe question prompts.

        ``schedule`` cannot carry expected fragments, facts, operations, or gold answers. The
        method does not accept an oracle type, which makes the custody boundary reviewable.
        max_records=0 recovers pending work at the saved cursor without ingesting new records.
        """

        if max_records is not None and max_records < 0:
            raise ValueError("max_records must be nonnegative")
        if self._config.canary_quality is not None and journal_path is None:
            raise ValueError("CompanyYear quality gates require a durable execution journal")
        if self._application.scientific_learning_loop is not None and journal_path is None:
            raise ValueError("automatic Scientific Learning requires a durable execution journal")
        journal = CorpusExecutionJournal(journal_path, execution_id) if journal_path else None
        sources = _read_models(corpus_dir / company.sources.path, LongHorizonSource)
        source_by_key = {item.source_key: item for item in sources}
        entities = _read_models(corpus_dir / company.entities.path, LongHorizonEntity)
        state: CorpusExecutionState | None = None
        active_signal: LongHorizonSignal | None = None
        try:
            state = self._load_or_create_state(
                corpus,
                company,
                sources,
                runtime_digest=runtime_digest,
                database_identity=database_identity,
                state_path=state_path,
                execution_id=execution_id,
            )
            if journal is not None:
                journal.append(
                    "run_invocation",
                    "started",
                    corpus_time=state.updated_at,
                    details={
                        "next_ordinal": state.next_ordinal,
                        "total_ordinals": state.total_ordinals,
                        "resumed": state_path.exists(),
                    },
                )
            if state.quality_stop is not None:
                if journal is not None:
                    journal.append(
                        "run_invocation",
                        "partial",
                        corpus_time=state.updated_at,
                        details={
                            "next_ordinal": state.next_ordinal,
                            "quality_stop": state.quality_stop.model_dump(mode="json"),
                            "resumed_after_quality_stop": True,
                        },
                    )
                return state
            worker = _worker_principal_from_state(state)
            self._clock.advance_to(_first_arrival(corpus_dir, company, state))
            catalog_started = perf_counter()
            companyyear_object_id, entity_objects = self._register_catalog(
                state.tenant_id,
                company.company.company_id,
                sources,
                entities,
            )
            observed_author_references: dict[tuple[str, str], str] = {}
            if journal is not None:
                journal.append(
                    "catalog_registered",
                    "completed",
                    corpus_time=self._clock.now(),
                    details={
                        "source_count": len(sources),
                        "entity_count": len(entities),
                        "durations_ms": {
                            "catalog_registration": _elapsed_ms(catalog_started),
                        },
                    },
                )
            schedule_by_ordinal = {item.after_ordinal: item for item in schedule}
            completed_checkpoints = {item.checkpoint_id for item in state.checkpoints}
            processed_this_call = 0
            pending_in_chunk = 0
            quality_stopped = False
            state = self._drain_with_observation(state, worker, journal, "resume")
            _write_state(state_path, state)
            self._run_automatic_learning(
                state,
                worker,
                journal,
                fallback_owner_object_id=companyyear_object_id,
                through_ordinal=state.next_ordinal - 1,
            )

            records = _paired_runtime_records(corpus_dir, company)
            for native, signal in records:
                active_signal = signal
                if signal.ordinal < state.next_ordinal:
                    continue
                if signal.ordinal != state.next_ordinal:
                    raise CorpusExecutionError(
                        f"runtime stream skipped ordinal {state.next_ordinal}; saw {signal.ordinal}"
                    )
                if max_records is not None and processed_this_call >= max_records:
                    break
                self._clock.advance_to(signal.arrived_at)
                source = source_by_key.get(signal.source_key)
                if source is None:
                    raise CorpusExecutionError(
                        f"signal references unknown source {signal.source_key!r}"
                    )
                state, details = self._ingest_one(
                    state,
                    worker,
                    entity_objects,
                    observed_author_references,
                    native,
                    signal,
                    source,
                )
                if journal is not None:
                    journal.append(
                        "signal_processed",
                        "completed",
                        event_id=f"signal-{signal.ordinal:08d}-{signal.signal_id}",
                        corpus_time=self._clock.now(),
                        ordinal=signal.ordinal,
                        signal_id=signal.signal_id,
                        details=details,
                    )
                processed_this_call += 1
                pending_in_chunk += 1
                checkpoint = schedule_by_ordinal.get(signal.ordinal)
                chunk_full = pending_in_chunk >= self._config.assimilation_batch_size
                if chunk_full or checkpoint is not None:
                    try:
                        state = self._drain_with_observation(
                            state,
                            worker,
                            journal,
                            f"through-{signal.ordinal}",
                        )
                    except RenderedPromptLimitExceeded as error:
                        quality_stop = self._prompt_quality_stop(
                            state,
                            journal,
                            error,
                            signal.ordinal,
                        )
                        state = state.model_copy(
                            update={
                                "quality_stop": quality_stop,
                                "updated_at": self._clock.now(),
                            }
                        )
                        _write_state(state_path, state)
                        if journal is not None:
                            journal.append(
                                "quality_gate_stop",
                                "partial",
                                event_id=(f"quality-gate-stop-{quality_stop.last_completed_batch}"),
                                corpus_time=self._clock.now(),
                                ordinal=signal.ordinal,
                                signal_id=signal.signal_id,
                                details=quality_stop.model_dump(mode="json"),
                            )
                        quality_stopped = True
                        pending_in_chunk = 0
                        break
                    pending_in_chunk = 0
                if checkpoint is not None and checkpoint.checkpoint_id not in completed_checkpoints:
                    checkpoint_started = perf_counter()
                    observation, increments = self._observe_checkpoint(state, checkpoint)
                    state = state.model_copy(
                        update={
                            "checkpoints": (*state.checkpoints, observation),
                            "counters": state.counters.plus(**increments),
                            "updated_at": self._clock.now(),
                        }
                    )
                    completed_checkpoints.add(checkpoint.checkpoint_id)
                    if journal is not None:
                        journal.append(
                            "checkpoint_observed",
                            "completed",
                            event_id=f"checkpoint-{checkpoint.checkpoint_id}",
                            corpus_time=self._clock.now(),
                            ordinal=checkpoint.after_ordinal,
                            details={
                                "checkpoint": observation.model_dump(mode="json"),
                                "counter_increments": {
                                    key: value for key, value in increments.items()
                                },
                                "durations_ms": {
                                    "checkpoint": _elapsed_ms(checkpoint_started),
                                },
                                "process_resources": _resource_sample(),
                            },
                        )
                if chunk_full or checkpoint is not None:
                    _write_state(state_path, state)
                    assessed_stop = self._quality_stop(state, journal)
                    if assessed_stop is not None:
                        state = state.model_copy(
                            update={
                                "quality_stop": assessed_stop,
                                "updated_at": self._clock.now(),
                            }
                        )
                        _write_state(state_path, state)
                        if journal is not None:
                            journal.append(
                                "quality_gate_stop",
                                "partial",
                                event_id=(
                                    f"quality-gate-stop-{assessed_stop.last_completed_batch}"
                                ),
                                corpus_time=self._clock.now(),
                                ordinal=signal.ordinal,
                                signal_id=signal.signal_id,
                                details=assessed_stop.model_dump(mode="json"),
                            )
                        quality_stopped = True
                        break
                    active_signal = None
                    self._run_automatic_learning(
                        state,
                        worker,
                        journal,
                        fallback_owner_object_id=companyyear_object_id,
                        through_ordinal=signal.ordinal,
                    )

            active_signal = None
            if pending_in_chunk and not quality_stopped:
                try:
                    state = self._drain_with_observation(state, worker, journal, "final")
                except RenderedPromptLimitExceeded as error:
                    quality_stop = self._prompt_quality_stop(
                        state,
                        journal,
                        error,
                        max(1, state.next_ordinal - 1),
                    )
                    state = state.model_copy(
                        update={
                            "quality_stop": quality_stop,
                            "updated_at": self._clock.now(),
                        }
                    )
                    _write_state(state_path, state)
                    if journal is not None:
                        journal.append(
                            "quality_gate_stop",
                            "partial",
                            event_id=(f"quality-gate-stop-{quality_stop.last_completed_batch}"),
                            corpus_time=self._clock.now(),
                            details=quality_stop.model_dump(mode="json"),
                        )
                    quality_stopped = True
                pending_in_chunk = 0
                if not quality_stopped:
                    _write_state(state_path, state)
                    assessed_stop = self._quality_stop(state, journal)
                    if assessed_stop is not None:
                        state = state.model_copy(
                            update={
                                "quality_stop": assessed_stop,
                                "updated_at": self._clock.now(),
                            }
                        )
                        _write_state(state_path, state)
                        if journal is not None:
                            journal.append(
                                "quality_gate_stop",
                                "partial",
                                event_id=(
                                    f"quality-gate-stop-{assessed_stop.last_completed_batch}"
                                ),
                                corpus_time=self._clock.now(),
                                details=assessed_stop.model_dump(mode="json"),
                            )
                        quality_stopped = True
                    if not quality_stopped:
                        self._run_automatic_learning(
                            state,
                            worker,
                            journal,
                            fallback_owner_object_id=companyyear_object_id,
                            through_ordinal=state.next_ordinal - 1,
                        )
            completed_at = (
                self._clock.now()
                if not quality_stopped and state.next_ordinal == state.total_ordinals + 1
                else None
            )
            state = state.model_copy(
                update={"updated_at": self._clock.now(), "completed_at": completed_at}
            )
            _write_state(state_path, state)
            if journal is not None:
                journal.append(
                    "run_invocation",
                    "completed" if completed_at is not None else "partial",
                    corpus_time=self._clock.now(),
                    details={
                        "processed_this_invocation": processed_this_call,
                        "next_ordinal": state.next_ordinal,
                        "total_ordinals": state.total_ordinals,
                        "counters": state.counters.model_dump(mode="json"),
                        "quality_stop": (
                            None
                            if state.quality_stop is None
                            else state.quality_stop.model_dump(mode="json")
                        ),
                    },
                )
            return state
        except Exception as error:
            if state is not None:
                _write_state(state_path, state)
            if journal is not None:
                journal.append(
                    "signal_failed" if active_signal is not None else "run_failed",
                    "failed",
                    corpus_time=self._clock.now(),
                    ordinal=None if active_signal is None else active_signal.ordinal,
                    signal_id=None if active_signal is None else active_signal.signal_id,
                    details={
                        "error_type": type(error).__name__,
                        "error_message": str(error),
                        "next_ordinal": None if state is None else state.next_ordinal,
                        "process_resources": _resource_sample(),
                    },
                )
            raise

    def _quality_stop(
        self,
        state: CorpusExecutionState,
        journal: CorpusExecutionJournal | None,
    ) -> CanaryQualityStop | None:
        thresholds = self._config.canary_quality
        if thresholds is None or not self._config.enforce_quality_stops:
            return None
        assert journal is not None
        assessment = assess_canary_quality(
            canary_batch_observations(journal.path),
            thresholds,
            next_ordinal=state.next_ordinal,
        )
        return assessment.stop

    def _prompt_quality_stop(
        self,
        state: CorpusExecutionState,
        journal: CorpusExecutionJournal | None,
        error: RenderedPromptLimitExceeded,
        ordinal: int,
    ) -> CanaryQualityStop:
        thresholds = self._config.canary_quality
        if thresholds is None:
            raise error
        assert journal is not None
        completed = canary_batch_observations(journal.path)
        last_completed = (
            "no-completed-assimilation-batch" if not completed else completed[-1].batch_id
        )
        return CanaryQualityStop(
            reason="rendered_prompt_limit",
            window_start=ordinal,
            window_end=ordinal,
            failed_metrics=("rendered_prompt_maximum",),
            observed_values={"rendered_prompt_maximum": error.rendered_characters},
            configured_thresholds=thresholds,
            last_completed_batch=last_completed,
            next_ordinal=state.next_ordinal,
        )

    def ask_saved_question(
        self,
        state: CorpusExecutionState,
        question: str,
        *,
        principal_compartments: tuple[str, ...] | None = None,
        question_run_id: RunId | None = None,
        snapshot: RetrievalSnapshot | None = None,
    ) -> GroundedAnswer:
        """Ask a read-only question against the retained CompanyYear PostgreSQL state."""

        compartments = (
            state.worker_compartments if principal_compartments is None else principal_compartments
        )
        run_id = question_run_id or RunId(
            "companyyear-user-question-"
            + _digest(
                {
                    "execution_id": state.execution_id,
                    "next_ordinal": state.next_ordinal,
                    "question": question,
                    "compartments": compartments,
                }
            )[:32]
        )
        principal = PrincipalContext(
            tenant_id=state.tenant_id,
            principal_id=PrincipalId(f"companyyear-user-{run_id}"),
            compartments=frozenset(compartments),
            policy_version=1,
        )
        return self._application.answering.ask(
            QuestionRequest(
                tenant_id=state.tenant_id,
                question_run_id=run_id,
                principal=principal,
                question=question,
                snapshot=snapshot,
                config=self._config.semantic_config(),
            )
        )

    def _load_or_create_state(
        self,
        corpus: LongHorizonMaterializedCorpus,
        company: LongHorizonMaterializedCompany,
        sources: tuple[LongHorizonSource, ...],
        *,
        runtime_digest: str,
        database_identity: str,
        state_path: Path,
        execution_id: str,
    ) -> CorpusExecutionState:
        if state_path.exists():
            state = CorpusExecutionState.model_validate_json(state_path.read_text(encoding="utf-8"))
            expected = (
                corpus.corpus_digest,
                runtime_digest,
                self._config.digest(),
                database_identity,
                company.company.partition,
                company.company.company_id,
                execution_id,
            )
            actual = (
                state.corpus_digest,
                state.runtime_digest,
                state.configuration_digest,
                state.database_identity,
                state.partition,
                state.company_id,
                state.execution_id,
            )
            if actual != expected:
                raise CorpusExecutionError("saved execution state does not match this run")
            return state
        now = self._clock.now()
        safe_execution_id = _safe_token(execution_id)
        return CorpusExecutionState(
            execution_id=execution_id,
            corpus_digest=corpus.corpus_digest,
            runtime_digest=runtime_digest,
            configuration_digest=self._config.digest(),
            database_identity=database_identity,
            partition=company.company.partition,
            company_id=company.company.company_id,
            tenant_id=TenantId(
                f"companyyear-{company.company.company_id}-{safe_execution_id[:16]}"
            ),
            worker_compartments=tuple(
                sorted(
                    {
                        compartment
                        for source in sources
                        for compartment in source.default_compartments
                    }
                )
            ),
            total_ordinals=company.metrics.signal_count,
            started_at=now,
            updated_at=now,
        )

    def _register_catalog(
        self,
        tenant_id: TenantId,
        company_id: str,
        sources: tuple[LongHorizonSource, ...],
        entities: tuple[LongHorizonEntity, ...],
    ) -> tuple[ObjectId | None, dict[str, tuple[ObjectId, tuple[str, ...], ObjectKind]]]:
        for source in sources:
            self._application.evidence.register_source(source.descriptor(tenant_id, company_id))
        companyyear_object_id = None
        if self._application.scientific_learning_loop is not None:
            companyyear_object_id = self._application.objects.register(
                RegisterObjectRequest(
                    tenant_id=tenant_id,
                    kind=ObjectKind.ORGANIZATION,
                    canonical_name=f"CompanyYear {company_id}",
                ),
                f"companyyear-register-root-{_safe_token(company_id)}",
            ).object.object_id
        entity_objects: dict[str, tuple[ObjectId, tuple[str, ...], ObjectKind]] = {}
        for entity in entities:
            request = entity.register_request(tenant_id)
            result = self._application.objects.register(
                request,
                f"companyyear-register-{entity.entity_id}",
            )
            entity_objects[entity.entity_id] = (
                result.object.object_id,
                tuple(dict.fromkeys((entity.canonical_name, *entity.aliases, entity.entity_id))),
                request.kind,
            )
            aliases = (entity.entity_id, *entity.aliases)
            for alias in dict.fromkeys(aliases):
                self._application.objects.add_alias(
                    AddAliasRequest(
                        tenant_id=tenant_id,
                        object_id=result.object.object_id,
                        alias=alias,
                    ),
                    f"companyyear-alias-{entity.entity_id}-{_safe_token(alias)}",
                )
        return companyyear_object_id, entity_objects

    def _ingest_one(
        self,
        state: CorpusExecutionState,
        principal: PrincipalContext,
        entity_objects: dict[str, tuple[ObjectId, tuple[str, ...], ObjectKind]],
        observed_author_references: dict[tuple[str, str], str],
        native: NativeSourceRecord,
        signal: LongHorizonSignal,
        source: LongHorizonSource,
    ) -> tuple[CorpusExecutionState, dict[str, JsonValue]]:
        signal_started = perf_counter()
        normalization_started = perf_counter()
        candidate = signal.evidence_candidate(state.tenant_id, native)
        normalization_ms = _elapsed_ms(normalization_started)
        append_started = perf_counter()
        result = self._application.evidence.append(
            candidate,
            f"companyyear-append-{signal.signal_id}",
        )
        append_ms = _elapsed_ms(append_started)
        if candidate.author_locator is None:
            raise CorpusExecutionError("native CompanyYear Evidence has no author locator")
        author_entity_id = _catalog_entity_for_locator(
            candidate.author_locator,
            entity_objects,
            required_kind=ObjectKind.PERSON,
        )
        author = entity_objects[author_entity_id]
        if author[2] != ObjectKind.PERSON:
            raise CorpusExecutionError(
                f"resolved signal author {author_entity_id!r} is not a Person Object"
            )
        author_reference = SourceReferenceInput(
            source_instance_id=candidate.source_instance_id,
            namespace="author",
            value=candidate.author_locator,
        )
        author_reference_key = (
            str(author_reference.source_instance_id),
            author_reference.value,
        )
        known_author = observed_author_references.get(author_reference_key)
        author_reference_disposition = "seen_this_invocation"
        if known_author is None:
            mutation = self._application.objects.add_source_reference(
                AddSourceReferenceRequest(
                    tenant_id=state.tenant_id,
                    object_id=author[0],
                    source_reference=author_reference,
                ),
                "companyyear-author-reference-"
                + _digest(
                    {
                        "source_instance_id": str(author_reference.source_instance_id),
                        "namespace": author_reference.namespace,
                        "value": author_reference.value,
                    }
                )[:32],
            )
            observed_author_references[author_reference_key] = author_entity_id
            author_reference_disposition = mutation.disposition.value
        elif known_author != author_entity_id:
            raise CorpusExecutionError(
                "provider-native author reference maps to multiple CompanyYear entities: "
                f"{author_reference.source_instance_id}/{author_reference.value}"
            )
        binding_counts = Counter[str]()
        binding_observations: list[JsonValue] = []
        binding_started = perf_counter()
        if result.disposition != AppendDisposition.DUPLICATE:
            for candidate_entity_ids, mention in _mentions(candidate.content, entity_objects):
                is_author_mention = author_entity_id in candidate_entity_ids
                request = BindEvidenceRequest(
                    tenant_id=state.tenant_id,
                    evidence_id=result.evidence.evidence_id,
                    mention=mention,
                    resolver_version=self._config.resolver_version,
                    principal=principal,
                    source_reference=(author_reference if is_author_mention else None),
                )
                command_id = f"companyyear-bind-{signal.signal_id}-{mention.start}-{mention.end}"
                receipt_replayed = False
                try:
                    binding = self._application.objects.bind(request, command_id)
                except ObjectCommandConflict:
                    binding = self._validated_binding_receipt(
                        state.tenant_id,
                        candidate_entity_ids,
                        request,
                        command_id,
                        (
                            (author[0],)
                            if is_author_mention
                            else tuple(entity_objects[item][0] for item in candidate_entity_ids)
                        ),
                    )
                    receipt_replayed = True
                binding_counts[binding.binding.resolution_kind.value] += 1
                binding_observations.append(
                    {
                        "entity_id": (
                            author_entity_id if is_author_mention else candidate_entity_ids[0]
                        ),
                        "candidate_entity_ids": list(candidate_entity_ids),
                        "binding_id": binding.binding.binding_id,
                        "disposition": binding.disposition.value,
                        "resolution_kind": binding.binding.resolution_kind.value,
                        "object_ids": [str(item) for item in binding.binding.object_ids],
                        "mention": request.mention.model_dump(mode="json"),
                        "resolution_basis": (
                            "source_reference" if request.source_reference is not None else "name"
                        ),
                        "receipt_replayed": receipt_replayed,
                    }
                )
        bindings_ms = _elapsed_ms(binding_started)
        route_counter = {
            SemanticRoute.ASSIMILATE: "assimilation_routes",
            SemanticRoute.RECONCILE: "reconciliation_routes",
            SemanticRoute.NONE: "no_semantic_routes",
        }[result.semantic_route]
        counters = state.counters.plus(
            native_records_read=1,
            evidence_appends=1,
            evidence_insertions=int(result.disposition != AppendDisposition.DUPLICATE),
            evidence_duplicates=int(result.disposition == AppendDisposition.DUPLICATE),
            bindings_created=sum(binding_counts.values()),
            bindings_ambiguous=binding_counts[ResolutionKind.AMBIGUOUS.value],
            bindings_unresolved=binding_counts[ResolutionKind.UNRESOLVED.value],
            **{route_counter: 1},
        )
        updated = state.model_copy(
            update={
                "next_ordinal": signal.ordinal + 1,
                "counters": counters,
                "updated_at": self._clock.now(),
            }
        )
        native_payload_bytes = len(
            json.dumps(native.payload, sort_keys=True, separators=(",", ":")).encode()
        )
        return updated, {
            "source": {
                "source_key": source.source_key,
                "provider_name": source.provider_name,
                "category": source.category,
                "profile_version": native.profile_version,
                "object_type": native.object_type,
            },
            "native": {
                "payload_digest": native.payload_digest,
                "payload_bytes": native_payload_bytes,
                "delivery_id": native.delivery_id,
                "source_item_key": native.source_item_key,
                "revision_key": native.revision_key,
                "predecessor_revision_key": native.predecessor_revision_key,
                "duplicate_of_delivery_id": native.duplicate_of_delivery_id,
            },
            "normalized": {
                "signal_digest": _digest(signal.model_dump(mode="json")),
                "content_characters": len(candidate.content),
                "occurred_at": signal.occurred_at.isoformat(),
                "arrived_at": signal.arrived_at.isoformat(),
                "delivery_delay_seconds": (signal.arrived_at - signal.occurred_at).total_seconds(),
                "entity_ids": list(signal.entity_ids),
                "narrative_arc_id": signal.narrative_arc_id,
                "role": signal.role.value,
                "required_compartments": list(native.required_compartments),
            },
            "author_identity": {
                "entity_id": author_entity_id,
                "object_id": str(author[0]),
                "source_instance_id": str(author_reference.source_instance_id),
                "namespace": author_reference.namespace,
                "native_value": author_reference.value,
                "disposition": author_reference_disposition,
            },
            "evidence": {
                "evidence_id": str(result.evidence.evidence_id),
                "evidence_sequence": result.evidence.evidence_sequence,
                "stable_payload_digest": result.evidence.stable_payload_digest,
                "disposition": result.disposition.value,
                "semantic_route": result.semantic_route.value,
                "old_head_evidence_id": (
                    None
                    if result.old_head_evidence_id is None
                    else str(result.old_head_evidence_id)
                ),
                "new_head_evidence_id": (
                    None
                    if result.new_head_evidence_id is None
                    else str(result.new_head_evidence_id)
                ),
            },
            "bindings": binding_observations,
            "binding_counts": dict(binding_counts),
            "durations_ms": {
                "normalization": normalization_ms,
                "evidence_append": append_ms,
                "object_binding": bindings_ms,
                "signal_ingest_total": _elapsed_ms(signal_started),
            },
            "process_resources": _resource_sample(),
        }

    def _validated_binding_receipt(
        self,
        tenant_id: TenantId,
        entity_ids: tuple[str, ...],
        request: BindEvidenceRequest,
        command_id: str,
        expected_object_ids: tuple[ObjectId, ...],
    ) -> BindingMutationResult:
        """Validate an immutable signal binding after a legacy request-digest conflict."""

        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT command_kind, result_json
                FROM objects.object_command_receipts
                WHERE tenant_id = %s AND command_id = %s
                """,
                (str(tenant_id), command_id),
            )
            row = cursor.fetchone()
        if row is None or row["command_kind"] != "bind_evidence":
            raise CorpusExecutionError(
                f"committed CompanyYear binding command {command_id!r} changed kind or vanished"
            )
        try:
            result = BindingMutationResult.model_validate_json(
                json.dumps(row["result_json"], separators=(",", ":"))
            )
        except ValueError as error:
            raise CorpusExecutionError(
                f"committed CompanyYear binding command {command_id!r} has an invalid receipt"
            ) from error
        binding = result.binding
        exact_request_result = (
            binding.tenant_id == tenant_id
            and binding.evidence_id == request.evidence_id
            and binding.mention == request.mention
            and binding.resolver_version == request.resolver_version
        )
        expected_resolution = set(binding.object_ids) == set(expected_object_ids)
        if request.source_reference is not None:
            expected_resolution = len(binding.object_ids) == 1 and (
                binding.object_ids[0] in expected_object_ids
            )
        if not exact_request_result or not expected_resolution:
            raise CorpusExecutionError(
                "committed CompanyYear binding receipt conflicts with immutable signal "
                f"catalog candidates {entity_ids!r}"
            )
        return result

    def _drain_with_observation(
        self,
        state: CorpusExecutionState,
        principal: PrincipalContext,
        journal: CorpusExecutionJournal | None,
        label: str,
    ) -> CorpusExecutionState:
        started = perf_counter()
        before = state.counters.model_dump()
        updated = self._drain_pending(state, principal)
        after = updated.counters.model_dump()
        increments: dict[str, JsonValue] = {
            key: after[key] - before[key] for key in before if after[key] != before[key]
        }
        if journal is not None:
            journal.append(
                "worker_drain",
                "completed",
                corpus_time=self._clock.now(),
                details={
                    "label": label,
                    "next_ordinal": updated.next_ordinal,
                    "counter_increments": increments,
                    "durations_ms": {"worker_drain": _elapsed_ms(started)},
                    "process_resources": _resource_sample(),
                },
            )
            self._append_runtime_traces(journal, updated)
        return updated

    def _prepare_automatic_learning(
        self,
        state: CorpusExecutionState,
        principal: PrincipalContext,
        journal: CorpusExecutionJournal,
        *,
        fallback_owner_object_id: ObjectId | None,
        through_ordinal: int,
    ) -> None:
        """Freeze the optional obligation before the mandatory ingestion cursor is released."""
        loop = self._application.scientific_learning_loop
        if loop is None or through_ordinal < 1:
            return
        learning_run_id = RunId(
            f"companyyear-scientific-{_safe_token(state.execution_id)[:24]}-{through_ordinal:08d}"
        )
        self._automatic_learning_snapshot(
            state, principal, journal, through_ordinal=through_ordinal
        )
        loop.prepare_frontier(
            ScientificLearningFrontierRequest(
                tenant_id=state.tenant_id,
                learning_run_id=learning_run_id,
                learning_scope="companyyear-automatic-scientific-v1",
                principal=principal,
            )
        )
        journal.append(
            "automatic_learning_obligation",
            "pending",
            event_id=f"automatic-learning-obligation-{through_ordinal:08d}",
            corpus_time=self._clock.now(),
            ordinal=through_ordinal,
            details={
                "state": state.model_dump(mode="json"),
                "fallback_owner_object_id": (
                    str(fallback_owner_object_id) if fallback_owner_object_id is not None else None
                ),
            },
        )

    def _run_automatic_learning(
        self,
        state: CorpusExecutionState,
        principal: PrincipalContext,
        journal: CorpusExecutionJournal | None,
        *,
        fallback_owner_object_id: ObjectId | None,
        through_ordinal: int,
    ) -> None:
        loop = self._application.scientific_learning_loop
        if loop is None or through_ordinal < 1:
            return
        if journal is None:
            raise CorpusExecutionError(
                "automatic Scientific Learning requires the durable execution journal"
            )
        token = _safe_token(state.execution_id)
        learning_run_id = RunId(f"companyyear-scientific-{token[:24]}-{through_ordinal:08d}")
        event_id = f"automatic-learning-{through_ordinal:08d}"
        started = perf_counter()
        try:
            frontier = loop.run_frontier_once(
                ScientificLearningFrontierRequest(
                    tenant_id=state.tenant_id,
                    learning_run_id=learning_run_id,
                    learning_scope="companyyear-automatic-scientific-v1",
                    principal=principal,
                )
            )
            seed_outcomes: list[JsonValue] = []
            if frontier.seed_ids:
                snapshot = self._automatic_learning_snapshot(
                    state,
                    principal,
                    journal,
                    through_ordinal=through_ordinal,
                )
                seed_requests = tuple(
                    ScientificLearningSeedRequest(
                        tenant_id=state.tenant_id,
                        learning_scope="companyyear-automatic-scientific-v1",
                        principal=principal,
                        snapshot=snapshot,
                        seed_id=seed_id,
                        fallback_owner_object_id=fallback_owner_object_id,
                    )
                    for seed_id in frontier.seed_ids
                )
                outcomes = loop.run_seed_batch(seed_requests)
                if len(outcomes) != len(seed_requests):
                    raise CorpusExecutionError(
                        "automatic Learning seed batch changed its result count"
                    )
                for seed_id, outcome in zip(frontier.seed_ids, outcomes, strict=True):
                    if outcome is None:
                        raise CorpusExecutionError(
                            f"automatic Learning seed {seed_id!r} disappeared"
                        )
                    if outcome.seed_id != seed_id:
                        raise CorpusExecutionError(
                            "automatic Learning seed batch changed its result order"
                        )
                    seed_outcomes.append(outcome.model_dump(mode="json"))
            details: dict[str, JsonValue] = {
                "learning_run_id": str(learning_run_id),
                "through_ordinal": through_ordinal,
                "frontier": frontier.model_dump(mode="json"),
                "seed_outcomes": seed_outcomes,
                "durations_ms": {"automatic_learning": _elapsed_ms(started)},
                "process_resources": _resource_sample(),
            }
            persisted = journal.append(
                "automatic_learning_checkpoint",
                "completed",
                event_id=event_id,
                corpus_time=self._clock.now(),
                ordinal=through_ordinal,
                details=details,
            )
            if _stable_learning_replay(persisted.details) != _stable_learning_replay(details):
                raise CorpusExecutionError("automatic Learning replay changed its durable outcome")
        except Exception as error:
            journal.append(
                "automatic_learning_checkpoint",
                "failed",
                corpus_time=self._clock.now(),
                ordinal=through_ordinal,
                details={
                    "learning_run_id": str(learning_run_id),
                    "through_ordinal": through_ordinal,
                    "error_type": type(error).__name__,
                    "error_message": str(error),
                    "durations_ms": {"automatic_learning": _elapsed_ms(started)},
                    "process_resources": _resource_sample(),
                },
            )
            raise

    def _automatic_learning_snapshot(
        self,
        state: CorpusExecutionState,
        principal: PrincipalContext,
        journal: CorpusExecutionJournal,
        *,
        through_ordinal: int,
    ) -> RetrievalSnapshot:
        event_id = f"automatic-learning-snapshot-{through_ordinal:08d}"
        existing = journal._event(event_id)
        if existing is not None:
            value = existing.details.get("snapshot")
            if not isinstance(value, dict):
                raise CorpusExecutionError("automatic Learning snapshot journal is malformed")
            return RetrievalSnapshot.model_validate_json(json.dumps(value))
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT evidence_id FROM evidence.items
                WHERE tenant_id = %s AND access_compartments <@ %s::text[]
                ORDER BY evidence_sequence DESC LIMIT 1
                """,
                (str(state.tenant_id), sorted(principal.compartments)),
            ).fetchone()
        if row is None:
            raise CorpusExecutionError("automatic Learning has State but no visible Evidence")
        scope_id = RunId(
            f"companyyear-learning-snapshot-{_safe_token(state.execution_id)[:20]}-"
            f"{through_ordinal:08d}"
        )
        snapshot = self._application.retrieval.bootstrap(
            state.tenant_id,
            principal,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=scope_id,
                trigger_evidence_id=EvidenceId(row[0]),
            ),
        ).snapshot
        event = journal.append(
            "automatic_learning_snapshot",
            "completed",
            event_id=event_id,
            corpus_time=self._clock.now(),
            ordinal=through_ordinal,
            details={"snapshot": snapshot.model_dump(mode="json")},
        )
        value = event.details.get("snapshot")
        if not isinstance(value, dict):
            raise CorpusExecutionError("automatic Learning snapshot journal is malformed")
        return RetrievalSnapshot.model_validate_json(json.dumps(value))

    def _append_runtime_traces(
        self,
        journal: CorpusExecutionJournal,
        state: CorpusExecutionState,
    ) -> None:
        pending = journal.pending_signal_events()
        if not pending:
            return
        evidence_ids: list[str] = []
        for signal_event in pending:
            if signal_event.ordinal is None or signal_event.signal_id is None:
                raise CorpusExecutionError("signal event lacks its runtime identity")
            evidence = signal_event.details.get("evidence")
            if not isinstance(evidence, dict):
                raise CorpusExecutionError("signal event lacks its Evidence receipt")
            evidence_id = evidence.get("evidence_id")
            if not isinstance(evidence_id, str):
                raise CorpusExecutionError("signal event lacks its canonical Evidence ID")
            evidence_ids.append(evidence_id)
        with self._connect() as connection:
            membership_rows = connection.execute(
                """
                SELECT evidence_id, batch_id
                FROM workflow_assimilation.batch_members
                WHERE tenant_id = %s AND evidence_id = ANY(%s)
                """,
                (str(state.tenant_id), evidence_ids),
            ).fetchall()
        memberships: dict[str, str] = {}
        for evidence_id, batch_id in membership_rows:
            key = str(evidence_id)
            value = str(batch_id)
            if key in memberships and memberships[key] != value:
                raise CorpusExecutionError("Evidence crossed assimilation batches")
            memberships[key] = value
        grouped: dict[str, list[tuple[CorpusExecutionEvent, str]]] = {}
        for signal_event, evidence_id in zip(pending, evidence_ids, strict=True):
            batch_key = memberships.get(evidence_id)
            if batch_key is None:
                batch_key = hashlib.sha256(evidence_id.encode()).hexdigest()[:24]
            grouped.setdefault(batch_key, []).append((signal_event, evidence_id))
        for batch_key, members in grouped.items():
            trace_started = perf_counter()
            trace = runtime_trace_for_evidence_batch(
                self._connect,
                state.tenant_id,
                tuple(dict.fromkeys(evidence_id for _, evidence_id in members)),
            )
            trace["durations_ms"] = {"runtime_trace_export": _elapsed_ms(trace_started)}
            batch_trace_event_id = f"runtime-batch-trace-{batch_key}"
            journal.append(
                "runtime_batch_trace",
                "completed",
                event_id=batch_trace_event_id,
                corpus_time=self._clock.now(),
                details=trace,
            )
            for signal_event, evidence_id in members:
                journal.append(
                    "runtime_trace",
                    "completed",
                    event_id=f"runtime-trace-{signal_event.ordinal:08d}-{signal_event.signal_id}",
                    corpus_time=self._clock.now(),
                    ordinal=signal_event.ordinal,
                    signal_id=signal_event.signal_id,
                    details={
                        "batch_trace_event_id": batch_trace_event_id,
                        "evidence_id": evidence_id,
                    },
                )

    def _drain_pending(
        self,
        state: CorpusExecutionState,
        principal: PrincipalContext,
    ) -> CorpusExecutionState:
        increments: Counter[str] = Counter()
        for _ in range(10_000):
            activity = False
            assimilation = self._application.assimilation.run_once(
                state.tenant_id,
                principal,
                f"companyyear-assimilation-{state.execution_id}",
                limit=self._config.worker_limit,
                drain=True,
            )
            if assimilation:
                activity = True
                increments["assimilation_workflows"] += len(assimilation)
                for assimilation_result in assimilation:
                    outcome = _assimilation_outcome(assimilation_result)
                    status = (
                        assimilation_result.batch.status
                        if isinstance(assimilation_result, AssimilationBatchWorkResult)
                        else assimilation_result.job.status
                    )
                    if outcome is not None:
                        increments["semantic_calls"] += outcome.semantic_calls
                        increments["searches"] += outcome.searches
                    if status in {AssimilationStatus.RUNNING, AssimilationStatus.RETRYABLE}:
                        continue
                    if status != AssimilationStatus.COMPLETE:
                        last_error_code = (
                            assimilation_result.batch.last_error_code
                            if isinstance(assimilation_result, AssimilationBatchWorkResult)
                            else assimilation_result.job.last_error_code
                        )
                        rendered_characters = _rendered_prompt_limit_characters(last_error_code)
                        if (
                            rendered_characters is not None
                            and self._config.canary_quality is not None
                        ):
                            raise RenderedPromptLimitExceeded(
                                rendered_characters=rendered_characters,
                                limit=self._config.canary_quality.rendered_prompt_character_limit,
                            )
                        if not self._config.continue_after_semantic_failure:
                            raise CorpusExecutionError(f"assimilation terminated as {status.value}")
                        increments["assimilation_failures"] += 1
                    elif outcome is None:
                        raise CorpusExecutionError("complete assimilation lacks its outcome")
            routed = 0
            while (
                self._application.reconciliation.route_evidence_once(
                    state.tenant_id,
                    principal,
                    f"companyyear-reconcile-route-{state.execution_id}",
                )
                is not None
            ):
                routed += 1
            if routed:
                activity = True
                increments["reconciliation_scopes"] += routed
            reconciliation = self._application.reconciliation.work_once(
                state.tenant_id,
                principal,
                f"companyyear-reconcile-work-{state.execution_id}",
                limit=self._config.worker_limit,
            )
            if reconciliation:
                activity = True
                for reconciliation_result in reconciliation:
                    if reconciliation_result.outcome is not None:
                        increments["semantic_calls"] += reconciliation_result.outcome.semantic_calls
                        increments["searches"] += reconciliation_result.outcome.searches
                    if reconciliation_result.scope.status == ReconciliationStatus.FAILED:
                        if not self._config.continue_after_semantic_failure:
                            raise CorpusExecutionError(
                                f"reconciliation scope {reconciliation_result.scope.scope_id} "
                                "failed"
                            )
                        increments["reconciliation_failures"] += 1
            if not activity:
                break
        else:
            raise CorpusExecutionError("worker drain exceeded its progress bound")
        telemetry = self._application.reconciliation_store.telemetry(state.tenant_id)
        if (
            telemetry.failed_scopes or telemetry.unsettled_targets
        ) and not self._config.continue_after_semantic_failure:
            raise CorpusExecutionError("worker drain left failed or unsettled reconciliation")
        return state.model_copy(
            update={
                "counters": state.counters.plus(**increments),
                "updated_at": self._clock.now(),
            }
        )

    def _observe_checkpoint(
        self,
        state: CorpusExecutionState,
        checkpoint: RuntimeCheckpoint,
    ) -> tuple[CheckpointRuntimeObservation, dict[str, int]]:
        self._clock.advance_to(checkpoint.as_of)
        observations: list[QuestionRuntimeObservation] = []
        increments: Counter[str] = Counter()
        for question in checkpoint.questions:
            principal = PrincipalContext(
                tenant_id=state.tenant_id,
                principal_id=PrincipalId(f"companyyear-question-{question.question_id}"),
                compartments=frozenset(question.principal_compartments),
                policy_version=1,
            )
            try:
                answer = self._application.answering.ask(
                    QuestionRequest(
                        tenant_id=state.tenant_id,
                        question_run_id=RunId(f"companyyear-question-{question.question_id}"),
                        principal=principal,
                        question=question.question,
                        config=self._config.semantic_config(),
                    )
                )
            except Exception as error:  # Evaluation continues so every checkpoint has a result.
                observations.append(
                    QuestionRuntimeObservation(
                        question_id=question.question_id,
                        error_type=type(error).__name__,
                        error_message=str(error),
                    )
                )
                increments["questions"] += 1
                increments["question_errors"] += 1
                continue
            observations.append(_question_observation(question, answer))
            increments["questions"] += 1
            increments["semantic_calls"] += answer.semantic_calls
            increments["searches"] += answer.searches
        all_access = _worker_principal_from_state(state)
        proposition_count = sum(
            1
            for _ in _iter_current_memory(
                self._application.memory,
                state.tenant_id,
                all_access,
                checkpoint.as_of,
            )
        )
        return (
            CheckpointRuntimeObservation(
                checkpoint_id=checkpoint.checkpoint_id,
                after_ordinal=checkpoint.after_ordinal,
                current_proposition_count=proposition_count,
                questions=tuple(observations),
            ),
            dict(increments),
        )


def runtime_checkpoint_schedule(
    corpus_dir: Path,
    company: LongHorizonMaterializedCompany,
) -> tuple[RuntimeCheckpoint, ...]:
    """Project hidden checkpoint records into the only schedule runtime may receive."""

    checkpoints = _companyyear_checkpoints(corpus_dir, company)
    return tuple(
        RuntimeCheckpoint(
            checkpoint_id=checkpoint.checkpoint_id,
            after_ordinal=checkpoint.after_ordinal,
            as_of=checkpoint.as_of,
            questions=tuple(
                RuntimeQuestion(
                    question_id=question.question_id,
                    after_ordinal=question.after_ordinal,
                    as_of=question.as_of,
                    principal_compartments=question.principal_compartments,
                    question=question.question,
                )
                for question in checkpoint.questions
            ),
        )
        for checkpoint in checkpoints
    )


def companyyear_bootstrap_preflight(
    corpus_dir: Path,
    company: LongHorizonMaterializedCompany,
    schedule: tuple[RuntimeCheckpoint, ...],
    *,
    batch_size: int,
    configured_max_characters: int | None = None,
) -> CompanyYearBootstrapPreflight:
    """Measure every deterministic assimilation batch before constructing a model provider.

    The estimator follows the same stream boundaries and fixed-count drain behavior as
    :meth:`CompanyYearCorpusExecutor.execute_runtime`. Its character accounting mirrors
    Retrieval's mandatory bootstrap cost: trigger Evidence content and locator, each distinct
    source descriptor, and each uniquely resolved Object with its persisted aliases. Any
    conflicting immutable Evidence identity rejects execution after the full diagnostic scan; the
    exception retains the explicitly non-executable report for offline diagnosis.
    """

    if not 1 <= batch_size <= 100:
        raise ValueError("CompanyYear preflight batch size must be between 1 and 100")
    if configured_max_characters is not None and not 256 <= configured_max_characters <= 100_000:
        raise ValueError("CompanyYear bootstrap character cap must be between 256 and 100000")

    sources = _read_models(corpus_dir / company.sources.path, LongHorizonSource)
    entities = _read_models(corpus_dir / company.entities.path, LongHorizonEntity)
    source_by_key = {item.source_key: item for item in sources}
    entity_catalog, resolvable_aliases = _preflight_entity_catalog(entities)
    checkpoint_ordinals = {item.after_ordinal for item in schedule}
    tenant_id = TenantId(f"companyyear-preflight-{company.company.company_id}")
    heads: dict[tuple[str, str], SourceHead] = {}
    revision_digests: dict[tuple[str, str, str], str] = {}
    revision_ordinals: dict[tuple[str, str, str], int] = {}
    known_revisions: set[tuple[str, str, str]] = set()
    author_reference_owners: dict[tuple[str, str], str] = {}
    identity_conflict_count = 0
    identity_conflict_samples: list[CompanyYearEvidenceIdentityConflict] = []
    pending: list[_PreflightTrigger] = []
    batches: list[AssimilationBootstrapBatchEstimate] = []
    records_since_drain = 0

    def drain() -> None:
        nonlocal pending
        while pending:
            members, pending = pending[:batch_size], pending[batch_size:]
            batches.append(_estimate_bootstrap_batch(members))

    for native, signal in _paired_runtime_records(corpus_dir, company):
        source = source_by_key.get(signal.source_key)
        if source is None:
            raise CorpusExecutionError(
                f"bootstrap preflight found unknown source {signal.source_key!r}"
            )
        candidate = signal.evidence_candidate(tenant_id, native)
        author = entity_catalog.get(signal.author_id)
        if author is None:
            raise CorpusExecutionError(
                f"bootstrap preflight signal references unknown author {signal.author_id!r}"
            )
        if author.kind != ObjectKind.PERSON:
            raise CorpusExecutionError(
                f"bootstrap preflight signal author {signal.author_id!r} is not a Person Object"
            )
        if candidate.author_locator is None:
            raise CorpusExecutionError("native CompanyYear Evidence has no author locator")
        author_reference_key = (
            str(candidate.source_instance_id),
            candidate.author_locator,
        )
        previous_author = author_reference_owners.setdefault(
            author_reference_key,
            signal.author_id,
        )
        if previous_author != signal.author_id:
            raise CorpusExecutionError(
                "provider-native author reference maps to multiple CompanyYear entities: "
                f"{candidate.source_instance_id}/{candidate.author_locator}"
            )
        item_key = (str(candidate.source_instance_id), candidate.source_item_key)
        revision_key = (*item_key, candidate.revision_key)
        digest = stable_payload_digest(candidate)
        existing_digest = revision_digests.get(revision_key)
        route = SemanticRoute.NONE
        if existing_digest is not None:
            if existing_digest != digest:
                identity_conflict_count += 1
                if len(identity_conflict_samples) < 10:
                    identity_conflict_samples.append(
                        CompanyYearEvidenceIdentityConflict(
                            source_instance_id=str(candidate.source_instance_id),
                            source_item_key=candidate.source_item_key,
                            revision_key=candidate.revision_key,
                            first_ordinal=revision_ordinals[revision_key],
                            conflicting_ordinal=signal.ordinal,
                            first_payload_digest=existing_digest,
                            conflicting_payload_digest=digest,
                        )
                    )
                # EvidenceLedger rejects this append before binding or semantic routing. Continue
                # only to produce a complete, explicitly non-executable offline diagnostic.
                records_since_drain += 1
                if records_since_drain >= batch_size or signal.ordinal in checkpoint_ordinals:
                    drain()
                    records_since_drain = 0
                continue
        else:
            predecessor_known = (
                candidate.predecessor_revision_key is not None
                and (*item_key, candidate.predecessor_revision_key) in known_revisions
            )
            decision = classify_revision(
                source.revision_capability,
                candidate,
                heads.get(item_key),
                predecessor_known,
            )
            revision_digests[revision_key] = digest
            revision_ordinals[revision_key] = signal.ordinal
            known_revisions.add(revision_key)
            route = decision.route
            if decision.move_head:
                heads[item_key] = SourceHead(
                    tenant_id=tenant_id,
                    source_instance_id=candidate.source_instance_id,
                    source_item_key=candidate.source_item_key,
                    evidence_id=EvidenceId(f"preflight-evidence-{signal.ordinal}"),
                    revision_key=candidate.revision_key,
                    revision_order=candidate.revision_order,
                    revision_capability=source.revision_capability,
                )
        if route == SemanticRoute.ASSIMILATE:
            object_keys = _preflight_bound_object_keys(
                signal,
                candidate.content,
                entity_catalog,
                resolvable_aliases,
            )
            pending.append(
                _PreflightTrigger(
                    ordinal=signal.ordinal,
                    evidence_characters=len(candidate.content) + len(candidate.source_locator),
                    source_key=str(candidate.source_instance_id),
                    source_characters=_source_descriptor_cost(source),
                    object_costs=tuple(
                        (entity_id, entity_catalog[entity_id].cost)
                        for entity_id in sorted(object_keys)
                    ),
                    long_document=(signal.role.value == "long_document"),
                )
            )

        records_since_drain += 1
        if records_since_drain >= batch_size or signal.ordinal in checkpoint_ordinals:
            drain()
            records_since_drain = 0
    drain()
    if not batches:
        raise CorpusExecutionError("CompanyYear corpus produced no assimilation batches")

    maximum = max(item.required_characters for item in batches)
    if maximum > 100_000:
        raise CorpusExecutionError(
            "CompanyYear mandatory assimilation context exceeds Retrieval's 100000-character cap"
        )
    report = CompanyYearBootstrapPreflight(
        partition=company.company.partition,
        batch_size=batch_size,
        batch_count=len(batches),
        trigger_count=sum(item.trigger_count for item in batches),
        maximum_required_characters=maximum,
        recommended_max_characters=max(256, maximum),
        batch_cost_digest=_digest([item.model_dump(mode="json") for item in batches]),
        long_document_batches=tuple(item for item in batches if item.long_document_count),
        evidence_identity_conflict_count=identity_conflict_count,
        evidence_identity_conflict_samples=tuple(identity_conflict_samples),
        executable=identity_conflict_count == 0,
    )
    if (
        configured_max_characters is not None
        and report.maximum_required_characters > configured_max_characters
    ):
        raise CorpusExecutionError(
            "configured CompanyYear bootstrap cap is too small: "
            f"requires {report.maximum_required_characters}, configured "
            f"{configured_max_characters}"
        )
    if identity_conflict_count:
        sample = identity_conflict_samples[0]
        raise CompanyYearBootstrapPreflightError(
            "CompanyYear corpus contains conflicting immutable Evidence identities: "
            f"{identity_conflict_count} conflict(s); first at ordinals "
            f"{sample.first_ordinal} and {sample.conflicting_ordinal} for "
            f"{sample.source_instance_id}/{sample.source_item_key}/{sample.revision_key}",
            report,
        )
    return report


def score_corpus_execution(
    executor: CompanyYearCorpusExecutor,
    corpus_dir: Path,
    company: LongHorizonMaterializedCompany,
    state: CorpusExecutionState,
) -> tuple[CheckpointScore, ...]:
    """Open the hidden oracle only after runtime execution and score completed checkpoints."""

    checkpoints = _companyyear_checkpoints(corpus_dir, company)
    oracle = _read_models(corpus_dir / company.oracle.path, LongHorizonOracleEvent)
    known_oracle_meanings = {_normalized_meaning(event.fact.meaning) for event in oracle}
    slots_by_fact_version = {
        (event.fact.fact_key, event.fact.version): event.slots for event in oracle
    }
    observations = {item.checkpoint_id: item for item in state.checkpoints}
    principal = _worker_principal_from_state(state)
    scores: list[CheckpointScore] = []
    for checkpoint in checkpoints:
        observation = observations.get(checkpoint.checkpoint_id)
        if observation is None:
            continue
        propositions = tuple(
            _iter_current_memory(
                executor.application.memory,
                state.tenant_id,
                principal,
                checkpoint.as_of,
            )
        )
        meanings = {_normalized_meaning(item.meaning) for item in propositions}
        expected = {_normalized_meaning(item.meaning) for item in checkpoint.current_facts}
        exact_matched = len(expected & meanings)
        matched = sum(
            _fact_semantic_slots_match(
                fact,
                slots_by_fact_version.get((fact.fact_key, fact.version), ()),
                propositions,
            )
            for fact in checkpoint.current_facts
        )
        stale = len((meanings & known_oracle_meanings) - expected)
        question_by_id = {item.question_id: item for item in checkpoint.questions}
        facts_by_key = {item.fact_key: item for item in checkpoint.current_facts}
        question_scores = tuple(
            _score_question(
                question_by_id[item.question_id],
                item,
                tuple(
                    slot
                    for fact_key in question_by_id[item.question_id].required_fact_keys
                    if (fact := facts_by_key.get(fact_key)) is not None
                    for slot in slots_by_fact_version.get((fact.fact_key, fact.version), ())
                ),
            )
            for item in observation.questions
        )
        passed = (
            matched == len(expected) and stale == 0 and all(item.passed for item in question_scores)
        )
        scores.append(
            CheckpointScore(
                checkpoint_id=checkpoint.checkpoint_id,
                after_ordinal=checkpoint.after_ordinal,
                current_facts_matched=matched,
                current_fact_count=len(expected),
                current_facts_exact_matched=exact_matched,
                stale_oracle_meanings_present=stale,
                questions=question_scores,
                passed=passed,
            )
        )
    return tuple(scores)


def score_state_corpus_execution(
    executor: CompanyYearCorpusExecutor,
    corpus_dir: Path,
    company: LongHorizonMaterializedCompany,
    state: CorpusExecutionState,
) -> tuple[StateCheckpointScore, ...]:
    """Score State-only checkpoints without treating absent Propositions as semantic failure."""

    checkpoints = _companyyear_checkpoints(corpus_dir, company)
    oracle = _read_models(corpus_dir / company.oracle.path, LongHorizonOracleEvent)
    known_oracle_meanings = {_normalized_meaning(event.fact.meaning) for event in oracle}
    slots_by_fact_version = {
        (event.fact.fact_key, event.fact.version): event.slots for event in oracle
    }
    observations = {item.checkpoint_id: item for item in state.checkpoints}
    principal = _worker_principal_from_state(state)
    scope_digest = _companyyear_access_scope_digest(principal)
    scores: list[StateCheckpointScore] = []
    for checkpoint in checkpoints:
        observation = observations.get(checkpoint.checkpoint_id)
        if observation is None:
            continue
        state_meanings = _state_meanings_at(
            executor._connect,
            state.tenant_id,
            scope_digest,
            checkpoint.as_of,
        )
        normalized_meanings = {_normalized_meaning(item) for item in state_meanings}
        expected = {_normalized_meaning(item.meaning) for item in checkpoint.current_facts}
        exact_matched = len(expected & normalized_meanings)
        matched = sum(
            _fact_semantic_slots_match_texts(
                fact,
                slots_by_fact_version.get((fact.fact_key, fact.version), ()),
                state_meanings,
            )
            for fact in checkpoint.current_facts
        )
        stale = len((normalized_meanings & known_oracle_meanings) - expected)
        question_by_id = {item.question_id: item for item in checkpoint.questions}
        facts_by_key = {item.fact_key: item for item in checkpoint.current_facts}
        question_scores = tuple(
            _score_question(
                question_by_id[item.question_id],
                item,
                tuple(
                    slot
                    for fact_key in question_by_id[item.question_id].required_fact_keys
                    if (fact := facts_by_key.get(fact_key)) is not None
                    for slot in slots_by_fact_version.get((fact.fact_key, fact.version), ())
                ),
            )
            for item in observation.questions
        )
        passed = (
            matched == len(expected) and stale == 0 and all(item.passed for item in question_scores)
        )
        scores.append(
            StateCheckpointScore(
                checkpoint_id=checkpoint.checkpoint_id,
                after_ordinal=checkpoint.after_ordinal,
                current_facts_matched=matched,
                current_fact_count=len(expected),
                current_facts_exact_matched=exact_matched,
                stale_oracle_meanings_present=stale,
                active_state_entry_count=len(state_meanings),
                questions=question_scores,
                passed=passed,
            )
        )
    return tuple(scores)


def _companyyear_checkpoints(
    corpus_dir: Path,
    company: LongHorizonMaterializedCompany,
) -> tuple[LongHorizonCheckpoint, ...]:
    stored = _read_models(corpus_dir / company.checkpoints.path, LongHorizonCheckpoint)
    signals = _read_models(corpus_dir / company.signals.path, LongHorizonSignal)
    oracle = _read_models(corpus_dir / company.oracle.path, LongHorizonOracleEvent)
    early = _early_answerability_checkpoints(company, signals, oracle)
    by_id = {item.checkpoint_id: item for item in (*stored, *early)}
    if len(by_id) != len(stored) + len(early):
        raise CorpusExecutionError("CompanyYear checkpoint IDs must be unique")
    return tuple(sorted(by_id.values(), key=lambda item: (item.after_ordinal, item.checkpoint_id)))


def _early_answerability_checkpoints(
    company: LongHorizonMaterializedCompany,
    signals: tuple[LongHorizonSignal, ...],
    oracle: tuple[LongHorizonOracleEvent, ...],
) -> tuple[LongHorizonCheckpoint, ...]:
    """Build hidden early questions from the oracle; runtime receives only their projection."""

    if not signals:
        return ()
    signal_by_ordinal = {item.ordinal: item for item in signals}
    events_by_ordinal: dict[int, list[LongHorizonOracleEvent]] = {}
    for event in oracle:
        events_by_ordinal.setdefault(event.signal_ordinal, []).append(event)
    state: dict[str, LongHorizonFact] = {}
    latest_event: dict[str, LongHorizonOracleEvent] = {}
    forbidden: dict[str, tuple[str, ...]] = {}
    checkpoints: list[LongHorizonCheckpoint] = []
    wanted = iter(
        ordinal
        for ordinal in EARLY_ANSWERABILITY_ORDINALS
        if ordinal <= signals[-1].ordinal and ordinal in signal_by_ordinal
    )
    checkpoint_ordinal = next(wanted, None)
    for signal in signals:
        for event in events_by_ordinal.get(signal.ordinal, ()):
            if event.operation == OracleOperation.RETIRE:
                state.pop(event.fact.fact_key, None)
                latest_event.pop(event.fact.fact_key, None)
            else:
                state[event.fact.fact_key] = event.fact
                latest_event[event.fact.fact_key] = event
            if event.operation == OracleOperation.REPLACE and event.predecessor_meaning:
                forbidden[event.fact.fact_key] = _question_fragments(event.predecessor_meaning)
        if checkpoint_ordinal != signal.ordinal:
            continue
        facts = tuple(sorted(state.values(), key=lambda item: item.fact_key))
        public_facts = tuple(item for item in facts if not item.required_compartments)
        questions: tuple[LongHorizonQuestion, ...]
        if public_facts:
            focus = max(
                (latest_event[item.fact_key] for item in public_facts),
                key=lambda item: (item.signal_ordinal, item.fact.fact_key),
            )
            required_fragments = tuple(
                dict.fromkeys(
                    fragment for slot in focus.slots for fragment in slot.required_fragments
                )
            )
            questions = (
                LongHorizonQuestion(
                    question_id=(f"{company.company.company_id}-early-q-{checkpoint_ordinal:06d}"),
                    after_ordinal=checkpoint_ordinal,
                    as_of=signal.arrived_at,
                    principal_compartments=focus.fact.required_compartments,
                    question=(
                        "What is the current "
                        f"{focus.fact.predicate.replace('_', ' ')} for {focus.fact.subject_id}?"
                    ),
                    required_fact_keys=(focus.fact.fact_key,),
                    required_fragments=required_fragments,
                    forbidden_fragments=forbidden.get(focus.fact.fact_key, ()),
                ),
            )
        else:
            questions = ()
        compartments = Counter(
            compartment for fact in facts for compartment in fact.required_compartments
        )
        checkpoints.append(
            LongHorizonCheckpoint(
                checkpoint_id=(
                    f"{company.company.company_id}-early-checkpoint-{checkpoint_ordinal:06d}"
                ),
                after_ordinal=checkpoint_ordinal,
                as_of=signal.arrived_at,
                current_facts=facts,
                current_fact_digest=_digest([item.model_dump(mode="json") for item in facts]),
                public_fact_count=len(public_facts),
                compartment_fact_counts=dict(sorted(compartments.items())),
                questions=questions,
            )
        )
        checkpoint_ordinal = next(wanted, None)
    return tuple(checkpoints)


def _question_fragments(meaning: str) -> tuple[str, ...]:
    words = meaning.rstrip(".").split()
    if len(words) <= 8:
        return (meaning.rstrip("."),)
    return (" ".join(words[:3]), " ".join(words[-5:]))


def corpus_execution_receipt(
    state: CorpusExecutionState,
    config: CorpusExecutionConfig,
    scores: tuple[CheckpointScore, ...],
    *,
    finished_at: datetime | None = None,
    external_model_calls: int = 0,
    model_usage: UsageAccounting | None = None,
    model_call_log_path: str | None = None,
) -> CorpusExecutionReceipt:
    return CorpusExecutionReceipt(
        execution_id=state.execution_id,
        corpus_digest=state.corpus_digest,
        runtime_digest=state.runtime_digest,
        configuration_digest=state.configuration_digest,
        database_identity=state.database_identity,
        partition=state.partition,
        company_id=state.company_id,
        tenant_id=state.tenant_id,
        total_ordinals=state.total_ordinals,
        next_ordinal=state.next_ordinal,
        completed=state.completed_at is not None,
        counters=state.counters,
        checkpoints=scores,
        quality_stop=state.quality_stop,
        provider_id=config.provider_id,
        model_version=config.model_version,
        external_model_calls=external_model_calls,
        live_llm_tests_run=config.live_model_enabled,
        started_at=state.started_at,
        finished_at=finished_at or datetime.now(UTC),
        model_usage=model_usage or UsageAccounting(),
        model_call_log_path=model_call_log_path,
        physical_call_limit=config.physical_call_limit,
    )


def _worker_principal_from_state(state: CorpusExecutionState) -> PrincipalContext:
    return PrincipalContext(
        tenant_id=state.tenant_id,
        principal_id=PrincipalId("companyyear-runtime-worker"),
        compartments=frozenset(state.worker_compartments),
        policy_version=1,
    )


@dataclass(frozen=True)
class _PreflightEntity:
    surfaces: tuple[str, ...]
    kind: ObjectKind
    cost: int


@dataclass(frozen=True)
class _PreflightTrigger:
    ordinal: int
    evidence_characters: int
    source_key: str
    source_characters: int
    object_costs: tuple[tuple[str, int], ...]
    long_document: bool


def _preflight_entity_catalog(
    entities: tuple[LongHorizonEntity, ...],
) -> tuple[dict[str, _PreflightEntity], dict[str, tuple[str, ...]]]:
    catalog: dict[str, _PreflightEntity] = {}
    aliases: dict[str, set[str]] = {}
    kinds = {
        "person": ObjectKind.PERSON,
        "project": ObjectKind.PROJECT,
        "product": ObjectKind.SYSTEM,
        "customer": ObjectKind.ORGANIZATION,
        "vendor": ObjectKind.ORGANIZATION,
    }
    for entity in entities:
        if entity.entity_id in catalog:
            raise CorpusExecutionError("CompanyYear entity IDs must be unique")
        kind = kinds.get(entity.entity_type)
        if kind is None:
            raise CorpusExecutionError(
                f"CompanyYear preflight found unsupported entity type {entity.entity_type!r}"
            )
        stored_aliases: list[str] = []
        seen_aliases = {normalize_alias(entity.canonical_name)}
        for alias in dict.fromkeys((entity.entity_id, *entity.aliases)):
            normalized = normalize_alias(alias)
            if normalized in seen_aliases:
                continue
            seen_aliases.add(normalized)
            stored_aliases.append(alias)
        surfaces = tuple(dict.fromkeys((entity.canonical_name, *entity.aliases, entity.entity_id)))
        catalog[entity.entity_id] = _PreflightEntity(
            surfaces=surfaces,
            kind=kind,
            cost=(
                len(entity.canonical_name)
                + len(kind.value)
                + sum(len(alias) for alias in stored_aliases)
            ),
        )
        for normalized in seen_aliases:
            aliases.setdefault(normalized, set()).add(entity.entity_id)
    return catalog, {alias: tuple(sorted(entity_ids)) for alias, entity_ids in aliases.items()}


def _preflight_bound_object_keys(
    signal: LongHorizonSignal,
    content: str,
    entities: dict[str, _PreflightEntity],
    resolvable_aliases: dict[str, tuple[str, ...]],
) -> frozenset[str]:
    resolved: set[str] = set()
    occupied: set[tuple[int, int]] = set()
    folded = content.casefold()
    for entity_id in signal.entity_ids:
        entity = entities.get(entity_id)
        if entity is None:
            raise CorpusExecutionError(
                f"bootstrap preflight signal references unknown entity {entity_id!r}"
            )
        if entity_id == signal.author_id and entity.kind != ObjectKind.PERSON:
            raise CorpusExecutionError(
                f"bootstrap preflight signal author {entity_id!r} is not a Person Object"
            )
        for surface in sorted(entity.surfaces, key=lambda item: (-len(item), item.casefold())):
            start = folded.find(surface.casefold())
            if start < 0:
                continue
            span = (start, start + len(surface))
            if span in occupied:
                continue
            occupied.add(span)
            if entity_id == signal.author_id:
                resolved.add(entity_id)
                break
            object_ids = resolvable_aliases.get(
                normalize_alias(content[span[0] : span[1]]),
                (),
            )
            if len(object_ids) == 1:
                resolved.add(object_ids[0])
            break
    return frozenset(resolved)


def _source_descriptor_cost(source: LongHorizonSource) -> int:
    return sum(
        len(value)
        for value in (
            source.provider_name,
            source.semantic_role,
            source.authority_notes,
            source.freshness_notes,
        )
    )


def _estimate_bootstrap_batch(
    members: list[_PreflightTrigger],
) -> AssimilationBootstrapBatchEstimate:
    if not members:
        raise ValueError("bootstrap preflight cannot estimate an empty batch")
    source_costs: dict[str, int] = {}
    object_costs: dict[str, int] = {}
    for member in members:
        previous_source_cost = source_costs.setdefault(
            member.source_key,
            member.source_characters,
        )
        if previous_source_cost != member.source_characters:
            raise CorpusExecutionError("one source identity has conflicting descriptor costs")
        for object_key, object_cost in member.object_costs:
            previous_object_cost = object_costs.setdefault(object_key, object_cost)
            if previous_object_cost != object_cost:
                raise CorpusExecutionError("one Object identity has conflicting preflight costs")
    return AssimilationBootstrapBatchEstimate(
        first_ordinal=members[0].ordinal,
        last_ordinal=members[-1].ordinal,
        trigger_count=len(members),
        required_characters=(
            sum(item.evidence_characters for item in members)
            + sum(source_costs.values())
            + sum(object_costs.values())
        ),
        long_document_count=sum(item.long_document for item in members),
    )


def _iter_current_memory(
    memory: MemoryReader,
    tenant_id: TenantId,
    principal: PrincipalContext,
    as_of: datetime,
) -> Iterator[Proposition]:
    after: PropositionId | None = None
    while True:
        page = memory.current(
            tenant_id,
            principal,
            as_of,
            limit=MAX_MEMORY_READ_PAGE_SIZE,
            after=after,
        )
        yield from page
        if len(page) < MAX_MEMORY_READ_PAGE_SIZE:
            return
        next_after = page[-1].proposition_id
        if next_after == after:
            raise CorpusExecutionError("Memory pagination did not advance")
        after = next_after


def _paired_runtime_records(
    corpus_dir: Path,
    company: LongHorizonMaterializedCompany,
) -> Iterator[tuple[NativeSourceRecord, LongHorizonSignal]]:
    native = _iter_models(corpus_dir / company.native_records.path, NativeSourceRecord)
    signals = _iter_models(corpus_dir / company.signals.path, LongHorizonSignal)
    count = 0
    for pair in zip(native, signals, strict=True):
        count += 1
        record, signal = pair
        if record.delivery_id != signal.signal_id:
            raise CorpusExecutionError("native record and normalized signal order diverged")
        yield record, signal
    if count != company.metrics.signal_count:
        raise CorpusExecutionError("runtime stream count differs from the frozen manifest")


def _first_arrival(
    corpus_dir: Path,
    company: LongHorizonMaterializedCompany,
    state: CorpusExecutionState,
) -> datetime:
    for signal in _iter_models(corpus_dir / company.signals.path, LongHorizonSignal):
        if signal.ordinal >= state.next_ordinal:
            return signal.arrived_at
    return state.updated_at


def _read_models[ModelT: Contract](path: Path, model: type[ModelT]) -> tuple[ModelT, ...]:
    return tuple(_iter_models(path, model))


def _iter_models[ModelT: Contract](path: Path, model: type[ModelT]) -> Iterator[ModelT]:
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        for line in stream:
            yield model.model_validate_json(line)


def _catalog_entity_for_locator(
    locator: str,
    entity_objects: dict[str, tuple[ObjectId, tuple[str, ...], ObjectKind]],
    *,
    required_kind: ObjectKind,
) -> str:
    locator_candidates = {normalize_alias(locator)}
    if "@" in locator:
        locator_candidates.add(normalize_alias(locator.split("@", 1)[0]))
    matches = tuple(
        sorted(
            entity_id
            for entity_id, (_, surfaces, kind) in entity_objects.items()
            if kind == required_kind
            and locator_candidates & {normalize_alias(surface) for surface in surfaces}
        )
    )
    if len(matches) != 1:
        raise CorpusExecutionError(
            "provider-native identity did not resolve to exactly one catalog Object: "
            f"{locator!r} -> {matches!r}"
        )
    return matches[0]


def _mentions(
    content: str,
    entity_objects: dict[str, tuple[ObjectId, tuple[str, ...], ObjectKind]],
) -> tuple[tuple[tuple[str, ...], Mention], ...]:
    """Discover catalog mentions from Evidence text without signal-supplied entity targets."""

    entity_ids_by_surface: dict[str, set[str]] = {}
    display_by_surface: dict[str, str] = {}
    for entity_id, (_, surfaces, _) in entity_objects.items():
        for surface in surfaces:
            normalized = normalize_alias(surface)
            if not normalized:
                continue
            entity_ids_by_surface.setdefault(normalized, set()).add(entity_id)
            display_by_surface.setdefault(normalized, surface)

    candidates: list[tuple[int, int, str]] = []
    for normalized, display in display_by_surface.items():
        pattern = re.compile(
            rf"(?<![A-Za-z0-9]){re.escape(display)}(?![A-Za-z0-9])",
            re.IGNORECASE,
        )
        candidates.extend(
            (match.start(), match.end(), normalized) for match in pattern.finditer(content)
        )
    candidates.sort(key=lambda item: (item[0], -(item[1] - item[0]), item[2]))

    results: list[tuple[tuple[str, ...], Mention]] = []
    occupied: set[int] = set()
    for start, end, normalized in candidates:
        if any(index in occupied for index in range(start, end)):
            continue
        occupied.update(range(start, end))
        results.append(
            (
                tuple(sorted(entity_ids_by_surface[normalized])),
                Mention(text=content[start:end], start=start, end=end),
            )
        )
    return tuple(results)


def _question_observation(
    question: RuntimeQuestion,
    answer: GroundedAnswer,
) -> QuestionRuntimeObservation:
    text = "\n".join(item.text for item in answer.segments)
    evidence_ids = tuple(
        str(citation.evidence_id) for segment in answer.segments for citation in segment.citations
    )
    return QuestionRuntimeObservation(
        question_id=question.question_id,
        answer_text=text,
        citation_count=len(evidence_ids),
        cited_evidence_ids=evidence_ids,
        semantic_calls=answer.semantic_calls,
        searches=answer.searches,
        replayed=answer.replayed,
    )


def _score_question(
    expected: LongHorizonQuestion,
    observed: QuestionRuntimeObservation,
    slots: tuple[SemanticSlot, ...] = (),
) -> QuestionScore:
    text = _normalized_meaning(observed.answer_text or "")
    required = tuple(_normalized_meaning(item) for item in expected.required_fragments)
    forbidden = tuple(_normalized_meaning(item) for item in expected.forbidden_fragments)
    required_found = sum(item in text for item in required)
    forbidden_found = sum(item in text for item in forbidden)
    semantic_slots = slots or (
        SemanticSlot(
            label=f"{expected.question_id}-legacy-fragments",
            required_fragments=expected.required_fragments,
            forbidden_fragments=expected.forbidden_fragments,
        ),
    )
    semantic_slots_found = sum(
        _semantic_slot_matches(observed.answer_text or "", item) for item in semantic_slots
    )
    passed = (
        observed.error_type is None
        and semantic_slots_found == len(semantic_slots)
        and forbidden_found == 0
        and observed.citation_count > 0
    )
    return QuestionScore(
        question_id=expected.question_id,
        required_fragments_found=required_found,
        required_fragment_count=len(required),
        forbidden_fragments_found=forbidden_found,
        citation_count=observed.citation_count,
        semantic_slots_found=semantic_slots_found,
        semantic_slot_count=len(semantic_slots),
        passed=passed,
        error_type=observed.error_type,
    )


def _fact_semantic_slots_match(
    fact: LongHorizonFact,
    slots: tuple[SemanticSlot, ...],
    propositions: tuple[Proposition, ...],
) -> bool:
    return _fact_semantic_slots_match_texts(
        fact,
        slots,
        tuple(item.meaning for item in propositions),
    )


def _fact_semantic_slots_match_texts(
    fact: LongHorizonFact,
    slots: tuple[SemanticSlot, ...],
    meanings: tuple[str, ...],
) -> bool:
    effective_slots = slots or (
        SemanticSlot(
            label=f"{fact.fact_key}-legacy-meaning",
            required_fragments=(fact.meaning,),
        ),
    )
    return all(
        any(_semantic_slot_matches(meaning, slot) for meaning in meanings)
        for slot in effective_slots
    )


def _state_meanings_at(
    connect: ConnectionFactory,
    tenant_id: TenantId,
    access_scope_digest: str,
    as_of: datetime,
) -> tuple[str, ...]:
    with (
        connect() as connection,
        connection.transaction(),
        connection.cursor(row_factory=dict_row) as cursor,
    ):
        cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        cursor.execute(
            """
            WITH latest AS (
                SELECT DISTINCT ON (effect.object_id)
                       effect.object_id, effect.active_entry_version_ids
                FROM semantic_runs.object_local_state_effects AS effect
                WHERE effect.tenant_id = %s
                  AND effect.access_scope_digest = %s
                  AND effect.state_contract_version = 2
                  AND effect.created_at <= %s
                ORDER BY effect.object_id, effect.state_version DESC
            )
            SELECT entry.statement
            FROM latest
            JOIN LATERAL unnest(latest.active_entry_version_ids)
                 AS membership(entry_version_id) ON TRUE
            JOIN semantic_runs.object_local_state_entry_versions AS entry
              ON entry.tenant_id = %s
             AND entry.entry_version_id = membership.entry_version_id
            WHERE entry.statement IS NOT NULL
            ORDER BY latest.object_id, entry.entry_id
            """,
            (str(tenant_id), access_scope_digest, as_of, str(tenant_id)),
        )
        return tuple(str(row["statement"]) for row in cursor.fetchall())


def _companyyear_access_scope_digest(principal: PrincipalContext) -> str:
    payload = json.dumps(
        [
            str(principal.tenant_id),
            str(principal.principal_id),
            principal.policy_version,
            sorted(principal.compartments),
        ],
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode()
    return hashlib.sha256(payload).hexdigest()


def _semantic_slot_matches(text: str, slot: SemanticSlot) -> bool:
    terms = _semantic_terms(text)
    return all(
        _semantic_terms(fragment) <= terms for fragment in slot.required_fragments
    ) and not any(_semantic_terms(fragment) <= terms for fragment in slot.forbidden_fragments)


def _semantic_terms(value: str) -> frozenset[str]:
    aliases = {
        "approval": "approve",
        "approved": "approve",
        "approves": "approve",
        "blocked": "block",
        "blocking": "block",
        "completed": "complete",
        "completion": "complete",
        "delayed": "delay",
        "dependency": "depend",
        "depends": "depend",
        "required": "require",
        "requirement": "require",
        "requires": "require",
    }
    ignored = {
        "a",
        "an",
        "and",
        "at",
        "for",
        "has",
        "in",
        "is",
        "of",
        "on",
        "the",
        "to",
        "was",
        "with",
    }
    normalized = value.casefold()
    dates = {f"date_{year}_{month}_{day}" for year, month, day in _ISO_DATE.findall(normalized)}
    dates.update(
        f"date_{year}_{_MONTHS[month.casefold()]:02d}_{int(day):02d}"
        for month, day, year in _LONG_DATE.findall(normalized)
    )
    normalized = _ISO_DATE.sub(" ", normalized)
    normalized = _LONG_DATE.sub(" ", normalized)
    normalized = _normalized_meaning(normalized)
    return frozenset(
        {
            *dates,
            *(
                aliases.get(token, token)
                for token in _WORD.findall(normalized)
                if token not in ignored
            ),
        }
    )


def _all_current_propositions(request: SemanticTurnRequest) -> tuple[Any, ...]:
    items = [*request.context.current_propositions]
    for result in request.search_results:
        items.extend(result.results.current_propositions)
    return tuple({item.handle: item for item in items}.values())


def _all_visible_evidence(request: SemanticTurnRequest) -> tuple[Any, ...]:
    items = [*request.context.visible_evidence]
    for result in request.search_results:
        items.extend(result.results.visible_evidence)
    return tuple({item.handle: item for item in items}.values())


def _best_question_state_entry(request: SemanticTurnRequest) -> Any | None:
    question = request.context.trigger.question or ""
    lowered = question.casefold()
    if any(detail in lowered for detail in ("evidence", "source", "quote", "operational metric")):
        return None
    candidates = tuple(
        entry
        for state in request.object_local_states
        for entry in state.entries
        if entry.supporting_evidence_handles
    )
    if not candidates:
        return None
    best = max(
        candidates,
        key=lambda entry: _stable_text_score(
            question, f"{entry.dimension or ''} {entry.statement}"
        ),
    )
    return (
        best
        if _lexical_score(question, f"{best.dimension or ''} {best.statement}")[0] > 0
        else None
    )


def _actions(actions: Any) -> SemanticTurnResponse:
    frozen = tuple(actions)
    if not frozen:
        return SemanticTurnResponse(calls=(NoChangeCall(reason="No semantic change."),))
    return SemanticTurnResponse(calls=frozen)


def _provider_free_state_response(
    request: SemanticTurnRequest,
    calls: tuple[UpdateObjectStateCall, ...],
) -> SemanticTurnResponse:
    """Complete the mechanical control's explicit reviews without creating State writes."""

    by_object: dict[RunHandle, UpdateObjectStateCall] = {}
    for call in calls:
        prior = by_object.get(call.object)
        by_object[call.object] = (
            call
            if prior is None
            else prior.model_copy(
                update={
                    "add": (*prior.add, *call.add),
                    "revise": (*prior.revise, *call.revise),
                    "close": (*prior.close, *call.close),
                    "support": (*prior.support, *call.support),
                    "keep": (*prior.keep, *call.keep),
                }
            )
        )
    required = set(request.required_state_review_entry_handles)
    for state in request.object_local_states:
        missing = tuple(entry.entry for entry in state.entries if entry.entry in required)
        if not missing:
            continue
        existing_call = by_object.get(state.object_handle)
        handled = set()
        if existing_call is not None:
            handled = {
                *(item.entry for item in existing_call.keep),
                *(item.entry for item in existing_call.revise),
                *(item.entry for item in existing_call.close),
                *(item.entry for item in existing_call.support),
            }
        reviews = tuple(
            StateEntryKeep(
                entry=entry,
                reason="The visible Evidence does not change this exact current answer.",
            )
            for entry in missing
            if entry not in handled
        )
        if not reviews:
            continue
        if existing_call is None:
            by_object[state.object_handle] = UpdateObjectStateCall(
                object=state.object_handle,
                keep=reviews,
            )
        else:
            by_object[state.object_handle] = existing_call.model_copy(
                update={"keep": (*existing_call.keep, *reviews)}
            )
    if by_object:
        return SemanticTurnResponse(calls=tuple(by_object.values()))
    return SemanticTurnResponse(
        calls=(NoChangeCall(reason="No supported current State changed in this Evidence set."),)
    )


def _assimilation_outcome(
    result: AssimilationWorkResult | AssimilationBatchWorkResult,
) -> Any:
    if isinstance(result, AssimilationBatchWorkResult):
        return result.batch.terminal_outcome
    return result.job.terminal_outcome


def _normalized_meaning(value: str) -> str:
    return " ".join(_WORD.findall(value.casefold()))


def _exact_evidence_question_clauses(question: str) -> tuple[str, ...]:
    normalized_question = " ".join(question.casefold().split())
    if "which visible evidence contains" not in normalized_question:
        return ()
    return tuple(
        dict.fromkeys(
            normalized
            for clause in _QUOTED_QUESTION_CLAUSE.findall(question)
            if (normalized := _normalized_meaning(clause))
        )
    )


def _lexical_score(question: str, text: str) -> tuple[int, int]:
    question_words = set(_WORD.findall(question.casefold()))
    text_words = set(_WORD.findall(text.casefold()))
    return len(question_words & text_words), -len(text)


def _stable_text_score(question: str, text: str) -> tuple[int, int, str]:
    return (*_lexical_score(question, text), text)


def _stable_learning_replay(value: object) -> object:
    if isinstance(value, dict):
        return {
            key: _stable_learning_replay(item)
            for key, item in value.items()
            if key not in {"durations_ms", "process_resources", "replayed"}
        }
    if isinstance(value, list):
        return [_stable_learning_replay(item) for item in value]
    return value


def _digest(value: object) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(payload).hexdigest()


def _rendered_prompt_limit_characters(error_code: str | None) -> int | None:
    prefix = "rendered_prompt_limit["
    if error_code is None or not error_code.startswith(prefix) or not error_code.endswith("]"):
        return None
    value = error_code[len(prefix) : -1]
    return int(value) if value.isdigit() else None


def _safe_token(value: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9_.:-]+", "-", value).strip("-")
    return safe or hashlib.sha256(value.encode()).hexdigest()[:16]


def _elapsed_ms(started: float) -> float:
    return round((perf_counter() - started) * 1_000, 6)


def _resource_sample() -> dict[str, JsonValue]:
    usage = resource.getrusage(resource.RUSAGE_SELF)
    return {
        "user_cpu_seconds": usage.ru_utime,
        "system_cpu_seconds": usage.ru_stime,
        "max_resident_set_size_native_units": usage.ru_maxrss,
        "input_blocks": usage.ru_inblock,
        "output_blocks": usage.ru_oublock,
        "voluntary_context_switches": usage.ru_nvcsw,
        "involuntary_context_switches": usage.ru_nivcsw,
    }


def _write_state(path: Path, state: CorpusExecutionState) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_text(
        json.dumps(state.model_dump(mode="json"), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, path)
