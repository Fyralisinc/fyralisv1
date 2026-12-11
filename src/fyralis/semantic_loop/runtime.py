import hashlib
import json
import re
from collections.abc import Callable, Generator, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import AbstractContextManager, contextmanager, nullcontext
from contextvars import copy_context
from dataclasses import dataclass, field, replace
from functools import partial
from itertools import zip_longest
from threading import Lock
from time import monotonic
from typing import Any, Literal, Protocol, cast

from pydantic import ValidationError

from fyralis.evidence import (
    SignalTypeCatalogError,
    SignalTypeDefinition,
    signal_type_catalog,
    signal_type_definitions,
)
from fyralis.foundation import (
    EvidenceId,
    HandleKind,
    ObjectId,
    PrincipalContext,
    PursuitDispatchDenied,
    RunHandle,
)
from fyralis.memory import (
    MemoryBindingDrift,
    MemoryCommit,
    MemoryEdit,
    MemoryEditBatch,
    MemoryObjectDrift,
    MemoryWriter,
    Remember,
    Replace,
    Retire,
    Support,
)
from fyralis.objects import ObjectKind
from fyralis.retrieval import (
    BootstrapMode,
    CanonicalExposure,
    ContextBundle,
    ContextEvidence,
    ContextObject,
    ContextProposition,
    EvidenceHydration,
    EvidenceHydrator,
    ExposedEvidence,
    ExposureResolver,
    RetrievalBudget,
    RetrievalBudgetExceeded,
    RetrievalError,
    RetrievalHandleError,
    RetrievalReason,
    Retriever,
    SearchReplayResolver,
    SearchRequest,
    SearchResultBundle,
    anchors_from_contexts,
    make_run_handle,
)
from fyralis.semantic_loop.admission import (
    AdmissionContext,
    BoundMemoryRequest,
    IssuedEvidence,
    IssuedObject,
    IssuedProposition,
    TrustedAdmission,
)
from fyralis.semantic_loop.api import (
    InlineSearchCapableModel,
    InlineSearchExecutor,
    InlineSearchQuestions,
    InlineSearchResult,
    PreflightModel,
    SemanticModel,
    supports_model_callback,
)
from fyralis.semantic_loop.errors import (
    EquivalentCurrentPropositionAdmissionError,
    GroundingAdmissionError,
    LifecycleAuthorityAdmissionError,
    ReferenceAdmissionError,
    SemanticAdmissionError,
    SemanticHostDefect,
    SemanticInputDenied,
    SemanticModelPreflightError,
    SemanticModelProtocolError,
    SemanticQuestionInputsChanged,
    SemanticRunConflict,
    StateLanguageAdmissionErrors,
    TargetAdmissionError,
)
from fyralis.semantic_loop.goal_admission import admit_goal_group, goal_contexts
from fyralis.semantic_loop.goal_gap_admission import validate_goal_gap
from fyralis.semantic_loop.goal_lookup import (
    MAX_STAGED_GOAL_LOOKUPS,
    GoalLookupReceipt,
    goal_lookup_result,
    lookup_goal_page,
    merge_goal_lookup,
    verify_goal_lookup,
)
from fyralis.semantic_loop.goal_next import GoalNextAction
from fyralis.semantic_loop.goal_next_admission import validate_goal_next
from fyralis.semantic_loop.goal_outcomes import validate_goal_outcome
from fyralis.semantic_loop.goal_store import PostgresGoalStore
from fyralis.semantic_loop.goals import (
    GoalDisposition,
    GoalLookupCall,
    GoalReceipt,
    GoalRejection,
    GoalSnapshot,
    GoalStoreConflict,
    GoalUpdateCall,
    goal_digest,
)
from fyralis.semantic_loop.investigations import (
    InvestigationActivation,
    InvestigationDecisionEffect,
    InvestigationInputsChanged,
    InvestigationOpenEffect,
    InvestigationReadDenied,
    InvestigationStore,
    InvestigationStoreConflict,
)
from fyralis.semantic_loop.journal import (
    JournalAttemptStatus,
    JournalRunStatus,
    JournalSearch,
    RunJournal,
    SemanticRunLease,
)
from fyralis.semantic_loop.object_states import (
    DEFAULT_QUESTION_STATE_OBJECTS,
    MAX_OBJECT_STATE_ESTABLISHING_EVIDENCE,
    MAX_QUESTION_STATE_CHARACTERS,
    MAX_QUESTION_STATE_ENTRIES,
    MAX_QUESTION_STATE_OBJECTS,
    DiscoveredStateEntry,
    ObjectLocalStateConflict,
    ObjectLocalStateEffect,
    ObjectLocalStateEntryHandle,
    ObjectLocalStateFormationContext,
    ObjectLocalStateHistoricalInput,
    ObjectLocalStateHistoricalVersion,
    ObjectLocalStateHistoryWindow,
    ObjectLocalStateReceipt,
    ObjectLocalStateRecord,
    ObjectLocalStateReviewOperation,
    ObjectLocalStateRevisionSupportMode,
    ObjectLocalStateSnapshot,
    ObjectLocalStateStore,
    ObjectLocalStateSupportMutation,
    ObjectLocalStateTarget,
    ObjectLocalStateVisibleProposition,
    PostgresObjectLocalStateStore,
    _PreparedAssimilationState,
    _PreparedLexicalState,
    make_object_local_state_effect,
    make_object_local_state_entry_effect,
    make_object_local_state_support_mutation,
    object_local_state_scope_allows,
)
from fyralis.semantic_loop.payload import digest, search_result_digest, turn_request_digest
from fyralis.semantic_loop.prompts import (
    INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
    INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    STATE_ONLY_PROMPT_VERSION,
    STATE_ONLY_PROTOCOL_VERSION,
    compact_search_results,
    sanitize_context,
    sanitize_object_local_state,
    trusted_instructions,
)
from fyralis.semantic_loop.question_intent import (
    _raw_question,
    comparison_question,
    requires_originals,
)
from fyralis.semantic_loop.state_discovery import discovery_operation
from fyralis.semantic_loop.state_entry_routing import (
    AuthorizedStateEntryCandidate,
    StateEntryRoutingObjectMetadata,
    StateEntryRoutingSignal,
    _entry_inputs,
    _pack_scored_state_entries,
    _score_active_state_entries,
    _ScoredStateEntries,
    route_active_state_entries,
)
from fyralis.semantic_loop.state_history import (
    StateHistoryCandidate,
    StateHistorySelectionReceipt,
    StateHistorySelectorConfig,
    _prepare_state_history_text,
    _PreparedStateHistoryText,
    _select_prepared_state_history,
)
from fyralis.semantic_loop.tools import (
    InvestigateCall,
    RememberCall,
    ReplaceCall,
    RetireCall,
    SameAsCall,
    SearchCall,
    StateEntryAdd,
    StateEntryEpistemicForm,
    StateEntryRevision,
    UpdateObjectStateCall,
)
from fyralis.semantic_loop.types import (
    AbstainCall,
    ActivatedInvestigation,
    AnswerCall,
    AnswerCitation,
    AnswerOutcome,
    AnswerSearchCoverage,
    AnswerSupportRepair,
    ContinueInvestigationCall,
    FrozenSemanticCall,
    HistoricalObjectStateContext,
    InvestigationDisposition,
    InvestigationDurability,
    InvestigationEffectReceipt,
    InvestigationSelection,
    NoChange,
    NoChangeCall,
    ObjectLocalStateContext,
    ObjectLocalStateEntryContext,
    ProtocolIssue,
    QuestionInputClosure,
    QuestionStateDiscoveryLead,
    RejectedNoncanonicalCall,
    RejectInvestigationCall,
    ResolveInvestigationCall,
    RunCapability,
    RunMode,
    SemanticCall,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticIssue,
    SemanticPhase,
    SemanticRepairScope,
    SemanticRunOutcome,
    SemanticRunRequest,
    SemanticSearchResult,
    SemanticSignalType,
    SemanticToolName,
    SemanticTurnRequest,
    SemanticTurnResponse,
    TriggerAccounting,
    TriggerSemanticDisposition,
)


class _StructuralResponse(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class _UnresolvedResponse(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class _RetryableResponse(RuntimeError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class _SemanticRepairNeeded(ValueError):
    def __init__(self, pending: "_PendingRepair") -> None:
        self.pending = pending
        super().__init__(pending.error_code)


@dataclass(frozen=True)
class _PendingRepair:
    original_calls: tuple[SemanticCall, ...]
    scope: SemanticRepairScope
    error_code: str


@dataclass(frozen=True)
class _PreparedObjectStateHistory:
    """An unchanged, freshly governed owner's history derivation inside one workspace."""

    current: ObjectLocalStateRecord
    candidates: tuple[ObjectLocalStateRecord, ...]
    candidate_text: tuple[StateHistoryCandidate, ...]
    current_text: str | None
    text: _PreparedStateHistoryText | None = None
    selection_key: tuple[str, int, int, int] | None = None
    selection: StateHistorySelectionReceipt | None = None


@dataclass
class _ExecutionState:
    exposure: CanonicalExposure
    context: ContextBundle
    object_state_snapshot: ObjectLocalStateSnapshot | None = None
    lexical_preparation: _PreparedLexicalState | None = None
    assimilation_preparation: _PreparedAssimilationState | None = None
    state_graph: tuple[frozenset[ObjectId], frozenset[ObjectId]] | None = None
    state_history: dict[ObjectId, _PreparedObjectStateHistory] = field(default_factory=dict)
    state_routing: _ScoredStateEntries | None = None
    state_entry_hydrator: Callable[["_ExecutionState", tuple[str, ...]], None] | None = None
    goal_snapshot: GoalSnapshot | None = None
    goal_lookups: tuple[GoalLookupReceipt, ...] = ()
    inquiry_lookup_ids: set[str] = field(default_factory=set)
    goal_disposition: GoalDisposition | None = None
    goal_wire_rejection: GoalRejection | None = None
    investigation_activation: InvestigationActivation = field(
        default_factory=InvestigationActivation
    )
    searches: list[SearchResultBundle] = field(default_factory=list)
    search_digests: set[str] = field(default_factory=set)
    search_progress_fingerprints: list[str] = field(default_factory=list)
    protocol_corrections: int = 0
    semantic_repairs: int = 0
    protocol_issues: tuple[ProtocolIssue, ...] = ()
    pending_repair: _PendingRepair | None = None
    admitted: (
        tuple[tuple[SemanticCall, ...], "_AdmittedFinalization", GoalDisposition | None] | None
    ) = None
    state_read_cache: tuple[object, tuple[ObjectLocalStateEntryHandle, ...]] | None = None

    @property
    def repairs(self) -> int:
        return self.protocol_corrections + self.semantic_repairs


@dataclass(frozen=True)
class PreparedIdentityContext:
    """Ephemeral authorized handoff, valid only for its exact request and transaction."""

    request: SemanticRunRequest
    turn: SemanticTurnRequest
    state: _ExecutionState
    transaction: object | None


@dataclass(frozen=True)
class _AdmittedFinalization:
    bound: BoundMemoryRequest | None
    state_effects: tuple[ObjectLocalStateEffect, ...]
    state_supports: tuple[ObjectLocalStateSupportMutation, ...]
    openings: tuple[InvestigationOpenEffect, ...]
    decisions: tuple[InvestigationDecisionEffect, ...]
    has_frontier_effects: bool
    investigation_evidence_ids: frozenset[EvidenceId]
    keep_only: bool
    rejected_openings: tuple[RejectedNoncanonicalCall, ...] = ()


@dataclass(frozen=True)
class SemanticConversationTurn:
    """One journaled provider boundary, with the runtime's actual Search executor."""

    request: SemanticTurnRequest
    execute_search: InlineSearchExecutor | None
    current_turn: Callable[[], SemanticTurnRequest]
    lookup_investigations: Callable[[dict[str, Any]], dict[str, Any]] | None = None
    lookup_goals: Callable[[dict[str, Any]], dict[str, Any]] | None = None
    validate_proposal: Callable[[SemanticTurnResponse], tuple[str, ...]] | None = None
    read_evidence: InlineSearchExecutor | None = None
    reacquire_evidence: Callable[[EvidenceId], InlineSearchResult] | None = None


class SemanticConversation:
    """Advance the ordinary runtime using responses from an already active conversation."""

    def __init__(
        self,
        execution: Generator[SemanticConversationTurn, SemanticTurnResponse, SemanticRunOutcome],
    ) -> None:
        self._execution = execution
        self.turn: SemanticConversationTurn | None = None
        self.outcome: SemanticRunOutcome | None = None
        self._advance(lambda: next(execution))

    def _advance(self, step: Callable[[], SemanticConversationTurn]) -> None:
        try:
            self.turn = step()
        except StopIteration as done:
            self.turn = None
            self.outcome = cast(SemanticRunOutcome, done.value)

    def accept(self, response: SemanticTurnResponse) -> None:
        if self.outcome is not None:
            raise SemanticRunConflict("conversation already completed")
        self._advance(lambda: self._execution.send(response))

    def fail(self, error: BaseException) -> None:
        if self.outcome is not None:
            raise SemanticRunConflict("conversation already completed")
        self._advance(lambda: self._execution.throw(error))

    def close(self) -> None:
        self._execution.close()


class SemanticLoop:
    """Coordinate semantic conversations, trusted admission and ordered effect application."""

    def __init__(
        self,
        model: SemanticModel,
        retriever: Retriever,
        exposure_resolver: ExposureResolver,
        admission: TrustedAdmission,
        memory_writer: MemoryWriter | None,
        journal: RunJournal,
        investigation_store: InvestigationStore | None = None,
        object_state_store: ObjectLocalStateStore | None = None,
        evidence_hydrator: EvidenceHydrator | None = None,
        search_replay_resolver: SearchReplayResolver | None = None,
        goal_store: PostgresGoalStore | None = None,
        publication_transaction: Callable[[], AbstractContextManager[None]] | None = None,
        publication_token: Callable[[], object | None] | None = None,
        question_cancelled: Callable[[PrincipalContext, str], bool] | None = None,
    ) -> None:
        self._publication_transaction = publication_transaction or nullcontext
        self._publication_token = publication_token or (lambda: None)
        self._question_cancelled = question_cancelled
        self._goal_store = goal_store
        self._model = model
        self._retriever = retriever
        self._exposure_resolver = exposure_resolver
        self._admission = admission
        self._memory_writer = memory_writer
        self._journal = journal
        self._investigation_store = investigation_store
        self._object_state_store = object_state_store
        self._evidence_hydrator = evidence_hydrator
        self._search_replay_resolver = search_replay_resolver

    @discovery_operation()
    def _read_initial_object_state(
        self,
        request: SemanticRunRequest,
        exposure: CanonicalExposure,
        activation: InvestigationActivation,
        *,
        previous_snapshot: ObjectLocalStateSnapshot | None = None,
        preparation_state: _ExecutionState | None = None,
    ) -> ObjectLocalStateSnapshot | None:
        if self._object_state_store is None:
            return None
        if request.mode == RunMode.QUESTION:
            from fyralis.semantic_loop.question_intent import (
                broader_state_requested,
                recent_company_question,
                source_references,
                state_retrieval_question,
            )

            question = request.context.trigger.question or ""
            source_reads = source_references(question)
            if (
                not source_reads
                and request.config.product_question
                and request.config.prompt_version.startswith(
                    (
                        "product-ask-v33-",
                        "product-ask-v34-",
                        "product-ask-v35-",
                        "product-ask-v36-",
                        "product-ask-v37-",
                    )
                )
                and not broader_state_requested(question)
            ):
                source_reads = source_references(state_retrieval_question(question))
            if (
                request.config.product_question
                and source_reads
                and not request.question_state_entry_version_ids
            ):
                # The selected originals already define this read. Unrelated State
                # nominations must not add competing subjects or a second source budget.
                return ObjectLocalStateSnapshot(
                    access_scope_digest=request.context.snapshot.access_scope_digest
                )
            # Goal Gap/Next already carry explicit owner/grounding and retain Evidence Search.
            # Current synthesis needs the same qualified knowledge view as comparison:
            # an ordinary status question can depend on a short later decision beside
            # long history. Keep older frozen questions' original preparation limits.
            goal_state_limits = (
                {"max_objects": 12, "max_entries": 32, "max_characters": 24_000}
                if request.config.product_question
                and (
                    request.config.prompt_version.startswith(
                        ("product-ask-v35-", "product-ask-v36-", "product-ask-v37-")
                    )
                    or comparison_question(request.context.trigger.question or "")
                    or recent_company_question(request.context.trigger.question or "")
                )
                else {"max_objects": 6, "max_entries": 12, "max_characters": 8_000}
                if request.config.product_question
                else {"max_objects": 12, "max_entries": 32, "max_characters": 16_000}
                if request.config.goal_gap or request.goal_next_context is not None
                else {}
            )
            product_question = request.config.product_question
            object_state_snapshot = self._object_state_store.search(
                request.tenant_id,
                request.principal,
                request.context.snapshot,
                request.context.trigger.question or "",
                seed_object_ids=_question_state_seed_ids(request, exposure),
                candidate_entry_version_ids=request.question_state_entry_version_ids,
                embedding_discovery=not product_question,
                include_discovery_leads=product_question,
                max_objects=goal_state_limits.get("max_objects", 12),
                max_entries=goal_state_limits.get("max_entries", 32),
                max_characters=goal_state_limits.get("max_characters", 16_000),
            )
        else:
            prepare_assimilation = getattr(
                self._object_state_store,
                "prepare_assimilation_state",
                None,
            )
            if request.mode == RunMode.ASSIMILATE and callable(prepare_assimilation):
                return self._read_assimilation_object_state(
                    request,
                    exposure,
                    activation,
                    previous_snapshot=previous_snapshot,
                    preparation_state=preparation_state,
                )
            direct_state_ids = tuple(
                sorted(
                    {
                        *_object_state_target_ids(request, exposure),
                        *(
                            object_id
                            for record in activation.records
                            for object_id in record.focus_object_ids
                        ),
                    },
                    key=str,
                )
            )
            object_state_snapshot = self._load_prepared_state_targets(
                request,
                direct_state_ids,
                previous_snapshot,
            )
            fallback_id = request.config.company_state_owner_object_id
            if fallback_id is not None and RunCapability.OBJECT_STATE in request.capabilities:
                fallback = next(
                    t for t in object_state_snapshot.targets if t.object_id == fallback_id
                )
                if fallback.object_kind != ObjectKind.ORGANIZATION:
                    raise ObjectLocalStateConflict("company State owner must be an organization")
            # Existing grounded relationships select reconsideration candidates, not
            # automatic changes. Traverse through reached owners; keep direct roots direct.
            direct_owners = set(direct_state_ids) | {
                target.object_id for target in object_state_snapshot.targets
            }
            graph = preparation_state.state_graph if preparation_state is not None else None
            # The session has freshly checked canonical data/authority before advancing
            # this workspace. Its old closure stays valid; only new roots need traversal.
            visited = set(graph[1]) if graph is not None and graph[0] <= direct_owners else set()
            frontier = tuple(sorted(direct_owners - visited, key=str))
            visited.update(direct_owners)
            while frontier:
                referenced = self._object_state_store.discover_referenced_active(
                    request.tenant_id,
                    request.principal,
                    request.context.snapshot,
                    frontier,
                    exclude_object_ids=tuple(sorted(visited, key=str)),
                )
                frontier = tuple(sorted(set(referenced) - visited, key=str))
                visited.update(frontier)
            if preparation_state is not None:
                preparation_state.state_graph = (frozenset(direct_owners), frozenset(visited))
            # Rank a large neighborhood before loading every owner's full State.
            # Preserve direct roots and explicit prior delivery/correction requirements.
            related_ids = tuple(sorted(visited - direct_owners, key=str))
            previous = request.context.trigger.previous_evidence_handle
            corrected_ids = tuple(
                item.evidence_id for item in exposure.evidence if item.handle == previous
            )
            retained_owner_ids = (
                set(
                    self._object_state_store.owners_for_entries(
                        request.tenant_id,
                        request.principal,
                        request.context.snapshot,
                        request.retained_state_entry_handles,
                        governing_object_ids=(
                            related_ids if len(related_ids) > DEFAULT_QUESTION_STATE_OBJECTS else ()
                        ),
                        corrected_evidence_ids=corrected_ids,
                    )
                )
                if request.retained_state_entry_handles
                or len(related_ids) > DEFAULT_QUESTION_STATE_OBJECTS
                else set()
            )
            protected_ids = retained_owner_ids - direct_owners
            discoveries: list[ObjectLocalStateSnapshot] = []
            if (
                self._object_state_store.semantic_search_enabled
                or len(related_ids) > DEFAULT_QUESTION_STATE_OBJECTS
            ):
                questions = tuple(
                    evidence.content
                    for evidence in request.context.visible_evidence
                    if evidence.handle
                    in {
                        *request.context.trigger.evidence_handles,
                        *_source_context_handles(request.context),
                    }
                )
                prepare_lexical = getattr(
                    self._object_state_store,
                    "_prepare_lexical_search_many",
                    None,
                )
                if (
                    preparation_state is not None
                    and callable(prepare_lexical)
                    and not self._object_state_store.semantic_search_enabled
                ):
                    found, lexical = prepare_lexical(
                        request.tenant_id,
                        request.principal,
                        request.context.snapshot,
                        questions,
                        seed_object_ids=direct_state_ids,
                        previous=preparation_state.lexical_preparation,
                    )
                    preparation_state.lexical_preparation = lexical
                else:
                    found = self._object_state_store.search_many(
                        request.tenant_id,
                        request.principal,
                        request.context.snapshot,
                        questions,
                        seed_object_ids=direct_state_ids,
                    )
                discoveries.extend(found)
            selected_related = set(related_ids)
            if len(related_ids) > DEFAULT_QUESTION_STATE_OBJECTS:
                # Each source gets a turn before one broad source can consume the budget.
                rankings = [
                    tuple(
                        dict.fromkeys(
                            hit.object_id
                            for hit in found.discovered_entries
                            if hit.object_id in selected_related
                        )
                    )
                    or tuple(
                        target.object_id
                        for target in found.targets
                        if target.object_id in selected_related
                    )
                    for found in discoveries
                ]
                selected_related = set()
                for row in zip_longest(*rankings):
                    for object_id in row:
                        if (
                            object_id is not None
                            and len(selected_related) < DEFAULT_QUESTION_STATE_OBJECTS
                        ):
                            selected_related.add(object_id)
                object_state_snapshot = object_state_snapshot.model_copy(
                    update={
                        "selection_truncated": selected_related != set(related_ids),
                    }
                )
            full_ids = tuple(sorted(selected_related | protected_ids, key=str))
            if full_ids:
                full_related = self._load_prepared_state_targets(
                    request,
                    full_ids,
                    previous_snapshot,
                )
                full_related = full_related.model_copy(
                    update={
                        "targets": tuple(
                            target.model_copy(
                                update={
                                    "write_scope": (
                                        "affected_existing"
                                        if target.object_id in related_ids
                                        else "visible_support_only"
                                    )
                                }
                            )
                            if target.write_scope == "direct"
                            else target
                            for target in full_related.targets
                        )
                    }
                )
                object_state_snapshot = _merge_state_discovery(object_state_snapshot, full_related)
            for discovered in discoveries:
                object_state_snapshot = _merge_state_discovery(object_state_snapshot, discovered)
            object_state_snapshot = _select_object_state_history(
                request,
                exposure,
                activation,
                object_state_snapshot,
                self._object_state_store,
                preparation_state=preparation_state,
            )
        return object_state_snapshot

    def _read_assimilation_object_state(
        self,
        request: SemanticRunRequest,
        exposure: CanonicalExposure,
        activation: InvestigationActivation,
        *,
        previous_snapshot: ObjectLocalStateSnapshot | None,
        preparation_state: _ExecutionState | None,
        refresh_history: bool = False,
    ) -> ObjectLocalStateSnapshot:
        """Read mutation heads separately from the one authorized recall candidate union."""
        assert self._object_state_store is not None
        direct_ids = tuple(
            sorted(
                set(_object_state_target_ids(request, exposure))
                | {oid for record in activation.records for oid in record.focus_object_ids},
                key=str,
            )
        )
        selected = self._load_prepared_state_targets(
            request,
            direct_ids,
            previous_snapshot,
            selected=True,
        )
        company = request.config.company_state_owner_object_id
        if company is not None and RunCapability.OBJECT_STATE in request.capabilities:
            fallback = next(target for target in selected.targets if target.object_id == company)
            if fallback.object_kind != ObjectKind.ORGANIZATION:
                raise ObjectLocalStateConflict("company State owner must be an organization")
        direct = set(direct_ids) | {target.object_id for target in selected.targets}
        graph = preparation_state.state_graph if preparation_state is not None else None
        visited = set(graph[1]) if graph is not None and graph[0] <= direct else set()
        frontier = tuple(sorted(direct - visited, key=str))
        visited.update(direct)
        while frontier:
            owners = self._object_state_store.discover_referenced_active(
                request.tenant_id,
                request.principal,
                request.context.snapshot,
                frontier,
                exclude_object_ids=tuple(sorted(visited, key=str)),
            )
            frontier = tuple(sorted(set(owners) - visited, key=str))
            visited.update(frontier)
        state = preparation_state or _ExecutionState(
            exposure=exposure,
            context=request.context,
            investigation_activation=activation,
        )
        state.state_graph = (frozenset(direct), frozenset(visited))
        _, signals = _state_routing_signals(request, state, selected)
        read_signals, _ = _state_read_routing_signals(request, state)
        # Preserve the existing optional embedding nomination. It supplements the
        # exact compact pool; it never replaces per-source final routing or grants
        # mutation scope. Disabled transports never enter this branch.
        semantic_discoveries: tuple[ObjectLocalStateSnapshot, ...] = ()
        if self._object_state_store.semantic_search_enabled:
            semantic_discoveries = self._object_state_store.search_many(
                request.tenant_id,
                request.principal,
                request.context.snapshot,
                tuple(
                    evidence.content
                    for evidence in request.context.visible_evidence
                    if evidence.handle
                    in {
                        *request.context.trigger.evidence_handles,
                        *_source_context_handles(request.context),
                    }
                ),
                seed_object_ids=direct_ids,
            )
        semantic_handles = tuple(
            dict.fromkeys(
                hit.entry.handle
                for discovery in semantic_discoveries
                for hit in discovery.discovered_entries
                if hit.is_current
            )
        )
        prepare = self._object_state_store.prepare_assimilation_state
        found, state.assimilation_preparation = prepare(
            request.tenant_id,
            request.principal,
            request.context.snapshot,
            (*signals, *read_signals),
            direct_object_ids=direct_ids,
            protected_entry_handles=tuple(
                dict.fromkeys(
                    (
                        *request.retained_state_entry_handles,
                        *semantic_handles,
                    )
                )
            ),
            governing_object_ids=tuple(sorted(visited, key=str)),
            previous=state.assimilation_preparation,
        )
        for supplemental in semantic_discoveries:
            found = _merge_state_discovery(found, supplemental)
        related = visited - direct
        found = found.model_copy(
            update={
                "targets": tuple(
                    target.model_copy(update={"write_scope": "affected_existing"})
                    if target.object_id in related
                    and target.state_access_scope_digest
                    in {
                        None,
                        request.context.snapshot.access_scope_digest,
                    }
                    else target
                    for target in found.targets
                )
            }
        )
        selected = _merge_state_discovery(selected, found)
        targets_by_owner = {target.object_id: target for target in selected.targets}
        if any(
            hit.is_current
            and (target := targets_by_owner.get(hit.object_id)) is not None
            and (
                target.current is None
                or hit.entry.entry_version_id not in target.current.active_entry_version_ids
            )
            for hit in found.discovered_entries
        ):
            selected = selected.model_copy(
                update={
                    "selection_truncated": True,
                    "discovery_omissions": tuple(
                        dict.fromkeys(
                            (
                                *selected.discovery_omissions,
                                "additional_authorized_state_scopes_not_in_current_mutation_head",
                            )
                        )
                    ),
                }
            )
        return _select_object_state_history(
            request,
            exposure,
            activation,
            selected,
            self._object_state_store,
            preparation_state=state,
            refresh_history=refresh_history,
        )

    def _load_prepared_state_targets(
        self,
        request: SemanticRunRequest,
        object_ids: tuple[ObjectId, ...],
        previous: ObjectLocalStateSnapshot | None,
        *,
        selected: bool = False,
    ) -> ObjectLocalStateSnapshot:
        """Extend the existing raw authorized read, never the previously selected output.

        The native caller rechecks canonical/authority versions before advancing a prepared
        context. Direct and affected targets contain the complete frozen current State;
        discovery-only targets may be partial and must be loaded normally when promoted.
        """
        assert self._object_state_store is not None
        store = self._object_state_store

        def load(ids: tuple[ObjectId, ...]) -> ObjectLocalStateSnapshot:
            if selected:
                return store.load_selected(
                    request.tenant_id,
                    request.principal,
                    request.context.snapshot,
                    ids,
                    entry_version_ids=(),
                )
            return store.load(
                request.tenant_id,
                request.principal,
                request.context.snapshot,
                ids,
            )

        if (
            previous is None
            or previous.access_scope_digest != request.context.snapshot.access_scope_digest
        ):
            return load(object_ids)
        reusable = {
            target.object_id: target
            for target in previous.targets
            if target.write_scope in {"direct", "affected_existing"}
            and (selected or target.state_complete)
        }
        families = {
            target.representative_object_id or target.object_id
            for oid in object_ids
            if (target := reusable.get(oid)) is not None
        }
        targets = {}
        for oid, target in reusable.items():
            if (target.representative_object_id or oid) not in families:
                continue
            current = target.current
            if current is not None and current.state_contract_version == 2:
                from fyralis.semantic_loop.object_states import render_object_local_state_entries

                entries = tuple(sorted(current.active_entries, key=lambda entry: entry.entry_id))
                current = current.model_copy(
                    update={
                        "active_entries": entries,
                        "summary": render_object_local_state_entries(entries),
                    }
                )
            targets[oid] = target.model_copy(update={"write_scope": "direct", "current": current})
        missing = tuple(oid for oid in object_ids if oid not in reusable)
        fresh = load(missing)
        targets.update((target.object_id, target) for target in fresh.targets)
        ordered = tuple(targets[oid] for oid in sorted(targets, key=str))
        from fyralis.semantic_loop.object_states import _state_context_object_ids

        needed = set(_state_context_object_ids(ordered))
        metadata = {
            item.object_id: item for item in (*previous.context_objects, *fresh.context_objects)
        }
        if not needed <= metadata.keys():
            # Incomplete historical/support-only metadata is not a reusable full read.
            return load(object_ids)
        return ObjectLocalStateSnapshot(
            access_scope_digest=request.context.snapshot.access_scope_digest,
            targets=ordered,
            context_objects=tuple(metadata[oid] for oid in sorted(needed, key=str)),
        )

    def lookup_investigations(
        self,
        request: SemanticRunRequest,
        payload: dict[str, Any],
        *,
        turn: SemanticTurnRequest | None = None,
        delivered_ids: set[str] | None = None,
    ) -> dict[str, Any]:
        """Lookup IDs authorize reuse only, never State or Investigation mutation."""
        if self._investigation_store is None:
            return {
                "items": [],
                "total": 0,
                "next_offset": None,
                "reference_authority": "reuse_only",
            }
        # Validate against the same Object catalogue delivered to the model, including
        # State-discovered owners and exact hydrated Search results, not bootstrap alone.
        current = turn if turn is not None else self.preview_identity_turn(request)
        issued = {item.handle: item for item in current.context.resolved_objects}
        for result in current.search_results:
            issued.update({item.handle: item for item in result.results.resolved_objects})
        base_handles = {item.handle for item in request.context.resolved_objects}
        direct_labels = {
            make_run_handle(
                request.tenant_id, request.context.snapshot, HandleKind.OBJECT, str(oid)
            ): oid
            for oid in getattr(request, "direct_state_object_ids", ())
        }
        direct_labels = {
            handle: oid
            for handle, oid in direct_labels.items()
            if handle in issued and handle not in base_handles
        }
        store = getattr(self, "_object_state_store", None)
        fresh_labels = None
        if direct_labels and store is not None:
            try:
                fresh_labels = store.load_selected(
                    request.tenant_id,
                    request.principal,
                    request.context.snapshot,
                    (),
                    entry_version_ids=(),
                    context_object_ids=tuple(direct_labels.values()),
                )
            except ObjectLocalStateConflict as error:
                raise RetrievalHandleError(
                    "Investigation focus Object is no longer readable"
                ) from error
        context = request.context.model_copy(
            update={
                "resolved_objects": tuple(
                    item
                    for handle, item in issued.items()
                    if fresh_labels is None or handle not in direct_labels
                )
            }
        )
        exposure = self._exposure_resolver.expose(request.tenant_id, request.principal, context)
        issued_objects = {item.handle.token: item.object_id for item in exposure.objects}
        if fresh_labels is not None:
            issued_objects.update(
                {
                    make_run_handle(
                        request.tenant_id,
                        request.context.snapshot,
                        HandleKind.OBJECT,
                        str(item.object_id),
                    ).token: item.object_id
                    for item in fresh_labels.context_objects
                }
            )
        requested = payload.get("focus_objects", [])
        if not isinstance(requested, list) or any(
            token not in issued_objects for token in requested
        ):
            raise ValueError("Investigation lookup focus must use issued Object handles")
        question = payload.get("question")
        resolution_need = payload.get("resolution_need", "")
        if (
            not isinstance(question, str)
            or not question.strip()
            or not isinstance(resolution_need, str)
        ):
            raise ValueError("Investigation lookup requires question and resolution_need text")
        from fyralis.foundation import current_pursuit_id, reserve_tool

        if current_pursuit_id() is not None:
            reserve_tool("inquiry-lookup:" + str(request.semantic_run_id) + ":" + digest(payload))
        page = self._investigation_store.search_open(
            request.tenant_id,
            request.principal,
            question,
            resolution_need,
            tuple(issued_objects[token] for token in requested),
            evidence_cutoff_sequence=request.context.snapshot.evidence_cutoff_sequence,
            offset=int(payload.get("offset", 0)),
            limit=int(payload.get("limit", 20)),
            snapshot=request.context.snapshot,
        )
        if delivered_ids is not None:
            delivered_ids.update(item.investigation_id for item in page.items)
        return page.model_dump(mode="json")

    def select_investigation(
        self, request: SemanticRunRequest, payload: dict[str, Any]
    ) -> InvestigationSelection:
        """Validate a batch lookup selection without changing inquiry lifecycle state."""
        if (
            request.mode != RunMode.ASSIMILATE
            or RunCapability.OBJECT_STATE not in request.capabilities
            or self._investigation_store is None
        ):
            raise ValueError("inquiry update selection requires assimilation State capability")
        tokens = payload.get("evidence_handles")
        if (
            not isinstance(tokens, list)
            or not tokens
            or any(not isinstance(token, str) for token in tokens)
        ):
            raise ValueError("inquiry selection requires issued trigger evidence_handles")
        exposure = self._exposure_resolver.expose(
            request.tenant_id, request.principal, request.context
        )
        trigger = set(request.context.trigger.evidence_handles)
        evidence = {
            item.handle.token: item.evidence_id
            for item in exposure.evidence
            if item.handle in trigger
        }
        if not set(tokens) <= set(evidence):
            raise ValueError("inquiry selection Evidence must be issued current trigger handles")
        selection = InvestigationSelection.model_validate(
            {
                "investigation_id": payload.get("select_investigation_id"),
                "evidence_ids": tuple(evidence[token] for token in tokens),
                "reason": payload.get("reason"),
            }
        )
        existing = request.prior_investigation_selections
        prior = next(
            (item for item in existing if item.investigation_id == selection.investigation_id),
            None,
        )
        activation = self._activate_investigations(request, exposure)
        if prior is not None:
            if prior != selection:
                raise ValueError("inquiry selection replay changed its Evidence or reason")
            return prior
        issued_ids = {item.investigation_id for item in activation.records}
        if (
            len(issued_ids | {selection.investigation_id})
            > request.config.max_activated_investigations_per_run
        ):
            raise ValueError("inquiry selection exceeds the existing activation budget")
        selected_request = request.model_copy(
            update={"prior_investigation_selections": (*existing, selection)}
        )
        try:
            self._activate_investigations(selected_request, exposure)
        except InvestigationStoreConflict as error:
            # Unavailable selections are expected tool corrections, not host defects.
            raise ValueError(str(error)) from error
        return selection

    def initial_investigation_catalog(
        self, request: SemanticRunRequest, *, limit: int = 20
    ) -> dict[str, Any]:
        """Expose a complete small authorized backlog before the first joint model call."""
        if self._investigation_store is None:
            return {"complete": True, "items": [], "total": 0}
        page = self._investigation_store.search_open(
            request.tenant_id,
            request.principal,
            "",
            "",
            (),
            evidence_cutoff_sequence=request.context.snapshot.evidence_cutoff_sequence,
            limit=limit,
            snapshot=request.context.snapshot,
        )
        complete = page.next_offset is None
        return {
            "complete": complete,
            "total": page.total,
            "items": [
                {
                    "investigation_id": item.investigation_id,
                    "question": item.question,
                    "resolution_need": item.resolution_need,
                    "access_compartments": item.access_compartments,
                }
                for item in page.items
            ]
            if complete
            else [],
        }

    def _provider_current_turn(
        self, request: SemanticRunRequest, state: _ExecutionState
    ) -> SemanticTurnRequest:
        try:
            return self._turn_request(request, state)
        except RetrievalBudgetExceeded as error:
            raise SemanticHostDefect("mandatory_context_budget_exceeded") from error

    def validate_identity_proposal(
        self, request: SemanticRunRequest, response: SemanticTurnResponse
    ) -> tuple[str, ...]:
        """Canonical prefreeze validation: no journal or canonical effects are written."""
        state = self._preview_identity_state(request)
        return self._validate_proposal(request, state, response)

    def _validate_proposal(
        self,
        request: SemanticRunRequest,
        state: _ExecutionState,
        response: SemanticTurnResponse,
        *,
        turn: SemanticTurnRequest | None = None,
        retain_plan: bool = False,
    ) -> tuple[str, ...]:
        turn = turn or self._turn_request(request, state)
        state.admitted = None
        disposition = None
        try:
            plan = self._prepare_finalization(request, state, turn, response.calls)
            if response.goal_rejection is not None:
                return (response.goal_rejection.error_code,)
            goal_calls = tuple(c for c in response.calls if isinstance(c, GoalUpdateCall))
            if goal_calls:
                disposition = self._admit_goal_proposal(request, state, turn, goal_calls)
                if disposition.rejection is not None:
                    return (disposition.rejection.error_code,)
        except _SemanticRepairNeeded as error:
            return (error.pending.error_code,)
        except (_StructuralResponse, _UnresolvedResponse, _RetryableResponse) as error:
            return (error.code,)
        if retain_plan:
            state.admitted = (response.calls, plan, disposition)
        return ()

    def preview_identity_turn(
        self, request: SemanticRunRequest, *, retain_issued_state_entries: bool = False
    ) -> SemanticTurnRequest:
        """Read the same frozen State selection without opening an inference journal."""
        state = self._preview_identity_state(request)
        return self._identity_turn(request, state, retain_issued_state_entries)[1]

    def _identity_turn(
        self,
        request: SemanticRunRequest,
        state: _ExecutionState,
        retain: bool = True,
        *,
        object_local_states: tuple[ObjectLocalStateContext, ...] | None = None,
    ) -> tuple[SemanticRunRequest, SemanticTurnRequest]:
        if object_local_states is None:
            # Keep the full authorized projection: a repair turn can compact its
            # returned owners/Evidence, which is not the input to a later render.
            object_local_states = _object_local_state_contexts(request, state)
        turn = self._turn_request(request, state, object_local_states=object_local_states)
        if retain:
            retained = tuple(
                dict.fromkeys(
                    (
                        *request.retained_state_entry_handles,
                        *(
                            entry.entry
                            for owner in turn.object_local_states
                            for entry in owner.entries
                        ),
                    )
                )
            )
            if retained != request.retained_state_entry_handles:
                # Retention is bookkeeping for the next selection. It changes no
                # field in this already-rendered turn; no second render is needed.
                request = request.model_copy(update={"retained_state_entry_handles": retained})
        return request, turn

    def prepare_identity_context(self, request: SemanticRunRequest) -> PreparedIdentityContext:
        state = self._preview_identity_state(request)
        request, turn = self._identity_turn(request, state)
        return PreparedIdentityContext(request, turn, state, self._publication_token())

    def advance_identity_context(
        self,
        request: SemanticRunRequest,
        prepared: PreparedIdentityContext,
        *,
        known_exposure: CanonicalExposure | None = None,
        acquired_exposure: CanonicalExposure | None = None,
        acquired_searches: tuple[tuple[SearchResultBundle, CanonicalExposure], ...] = (),
    ) -> PreparedIdentityContext | None:
        """Advance compatible additions after the session's fresh canonical/authority check."""
        self._check_prepared(prepared.request, prepared)
        previous = prepared.request
        if acquired_searches and len(acquired_searches) != (
            len(request.prior_searches) - len(previous.prior_searches)
        ):
            raise SemanticRunConflict("acquired_search_scope_changed")
        if request == previous:
            state = self._copy_prepared_state(prepared)
            state.admitted = None
            return replace(prepared, state=state)
        # Receipts, identities, inquiry selections and governing options stay exact.
        # Read-only inquiry lookup IDs record delivery for final novelty/reuse review;
        # they do not activate inquiries or change the prepared State/history view.
        # An exact read can select an already loaded direct owner without changing
        # State discovery. Effective roots are checked below before reusing the view.
        # Exact hydration sorts acquired originals by source sequence, so an older read
        # can precede an existing member. Membership may grow/reorder, but every already
        # issued record must stay exact. Search receipts still advance by ordinal prefix.
        if (
            request.model_copy(
                update={
                    "context": previous.context,
                    "prior_searches": previous.prior_searches,
                    "prior_inquiry_lookup_ids": previous.prior_inquiry_lookup_ids,
                    "document_read_evidence_handles": previous.document_read_evidence_handles,
                    "direct_state_object_ids": previous.direct_state_object_ids,
                    "state_read_selections": previous.state_read_selections,
                    "retained_state_entry_handles": previous.retained_state_entry_handles,
                }
            )
            != previous
            or request.prior_searches[: len(previous.prior_searches)] != previous.prior_searches
            or not set(previous.prior_inquiry_lookup_ids) <= set(request.prior_inquiry_lookup_ids)
            or not set(previous.document_read_evidence_handles)
            <= set(request.document_read_evidence_handles)
            or not set(previous.state_read_selections) <= set(request.state_read_selections)
            or not set(previous.retained_state_entry_handles)
            <= set(request.retained_state_entry_handles)
        ):
            return None
        fields = ("visible_evidence", "resolved_objects", "source_context")
        if (
            request.context.model_copy(
                update={
                    **{name: getattr(previous.context, name) for name in fields},
                    # Bootstrap accounts for newly issued Object rows. Keep that
                    # current receipt below; it is not a State dependency.
                    "budget_report": previous.context.budget_report,
                }
            )
            != previous.context
        ):
            return None
        for name in fields:
            current = getattr(request.context, name)
            old = getattr(previous.context, name)
            by_handle = {item.handle: item for item in current}
            if any(by_handle.get(item.handle) != item for item in old):
                return None
        state = self._copy_prepared_state(prepared)
        state.admitted = None
        if request.context != previous.context:
            hint = state.exposure
            if known_exposure is not None and known_exposure.snapshot == hint.snapshot:
                hint = _merge_exposure(hint, known_exposure)
            acquired = _acquired_original_exposure(
                previous.context,
                request.context,
                acquired_exposure,
                state.exposure,
            )
            if acquired is not None:
                if {item.handle for item in request.context.resolved_objects} != {
                    item.handle for item in previous.context.resolved_objects
                }:
                    # New Objects may unclip old-source bindings. Refresh those
                    # sources only; the new originals have already been acquired.
                    old_handles = {item.handle for item in previous.context.visible_evidence}
                    old_packet = _exposure_read_context(
                        request.context,
                        tuple(
                            item
                            for item in request.context.visible_evidence
                            if item.handle in old_handles
                        ),
                    )
                    exposure = self._expose_prepared_context(
                        request,
                        old_packet,
                        _merge_exposure(hint, acquired),
                    )
                    state.exposure = _merge_exposure(state.exposure, exposure)
                state.exposure = _merge_exposure(state.exposure, acquired)
            else:
                additions = _exposure_additions_context(previous.context, request.context)
                if additions is not None:
                    exposure = self._expose_prepared_context(request, additions, hint)
                    state.exposure = _merge_exposure(state.exposure, exposure)
            # Fresh preparation starts with this exact context recipe; Search remains
            # separately replayed below. Preserve its current delivery order too.
            state.context = request.context
        self._seed_prior_searches(
            request,
            state,
            start=len(previous.prior_searches),
            acquired_searches=acquired_searches,
        )
        self._expand_goal_scope(request, state)
        old_roots = set(_object_state_target_ids(previous, prepared.state.exposure))
        roots = set(_object_state_target_ids(request, state.exposure))
        if not old_roots <= roots:
            return None
        # A newly read original can change the need without introducing an owner.
        # Compare the existing exact source/read signals, not a context-wide dirty
        # flag. Reordering unchanged originals alone needs no new nomination.
        previous_signals = _state_routing_signals(previous, prepared.state)[1]
        current_signals = _state_routing_signals(request, state)[1]
        needs_changed = (
            {signal.signal_id: signal for signal in previous_signals}
            != {signal.signal_id: signal for signal in current_signals}
            or _state_read_routing_signals(previous, prepared.state)
            != _state_read_routing_signals(request, state)
            or set(previous.retained_state_entry_handles)
            != set(request.retained_state_entry_handles)
        )
        if roots != old_roots or needs_changed:
            # Exact question lookup can retain an entry outside the delivered view
            # without changing roots or signals. Extend the authorized candidate pool
            # and hydrate that entry; retaining its handle alone never supplies a body.
            state.object_state_snapshot = self._read_initial_object_state(
                request,
                state.exposure,
                state.investigation_activation,
                previous_snapshot=prepared.state.object_state_snapshot,
                preparation_state=state,
            )
        request, turn = self._identity_turn(request, state)
        return PreparedIdentityContext(request, turn, state, self._publication_token())

    def _check_prepared(
        self, request: SemanticRunRequest, prepared: PreparedIdentityContext
    ) -> None:
        if (
            request.mode != RunMode.ASSIMILATE
            or prepared.transaction is None
            or prepared.transaction is not self._publication_token()
            or prepared.request != request
        ):
            raise SemanticRunConflict("prepared_context_scope_changed")

    @staticmethod
    def _copy_prepared_state(prepared: PreparedIdentityContext) -> _ExecutionState:
        copied: dict[str, Any] = {
            name: value.copy()
            for name, value in vars(prepared.state).items()
            if isinstance(value, (dict, list, set))
        }
        return replace(prepared.state, **copied)

    def validate_prepared_identity_proposal(
        self, prepared: PreparedIdentityContext, response: SemanticTurnResponse
    ) -> tuple[str, ...]:
        self._check_prepared(prepared.request, prepared)
        return self._validate_proposal(
            prepared.request, prepared.state, response, turn=prepared.turn, retain_plan=True
        )

    def _preview_identity_state(self, request: SemanticRunRequest) -> _ExecutionState:
        state = self._identity_read_state(request)
        state.object_state_snapshot = self._read_initial_object_state(
            request,
            state.exposure,
            state.investigation_activation,
            preparation_state=state,
        )
        self._restore_goal_lookups(request, state, request.prior_goal_lookups)
        return state

    def _expose_prepared_context(
        self,
        request: SemanticRunRequest,
        context: ContextBundle,
        known: CanonicalExposure | None = None,
    ) -> CanonicalExposure:
        # The concrete exact-ID hint narrows handle resolution only. Its normal
        # frozen/current authorization and canonical row loading still execute.
        expose = getattr(self._exposure_resolver, "_expose", None)
        if known is not None and callable(expose):
            return cast(
                CanonicalExposure,
                expose(
                    request.tenant_id,
                    request.principal,
                    context,
                    historical=False,
                    _known_exposure=known,
                ),
            )
        return self._exposure_resolver.expose(request.tenant_id, request.principal, context)

    def _identity_read_state(
        self,
        request: SemanticRunRequest,
        *,
        known_exposure: CanonicalExposure | None = None,
    ) -> _ExecutionState:
        """Fresh source, inquiry and Goal view shared by ordinary and creation reads."""
        exposure = self._expose_prepared_context(request, request.context, known_exposure)
        activation = self._activate_investigations(request, exposure)
        state = _ExecutionState(
            exposure=exposure,
            context=request.context,
            investigation_activation=activation,
        )
        self._configure_state_hydration(request, state)
        self._seed_prior_searches(request, state)
        goal_snapshot = None
        if RunCapability.GOAL in request.capabilities:
            assert self._goal_store is not None
            goal_snapshot = self._goal_store.load(
                request.tenant_id,
                request.principal,
                request.context.snapshot,
                object_ids=_goal_scope_object_ids(request, state.exposure),
                status="active",
                publication_sequence=(
                    request.prior_goal_lookups[0].snapshot.publication_sequence
                    if request.prior_goal_lookups
                    else None
                ),
            )
        state.goal_snapshot = goal_snapshot
        return state

    def _configure_state_hydration(
        self,
        request: SemanticRunRequest,
        state: _ExecutionState,
    ) -> None:
        if request.mode == RunMode.ASSIMILATE and callable(
            getattr(self._object_state_store, "hydrate_assimilation_state", None)
        ):
            # Functions remain immutable under checkpoint deepcopy; capturing a
            # bound store/loop as a dataclass field would copy its operational state.
            state.state_entry_hydrator = lambda active, versions: (
                self._hydrate_assimilation_entries(request, active, versions)
            )

    def _hydrate_assimilation_entries(
        self,
        request: SemanticRunRequest,
        state: _ExecutionState,
        versions: tuple[str, ...],
    ) -> None:
        if state.assimilation_preparation is None or state.object_state_snapshot is None:
            return
        assert self._object_state_store is not None
        records, prepared = self._object_state_store.hydrate_assimilation_state(
            request.tenant_id,
            request.principal,
            request.context.snapshot,
            versions,
            previous=state.assimilation_preparation,
        )
        by_version = {entry.entry_version_id: entry for entry in records}
        prior = state.object_state_snapshot
        direct = tuple(
            target.object_id for target in prior.targets if target.write_scope == "direct"
        )
        owners = tuple(
            sorted({ObjectId(prepared.rows[version]["object_id"]) for version in versions}, key=str)
        )
        materialized, prepared = self._object_state_store.materialize_assimilation_state(
            request.tenant_id,
            request.principal,
            request.context.snapshot,
            owners,
            entry_version_ids=versions,
            direct_object_ids=direct,
            previous=prepared,
        )
        related = state.state_graph[1] - set(direct) if state.state_graph is not None else set()
        materialized = materialized.model_copy(
            update={
                "targets": tuple(
                    target.model_copy(update={"write_scope": "affected_existing"})
                    if target.object_id in related
                    and target.state_access_scope_digest
                    in {
                        None,
                        request.context.snapshot.access_scope_digest,
                    }
                    else target
                    for target in materialized.targets
                )
            }
        )
        merged = _merge_state_discovery(prior, materialized)
        from fyralis.semantic_loop.object_states import render_object_local_state_entries

        state.object_state_snapshot = merged.model_copy(
            update={
                "targets": tuple(
                    target.model_copy(
                        update={
                            "current": target.current.model_copy(
                                update={
                                    "active_entries": tuple(
                                        by_version.get(entry.entry_version_id, entry)
                                        for entry in target.current.active_entries
                                    ),
                                    "summary": render_object_local_state_entries(
                                        tuple(
                                            by_version.get(entry.entry_version_id, entry)
                                            for entry in target.current.active_entries
                                        )
                                    )
                                    if target.current.state_contract_version == 2
                                    else target.current.summary,
                                },
                            )
                        }
                    )
                    if target.current is not None
                    else target
                    for target in merged.targets
                ),
                # The candidate corpus stays private. Reuse every unchanged lightweight
                # projection instead of copying thousands to overlay a few selected records.
                "discovered_entries": tuple(
                    hit.model_copy(update={"entry": by_version[hit.entry.entry_version_id]})
                    if hit.entry.entry_version_id in by_version
                    and hit.entry != by_version[hit.entry.entry_version_id]
                    else hit
                    for hit in merged.discovered_entries
                ),
            }
        )
        state.assimilation_preparation = prepared

    def _prepare_changed_identity_context(
        self,
        request: SemanticRunRequest,
        previous: PreparedIdentityContext,
        created_object_ids: tuple[ObjectId, ...] = (),
    ) -> PreparedIdentityContext | None:
        """Advance additive bindings and fenced creation after fresh dependency reads.

        Existing matches may add source bindings only to already prepared roots. The batch
        caller independently fences any created IDs in this publication transaction; empty
        new owners cannot occur in old State links or change their lexical ranks.
        Fresh reads still check all retained targets/support/identity metadata; final routing is
        rebuilt for actual new source needs. Tentative post-rollback State is never reusable.
        """
        self._check_prepared(previous.request, previous)
        old = previous.request
        prior = previous.state.object_state_snapshot
        if prior is None or self._object_state_store is None:
            return None
        before, after = old.context.snapshot, request.context.snapshot
        if (
            after.object_cutoff_version < before.object_cutoff_version
            or after.binding_cutoff_sequence < before.binding_cutoff_sequence
        ):
            return None
        if not created_object_ids and after.object_cutoff_version != before.object_cutoff_version:
            # Ordinary matches prove additive bindings, not registry growth. Only
            # the caller's independently fenced creation IDs permit that change.
            return None
        if (
            after.model_copy(
                update={
                    "object_cutoff_version": before.object_cutoff_version,
                    "binding_cutoff_sequence": before.binding_cutoff_sequence,
                }
            )
            != before
        ):
            return None
        if request.model_copy(
            update={
                "context": old.context,
                "prior_searches": old.prior_searches,
                "direct_state_object_ids": old.direct_state_object_ids,
            }
        ) != old or len(request.prior_searches) != len(old.prior_searches):
            return None
        for current_seed, seed in zip(request.prior_searches, old.prior_searches, strict=True):
            if (
                current_seed.request.model_copy(
                    update={
                        "snapshot": seed.request.snapshot,
                    }
                )
                != seed.request
            ):
                return None
            if (
                current_seed.replay.model_copy(
                    update={
                        "retrieval_coverage": seed.replay.retrieval_coverage,
                    }
                )
                != seed.replay
            ):
                return None
        # Identity changes bindings, not the trigger originals, their text or policy.
        if request.context.trigger != old.context.trigger:
            return None
        for name in (
            "current_propositions",
            "historical_predecessors",
            "directly_affected_propositions",
            "counterevidence_candidates",
            "unsettled_reconciliation_coverage",
        ):
            if getattr(request.context, name) != getattr(old.context, name):
                return None
        for name in ("resolved_objects", "source_context"):
            by_handle = {item.handle: item for item in getattr(request.context, name)}
            if any(by_handle.get(item.handle) != item for item in getattr(old.context, name)):
                return None
        sources = {item.handle: item for item in request.context.visible_evidence}
        for item in old.context.visible_evidence:
            current_evidence = sources.get(item.handle)
            # Binding projections are freshly recomputed below. Their added owners
            # must be old effective roots or the proved new empty IDs; immutable
            # source text/policy/revision still stays exact.
            if (
                current_evidence is None
                or current_evidence.model_copy(
                    update={
                        "bound_object_handles": item.bound_object_handles,
                        "references": item.references,
                    }
                )
                != item
            ):
                return None
        state = self._identity_read_state(
            request, known_exposure=(previous.state.exposure.model_copy(update={"snapshot": after}))
        )
        if state.investigation_activation != previous.state.investigation_activation:
            return None
        old_roots = set(_object_state_target_ids(old, previous.state.exposure))
        roots = set(_object_state_target_ids(request, state.exposure))
        created = set(created_object_ids)
        evidence_by_id = {item.evidence_id: item for item in state.exposure.evidence}
        changed_known_bindings = False
        for prior_exposure in previous.state.exposure.evidence:
            published_source = evidence_by_id.get(prior_exposure.evidence_id)
            if published_source is None:
                return None
            old_bindings = set(prior_exposure.bound_object_ids)
            new_bindings = set(published_source.bound_object_ids)
            if (
                not old_bindings <= new_bindings
                or new_bindings - old_bindings - created - old_roots
            ):
                # Global roots do not prove each original retained its grounding.
                # Subtraction or a new unfenced owner requires ordinary preparation.
                return None
            changed_known_bindings |= bool((new_bindings - old_bindings) & old_roots)
        if not old_roots <= roots or not roots - old_roots <= created:
            return None
        partial = tuple(target.object_id for target in prior.targets if not target.state_complete)
        fresh = self._object_state_store.load(
            request.tenant_id,
            request.principal,
            after,
            tuple(
                sorted(
                    {target.object_id for target in prior.targets if target.state_complete}
                    | created,
                    key=str,
                )
            ),
        )
        if partial:
            materialized = (
                previous.state.assimilation_preparation.full_entries.keys()
                if previous.state.assimilation_preparation is not None
                else None
            )
            selected = self._object_state_store.load_selected(
                request.tenant_id,
                request.principal,
                after,
                partial,
                entry_version_ids=tuple(
                    sorted(
                        {
                            entry.entry_version_id
                            for target in prior.targets
                            if target.object_id in partial and target.current is not None
                            for entry in target.current.active_entries
                            if materialized is None or entry.entry_version_id in materialized
                        }
                    )
                ),
                context_object_ids=tuple(item.object_id for item in prior.context_objects),
            )
            fresh = _merge_state_discovery(fresh, selected)
        targets = {target.object_id: target for target in fresh.targets}
        if set(targets) != {t.object_id for t in prior.targets} | created:
            return None
        if any(targets[oid].current is not None for oid in created):
            return None
        for target in prior.targets:
            current_target = targets[target.object_id].model_copy(
                update={
                    "write_scope": target.write_scope,
                }
            )
            if current_target.state_access_scope_digest in {
                None,
                after.access_scope_digest,
            } and target.state_access_scope_digest in {None, after.access_scope_digest}:
                current_target = current_target.model_copy(
                    update={
                        "state_access_scope_digest": target.state_access_scope_digest,
                    }
                )
            if current_target.model_copy(update={"current": target.current}) != target:
                return None
            if target.current is None:
                if current_target.current is not None:
                    return None
                continue
            if (
                target.current.state_contract_version == 1
                and current_target.current != target.current
            ):
                return None
            if current_target.current is None or {
                item.entry_version_id: item
                for item in current_target.current.active_entry_conflicts
            } != {item.entry_version_id: item for item in target.current.active_entry_conflicts}:
                return None
            if (
                current_target.current is None
                or current_target.current.model_copy(
                    update={
                        "active_entries": target.current.active_entries,
                        "summary": target.current.summary,
                        "active_entry_conflicts": target.current.active_entry_conflicts,
                    }
                )
                != target.current
            ):
                return None
            visible = {
                entry.entry_version_id: entry for entry in current_target.current.active_entries
            }
            if any(
                visible.get(entry.entry_version_id) != entry
                for entry in target.current.active_entries
                if previous.state.assimilation_preparation is None
                or entry.entry_version_id in previous.state.assimilation_preparation.full_entries
            ):
                return None
        metadata = {item.object_id: item for item in fresh.context_objects}
        if any(metadata.get(item.object_id) != item for item in prior.context_objects):
            return None
        retained = {target.object_id: target for target in prior.targets}
        retained.update(
            (
                oid,
                targets[oid].model_copy(
                    update={
                        "state_complete": False,
                    }
                )
                if previous.state.assimilation_preparation is not None
                else targets[oid],
            )
            for oid in created
        )
        # Fresh direct loading sorts roots before related/discovery-only targets.
        ordered = tuple(retained[oid] for oid in sorted(roots, key=str)) + tuple(
            target for target in prior.targets if target.object_id not in roots
        )
        # Fresh reads above establish exact old owner/support/metadata equality. Keep
        # their pure history/scoring inputs; names introduced by creation are still
        # independently checked by the scorer's metadata key.
        state.state_history = previous.state.state_history.copy()
        state.state_routing = previous.state.state_routing
        # This is only a pure selection derivative. Its key includes the freshly
        # governed candidate bodies, owner metadata, exact read signals and scopes.
        state.state_read_cache = previous.state.state_read_cache
        state.assimilation_preparation = (
            replace(previous.state.assimilation_preparation, snapshot=after)
            if previous.state.assimilation_preparation is not None
            else None
        )
        if previous.state.state_graph is not None:
            graph = previous.state.state_graph
            state.state_graph = (graph[0] | (roots - old_roots), graph[1] | (roots - old_roots))
        state.object_state_snapshot = prior.model_copy(update={"targets": ordered})
        if state.assimilation_preparation is not None and changed_known_bindings:
            # Additive bindings to already known roots can alter a particular
            # source's owner/relationship needs. Advance the existing raw pool,
            # rather than rebuilding it or assuming global roots prove relevance.
            state.object_state_snapshot = self._read_assimilation_object_state(
                request,
                state.exposure,
                state.investigation_activation,
                previous_snapshot=state.object_state_snapshot,
                preparation_state=state,
                refresh_history=True,
            )
        else:
            state.object_state_snapshot = _select_object_state_history(
                request,
                state.exposure,
                state.investigation_activation,
                state.object_state_snapshot,
                self._object_state_store,
                preparation_state=state,
                refresh_history=True,
            )
        self._restore_goal_lookups(request, state, request.prior_goal_lookups)
        request, turn = self._identity_turn(request, state)
        return PreparedIdentityContext(request, turn, state, self._publication_token())

    def _seed_prior_searches(
        self,
        request: SemanticRunRequest,
        state: _ExecutionState,
        *,
        start: int = 0,
        acquired_searches: tuple[tuple[SearchResultBundle, CanonicalExposure], ...] = (),
    ) -> None:
        from fyralis.retrieval import replay_payload_from_exposure

        for ordinal, seed in enumerate(request.prior_searches[start:]):
            if acquired_searches:
                result, exposure = acquired_searches[ordinal]
                context = result.results
                if (
                    result.request != seed.request
                    or context.tenant_id != request.tenant_id
                    or context.snapshot != request.context.snapshot
                    or {item.handle for item in exposure.evidence}
                    != {item.handle for item in context.visible_evidence}
                    or {item.handle for item in exposure.objects}
                    != {item.handle for item in context.resolved_objects}
                    or {item.handle for item in exposure.propositions}
                    != {item.handle for item in context.propositions}
                    or replay_payload_from_exposure(result, exposure) != seed.replay
                ):
                    raise SemanticRunConflict("acquired_search_receipt_changed")
            else:
                if self._search_replay_resolver is None:
                    raise SemanticRunConflict("prior Search replay resolver unavailable")
                paired = getattr(
                    self._search_replay_resolver,
                    "_hydrate_search_replay_with_exposure",
                    None,
                )
                if callable(paired):
                    result, exposure = paired(
                        request.tenant_id,
                        request.principal,
                        seed.request,
                        seed.replay,
                    )
                else:
                    result = self._search_replay_resolver.hydrate_search_replay(
                        request.tenant_id,
                        request.principal,
                        seed.request,
                        seed.replay,
                    )
                    exposure = self._exposure_resolver.expose(
                        request.tenant_id,
                        request.principal,
                        result.results,
                    )
            prior_call = InlineSearchQuestions(
                questions=seed.request.questions,
                breadth=seed.request.delivery_breadth,
            )
            state.search_digests.update(digest(item) for item in prior_call.question_keys())
            state.searches.append(result)
            state.search_progress_fingerprints.append(_search_progress_fingerprint(result))
            state.exposure = _merge_exposure(state.exposure, exposure)

    def run(self, request: SemanticRunRequest) -> SemanticRunOutcome:
        with self.conversation(request, external_provider=False) as conversation:
            return self.finish_conversation(conversation)

    def finish_conversation(self, conversation: SemanticConversation) -> SemanticRunOutcome:
        """Complete pending repair turns with the configured provider and existing budgets."""
        from fyralis.foundation import allowance_view, model_call

        while conversation.turn is not None:
            step = conversation.turn

            def budgeted_turn(
                step: SemanticConversationTurn = step,
            ) -> SemanticTurnRequest:
                allowance = allowance_view()
                return (
                    step.request
                    if allowance is None
                    else SemanticTurnRequest.model_validate(
                        {
                            name: getattr(step.request, name)
                            for name in SemanticTurnRequest.model_fields
                        }
                        | {"pursuit_allowance": allowance}
                    )
                )

            try:
                if step.execute_search is not None:
                    assert isinstance(self._model, InlineSearchCapableModel)
                    options: dict[str, Any] = {}
                    if supports_model_callback(self._model, step.request, "investigation_lookup"):
                        options["lookup_investigations"] = step.lookup_investigations
                    if supports_model_callback(self._model, step.request, "goal_lookup"):
                        options["lookup_goals"] = step.lookup_goals
                    if supports_model_callback(self._model, step.request, "proposal_validation"):
                        options["validate_proposal"] = step.validate_proposal
                    deliberate = cast(
                        Callable[..., SemanticTurnResponse], self._model.deliberate_with_search
                    )

                    def bound(callback: Callable[..., Any]) -> Callable[..., Any]:
                        context = copy_context()

                        def invoke(*args: Any, **kwargs: Any) -> Any:
                            return context.copy().run(callback, *args, **kwargs)

                        return invoke

                    options = {
                        key: bound(value) if callable(value) else value
                        for key, value in options.items()
                    }
                    option_items = tuple(options.items())

                    def invoke_search(
                        deliberate: Callable[..., SemanticTurnResponse] = deliberate,
                        step: SemanticConversationTurn = step,
                        option_items: tuple[tuple[str, Any], ...] = option_items,
                    ) -> SemanticTurnResponse:
                        return deliberate(
                            budgeted_turn(),
                            bound(cast(Callable[..., Any], step.execute_search)),
                            bound(step.current_turn),
                            **dict(option_items),
                        )

                    response = model_call(invoke_search)
                else:

                    def invoke_model(
                        step: SemanticConversationTurn = step,
                    ) -> SemanticTurnResponse:
                        return self._model.deliberate(budgeted_turn(step))

                    response = model_call(invoke_model)
            except BaseException as error:
                try:
                    conversation.fail(error)
                except BaseException as secondary:
                    if secondary is not error:
                        error.add_note(
                            "Semantic failure finalization also failed: "
                            f"{type(secondary).__name__}: {secondary}"
                        )
                    raise error from None
            else:
                conversation.accept(response)
        assert conversation.outcome is not None
        return conversation.outcome

    @contextmanager
    def conversation(
        self,
        request: SemanticRunRequest,
        *,
        external_provider: bool = True,
        prepared: PreparedIdentityContext | None = None,
    ) -> Iterator[SemanticConversation]:
        """Open the real journal/admission pipeline without starting a provider session.

        The caller must close this scope. Abandoning an inflight turn keeps its durable
        indeterminate receipt, exactly as interruption of the ordinary run does.
        """
        if prepared is not None:
            self._check_prepared(request, prepared)
        if RunCapability.GOAL in request.capabilities and self._goal_store is None:
            raise SemanticModelPreflightError("goal_store_unavailable")
        if RunCapability.MEMORY_EDIT in request.capabilities and self._memory_writer is None:
            raise SemanticModelPreflightError("memory_writer_unavailable")
        if RunCapability.OBJECT_STATE in request.capabilities and self._object_state_store is None:
            raise SemanticModelPreflightError("object_state_store_unavailable")
        inline_version_selected = (
            request.config.prompt_version == INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION
            or request.config.protocol_version == INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION
        )
        if inline_version_selected and not _state_only_request(request):
            raise SemanticModelPreflightError("inline_search_scope_mismatch")
        if _state_only_request(request):
            state_only_versions = (
                request.config.prompt_version,
                request.config.protocol_version,
            )
            if state_only_versions not in {
                (STATE_ONLY_PROMPT_VERSION, STATE_ONLY_PROTOCOL_VERSION),
                (
                    INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
                    INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
                ),
            }:
                raise SemanticModelPreflightError("state_only_contract_version_mismatch")
        journal = self._journal.begin_or_load(request)
        if journal.terminal_outcome is not None:

            def completed() -> Generator[
                SemanticConversationTurn, SemanticTurnResponse, SemanticRunOutcome
            ]:
                yield from ()
                assert journal.terminal_outcome is not None
                return self._replay_outcome(request, journal.terminal_outcome)

            yield SemanticConversation(completed())
            return
        with self._journal.claim(request) as lease:
            conversation = SemanticConversation(
                self._run_claimed(
                    request, lease, external_provider=external_provider, prepared=prepared
                )
            )
            try:
                yield conversation
            except BaseException as error:
                try:
                    conversation.close()
                except BaseException as secondary:
                    if secondary is not error:
                        error.add_note(
                            "Semantic conversation cleanup also failed: "
                            f"{type(secondary).__name__}: {secondary}"
                        )
                raise
            else:
                conversation.close()

    def _replay_outcome(
        self, request: SemanticRunRequest, outcome: SemanticRunOutcome
    ) -> SemanticRunOutcome:
        journal = self._journal.begin_or_load(request)
        if journal.investigation_context is not None:
            self._reauthorize_investigation_context(request, journal.investigation_context)
        for receipt in journal.goal_lookups:
            if self._goal_store is None:
                raise GoalStoreConflict("goal_store_unavailable")
            verify_goal_lookup(self._goal_store, request, receipt)
        if outcome.goal_receipt is not None:
            if self._goal_store is None:
                raise GoalStoreConflict("goal_store_unavailable")
            visible = self._goal_store.load(
                request.tenant_id,
                request.principal,
                request.context.snapshot,
                goal_ids=tuple(v.goal_id for v in outcome.goal_receipt.versions),
                publication_sequence=max(
                    v.publication_sequence for v in outcome.goal_receipt.versions
                ),
            )
            if {v.version_id for v in visible.goals} != {
                v.version_id for v in outcome.goal_receipt.versions
            }:
                raise GoalStoreConflict("goal_replay_access_changed")
        return outcome.model_copy(update={"replayed": True})

    def _run_claimed(
        self,
        request: SemanticRunRequest,
        lease: SemanticRunLease,
        *,
        external_provider: bool = False,
        prepared: PreparedIdentityContext | None = None,
    ) -> Generator[SemanticConversationTurn, SemanticTurnResponse, SemanticRunOutcome]:
        journal = self._journal.begin_or_load(request)
        if journal.terminal_outcome is not None:
            return self._replay_outcome(request, journal.terminal_outcome)
        if journal.status == JournalRunStatus.MODEL_INFLIGHT:
            outcome = self._failed(
                request,
                journal.semantic_calls,
                journal.search_count,
                journal.repair_count,
                SemanticDisposition.FAILED_RETRYABLE,
                "provider_call_indeterminate",
            )
            self._journal.fail_inflight(request, lease, journal.semantic_calls, outcome)
            return outcome

        if (
            prepared is not None
            and not journal.attempts
            and not journal.searches
            and not journal.goal_lookups
            and journal.semantic_calls == 0
            and journal.object_state_context is None
            and journal.goal_context is None
            and journal.investigation_context is None
            and journal.goal_disposition is None
        ):
            self._check_prepared(request, prepared)
            # A fresh journal may consume this exact in-transaction preparation. Working
            # collections are separate so a rejected/rolled-back conversation cannot
            # mutate a shared-session read cache. Recovered journals always rebuild below.
            state = self._copy_prepared_state(prepared)
            prepared_turn: SemanticTurnRequest | None = prepared.turn
            self._journal.record_investigation_context(
                request, lease, state.investigation_activation
            )
            if state.object_state_snapshot is not None:
                self._journal.record_object_state_context(
                    request, lease, _materialized_state_snapshot(state)
                )
            if state.goal_snapshot is not None:
                self._journal.record_goal_context(request, lease, state.goal_snapshot)
        else:
            prepared_turn = None
            if journal.investigation_context is not None:
                self._reauthorize_investigation_context(request, journal.investigation_context)
            try:
                exposure = self._exposure_resolver.expose(
                    request.tenant_id,
                    request.principal,
                    request.context,
                )
            except RetrievalHandleError:
                raise
            except RetrievalError:
                outcome = self._failed(
                    request,
                    journal.semantic_calls,
                    journal.search_count,
                    journal.repair_count,
                    SemanticDisposition.FAILED_RETRYABLE,
                    "initial_exposure_unavailable",
                )
                self._journal.mark_terminal(request, lease, outcome)
                return outcome
            activation = journal.investigation_context
            if activation is None and request.mode != RunMode.QUESTION:
                activation = self._activate_investigations(request, exposure)
                self._journal.record_investigation_context(request, lease, activation)
            activation = activation or InvestigationActivation()
            state = _ExecutionState(
                exposure=exposure,
                context=request.context,
                investigation_activation=activation,
            )
            self._configure_state_hydration(request, state)
            self._seed_prior_searches(request, state)
            object_state_snapshot = journal.object_state_context
            if object_state_snapshot is None and self._object_state_store is not None:
                try:
                    object_state_snapshot = self._read_initial_object_state(
                        request,
                        state.exposure,
                        activation,
                        preparation_state=state,
                    )
                except ObjectLocalStateConflict as error:
                    outcome = self._failed(
                        request,
                        journal.semantic_calls,
                        journal.search_count,
                        journal.repair_count,
                        SemanticDisposition.FAILED_RETRYABLE,
                        f"object_state_context_changed: {error}",
                    )
                    self._journal.mark_terminal(request, lease, outcome)
                    return outcome
                assert object_state_snapshot is not None
                state.object_state_snapshot = object_state_snapshot
                if state.assimilation_preparation is not None:
                    _object_local_state_contexts(request, state)
                    object_state_snapshot = state.object_state_snapshot
                self._journal.record_object_state_context(
                    request,
                    lease,
                    _materialized_state_snapshot(state),
                )
            if request.mode == RunMode.QUESTION and journal.investigation_context is None:
                if self._investigation_store is not None:
                    uncertainty_objects = set(_question_state_seed_ids(request, exposure))
                    if object_state_snapshot is not None:
                        uncertainty_objects.update(
                            item.object_id for item in object_state_snapshot.targets
                        )
                        uncertainty_objects.update(
                            item.object_id for item in object_state_snapshot.context_objects
                        )
                    activation = self._investigation_store.read_for_question(
                        request.tenant_id,
                        request.principal,
                        request.context.trigger.question or "",
                        tuple(sorted(uncertainty_objects, key=str)),
                        evidence_cutoff_sequence=request.context.snapshot.evidence_cutoff_sequence,
                        max_results=request.config.max_activated_investigations_per_run,
                        include_ids=request.config.goal_gap
                        or request.goal_next_context is not None,
                        snapshot=request.context.snapshot,
                    )
                self._journal.record_investigation_context(request, lease, activation)
            if object_state_snapshot is not None and self._object_state_store is None:
                outcome = self._failed(
                    request,
                    journal.semantic_calls,
                    journal.search_count,
                    journal.repair_count,
                    SemanticDisposition.FAILED_RETRYABLE,
                    "object_state_store_unavailable",
                )
                self._journal.mark_terminal(request, lease, outcome)
                return outcome
            state_context = request.context
            if (
                request.mode == RunMode.QUESTION
                and object_state_snapshot is not None
                and self._evidence_hydrator is not None
                and (request.config.product_question or object_state_snapshot.discovered_entries)
            ):
                try:
                    state_context = self._hydrate_discovered_state(
                        request,
                        state_context,
                        object_state_snapshot,
                    )
                    exposure = self._exposure_resolver.expose(
                        request.tenant_id,
                        request.principal,
                        state_context,
                    )
                except (ObjectLocalStateConflict, RetrievalError) as error:
                    outcome = self._failed(
                        request,
                        journal.semantic_calls,
                        journal.search_count,
                        journal.repair_count,
                        SemanticDisposition.FAILED_RETRYABLE,
                        _validation_error_code("object_state_basis_unavailable", error),
                    )
                    self._journal.mark_terminal(request, lease, outcome)
                    return outcome
            state.context = state_context
            state.exposure = _merge_exposure(state.exposure, exposure)
            state.investigation_activation = activation
            goal_snapshot = journal.goal_context
            if RunCapability.GOAL in request.capabilities and goal_snapshot is None:
                assert self._goal_store is not None
                goal_snapshot = self._goal_store.load(
                    request.tenant_id,
                    request.principal,
                    request.context.snapshot,
                    object_ids=_goal_scope_object_ids(request, state.exposure),
                    status="active",
                    publication_sequence=(
                        request.prior_goal_lookups[0].snapshot.publication_sequence
                        if request.prior_goal_lookups
                        else None
                    ),
                )
                self._journal.record_goal_context(request, lease, goal_snapshot)
            if goal_snapshot is not None and journal.goal_context is not None:
                assert self._goal_store is not None
                current_goals = self._goal_store.load(
                    request.tenant_id,
                    request.principal,
                    request.context.snapshot,
                    goal_ids=tuple(goal.goal_id for goal in goal_snapshot.goals),
                    publication_sequence=goal_snapshot.publication_sequence,
                )
                if current_goals.goals != goal_snapshot.goals:
                    raise GoalStoreConflict("goal_context_access_changed")
            state.goal_snapshot = goal_snapshot
            state.goal_disposition = journal.goal_disposition
            state.object_state_snapshot = object_state_snapshot
            self._expand_goal_scope(request, state)
            self._restore_goal_lookups(request, state, request.prior_goal_lookups)
        for receipt in request.prior_goal_lookups:
            self._journal.record_goal_lookup(request, lease, receipt)
        searches_by_ordinal = {item.search_ordinal: item for item in journal.searches}

        for attempt in journal.attempts:
            if turn_request_digest(self._turn_request(request, state)) != attempt.request_digest:
                outcome = self._failed(
                    request,
                    journal.semantic_calls,
                    len(state.searches),
                    state.repairs,
                    SemanticDisposition.FAILED_TERMINAL,
                    "journal_turn_reconstruction_changed",
                    protocol_corrections=state.protocol_corrections,
                    semantic_repairs=state.semantic_repairs,
                )
                self._journal.mark_terminal(request, lease, outcome)
                return outcome
            # Tool reads belong to the attempt even when its terminal protocol failed.
            replay_reads = (
                journal.searches
                if _inline_search_protocol(request)
                else tuple(r for r in journal.searches if r.replay_payload is not None)
            )
            if replay_reads:
                try:
                    self._restore_inline_searches(
                        request,
                        state,
                        attempt.attempt_number,
                        replay_reads,
                    )
                except (RetrievalError, ValueError, SemanticRunConflict):
                    outcome = self._failed(
                        request,
                        journal.semantic_calls,
                        len(state.searches),
                        state.repairs,
                        SemanticDisposition.FAILED_TERMINAL,
                        "journal_inline_search_replay_invalid",
                    )
                    self._journal.mark_terminal(request, lease, outcome)
                    return outcome
            self._restore_goal_lookups(
                request,
                state,
                tuple(
                    r for r in journal.goal_lookups if r.attempt_number == attempt.attempt_number
                ),
            )
            if attempt.status == JournalAttemptStatus.FAILED:
                if attempt.error_code is None or not attempt.error_code.startswith(
                    "protocol_schema_invalid["
                ):
                    outcome = self._failed(
                        request,
                        journal.semantic_calls,
                        len(state.searches),
                        state.repairs,
                        SemanticDisposition.FAILED_RETRYABLE,
                        "journal_attempt_incomplete",
                        protocol_corrections=state.protocol_corrections,
                        semantic_repairs=state.semantic_repairs,
                    )
                    self._journal.mark_terminal(request, lease, outcome)
                    return outcome
                state.protocol_corrections += 1
                state.protocol_issues = _decode_protocol_issues(attempt.error_code)
                continue
            if attempt.status != JournalAttemptStatus.COMPLETED or attempt.response is None:
                outcome = self._failed(
                    request,
                    journal.semantic_calls,
                    len(state.searches),
                    state.repairs,
                    SemanticDisposition.FAILED_RETRYABLE,
                    "journal_attempt_incomplete",
                    protocol_corrections=state.protocol_corrections,
                    semantic_repairs=state.semantic_repairs,
                )
                self._journal.mark_terminal(request, lease, outcome)
                return outcome
            if attempt.error_code is not None:
                if (
                    attempt.error_code.startswith("repair_response_invalid:")
                    and state.pending_repair is not None
                ):
                    state.pending_repair = _repair_response_feedback(
                        state.pending_repair, attempt.error_code
                    )
                    state.semantic_repairs += 1
                    continue
                try:
                    state.pending_repair = _pending_from_error(
                        attempt.response.calls,
                        attempt.error_code,
                        _repair_tools(request, state),
                    )
                except ValueError:
                    outcome = self._failed(
                        request,
                        journal.semantic_calls,
                        len(state.searches),
                        state.repairs,
                        SemanticDisposition.FAILED_TERMINAL,
                        "journal_semantic_repair_changed",
                        protocol_corrections=state.protocol_corrections,
                        semantic_repairs=state.semantic_repairs,
                    )
                    self._journal.mark_terminal(request, lease, outcome)
                    return outcome
                state.semantic_repairs += 1
                continue
            state.protocol_issues = ()
            processed = self._apply_response(
                request,
                lease,
                state,
                attempt.attempt_number,
                attempt.response,
                searches_by_ordinal,
            )
            if processed is not None:
                return processed

        max_provider_calls = (
            (0 if _inline_search_protocol(request) else request.config.max_search_rounds)
            + 1
            + request.config.max_protocol_corrections
            + request.config.max_semantic_repairs
            + (
                MAX_STAGED_GOAL_LOOKUPS
                if RunCapability.GOAL in request.capabilities
                and not _inline_search_protocol(request)
                else 0
            )
        )
        while journal.semantic_calls < max_provider_calls:
            if (
                request.config.product_question
                and self._question_cancelled is not None
                and (self._question_cancelled(request.principal, str(request.semantic_run_id)))
            ):
                outcome = self._failed(
                    request,
                    journal.semantic_calls,
                    len(state.searches),
                    state.repairs,
                    SemanticDisposition.FAILED_TERMINAL,
                    "question_cancelled",
                )
                self._journal.mark_terminal(request, lease, outcome)
                return outcome
            turn = prepared_turn or self._turn_request(request, state)
            prepared_turn = None
            if not external_provider and isinstance(self._model, PreflightModel):
                try:
                    self._model.preflight(turn)
                except SemanticModelPreflightError as error:
                    outcome = self._failed(
                        request,
                        journal.semantic_calls,
                        len(state.searches),
                        state.repairs,
                        SemanticDisposition.FAILED_TERMINAL,
                        error.error_code,
                    )
                    try:
                        self._journal.mark_terminal(request, lease, outcome)
                    except BaseException as secondary:
                        error.add_note(
                            "Preflight failure persistence also failed: "
                            f"{type(secondary).__name__}: {secondary}"
                        )
                    raise
            if (
                not external_provider
                and _inline_search_protocol(request)
                and (
                    not isinstance(self._model, InlineSearchCapableModel)
                    or not self._model.supports_inline_search(turn)
                )
            ):
                outcome = self._failed(
                    request,
                    journal.semantic_calls,
                    len(state.searches),
                    state.repairs,
                    SemanticDisposition.FAILED_TERMINAL,
                    "inline_search_provider_unsupported",
                )
                unsupported_error = SemanticModelPreflightError(
                    "inline_search_provider_unsupported"
                )
                try:
                    self._journal.mark_terminal(request, lease, outcome)
                except BaseException as secondary:
                    unsupported_error.add_note(
                        "Preflight failure persistence also failed: "
                        f"{type(secondary).__name__}: {secondary}"
                    )
                raise unsupported_error
            attempt = self._journal.begin_attempt(request, lease, turn)
            journal = journal.model_copy(update={"semantic_calls": attempt.attempt_number})
            try:
                search_lock = Lock()

                def execute_search(
                    value: InlineSearchQuestions,
                    *,
                    known_evidence: RunHandle | None = None,
                ) -> InlineSearchResult:
                    with search_lock:  # noqa: B023
                        started = monotonic()
                        result = self._search(
                            request,
                            lease,
                            state,
                            attempt.attempt_number,  # noqa: B023
                            value.questions,
                            searches_by_ordinal,
                            inline=True,
                            breadth=value.breadth,
                            known_evidence=known_evidence,
                        )
                        assert result is not None
                        elapsed = max(0, round((monotonic() - started) * 1_000))
                        request_hash = digest(value)
                        result_hash = search_result_digest(state.searches[-1])
                        remaining = request.config.max_search_rounds - _exploratory_search_count(
                            request, state.searches
                        )
                        tool_digest = _inline_search_tool_result_digest(
                            result,
                            remaining,
                            request_hash,
                            result_hash,
                        )
                        return InlineSearchResult(
                            search=result,
                            remaining_search_rounds=remaining,
                            request_digest=request_hash,
                            result_digest=result_hash,
                            tool_result_digest=tool_digest,
                            elapsed_milliseconds=elapsed,
                        )

                def reacquire_evidence(evidence_id: EvidenceId) -> InlineSearchResult:
                    # Internal handoff of an actually read canonical original. This
                    # issues its new spelling only; retrieval still checks authority,
                    # the frozen cutoff and budgets and writes its ordinary receipt.
                    if not _bounded_goal_question(request):
                        raise ValueError("Original handoff requires a native Goal question")
                    handle = make_run_handle(
                        request.tenant_id,
                        request.context.snapshot,
                        HandleKind.EVIDENCE,
                        str(evidence_id),
                    )
                    return execute_search(
                        InlineSearchQuestions(questions=(str(handle),)),
                        known_evidence=handle,
                    )

                if _inline_search_protocol(request):
                    provider_turn = turn.model_copy(
                        update={"provider_attempt_number": attempt.attempt_number}
                    )
                    response = yield SemanticConversationTurn(
                        provider_turn,
                        execute_search,
                        lambda: self._provider_current_turn(request, state),
                        lambda payload: self.lookup_investigations(
                            request.model_copy(update={"context": state.context}),
                            payload,
                            turn=self._turn_request(request, state),
                            delivered_ids=state.inquiry_lookup_ids,
                        ),
                        lambda payload: self._lookup_goals(
                            request,
                            lease,
                            state,
                            attempt.attempt_number,  # noqa: B023
                            GoalLookupCall.model_validate_json(json.dumps(payload)),
                        ),
                        lambda proposal: self._validate_proposal(request, state, proposal),
                        reacquire_evidence=reacquire_evidence,
                    )
                    if any(
                        isinstance(call, (SearchCall, GoalLookupCall)) for call in response.calls
                    ):
                        raise SemanticModelProtocolError(("terminal_search_forbidden",))
                else:

                    def read_evidence(value: InlineSearchQuestions) -> InlineSearchResult:
                        if not _goal_exact_read(request, value.questions):
                            raise ValueError("Read one or more known Evidence references")
                        return execute_search(value)

                    response = yield SemanticConversationTurn(
                        turn,
                        None,
                        lambda: self._provider_current_turn(request, state),
                        read_evidence=(
                            read_evidence
                            if external_provider and _bounded_goal_question(request)
                            else None
                        ),
                        reacquire_evidence=reacquire_evidence,
                    )
            except SemanticModelProtocolError as error:
                state.protocol_corrections += 1
                error_code = _protocol_error_code(error.issues)
                self._journal.fail_attempt(
                    request,
                    lease,
                    attempt.attempt_number,
                    error_code,
                )
                if state.protocol_corrections > request.config.max_protocol_corrections:
                    outcome = self._failed(
                        request,
                        attempt.attempt_number,
                        len(state.searches),
                        state.repairs,
                        SemanticDisposition.FAILED_TERMINAL,
                        "protocol_correction_exhausted",
                        protocol_corrections=state.protocol_corrections,
                        semantic_repairs=state.semantic_repairs,
                    )
                    self._journal.mark_terminal(request, lease, outcome)
                    return outcome
                state.protocol_issues = tuple(ProtocolIssue(code=item) for item in error.issues)
                continue
            except Exception as error:
                outcome = self._failed(
                    request,
                    attempt.attempt_number,
                    len(state.searches),
                    state.repairs,
                    SemanticDisposition.FAILED_RETRYABLE,
                    error.error_code
                    if isinstance(error, PursuitDispatchDenied)
                    else "provider_call_failed",
                    protocol_corrections=state.protocol_corrections,
                    semantic_repairs=state.semantic_repairs,
                )
                self._journal.fail_inflight(request, lease, attempt.attempt_number, outcome)
                return outcome
            self._journal.complete_attempt(request, lease, attempt.attempt_number, response)
            state.protocol_issues = ()
            processed = self._apply_response(
                request,
                lease,
                state,
                attempt.attempt_number,
                response,
                searches_by_ordinal,
            )
            if processed is not None:
                return processed

        outcome = self._failed(
            request,
            journal.semantic_calls,
            len(state.searches),
            state.repairs,
            SemanticDisposition.UNRESOLVED_NO_WRITE,
            "provider_call_budget_exhausted",
            protocol_corrections=state.protocol_corrections,
            semantic_repairs=state.semantic_repairs,
        )
        self._journal.mark_terminal(request, lease, outcome)
        return outcome

    def _apply_response(
        self,
        request: SemanticRunRequest,
        lease: SemanticRunLease,
        state: _ExecutionState,
        attempt_number: int,
        response: SemanticTurnResponse,
        searches_by_ordinal: dict[int, JournalSearch],
    ) -> SemanticRunOutcome | None:
        turn = self._turn_request(request, state)
        try:
            return self._process_response(
                request,
                lease,
                state,
                turn,
                attempt_number,
                response,
                searches_by_ordinal,
            )
        except _RetryableResponse as error:
            outcome = self._failed(
                request,
                attempt_number,
                len(state.searches),
                state.repairs,
                SemanticDisposition.FAILED_RETRYABLE,
                error.code,
            )
            self._journal.mark_terminal(request, lease, outcome)
            return outcome
        except _UnresolvedResponse as error:
            outcome = self._failed(
                request,
                attempt_number,
                len(state.searches),
                state.repairs,
                SemanticDisposition.UNRESOLVED_NO_WRITE,
                error.code,
            )
            self._journal.mark_terminal(request, lease, outcome)
            return outcome
        except _SemanticRepairNeeded as error:
            self._journal.mark_attempt_error(
                request,
                lease,
                attempt_number,
                error.pending.error_code,
            )
            state.semantic_repairs += 1
            if state.semantic_repairs > request.config.max_semantic_repairs:
                contained = _contained_noncanonical_calls(error.pending)
                if contained is not None:
                    kept_calls, rejected = contained
                    try:
                        outcome = self._finalize(
                            request,
                            lease,
                            state,
                            turn,
                            attempt_number,
                            kept_calls,
                            rejected_noncanonical_calls=rejected,
                        )
                    except (_SemanticRepairNeeded, _StructuralResponse):
                        outcome = None
                    if outcome is not None:
                        self._journal.mark_terminal(request, lease, outcome)
                        return outcome
                outcome = self._failed(
                    request,
                    attempt_number,
                    len(state.searches),
                    state.repairs,
                    SemanticDisposition.FAILED_TERMINAL,
                    "semantic_repair_exhausted",
                    protocol_corrections=state.protocol_corrections,
                    semantic_repairs=state.semantic_repairs,
                )
                self._journal.mark_terminal(request, lease, outcome)
                return outcome
            state.pending_repair = error.pending
            return None
        except _StructuralResponse as error:
            if state.pending_repair is not None and error.code == "repair_add_withdrawal_invalid":
                diagnostic = "repair_response_invalid:" + error.code
                self._journal.mark_attempt_error(request, lease, attempt_number, diagnostic)
                state.semantic_repairs += 1
                state.pending_repair = _repair_response_feedback(state.pending_repair, diagnostic)
                if state.semantic_repairs <= request.config.max_semantic_repairs:
                    return None
                error = _StructuralResponse("semantic_repair_exhausted")
            outcome = self._failed(
                request,
                attempt_number,
                len(state.searches),
                state.repairs,
                SemanticDisposition.UNRESOLVED_NO_WRITE,
                error.code,
                protocol_corrections=state.protocol_corrections,
                semantic_repairs=state.semantic_repairs,
            )
            self._journal.mark_terminal(request, lease, outcome)
            return outcome

    def _turn_request(
        self,
        request: SemanticRunRequest,
        state: _ExecutionState,
        *,
        object_local_states: tuple[ObjectLocalStateContext, ...] | None = None,
    ) -> SemanticTurnRequest:
        self._reauthorize_investigation_context(request, state.investigation_activation)
        legacy_work_goal = _legacy_work_goal_turn(request)
        repair_protocol_issues = state.protocol_issues if state.pending_repair is not None else ()
        state_only = _state_only_request(request)
        mutable_handles = () if state_only else _mutable_handles(request)
        corroboration_handles = () if state_only else _corroboration_handles(request, state)
        model_context = state.context
        if state_only:
            model_context = model_context.model_copy(
                update={
                    "current_propositions": (),
                    "historical_predecessors": (),
                    "directly_affected_propositions": (),
                }
            )
        safe_context = sanitize_context(model_context)
        if state.object_state_snapshot is not None:
            known_object_handles = {item.handle for item in safe_context.resolved_objects}
            added_objects = []
            for target in state.object_state_snapshot.targets:
                handle = make_run_handle(
                    request.tenant_id,
                    request.context.snapshot,
                    HandleKind.OBJECT,
                    str(target.object_id),
                )
                if handle in known_object_handles:
                    continue
                if target.object_kind is None or target.canonical_name is None:
                    raise ValueError("Object-state target identity is unavailable")
                added_objects.append(
                    ContextObject(
                        handle=handle,
                        kind=target.object_kind.value,
                        canonical_name=target.canonical_name,
                        aliases=target.aliases,
                    )
                )
                known_object_handles.add(handle)
            for item in state.object_state_snapshot.context_objects:
                handle = make_run_handle(
                    request.tenant_id,
                    request.context.snapshot,
                    HandleKind.OBJECT,
                    str(item.object_id),
                )
                if handle in known_object_handles:
                    continue
                added_objects.append(
                    ContextObject(
                        handle=handle,
                        kind=item.object_kind.value,
                        canonical_name=item.canonical_name,
                        aliases=item.aliases,
                    )
                )
                known_object_handles.add(handle)
            if added_objects:
                safe_context = safe_context.model_copy(
                    update={
                        "resolved_objects": (
                            *safe_context.resolved_objects,
                            *added_objects,
                        )
                    }
                )
        if object_local_states is None:
            object_local_states = _object_local_state_contexts(request, state)
        state_recall_handles = tuple(
            handle
            for item in object_local_states
            for entry in item.entries
            for handle in entry.supporting_evidence_handles
        )
        initially_visible_evidence_handles = _initial_model_evidence_handles(
            request,
            safe_context,
            required_handles=state_recall_handles,
        )
        compact_results = compact_search_results(
            safe_context,
            tuple(state.searches),
            initially_visible_evidence_handles=initially_visible_evidence_handles,
        )
        search_stalled = _pursuit_gap_search_stalled(request, state, compact_results)
        if state.pending_repair is not None:
            phase = SemanticPhase.SEMANTIC_REPAIR
        elif state.protocol_issues:
            phase = SemanticPhase.PROTOCOL_CORRECTION
        elif (
            search_stalled
            or _exploratory_search_count(request, state.searches)
            >= request.config.max_search_rounds
        ):
            phase = SemanticPhase.FINALIZATION
        else:
            phase = SemanticPhase.INVESTIGATION
        model_evidence_handles = _model_evidence_handles(
            request,
            safe_context,
            compact_results,
            required_handles=state_recall_handles,
        )
        activated = _activated_investigations(request, state)
        object_state_target_handles = _object_state_target_handles(request, state)
        required_state_review_entry_handles = (
            ()
            if request.mode == RunMode.QUESTION
            else _required_state_review_entry_handles(
                state.object_state_snapshot,
                object_local_states,
                frozenset(
                    item.evidence_id
                    for item in state.exposure.evidence
                    if item.handle in request.context.trigger.evidence_handles
                    or item.handle == request.context.trigger.previous_evidence_handle
                ),
            )
        )
        from fyralis.foundation import allowance_view

        allowance = allowance_view()
        remaining_search_rounds = (
            0
            if RunCapability.SEARCH not in request.capabilities
            or search_stalled
            or phase == SemanticPhase.FINALIZATION
            or (
                phase == SemanticPhase.SEMANTIC_REPAIR
                and state.pending_repair is not None
                and SemanticToolName.SEARCH_MEMORY
                not in state.pending_repair.scope.allowed_replacement_tools
            )
            else request.config.max_search_rounds
            - _exploratory_search_count(request, state.searches)
        )
        if allowance is not None:
            remaining_search_rounds = min(remaining_search_rounds, allowance.tool_calls_remaining)
        allowed_tools = _allowed_tools(
            request,
            state,
            phase,
            mutable_handles=mutable_handles,
            corroboration_handles=corroboration_handles,
            activated=activated,
            remaining_search_rounds=remaining_search_rounds,
        )
        visible_evidence = (
            *safe_context.visible_evidence,
            *(item for result in compact_results for item in result.results.visible_evidence),
        )
        evidence_by_handle = {item.handle: item for item in visible_evidence}
        governed_signal_types: list[SignalTypeDefinition] = []
        for signal_type in sorted(
            {
                value.signal_type
                for handle in model_evidence_handles
                if (value := evidence_by_handle.get(handle)) is not None
                and value.signal_type is not None
            }
        ):
            try:
                governed_signal_types.extend(signal_type_definitions((signal_type,)))
            except SignalTypeCatalogError:
                continue
        repair_scope = None if state.pending_repair is None else state.pending_repair.scope
        if repair_scope is not None and allowed_tools != repair_scope.allowed_replacement_tools:
            repair_scope = repair_scope.model_copy(
                update={"allowed_replacement_tools": allowed_tools}
            )
        if repair_scope is not None and repair_protocol_issues:
            # A schema failure while answering a semantic repair remains inside the frozen
            # replacement scope. Surface the safe protocol diagnostic as repair feedback instead
            # of widening the next turn back to the ordinary protocol-correction tool set.
            repair_scope = repair_scope.model_copy(
                update={
                    "issues": (
                        *repair_scope.issues,
                        SemanticIssue(
                            code="repair_response_invalid:"
                            + _protocol_error_code(
                                tuple(item.code for item in repair_protocol_issues)
                            )
                        ),
                    )
                }
            )
        if (
            repair_scope is not None
            and repair_scope.issues[0].code == "answer_state_support_incomplete"
        ):
            original = repair_scope.invalid_calls[0]
            assert isinstance(original, AnswerCall)
            repair_scope = repair_scope.model_copy(
                update={
                    "answer_support_repairs": _answer_support_repairs(
                        original.outcome(), _question_state_support_by_entry(request, state)
                    )
                }
            )
        lookup_state_objects = (
            _admission_context(
                request,
                state,
                tuple(e.handle for e in state.exposure.evidence),
            ).objects
            if state.goal_lookups
            else ()
        )
        goals = goal_contexts(
            state.goal_snapshot,
            request,
            {item.handle for item in safe_context.resolved_objects}
            | {
                item.handle
                for result in compact_results
                for item in result.results.resolved_objects
            },
        )
        turn = SemanticTurnRequest(
            state_discovery_omissions=(
                state.object_state_snapshot.discovery_omissions
                if state.object_state_snapshot is not None
                else ()
            ),
            state_entry_priority=(
                state.object_state_snapshot.entry_priority
                if request.config.product_question and state.object_state_snapshot is not None
                else ()
            ),
            state_discovery_leads=tuple(
                QuestionStateDiscoveryLead(
                    entry_version_id=hit.entry.entry_version_id,
                    question=sanitize_object_local_state(
                        hit.entry.dimension or f"State entry {hit.entry.entry_version_id}"
                    ),
                    original_references=tuple(
                        dict.fromkeys(
                            make_run_handle(
                                request.tenant_id,
                                request.context.snapshot,
                                HandleKind.EVIDENCE,
                                str(eid),
                            )
                            for eid in (
                                *hit.entry.full_support_evidence_ids,
                                *hit.entry.corroborating_evidence_ids,
                            )
                        )
                    ),
                )
                for hit in (
                    state.object_state_snapshot.discovery_leads
                    if request.config.product_question and state.object_state_snapshot is not None
                    else ()
                )
            ),
            pursuit_allowance=allowance,
            question_user_message=request.question_user_message,
            question_reply_target=request.question_reply_target,
            question_findings=(
                request.config.product_question
                and request.config.prompt_version.startswith(
                    ("product-ask-v35-", "product-ask-v36-", "product-ask-v37-")
                )
            ),
            question_state_answers=(
                request.config.product_question
                and request.config.prompt_version.startswith(
                    ("product-ask-v36-", "product-ask-v37-")
                )
                and not requires_originals(
                    request.question_user_message or request.context.trigger.question or ""
                )
            ),
            question_state_composition=(
                request.config.product_question
                and request.config.prompt_version.startswith("product-ask-v37-")
                and not requires_originals(
                    request.question_user_message or request.context.trigger.question or ""
                )
            ),
            question_work_available=request.question_work_available,
            question_work_id=request.question_work_id,
            question_assignment_context=request.question_assignment_context,
            question_workflow_controls=request.question_workflow_controls,
            capability_context=request.capability_context,
            question_state_entry_version_ids=(
                tuple(
                    entry.entry_version_id
                    for owner in object_local_states
                    for entry in owner.entries
                    if entry.entry_version_id is not None
                )
                if _bounded_goal_question(request)
                else request.question_state_entry_version_ids
            ),
            # Both current native Goal stages and Product Ask declare their complete
            # view budget. Candidate acquisition limits do not bound merged context.
            max_input_characters=(
                request.config.native_context_characters
                if request.config.native_context_characters is not None
                else 200_000
                if request.config.product_question
                else 100_000
                if _bounded_goal_question(request)
                else None
            ),
            search_max_results=(
                request.config.search_max_results if request.config.product_question else None
            ),
            search_max_characters=(
                request.config.search_max_characters if request.config.product_question else None
            ),
            allow_goal_gap=request.config.goal_gap,
            goal_assessment_context=request.goal_assessment_context,
            goal_next_context=request.goal_next_context,
            goal_outcome_context=request.goal_outcome_context,
            goal_feedback_context=request.goal_feedback_context,
            goal_saved_context=request.goal_saved_context,
            goals=goals,
            goal_lookup_results=tuple(
                goal_lookup_result(
                    r,
                    request,
                    state.exposure,
                    issued_state_objects=lookup_state_objects,
                )
                for r in state.goal_lookups
            ),
            goal_catalog_complete=bool(
                state.goal_snapshot
                and state.goal_snapshot.complete
                and len(goals) == len(state.goal_snapshot.goals)
            ),
            goal_contract_version="goal-v2" if RunCapability.GOAL in request.capabilities else None,
            mode=request.mode,
            phase=phase,
            prompt_version=request.config.prompt_version,
            protocol_version=request.config.protocol_version,
            capabilities=request.capabilities,
            instructions=trusted_instructions(
                request.mode,
                _repair_instruction_code(state),
                request.config,
                allowed_tools,
                historical_state_present=any(
                    item.historical_states for item in object_local_states
                ),
                state_only=state_only,
                evidence_detail_required=_question_requires_evidence_search(request),
                legacy_work_goal=legacy_work_goal,
                repair_has_additions=bool(
                    state.pending_repair
                    and any(
                        isinstance(call, UpdateObjectStateCall) and call.add
                        for call in state.pending_repair.scope.invalid_calls
                    )
                ),
            )
            + (
                "\nAuthenticated question context (identity, not Evidence):\n"
                + request.question_actor_context
                if request.question_actor_context
                else ""
            )
            + (
                "\nMemory Search delivered no new original evidence. Assess from the originals "
                "already issued and preserve the retrieval limit. Identify any fresh operational "
                "observation still needed so Next can arrange it. A missing observation leaves "
                "that fact unverified."
                if search_stalled
                else ""
            ),
            context=safe_context,
            model_evidence_handles=model_evidence_handles,
            signal_type_catalog_version=(
                signal_type_catalog().version if governed_signal_types else None
            ),
            signal_types=tuple(
                SemanticSignalType(
                    signal_type=item.signal_type,
                    description=item.description,
                    epistemic_ceiling=item.epistemic_ceiling.value,
                )
                for item in governed_signal_types
            ),
            prior_searches=tuple(item.request for item in compact_results),
            search_results=compact_results,
            mutable_proposition_handles=mutable_handles,
            corroboration_proposition_handles=corroboration_handles,
            activated_investigations=activated,
            question_uncertainties=state.investigation_activation.question_uncertainties,
            question_state_selection_truncated=(
                request.mode == RunMode.QUESTION
                and state.object_state_snapshot is not None
                and (
                    state.object_state_snapshot.selection_truncated
                    or (
                        _bounded_goal_question(request)
                        and state.state_routing is not None
                        and len(
                            {
                                entry.entry_version_id
                                for owner in object_local_states
                                for entry in owner.entries
                            }
                        )
                        < len(state.state_routing.versions)
                    )
                )
            ),
            allowed_tools=allowed_tools,
            protocol_issues=() if repair_protocol_issues else state.protocol_issues,
            repair_scope=repair_scope,
            object_local_states=object_local_states,
            object_state_target_handles=object_state_target_handles,
            company_state_fallback_handle=(
                make_run_handle(
                    request.tenant_id,
                    request.context.snapshot,
                    HandleKind.OBJECT,
                    str(request.config.company_state_owner_object_id),
                )
                if request.config.company_state_owner_object_id is not None
                and request.mode != RunMode.QUESTION
                and RunCapability.OBJECT_STATE in request.capabilities
                else None
            ),
            required_state_review_entry_handles=required_state_review_entry_handles,
            max_new_investigations_per_run=request.config.max_new_investigations_per_run,
            remaining_new_investigations=(
                None
                if legacy_work_goal
                else max(
                    0,
                    request.config.max_open_investigations_per_tenant
                    - self._investigation_store.open_count(request.tenant_id, request.principal),
                )
                if self._investigation_store is not None
                and (request.mode == RunMode.ASSIMILATE or request.config.goal_gap)
                else 0
            ),
            max_questions_per_search=request.config.max_questions_per_search,
            remaining_search_rounds=remaining_search_rounds,
        )
        return _compact_object_state_repair_turn(turn)

    def _process_response(
        self,
        request: SemanticRunRequest,
        lease: SemanticRunLease,
        state: _ExecutionState,
        turn: SemanticTurnRequest,
        attempt_number: int,
        response: SemanticTurnResponse,
        searches_by_ordinal: dict[int, JournalSearch],
    ) -> SemanticRunOutcome | None:
        if response.goal_rejection is not None:
            state.goal_wire_rejection = response.goal_rejection
        defer_unavailable_opening = state.pending_repair is None and _independent_state_write(
            request, response.calls
        )
        illegal = tuple(
            ordinal
            for ordinal, call in enumerate(response.calls, start=1)
            if SemanticToolName(call.tool) not in set(turn.allowed_tools)
            and not (defer_unavailable_opening and isinstance(call, InvestigateCall))
            and not (
                isinstance(call, GoalLookupCall)
                and RunCapability.GOAL in request.capabilities
                and state.pending_repair is None
                and any(
                    saved.attempt_number == attempt_number and saved.call == call
                    for saved in state.goal_lookups
                )
            )
        )
        if illegal:
            if state.pending_repair is not None and (
                _requires_constrained_investigation_reference_repair(state.pending_repair)
            ):
                return self._finalize_rejected_noncanonical_repair(
                    request,
                    lease,
                    state,
                    turn,
                    attempt_number,
                    state.pending_repair,
                    error_code="repair_tool_outside_scope",
                )
            if any(isinstance(response.calls[ordinal - 1], SearchCall) for ordinal in illegal):
                raise _UnresolvedResponse("search_budget_exhausted")
            raise _repair_needed(
                response.calls,
                illegal,
                "semantic_tool_not_allowed",
                _repair_tools(request, state),
            )
        overbroad_search = tuple(
            ordinal
            for ordinal, call in enumerate(response.calls, start=1)
            if isinstance(call, SearchCall)
            and len(call.questions) > request.config.max_questions_per_search
        )
        if overbroad_search:
            raise _repair_needed(
                response.calls,
                overbroad_search,
                "search_question_budget_exceeded",
                turn.allowed_tools,
            )
        if state.pending_repair is None and any(
            isinstance(call, UpdateObjectStateCall) and call.withdraw_add for call in response.calls
        ):
            raise _StructuralResponse("state_add_withdrawal_outside_repair")
        if state.pending_repair is not None:
            pending = state.pending_repair
            try:
                calls = _recombine_repair(
                    pending,
                    response.calls,
                    trigger_evidence_handles=turn.context.trigger.evidence_handles,
                )
            except _StructuralResponse as error:
                if _requires_constrained_investigation_reference_repair(pending):
                    return self._finalize_rejected_noncanonical_repair(
                        request,
                        lease,
                        state,
                        turn,
                        attempt_number,
                        pending,
                        error_code=error.code,
                    )
                raise
            state.pending_repair = None
            if len(calls) == 1 and isinstance(calls[0], SearchCall):
                self._search(
                    request,
                    lease,
                    state,
                    attempt_number,
                    calls[0].questions,
                    searches_by_ordinal,
                )
                return None
            # The provider saw only the invalid repair scope. Rebuild the complete trusted turn
            # before recombination is admitted so frozen siblings retain their original authority
            # and every write remains atomic.
            finalization_turn = self._turn_request(request, state)
            return self._finalize(
                request,
                lease,
                state,
                finalization_turn,
                attempt_number,
                calls,
            )
        if len(response.calls) == 1 and isinstance(response.calls[0], GoalLookupCall):
            try:
                self._lookup_goals(request, lease, state, attempt_number, response.calls[0])
            except PursuitDispatchDenied:
                raise  # A native capacity stop is not an invalid model lookup.
            except ValueError as error:
                raise _UnresolvedResponse("goal_lookup_invalid") from error
            return None
        if len(response.calls) == 1 and isinstance(response.calls[0], SearchCall):
            self._search(
                request,
                lease,
                state,
                attempt_number,
                response.calls[0].questions,
                searches_by_ordinal,
            )
            return None
        if not response.calls and response.goal_rejection is None:
            raise _StructuralResponse("finalization_missing")
        return self._finalize(request, lease, state, turn, attempt_number, response.calls)

    def _finalize_rejected_noncanonical_repair(
        self,
        request: SemanticRunRequest,
        lease: SemanticRunLease,
        state: _ExecutionState,
        turn: SemanticTurnRequest,
        attempt_number: int,
        pending: _PendingRepair,
        *,
        error_code: str,
    ) -> SemanticRunOutcome:
        contained = _contained_noncanonical_calls(pending)
        if contained is None:
            raise _StructuralResponse(error_code)
        kept_calls, rejected = contained
        self._journal.mark_attempt_error(
            request,
            lease,
            attempt_number,
            f"semantic_repair_rejected|{error_code}",
        )
        state.semantic_repairs += 1
        state.pending_repair = None
        return self._finalize(
            request,
            lease,
            state,
            turn,
            attempt_number,
            kept_calls,
            rejected_noncanonical_calls=rejected,
        )

    def _admit_goal_proposal(
        self,
        request: SemanticRunRequest,
        state: _ExecutionState,
        turn: SemanticTurnRequest,
        goal_calls: tuple[GoalUpdateCall, ...],
    ) -> GoalDisposition:
        assert state.goal_snapshot is not None
        return admit_goal_group(
            goal_calls,
            _admission_context(request, state, turn.model_evidence_handles),
            state.goal_snapshot,
            turn.goals,
            max_actions=request.config.max_actions_per_finalization,
            max_evidence_references=request.config.max_evidence_references_per_finalization,
            max_basis_per_action=request.config.max_basis_evidence_per_action,
        )

    def _finalize(
        self,
        request: SemanticRunRequest,
        lease: SemanticRunLease,
        state: _ExecutionState,
        turn: SemanticTurnRequest,
        attempt_number: int,
        calls: tuple[SemanticCall, ...],
        *,
        rejected_noncanonical_calls: tuple[RejectedNoncanonicalCall, ...] = (),
    ) -> SemanticRunOutcome:
        with self._publication_transaction():
            return self._finalize_transaction(
                request,
                lease,
                state,
                turn,
                attempt_number,
                calls,
                rejected_noncanonical_calls=rejected_noncanonical_calls,
            )

    def _finalize_transaction(
        self,
        request: SemanticRunRequest,
        lease: SemanticRunLease,
        state: _ExecutionState,
        turn: SemanticTurnRequest,
        attempt_number: int,
        calls: tuple[SemanticCall, ...],
        *,
        rejected_noncanonical_calls: tuple[RejectedNoncanonicalCall, ...] = (),
    ) -> SemanticRunOutcome:
        admitted = state.admitted
        state.admitted = None
        if admitted is not None and admitted[0] == calls:
            plan = admitted[1]
            prepared_goals = admitted[2]
        else:
            plan = self._prepare_finalization(request, state, turn, calls)
            prepared_goals = None
        if plan.rejected_openings:
            # A previous repair may already have removed a sibling. Keep every
            # rejection indexed to its position in the original response.
            removed = {item.ordinal for item in rejected_noncanonical_calls}
            kept_ordinals = tuple(
                ordinal
                for ordinal in range(1, len(calls) + len(removed) + 1)
                if ordinal not in removed
            )
            rejected_noncanonical_calls = tuple(
                sorted(
                    (
                        *rejected_noncanonical_calls,
                        *(
                            item.model_copy(update={"ordinal": kept_ordinals[item.ordinal - 1]})
                            for item in plan.rejected_openings
                        ),
                    ),
                    key=lambda item: item.ordinal,
                )
            )
        goal_calls = tuple(call for call in calls if isinstance(call, GoalUpdateCall))
        for receipt in state.goal_lookups:
            assert self._goal_store is not None
            try:
                verify_goal_lookup(self._goal_store, request, receipt)
            except GoalStoreConflict:
                if not goal_calls:
                    raise
                rejection = GoalRejection(
                    error_code="goal_lookup_access_changed",
                    proposal_digest=goal_digest(
                        [call.model_dump(mode="json") for call in goal_calls]
                    ),
                )
                state.goal_wire_rejection = rejection
                if state.goal_disposition is not None and state.goal_disposition.operations:
                    state.goal_disposition = state.goal_disposition.model_copy(
                        update={"operations": (), "rejection": rejection}
                    )
                    self._journal.record_goal_disposition(request, lease, state.goal_disposition)
                break
        if (goal_calls or state.goal_wire_rejection is not None) and state.goal_disposition is None:
            if state.goal_wire_rejection is not None:
                disposition = GoalDisposition(rejection=state.goal_wire_rejection)
            elif prepared_goals is not None:
                disposition = prepared_goals
            else:
                assert state.goal_snapshot is not None
                disposition = self._admit_goal_proposal(request, state, turn, goal_calls)
            disposition = disposition.model_copy(
                update={
                    "scope_object_ids": tuple(
                        sorted({item.object_id for item in state.exposure.objects}, key=str)
                    ),
                    "visibility_evidence_ids": tuple(
                        sorted(
                            {
                                *(item.evidence_id for item in state.exposure.evidence),
                                *(
                                    eid
                                    for goal in (
                                        ()
                                        if state.goal_snapshot is None
                                        else state.goal_snapshot.goals
                                    )
                                    for eid in goal.supporting_evidence_ids
                                ),
                            },
                            key=str,
                        )
                    ),
                    "trigger_evidence_ids": tuple(
                        sorted(
                            (
                                item.evidence_id
                                for item in state.exposure.evidence
                                if item.handle in request.context.trigger.evidence_handles
                            ),
                            key=str,
                        )
                    ),
                }
            )
            self._journal.record_goal_disposition(request, lease, disposition)
            state.goal_disposition = disposition
        receipts = self._apply_finalization(request, state, plan)
        goal_receipt = None
        if state.goal_disposition is not None and state.goal_disposition.operations:
            assert self._goal_store is not None and state.goal_snapshot is not None
            try:
                goal_receipt = self._goal_store.apply(
                    request.tenant_id,
                    request.semantic_run_id,
                    request.principal,
                    state.goal_disposition.operations,
                    expected_publication_sequence=state.goal_snapshot.publication_sequence,
                    catalog_versions=state.goal_snapshot.goals,
                )
            except GoalStoreConflict:
                disposition = GoalDisposition(
                    scope_object_ids=state.goal_disposition.scope_object_ids,
                    trigger_evidence_ids=state.goal_disposition.trigger_evidence_ids,
                    visibility_evidence_ids=state.goal_disposition.visibility_evidence_ids,
                    rejection=GoalRejection(
                        error_code="goal_publication_changed",
                        proposal_digest=goal_digest(
                            [op.model_dump(mode="json") for op in state.goal_disposition.operations]
                        ),
                    ),
                )
                self._journal.record_goal_disposition(request, lease, disposition)
                state.goal_disposition = disposition

        outcome = self._finalization_outcome(
            request,
            state,
            turn,
            attempt_number,
            calls,
            plan,
            receipts,
            rejected_noncanonical_calls,
            goal_receipt=goal_receipt,
        )
        self._journal.mark_terminal(request, lease, outcome)
        return outcome

    def _prepare_finalization(
        self,
        request: SemanticRunRequest,
        state: _ExecutionState,
        turn: SemanticTurnRequest,
        calls: tuple[SemanticCall, ...],
    ) -> _AdmittedFinalization:
        from .inquiry_lookup import (
            InquiryReviewRequired,
            InvestigationLookupItem,
            inquiry_review_coverage,
        )

        repair_tools = _repair_tools(request, state)
        activated = state.investigation_activation.records
        activated_by_token = {item.handle.token: item for item in activated}
        indexed_memory = tuple(
            (ordinal, call)
            for ordinal, call in enumerate(calls, start=1)
            if isinstance(call, (RememberCall, ReplaceCall, SameAsCall, RetireCall))
        )
        indexed_object_states = _validate_state_review(turn, calls, repair_tools)
        aborting = len(calls) == 1 and isinstance(calls[0], AbstainCall)
        indexed_openings = tuple(
            (ordinal, call)
            for ordinal, call in enumerate(calls, start=1)
            if isinstance(call, InvestigateCall)
        )
        indexed_decisions = tuple(
            (ordinal, call.decision())
            for ordinal, call in enumerate(calls, start=1)
            if isinstance(
                call,
                (
                    ContinueInvestigationCall,
                    ResolveInvestigationCall,
                    RejectInvestigationCall,
                ),
            )
        )
        decision_ordinals: dict[str, list[int]] = {}
        for ordinal, decision in indexed_decisions:
            decision_ordinals.setdefault(decision.investigation.token, []).append(ordinal)
        duplicated_decisions = tuple(
            ordinal
            for ordinals in decision_ordinals.values()
            if len(ordinals) > 1
            for ordinal in ordinals
        )
        if duplicated_decisions:
            raise _repair_needed(
                calls,
                duplicated_decisions,
                "investigation_decision_duplicated",
                repair_tools,
            )
        existing_frontier_effects = not aborting and bool(
            indexed_decisions
            or activated
            or state.investigation_activation.expired_investigation_ids
        )
        if existing_frontier_effects and (
            request.mode != RunMode.ASSIMILATE or self._investigation_store is None
        ):
            raise _StructuralResponse("investigation_capability_missing")
        context = _admission_context(request, state, turn.model_evidence_handles)
        proposition_by_handle = {item.handle: item for item in context.propositions}
        repair_issues: list[tuple[int, str]] = []
        state_effects: list[ObjectLocalStateEffect] = []
        state_supports: list[ObjectLocalStateSupportMutation] = []
        if indexed_object_states:
            if self._object_state_store is None or state.object_state_snapshot is None:
                raise _StructuralResponse("object_state_capability_missing")
            object_state_formation_context = _object_state_formation_context(
                request,
                state,
                turn,
                context,
            )
            for ordinal, state_call in indexed_object_states:
                try:
                    if state_call.add or state_call.revise or state_call.close or state_call.keep:
                        effects = self._admission.bind_object_states(
                            (state_call.model_copy(update={"support": ()}),),
                            context,
                            state.object_state_snapshot,
                            object_state_formation_context,
                        )
                        if effects:
                            effect = effects[0]
                            saturated_entries = _saturated_state_extensions(
                                effect,
                                state.object_state_snapshot,
                            )
                            if saturated_entries:
                                repair_issues.append(
                                    (
                                        ordinal,
                                        "object_state_extension_support_limit["
                                        + ",".join(saturated_entries)
                                        + "]",
                                    )
                                )
                                continue
                            state_effects.append(
                                _state_effect_with_ordinal(effect, len(state_effects) + 1)
                            )
                    state_supports.extend(
                        self._admission.bind_object_state_supports(
                            (state_call.model_copy(update={"add": (), "revise": (), "close": ()}),),
                            context,
                            state.object_state_snapshot,
                        )
                    )
                except GroundingAdmissionError as error:
                    if error.code == "object_registry_changed":
                        raise _RetryableResponse(error.code) from error
                    repair_issues.append((ordinal, _admission_error_code(error)))
                    continue
                except SemanticAdmissionError as error:
                    repair_issues.append((ordinal, _admission_error_code(error)))
                    continue
                except ValueError as error:
                    repair_issues.append(
                        (ordinal, _validation_error_code("invalid_object_state_update", error))
                    )
                    continue
        openings = []
        rejected_openings: list[RejectedNoncanonicalCall] = []
        save_independent_state = (
            _independent_state_write(request, calls)
            and bool(state_effects or state_supports)
            and not repair_issues
        )

        def reject_opening(ordinal: int, call: InvestigateCall, code: str) -> None:
            rejected_openings.append(
                RejectedNoncanonicalCall(
                    ordinal=ordinal,
                    tool=SemanticToolName.OPEN_INVESTIGATION,
                    error_code=code,
                    call_digest=digest(call),
                )
            )

        if indexed_openings and (
            self._investigation_store is None
            or request.mode != RunMode.ASSIMILATE
            or SemanticToolName.OPEN_INVESTIGATION not in repair_tools
        ):
            code = (
                "investigation_capability_missing"
                if self._investigation_store is None
                else "semantic_tool_not_allowed"
            )
            if save_independent_state:
                for ordinal, call in indexed_openings:
                    reject_opening(ordinal, call, code)
                indexed_openings = ()
            elif repair_issues:
                repair_issues.extend((ordinal, code) for ordinal, _ in indexed_openings)
                indexed_openings = ()
            else:
                raise _StructuralResponse(code)
        if len(indexed_openings) > request.config.max_new_investigations_per_run:
            raise _repair_needed(
                calls,
                tuple(ordinal for ordinal, _ in indexed_openings),
                "investigation_creation_budget_exhausted",
                repair_tools,
            )
        too_many_seeds = tuple(
            ordinal
            for ordinal, call in indexed_openings
            if len(call.seed_evidence_handles) > request.config.max_seed_evidence_per_investigation
        )
        if too_many_seeds:
            raise _repair_needed(
                calls, too_many_seeds, "investigation_seed_budget_exhausted", repair_tools
            )
        for ordinal, opening_call in indexed_openings:
            try:
                opening = self._admission.bind_investigations((opening_call,), context)[0]
                assert self._investigation_store is not None
                candidates: list[InvestigationLookupItem] = []
                offset = 0
                while True:
                    page = self._investigation_store.search_open(
                        request.tenant_id,
                        request.principal,
                        "" if opening.reuse_investigation_id else opening.question,
                        "" if opening.reuse_investigation_id else opening.resolution_need,
                        opening.focus_object_ids,
                        evidence_cutoff_sequence=request.context.snapshot.evidence_cutoff_sequence,
                        offset=offset,
                        limit=50,
                        snapshot=request.context.snapshot,
                    )
                    candidates.extend(page.items)
                    if page.next_offset is None:
                        break
                    offset = page.next_offset
                opening = opening.model_copy(
                    update={
                        "reviewed_investigation_ids": inquiry_review_coverage(
                            (*request.prior_inquiry_lookup_ids, *state.inquiry_lookup_ids),
                            tuple(candidates),
                        )
                    }
                )
                self._investigation_store.validate_opening(
                    request.tenant_id,
                    request.principal,
                    opening,
                    evidence_cutoff_sequence=request.context.snapshot.evidence_cutoff_sequence,
                    snapshot=request.context.snapshot,
                )
            except InquiryReviewRequired as error:
                code = _validation_error_code("invalid_investigation_request", error)
                if save_independent_state:
                    reject_opening(ordinal, opening_call, code)
                else:
                    repair_issues.append((ordinal, code))
                continue
            except GroundingAdmissionError as error:
                if error.code == "object_registry_changed":
                    raise _RetryableResponse(error.code) from error
                repair_issues.append((ordinal, _admission_error_code(error)))
                continue
            except SemanticAdmissionError as error:
                repair_issues.append((ordinal, _admission_error_code(error)))
                continue
            except ValueError as error:
                repair_issues.append(
                    (ordinal, _validation_error_code("invalid_investigation_request", error))
                )
                continue
            openings.append(opening)
        openings = [
            opening.model_copy(update={"effect_ordinal": ordinal})
            for ordinal, opening in enumerate(openings, start=1)
        ]
        issued_evidence = {item.handle: item.evidence_id for item in state.exposure.evidence}
        decision_effects: list[InvestigationDecisionEffect] = []
        investigation_evidence_ids: set[EvidenceId] = {
            evidence_id for item in openings for evidence_id in item.seed_evidence_ids
        }
        for effect_ordinal, (call_ordinal, decision) in enumerate(
            indexed_decisions,
            start=len(openings) + 1,
        ):
            record = activated_by_token.get(decision.investigation.token)
            if record is None:
                repair_issues.append((call_ordinal, "investigation_handle_not_issued"))
                continue
            if not set(decision.evidence_handles) <= set(issued_evidence):
                repair_issues.append((call_ordinal, "investigation_decision_evidence_not_issued"))
                continue
            evidence_ids = tuple(issued_evidence[item] for item in decision.evidence_handles)
            represented_by_proposition_id = None
            if decision.disposition == InvestigationDisposition.RESOLVED:
                if decision.durability is None:
                    repair_issues.append(
                        (call_ordinal, "investigation_resolution_durability_missing")
                    )
                    continue
                if decision.represented_by is not None:
                    represented = proposition_by_handle.get(decision.represented_by)
                    if represented is None or not represented.is_current:
                        repair_issues.append(
                            (call_ordinal, "investigation_representation_not_current_issued")
                        )
                        continue
                    represented_by_proposition_id = represented.proposition_id
            investigation_evidence_ids.update(record.matching_evidence_ids)
            investigation_evidence_ids.update(evidence_ids)
            decision_effects.append(
                InvestigationDecisionEffect(
                    effect_ordinal=effect_ordinal,
                    investigation_id=record.investigation_id,
                    disposition=decision.disposition,
                    reason=decision.reason,
                    evidence_ids=evidence_ids,
                    matched_evidence_sequence=record.matching_evidence_sequence,
                    working_state=(
                        " ".join(decision.working_state.split())
                        if decision.working_state is not None
                        else None
                    ),
                    next_needed=(
                        " ".join(decision.next_needed.split())
                        if decision.next_needed is not None
                        else None
                    ),
                    durability=decision.durability,
                    represented_by_proposition_id=represented_by_proposition_id,
                )
            )
        explicitly_decided = {item.investigation.token for _, item in indexed_decisions}
        for record in activated:
            if record.handle.token in explicitly_decided:
                continue
            decision_effects.append(
                InvestigationDecisionEffect(
                    effect_ordinal=len(openings) + len(decision_effects) + 1,
                    investigation_id=record.investigation_id,
                    disposition=InvestigationDisposition.KEEP_OPEN,
                    reason="surfaced_without_semantic_update",
                    evidence_ids=(),
                    matched_evidence_sequence=record.matching_evidence_sequence,
                    working_state=record.working_state,
                    next_needed=record.next_needed,
                )
            )
        bound_parts: list[tuple[int, BoundMemoryRequest]] = []
        if indexed_memory:
            if (
                request.mode == RunMode.QUESTION
                or RunCapability.MEMORY_EDIT not in request.capabilities
            ):
                raise _StructuralResponse("memory_edit_capability_missing")
            if len(indexed_memory) > request.config.max_actions_per_finalization:
                raise _repair_needed(
                    calls,
                    tuple(item[0] for item in indexed_memory),
                    "finalization_action_budget_exhausted",
                    repair_tools,
                )
            for ordinal, memory_call in indexed_memory:
                try:
                    bound_parts.append((ordinal, self._admission.bind((memory_call,), context)))
                except GroundingAdmissionError as error:
                    if error.code == "object_registry_changed":
                        raise _RetryableResponse(error.code) from error
                    repair_issues.append((ordinal, _admission_error_code(error)))
                    continue
                except SemanticAdmissionError as error:
                    repair_issues.append((ordinal, _admission_error_code(error)))
                    continue
                except ValueError:
                    repair_issues.append((ordinal, "invalid_memory_call"))
                    continue
        if repair_issues:
            raise _repair_needed_for_issues(calls, repair_issues, repair_tools)
        if openings and sum(opening.reuse_investigation_id is None for opening in openings) > (
            turn.remaining_new_investigations
            if turn.remaining_new_investigations is not None
            else max(
                0,
                request.config.max_open_investigations_per_tenant
                - state.investigation_activation.open_investigation_backlog,
            )
        ):
            raise _repair_needed(
                calls,
                tuple(item[0] for item in indexed_openings),
                "investigation_backlog_exhausted",
                repair_tools,
            )
        bound = None
        if bound_parts:
            try:
                batch = MemoryEditBatch(edits=tuple(part.batch.edits[0] for _, part in bound_parts))
            except ValueError as error:
                raise _repair_needed(
                    calls,
                    _memory_conflict_scope(bound_parts),
                    "invalid_memory_set",
                    repair_tools,
                ) from error
            bound = BoundMemoryRequest(batch=batch, context=bound_parts[0][1].context)
            try:
                _validate_bound_batch_budget(bound.batch, request.config)
            except _StructuralResponse as error:
                raise _repair_needed(
                    calls,
                    tuple(item[0] for item in indexed_memory),
                    error.code,
                    repair_tools,
                ) from error
        resolution_call_ordinals = {
            record.investigation_id: ordinal
            for ordinal, decision in indexed_decisions
            if decision.disposition == InvestigationDisposition.RESOLVED
            and (record := activated_by_token.get(decision.investigation.token)) is not None
        }
        edit_evidence_ids = frozenset() if bound is None else _batch_evidence_ids(bound.batch)
        settlement_issues = [
            (
                resolution_call_ordinals[effect.investigation_id],
                "investigation_reusable_resolution_requires_related_persistent_state",
            )
            for effect in decision_effects
            if effect.disposition == InvestigationDisposition.RESOLVED
            and effect.durability == InvestigationDurability.REUSABLE_STRUCTURE
            and effect.represented_by_proposition_id is None
            and not set(effect.evidence_ids)
            & {
                *edit_evidence_ids,
                *(
                    evidence_id
                    for item in state_effects
                    for evidence_id in item.supporting_evidence_ids
                ),
                *(item.evidence_id for item in state_supports),
            }
        ]
        if settlement_issues:
            raise _repair_needed_for_issues(calls, settlement_issues, repair_tools)
        return _AdmittedFinalization(
            bound=bound,
            state_effects=tuple(state_effects),
            state_supports=tuple(state_supports),
            openings=tuple(openings),
            decisions=tuple(decision_effects),
            has_frontier_effects=existing_frontier_effects or bool(openings),
            investigation_evidence_ids=frozenset(investigation_evidence_ids),
            keep_only=bool(indexed_object_states)
            and all(
                not call.add and not call.revise and not call.close and not call.support
                for _, call in indexed_object_states
            ),
            rejected_openings=tuple(rejected_openings),
        )

    def _apply_finalization(
        self,
        request: SemanticRunRequest,
        state: _ExecutionState,
        plan: _AdmittedFinalization,
    ) -> tuple[
        MemoryCommit | None, InvestigationEffectReceipt | None, ObjectLocalStateReceipt | None
    ]:
        commit = None
        if plan.bound is not None:
            assert self._memory_writer is not None
            try:
                commit = self._memory_writer.apply(plan.bound.batch, plan.bound.context)
            except MemoryBindingDrift as error:
                raise _RetryableResponse("object_binding_changed") from error
            except MemoryObjectDrift as error:
                raise _RetryableResponse("object_registry_changed") from error
        investigation_receipt = None
        if plan.has_frontier_effects:
            assert self._investigation_store is not None
            investigation_receipt = self._investigation_store.apply_effects(
                request.tenant_id,
                request.semantic_run_id,
                tuple(plan.openings),
                tuple(plan.decisions),
                principal=request.principal,
                snapshot=request.context.snapshot,
                max_open=request.config.max_open_investigations_per_tenant,
                inactivity_window=request.config.investigation_inactivity_window,
                expired_investigation_ids=(
                    state.investigation_activation.expired_investigation_ids
                ),
            )
        object_state_receipt = None
        if plan.state_effects or plan.state_supports:
            assert self._object_state_store is not None
            try:
                ordered_supports = tuple(
                    _state_support_with_ordinal(item, index)
                    for index, item in enumerate(plan.state_supports, start=1)
                )
                if ordered_supports:
                    object_state_receipt = self._object_state_store.apply_effects(
                        request.tenant_id,
                        request.semantic_run_id,
                        request.principal,
                        tuple(plan.state_effects),
                        supports=ordered_supports,
                    )
                else:
                    object_state_receipt = self._object_state_store.apply_effects(
                        request.tenant_id,
                        request.semantic_run_id,
                        request.principal,
                        tuple(plan.state_effects),
                    )
            except ObjectLocalStateConflict as error:
                raise _RetryableResponse("object_state_changed") from error
        return commit, investigation_receipt, object_state_receipt

    def _finalization_outcome(
        self,
        request: SemanticRunRequest,
        state: _ExecutionState,
        turn: SemanticTurnRequest,
        attempt_number: int,
        calls: tuple[SemanticCall, ...],
        plan: _AdmittedFinalization,
        receipts: tuple[
            MemoryCommit | None, InvestigationEffectReceipt | None, ObjectLocalStateReceipt | None
        ],
        rejected_noncanonical_calls: tuple[RejectedNoncanonicalCall, ...],
        goal_receipt: GoalReceipt | None = None,
    ) -> SemanticRunOutcome:
        commit, investigation_receipt, object_state_receipt = receipts
        goal_rejection = (
            None if state.goal_disposition is None else state.goal_disposition.rejection
        )
        repair_tools = _repair_tools(request, state)
        outcome_for = partial(
            SemanticRunOutcome,
            tenant_id=request.tenant_id,
            semantic_run_id=request.semantic_run_id,
            mode=request.mode,
            semantic_calls=attempt_number,
            searches=len(state.searches),
            repairs=state.repairs,
            protocol_corrections=state.protocol_corrections,
            semantic_repairs=state.semantic_repairs,
        )
        if commit is not None or object_state_receipt is not None or goal_receipt is not None:
            contributed_evidence_ids = {
                evidence_id
                for effect in plan.state_effects
                for evidence_id in effect.supporting_evidence_ids
            }
            contributed_evidence_ids.update(item.evidence_id for item in plan.state_supports)
            if goal_receipt is not None:
                contributed_evidence_ids.update(
                    eid
                    for version in goal_receipt.versions
                    for eid in version.operation_evidence_ids
                )
            if plan.bound is not None:
                contributed_evidence_ids.update(_batch_evidence_ids(plan.bound.batch))
            outcome = outcome_for(
                disposition=SemanticDisposition.COMPLETED_WITH_WRITES,
                memory_commit=commit,
                goal_receipt=goal_receipt,
                goal_rejection=goal_rejection,
                object_state_receipt=object_state_receipt,
                investigation_receipt=investigation_receipt,
                rejected_noncanonical_calls=rejected_noncanonical_calls,
                trigger_accounting=_trigger_accounting(
                    request,
                    state,
                    contributed_evidence_ids=frozenset(contributed_evidence_ids),
                    investigation_evidence_ids=frozenset(plan.investigation_evidence_ids),
                ),
            )
        elif investigation_receipt is not None:
            outcome = outcome_for(
                disposition=SemanticDisposition.COMPLETED_WITH_INVESTIGATIONS,
                goal_rejection=goal_rejection,
                investigation_receipt=investigation_receipt,
                rejected_noncanonical_calls=rejected_noncanonical_calls,
                trigger_accounting=_trigger_accounting(
                    request,
                    state,
                    investigation_evidence_ids=frozenset(plan.investigation_evidence_ids),
                ),
            )
        elif goal_rejection is not None:
            outcome = outcome_for(
                disposition=SemanticDisposition.UNRESOLVED_NO_WRITE,
                goal_rejection=goal_rejection,
                error_code=goal_rejection.error_code,
                trigger_accounting=_trigger_accounting(request, state, unresolved=True),
            )
        elif len(calls) == 1 and isinstance(calls[0], NoChangeCall):
            if request.mode == RunMode.QUESTION:
                raise _StructuralResponse("no_change_not_allowed")
            outcome = outcome_for(
                disposition=SemanticDisposition.COMPLETED_NO_CHANGE,
                no_change=calls[0].outcome(),
                rejected_noncanonical_calls=rejected_noncanonical_calls,
                trigger_accounting=_trigger_accounting(request, state),
            )
        elif plan.keep_only:
            outcome = outcome_for(
                disposition=SemanticDisposition.COMPLETED_NO_CHANGE,
                no_change=NoChange(
                    reason="All required active State entries were explicitly reviewed."
                ),
                rejected_noncanonical_calls=rejected_noncanonical_calls,
                trigger_accounting=_trigger_accounting(request, state),
            )
        elif len(calls) == 1 and isinstance(calls[0], AbstainCall):
            outcome = outcome_for(
                disposition=SemanticDisposition.ABSTAINED_NO_WRITE,
                abstain=calls[0].outcome(),
                trigger_accounting=_trigger_accounting(
                    request,
                    state,
                    abstained=True,
                ),
            )
        elif len(calls) == 1 and isinstance(calls[0], AnswerCall):
            if request.mode != RunMode.QUESTION or RunCapability.ANSWER not in request.capabilities:
                raise _StructuralResponse("answer_capability_missing")
            answer = validate_goal_gap(calls[0].outcome(), turn)
            if (
                request.config.goal_gap
                and request.config.prompt_version.endswith(
                    (
                        ":goal-gap-v10",
                        ":goal-gap-v11",
                        ":goal-gap-v12",
                        ":goal-gap-v13",
                        ":goal-gap-v14",
                        ":goal-gap-v15",
                        ":goal-gap-v16",
                    )
                )
                and answer.goal_gap_rejection is not None
            ):
                raise _repair_needed(
                    calls, (1,), answer.goal_gap_rejection.error_code, repair_tools
                )
            if (
                request.config.goal_gap
                and request.config.prompt_version.endswith(
                    (
                        ":goal-gap-v9",
                        ":goal-gap-v10",
                        ":goal-gap-v11",
                        ":goal-gap-v12",
                        ":goal-gap-v13",
                        ":goal-gap-v14",
                        ":goal-gap-v15",
                        ":goal-gap-v16",
                    )
                )
                and answer.goal_gap is not None
                and answer.goal_gap.brief is not None
                and not answer.goal_gap.brief.position.rstrip(" \t\r\n\"'\u201d\u2019)]}").endswith(
                    (".", "?", "!", "\u3002", "\uff1f", "\uff01")
                )
            ):
                raise _repair_needed(
                    calls, (1,), "goal_gap_brief_position_incomplete", repair_tools
                )
            try:
                validate_goal_next(answer.goal_next, turn)
                validate_goal_outcome(answer.goal_outcome, turn)
            except ValueError as error:
                raise _repair_needed(calls, (1,), str(error), repair_tools) from error
            support_by_entry = _question_state_support_by_entry(request, state)
            if request.config.prompt_version.endswith(
                (":goal-next-v16", ":goal-next-v20", ":goal-next-v21", ":goal-outcome-v2")
            ):
                from .goal_gap_admission import _project_structured_goal_grounding

                answer = _project_structured_goal_grounding(answer, support_by_entry)
            state_evidence_by_handle = _question_state_evidence_by_handle(request, state)
            issued = {
                *(item.handle for item in state.exposure.evidence),
                *state_evidence_by_handle,
            }
            cited = {handle for segment in answer.segments for handle in segment.citation_handles}
            if (
                answer.goal_next is not None
                and answer.goal_next.recommendation is not None
                and not set(answer.goal_next.recommendation.basis_evidence) <= cited
            ):
                raise _repair_needed(
                    calls, (1,), "goal_next_basis_not_cited_in_answer", repair_tools
                )
            if (
                answer.goal_outcome is not None
                and not set(answer.goal_outcome.evidence_handles) <= cited
            ):
                raise _repair_needed(
                    calls, (1,), "goal_outcome_basis_not_cited_in_answer", repair_tools
                )
            if not cited <= issued:
                raise _repair_needed(
                    calls,
                    (1,),
                    "answer_citation_not_issued",
                    repair_tools,
                )
            if _question_requires_evidence_search(request) and not cited <= set(
                turn.model_evidence_handles
            ):
                raise _repair_needed(
                    calls,
                    (1,),
                    "answer_evidence_detail_not_visible",
                    repair_tools,
                )
            interpretation = answer.message_interpretation
            if request.question_user_message is not None:
                if interpretation is None:
                    raise _repair_needed(
                        calls, (1,), "message_interpretation_required", repair_tools
                    )
                if not request.question_work_available and (
                    interpretation.work_outcome is not None
                    or interpretation.work_control is not None
                    or interpretation.work_values
                    or interpretation.work_id is not None
                ):
                    raise _repair_needed(calls, (1,), "message_work_unavailable", repair_tools)
                if interpretation.workflow_control is not None:
                    control = interpretation.workflow_control
                    if not any(
                        control.authoring_id == binding.authoring_id
                        and control.expected_revision == binding.expected_revision
                        and control.target_digest == binding.target_digest
                        for binding in request.question_workflow_controls
                    ):
                        raise _repair_needed(
                            calls, (1,), "message_workflow_binding_not_issued", repair_tools
                        )
                    if control.passage not in request.question_user_message:
                        raise _repair_needed(
                            calls, (1,), "workflow_passage_not_verbatim", repair_tools
                        )
                if (
                    interpretation.work_passage is not None
                    and interpretation.work_passage not in request.question_user_message
                ):
                    raise _repair_needed(calls, (1,), "work_passage_not_verbatim", repair_tools)
                if any(
                    p not in request.question_user_message for p in interpretation.report_passages
                ):
                    raise _repair_needed(calls, (1,), "message_passage_not_verbatim", repair_tools)
                if (
                    interpretation.goal_reply is not None
                    and interpretation.goal_reply.passage not in request.question_user_message
                ):
                    raise _repair_needed(calls, (1,), "message_passage_not_verbatim", repair_tools)
            elif interpretation is not None:
                raise _repair_needed(
                    calls, (1,), "message_interpretation_not_requested", repair_tools
                )
            if request.config.product_question:
                from fyralis.semantic_loop.question_intent import (
                    exact_quotation,
                    quotation_requested,
                    quoted_passages,
                )

                if quotation_requested(request.context.trigger.question or ""):
                    raw = {
                        item.handle: item.content
                        for context in (turn.context, *(r.results for r in turn.search_results))
                        for item in context.visible_evidence  # type: ignore[attr-defined]
                    }
                    quotations = [
                        (quote, tuple(raw[h] for h in segment.citation_handles if h in raw))
                        for segment in answer.segments
                        for quote in quoted_passages(segment.text)
                    ]
                    if (not quotations and any(s.factual for s in answer.segments)) or any(
                        not exact_quotation(quote, passages) for quote, passages in quotations
                    ):
                        raise _repair_needed(calls, (1,), "answer_quote_not_exact", repair_tools)
            next_item = answer.goal_next.recommendation if answer.goal_next else None
            if isinstance(next_item, GoalNextAction):
                referenced = set(next_item.state_entry_version_ids) | set(
                    next_item.capability_entry_version_ids
                )
                if next_item.existing_work_state_version_id is not None:
                    referenced.add(next_item.existing_work_state_version_id)
                declared = {
                    entry
                    for segment in answer.segments
                    for entry in segment.state_entry_version_ids
                }
                if not referenced <= declared:
                    raise _repair_needed(
                        calls, (1,), "goal_next_state_basis_not_declared", repair_tools
                    )
            directly_visible = set(turn.model_evidence_handles)
            for segment in answer.segments:
                if not set(segment.state_entry_version_ids) <= support_by_entry.keys():
                    raise _repair_needed(
                        calls, (1,), "answer_state_reference_not_issued", repair_tools
                    )
                declared_support = set().union(
                    *(support_by_entry[entry_id] for entry_id in segment.state_entry_version_ids)
                )
                corroboration = {
                    handle
                    for target in turn.object_local_states
                    for entry in target.entries
                    if entry.entry_version_id in segment.state_entry_version_ids
                    for handle in entry.corroborating_evidence_handles
                }
                if (
                    not set(segment.citation_handles)
                    <= directly_visible | declared_support | corroboration
                ):
                    raise _repair_needed(
                        calls, (1,), "answer_state_basis_not_declared", repair_tools
                    )
            if _answer_support_repairs(answer, support_by_entry):
                raise _repair_needed(
                    calls,
                    (1,),
                    "answer_state_support_incomplete",
                    repair_tools,
                )
            evidence_by_handle = {item.handle: item.evidence_id for item in state.exposure.evidence}
            evidence_by_handle.update(state_evidence_by_handle)
            outcome = outcome_for(
                disposition=SemanticDisposition.ANSWERED,
                answer=answer,
                answer_citations=tuple(
                    AnswerCitation(handle=handle, evidence_id=evidence_by_handle[handle])
                    for handle in sorted(cited, key=str)
                ),
                answer_search_coverage=_answer_search_coverage(state.searches, state.context),
                question_inputs=_question_input_closure(request, state),
            )
        else:
            raise _StructuralResponse("unsupported_finalization")
        return outcome

    def reauthorize_question_inputs(
        self,
        request: SemanticRunRequest,
        inputs: QuestionInputClosure,
        *,
        historical: bool = False,
        committed_inquiry_effects: tuple[InvestigationDecisionEffect, ...] = (),
    ) -> None:
        """Recheck every prior input without executing a model or choosing new results."""
        if request.mode != RunMode.QUESTION or inputs.exposure.snapshot != request.context.snapshot:
            raise SemanticRunConflict("question input receipt snapshot mismatch")
        resolver = self._exposure_resolver.expose
        if historical:
            historical_resolver = getattr(self._exposure_resolver, "expose_historical", None)
            if historical_resolver is None:
                raise SemanticRunConflict("historical input authorization unavailable")
            resolver = historical_resolver
        known_resolver = (
            getattr(self._exposure_resolver, "_expose_many", None)
            if callable(getattr(type(self._exposure_resolver), "_expose_many", None))
            else None
        )
        current_exposures = (
            known_resolver(
                request.tenant_id,
                request.principal,
                inputs.contexts,
                historical=historical,
                _known_exposure=inputs.exposure,
            )
            if callable(known_resolver)
            else tuple(resolver(request.tenant_id, request.principal, c) for c in inputs.contexts)
        )
        expected_evidence = {item.handle: item for item in inputs.exposure.evidence}
        expected_objects = {item.handle: item for item in inputs.exposure.objects}
        expected_propositions = {item.handle: item for item in inputs.exposure.propositions}
        for context, current in zip(inputs.contexts, current_exposures, strict=True):
            if (
                any(
                    not _same_exposed_evidence(expected_evidence.get(item.handle), item)
                    for item in current.evidence
                )
                or any(expected_objects.get(item.handle) != item for item in current.objects)
                or any(
                    expected_propositions.get(item.handle) != item for item in current.propositions
                )
                or len(current.evidence) != len(context.visible_evidence)
                or len(current.objects) != len(context.resolved_objects)
                or len(current.propositions) != len(context.propositions)
            ):
                raise SemanticRunConflict("question input became inaccessible or changed")
        if inputs.inquiries:
            if self._investigation_store is None:
                raise SemanticRunConflict("question inquiry authorization unavailable")
            try:
                committed: dict[str, Any] = (
                    {
                        "committed_run_id": request.semantic_run_id,
                        "committed_effects": committed_inquiry_effects,
                    }
                    if committed_inquiry_effects
                    else {}
                )
                self._investigation_store.reauthorize_question_reads(
                    request.tenant_id,
                    request.principal,
                    inputs.inquiries,
                    evidence_cutoff_sequence=request.context.snapshot.evidence_cutoff_sequence,
                    snapshot=request.context.snapshot,
                    historical=historical,
                    **committed,
                )
            except InvestigationReadDenied as error:
                raise SemanticInputDenied(str(error)) from error
            except InvestigationInputsChanged as error:
                raise SemanticQuestionInputsChanged(str(error)) from error
            except InvestigationStoreConflict as error:
                raise SemanticRunConflict(str(error)) from error

    def _reauthorize_investigation_context(
        self,
        request: SemanticRunRequest,
        activation: InvestigationActivation,
    ) -> None:
        if activation.records or activation.question_uncertainties:
            if self._investigation_store is None:
                raise SemanticRunConflict("inquiry input authorization is unavailable")
            self._investigation_store.reauthorize_activation(
                request.tenant_id,
                request.principal,
                request.context.snapshot,
                activation,
            )

    def _activate_investigations(
        self,
        request: SemanticRunRequest,
        exposure: CanonicalExposure,
    ) -> InvestigationActivation:
        if (
            request.mode != RunMode.ASSIMILATE
            or self._investigation_store is None
            or request.config.max_activated_investigations_per_run == 0
        ):
            return InvestigationActivation()
        evidence_by_handle = {item.handle: item.evidence_id for item in exposure.evidence}
        return self._investigation_store.activate(
            request.tenant_id,
            request.principal,
            request.semantic_run_id,
            tuple(evidence_by_handle[item] for item in request.context.trigger.evidence_handles),
            evidence_cutoff_sequence=request.context.snapshot.evidence_cutoff_sequence,
            max_results=request.config.max_activated_investigations_per_run,
            inactivity_window=request.config.investigation_inactivity_window,
            focus_suppression_after_no_progress=(
                request.config.investigation_focus_suppression_after_no_progress
            ),
            snapshot=request.context.snapshot,
            selections=request.prior_investigation_selections,
        )

    def _hydrate_discovered_state(
        self,
        request: SemanticRunRequest,
        context: ContextBundle,
        discovered: ObjectLocalStateSnapshot,
    ) -> ContextBundle:
        if self._evidence_hydrator is None:
            return context
        if request.config.product_question:
            from fyralis.semantic_loop.question_intent import (
                requires_originals,
                state_retrieval_question,
            )

            if not requires_originals(request.context.trigger.question or ""):
                # Qualified State already supplies normal answers and complete support.
                # Raw transcripts add noise; read them only for an actual missing facet.
                return context
            # The issued State already names the originals. Read them through the
            # native frozen hydrator before asking a model to request those same IDs.
            nominated = set(request.question_state_entry_version_ids)
            entries = tuple(
                {
                    entry.entry_version_id: entry
                    for entry in (
                        *(
                            entry
                            for target in discovered.targets
                            if target.current is not None
                            for entry in target.current.active_entries
                        ),
                        *(hit.entry for hit in discovered.discovered_entries),
                    )
                    if not nominated or entry.entry_version_id in nominated
                }.values()
            )
            nomination_order = {
                entry_id: i for i, entry_id in enumerate(request.question_state_entry_version_ids)
            }
            entries = tuple(
                sorted(
                    entries,
                    key=lambda e: nomination_order.get(e.entry_version_id, len(nomination_order)),
                )
            )
            entry_order = {str(entry.entry_version_id): i for i, entry in enumerate(entries)}
            basis_ids = tuple(
                dict.fromkeys(
                    evidence_id
                    for entry in entries
                    for evidence_id in (
                        *entry.full_support_evidence_ids,
                        *entry.corroborating_evidence_ids,
                    )
                )
            )
            # Rank the bounded candidate set before capping model-visible results.
            # A later State question may carry a different material facet.
            ids = basis_ids[:MAX_REFERENCED_STATE_RECALL_EVIDENCE]
            if ids:
                hydration = self._evidence_hydrator.hydrate_evidence(
                    request.tenant_id,
                    request.principal,
                    request.context.snapshot,
                    ids,
                )
                selected: list[ContextEvidence] = []
                already_visible = {item.handle for item in context.visible_evidence}
                used = sum(len(item.content) for item in context.visible_evidence)
                initial_limit = request.config.bootstrap_max_characters
                order = {
                    make_run_handle(
                        request.tenant_id, request.context.snapshot, HandleKind.EVIDENCE, str(eid)
                    ): i
                    for i, eid in enumerate(ids)
                }
                from fyralis.semantic_loop.object_states import _question_state_tsquery

                # Reuse the State query vocabulary to choose useful originals within
                # the small initial allowance. This rank never authorizes an answer.
                retrieval_question = _raw_question(
                    state_retrieval_question(request.context.trigger.question or "")
                )
                words = {
                    word[:6]
                    for word in _question_state_tsquery(retrieval_question).split(" | ")
                    if word
                }

                from fyralis.semantic_loop.question_intent import explicit_month_days

                requested_dates = explicit_month_days(retrieval_question)
                covered_dates: set[tuple[int, int]] = set()
                # Match each original against its own learned question and answer.
                # Unrelated vocabulary in a broad transcript is not facet coverage.
                entry_terms = {
                    str(entry.entry_version_id): {
                        word[:6]
                        for word in _question_state_tsquery(
                            (entry.dimension or "") + " " + entry.statement
                        ).split(" | ")
                        if word
                    }
                    for entry in entries
                }
                covered_entries: set[str] = set()
                covered_owners: set[ObjectId] = set()
                entry_owners = {
                    str(entry.entry_version_id): target.object_id
                    for target in discovered.targets
                    if target.current is not None
                    for entry in target.current.active_entries
                }
                entry_owners.update(
                    {
                        str(hit.entry.entry_version_id): hit.object_id
                        for hit in discovered.discovered_entries
                    }
                )
                source_counts: dict[tuple[str, str], int] = {}
                entry_basis = {
                    make_run_handle(
                        request.tenant_id, request.context.snapshot, HandleKind.EVIDENCE, str(eid)
                    ): {
                        str(entry.entry_version_id)
                        for entry in entries
                        if eid
                        in (*entry.full_support_evidence_ids, *entry.corroborating_evidence_ids)
                    }
                    for eid in ids
                }

                def source_date(item: ContextEvidence) -> set[tuple[int, int]]:
                    when = item.source_created_at
                    return set() if when is None else {(when.month, when.day)}

                # Balance canonical documents before another section of the same
                # meeting crowds out a different source/period. This is ranking only.
                def original(item: ContextEvidence) -> tuple[str, str]:
                    return (
                        item.source_handle.token,
                        item.document_key or item.source_item_key or item.handle.token,
                    )

                comparison = comparison_question(request.context.trigger.question or "")
                # Keep native basis order as a stable tie-break. Full support is a
                # conjunctive set; its first ID does not identify a primary source.
                source_rank = {
                    make_run_handle(
                        request.tenant_id, request.context.snapshot, HandleKind.EVIDENCE, str(eid)
                    ): min(
                        tuple(
                            (*entry.full_support_evidence_ids, *entry.corroborating_evidence_ids)
                        ).index(eid)
                        for entry in entries
                        if eid
                        in (*entry.full_support_evidence_ids, *entry.corroborating_evidence_ids)
                    )
                    for eid in ids
                }

                def priority(item: ContextEvidence) -> tuple[int | float, ...]:
                    terms = {word[:6] for word in re.findall(r"[a-z0-9]+", item.content.casefold())}
                    new_owners = {
                        entry_owners[entry] for entry in entry_basis[item.handle]
                    } - covered_owners
                    return (
                        -len((source_date(item) & requested_dates) - covered_dates),
                        int(bool(requested_dates) and not (source_date(item) & requested_dates)),
                        min(
                            (entry_order[e] for e in entry_basis[item.handle] - covered_entries),
                            default=len(entry_order),
                        )
                        if comparison
                        else 0,
                        # A distinct learned subject can carry a constraint that
                        # repeats familiar vocabulary. Represent it before another
                        # section of an already represented subject; preserve its
                        # native source nomination rather than reranking by prose.
                        -len(new_owners) if comparison else 0,
                        source_rank[item.handle] if comparison and new_owners else 0,
                        -max(
                            (
                                len(terms & entry_terms[entry]) / max(1, len(entry_terms[entry]))
                                for entry in entry_basis[item.handle] - covered_entries
                            ),
                            default=0,
                        )
                        if comparison
                        else 0,
                        min(
                            (
                                nomination_order[e]
                                for e in entry_basis[item.handle] - covered_entries
                                if e in nomination_order
                            ),
                            default=len(nomination_order),
                        )
                        if comparison
                        else 0,
                        source_rank[item.handle] if comparison else 0,
                        source_counts.get(original(item), 0) if comparison else 0,
                        -int(bool(entry_basis[item.handle] - covered_entries)),
                        -len(words & terms),
                        order[item.handle],
                    )

                remaining = [
                    item for item in hydration.evidence if item.handle not in already_visible
                ]
                while remaining and len(selected) + len(already_visible) < min(
                    request.config.search_max_results, context.budget_report.max_results
                ):
                    item = min(remaining, key=priority)
                    remaining.remove(item)
                    if used + len(item.content) > initial_limit:
                        continue
                    selected.append(item)
                    used += len(item.content)
                    covered_entries.update(entry_basis[item.handle])
                    covered_owners.update(entry_owners[entry] for entry in entry_basis[item.handle])
                    covered_dates.update(source_date(item))
                    source_counts[original(item)] = source_counts.get(original(item), 0) + 1
                sources = {item.source_handle for item in selected}
                objects = {
                    handle for item in selected for handle in item.context_object_handles
                } | {item.author_object_handle for item in selected}
                context = _merge_evidence_hydration(
                    context,
                    hydration.model_copy(
                        update={
                            "evidence": tuple(selected),
                            "sources": tuple(s for s in hydration.sources if s.handle in sources),
                            "objects": tuple(o for o in hydration.objects if o.handle in objects),
                        }
                    ),
                )
                visible = already_visible | {item.handle for item in selected}
                if any(
                    make_run_handle(
                        request.tenant_id, request.context.snapshot, HandleKind.EVIDENCE, str(eid)
                    )
                    not in visible
                    for eid in basis_ids
                ):
                    context = context.model_copy(
                        update={
                            "retrieval_coverage": context.retrieval_coverage.model_copy(
                                update={
                                    "omissions": (
                                        *context.retrieval_coverage.omissions,
                                        "Some State originals did not fit the initial budget.",
                                    ),
                                    "truncated": True,
                                }
                            )
                        }
                    )
            # Product originals, including historical candidates, share the initial
            # allowance above. The general historical-recall path has its own budget
            # and would add a second unaccounted packet to the same Question.
            return context
        omissions = list(discovered.discovery_omissions)
        chosen: set[EvidenceId] = set()
        total_characters = 0
        for hit in discovered.discovered_entries:
            basis = tuple(
                dict.fromkeys(
                    (
                        *(hit.entry.full_support_evidence_ids if not hit.is_current else ()),
                        *hit.neighboring_evidence_ids,
                    )
                )
            )
            if not basis:
                continue
            if len(chosen | set(basis)) > MAX_REFERENCED_STATE_RECALL_EVIDENCE:
                omissions.append("historical_evidence_budget")
                continue
            hydration = self._evidence_hydrator.hydrate_evidence(
                request.tenant_id,
                request.principal,
                request.context.snapshot,
                basis,
            )
            cost = sum(len(item.content) for item in hydration.evidence)
            if total_characters + cost > MAX_REFERENCED_STATE_RECALL_CHARACTERS:
                omissions.append("historical_evidence_budget")
                continue
            context = _merge_evidence_hydration(context, hydration)
            chosen.update(basis)
            total_characters += cost
        if omissions:
            coverage = context.retrieval_coverage.model_copy(
                update={
                    "omissions": tuple(
                        dict.fromkeys(
                            (
                                *context.retrieval_coverage.omissions,
                                *("State discovery: " + item for item in omissions),
                            )
                        )
                    ),
                    "truncated": True,
                }
            )
            context = context.model_copy(update={"retrieval_coverage": coverage})
        return context

    def lookup_goals(
        self, request: SemanticRunRequest, payload: dict[str, Any]
    ) -> tuple[GoalLookupReceipt, dict[str, Any]]:
        """Shared identity calls retain this receipt in their existing durable session."""
        return self._read_goal_lookup(request, self._preview_identity_state(request), payload)

    def prepare_goal_lookup(
        self, prepared: PreparedIdentityContext, payload: dict[str, Any]
    ) -> tuple[PreparedIdentityContext, GoalLookupReceipt, dict[str, Any]]:
        """Append one authorized Goal page without rebuilding unchanged Object State."""
        self._check_prepared(prepared.request, prepared)
        state = self._copy_prepared_state(prepared)
        state.admitted = None
        receipt, result = self._read_goal_lookup(prepared.request, state, payload)
        assert state.goal_snapshot is not None
        state.goal_snapshot = merge_goal_lookup(state.goal_snapshot, receipt)
        state.goal_lookups = (*state.goal_lookups, receipt)
        request = prepared.request.model_copy(
            update={
                "prior_goal_lookups": (*prepared.request.prior_goal_lookups, receipt),
            }
        )
        request, turn = self._identity_turn(
            request, state, object_local_states=prepared.turn.object_local_states
        )
        return replace(prepared, request=request, turn=turn, state=state), receipt, result

    def _read_goal_lookup(
        self, request: SemanticRunRequest, state: _ExecutionState, payload: dict[str, Any]
    ) -> tuple[GoalLookupReceipt, dict[str, Any]]:
        if (
            RunCapability.GOAL not in request.capabilities
            or state.goal_snapshot is None
            or self._goal_store is None
        ):
            raise ValueError("goal_lookup_not_allowed")
        from fyralis.foundation import reserve_tool

        call = GoalLookupCall.model_validate_json(json.dumps(payload))
        reserve_tool(
            "goal-lookup:"
            + str(request.semantic_run_id)
            + ":shared:"
            + digest(call.model_dump(mode="json"))
        )
        issued_objects = _admission_context(
            request,
            state,
            tuple(e.handle for e in state.exposure.evidence),
        ).objects
        receipt = lookup_goal_page(
            self._goal_store,
            request,
            state.exposure,
            state.goal_snapshot,
            state.goal_lookups,
            call,
            0,
            issued_state_objects=issued_objects,
        )
        return receipt, goal_lookup_result(
            receipt,
            request,
            state.exposure,
            issued_state_objects=issued_objects,
        )

    def _lookup_goals(
        self,
        request: SemanticRunRequest,
        lease: SemanticRunLease,
        state: _ExecutionState,
        attempt_number: int,
        call: GoalLookupCall,
    ) -> dict[str, Any]:
        state.admitted = None
        if (
            RunCapability.GOAL not in request.capabilities
            or state.pending_repair is not None
            or state.goal_snapshot is None
            or self._goal_store is None
        ):
            raise ValueError("goal_lookup_not_allowed")
        issued_objects = _admission_context(
            request,
            state,
            tuple(e.handle for e in state.exposure.evidence),
        ).objects
        existing = next(
            (
                r
                for r in state.goal_lookups
                if r.attempt_number == attempt_number and r.call == call
            ),
            None,
        )
        if existing is not None:
            return goal_lookup_result(
                existing,
                request,
                state.exposure,
                issued_state_objects=issued_objects,
            )
        if (
            not _inline_search_protocol(request)
            and len(state.goal_lookups) >= MAX_STAGED_GOAL_LOOKUPS
        ):
            raise ValueError("goal_lookup_budget_exhausted")
        from fyralis.foundation import reserve_tool

        reserve_tool(
            "goal-lookup:"
            + str(request.semantic_run_id)
            + ":attempt:"
            + str(attempt_number)
            + ":"
            + digest(call.model_dump(mode="json"))
        )
        receipt = lookup_goal_page(
            self._goal_store,
            request,
            state.exposure,
            state.goal_snapshot,
            state.goal_lookups,
            call,
            attempt_number,
            issued_state_objects=issued_objects,
        )
        self._journal.record_goal_lookup(request, lease, receipt)
        state.goal_lookups = (*state.goal_lookups, receipt)
        state.goal_snapshot = merge_goal_lookup(state.goal_snapshot, receipt)
        return goal_lookup_result(
            receipt,
            request,
            state.exposure,
            issued_state_objects=issued_objects,
        )

    def _restore_goal_lookups(
        self,
        request: SemanticRunRequest,
        state: _ExecutionState,
        receipts: tuple[GoalLookupReceipt, ...],
    ) -> None:
        for receipt in receipts:
            if receipt in state.goal_lookups:
                continue
            if self._goal_store is None or state.goal_snapshot is None:
                raise GoalStoreConflict("goal_lookup_not_enabled")
            verify_goal_lookup(self._goal_store, request, receipt)
            state.goal_snapshot = merge_goal_lookup(state.goal_snapshot, receipt)
            state.goal_lookups = (*state.goal_lookups, receipt)

    def _expand_goal_scope(self, request: SemanticRunRequest, state: _ExecutionState) -> None:
        # Search receipts reconstruct exactly the same Object scopes at the original watermark.
        if state.goal_snapshot is None or self._goal_store is None:
            return
        object_ids = _goal_scope_object_ids(request, state.exposure)
        if set(object_ids) == set(state.goal_snapshot.object_ids):
            return
        state.goal_snapshot = self._goal_store.load(
            request.tenant_id,
            request.principal,
            request.context.snapshot,
            object_ids=object_ids,
            publication_sequence=state.goal_snapshot.publication_sequence,
            status="active",
        )
        for receipt in state.goal_lookups:
            state.goal_snapshot = merge_goal_lookup(state.goal_snapshot, receipt)

    def _search(
        self,
        request: SemanticRunRequest,
        lease: SemanticRunLease,
        state: _ExecutionState,
        attempt_number: int,
        questions: tuple[str, ...],
        searches_by_ordinal: dict[int, JournalSearch],
        *,
        inline: bool = False,
        breadth: Literal["focused", "expanded"] | None = None,
        known_evidence: RunHandle | None = None,
    ) -> SemanticSearchResult | None:
        state.admitted = None
        started = monotonic()
        if state.pending_repair is not None or RunCapability.SEARCH not in request.capabilities:
            raise _UnresolvedResponse("search_not_allowed")
        exact_read = _goal_exact_read(request, questions)
        if not exact_read and (
            _exploratory_search_count(request, state.searches) >= request.config.max_search_rounds
        ):
            raise _UnresolvedResponse("search_budget_exhausted")
        if len(questions) > request.config.max_questions_per_search:
            raise _UnresolvedResponse("search_question_budget_exhausted")
        source_reference_recovery = bool(
            request.mode == RunMode.QUESTION
            and request.config.product_question
            and request.config.prompt_version.startswith(
                (
                    "product-ask-v33-",
                    "product-ask-v34-",
                    "product-ask-v35-",
                    "product-ask-v36-",
                    "product-ask-v37-",
                )
            )
        )
        if source_reference_recovery:
            # Normalize a source identity to the existing authorized reader. This
            # remains an ordinary charged Search, not a free Goal original read.
            questions = tuple(
                "Read " + question.strip()
                if re.fullmatch(r"\s*[a-z][a-z0-9+.-]*://[^\s<>]+\s*", question, re.I)
                else question
                for question in questions
            )
        search_call = InlineSearchQuestions(questions=questions, breadth=breadth)
        from fyralis.foundation import reserve_tool

        reserve_tool(
            "search:"
            + str(request.semantic_run_id)
            + ":"
            + digest(search_call.model_dump(mode="json"))
        )
        question_digests = tuple(digest(item) for item in search_call.question_keys())
        if any(item in state.search_digests for item in question_digests):
            raise _UnresolvedResponse("duplicate_search_question")
        expands_focused_question = search_call.effective_breadth == "expanded" and any(
            digest(item) in state.search_digests
            for item in InlineSearchQuestions(
                questions=questions,
                breadth="focused",
            ).question_keys()
        )
        state_object_handles = _question_state_object_handles(request, state)
        state_evidence_handles = (
            (
                set(_question_state_evidence_by_handle(request, state))
                if request.config.product_question
                else {
                    handle
                    for target in _object_local_state_contexts(request, state)
                    for entry in target.entries
                    for handle in (
                        *entry.supporting_evidence_handles,
                        *entry.corroborating_evidence_handles,
                    )
                }
            )
            if request.mode == RunMode.QUESTION and not exact_read
            else set()
        )
        anchors = anchors_from_contexts(
            request.context,
            *(item.results for item in state.searches),
        )
        if known_evidence is not None:
            if not exact_read or questions != (str(known_evidence),):
                raise ValueError("Original handoff must be one exact Evidence read")
            state_evidence_handles.add(known_evidence)
        if exact_read and state.object_state_snapshot is not None:
            snapshot = state.object_state_snapshot
            state_evidence_handles.update(
                make_run_handle(
                    request.tenant_id, request.context.snapshot, HandleKind.EVIDENCE, str(eid)
                )
                for entry in (
                    *(
                        e
                        for target in snapshot.targets
                        if target.current is not None
                        for e in target.current.active_entries
                    ),
                    *(hit.entry for hit in snapshot.discovered_entries),
                )
                for eid in (*entry.full_support_evidence_ids, *entry.corroborating_evidence_ids)
            )
        if state_object_handles or state_evidence_handles:
            anchors = anchors.model_copy(
                update={
                    "object_handles": tuple(
                        sorted({*anchors.object_handles, *state_object_handles}, key=str)
                    ),
                    "shown_handles": tuple(
                        sorted(
                            {
                                *anchors.shown_handles,
                                *state_object_handles,
                                *state_evidence_handles,
                            },
                            key=str,
                        )
                    ),
                    "shown_evidence_handles": tuple(
                        sorted({*anchors.shown_evidence_handles, *state_evidence_handles}, key=str)
                    ),
                }
            )
        max_results, max_characters = search_call.budget_limits(
            request.config.search_max_results,
            request.config.search_max_characters,
        )
        budget_diagnostic = f"max_results={max_results},max_characters={max_characters}"
        if len(questions) == 1 and re.fullmatch(r"evidence:[^\s]+", questions[0].strip()):
            budget_diagnostic += ",single_original=true"
        search_request = SearchRequest(
            delivery_breadth=breadth if inline else None,
            questions=questions,
            snapshot=request.context.snapshot,
            anchors=anchors,
            hard_object_handles=(),
            budget=RetrievalBudget(
                max_results=max_results,
                max_characters=max_characters,
            ),
        )
        state_search: Future[tuple[ObjectLocalStateSnapshot, ...]] | None = None
        state_search_executor = None
        try:
            if (
                request.mode == RunMode.QUESTION
                and (request.config.goal_gap or request.goal_next_context is not None)
                and not request.config.product_question
                and not exact_read
                and type(self._object_state_store) is PostgresObjectLocalStateStore
                and not self._object_state_store.semantic_search_enabled
                and self._publication_token() is None
            ):
                # Goal seeds depend only on initially resolved Objects and the actor;
                # new raw exposure cannot change their canonical mappings. Compute
                # this independent read now, but merge/errors stay after the journal.
                read_state = partial(
                    self._object_state_store.search_many,
                    request.tenant_id,
                    request.principal,
                    request.context.snapshot,
                    questions,
                    seed_object_ids=_question_state_seed_ids(request, state.exposure),
                    embedding_discovery=True,
                    max_objects=MAX_QUESTION_STATE_OBJECTS,
                    max_entries=MAX_QUESTION_STATE_ENTRIES,
                    max_characters=MAX_QUESTION_STATE_CHARACTERS,
                )
                state_search_executor = ThreadPoolExecutor(max_workers=1)
                state_search = state_search_executor.submit(copy_context().run, read_state)
            # Result budgets do not include the rest of the next model packet.
            # Fit optional retrieval through the actual provider preflight before
            # charging a model correction. Native retrieval still requires complete
            # explicit sources and freshly authorizes every attempt.
            while True:
                result = self._retriever.search(
                    request.tenant_id,
                    request.principal,
                    search_request,
                )
                exposure = self._exposure_resolver.expose(
                    request.tenant_id,
                    request.principal,
                    result.results,
                )
                if not (
                    request.config.product_question
                    and not inline
                    and isinstance(self._model, PreflightModel)
                ):
                    break
                prospective = replace(
                    state,
                    searches=[*state.searches, result],
                    exposure=_merge_exposure(state.exposure, exposure),
                )
                try:
                    self._model.preflight(self._turn_request(request, prospective))
                    break
                except SemanticModelPreflightError as error:
                    if error.error_code != "question_input_budget_exceeded":
                        raise
                    smaller = max(256, search_request.budget.max_characters // 2)
                    if smaller == search_request.budget.max_characters or all(
                        re.fullmatch(r"evidence:[^\s]+", q.strip()) for q in questions
                    ):
                        raise
                    search_request = search_request.model_copy(
                        update={
                            "budget": search_request.budget.model_copy(
                                update={
                                    "max_characters": smaller,
                                }
                            ),
                        }
                    )
        except RetrievalBudgetExceeded as error:
            if request.mode == RunMode.QUESTION and not inline:
                raise _repair_needed(
                    (SearchCall(questions=questions),),
                    (1,),
                    f"search_result_budget_exceeded[{budget_diagnostic}]",
                    _repair_tools(request, state),
                ) from error
            raise _UnresolvedResponse("retrieval_budget_exhausted") from error
        except RetrievalHandleError as error:
            if request.mode == RunMode.QUESTION and not inline:
                # Reject the read before recording Search, then let the existing
                # bounded correction explicitly replace the mistaken reference.
                raise _repair_needed(
                    (SearchCall(questions=questions),),
                    (1,),
                    "search_reference_not_issued",
                    _repair_tools(request, state),
                ) from error
            raise
        except RetrievalError as error:
            raise _RetryableResponse("retrieval_unavailable") from error
        except SemanticModelPreflightError as error:
            if error.error_code != "question_input_budget_exceeded":
                raise
            raise _repair_needed(
                (SearchCall(questions=questions),),
                (1,),
                f"search_result_budget_exceeded[{budget_diagnostic}]",
                _repair_tools(request, state),
            ) from error
        finally:
            if state_search_executor is not None:
                # Also drain/discard the read on raw failure; no worker or State
                # exception may escape past the original raw error boundary.
                state_search_executor.shutdown(wait=True)
        ordinal = len(state.searches) + 1
        existing = searches_by_ordinal.get(ordinal)
        if existing is not None and (
            existing.request != search_request
            or existing.result_digest != search_result_digest(result)
        ):
            raise SemanticRunConflict("replayed Search receipt changed")
        progress_fingerprint = _search_progress_fingerprint(result)
        no_progress = bool(
            state.search_progress_fingerprints
            and progress_fingerprint == state.search_progress_fingerprints[-1]
        )
        projected = None
        elapsed_milliseconds = max(0, round((monotonic() - started) * 1_000))
        replay_payload = None
        tool_result_digest = None
        if inline:
            if self._search_replay_resolver is None:
                raise _RetryableResponse("search_replay_resolver_unavailable")
            projected = compact_search_results(
                state.context,
                (*state.searches, result),
                initially_visible_evidence_handles=_initial_model_evidence_handles(
                    request,
                    sanitize_context(state.context),
                ),
            )[-1]
            replay_payload = self._search_replay_resolver.make_search_replay_payload(
                request.tenant_id,
                request.principal,
                result,
            )
            tool_result_digest = _inline_search_tool_result_digest(
                projected,
                request.config.max_search_rounds
                - (_exploratory_search_count(request, state.searches) + (not exact_read)),
                digest(search_call),
                search_result_digest(result),
            )
        if inline:
            self._journal.record_search(
                request,
                lease,
                attempt_number,
                ordinal,
                search_request,
                result,
                replay_payload=replay_payload,
                tool_result_digest=tool_result_digest,
                elapsed_milliseconds=elapsed_milliseconds,
            )
        else:
            self._journal.record_search(
                request,
                lease,
                attempt_number,
                ordinal,
                search_request,
                result,
            )
        state.search_digests.update(question_digests)
        state.search_progress_fingerprints.append(progress_fingerprint)
        state.searches.append(result)
        state.exposure = _merge_exposure(state.exposure, exposure)
        self._expand_goal_scope(request, state)
        previous_discoveries = (
            set()
            if state.object_state_snapshot is None
            else {
                *(
                    hit.entry.entry_version_id
                    for hit in state.object_state_snapshot.discovered_entries
                ),
                *(
                    entry.entry_version_id
                    for target in state.object_state_snapshot.targets
                    if target.current is not None
                    for entry in target.current.active_entries
                ),
            }
        )
        try:
            from fyralis.semantic_loop.question_intent import requires_originals

            semantic_questions = tuple(
                question
                for question in questions
                if not source_reference_recovery
                or not re.fullmatch(
                    r"\s*(?:evidence:[^\s]+|(?:read|open|fetch|show)\s+<?"
                    r"(?:[a-z][a-z0-9+.-]*://[^\s<>]+|[A-Z][A-Z0-9]+-\d+)>?)\s*",
                    question,
                    re.I,
                )
            )
            if (
                semantic_questions
                and not exact_read
                and self._object_state_store is not None
                and (
                    request.mode == RunMode.QUESTION
                    or self._object_state_store.semantic_search_enabled
                )
                and (
                    not request.config.product_question
                    or not requires_originals(request.context.trigger.question or "")
                )
            ):
                limits: dict[str, Any] = (
                    {"max_objects": 20, "max_entries": 64, "max_characters": 40_000}
                    if request.config.product_question
                    else {
                        "max_objects": MAX_QUESTION_STATE_OBJECTS,
                        "max_entries": MAX_QUESTION_STATE_ENTRIES,
                        "max_characters": MAX_QUESTION_STATE_CHARACTERS,
                    }
                    if request.mode == RunMode.QUESTION
                    else {}
                )
                discoveries = (
                    state_search.result()
                    if state_search is not None
                    else (
                        self._object_state_store.search_many(
                            request.tenant_id,
                            request.principal,
                            request.context.snapshot,
                            semantic_questions,
                            seed_object_ids=_question_state_seed_ids(request, state.exposure),
                            embedding_discovery=not request.config.product_question,
                            **(
                                {"include_discovery_leads": True}
                                if request.config.product_question
                                else {}
                            ),
                            **limits,
                        )
                    )
                )
                for discovered in discoveries:
                    state.object_state_snapshot = _merge_state_discovery(
                        state.object_state_snapshot,
                        discovered,
                    )
                    state.context = self._hydrate_discovered_state(
                        request, state.context, discovered
                    )
                state.exposure = _merge_exposure(
                    state.exposure,
                    self._exposure_resolver.expose(
                        request.tenant_id,
                        request.principal,
                        state.context,
                    ),
                )
        except (ObjectLocalStateConflict, RetrievalError) as error:
            raise _RetryableResponse("state_discovery_unavailable") from error
        if state.object_state_snapshot is not None and (
            any(
                hit.entry.entry_version_id not in previous_discoveries
                for hit in state.object_state_snapshot.discovered_entries
            )
            or any(
                entry.entry_version_id not in previous_discoveries
                for target in state.object_state_snapshot.targets
                if target.current is not None
                for entry in target.current.active_entries
            )
        ):
            no_progress = False
        if no_progress and request.mode != RunMode.QUESTION and not expands_focused_question:
            raise _UnresolvedResponse("search_made_no_progress")
        return projected

    def _restore_inline_searches(
        self,
        request: SemanticRunRequest,
        state: _ExecutionState,
        attempt_number: int,
        receipts: tuple[JournalSearch, ...],
    ) -> None:
        pending = tuple(item for item in receipts if item.attempt_number == attempt_number)
        if not pending:
            return
        if self._search_replay_resolver is None:
            raise ValueError("inline Search replay resolver is unavailable")
        for receipt in pending:
            if (
                receipt.replay_payload is None
                or receipt.tool_result_digest is None
                or receipt.elapsed_milliseconds is None
                or receipt.search_ordinal != len(state.searches) + 1
            ):
                raise ValueError("inline Search replay receipt is incomplete")
            result = self._search_replay_resolver.hydrate_search_replay(
                request.tenant_id,
                request.principal,
                receipt.request,
                receipt.replay_payload,
            )
            if search_result_digest(result) != receipt.result_digest:
                raise SemanticRunConflict("replayed Search result changed")
            projected = compact_search_results(
                state.context,
                (*state.searches, result),
                initially_visible_evidence_handles=_initial_model_evidence_handles(
                    request,
                    sanitize_context(state.context),
                ),
            )[-1]
            remaining = request.config.max_search_rounds - (
                _exploratory_search_count(request, state.searches)
                + (not _goal_exact_read(request, receipt.request.questions))
            )
            request_digest = digest(
                InlineSearchQuestions(
                    questions=receipt.request.questions,
                    breadth=receipt.request.delivery_breadth,
                )
            )
            expected_digests = {
                _inline_search_tool_result_digest(
                    projected, value, request_digest, receipt.result_digest
                )
                for value in (remaining, request.config.max_search_rounds - receipt.search_ordinal)
            }
            if receipt.tool_result_digest not in expected_digests:
                raise SemanticRunConflict("replayed inline Search tool result changed")
            exposure = self._exposure_resolver.expose(
                request.tenant_id,
                request.principal,
                result.results,
            )
            replayed_call = InlineSearchQuestions(
                questions=receipt.request.questions,
                breadth=receipt.request.delivery_breadth,
            )
            state.search_digests.update(digest(item) for item in replayed_call.question_keys())
            state.search_progress_fingerprints.append(_search_progress_fingerprint(result))
            state.searches.append(result)
            state.exposure = _merge_exposure(state.exposure, exposure)
            self._expand_goal_scope(request, state)

    @staticmethod
    def _failed(
        request: SemanticRunRequest,
        semantic_calls: int,
        searches: int,
        repairs: int,
        disposition: SemanticDisposition,
        code: str,
        *,
        protocol_corrections: int = 0,
        semantic_repairs: int = 0,
    ) -> SemanticRunOutcome:
        return SemanticRunOutcome(
            tenant_id=request.tenant_id,
            semantic_run_id=request.semantic_run_id,
            mode=request.mode,
            disposition=disposition,
            semantic_calls=semantic_calls,
            searches=searches,
            repairs=repairs,
            protocol_corrections=protocol_corrections,
            semantic_repairs=semantic_repairs,
            error_code=code,
        )


def _question_input_closure(
    request: SemanticRunRequest,
    state: _ExecutionState,
) -> QuestionInputClosure | None:
    evidence = {
        evidence_id
        for item in state.exposure.evidence
        for evidence_id in (item.evidence_id, *item.identity_support_evidence_ids)
    }
    objects = {item.object_id for item in state.exposure.objects}
    entries: set[str] = set()
    snapshot = state.object_state_snapshot
    if snapshot is not None:
        objects.update(item.object_id for item in snapshot.context_objects)
        for target in snapshot.targets:
            objects.add(target.object_id)
            if target.current is not None:
                record = target.current
                if record.state_contract_version == 1:
                    evidence.update(record.supporting_evidence_ids)
                    if record.formation_context is not None:
                        evidence.update(record.formation_context.model_evidence_ids)
                # V2 supplies an authorized entry projection. Each entry carries
                # its complete establishing support, including synthesized ancestors.
                for entry in record.active_entries:
                    entries.add(entry.entry_version_id)
                    evidence.update(entry.full_support_evidence_ids)
                    evidence.update(entry.corroborating_evidence_ids)
                    objects.update(entry.full_support_grounded_object_ids)
        for discovered in (*snapshot.discovered_entries, *snapshot.discovery_leads):
            entry = discovered.entry
            objects.add(discovered.object_id)
            objects.update(entry.full_support_grounded_object_ids)
            entries.add(entry.entry_version_id)
            evidence.update(entry.full_support_evidence_ids)
            evidence.update(entry.corroborating_evidence_ids)
            evidence.update(discovered.neighboring_evidence_ids)
    inquiries = state.investigation_activation.question_read_receipts
    if len(inquiries) != len(state.investigation_activation.question_uncertainties):
        return None  # Historical ordinary QA may lack a complete receipt; cache release refuses it.
    for inquiry in inquiries:
        evidence.update(inquiry.evidence_ids)
        objects.update(inquiry.object_ids)
    contexts = {
        item.model_dump_json(): item
        for item in (request.context, state.context, *(result.results for result in state.searches))
    }
    return QuestionInputClosure(
        exposure=state.exposure,
        contexts=tuple(contexts.values()),
        inquiries=inquiries,
        evidence_ids=tuple(sorted(evidence, key=str)),
        object_ids=tuple(sorted(objects, key=str)),
        state_entry_ids=tuple(sorted(entries)),
    )


def _context_propositions(
    request: SemanticRunRequest,
    state: _ExecutionState,
) -> dict[RunHandle, ContextProposition]:
    by_handle = {item.handle: item for item in request.context.propositions}
    for result in state.searches:
        for item in result.results.propositions:
            existing = by_handle.get(item.handle)
            if existing is not None and existing != item:
                raise ValueError("one handle exposed conflicting Proposition context")
            by_handle[item.handle] = item
    return by_handle


def _question_state_evidence_by_handle(
    request: SemanticRunRequest,
    state: _ExecutionState,
) -> dict[RunHandle, EvidenceId]:
    if request.mode != RunMode.QUESTION or state.object_state_snapshot is None:
        return {}
    selected = {
        make_run_handle(
            request.tenant_id,
            request.context.snapshot,
            HandleKind.EVIDENCE,
            str(evidence_id),
        ): evidence_id
        for target in state.object_state_snapshot.targets
        if target.current is not None
        for entry in target.current.active_entries
        for evidence_id in (
            *entry.full_support_evidence_ids,
            *entry.corroborating_evidence_ids,
        )
    }
    if request.config.product_question:
        selected.update(
            {
                make_run_handle(
                    request.tenant_id,
                    request.context.snapshot,
                    HandleKind.EVIDENCE,
                    str(evidence_id),
                ): evidence_id
                for hit in state.object_state_snapshot.discovery_leads
                for evidence_id in (
                    *hit.entry.full_support_evidence_ids,
                    *hit.entry.corroborating_evidence_ids,
                )
            }
        )
    return selected


def _question_state_support_by_entry(
    request: SemanticRunRequest,
    state: _ExecutionState,
) -> dict[str, frozenset[RunHandle]]:
    if request.mode != RunMode.QUESTION or state.object_state_snapshot is None:
        return {}
    return {
        entry.entry_version_id: frozenset(
            make_run_handle(
                request.tenant_id,
                request.context.snapshot,
                HandleKind.EVIDENCE,
                str(evidence_id),
            )
            for evidence_id in entry.full_support_evidence_ids
        )
        for target in state.object_state_snapshot.targets
        if target.current is not None
        for entry in target.current.active_entries
    }


def _answer_support_repairs(
    answer: AnswerOutcome,
    support_by_entry: dict[str, frozenset[RunHandle]],
) -> tuple[AnswerSupportRepair, ...]:
    return tuple(
        AnswerSupportRepair(
            segment_ordinal=ordinal,
            state_entry_version_id=entry_id,
            missing_citation_handles=tuple(sorted(missing, key=str)),
        )
        for ordinal, segment in enumerate(answer.segments, start=1)
        for entry_id in segment.state_entry_version_ids
        if (missing := support_by_entry.get(entry_id, frozenset()) - set(segment.citation_handles))
    )


def _question_state_object_handles(
    request: SemanticRunRequest,
    state: _ExecutionState,
) -> tuple[RunHandle, ...]:
    if request.mode != RunMode.QUESTION or state.object_state_snapshot is None:
        return ()
    return tuple(
        make_run_handle(
            request.tenant_id,
            request.context.snapshot,
            HandleKind.OBJECT,
            str(target.object_id),
        )
        for target in state.object_state_snapshot.targets
        if target.current is not None
    )


def _search_state_owner_ids(
    request: SemanticRunRequest, exposure: CanonicalExposure
) -> set[ObjectId]:
    """Access-checked Search owners remain selected and readable after promotion to direct."""
    initial_handles = {obj.handle for obj in request.context.resolved_objects}
    replay_ids = {
        identifier for seed in request.prior_searches for identifier in seed.replay.object_ids
    }
    return {
        item.object_id
        for item in exposure.objects
        if item.handle not in initial_handles or item.object_id in replay_ids
    }


def _goal_scope_object_ids(
    request: SemanticRunRequest, exposure: CanonicalExposure
) -> tuple[ObjectId, ...]:
    """The configured source-review company is issued through State, too."""
    company = request.config.company_state_owner_object_id
    return tuple(
        sorted(
            {item.object_id for item in exposure.objects}
            | (
                set(request.direct_state_object_ids)
                if request.mode == RunMode.ASSIMILATE
                else set()
            )
            | (
                {company}
                if company is not None
                and request.mode != RunMode.QUESTION
                and RunCapability.OBJECT_STATE in request.capabilities
                else set()
            ),
            key=str,
        )
    )


def _object_state_target_ids(
    request: SemanticRunRequest,
    exposure: CanonicalExposure,
) -> tuple[ObjectId, ...]:
    if request.mode == RunMode.QUESTION:
        return ()
    evidence_by_handle = {item.handle: item for item in exposure.evidence}
    handles = (
        *request.context.trigger.evidence_handles,
        *(
            ()
            if request.context.trigger.previous_evidence_handle is None
            else (request.context.trigger.previous_evidence_handle,)
        ),
    )
    return tuple(
        sorted(
            {
                object_id
                for handle in handles
                for object_id in evidence_by_handle[handle].bound_object_ids
            }
            | _search_state_owner_ids(request, exposure)
            | set(request.direct_state_object_ids)
            | (
                {request.config.company_state_owner_object_id}
                if request.config.company_state_owner_object_id is not None
                and RunCapability.OBJECT_STATE in request.capabilities
                else set()
            ),
            key=str,
        )
    )


def _question_state_seed_ids(
    request: SemanticRunRequest,
    exposure: CanonicalExposure,
) -> tuple[ObjectId, ...]:
    if request.mode != RunMode.QUESTION:
        return ()
    object_id_by_handle = {item.handle: item.object_id for item in exposure.objects}
    from fyralis.semantic_loop.question_state_selection import question_state_focus

    names = {
        object_id_by_handle[item.handle]: (item.canonical_name, *item.aliases)
        for item in request.context.resolved_objects
        if item.handle in object_id_by_handle
    }
    explicit, _ = question_state_focus(request.context.trigger.question or "", names)
    return tuple(
        sorted(
            explicit
            | (
                set()
                if request.question_actor_object_id is None
                else {request.question_actor_object_id}
            ),
            key=str,
        )
    )


def _object_state_target_handles(
    request: SemanticRunRequest,
    state: _ExecutionState,
) -> tuple[RunHandle, ...]:
    if state.object_state_snapshot is None:
        return ()
    if request.mode == RunMode.QUESTION:
        return ()
    handle_by_id = {item.object_id: item.handle for item in state.exposure.objects}
    return tuple(
        handle_by_id.get(item.object_id)
        or make_run_handle(
            request.tenant_id,
            request.context.snapshot,
            HandleKind.OBJECT,
            str(item.object_id),
        )
        for item in state.object_state_snapshot.targets
    )


def _required_state_review_entry_handles(
    snapshot: ObjectLocalStateSnapshot | None,
    contexts: tuple[ObjectLocalStateContext, ...],
    changed_evidence_ids: frozenset[EvidenceId],
) -> tuple[ObjectLocalStateEntryHandle, ...]:
    """Use trusted lineage, independently of how much provenance the model sees."""

    if snapshot is None:
        return ()
    linked = {
        entry.handle
        for target in snapshot.targets
        if target.current is not None
        and target.write_scope in {"direct", "affected_existing", "referenced_close_only"}
        for entry in target.current.active_entries
        if entry.formation_mode == "observed"
        and changed_evidence_ids.intersection(
            (*entry.full_support_evidence_ids, *entry.corroborating_evidence_ids)
        )
    }

    return tuple(
        entry.entry
        for context in contexts
        if context.write_scope in {"direct", "affected_existing", "referenced_close_only"}
        for entry in context.entries
        if entry.formation_mode == "observed" and entry.presentation == "detailed"
        if entry.entry in linked
    )


def _merge_state_discovery(
    base: ObjectLocalStateSnapshot | None,
    found: ObjectLocalStateSnapshot,
) -> ObjectLocalStateSnapshot:
    """Keep existing write authority; semantic neighbors carry support-only scope."""
    if base is None:
        return found
    targets = {target.object_id: target for target in base.targets}
    for target in found.targets:
        previous = targets.get(target.object_id)
        if previous is None:
            targets[target.object_id] = target
        elif (
            previous.current is not None
            and target.current is not None
            and previous.current.effect_digest == target.current.effect_digest
        ):
            entries = {entry.entry_version_id: entry for entry in previous.current.active_entries}
            entries.update(
                {entry.entry_version_id: entry for entry in target.current.active_entries}
            )
            ordered = tuple(entries[key] for key in sorted(entries))
            from fyralis.semantic_loop.object_states import render_object_local_state_entries

            targets[target.object_id] = previous.model_copy(
                update={
                    "state_complete": previous.state_complete or target.state_complete,
                    "current": previous.current.model_copy(
                        update={
                            "active_entries": ordered,
                            "active_entry_conflicts": tuple(
                                {
                                    item.entry_version_id: item
                                    for item in (
                                        *previous.current.active_entry_conflicts,
                                        *target.current.active_entry_conflicts,
                                    )
                                }.values()
                            ),
                            "summary": (
                                render_object_local_state_entries(ordered)
                                if previous.current.state_contract_version == 2
                                else previous.current.summary
                            ),
                        }
                    ),
                }
            )
    objects = {obj.object_id: obj for obj in (*base.context_objects, *found.context_objects)}
    hits: dict[str, DiscoveredStateEntry] = {}
    for hit in (*base.discovered_entries, *found.discovered_entries):
        previous_hit = hits.get(hit.entry.entry_version_id)
        hits[hit.entry.entry_version_id] = (
            hit
            if previous_hit is None
            else previous_hit.model_copy(
                update={
                    "semantic_query_digests": tuple(
                        dict.fromkeys(
                            (*previous_hit.semantic_query_digests, *hit.semantic_query_digests)
                        )
                    )
                }
            )
        )
    selected = {
        *(
            entry.entry_version_id
            for target in targets.values()
            if target.current is not None
            for entry in target.current.active_entries
        ),
        *hits,
    }
    leads = {
        hit.entry.entry_version_id: hit
        for hit in (*base.discovery_leads, *found.discovery_leads)
        if hit.entry.entry_version_id not in selected
    }
    # Each question gets its next distinct relevance choice. Shared top entries
    # must not consume the targeted Search's turn or leave its new facet at the
    # end of the original candidate list.
    rankings = [iter(base.entry_priority), iter(found.entry_priority)]
    priority: dict[str, None] = {}
    while rankings:
        remaining = []
        for ranking in rankings:
            version = next((value for value in ranking if value not in priority), None)
            if version is not None:
                priority[version] = None
                remaining.append(ranking)
        rankings = remaining
    return base.model_copy(
        update={
            "targets": tuple(targets.values()),
            "context_objects": tuple(objects[key] for key in sorted(objects, key=str)),
            "discovered_entries": tuple(hits.values()),
            "entry_priority": tuple(priority),
            "discovery_leads": tuple(leads.values()),
            "discovery_omissions": tuple(
                sorted(set((*base.discovery_omissions, *found.discovery_omissions)))
            ),
            "selection_truncated": base.selection_truncated or found.selection_truncated,
        }
    )


def _materialized_state_snapshot(state: _ExecutionState) -> ObjectLocalStateSnapshot:
    """Freeze actual delivered records and complete conflict/membership metadata.

    Recall-only projections remain ephemeral. Recovery must never mistake their
    unhydrated presentation fields for a previously delivered canonical body.
    """
    assert state.object_state_snapshot is not None
    snapshot = state.object_state_snapshot
    if state.assimilation_preparation is None:
        return snapshot
    full = state.assimilation_preparation.full_entries
    from fyralis.semantic_loop.object_states import render_object_local_state_entries

    return snapshot.model_copy(
        update={
            "targets": tuple(
                target.model_copy(
                    update={
                        "state_complete": False
                        if target.current is not None and target.current.state_contract_version == 2
                        else target.state_complete,
                        "current": target.current.model_copy(
                            update={
                                "active_entries": tuple(
                                    full[entry.entry_version_id]
                                    for entry in target.current.active_entries
                                    if entry.entry_version_id in full
                                ),
                                "summary": render_object_local_state_entries(
                                    tuple(
                                        full[entry.entry_version_id]
                                        for entry in target.current.active_entries
                                        if entry.entry_version_id in full
                                    )
                                ),
                            }
                        )
                        if target.current is not None and target.current.state_contract_version == 2
                        else target.current,
                    }
                )
                for target in snapshot.targets
            ),
            "discovered_entries": tuple(
                hit.model_copy(update={"entry": full[hit.entry.entry_version_id]})
                for hit in snapshot.discovered_entries
                if hit.entry.entry_version_id in full
            ),
        }
    )


def _select_object_state_history(
    request: SemanticRunRequest,
    exposure: CanonicalExposure,
    activation: InvestigationActivation,
    snapshot: ObjectLocalStateSnapshot,
    store: ObjectLocalStateStore,
    *,
    preparation_state: _ExecutionState | None = None,
    refresh_history: bool = False,
) -> ObjectLocalStateSnapshot:
    """Select and freeze at most two same-Object history windows before the first model turn."""

    remaining_windows = 2
    remaining_versions = 8
    history_character_budget = 8_000
    remaining_characters = history_character_budget
    windows: list[ObjectLocalStateHistoryWindow] = []
    for target in snapshot.targets:
        current = target.current
        if (
            current is None
            or target.write_scope != "direct"
            or remaining_windows == 0
            or remaining_versions == 0
            or remaining_characters == 0
        ):
            continue
        trigger = _state_history_query(
            request,
            exposure,
            target,
            activation,
        )
        if not trigger:
            continue
        prepared = (
            preparation_state.state_history.get(target.object_id)
            if preparation_state is not None
            else None
        )
        # Delivered bodies can grow without changing the authorized current head.
        # Their order/presentation is not a history-selection dependency.
        current_key = (
            current.model_copy(update={"active_entries": (), "summary": None})
            if current.state_contract_version == 2
            else current
        )
        candidates = None
        if refresh_history:
            # Identity publication can include local canonical writes after the last
            # governing check. Re-read historical membership/support, retaining only
            # equal pure derivatives, even when the current head is unchanged.
            candidates = store.load_history(
                request.tenant_id,
                request.principal,
                request.context.snapshot,
                current,
            )
        if (
            prepared is None
            or prepared.current != current_key
            or (candidates is not None and candidates != prepared.candidates)
        ):
            previous_text = prepared.text if prepared is not None else None
            if candidates is None:
                candidates = store.load_history(
                    request.tenant_id,
                    request.principal,
                    request.context.snapshot,
                    current,
                )
            try:
                current_summary = current.summary
                corpus = (
                    preparation_state.assimilation_preparation
                    if preparation_state is not None
                    else None
                )
                if corpus is not None and current.state_contract_version == 2:
                    authorized = {item.entry_version_id for item in current.active_entry_conflicts}
                    if authorized <= corpus.rows.keys():
                        current_summary = (
                            "\n".join(
                                corpus.rows[version]["statement"].strip()
                                for version in sorted(
                                    authorized,
                                    key=lambda v: corpus.rows[v]["entry_id"],
                                )
                            )
                            or None
                        )
                if (
                    current_summary is not None
                    and current_summary.strip()
                    and candidates
                    and len(candidates) <= StateHistorySelectorConfig().max_candidates
                    and len({item.state_version for item in candidates}) == len(candidates)
                    and all(
                        item.object_id == target.object_id
                        and item.summary is not None
                        and len(item.summary) > history_character_budget
                        for item in candidates
                    )
                ):
                    # Escaping reserved citations only increases text length. No
                    # complete historical version can fit the global budget, even
                    # before a preceding owner consumes any of it. Retain freshly
                    # authorized raw candidates; a changed head/candidate set will
                    # rebuild derivatives. Mixed-size candidates still rank together.
                    for item in candidates:
                        # Retain the projection's metadata validation without
                        # scanning or escaping a body that cannot be delivered.
                        StateHistoryCandidate(
                            object_id=item.object_id,
                            state_version=item.state_version,
                            summary=cast(str, item.summary),
                            effect_digest=item.effect_digest,
                        )
                    prepared = _PreparedObjectStateHistory(
                        current=current_key,
                        candidates=candidates,
                        current_text=None,
                        candidate_text=(),
                    )
                else:
                    prepared = _PreparedObjectStateHistory(
                        current=current_key,
                        candidates=candidates,
                        current_text=(
                            None
                            if current_summary is None
                            else sanitize_object_local_state(current_summary)
                        ),
                        candidate_text=tuple(
                            StateHistoryCandidate(
                                object_id=item.object_id,
                                state_version=item.state_version,
                                summary=sanitize_object_local_state(item.summary),
                                effect_digest=item.effect_digest,
                            )
                            for item in candidates
                            if item.summary is not None
                        )
                        if current_summary is not None
                        and all(item.summary is not None for item in candidates)
                        else (),
                    )
                if (
                    candidates
                    and prepared.current_text is not None
                    and len(prepared.candidate_text) == len(candidates)
                ):
                    prepared = replace(
                        prepared,
                        text=_prepare_state_history_text(
                            prepared.current_text,
                            prepared.candidate_text,
                            previous_text,
                        ),
                    )
            except ValueError as error:
                raise ObjectLocalStateConflict(
                    "Object-local State history selection failed"
                ) from error
            if preparation_state is not None:
                preparation_state.state_history[target.object_id] = prepared
        candidates = prepared.candidates
        if not candidates:
            continue
        if prepared.current_text is None or len(prepared.candidate_text) != len(candidates):
            continue
        records_by_version = {item.state_version: item for item in candidates}
        selection_key = (trigger, remaining_windows, remaining_versions, remaining_characters)
        try:
            selection = prepared.selection if prepared.selection_key == selection_key else None
            if selection is None:
                selection = _select_prepared_state_history(
                    object_id=target.object_id,
                    trigger=trigger,
                    current_state=prepared.current_text,
                    candidates=prepared.candidate_text,
                    prepared=prepared.text,
                    config=StateHistorySelectorConfig(
                        max_anchors=remaining_windows,
                        max_versions=remaining_versions,
                        max_characters=remaining_characters,
                    ),
                )
                if preparation_state is not None:
                    preparation_state.state_history[target.object_id] = replace(
                        prepared,
                        selection_key=selection_key,
                        selection=selection,
                    )
        except ValueError as error:
            raise ObjectLocalStateConflict("Object-local State history selection failed") from error
        selected_by_version = {item.state_version: item for item in selection.selected_states}
        for selected_window in selection.selected_windows:
            versions = tuple(
                ObjectLocalStateHistoricalVersion(
                    object_id=record.object_id,
                    state_version=record.state_version,
                    summary=selected_by_version[version].summary,
                    effect_digest=record.effect_digest,
                    created_at=record.created_at,
                )
                for version in selected_window.state_versions
                for record in (records_by_version[version],)
            )
            windows.append(
                ObjectLocalStateHistoryWindow(
                    object_id=target.object_id,
                    anchor_versions=selected_window.anchor_versions,
                    versions=versions,
                    selection_receipt_digest=selection.receipt_digest,
                )
            )
            remaining_windows -= 1
            remaining_versions -= len(versions)
            remaining_characters -= sum(len(item.summary) for item in versions)
    return snapshot.model_copy(update={"history_windows": tuple(windows)})


def _state_history_query(
    request: SemanticRunRequest,
    exposure: CanonicalExposure,
    target: ObjectLocalStateTarget,
    activation: InvestigationActivation,
) -> str:
    """History answers an owner-specific semantic need, not a current-State lookup.

    Direct roots and name-read pairs are selection intent only. They must not make
    every batch original or inquiry a reason to render this owner's past State.
    Canonical source bindings supply the same grounding used by current State;
    the explicit company fallback intentionally keeps its batch-wide orientation.
    """
    context = _model_context(request)
    owner_ids = {target.object_id}
    if target.representative_object_id is not None:
        owner_ids.add(target.representative_object_id)
    owner_handles = {
        make_run_handle(request.tenant_id, context.snapshot, HandleKind.OBJECT, str(object_id))
        for object_id in owner_ids
    }
    company_fallback = request.config.company_state_owner_object_id in owner_ids
    trigger_handles = {
        *request.document_read_evidence_handles,
        *context.trigger.evidence_handles,
        *(
            ()
            if context.trigger.previous_evidence_handle is None
            else (context.trigger.previous_evidence_handle,)
        ),
    }
    if not company_fallback:
        trigger_handles &= {
            item.handle
            for item in exposure.evidence
            if owner_ids.intersection(item.bound_object_ids)
        }
    parts = [item.content for item in context.visible_evidence if item.handle in trigger_handles]
    parts.extend(
        item.meaning
        for item in context.propositions
        if item.is_current and owner_handles.intersection(item.object_handles)
    )
    parts.extend(
        item.question
        for item in activation.records
        if company_fallback or owner_ids.intersection(item.focus_object_ids)
    )
    # The ContextBundle already bounds and sections source intake. Truncating the
    # combined query here let an unrelated early source hide a later source's need.
    # Historical output remains under the existing window/text budgets.
    return " ".join(parts).strip()


def _historical_state_inputs(
    snapshot: ObjectLocalStateSnapshot | None,
) -> tuple[ObjectLocalStateHistoricalInput, ...]:
    if snapshot is None:
        return ()
    return tuple(
        ObjectLocalStateHistoricalInput(
            object_id=item.object_id,
            state_version=item.state_version,
            effect_digest=item.effect_digest,
        )
        for window in snapshot.history_windows
        for item in window.versions
    )


# Assimilation shares one rendered request with trigger Evidence, identities, source policy and
# tool schemas. Keep recalled State bounded below the provider's independent 100k prompt guard so
# normal State growth cannot consume the whole request. Exact correction targets, synthesized
# governing inputs and Search-discovered owners still survive this nominal routing budget and
# therefore continue to fail closed if they alone cannot fit.
_OBJECT_STATE_DETAILED_ENTRY_BUDGET = 32
_OBJECT_STATE_TEXT_CHARACTER_BUDGET = 8_000


def _mentioned_state_seed_ids(
    text: str,
    seed_ids: tuple[ObjectId, ...],
    metadata: dict[ObjectId, StateEntryRoutingObjectMetadata],
) -> tuple[ObjectId, ...]:
    """Route prior State for exact candidate names before identity is committed.

    These IDs only select context. They never become source bindings or grounding.
    After identity, the same owner is therefore already in the model's first view.
    """
    matched = []
    for object_id in seed_ids:
        item = metadata.get(object_id)
        if item is None:
            continue
        if any(
            re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", text, re.IGNORECASE)
            for name in (item.name, *item.aliases)
            if name.strip()
        ):
            matched.append(object_id)
    return tuple(matched)


def _goal_exact_read(request: SemanticRunRequest, questions: tuple[str, ...]) -> bool:
    return (
        _bounded_goal_question(request)
        and bool(questions)
        and all(re.fullmatch(r"evidence:[^\s]+", question.strip()) for question in questions)
    )


def _exploratory_search_count(request: SemanticRunRequest, searches: Any) -> int:
    return sum(not _goal_exact_read(request, item.request.questions) for item in searches)


def _legacy_work_goal_turn(request: SemanticRunRequest) -> bool:
    """Recognize Goal contracts frozen on the earlier Work runtime."""
    version = request.config.prompt_version
    return (
        (request.goal_next_context is not None and version.endswith(":goal-next-v19"))
        or (
            request.goal_assessment_context is not None
            and version.endswith((":goal-gap-v13", ":goal-gap-v14", ":goal-gap-v15"))
        )
        or (
            version.startswith("semantic-state-backed-answering-v85-period-topic-coverage:")
            and version.endswith((":goal-gap-v13", ":goal-outcome-v1"))
        )
    )


def _bounded_goal_question(request: SemanticRunRequest) -> bool:
    """Current native Goal writers share one bounded Question working view.

    Retained requests keep their original turn reconstruction/digests. A failed old
    contract requires explicit reassessment rather than rewriting its saved input.
    """
    return request.mode == RunMode.QUESTION and (
        (
            request.config.goal_gap
            and (
                request.config.prompt_version.endswith(":goal-gap-v16")
                or (
                    request.goal_assessment_context is None
                    and request.config.prompt_version.endswith(":goal-gap-v14")
                )
            )
        )
        or (
            request.goal_next_context is not None
            and request.config.prompt_version.endswith(
                (
                    ":goal-next-v13",
                    ":goal-next-v14",
                    ":goal-next-v15",
                    ":goal-next-v16",
                    ":goal-next-v20",
                    ":goal-next-v21",
                )
            )
        )
    )


def _state_routing_signals(
    request: SemanticRunRequest,
    state: _ExecutionState,
    selected: ObjectLocalStateSnapshot | None = None,
) -> tuple[dict[ObjectId, StateEntryRoutingObjectMetadata], tuple[StateEntryRoutingSignal, ...]]:
    """Keep need construction identical in recall and final per-source ranking."""
    selected = state.object_state_snapshot if selected is None else selected
    evidence_by_handle = {item.handle: item for item in state.exposure.evidence}
    trigger_handles = set(request.context.trigger.evidence_handles)
    source_context_handles = set(_source_context_handles(state.context))
    source_context_handles.update(request.document_read_evidence_handles)
    relevance_handles = trigger_handles | source_context_handles
    previous = request.context.trigger.previous_evidence_handle
    corrected = () if previous is None else (evidence_by_handle[previous].evidence_id,)
    metadata = {
        target.object_id: StateEntryRoutingObjectMetadata(
            object_id=target.object_id,
            name=target.canonical_name,
            aliases=target.aliases,
        )
        for target in (() if selected is None else selected.targets)
        if target.canonical_name is not None
    }
    object_ids_by_handle = {item.handle: item.object_id for item in state.exposure.objects}
    for item in (
        *state.context.resolved_objects,
        *(item for search in state.searches for item in search.results.resolved_objects),
    ):
        object_id = object_ids_by_handle.get(item.handle)
        if object_id is not None:
            metadata[object_id] = StateEntryRoutingObjectMetadata(
                object_id=object_id, name=item.canonical_name, aliases=item.aliases
            )
    signals = tuple(
        StateEntryRoutingSignal(
            signal_id=str(evidence_by_handle[item.handle].evidence_id),
            text=item.content,
            object_ids=tuple(
                dict.fromkeys(
                    (
                        *evidence_by_handle[item.handle].bound_object_ids,
                        *_mentioned_state_seed_ids(
                            item.content,
                            request.direct_state_object_ids,
                            metadata,
                        ),
                    )
                )
            ),
            corrected_evidence_ids=corrected,
            evidence_ids=(
                (evidence_by_handle[item.handle].evidence_id,)
                if item.handle in source_context_handles
                else ()
            ),
        )
        for item in state.context.visible_evidence
        if item.handle in relevance_handles
    ) + tuple(
        StateEntryRoutingSignal(
            signal_id=f"inquiry:{record.investigation_id}",
            text=" ".join(
                filter(
                    None,
                    (
                        record.question,
                        record.resolution_need,
                        record.working_state,
                        record.next_needed,
                    ),
                )
            ),
            object_ids=record.focus_object_ids,
        )
        for record in state.investigation_activation.records
    )
    object_ids = {item.handle: item.object_id for item in state.exposure.objects}
    for ordinal, search in enumerate(state.searches, 1):
        for need in search.information_needs:
            relevant = set(need.relevant_handles)
            evidence = tuple(item for item in state.exposure.evidence if item.handle in relevant)
            owners = {oid for item in evidence for oid in item.bound_object_ids}
            owners.update(
                object_ids[handle]
                for item in search.results.propositions
                if item.handle in relevant
                for handle in item.object_handles
                if handle in object_ids
            )
            signals += (
                StateEntryRoutingSignal(
                    signal_id=f"search:{ordinal}:{need.need_id}",
                    text=need.question,
                    object_ids=tuple(sorted(owners, key=str)),
                    evidence_ids=tuple(item.evidence_id for item in evidence),
                ),
            )
    if _bounded_goal_question(request):
        # Goal Next wording is intentionally generic. Its saved Gap is trusted
        # orientation for relevance, never source evidence or publication authority.
        question = request.context.trigger.question or ""
        if request.goal_next_context is not None:
            question += "\n" + request.goal_next_context.gap_text
        signals = (
            StateEntryRoutingSignal(
                signal_id="goal-question",
                text=question,
                object_ids=_question_state_seed_ids(request, state.exposure),
            ),
            *signals,
        )
    return metadata, signals


def _state_read_routing_signals(
    request: SemanticRunRequest,
    state: _ExecutionState,
) -> tuple[tuple[StateEntryRoutingSignal, ...], dict[str, ObjectId]]:
    source_context_handles = set(_source_context_handles(state.context))
    trigger_handles = set(request.context.trigger.evidence_handles)
    evidence_by_handle = {item.handle: item for item in state.exposure.evidence}
    by_source: dict[EvidenceId, list[ObjectId]] = {}
    for source, owner in request.state_read_selections:
        by_source.setdefault(source, []).append(owner)
    thread_text: dict[tuple[RunHandle, str], list[str]] = {}
    for item in state.context.visible_evidence:
        if item.handle in source_context_handles:
            key = (item.source_handle, item.parent_source_locator or item.source_locator)
            thread_text.setdefault(key, []).append(item.content)
    source_text = {
        evidence_by_handle[item.handle].evidence_id: "\n".join(
            (
                item.content,
                *thread_text.get(
                    (item.source_handle, item.parent_source_locator or item.source_locator),
                    (),
                ),
            )
        )
        for item in state.context.visible_evidence
        if item.handle in trigger_handles
    }
    signals = tuple(
        StateEntryRoutingSignal(
            signal_id=f"{source}:{owner}",
            text=source_text[source],
            object_ids=(owner,),
        )
        for source, owners in by_source.items()
        for owner in dict.fromkeys(owners)
    )
    return signals, {signal.signal_id: signal.object_ids[0] for signal in signals}


def _exposure_additions_context(
    previous: ContextBundle,
    current: ContextBundle,
) -> ContextBundle | None:
    """Resolve only newly acquired originals within an unchanged Object namespace."""
    previous_objects = {item.handle for item in previous.resolved_objects}
    if {
        item.handle for item in current.resolved_objects
    } != previous_objects or current.mode != BootstrapMode.ASSIMILATION:
        # A new Object can reveal a previously clipped binding on an old source.
        # Re-expose that view normally when its old dependency is unknown.
        return current
    previous_evidence = {item.handle for item in previous.visible_evidence}
    evidence = tuple(
        item for item in current.visible_evidence if item.handle not in previous_evidence
    )
    if not evidence:
        return None
    return _exposure_read_context(current, evidence)


def _acquired_original_exposure(
    previous: ContextBundle,
    current: ContextBundle,
    acquired: CanonicalExposure | None,
    known: CanonicalExposure,
) -> CanonicalExposure | None:
    """Project one same-operation authorized hydration; an ID hint alone never suffices."""
    if acquired is None or acquired.snapshot != current.snapshot:
        return None
    old_handles = {item.handle for item in previous.visible_evidence}
    new_handles = {item.handle for item in current.visible_evidence} - old_handles
    evidence = {item.handle: item for item in acquired.evidence}
    if (
        not new_handles
        or not new_handles <= evidence.keys()
        or evidence.keys() - {item.handle for item in current.visible_evidence}
    ):
        return None
    objects = {item.handle: item for item in (*known.objects, *acquired.objects)}
    if not {item.handle for item in current.resolved_objects} <= objects.keys():
        return None
    exposed_objects = tuple(objects[item.handle] for item in current.resolved_objects)
    object_ids = {item.object_id for item in exposed_objects}
    return CanonicalExposure(
        snapshot=current.snapshot,
        objects=exposed_objects,
        propositions=(),
        evidence=tuple(
            evidence[handle].model_copy(
                update={
                    "bound_object_ids": tuple(
                        oid for oid in evidence[handle].bound_object_ids if oid in object_ids
                    ),
                    "author_object_id": (
                        evidence[handle].author_object_id
                        if evidence[handle].author_object_id in object_ids
                        else None
                    ),
                }
            )
            for handle in sorted(new_handles, key=str)
        ),
        current_binding_ids=acquired.current_binding_ids,
    )


def _exposure_read_context(
    current: ContextBundle,
    evidence: tuple[ContextEvidence, ...],
) -> ContextBundle:
    """A closed exact-member resolver packet, not a changed company trigger."""
    issued = {
        *(item.handle for item in current.resolved_objects),
        *(item.handle for item in current.source_context),
        *(item.handle for item in evidence),
    }
    # This is an internal closed resolver packet, never a changed company trigger
    # or a model-facing context. Source/object namespace and read rights stay exact.
    return ContextBundle.model_validate(
        {
            **dict(current),
            "trigger": current.trigger.model_copy(
                update={
                    "evidence_handles": tuple(item.handle for item in evidence),
                    "previous_evidence_handle": None,
                }
            ),
            "visible_evidence": evidence,
            "current_propositions": (),
            "historical_predecessors": (),
            "directly_affected_propositions": (),
            "counterevidence_candidates": (),
            "evidence_candidates": (),
            "unsettled_reconciliation_coverage": current.unsettled_reconciliation_coverage.model_copy(
                update={"pending_target_handles": ()},
            ),
            "why_retrieved": tuple(item for item in current.why_retrieved if item.handle in issued),
        }
    )


def _state_entry_candidates(state: _ExecutionState) -> tuple[AuthorizedStateEntryCandidate, ...]:
    """Candidate relevance is separate from materialized owner/mutation context."""
    snapshot = state.object_state_snapshot
    if snapshot is None:
        return ()
    targets = {target.object_id: target for target in snapshot.targets}
    prior = state.state_routing.versions if state.state_routing is not None else {}

    def candidate(owner: ObjectId, entry: Any) -> AuthorizedStateEntryCandidate:
        old = prior.get(entry.entry_version_id)
        if old is not None and old.object_id == owner and old.entry is entry:
            return old
        return AuthorizedStateEntryCandidate(object_id=owner, entry=entry)

    candidates = {
        entry.entry_version_id: candidate(target.object_id, entry)
        for target in snapshot.targets
        if target.current is not None
        for entry in target.current.active_entries
    }
    prepared = state.assimilation_preparation
    if prepared is not None:
        for hit in snapshot.discovered_entries:
            if not hit.is_current or hit.entry.entry_version_id not in prepared.selectable_versions:
                continue
            target = targets.get(hit.object_id)
            if target is not None and (
                target.current is None
                or hit.entry.entry_version_id not in target.current.active_entry_version_ids
            ):
                # A readable foreign head cannot acquire the existing mutable
                # head's scope merely by winning relevance.
                continue
            if hit.entry.entry_version_id not in candidates:
                candidates[hit.entry.entry_version_id] = candidate(hit.object_id, hit.entry)
    return tuple(candidates[version] for version in sorted(candidates))


def _object_local_state_contexts(
    request: SemanticRunRequest,
    state: _ExecutionState,
) -> tuple[ObjectLocalStateContext, ...]:
    if state.object_state_snapshot is None:
        return ()
    handle_by_id = {item.object_id: item.handle for item in state.exposure.objects}
    issued_link_handles = dict(handle_by_id)
    issued_state_ids = {item.object_id for item in state.object_state_snapshot.targets} | {
        item.object_id for item in state.object_state_snapshot.context_objects
    }
    for issued_object_id in issued_state_ids:
        issued_link_handles[issued_object_id] = make_run_handle(
            request.tenant_id, request.context.snapshot, HandleKind.OBJECT, str(issued_object_id)
        )
    visible_evidence_handles = {item.handle for item in state.context.visible_evidence}
    history_by_object: dict[ObjectId, list[ObjectLocalStateHistoricalVersion]] = {}
    for window in state.object_state_snapshot.history_windows:
        history_by_object.setdefault(window.object_id, []).extend(window.versions)
    detailed_entry_version_ids = {
        entry.entry_version_id
        for target in state.object_state_snapshot.targets
        if target.current is not None
        for entry in target.current.active_entries
    }
    requested_read_owners = (
        {owner for _, owner in request.state_read_selections}
        if request.mode != RunMode.QUESTION
        else set()
    )
    bounded_goal = _bounded_goal_question(request)
    if request.mode != RunMode.QUESTION or bounded_goal:
        candidates = _state_entry_candidates(state)
        retained_handles = set() if bounded_goal else set(request.retained_state_entry_handles)
        retained_entries = tuple(
            item.entry for item in candidates if item.entry.handle in retained_handles
        )
        governing = {
            target.object_id
            for target in state.object_state_snapshot.targets
            if target.write_scope in {"direct", "affected_existing"}
        }
        if state.state_graph is not None:
            governing.update(state.state_graph[1])
        # Read-only Goal relevance does not inherit governing mutation duties.
        # Canonical snapshot membership/conflict/support checks remain intact.
        hard_required = (
            ()
            if bounded_goal
            else tuple(
                item.entry.handle
                for item in candidates
                if item.entry.formation_mode == "synthesized" and item.object_id in governing
            )
        )
        metadata, signals = _state_routing_signals(request, state)
        candidate_versions = {item.entry.entry_version_id for item in candidates}
        semantic_by_digest: dict[str, list[str]] = {}
        for hit in state.object_state_snapshot.discovered_entries:
            if hit.is_current and hit.entry.entry_version_id in candidate_versions:
                for query_digest in hit.semantic_query_digests:
                    semantic_by_digest.setdefault(query_digest, []).append(
                        hit.entry.entry_version_id,
                    )
        semantic_entries_by_signal = (
            {
                signal.signal_id: tuple(
                    semantic_by_digest.get(
                        hashlib.sha256(signal.text.encode()).hexdigest(),
                        (),
                    )
                )
                for signal in signals
            }
            if semantic_by_digest
            else {}
        )
        if request.state_read_selections and not bounded_goal:
            # An exact lookup is a deliberate selective read. Select within its own
            # existing bounded envelope before preserving that material alongside
            # already-issued/protected State. A saturated global route must not
            # turn a successful read nomination into an invisible no-op.
            read_signals, read_scopes = _state_read_routing_signals(request, state)
            read_candidates = tuple(
                item for item in candidates if item.object_id in requested_read_owners
            )
            read_metadata = tuple(
                item for owner, item in metadata.items() if owner in requested_read_owners
            )
            read_key = (
                tuple(
                    sorted(
                        (item.entry.entry_version_id, item.entry.handle, _entry_inputs(item))
                        for item in read_candidates
                    )
                ),
                tuple(sorted(read_signals, key=lambda signal: signal.signal_id)),
                tuple(sorted(read_metadata, key=lambda item: str(item.object_id))),
                tuple(sorted(read_scopes.items())),
            )
            if state.state_read_cache is None or state.state_read_cache[0] != read_key:
                read_selection = route_active_state_entries(
                    read_candidates,
                    signals=read_signals,
                    object_metadata=read_metadata,
                    max_entries=_OBJECT_STATE_DETAILED_ENTRY_BUDGET,
                    max_characters=_OBJECT_STATE_TEXT_CHARACTER_BUDGET,
                    requested_owner_scopes=read_scopes,
                    trace=False,
                )
                selected_reads = set(read_selection.detailed_entry_version_ids)
                state.state_read_cache = (
                    read_key,
                    tuple(
                        item.entry.handle
                        for item in read_candidates
                        if item.entry.entry_version_id in selected_reads
                    ),
                )
            hard_required = tuple(
                dict.fromkeys(
                    (
                        *hard_required,
                        *state.state_read_cache[1],
                    )
                )
            )
        scores = _score_active_state_entries(
            candidates,
            signals=signals,
            object_metadata=tuple(metadata.values()),
            hard_required_entries=hard_required,
            semantic_entries_by_signal=semantic_entries_by_signal,
            previous=state.state_routing,
            trace=False,
        )
        state.state_routing = scores
        baseline = _pack_scored_state_entries(
            scores,
            hard_required_entries=hard_required,
            max_entries=_OBJECT_STATE_DETAILED_ENTRY_BUDGET,
            max_characters=_OBJECT_STATE_TEXT_CHARACTER_BUDGET,
            trace=False,
        )
        # Credit only retained entries displaced by the current context's normal
        # selection. Repeated previews of the same context must not mint a fresh
        # budget and gradually expose every stored entry. A changed context can
        # still show new relevant State alongside entries already delivered.
        displaced = tuple(
            entry
            for entry in retained_entries
            if entry.entry_version_id not in baseline.detailed_entry_version_ids
        )
        routing = _pack_scored_state_entries(
            scores,
            hard_required_entries=(*hard_required, *(entry.handle for entry in retained_entries)),
            max_entries=_OBJECT_STATE_DETAILED_ENTRY_BUDGET + len(displaced),
            max_characters=_OBJECT_STATE_TEXT_CHARACTER_BUDGET
            + sum(len(item.dimension or "") + len(item.statement) for item in displaced),
            trace=False,
        )
        detailed_entry_version_ids = set(routing.detailed_entry_version_ids)
    if state.state_entry_hydrator is not None:
        # Final selection is computed once from exact authorized raw features.
        # Only its bodies become real model context; compact projection defaults
        # never cross the provider or durable model-input boundary.
        state.state_entry_hydrator(state, tuple(sorted(detailed_entry_version_ids)))
        for object_id in (
            *(target.object_id for target in state.object_state_snapshot.targets),
            *(item.object_id for item in state.object_state_snapshot.context_objects),
        ):
            issued_link_handles[object_id] = make_run_handle(
                request.tenant_id,
                request.context.snapshot,
                HandleKind.OBJECT,
                str(object_id),
            )
    return tuple(
        ObjectLocalStateContext(
            object_handle=handle_by_id.get(item.object_id)
            or make_run_handle(
                request.tenant_id,
                request.context.snapshot,
                HandleKind.OBJECT,
                str(item.object_id),
            ),
            representative_object_handle=(
                None
                if item.representative_object_id is None
                else issued_link_handles[item.representative_object_id]
            ),
            write_scope=item.write_scope,
            state_entry_count=(
                (
                    len(item.current.active_entries)
                    if item.state_complete
                    else len(item.current.active_entry_conflicts)
                )
                if item.current is not None
                else 0
            )
            if item.object_id in requested_read_owners
            else None,
            entries=tuple(
                ObjectLocalStateEntryContext(
                    entry=entry.handle,
                    presentation="detailed",
                    dimension=(
                        None
                        if entry.dimension is None
                        else sanitize_object_local_state(entry.dimension)
                    ),
                    grounded_object_handles=tuple(
                        issued_link_handles[object_id]
                        for object_id in entry.grounded_object_ids
                        if object_id in issued_link_handles
                    ),
                    contextual_object_handles=tuple(
                        issued_link_handles[object_id]
                        for object_id in entry.contextual_object_ids
                        if object_id in issued_link_handles
                    ),
                    lifecycle=entry.lifecycle,
                    statement=sanitize_object_local_state(entry.statement),
                    entry_version_id=entry.entry_version_id,
                    capability=entry.capability,
                    formation_mode=entry.formation_mode,
                    learning_receipt_digest=entry.learning_receipt_digest,
                    effective_at=entry.effective_at,
                    basis_quality_flags=tuple(
                        sanitize_object_local_state(flag) for flag in entry.basis_quality_flags
                    ),
                    support_evidence_count=len(entry.full_support_evidence_ids),
                    supporting_evidence_handles=(
                        _state_basis_handles(request, entry.full_support_evidence_ids)
                        if request.mode == RunMode.QUESTION
                        else _visible_state_basis_handles(
                            request,
                            entry.full_support_evidence_ids,
                            visible_evidence_handles,
                        )
                    ),
                    corroborating_evidence_handles=(
                        tuple(
                            make_run_handle(
                                request.tenant_id,
                                request.context.snapshot,
                                HandleKind.EVIDENCE,
                                str(evidence_id),
                            )
                            for evidence_id in entry.corroborating_evidence_ids
                        )
                        if request.mode == RunMode.QUESTION
                        else _visible_state_basis_handles(
                            request,
                            entry.corroborating_evidence_ids,
                            visible_evidence_handles,
                        )
                    ),
                )
                for entry in (() if item.current is None else item.current.active_entries)
                if entry.entry_version_id in detailed_entry_version_ids
            ),
            legacy_orientation=(
                sanitize_object_local_state(cast(str, item.current.summary))
                if item.current is not None and item.current.state_contract_version == 1
                else None
            ),
            historical_states=tuple(
                HistoricalObjectStateContext(
                    state_version=historical.state_version,
                    summary=sanitize_object_local_state(historical.summary),
                )
                for historical in history_by_object.get(item.object_id, ())
            ),
        )
        for item in state.object_state_snapshot.targets
        if not bounded_goal
        or (
            item.current is not None
            and (
                item.current.state_contract_version == 1
                or any(
                    entry.entry_version_id in detailed_entry_version_ids
                    for entry in item.current.active_entries
                )
            )
        )
        if item.object_id in requested_read_owners
        or item.representative_object_id is not None
        or item.write_scope != "direct"
        or (
            item.current is not None
            and (
                item.current.state_contract_version == 1
                or any(
                    entry.entry_version_id in detailed_entry_version_ids
                    for entry in item.current.active_entries
                )
            )
        )
    )


def _visible_state_basis_handles(
    request: SemanticRunRequest,
    evidence_ids: tuple[EvidenceId, ...],
    visible_evidence_handles: set[RunHandle],
) -> tuple[RunHandle, ...]:
    handles = _state_basis_handles(request, evidence_ids)
    return handles if set(handles) <= visible_evidence_handles else ()


def _state_basis_handles(
    request: SemanticRunRequest,
    evidence_ids: tuple[EvidenceId, ...],
) -> tuple[RunHandle, ...]:
    return tuple(
        make_run_handle(
            request.tenant_id,
            request.context.snapshot,
            HandleKind.EVIDENCE,
            str(evidence_id),
        )
        for evidence_id in evidence_ids
    )


def _model_evidence_handles(
    request: SemanticRunRequest,
    context: ContextBundle,
    search_results: tuple[SemanticSearchResult, ...],
    *,
    required_handles: tuple[RunHandle, ...] = (),
) -> tuple[RunHandle, ...]:
    """Freeze the only Evidence handles visible to the model for this turn."""

    initial = _initial_model_evidence_handles(
        request,
        context,
        required_handles=required_handles,
    )
    return tuple(
        dict.fromkeys(
            (
                *initial,
                *(
                    item.handle
                    for result in search_results
                    for item in result.results.visible_evidence
                ),
            )
        )
    )


def _source_context_handles(context: ContextBundle) -> tuple[RunHandle, ...]:
    return tuple(
        item.handle
        for item in context.why_retrieved
        if RetrievalReason.SOURCE_CONTEXT in item.reasons
    )


def _initial_model_evidence_handles(
    request: SemanticRunRequest,
    context: ContextBundle,
    *,
    required_handles: tuple[RunHandle, ...] = (),
) -> tuple[RunHandle, ...]:
    """Select the small canonical Evidence boundary before any model Search."""

    if request.mode == RunMode.QUESTION:
        return tuple(item.handle for item in context.visible_evidence)
    reconciliation_basis = (
        ()
        if request.mode != RunMode.RECONCILE
        else tuple(
            handle
            for proposition in context.directly_affected_propositions
            for handle in (
                *proposition.basis_evidence_handles,
                *proposition.visible_corroborating_evidence_handles,
                *proposition.retirement_evidence_handles,
            )
        )
    )
    required_handles = tuple(
        dict.fromkeys((*required_handles, *request.document_read_evidence_handles))
    )
    if not set(required_handles) <= {item.handle for item in context.visible_evidence}:
        raise RetrievalHandleError("required State-basis Evidence is absent from model context")
    return tuple(
        dict.fromkeys(
            (
                *context.trigger.evidence_handles,
                *(
                    ()
                    if context.trigger.previous_evidence_handle is None
                    else (context.trigger.previous_evidence_handle,)
                ),
                *reconciliation_basis,
                *_source_context_handles(context),
                *required_handles,
            )
        )
    )


MAX_REFERENCED_STATE_RECALL_EVIDENCE = 200
MAX_REFERENCED_STATE_RECALL_CHARACTERS = 100_000


def _merge_evidence_hydration(
    context: ContextBundle,
    hydration: EvidenceHydration,
) -> ContextBundle:
    if sum(len(item.content) for item in hydration.evidence) > (
        MAX_REFERENCED_STATE_RECALL_CHARACTERS
    ):
        raise RetrievalBudgetExceeded(
            "referenced State basis exceeds the configured character recall limit"
        )

    return context.model_copy(
        update={
            "visible_evidence": _merge_records(context.visible_evidence, hydration.evidence),
            "resolved_objects": _merge_records(context.resolved_objects, hydration.objects),
            "source_context": _merge_records(context.source_context, hydration.sources),
        }
    )


def _state_effect_with_ordinal(
    effect: ObjectLocalStateEffect,
    ordinal: int,
) -> ObjectLocalStateEffect:
    if effect.state_contract_version == 2:
        return make_object_local_state_entry_effect(
            effect_ordinal=ordinal,
            object_id=effect.object_id,
            expected_object_version=effect.expected_object_version,
            expected_state_version=effect.expected_state_version,
            expected_prior_effect_digest=effect.expected_prior_effect_digest,
            supporting_evidence_ids=effect.supporting_evidence_ids,
            grounded_object_ids=effect.grounded_object_ids,
            entry_mutations=effect.entry_mutations,
            active_entry_version_ids=effect.active_entry_version_ids,
            access_scope_digest=effect.access_scope_digest,
            formation_context=effect.formation_context,
        )
    assert effect.summary is not None
    return make_object_local_state_effect(
        effect_ordinal=ordinal,
        object_id=effect.object_id,
        expected_object_version=effect.expected_object_version,
        expected_state_version=effect.expected_state_version,
        expected_prior_effect_digest=effect.expected_prior_effect_digest,
        summary=effect.summary,
        supporting_evidence_ids=effect.supporting_evidence_ids,
        grounded_object_ids=effect.grounded_object_ids,
        access_scope_digest=effect.access_scope_digest,
        formation_context=effect.formation_context,
    )


def _saturated_state_extensions(
    effect: ObjectLocalStateEffect,
    snapshot: ObjectLocalStateSnapshot,
) -> tuple[str, ...]:
    """Find extending revisions that would exceed the durable Evidence support limit."""

    target = next((item for item in snapshot.targets if item.object_id == effect.object_id), None)
    if target is None or target.current is None:
        return ()
    predecessors = {item.entry_version_id: item for item in target.current.active_entries}
    saturated: list[str] = []
    for mutation in effect.entry_mutations:
        if (
            mutation.operation != "revise"
            or mutation.support_mode != ObjectLocalStateRevisionSupportMode.EXTEND
            or mutation.predecessor_version_id is None
        ):
            continue
        predecessor = predecessors.get(mutation.predecessor_version_id)
        if predecessor is None:
            continue
        fused_support = {
            *predecessor.full_support_evidence_ids,
            *mutation.basis_evidence_ids,
        }
        if len(fused_support) > MAX_OBJECT_STATE_ESTABLISHING_EVIDENCE:
            saturated.append(mutation.entry_id)
    return tuple(saturated)


def _state_support_with_ordinal(
    support: ObjectLocalStateSupportMutation,
    ordinal: int,
) -> ObjectLocalStateSupportMutation:
    return make_object_local_state_support_mutation(
        operation_ordinal=ordinal,
        object_id=support.object_id,
        company_state_owner_object_id=support.company_state_owner_object_id,
        expected_object_version=support.expected_object_version,
        entry_version_id=support.entry_version_id,
        evidence_id=support.evidence_id,
        access_scope_digest=support.access_scope_digest,
    )


def _object_state_formation_context(
    request: SemanticRunRequest,
    state: _ExecutionState,
    turn: SemanticTurnRequest,
    context: AdmissionContext,
) -> ObjectLocalStateFormationContext:
    evidence_by_handle = {item.handle: item.evidence_id for item in context.evidence}
    model_handles = tuple(turn.model_evidence_handles)
    trigger_handles = tuple(request.context.trigger.evidence_handles)
    previous_handle = request.context.trigger.previous_evidence_handle
    initial_handles = _initial_model_evidence_handles(request, turn.context)
    initial_set = set(initial_handles)
    trigger_set = set(trigger_handles)
    previous_set = set() if previous_handle is None else {previous_handle}
    reconciliation_handles = tuple(
        handle
        for handle in initial_handles
        if handle not in trigger_set and handle not in previous_set
    )
    search_handles = tuple(handle for handle in model_handles if handle not in initial_set)
    visible_propositions = tuple(
        ObjectLocalStateVisibleProposition(
            proposition_id=item.proposition_id,
            proposition_version=item.proposition_version,
        )
        for item in context.propositions
    )
    investigation_context_digest = (
        None
        if not state.investigation_activation.records
        else digest(
            [item.model_dump(mode="json") for item in state.investigation_activation.records]
        )
    )
    return ObjectLocalStateFormationContext(
        turn_request_digest=turn_request_digest(turn),
        company_state_owner_object_id=context.company_state_owner_object_id,
        model_evidence_ids=tuple(evidence_by_handle[item] for item in model_handles),
        trigger_evidence_ids=tuple(evidence_by_handle[item] for item in trigger_handles),
        previous_evidence_id=(
            None if previous_handle is None else evidence_by_handle[previous_handle]
        ),
        reconciliation_evidence_ids=tuple(
            evidence_by_handle[item] for item in reconciliation_handles
        ),
        search_evidence_ids=tuple(evidence_by_handle[item] for item in search_handles),
        visible_propositions=visible_propositions,
        investigation_context_digest=investigation_context_digest,
        historical_state_inputs=_historical_state_inputs(state.object_state_snapshot),
        governing_synthesized_entry_version_ids=tuple(
            sorted(
                entry.entry_version_id
                for item in turn.object_local_states
                for entry in item.entries
                if entry.formation_mode == "synthesized" and entry.entry_version_id is not None
            )
        ),
    )


def _activated_investigations(
    request: SemanticRunRequest,
    state: _ExecutionState,
) -> tuple[ActivatedInvestigation, ...]:
    evidence_by_id = {item.evidence_id: item.handle for item in state.exposure.evidence}
    issued: list[ActivatedInvestigation] = []
    for record in state.investigation_activation.records:
        try:
            matching_handles = tuple(
                evidence_by_id[evidence_id] for evidence_id in record.matching_evidence_ids
            )
        except KeyError as error:
            raise ValueError(
                "investigation activation references Evidence outside frozen exposure"
            ) from error
        issued.append(
            ActivatedInvestigation(
                handle=record.handle,
                focus_object_handles=tuple(
                    make_run_handle(
                        request.tenant_id,
                        request.context.snapshot,
                        HandleKind.OBJECT,
                        str(object_id),
                    )
                    for object_id in record.focus_object_ids
                ),
                question=record.question,
                materiality=record.materiality,
                resolution_need=record.resolution_need,
                working_state=record.working_state,
                next_needed=record.next_needed,
                progress_count=record.progress_count,
                no_progress_count=record.no_progress_count,
                created_at=record.created_at,
                created_evidence_sequence=record.created_evidence_sequence,
                last_evaluated_evidence_sequence=record.last_evaluated_evidence_sequence,
                matching_evidence_handles=matching_handles,
                activation_routes=record.activation_routes,
            )
        )
    return tuple(issued)


def _allowed_tools(
    request: SemanticRunRequest,
    state: _ExecutionState,
    phase: SemanticPhase,
    *,
    mutable_handles: tuple[RunHandle, ...],
    corroboration_handles: tuple[RunHandle, ...],
    activated: tuple[ActivatedInvestigation, ...],
    remaining_search_rounds: int,
) -> tuple[SemanticToolName, ...]:
    if phase == SemanticPhase.SEMANTIC_REPAIR:
        assert state.pending_repair is not None
        return tuple(
            tool
            for tool in state.pending_repair.scope.allowed_replacement_tools
            if tool != SemanticToolName.SEARCH_MEMORY or remaining_search_rounds
        )
    tools: list[SemanticToolName] = []
    if remaining_search_rounds and RunCapability.SEARCH in request.capabilities:
        tools.append(SemanticToolName.SEARCH_MEMORY)
    if request.mode == RunMode.QUESTION:
        from fyralis.semantic_loop.question_intent import broader_state_requested

        if (
            request.config.product_question
            and not state.searches
            and SemanticToolName.SEARCH_MEMORY in tools
            and broader_state_requested(request.context.trigger.question or "")
        ):
            return (SemanticToolName.SEARCH_MEMORY,)
        if (
            not state.searches
            and SemanticToolName.SEARCH_MEMORY in tools
            and _question_requires_evidence_search(request)
            and not (request.config.product_question and state.context.visible_evidence)
        ):
            return (SemanticToolName.SEARCH_MEMORY,)
        tools.extend((SemanticToolName.ANSWER, SemanticToolName.ABSTAIN))
        return tuple(tools)
    if RunCapability.GOAL in request.capabilities:
        tools.append(SemanticToolName.UPDATE_GOAL)
        if _inline_search_protocol(request) or len(state.goal_lookups) < MAX_STAGED_GOAL_LOOKUPS:
            tools.append(SemanticToolName.LOOKUP_GOALS)
    if RunCapability.MEMORY_EDIT in request.capabilities:
        tools.append(SemanticToolName.REMEMBER)
    if (
        _object_state_target_handles(request, state)
        and {
            RunCapability.MEMORY_EDIT,
            RunCapability.OBJECT_STATE,
        }
        & request.capabilities
    ):
        tools.append(SemanticToolName.UPDATE_OBJECT_STATE)
    if RunCapability.MEMORY_EDIT in request.capabilities and mutable_handles:
        tools.extend((SemanticToolName.REPLACE, SemanticToolName.RETIRE))
    if RunCapability.MEMORY_EDIT in request.capabilities and corroboration_handles:
        tools.append(SemanticToolName.SAME_AS)
    if (
        request.mode == RunMode.ASSIMILATE
        and {
            RunCapability.MEMORY_EDIT,
            RunCapability.OBJECT_STATE,
        }
        & request.capabilities
        and request.config.max_new_investigations_per_run > 0
    ):
        tools.append(SemanticToolName.OPEN_INVESTIGATION)
    if activated:
        tools.extend(
            (
                SemanticToolName.CONTINUE_INVESTIGATION,
                SemanticToolName.RESOLVE_INVESTIGATION,
                SemanticToolName.REJECT_INVESTIGATION,
            )
        )
    tools.extend((SemanticToolName.NO_CHANGE, SemanticToolName.ABSTAIN))
    return tuple(tools)


def _state_only_request(request: SemanticRunRequest) -> bool:
    return (
        RunCapability.OBJECT_STATE in request.capabilities
        and RunCapability.MEMORY_EDIT not in request.capabilities
    )


def _independent_state_write(request: SemanticRunRequest, calls: tuple[SemanticCall, ...]) -> bool:
    return (
        request.mode == RunMode.ASSIMILATE
        and _state_only_request(request)
        and any(
            isinstance(call, UpdateObjectStateCall)
            and (call.add or call.revise or call.close or call.support)
            for call in calls
        )
    )


def _question_requires_evidence_search(request: SemanticRunRequest) -> bool:
    """Require raw Evidence for quotations and explicit original-source checks."""

    # Gap uses a server-authored assessment question. Its native admission permits
    # declared, authorized State support; source-oriented template wording is not
    # a user's request to quote or audit raw records.
    if request.mode != RunMode.QUESTION or request.config.goal_gap:
        return False
    from fyralis.semantic_loop.question_intent import requires_originals

    return requires_originals(request.context.trigger.question or "")


def _model_context(request: SemanticRunRequest) -> ContextBundle:
    if not _state_only_request(request):
        return request.context
    return request.context.model_copy(
        update={
            "current_propositions": (),
            "historical_predecessors": (),
            "directly_affected_propositions": (),
        }
    )


def _pursuit_gap_search_stalled(
    request: SemanticRunRequest,
    state: _ExecutionState,
    projection: tuple[SemanticSearchResult, ...] | None = None,
) -> bool:
    """Qualify another memory search by what it delivered to the active assessment."""
    if (
        request.goal_assessment_context is None
        or not request.config.prompt_version.endswith((":goal-gap-v14", ":goal-gap-v16"))
        or request.goal_assessment_context.execution_check
        or request.goal_assessment_context.assessment_only
        or not state.searches
    ):
        return False
    if projection is None:
        projection = compact_search_results(sanitize_context(state.context), tuple(state.searches))
    return not projection[-1].results.visible_evidence


def _repair_tools(
    request: SemanticRunRequest,
    state: _ExecutionState,
) -> tuple[SemanticToolName, ...]:
    """Return the deterministic final capabilities that may replace one invalid scope."""

    remaining = (
        max(
            0, request.config.max_search_rounds - _exploratory_search_count(request, state.searches)
        )
        if request.mode == RunMode.QUESTION and not _pursuit_gap_search_stalled(request, state)
        else 0
    )
    return _allowed_tools(
        request,
        state,
        SemanticPhase.INVESTIGATION if remaining else SemanticPhase.FINALIZATION,
        mutable_handles=_mutable_handles(request),
        corroboration_handles=_corroboration_handles(request, state),
        activated=_activated_investigations(request, state),
        remaining_search_rounds=remaining,
    )


def _repair_response_feedback(pending: _PendingRepair, diagnostic: str) -> _PendingRepair:
    # Keep the original proposal/obligations, not the malformed replacement, as repair authority.
    scope = pending.scope.model_copy(
        update={
            "issues": (
                pending.scope.issues[0],
                SemanticIssue(code=diagnostic),
            )
        }
    )
    return _PendingRepair(pending.original_calls, scope, pending.error_code)


def _repair_instruction_code(state: _ExecutionState) -> str | None:
    if state.pending_repair is not None:
        return ",".join(issue.code for issue in state.pending_repair.scope.issues)
    if state.protocol_issues:
        return state.protocol_issues[0].code
    return None


def _compact_object_state_repair_turn(turn: SemanticTurnRequest) -> SemanticTurnRequest:
    """Project a State-only repair onto the rejected calls' already-issued authority."""

    scope = turn.repair_scope
    if (
        turn.phase != SemanticPhase.SEMANTIC_REPAIR
        or turn.mode != RunMode.ASSIMILATE
        or scope is None
        or RunCapability.OBJECT_STATE not in turn.capabilities
        or RunCapability.MEMORY_EDIT in turn.capabilities
        or not all(
            isinstance(
                call,
                (
                    UpdateObjectStateCall,
                    InvestigateCall,
                    ContinueInvestigationCall,
                    ResolveInvestigationCall,
                    RejectInvestigationCall,
                ),
            )
            for call in scope.invalid_calls
        )
    ):
        return turn

    invalid_calls = tuple(c for c in scope.invalid_calls if isinstance(c, UpdateObjectStateCall))
    investigations = tuple(c for c in scope.invalid_calls if isinstance(c, InvestigateCall))
    inquiry_changes = tuple(
        c
        for c in scope.invalid_calls
        if isinstance(
            c,
            (
                ContinueInvestigationCall,
                ResolveInvestigationCall,
                RejectInvestigationCall,
            ),
        )
    )
    active_inquiries = tuple(
        i
        for i in turn.activated_investigations
        if i.handle in {c.investigation for c in inquiry_changes}
    )
    target_handles = tuple(dict.fromkeys(call.object for call in invalid_calls))
    if not set(target_handles) <= set(turn.object_state_target_handles):
        return turn

    object_local_states = tuple(
        item.model_copy(update={"historical_states": ()})
        for item in turn.object_local_states
        if item.object_handle in set(target_handles)
    )
    evidence_handles = {
        handle
        for call in invalid_calls
        for handle in (
            *(handle for item in call.add for handle in item.basis_evidence_handles),
            *(handle for item in call.revise for handle in item.basis_evidence_handles),
            *(handle for item in call.close for handle in item.basis_evidence_handles),
            *(item.evidence_handle for item in call.support),
            *(handle for item in call.keep for handle in item.reconsidered_evidence_handles),
        )
    }
    evidence_handles.update(
        handle
        for item in object_local_states
        for entry in item.entries
        for handle in (
            *entry.supporting_evidence_handles,
            *entry.corroborating_evidence_handles,
        )
    )

    evidence_handles.update(h for c in investigations for h in c.seed_evidence_handles)
    evidence_handles.update(h for c in inquiry_changes for h in c.evidence_handles)
    evidence_handles.update(h for i in active_inquiries for h in i.matching_evidence_handles)
    focus_handles = {h for c in investigations for h in c.focus_objects} | {
        h for i in active_inquiries for h in i.focus_object_handles
    }

    all_evidence = {
        item.handle: item
        for item in (
            *turn.context.visible_evidence,
            *(item for result in turn.search_results for item in result.results.visible_evidence),
        )
    }
    all_sources = {
        item.handle: item
        for item in (
            *turn.context.source_context,
            *(item for result in turn.search_results for item in result.results.source_context),
        )
    }
    all_objects = {
        item.handle: item
        for item in (
            *turn.context.resolved_objects,
            *(item for result in turn.search_results for item in result.results.resolved_objects),
        )
    }
    # Already-issued support for a named diagnostic may correct the attribution. Do not
    # constrain repair to the model's mistaken citations when a valid basis is available.
    diagnostic = " ".join(issue.code for issue in scope.issues)
    implicated = {h for h in all_objects if h.token in diagnostic}
    evidence_handles.update(
        h
        for h, e in all_evidence.items()
        if h in turn.model_evidence_handles
        and (set(e.bound_object_handles) | {e.author_object_handle}) & implicated
    )
    model_evidence = set(turn.model_evidence_handles)
    if not evidence_handles <= model_evidence or not evidence_handles <= set(all_evidence):
        return turn

    if not evidence_handles:
        evidence_handles.update(
            handle
            for handle in turn.context.trigger.evidence_handles
            if handle in model_evidence
            and set(all_evidence[handle].bound_object_handles) & set(target_handles)
        )
    trigger_handles = tuple(
        handle for handle in turn.context.trigger.evidence_handles if handle in evidence_handles
    )
    if not trigger_handles:
        trigger_handles = (turn.context.trigger.evidence_handles[0],)
        evidence_handles.add(trigger_handles[0])

    selected_evidence_handles = tuple(
        handle for handle in turn.model_evidence_handles if handle in evidence_handles
    )
    selected_evidence = tuple(all_evidence[handle] for handle in selected_evidence_handles)
    source_handles = {item.source_handle for item in selected_evidence}
    object_handles = {
        *target_handles,
        *focus_handles,
        *(handle for item in selected_evidence for handle in item.context_object_handles),
        *(
            item.author_object_handle
            for item in selected_evidence
            if item.author_object_handle is not None
        ),
    }
    if not source_handles <= set(all_sources) or not object_handles <= set(all_objects):
        return turn

    context = ContextBundle.model_validate(
        turn.context.model_copy(
            update={
                "trigger": turn.context.trigger.model_copy(
                    update={"evidence_handles": trigger_handles}
                ),
                "resolved_objects": tuple(
                    item for handle, item in all_objects.items() if handle in object_handles
                ),
                "source_context": tuple(
                    item for handle, item in all_sources.items() if handle in source_handles
                ),
                "current_propositions": (),
                "historical_predecessors": (),
                "directly_affected_propositions": (),
                "counterevidence_candidates": tuple(
                    handle
                    for handle in turn.context.counterevidence_candidates
                    if handle in evidence_handles
                ),
                "visible_evidence": selected_evidence,
                "unsettled_reconciliation_coverage": (
                    turn.context.unsettled_reconciliation_coverage.model_copy(
                        update={"pending_target_handles": (), "complete": True}
                    )
                ),
                "retrieval_coverage": turn.context.retrieval_coverage.model_copy(
                    update={
                        "searched_sources": tuple(
                            handle
                            for handle in turn.context.retrieval_coverage.searched_sources
                            if handle in source_handles
                        )
                    }
                ),
                "why_retrieved": tuple(
                    item
                    for item in turn.context.why_retrieved
                    if item.handle in {*object_handles, *source_handles, *evidence_handles}
                ),
                "evidence_candidates": tuple(
                    handle
                    for handle in turn.context.evidence_candidates
                    if handle in evidence_handles
                ),
            }
        ).model_dump(mode="python")
    )
    state_entry_handles = {entry.entry for item in object_local_states for entry in item.entries}
    selected_signal_type_keys = {
        item.signal_type for item in selected_evidence if item.signal_type is not None
    }
    selected_signal_types = tuple(
        item for item in turn.signal_types if item.signal_type in selected_signal_type_keys
    )
    allowed_tools = tuple(
        tool
        for tool in turn.allowed_tools
        if tool not in {SemanticToolName.UPDATE_GOAL, SemanticToolName.LOOKUP_GOALS}
        and (tool != SemanticToolName.UPDATE_OBJECT_STATE or target_handles)
        and (
            tool
            not in {
                SemanticToolName.CONTINUE_INVESTIGATION,
                SemanticToolName.RESOLVE_INVESTIGATION,
                SemanticToolName.REJECT_INVESTIGATION,
            }
            or active_inquiries
        )
    )
    compact = turn.model_copy(
        update={
            "allowed_tools": allowed_tools,
            "repair_scope": scope.model_copy(update={"allowed_replacement_tools": allowed_tools}),
            "context": context,
            "model_evidence_handles": selected_evidence_handles,
            "signal_type_catalog_version": (
                turn.signal_type_catalog_version if selected_signal_types else None
            ),
            "signal_types": selected_signal_types,
            "prior_searches": (),
            "search_results": (),
            "object_local_states": object_local_states,
            "activated_investigations": active_inquiries,
            "object_state_target_handles": target_handles,
            "company_state_fallback_handle": (
                turn.company_state_fallback_handle
                if turn.company_state_fallback_handle in target_handles
                else None
            ),
            "required_state_review_entry_handles": tuple(
                handle
                for handle in turn.required_state_review_entry_handles
                if handle in state_entry_handles
            ),
        }
    )
    return SemanticTurnRequest.model_validate(
        {**compact.model_dump(mode="python"), "protocol_version": compact.protocol_version}
    )


def _repair_needed(
    calls: tuple[SemanticCall, ...],
    ordinals: tuple[int, ...],
    code: str,
    allowed_tools: tuple[SemanticToolName, ...],
) -> _SemanticRepairNeeded:
    ordered = tuple(sorted(set(ordinals)))
    if not ordered or any(ordinal < 1 or ordinal > len(calls) for ordinal in ordered):
        raise ValueError("semantic repair scope is outside the call set")
    invalid = tuple(calls[ordinal - 1] for ordinal in ordered)
    frozen = tuple(
        FrozenSemanticCall(
            ordinal=ordinal,
            tool=SemanticToolName(call.tool),
            call_digest=digest(call),
        )
        for ordinal, call in enumerate(calls, start=1)
        if ordinal not in set(ordered)
    )
    terminal_tools = {
        SemanticToolName.NO_CHANGE,
        SemanticToolName.ABSTAIN,
        SemanticToolName.ANSWER,
    }
    allowed = tuple(
        tool
        for tool in allowed_tools
        if not frozen or tool not in terminal_tools or tool == SemanticToolName.ABSTAIN
    )
    if not allowed:
        raise ValueError("semantic repair has no legal replacement capability")
    if code == "answer_state_support_incomplete":
        allowed = (SemanticToolName.ANSWER,)
    error_code = f"semantic_repair[{','.join(str(item) for item in ordered)}]|{code}"
    pending = _PendingRepair(
        original_calls=calls,
        scope=SemanticRepairScope(
            original_ordinals=ordered,
            invalid_calls=invalid,
            issues=(SemanticIssue(code=code),),
            frozen_siblings=frozen,
            allowed_replacement_tools=allowed,
        ),
        error_code=error_code,
    )
    if _requires_constrained_investigation_reference_repair(pending):
        pending = _PendingRepair(
            original_calls=pending.original_calls,
            scope=pending.scope.model_copy(
                update={
                    "allowed_replacement_tools": tuple(
                        dict.fromkeys(SemanticToolName(call.tool) for call in invalid)
                    )
                }
            ),
            error_code=pending.error_code,
        )
    return _SemanticRepairNeeded(pending)


def _repair_needed_for_issues(
    calls: tuple[SemanticCall, ...],
    issues: list[tuple[int, str]],
    allowed_tools: tuple[SemanticToolName, ...],
) -> _SemanticRepairNeeded:
    """Request one local repair for every independently invalid sibling call."""

    by_ordinal: dict[int, list[str]] = {}
    for ordinal, code in issues:
        by_ordinal.setdefault(ordinal, []).append(code)
    detail = ",".join(
        f"call_{ordinal}:{'|'.join(dict.fromkeys(by_ordinal[ordinal]))}"
        for ordinal in sorted(by_ordinal)
    )
    return _repair_needed(calls, tuple(sorted(by_ordinal)), detail, allowed_tools)


def _pending_from_error(
    calls: tuple[SemanticCall, ...],
    error_code: str,
    allowed_tools: tuple[SemanticToolName, ...],
) -> _PendingRepair:
    if not error_code.startswith("semantic_repair[") or "]|" not in error_code:
        raise ValueError("attempt error is not a semantic repair receipt")
    ordinal_text, code = error_code.removeprefix("semantic_repair[").split("]|", 1)
    ordinals = tuple(int(item) for item in ordinal_text.split(",") if item)
    return _repair_needed(calls, ordinals, code, allowed_tools).pending


def _rejected_noncanonical_calls(
    pending: _PendingRepair,
) -> tuple[RejectedNoncanonicalCall, ...] | None:
    noncanonical = (
        InvestigateCall,
        ContinueInvestigationCall,
        ResolveInvestigationCall,
        RejectInvestigationCall,
    )
    if not all(isinstance(call, noncanonical) for call in pending.scope.invalid_calls):
        return None
    detail = pending.scope.issues[0].code
    pieces = detail.split(",call_")
    scoped = (pieces[0], *(f"call_{piece}" for piece in pieces[1:]))
    by_ordinal: dict[int, str] = {}
    for piece in scoped:
        label, separator, code = piece.partition(":")
        if not separator or not label.startswith("call_"):
            continue
        ordinal_text = label.removeprefix("call_")
        if ordinal_text.isdigit():
            by_ordinal[int(ordinal_text)] = code
    return tuple(
        RejectedNoncanonicalCall(
            ordinal=ordinal,
            tool=SemanticToolName(call.tool),
            error_code=by_ordinal.get(ordinal, detail),
            call_digest=digest(call),
        )
        for ordinal, call in zip(
            pending.scope.original_ordinals,
            pending.scope.invalid_calls,
            strict=True,
        )
    )


def _contained_noncanonical_calls(
    pending: _PendingRepair,
) -> tuple[tuple[SemanticCall, ...], tuple[RejectedNoncanonicalCall, ...]] | None:
    rejected = _rejected_noncanonical_calls(pending)
    if rejected is None:
        return None
    invalid = set(pending.scope.original_ordinals)
    kept = tuple(
        call
        for ordinal, call in enumerate(pending.original_calls, start=1)
        if ordinal not in invalid
    )
    if not kept:
        return None
    return kept, rejected


def _recombine_repair(
    pending: _PendingRepair,
    replacements: tuple[SemanticCall, ...],
    *,
    trigger_evidence_handles: tuple[RunHandle, ...] = (),
) -> tuple[SemanticCall, ...]:
    if len(replacements) == 1 and isinstance(replacements[0], AbstainCall):
        if SemanticToolName.ABSTAIN not in pending.scope.allowed_replacement_tools:
            raise _StructuralResponse("repair_tool_outside_scope")
        # Abort the entire uncommitted proposal, including otherwise valid siblings.
        return replacements
    if not _requires_constrained_object_state_reference_repair(pending):
        _validate_repair_additions(pending, replacements)
        _validate_repair_change_dispositions(pending, replacements, trigger_evidence_handles)
    if pending.scope.issues[0].code == "answer_state_support_incomplete":
        original = pending.scope.invalid_calls[0]
        if (
            not isinstance(original, AnswerCall)
            or len(replacements) != 1
            or not isinstance(replacements[0], AnswerCall)
        ):
            raise _StructuralResponse("answer_citation_repair_changed_content")
        replacement = replacements[0]
        if (
            len(original.segments) != len(replacement.segments)
            or original.coverage_statement != replacement.coverage_statement
        ):
            raise _StructuralResponse("answer_citation_repair_changed_content")
        for prior, revised in zip(original.segments, replacement.segments, strict=True):
            if (
                prior.text != revised.text
                or prior.factual != revised.factual
                or prior.state_entry_version_ids != revised.state_entry_version_ids
                or not set(prior.citation_handles) <= set(revised.citation_handles)
            ):
                raise _StructuralResponse("answer_citation_repair_changed_content")
    allowed = set(pending.scope.allowed_replacement_tools)
    if any(SemanticToolName(call.tool) not in allowed for call in replacements):
        raise _StructuralResponse("repair_tool_outside_scope")
    if _requires_constrained_state_extension(pending):
        _validate_constrained_state_extension_repair(pending, replacements)
        replacements_by_ordinal = dict(
            zip(pending.scope.original_ordinals, replacements, strict=True)
        )
        return tuple(
            replacements_by_ordinal.get(ordinal, call)
            for ordinal, call in enumerate(pending.original_calls, start=1)
        )
    if _requires_constrained_state_synthesis_repair(pending):
        _validate_constrained_state_synthesis_repair(pending, replacements)
        replacements_by_ordinal = dict(
            zip(pending.scope.original_ordinals, replacements, strict=True)
        )
        return tuple(
            replacements_by_ordinal.get(ordinal, call)
            for ordinal, call in enumerate(pending.original_calls, start=1)
        )
    if _requires_constrained_object_state_reference_repair(pending):
        _validate_constrained_object_state_reference_repair(pending, replacements)
        _validate_repair_additions(pending, replacements)
    if _requires_constrained_investigation_reference_repair(pending):
        _validate_constrained_investigation_reference_repair(pending, replacements)
    invalid = set(pending.scope.original_ordinals)
    insertion = min(invalid)
    combined: list[SemanticCall] = []
    for ordinal, call in enumerate(pending.original_calls, start=1):
        if ordinal == insertion:
            combined.extend(replacements)
        if ordinal not in invalid:
            combined.append(call)
    return SemanticTurnResponse(calls=tuple(combined)).calls


def _validate_repair_additions(
    pending: _PendingRepair, replacements: tuple[SemanticCall, ...]
) -> None:
    originals = {
        (call.object, item.dimension): item
        for call in pending.scope.invalid_calls
        if isinstance(call, UpdateObjectStateCall)
        for item in call.add
    }
    additions = {
        (call.object, item.dimension): item
        for call in replacements
        if isinstance(call, UpdateObjectStateCall)
        for item in call.add
    }
    withdrawals = [
        (call.object, item.dimension)
        for call in replacements
        if isinstance(call, UpdateObjectStateCall)
        for item in call.withdraw_add
    ]
    if (
        len(withdrawals) != len(set(withdrawals))
        or set(withdrawals) - originals.keys()
        or set(withdrawals) & additions.keys()
    ):
        raise _StructuralResponse("repair_add_withdrawal_invalid")
    if originals.keys() - additions.keys() - set(withdrawals):
        raise _StructuralResponse("repair_add_unaccounted")
    for ordinal, prior in zip(
        pending.scope.original_ordinals, pending.scope.invalid_calls, strict=True
    ):
        match = re.search(
            rf"(?:^|,)call_{ordinal}:(?:object_state_entry_basis_not_bound_to_target|"
            r"object_state_entry_grounding_failed)"
            r"\[(add_\d+(?::[a-z_]+)?(?:,add_\d+(?::[a-z_]+)?)*)\](?=,call_|$)",
            pending.scope.issues[0].code,
        )
        missing_trigger = re.search(
            rf"(?:^|,)call_{ordinal}:object_state_target_not_bound_to_trigger(?=,call_|$)",
            pending.scope.issues[0].code,
        )
        if not isinstance(prior, UpdateObjectStateCall) or (match is None and not missing_trigger):
            continue
        invalid = (
            set(range(1, len(prior.add) + 1))
            if missing_trigger
            else {
                int(token.split(":", 1)[0].removeprefix("add_"))
                for token in (match[1].split(",") if match is not None else ())
            }
        )
        siblings = [
            c
            for c in replacements
            if isinstance(c, UpdateObjectStateCall) and c.object == prior.object
        ]
        if len(siblings) != 1:
            raise _StructuralResponse("repair_unaffected_operations_changed")
        replacement = siblings[0]
        for operation in ("revise", "close", "support", "keep"):
            if getattr(prior, operation) != getattr(replacement, operation):
                raise _StructuralResponse("repair_unaffected_operations_changed")
        expected_dimensions = [
            item.dimension
            for item in prior.add
            if (prior.object, item.dimension) not in withdrawals
        ]
        if [item.dimension for item in replacement.add] != expected_dimensions:
            raise _StructuralResponse("repair_unaffected_operations_changed")
        for index, item in enumerate(prior.add, start=1):
            if index not in invalid and additions.get((prior.object, item.dimension)) != item:
                raise _StructuralResponse("repair_unaffected_operations_changed")


def _validate_repair_change_dispositions(
    pending: _PendingRepair,
    replacements: tuple[SemanticCall, ...],
    trigger_evidence_handles: tuple[RunHandle, ...],
) -> None:
    """Keep proposed changes accountable without forcing the original judgment to survive."""
    obligations = {
        (call.object, entry)
        for call in pending.scope.invalid_calls
        if isinstance(call, UpdateObjectStateCall)
        for entry in (
            *tuple(item.entry for item in call.revise),
            *tuple(item.entry for item in call.close),
        )
    }
    resolved = {
        (call.object, entry)
        for call in replacements
        if isinstance(call, UpdateObjectStateCall)
        for entry in (
            *tuple(item.entry for item in call.revise),
            *tuple(item.entry for item in call.close),
        )
    }
    assessed = {
        (call.object, item.entry)
        for call in replacements
        if isinstance(call, UpdateObjectStateCall)
        for item in call.keep
        if set(item.reconsidered_evidence_handles) & set(trigger_evidence_handles)
    }
    # SUPPORT already carries a current-trigger Evidence handle and an explanation,
    # and admission checks that receipt before adding corroboration.
    assessed.update(
        (call.object, item.entry)
        for call in replacements
        if isinstance(call, UpdateObjectStateCall)
        for item in call.support
    )
    if obligations - resolved - assessed:
        raise _StructuralResponse("repair_state_change_unresolved")


def _requires_constrained_state_extension(pending: _PendingRepair) -> bool:
    diagnostics = _scoped_repair_diagnostics(pending)
    return bool(diagnostics) and all(
        diagnostic.startswith("object_state_revision_requires_extend[")
        for code in diagnostics
        for diagnostic in code.split("|")
    )


def _requires_constrained_state_synthesis_repair(pending: _PendingRepair) -> bool:
    diagnostics = tuple(
        diagnostic for code in _scoped_repair_diagnostics(pending) for diagnostic in code.split("|")
    )
    expected = "object_state_synthesis_requires_independent_sources"
    return (
        bool(diagnostics)
        and bool(pending.scope.invalid_calls)
        and all(isinstance(call, UpdateObjectStateCall) for call in pending.scope.invalid_calls)
        and all(
            diagnostic == expected
            or (
                len(diagnostic) >= len("object_state_synthesis_requires_")
                and expected.startswith(diagnostic)
            )
            for diagnostic in diagnostics
        )
    )


def _requires_constrained_object_state_reference_repair(pending: _PendingRepair) -> bool:
    diagnostics = _scoped_repair_diagnostics(pending)
    return (
        bool(diagnostics)
        and bool(pending.scope.invalid_calls)
        and all(isinstance(call, UpdateObjectStateCall) for call in pending.scope.invalid_calls)
        and all(
            diagnostic.startswith("unresolved_reference[")
            for code in diagnostics
            for diagnostic in code.split("|")
        )
    )


def _requires_constrained_investigation_reference_repair(pending: _PendingRepair) -> bool:
    diagnostics = _scoped_repair_diagnostics(pending)
    return (
        bool(diagnostics)
        and bool(pending.scope.invalid_calls)
        and all(isinstance(call, InvestigateCall) for call in pending.scope.invalid_calls)
        and all(
            diagnostic.startswith(
                ("unresolved_reference[", "citation_admission_failed[investigation ")
            )
            for code in diagnostics
            for diagnostic in code.split("|")
        )
    )


def _scoped_repair_diagnostics(pending: _PendingRepair) -> tuple[str, ...]:
    detail = pending.scope.issues[0].code
    pieces = detail.split(",call_")
    scoped = (pieces[0], *(f"call_{piece}" for piece in pieces[1:]))
    diagnostics: list[str] = []
    for piece in scoped:
        _, separator, code = piece.partition(":")
        diagnostics.append(code if separator else piece)
    return tuple(diagnostics)


def _validate_constrained_object_state_reference_repair(
    pending: _PendingRepair,
    replacements: tuple[SemanticCall, ...],
) -> None:
    """Permit reference repair to rewrite prose without changing accepted State intent."""

    if len(replacements) != len(pending.scope.invalid_calls):
        raise _StructuralResponse("state_reference_repair_changed_call_count")
    for original, replacement in zip(
        pending.scope.invalid_calls,
        replacements,
        strict=True,
    ):
        if not isinstance(original, UpdateObjectStateCall) or not isinstance(
            replacement, UpdateObjectStateCall
        ):
            raise _StructuralResponse("state_reference_repair_changed_tool")
        if _object_state_reference_repair_shape(original) != _object_state_reference_repair_shape(
            replacement
        ):
            raise _StructuralResponse("state_reference_repair_changed_frozen_semantics")


def _validate_constrained_state_synthesis_repair(
    pending: _PendingRepair,
    replacements: tuple[SemanticCall, ...],
) -> None:
    """Permit a synthesis downgrade without changing the proposed State mutation topology."""

    if len(replacements) != len(pending.scope.invalid_calls):
        raise _StructuralResponse("state_synthesis_repair_changed_call_count")
    for original, replacement in zip(
        pending.scope.invalid_calls,
        replacements,
        strict=True,
    ):
        if not isinstance(original, UpdateObjectStateCall) or not isinstance(
            replacement, UpdateObjectStateCall
        ):
            raise _StructuralResponse("state_synthesis_repair_changed_tool")
        if (
            original.object != replacement.object
            or original.keep != replacement.keep
            or original.close != replacement.close
            or original.support != replacement.support
            or len(original.add) != len(replacement.add)
            or len(original.revise) != len(replacement.revise)
        ):
            raise _StructuralResponse("state_synthesis_repair_changed_frozen_semantics")
        for before_add, after_add in zip(original.add, replacement.add, strict=True):
            _validate_synthesis_operation_repair(before_add, after_add)
        for before_revision, after_revision in zip(
            original.revise,
            replacement.revise,
            strict=True,
        ):
            _validate_synthesis_operation_repair(before_revision, after_revision)


def _validate_synthesis_operation_repair(
    before: StateEntryAdd | StateEntryRevision,
    after: StateEntryAdd | StateEntryRevision,
) -> None:
    if type(before) is not type(after):
        raise _StructuralResponse("state_synthesis_repair_changed_frozen_semantics")
    if before.epistemic_form != StateEntryEpistemicForm.QUALIFIED_SYNTHESIS:
        if before != after:
            raise _StructuralResponse("state_synthesis_repair_changed_frozen_semantics")
        return
    if after.epistemic_form != StateEntryEpistemicForm.ATTRIBUTED_REPORT:
        raise _StructuralResponse("state_synthesis_repair_requires_attributed_report")
    if (
        before.model_copy(
            update={
                "statement": after.statement,
                "epistemic_form": after.epistemic_form,
            }
        )
        != after
    ):
        raise _StructuralResponse("state_synthesis_repair_changed_frozen_semantics")


def _validate_constrained_investigation_reference_repair(
    pending: _PendingRepair,
    replacements: tuple[SemanticCall, ...],
) -> None:
    """Permit Investigation reference repair to rewrite prose without changing its identity."""

    if len(replacements) != len(pending.scope.invalid_calls):
        raise _StructuralResponse("investigation_reference_repair_changed_call_count")
    for original, replacement in zip(
        pending.scope.invalid_calls,
        replacements,
        strict=True,
    ):
        if not isinstance(original, InvestigateCall) or not isinstance(
            replacement, InvestigateCall
        ):
            raise _StructuralResponse("investigation_reference_repair_changed_tool")
        if (
            original.focus_objects,
            original.seed_evidence_handles,
        ) != (
            replacement.focus_objects,
            replacement.seed_evidence_handles,
        ):
            raise _StructuralResponse("investigation_reference_repair_changed_frozen_semantics")


def _object_state_reference_repair_shape(call: UpdateObjectStateCall) -> tuple[object, ...]:
    return (
        call.object,
        tuple((item.lifecycle, item.dimension, item.basis_evidence_handles) for item in call.add),
        tuple((item.entry, item.support_mode, item.basis_evidence_handles) for item in call.revise),
        tuple((item.entry, item.disposition, item.basis_evidence_handles) for item in call.close),
        call.support,
    )


def _validate_constrained_state_extension_repair(
    pending: _PendingRepair,
    replacements: tuple[SemanticCall, ...],
) -> None:
    """Freeze semantics when repair may only align predecessor support with existing prose."""

    if (
        len(replacements) == 1
        and isinstance(replacements[0], UpdateObjectStateCall)
        and len(pending.scope.invalid_calls) == 1
        and isinstance(pending.scope.invalid_calls[0], UpdateObjectStateCall)
        and not pending.scope.frozen_siblings
    ):
        original = pending.scope.invalid_calls[0]
        replacement = replacements[0]
        expected_keeps = {
            *(item.entry for item in original.keep),
            *(item.entry for item in original.revise),
        }
        if (
            replacement.object == original.object
            and not any(
                (
                    replacement.add,
                    replacement.revise,
                    replacement.close,
                    replacement.support,
                )
            )
            and {item.entry for item in replacement.keep} == expected_keeps
        ):
            return
    if len(replacements) != len(pending.scope.invalid_calls):
        raise _StructuralResponse("state_extension_repair_changed_call_count")

    for original_call, replacement_call in zip(
        pending.scope.invalid_calls,
        replacements,
        strict=True,
    ):
        if not isinstance(original_call, UpdateObjectStateCall) or not isinstance(
            replacement_call, UpdateObjectStateCall
        ):
            raise _StructuralResponse("state_extension_repair_changed_tool")
        if original_call.model_copy(update={"revise": replacement_call.revise}) != replacement_call:
            raise _StructuralResponse("state_extension_repair_changed_frozen_semantics")
        if len(original_call.revise) != len(replacement_call.revise):
            raise _StructuralResponse("state_extension_repair_changed_frozen_semantics")
        changed_modes = 0
        for before, after in zip(
            original_call.revise,
            replacement_call.revise,
            strict=True,
        ):
            if before == after:
                continue
            if (
                before.support_mode != ObjectLocalStateRevisionSupportMode.REPLACE
                or after
                != before.model_copy(
                    update={"support_mode": ObjectLocalStateRevisionSupportMode.EXTEND}
                )
            ):
                raise _StructuralResponse("state_extension_repair_changed_frozen_semantics")
            changed_modes += 1
        if changed_modes != 1:
            raise _StructuralResponse("state_extension_repair_requires_one_mode_change")


def _memory_conflict_scope(
    parts: list[tuple[int, BoundMemoryRequest]],
) -> tuple[int, ...]:
    groups: dict[tuple[str, object], list[int]] = {}
    for ordinal, part in parts:
        edit: MemoryEdit = part.batch.edits[0]
        if isinstance(edit, Remember):
            key: tuple[str, object] = (
                "remember",
                (" ".join(edit.meaning.casefold().split()), frozenset(edit.object_ids)),
            )
        else:
            key = ("target", edit.target)
        groups.setdefault(key, []).append(ordinal)
    conflict = tuple(
        ordinal for ordinals in groups.values() if len(ordinals) > 1 for ordinal in ordinals
    )
    return tuple(sorted(conflict or tuple(ordinal for ordinal, _ in parts)))


def _protocol_error_code(issues: tuple[str, ...]) -> str:
    return "protocol_schema_invalid[" + ";".join(issues) + "]"


def _decode_protocol_issues(error_code: str) -> tuple[ProtocolIssue, ...]:
    if not error_code.startswith("protocol_schema_invalid[") or not error_code.endswith("]"):
        raise ValueError("attempt error is not a protocol correction receipt")
    payload = error_code.removeprefix("protocol_schema_invalid[")[:-1]
    return tuple(ProtocolIssue(code=item) for item in payload.split(";") if item)


def _search_progress_fingerprint(result: SearchResultBundle) -> str:
    """Fingerprint only model-visible semantic and coverage progress, not query wording."""

    context = result.results
    return digest(
        {
            "merged_handles": sorted(
                {
                    *(str(item.handle) for item in context.visible_evidence),
                    *(str(item.handle) for item in context.resolved_objects),
                    *(str(item.handle) for item in context.source_context),
                    *(str(item.handle) for item in context.propositions),
                    *(str(item) for item in context.evidence_candidates),
                    *(str(item) for item in context.counterevidence_candidates),
                }
            ),
            "information_needs": [
                {
                    "ordinal": item.ordinal,
                    "relevant_handles": sorted(str(handle) for handle in item.relevant_handles),
                    "programs_attempted": item.coverage.programs_attempted,
                    "unavailable_pathways": sorted(item.coverage.unavailable_pathways),
                    "omissions": sorted(item.coverage.omissions),
                    "truncated": item.coverage.truncated,
                }
                for item in result.information_needs
            ],
            "searched_sources": sorted(str(handle) for handle in result.searched_sources),
            "omissions": sorted(result.coverage_limitations.omissions),
            "truncated": (
                result.coverage_limitations.truncated or result.budget_consumed.truncated
            ),
        }
    )


def _answer_search_coverage(
    searches: list[SearchResultBundle],
    context: ContextBundle | None = None,
) -> AnswerSearchCoverage:
    """Collapse only access-safe trusted Search limitations into the terminal receipt."""

    unavailable = tuple(
        dict.fromkeys(
            pathway
            for result in searches
            for need in result.information_needs
            for pathway in need.coverage.unavailable_pathways
        )
    )
    omissions = tuple(
        dict.fromkeys(
            (
                *(
                    omission
                    for result in searches
                    for omission in result.coverage_limitations.omissions
                ),
                *(
                    omission
                    for result in searches
                    for need in result.information_needs
                    for omission in need.coverage.omissions
                ),
            )
        )
    )
    state_omissions = (
        ()
        if context is None
        else tuple(
            item
            for item in context.retrieval_coverage.omissions
            if item.startswith("State discovery:")
        )
    )
    omissions = tuple(dict.fromkeys((*omissions, *state_omissions)))
    truncated = bool(state_omissions) or any(
        result.coverage_limitations.truncated
        or result.budget_consumed.truncated
        or any(need.coverage.truncated for need in result.information_needs)
        for result in searches
    )
    return AnswerSearchCoverage(
        had_visible_matches=any(result.result_count > 0 for result in searches),
        unavailable_pathways=unavailable,
        omissions=omissions,
        truncated=truncated,
    )


def _mutable_handles(
    request: SemanticRunRequest,
) -> tuple[RunHandle, ...]:
    if request.mode != RunMode.RECONCILE:
        return ()
    allowed = {
        item.handle for item in request.context.directly_affected_propositions if item.is_current
    }
    return tuple(sorted(allowed, key=str))


def _corroboration_handles(
    request: SemanticRunRequest,
    state: _ExecutionState,
) -> tuple[RunHandle, ...]:
    if request.mode == RunMode.QUESTION:
        return ()
    propositions = _context_propositions(request, state)
    return tuple(
        sorted(
            (handle for handle, item in propositions.items() if item.is_current),
            key=str,
        )
    )


def _admission_context(
    request: SemanticRunRequest,
    state: _ExecutionState,
    model_evidence_handles: tuple[RunHandle, ...],
) -> AdmissionContext:
    evidence_ids = {item.handle: item.evidence_id for item in state.exposure.evidence}
    model_evidence = set(model_evidence_handles)
    object_ids = {item.handle: item.object_id for item in state.exposure.objects}
    context_objects = {item.handle: item for item in state.context.resolved_objects}
    for result in state.searches:
        for item in result.results.resolved_objects:
            existing = context_objects.get(item.handle)
            if existing is not None and existing != item:
                raise ValueError("one handle exposed conflicting Object context")
            context_objects[item.handle] = item
    exposed_propositions = {item.handle: item for item in state.exposure.propositions}
    context_propositions = _context_propositions(request, state)
    issued_propositions = []
    for handle, exposed in exposed_propositions.items():
        context = context_propositions[handle]
        issued_propositions.append(
            IssuedProposition(
                handle=handle,
                proposition_id=exposed.proposition_id,
                proposition_version=exposed.proposition_version,
                meaning=context.meaning,
                object_ids=tuple(
                    sorted((object_ids[item] for item in context.object_handles), key=str)
                ),
                basis_evidence_ids=tuple(
                    sorted(
                        (evidence_ids[item] for item in context.basis_evidence_handles),
                        key=str,
                    )
                ),
                is_current=context.is_current,
            )
        )
    issued_objects = [
        IssuedObject(
            handle=item.handle,
            object_id=item.object_id,
            kind=ObjectKind(context_objects[item.handle].kind),
            canonical_name=context_objects[item.handle].canonical_name,
        )
        for item in state.exposure.objects
    ]
    issued_object_ids = {item.object_id for item in issued_objects}
    if state.object_state_snapshot is not None:
        for target in state.object_state_snapshot.targets:
            if target.object_id in issued_object_ids:
                continue
            if target.object_kind is None:
                raise ValueError("Object-state target kind is unavailable")
            issued_objects.append(
                IssuedObject(
                    handle=make_run_handle(
                        request.tenant_id,
                        request.context.snapshot,
                        HandleKind.OBJECT,
                        str(target.object_id),
                    ),
                    object_id=target.object_id,
                    kind=target.object_kind,
                    canonical_name=target.canonical_name,
                )
            )
            issued_object_ids.add(target.object_id)
        for state_object in state.object_state_snapshot.context_objects:
            if state_object.object_id in issued_object_ids:
                continue
            issued_objects.append(
                IssuedObject(
                    handle=make_run_handle(
                        request.tenant_id,
                        request.context.snapshot,
                        HandleKind.OBJECT,
                        str(state_object.object_id),
                    ),
                    object_id=state_object.object_id,
                    kind=state_object.object_kind,
                    canonical_name=state_object.canonical_name,
                )
            )
            issued_object_ids.add(state_object.object_id)
    return AdmissionContext(
        tenant_id=request.tenant_id,
        semantic_run_id=request.semantic_run_id,
        principal=request.principal,
        object_registry_version=state.exposure.snapshot.object_cutoff_version,
        current_binding_ids=state.exposure.current_binding_ids,
        company_state_owner_object_id=(
            request.config.company_state_owner_object_id
            if RunCapability.OBJECT_STATE in request.capabilities
            else None
        ),
        evidence=tuple(
            IssuedEvidence(
                handle=item.handle,
                evidence_id=item.evidence_id,
                bound_object_ids=item.bound_object_ids,
                author_object_id=item.author_object_id,
                identity_support_evidence_ids=item.identity_support_evidence_ids,
                uncertain_references=tuple(
                    reference
                    for evidence in state.context.visible_evidence
                    if evidence.handle == item.handle
                    for reference in evidence.references
                    if reference.resolution_kind in {"ambiguous", "unresolved"}
                ),
            )
            for item in state.exposure.evidence
            if item.handle in model_evidence
        ),
        objects=tuple(issued_objects),
        propositions=tuple(sorted(issued_propositions, key=lambda item: str(item.handle))),
        trigger_evidence_handles=request.context.trigger.evidence_handles,
        mutable_proposition_handles=_mutable_handles(request),
        corroboration_proposition_handles=_corroboration_handles(request, state),
    )


def _validate_bound_batch_budget(
    batch: MemoryEditBatch,
    config: SemanticExecutionConfig,
) -> None:
    total_references = 0
    for edit in batch.edits:
        if isinstance(edit, (Remember, Replace)):
            references = edit.basis_evidence_ids
            if len(references) > config.max_basis_evidence_per_action:
                raise _StructuralResponse("finalization_action_evidence_budget_exhausted")
        elif isinstance(edit, Support):
            references = edit.corroborating_evidence_ids
        elif isinstance(edit, Retire):
            references = edit.reason_evidence_ids
        else:  # pragma: no cover - the discriminated MemoryEdit union is exhaustive
            raise TypeError(f"unsupported Memory edit {type(edit)!r}")
        total_references += len(references)
    if total_references > config.max_evidence_references_per_finalization:
        raise _StructuralResponse("finalization_evidence_budget_exhausted")


def _batch_evidence_ids(batch: MemoryEditBatch) -> frozenset[EvidenceId]:
    evidence_ids: set[EvidenceId] = set()
    for edit in batch.edits:
        if isinstance(edit, (Remember, Replace)):
            evidence_ids.update(edit.basis_evidence_ids)
        elif isinstance(edit, Support):
            evidence_ids.update(edit.corroborating_evidence_ids)
        elif isinstance(edit, Retire):
            evidence_ids.update(edit.reason_evidence_ids)
    return frozenset(evidence_ids)


def _trigger_accounting(
    request: SemanticRunRequest,
    state: _ExecutionState,
    *,
    contributed_evidence_ids: frozenset[EvidenceId] = frozenset(),
    investigation_evidence_ids: frozenset[EvidenceId] = frozenset(),
    abstained: bool = False,
    unresolved: bool = False,
) -> tuple[TriggerAccounting, ...]:
    evidence_by_handle = {item.handle: item.evidence_id for item in state.exposure.evidence}
    result = []
    for handle in request.context.trigger.evidence_handles:
        evidence_id = evidence_by_handle[handle]
        if abstained:
            disposition = TriggerSemanticDisposition.ABSTAINED
        elif evidence_id in contributed_evidence_ids:
            disposition = TriggerSemanticDisposition.CONTRIBUTED
        elif evidence_id in investigation_evidence_ids:
            disposition = TriggerSemanticDisposition.CONTRIBUTED_TO_INVESTIGATION
        elif unresolved or (
            state.goal_disposition is not None and state.goal_disposition.rejection is not None
        ):
            disposition = TriggerSemanticDisposition.UNRESOLVED
        else:
            disposition = TriggerSemanticDisposition.NO_CHANGE
        result.append(TriggerAccounting(evidence_id=evidence_id, disposition=disposition))
    return tuple(result)


class _HandledRecord(Protocol):
    handle: RunHandle


def _merge_records[Record: _HandledRecord](
    items: tuple[Record, ...], additions: tuple[Record, ...]
) -> tuple[Record, ...]:
    by_handle = {item.handle: item for item in items}
    for item in additions:
        existing = by_handle.get(item.handle)
        if existing is not None and existing != item:
            raise ValueError("one issued handle resolved to conflicting canonical records")
        by_handle[item.handle] = item
    return tuple(by_handle[handle] for handle in sorted(by_handle, key=str))


def _same_exposed_evidence(expected: ExposedEvidence | None, current: ExposedEvidence) -> bool:
    """Decode immutable receipts predating explicit identity support, after fresh authorization.

    Older receipts did not record these proofs. Their unchanged source/identity mapping must
    still pass the current resolver; do not rewrite or claim to repair their historical closure.
    Newly recorded proof dependencies remain exact.
    """
    return expected == current or (
        expected is not None
        and not expected.identity_support_evidence_ids
        and expected == current.model_copy(update={"identity_support_evidence_ids": ()})
    )


def _merge_exposed_evidence(
    items: tuple[ExposedEvidence, ...],
    additions: tuple[ExposedEvidence, ...],
) -> tuple[ExposedEvidence, ...]:
    """Merge one Evidence's exposure-local visible binding subsets monotonically."""

    by_handle = {item.handle: item for item in items}
    for item in additions:
        existing = by_handle.get(item.handle)
        if existing is not None:
            if existing.evidence_id != item.evidence_id:
                raise ValueError("one issued handle resolved to conflicting canonical records")
            item = existing.model_copy(
                update={
                    "bound_object_ids": tuple(
                        sorted(
                            {*existing.bound_object_ids, *item.bound_object_ids},
                            key=str,
                        )
                    ),
                    "identity_support_evidence_ids": tuple(
                        sorted(
                            {
                                *existing.identity_support_evidence_ids,
                                *item.identity_support_evidence_ids,
                            },
                            key=str,
                        )
                    ),
                }
            )
        by_handle[item.handle] = item
    return tuple(by_handle[handle] for handle in sorted(by_handle, key=str))


def _merge_exposure(first: CanonicalExposure, second: CanonicalExposure) -> CanonicalExposure:
    if first.snapshot != second.snapshot:
        raise ValueError("cannot merge canonical exposure across Retrieval snapshots")
    return CanonicalExposure(
        snapshot=first.snapshot,
        evidence=_merge_exposed_evidence(first.evidence, second.evidence),
        objects=_merge_records(first.objects, second.objects),
        propositions=_merge_records(first.propositions, second.propositions),
        current_binding_ids=tuple(
            sorted({*first.current_binding_ids, *second.current_binding_ids})
        ),
    )


def _validation_error_code(code: str, error: Exception) -> str:
    """Keep repair reasons in the journaled code, including after interrupted replay.

    Pydantic's default string includes rejected input; report only field paths and
    validation messages. Normalize the existing repair-code separators, not the facts.
    """
    if isinstance(error, ValidationError):
        detail = " / ".join(
            f"{'.'.join(map(str, issue['loc'])) or 'value'}: {issue['msg']}"
            for issue in error.errors(include_input=False, include_url=False, include_context=False)
        )
    else:
        detail = str(error)
    detail = " ".join(detail.replace(";", ",").replace("|", "/").split())
    detail = detail.replace(",call_", ", call_")
    return f"{code}[{detail or type(error).__name__}]"


def _admission_error_code(error: SemanticAdmissionError) -> str:
    if isinstance(error, StateLanguageAdmissionErrors):
        return "|".join(_admission_error_code(item) for item in error.errors)
    if isinstance(error, ReferenceAdmissionError):
        return f"unresolved_reference[{','.join(error.spans)}]"
    if isinstance(error, LifecycleAuthorityAdmissionError):
        return f"lifecycle_target_not_authorized[{error.target_token}]"
    if isinstance(error, EquivalentCurrentPropositionAdmissionError):
        return f"equivalent_current_proposition[{','.join(error.target_tokens)}]"
    if isinstance(error, TargetAdmissionError):
        return f"historical_target_not_mutable[{error.target_token}]"
    if isinstance(error, GroundingAdmissionError):
        suffix = "" if not error.spans else f"[{','.join(error.spans)}]"
        return f"{error.code}{suffix}"
    code = {
        "CitationAdmissionError": "citation_admission_failed",
        "HandleAdmissionError": "handle_admission_failed",
    }.get(type(error).__name__, "semantic_admission_failed")
    return _validation_error_code(code, error)


def _inline_search_protocol(request: SemanticRunRequest) -> bool:
    return (
        _state_only_request(request)
        and request.config.prompt_version == INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION
        and request.config.protocol_version == INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION
    )


def _inline_search_tool_result_digest(
    search: SemanticSearchResult,
    remaining_search_rounds: int,
    request_digest: str,
    result_digest: str,
) -> str:
    return digest(
        {
            "search": search.model_dump(mode="json"),
            "remaining_search_rounds": remaining_search_rounds,
            "request_digest": request_digest,
            "result_digest": result_digest,
        }
    )


def _validate_state_review(
    turn: SemanticTurnRequest,
    calls: tuple[SemanticCall, ...],
    repair_tools: tuple[SemanticToolName, ...],
) -> tuple[tuple[int, UpdateObjectStateCall], ...]:
    indexed_object_states = tuple(
        (ordinal, call)
        for ordinal, call in enumerate(calls, start=1)
        if isinstance(call, UpdateObjectStateCall)
    )
    object_state_ordinals: dict[RunHandle, list[int]] = {}
    for ordinal, call in indexed_object_states:
        object_state_ordinals.setdefault(call.object, []).append(ordinal)
    duplicated_object_states = tuple(
        ordinal
        for ordinals in object_state_ordinals.values()
        if len(ordinals) > 1
        for ordinal in ordinals
    )
    if duplicated_object_states:
        raise _repair_needed(
            calls,
            duplicated_object_states,
            "object_state_target_duplicated",
            repair_tools,
        )
    issued_state_entries = {
        (context.object_handle, entry.entry)
        for context in turn.object_local_states
        for entry in context.entries
    }
    unissued_state_ordinals = tuple(
        ordinal
        for ordinal, call in indexed_object_states
        if any(
            (call.object, entry) not in issued_state_entries
            for entry in (
                *(item.entry for item in call.keep),
                *(item.entry for item in call.revise),
                *(item.entry for item in call.close),
                *(item.entry for item in call.support),
            )
        )
    )
    if unissued_state_ordinals:
        raise _repair_needed(
            calls, unissued_state_ordinals, "object_state_entry_not_issued", repair_tools
        )
    # ABSTAIN declares the whole proposal unresolved; it cannot commit a partial update.
    aborting = len(calls) == 1 and isinstance(calls[0], AbstainCall)
    required_reviews = set() if aborting else set(turn.required_state_review_entry_handles)
    required_review_owner: dict[ObjectLocalStateEntryHandle, RunHandle] = {
        entry.entry: context.object_handle
        for context in turn.object_local_states
        for entry in context.entries
        if entry.entry in required_reviews
    }
    required_review_scope = {
        entry.entry: context.write_scope
        for context in turn.object_local_states
        for entry in context.entries
        if entry.entry in required_reviews
    }
    state_call_by_object = {call.object: (ordinal, call) for ordinal, call in indexed_object_states}
    invalid_review_ordinals: set[int] = set()
    missing_review_call = False
    for entry, owner in required_review_owner.items():
        indexed_call = state_call_by_object.get(owner)
        if indexed_call is None:
            missing_review_call = True
            continue
        ordinal, call = indexed_call
        dispositions = {
            *("keep" for item in call.keep if item.entry == entry),
            *("revise" for item in call.revise if item.entry == entry),
            *("close" for item in call.close if item.entry == entry),
            *("support" for item in call.support if item.entry == entry),
        }
        if len(dispositions) != 1:
            invalid_review_ordinals.add(ordinal)
            continue
        if not all(
            object_local_state_scope_allows(
                required_review_scope[entry],
                cast(ObjectLocalStateReviewOperation, disposition),
            )
            for disposition in dispositions
        ):
            invalid_review_ordinals.add(ordinal)
    # Optional means a disposition may be omitted, not that an otherwise valid
    # KEEP is forbidden. Only issued, detailed observed State can be reviewed.
    keep_owner = {
        entry.entry: context.object_handle
        for context in turn.object_local_states
        if context.write_scope in {"direct", "affected_existing", "referenced_close_only"}
        for entry in context.entries
        if entry.formation_mode == "observed" and entry.presentation == "detailed"
    }
    for ordinal, call in indexed_object_states:
        handled = (
            *(item.entry for item in call.keep),
            *(item.entry for item in call.revise),
            *(item.entry for item in call.close),
            *(item.entry for item in call.support),
        )
        if any(
            entry in required_review_owner and required_review_owner[entry] != call.object
            for entry in handled
        ) or any(keep_owner.get(item.entry) != call.object for item in call.keep):
            invalid_review_ordinals.add(ordinal)
    if missing_review_call:
        raise _repair_needed(
            calls,
            tuple(range(1, len(calls) + 1)),
            "object_state_review_incomplete",
            repair_tools,
        )
    if invalid_review_ordinals:
        raise _repair_needed(
            calls,
            tuple(invalid_review_ordinals),
            "object_state_review_incomplete",
            repair_tools,
        )
    return indexed_object_states
