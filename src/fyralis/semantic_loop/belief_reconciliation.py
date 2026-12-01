from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Any, Literal, Protocol, cast, runtime_checkable

from pydantic import Field, model_validator

from fyralis.evidence import (
    signal_type_catalog,
    signal_type_definitions,
)
from fyralis.foundation import Contract, HandleKind, RunHandle
from fyralis.retrieval import ContextEvidence, ContextReference
from fyralis.semantic_loop.api import (
    CallbackCapability,
    InlineSearchCapableModel,
    InlineSearchExecutor,
    InvestigationLookupModel,
    PayloadRenderer,
    PromptRenderer,
    supports_model_callback,
)
from fyralis.semantic_loop.errors import SemanticHostDefect, SemanticModelPreflightError
from fyralis.semantic_loop.goals import (
    GoalContext,
    GoalLookupCall,
    GoalRejection,
    GoalUpdateCall,
    goal_digest,
)
from fyralis.semantic_loop.object_states import (
    MAX_OBJECT_STATE_ESTABLISHING_EVIDENCE,
    MAX_SYNTHESIZED_STATE_EVIDENCE,
    CapabilityAssessment,
    ObjectLocalStateCloseDisposition,
    ObjectLocalStateEntryHandle,
    ObjectLocalStateLifecycle,
    ObjectLocalStateRevisionSupportMode,
    normalize_object_local_state_dimension,
)
from fyralis.semantic_loop.tools import (
    InvestigateCall,
    SearchCall,
    StateEntryAdd,
    StateEntryClosure,
    StateEntryEpistemicForm,
    StateEntryKeep,
    StateEntryRevision,
    StateEntrySupport,
    UpdateObjectStateCall,
)
from fyralis.semantic_loop.types import (
    ActivatedInvestigation,
    ContinueInvestigationCall,
    InvestigationDisposition,
    InvestigationHandle,
    NoChangeCall,
    ObjectLocalStateEntryContext,
    RejectInvestigationCall,
    ResolveInvestigationCall,
    RunCapability,
    RunMode,
    SemanticPhase,
    SemanticToolName,
    SemanticTurnRequest,
    SemanticTurnResponse,
    merge_context_evidence,
)

NonEmpty = Annotated[str, Field(min_length=1)]
WriteScope = Literal["direct", "affected_existing", "visible_support_only", "referenced_close_only"]
AdmissionPath = Literal["direct_durable", "existing_consequence", "new_consequence"]
InvestigationAssessmentDisposition = Literal["open", "covered_existing", "none"]
ReconciliationInvestigationDecision = Annotated[
    ContinueInvestigationCall | ResolveInvestigationCall | RejectInvestigationCall,
    Field(discriminator="tool"),
]


class ReconciliationSource(Contract):
    handle: RunHandle
    source_type: NonEmpty
    semantic_role: NonEmpty
    authority_notes: NonEmpty
    freshness_notes: NonEmpty

    @model_validator(mode="after")
    def source_handle(self) -> ReconciliationSource:
        if self.handle.kind != HandleKind.SOURCE_INSTANCE:
            raise ValueError("reconciliation Source requires a source handle")
        return self


class ReconciliationSignalType(Contract):
    signal_type: NonEmpty
    description: Annotated[str, Field(min_length=1, max_length=1_000)]


class ReconciliationEvidence(Contract):
    document_key: NonEmpty | None = Field(default=None, exclude_if=lambda v: v is None)
    section_key: NonEmpty | None = Field(default=None, exclude_if=lambda v: v is None)
    section_ordinal: int | None = Field(default=None, exclude_if=lambda v: v is None)
    section_count: int | None = Field(default=None, exclude_if=lambda v: v is None)
    surface: NonEmpty | None = Field(default=None, exclude_if=lambda v: v is None)
    parent_item_id: NonEmpty | None = Field(default=None, exclude_if=lambda v: v is None)
    handle: RunHandle
    content: NonEmpty
    source_handle: RunHandle
    signal_type: NonEmpty
    recorded_at: datetime
    source_created_at: datetime | None = None
    source_updated_at: datetime | None = None
    source_item_key: NonEmpty | None = None
    revision_key: NonEmpty | None = None
    predecessor_revision_key: NonEmpty | None = None
    quality_flags: tuple[NonEmpty, ...] = ()
    author_object_handle: RunHandle | None = Field(default=None, exclude_if=lambda v: v is None)
    bound_object_handles: tuple[RunHandle, ...] = ()
    references: tuple[ContextReference, ...] = ()

    @model_validator(mode="after")
    def typed_unique_handles(self) -> ReconciliationEvidence:
        if self.handle.kind != HandleKind.EVIDENCE:
            raise ValueError("reconciliation Evidence requires an Evidence handle")
        if self.source_handle.kind != HandleKind.SOURCE_INSTANCE:
            raise ValueError("reconciliation Evidence requires a source handle")
        if (
            self.author_object_handle is not None
            and self.author_object_handle.kind != HandleKind.OBJECT
        ):
            raise ValueError("reconciliation source author requires an Object handle")
        if any(handle.kind != HandleKind.OBJECT for handle in self.bound_object_handles):
            raise ValueError("reconciliation Evidence bindings require Object handles")
        if len(self.bound_object_handles) != len(set(self.bound_object_handles)):
            raise ValueError("reconciliation Evidence Object bindings must be unique")
        if any(
            self.content[r.start : r.end] != r.text
            for r in self.references
            if r.decision_key is None
        ):
            raise ValueError("reconciliation reference is not an exact source span")
        if self.quality_flags != tuple(sorted(set(self.quality_flags))):
            raise ValueError("reconciliation Evidence quality flags must be unique and ordered")
        return self


class ReconciliationBeliefContext(Contract):
    capability: CapabilityAssessment | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    formation_mode: Literal["observed", "synthesized"] = "observed"
    belief: ObjectLocalStateEntryHandle
    topic: NonEmpty
    lifecycle: ObjectLocalStateLifecycle
    statement: Annotated[str, Field(min_length=1)]
    effective_at: datetime | None = None
    basis_quality_flags: tuple[NonEmpty, ...] = ()
    basis_evidence_handles: Annotated[
        tuple[RunHandle, ...], Field(max_length=MAX_SYNTHESIZED_STATE_EVIDENCE)
    ] = ()
    support_evidence_count: Annotated[int, Field(ge=1, le=MAX_SYNTHESIZED_STATE_EVIDENCE)] = 1

    grounded_object_handles: tuple[RunHandle, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )
    contextual_object_handles: tuple[RunHandle, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )

    @model_validator(mode="after")
    def quality_flags(self) -> ReconciliationBeliefContext:
        if (
            self.formation_mode == "observed"
            and max(self.support_evidence_count, len(self.basis_evidence_handles))
            > MAX_OBJECT_STATE_ESTABLISHING_EVIDENCE
        ):
            raise ValueError("observed State support exceeds its Evidence capacity")
        if any(handle.kind != HandleKind.OBJECT for handle in self.grounded_object_handles):
            raise ValueError("State grounded links require Object handles")
        if len(self.grounded_object_handles) != len(set(self.grounded_object_handles)):
            raise ValueError("State grounded Object handles must be unique")
        if self.basis_quality_flags != tuple(sorted(set(self.basis_quality_flags))):
            raise ValueError("belief quality flags must be unique and ordered")
        if any(handle.kind != HandleKind.EVIDENCE for handle in self.basis_evidence_handles):
            raise ValueError("belief basis requires Evidence handles")
        if len(self.basis_evidence_handles) != len(set(self.basis_evidence_handles)):
            raise ValueError("belief basis Evidence handles must be unique")
        return self


class ReconciliationIssuedObject(Contract):
    object: RunHandle
    kind: NonEmpty
    canonical_name: NonEmpty
    aliases: tuple[NonEmpty, ...] = ()

    @model_validator(mode="after")
    def object_handle(self) -> ReconciliationIssuedObject:
        if self.object.kind != HandleKind.OBJECT:
            raise ValueError("reconciliation catalog requires Object handles")
        return self


class ReconciliationStableQuestion(Contract):
    stable_question_id: NonEmpty
    question: NonEmpty
    applicable_object_kinds: Annotated[tuple[NonEmpty, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def unique_object_kinds(self) -> ReconciliationStableQuestion:
        if len(self.applicable_object_kinds) != len(set(self.applicable_object_kinds)):
            raise ValueError("stable-question Object kinds must be unique")
        return self


class ReconciliationObjectContext(Contract):
    object: RunHandle
    representative_object_handle: RunHandle | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    kind: NonEmpty
    canonical_name: NonEmpty
    aliases: tuple[NonEmpty, ...] = ()
    write_scope: WriteScope
    beliefs: tuple[ReconciliationBeliefContext, ...] = ()
    state_entry_count: Annotated[int, Field(ge=0)] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    legacy_orientation: NonEmpty | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def coherent_object(self) -> ReconciliationObjectContext:
        if self.object.kind != HandleKind.OBJECT:
            raise ValueError("reconciliation target requires an Object handle")
        belief_tokens = tuple(item.belief.token for item in self.beliefs)
        if self.state_entry_count is not None and self.state_entry_count < len(self.beliefs):
            raise ValueError("selected beliefs exceed the readable current State")
        if len(belief_tokens) != len(set(belief_tokens)):
            raise ValueError("reconciliation belief handles must be unique per Object")
        topics = tuple(normalize_object_local_state_dimension(item.topic) for item in self.beliefs)
        if len(topics) != len(set(topics)):
            raise ValueError("reconciliation belief topics must be unique per Object")
        return self


class BeliefReconciliationRequest(Contract):
    identity_pending: bool = Field(default=False, exclude=True)
    protocol_version: NonEmpty = Field(default="capability-calls-v55", exclude=True)
    signal_type_catalog_version: NonEmpty
    signal_types: Annotated[tuple[ReconciliationSignalType, ...], Field(min_length=1)]
    sources: tuple[ReconciliationSource, ...]
    evidence: Annotated[tuple[ReconciliationEvidence, ...], Field(min_length=1)]
    trigger_evidence_handles: Annotated[tuple[RunHandle, ...], Field(min_length=1)]
    object_catalog: tuple[ReconciliationIssuedObject, ...]
    objects: tuple[ReconciliationObjectContext, ...]
    required_state_review_entry_handles: tuple[ObjectLocalStateEntryHandle, ...] = ()
    state_discovery_omissions: tuple[NonEmpty, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )
    company_timeline_cutoff: datetime
    company_state_fallback_handle: RunHandle | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    stable_questions: tuple[ReconciliationStableQuestion, ...] = ()
    activated_investigations: tuple[ActivatedInvestigation, ...] = ()
    goals: tuple[GoalContext, ...] = ()
    goal_lookup_results: tuple[dict[str, Any], ...] = Field(default=(), exclude_if=lambda v: not v)
    goal_catalog_complete: bool = False
    max_new_investigations_per_run: Annotated[int, Field(ge=0, le=8)] = 8
    remaining_new_investigations: Annotated[int, Field(ge=0)] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    allowed_tools: tuple[SemanticToolName, ...] = (
        SemanticToolName.UPDATE_OBJECT_STATE,
        SemanticToolName.NO_CHANGE,
    )
    max_questions_per_search: Annotated[int, Field(ge=1, le=4)] = 4
    remaining_search_rounds: Annotated[int, Field(ge=0, le=4)] = 0
    protocol_issue_codes: tuple[NonEmpty, ...] = ()

    @model_validator(mode="after")
    def coherent_request(self) -> BeliefReconciliationRequest:
        if not self.identity_pending and (not self.object_catalog or not self.objects):
            raise ValueError("reconciliation requires accepted Object targets")
        if self.company_state_fallback_handle is not None:
            owner = next(
                (o for o in self.objects if o.object == self.company_state_fallback_handle), None
            )
            if owner is None or owner.kind != "organization" or owner.write_scope != "direct":
                raise ValueError("company State fallback requires a direct organization owner")
        signal_types = tuple(item.signal_type for item in self.signal_types)
        if signal_types != tuple(sorted(set(signal_types))):
            raise ValueError("reconciliation signal types must be unique and ordered")
        evidence_signal_types = {item.signal_type for item in self.evidence}
        if set(signal_types) != evidence_signal_types:
            raise ValueError("reconciliation signal types must exactly cover visible Evidence")
        sources = tuple(item.handle for item in self.sources)
        if len(sources) != len(set(sources)):
            raise ValueError("reconciliation Sources must be unique")
        evidence_sources = {item.source_handle for item in self.evidence}
        if set(sources) != evidence_sources:
            raise ValueError("reconciliation Sources must exactly cover visible Evidence")
        evidence = tuple(item.handle for item in self.evidence)
        if len(evidence) != len(set(evidence)):
            raise ValueError("reconciliation Evidence must be unique")
        if not set(self.trigger_evidence_handles) <= set(evidence):
            raise ValueError("trigger Evidence must be visible reconciliation Evidence")
        if len(self.trigger_evidence_handles) != len(set(self.trigger_evidence_handles)):
            raise ValueError("trigger Evidence handles must be unique")
        if any(handle.kind != HandleKind.EVIDENCE for handle in self.trigger_evidence_handles):
            raise ValueError("reconciliation triggers require Evidence handles")
        catalog = tuple(item.object for item in self.object_catalog)
        if len(catalog) != len(set(catalog)):
            raise ValueError("reconciliation Object catalog must be unique")
        objects = tuple(item.object for item in self.objects)
        if len(objects) != len(set(objects)):
            raise ValueError("reconciliation Objects must be unique")
        if not set(objects) <= set(catalog):
            raise ValueError("reconciliation targets must belong to the Object catalog")
        if any(
            not {
                *item.bound_object_handles,
                *(h for r in item.references for h in r.object_handles),
            }
            <= set(catalog)
            for item in self.evidence
        ):
            raise ValueError("reconciliation Evidence references an unavailable Object")
        if any(
            e.author_object_handle is not None and e.author_object_handle not in catalog
            for e in self.evidence
        ):
            raise ValueError("reconciliation Evidence references an unavailable author")
        stable_question_ids = tuple(item.stable_question_id for item in self.stable_questions)
        if len(stable_question_ids) != len(set(stable_question_ids)):
            raise ValueError("reconciliation stable questions must be unique")
        belief_tokens = tuple(
            belief.belief.token for item in self.objects for belief in item.beliefs
        )
        if len(belief_tokens) != len(set(belief_tokens)):
            raise ValueError("reconciliation belief handles must be globally unique")
        required = tuple(handle.token for handle in self.required_state_review_entry_handles)
        if len(required) != len(set(required)) or not set(required) <= set(belief_tokens):
            raise ValueError("required State reviews must be unique issued beliefs")
        belief_basis = {
            handle
            for item in self.objects
            for belief in item.beliefs
            for handle in belief.basis_evidence_handles
        }
        if any(
            not set(belief.grounded_object_handles) <= set(catalog)
            for item in self.objects
            for belief in item.beliefs
        ):
            raise ValueError("State grounded links require issued Objects")
        if not belief_basis <= set(evidence):
            raise ValueError("belief basis Evidence must be visible reconciliation Evidence")
        investigation_tokens = tuple(item.handle.token for item in self.activated_investigations)
        if len(investigation_tokens) != len(set(investigation_tokens)):
            raise ValueError("activated reconciliation Investigations must be unique")
        for item in self.activated_investigations:
            if not set(item.focus_object_handles) <= set(catalog):
                raise ValueError("activated Investigation focus must belong to the Object catalog")
            if not set(item.matching_evidence_handles) <= set(evidence):
                raise ValueError("activated Investigation matches must be visible Evidence")
        if len(self.allowed_tools) != len(set(self.allowed_tools)):
            raise ValueError("reconciliation allowed tools must be unique")
        supported_tools = {
            SemanticToolName.SEARCH_MEMORY,
            SemanticToolName.UPDATE_OBJECT_STATE,
            SemanticToolName.UPDATE_GOAL,
            SemanticToolName.LOOKUP_GOALS,
            SemanticToolName.OPEN_INVESTIGATION,
            SemanticToolName.CONTINUE_INVESTIGATION,
            SemanticToolName.RESOLVE_INVESTIGATION,
            SemanticToolName.REJECT_INVESTIGATION,
            SemanticToolName.NO_CHANGE,
        }
        if not set(self.allowed_tools) <= supported_tools:
            raise ValueError("reconciliation received an unsupported Semantic tool")
        if (SemanticToolName.SEARCH_MEMORY in self.allowed_tools) != bool(
            self.remaining_search_rounds
        ):
            raise ValueError("reconciliation Search allowance must match remaining rounds")
        if len(self.protocol_issue_codes) != len(set(self.protocol_issue_codes)):
            raise ValueError("reconciliation protocol issue codes must be unique")
        return self


class ReconciledBelief(Contract):
    belief: ObjectLocalStateEntryHandle | None
    # ``topic`` is the internal compatibility name for the model-facing stable question. New
    # beliefs provide it; existing beliefs normally omit it because their issued handle owns the
    # stable identity. Historical v1 artifacts may still repeat the exact issued topic.
    topic: Annotated[str, Field(min_length=1, max_length=200)] | None
    # Optional lifecycle remains compatibility metadata; the lifecycle-neutral provider schema
    # never emits it. New beliefs compile with the neutral legacy storage value supplied by
    # trusted code.
    lifecycle: ObjectLocalStateLifecycle | None = None
    statement: Annotated[str, Field(min_length=1)]
    retains_existing_meaning: bool = False
    admission_path: AdmissionPath | None = None
    consequence: Annotated[str, Field(min_length=1, max_length=1_000)] | None = None
    basis_evidence_handles: Annotated[
        tuple[RunHandle, ...],
        Field(min_length=1, max_length=MAX_OBJECT_STATE_ESTABLISHING_EVIDENCE),
    ]
    contextual_objects: Annotated[tuple[RunHandle, ...], Field(max_length=32)] = ()

    @model_validator(mode="after")
    def new_or_existing_shape(self) -> ReconciledBelief:
        if self.belief is None:
            if self.topic is None:
                raise ValueError("new beliefs require a stable question")
        elif self.lifecycle is not None:
            raise ValueError("existing beliefs cannot change lifecycle")
        if self.belief is None and self.retains_existing_meaning:
            raise ValueError("new beliefs cannot retain predecessor meaning")
        if (self.admission_path is None) != (self.consequence is None):
            raise ValueError("belief admission path and consequence must be present together")
        if any(handle.kind != HandleKind.EVIDENCE for handle in self.basis_evidence_handles):
            raise ValueError("reconciled belief basis requires Evidence handles")
        if len(self.basis_evidence_handles) != len(set(self.basis_evidence_handles)):
            raise ValueError("reconciled belief basis Evidence must be unique")
        if any(handle.kind != HandleKind.OBJECT for handle in self.contextual_objects):
            raise ValueError("reconciled contextual participants require Object handles")
        if len(self.contextual_objects) != len(set(self.contextual_objects)):
            raise ValueError("reconciled contextual participants must be unique")
        return self


class RemovedBelief(Contract):
    belief: ObjectLocalStateEntryHandle
    disposition: ObjectLocalStateCloseDisposition
    reason: Annotated[str, Field(min_length=1, max_length=1_000)]
    basis_evidence_handles: Annotated[
        tuple[RunHandle, ...],
        Field(min_length=1, max_length=MAX_OBJECT_STATE_ESTABLISHING_EVIDENCE),
    ]

    @model_validator(mode="after")
    def evidence_handles(self) -> RemovedBelief:
        if any(handle.kind != HandleKind.EVIDENCE for handle in self.basis_evidence_handles):
            raise ValueError("removed belief basis requires Evidence handles")
        if len(self.basis_evidence_handles) != len(set(self.basis_evidence_handles)):
            raise ValueError("removed belief basis Evidence must be unique")
        return self


class ReconciledObject(Contract):
    object: RunHandle
    keep: tuple[ObjectLocalStateEntryHandle, ...] = ()
    beliefs: Annotated[tuple[ReconciledBelief, ...], Field(max_length=16)] = ()
    remove: Annotated[tuple[RemovedBelief, ...], Field(max_length=16)] = ()

    @model_validator(mode="after")
    def nonempty_unique_changes(self) -> ReconciledObject:
        if self.object.kind != HandleKind.OBJECT:
            raise ValueError("reconciled target requires an Object handle")
        if not self.beliefs and not self.remove and not self.keep:
            raise ValueError("reconciled Object requires at least one belief change")
        existing = tuple(item.belief.token for item in self.beliefs if item.belief is not None)
        removed = tuple(item.belief.token for item in self.remove)
        kept = tuple(item.token for item in self.keep)
        if len(kept) != len(set(kept)) or set(kept) & (set(existing) | set(removed)):
            raise ValueError("one belief cannot be kept and otherwise decided together")
        if len(existing) != len(set(existing)) or len(removed) != len(set(removed)):
            raise ValueError("one belief may occur only once in one reconciliation section")
        if set(existing) & set(removed):
            raise ValueError("one belief cannot be retained and removed together")
        return self


class InvestigationAssessment(Contract):
    """Mandatory finalization accounting for new-Investigation admission."""

    disposition: InvestigationAssessmentDisposition
    reason: Annotated[str, Field(min_length=1, max_length=1_000)]
    covered_investigation: InvestigationHandle | None = None

    @model_validator(mode="after")
    def coherent_coverage(self) -> InvestigationAssessment:
        if self.disposition == "covered_existing":
            if self.covered_investigation is None:
                raise ValueError("covered-existing assessment requires an Investigation")
        elif self.covered_investigation is not None:
            raise ValueError("only covered-existing assessment may name an Investigation")
        return self


class BeliefReconciliationOutput(Contract):
    objects: tuple[ReconciledObject, ...] = ()
    open_investigations: tuple[InvestigateCall, ...] = ()
    investigation_decisions: tuple[ReconciliationInvestigationDecision, ...] = ()
    investigation_assessment: InvestigationAssessment | None = None
    search_questions: tuple[Annotated[str, Field(min_length=1, max_length=1_000)], ...] = ()
    no_change_evidence_handles: tuple[RunHandle, ...] = ()
    goal_updates: tuple[GoalUpdateCall, ...] = ()
    goal_lookup: GoalLookupCall | None = None
    goal_rejection: GoalRejection | None = None

    @model_validator(mode="after")
    def unique_handles(self) -> BeliefReconciliationOutput:
        objects = tuple(item.object for item in self.objects)
        if len(objects) != len(set(objects)):
            raise ValueError("one Object may occur only once in a reconciliation output")
        if any(handle.kind != HandleKind.EVIDENCE for handle in self.no_change_evidence_handles):
            raise ValueError("no-change accounting requires Evidence handles")
        if len(self.no_change_evidence_handles) != len(set(self.no_change_evidence_handles)):
            raise ValueError("no-change Evidence handles must be unique")
        if (self.search_questions or self.goal_lookup is not None) and (
            self.objects
            or self.open_investigations
            or self.investigation_decisions
            or self.investigation_assessment is not None
            or self.no_change_evidence_handles
            or self.goal_updates
            or self.goal_rejection is not None
        ):
            raise ValueError("reconciliation lookup must be exclusive")
        if self.search_questions and self.goal_lookup is not None:
            raise ValueError("Search and Goal lookup cannot be mixed")
        normalized_questions = tuple(
            " ".join(item.casefold().split()) for item in self.search_questions
        )
        if len(normalized_questions) != len(set(normalized_questions)):
            raise ValueError("reconciliation Search questions must be unique")
        investigation_tokens = tuple(
            item.investigation.token for item in self.investigation_decisions
        )
        if len(investigation_tokens) != len(set(investigation_tokens)):
            raise ValueError("one activated Investigation may be decided only once")
        if self.investigation_assessment is not None:
            assessed_open = self.investigation_assessment.disposition == "open"
            if assessed_open != bool(self.open_investigations):
                raise ValueError("Investigation assessment contradicts new openings")
        return self


class BeliefReconciliationModel(Protocol):
    def reconcile_beliefs(
        self, request: BeliefReconciliationRequest
    ) -> BeliefReconciliationOutput: ...


@runtime_checkable
class InlineReconciliationModel(Protocol):
    def supports_inline_search(self, request: SemanticTurnRequest) -> bool: ...

    def reconcile_beliefs_with_search(
        self,
        request: SemanticTurnRequest,
        execute_search: InlineSearchExecutor,
        current_turn: Callable[[], SemanticTurnRequest],
        lookup_investigations: Callable[[dict[str, object]], dict[str, object]] | None = None,
        lookup_goals: Callable[[dict[str, object]], dict[str, object]] | None = None,
    ) -> BeliefReconciliationOutput: ...


@runtime_checkable
class ReconciliationPromptRenderer(Protocol):
    def render_belief_reconciliation_prompt(self, request: BeliefReconciliationRequest) -> str: ...


@runtime_checkable
class ReconciliationPayloadRenderer(Protocol):
    def render_belief_reconciliation_payload(
        self, request: BeliefReconciliationRequest
    ) -> dict[str, object]: ...


class SemanticTurnModel(Protocol):
    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse: ...


class _Handled(Protocol):
    handle: RunHandle


class ReconciliationSemanticModel:
    """Use belief reconciliation for normal State-only assimilation and source revisions."""

    def __init__(
        self,
        reconciler: BeliefReconciliationModel,
        fallback: SemanticTurnModel,
    ) -> None:
        self._reconciler = reconciler
        self._fallback = fallback

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        if not _is_reconciliation_turn(request):
            return self._fallback.deliberate(request)
        projected = reconciliation_request(request)
        return compile_reconciliation(
            projected,
            self._reconciler.reconcile_beliefs(projected),
        )

    def supports_inline_search(self, request: SemanticTurnRequest) -> bool:
        if _is_reconciliation_turn(request):
            return isinstance(
                self._reconciler, InlineReconciliationModel
            ) and self._reconciler.supports_inline_search(request)
        return isinstance(
            self._fallback, InlineSearchCapableModel
        ) and self._fallback.supports_inline_search(request)

    def supports_callback(
        self, request: SemanticTurnRequest, capability: CallbackCapability
    ) -> bool:
        if _is_reconciliation_turn(request):
            # This branch calls reconcile_beliefs_with_search, whose staging
            # contract differs from a provider's generic deliberate_with_search.
            return bool(getattr(self._reconciler, "supports_" + capability, False))
        return supports_model_callback(self._fallback, request, capability)

    @property
    def supports_proposal_validation(self) -> bool:
        return any(
            bool(getattr(model, "supports_proposal_validation", False))
            for model in (self._reconciler, self._fallback)
        )

    @property
    def supports_goal_lookup(self) -> bool:
        return any(
            bool(getattr(model, "supports_goal_lookup", False))
            for model in (self._reconciler, self._fallback)
        )

    @property
    def supports_investigation_lookup(self) -> bool:
        return any(
            isinstance(model, InvestigationLookupModel) and model.supports_investigation_lookup
            for model in (self._reconciler, self._fallback)
        )

    def deliberate_with_search(
        self,
        request: SemanticTurnRequest,
        execute_search: InlineSearchExecutor,
        current_turn: Callable[[], SemanticTurnRequest],
        lookup_investigations: Callable[[dict[str, object]], dict[str, object]] | None = None,
        lookup_goals: Callable[[dict[str, object]], dict[str, object]] | None = None,
        validate_proposal: Callable[[SemanticTurnResponse], tuple[str, ...]] | None = None,
    ) -> SemanticTurnResponse:
        if not self.supports_inline_search(request):
            if _is_reconciliation_turn(request):
                raise SemanticModelPreflightError("reconciliation_inline_search_unsupported")
            raise SemanticModelPreflightError("inline_search_provider_unsupported")
        if not _is_reconciliation_turn(request):
            assert isinstance(self._fallback, InlineSearchCapableModel)
            fallback_callbacks: dict[str, Any] = {}
            if lookup_investigations is not None and self.supports_callback(
                request, "investigation_lookup"
            ):
                fallback_callbacks["lookup_investigations"] = lookup_investigations
            if lookup_goals is not None and self.supports_callback(request, "goal_lookup"):
                fallback_callbacks["lookup_goals"] = lookup_goals
            if validate_proposal is not None and self.supports_callback(
                request, "proposal_validation"
            ):
                fallback_callbacks["validate_proposal"] = validate_proposal
            return self._fallback.deliberate_with_search(
                request, execute_search, current_turn, **fallback_callbacks
            )
        assert isinstance(self._reconciler, InlineReconciliationModel)
        method = self._reconciler.reconcile_beliefs_with_search
        callbacks: dict[str, Any] = {}
        if lookup_investigations is not None and self.supports_callback(
            request, "investigation_lookup"
        ):
            callbacks["lookup_investigations"] = lookup_investigations
        if lookup_goals is not None and self.supports_callback(request, "goal_lookup"):
            callbacks["lookup_goals"] = lookup_goals
        if validate_proposal is not None and self.supports_callback(request, "proposal_validation"):
            callbacks["validate_proposal"] = validate_proposal
        output = method(request, execute_search, current_turn, **callbacks)
        return compile_reconciliation(reconciliation_request(current_turn()), output)

    def render_prompt(self, request: SemanticTurnRequest) -> str:
        if _is_reconciliation_turn(request):
            projected = reconciliation_request(request)
            if isinstance(self._reconciler, ReconciliationPromptRenderer):
                return self._reconciler.render_belief_reconciliation_prompt(projected)
            return projected.model_dump_json()
        if isinstance(self._fallback, PromptRenderer):
            return self._fallback.render_prompt(request)
        return request.model_dump_json()

    def render_payload(self, request: SemanticTurnRequest) -> dict[str, object]:
        if _is_reconciliation_turn(request):
            projected = reconciliation_request(request)
            if isinstance(self._reconciler, ReconciliationPayloadRenderer):
                return self._reconciler.render_belief_reconciliation_payload(projected)
            return projected.model_dump(mode="json")
        if isinstance(self._fallback, PayloadRenderer):
            return self._fallback.render_payload(request)
        return request.model_dump(mode="json")


def reconciliation_request(
    turn: SemanticTurnRequest, *, identity_pending: bool = False
) -> BeliefReconciliationRequest:
    """Project one normal State-only assimilation or revision onto the belief contract."""

    if turn.mode not in {RunMode.ASSIMILATE, RunMode.RECONCILE}:
        raise ValueError("belief reconciliation supports assimilation and reconciliation turns")
    if RunCapability.OBJECT_STATE not in turn.capabilities:
        raise ValueError("belief reconciliation requires Object-state capability")
    if RunCapability.MEMORY_EDIT in turn.capabilities:
        raise ValueError("belief reconciliation requires the State-only path")
    allowed_tools = turn.allowed_tools
    if (
        identity_pending
        and turn.mode == RunMode.ASSIMILATE
        and not turn.object_state_target_handles
        and turn.phase != SemanticPhase.SEMANTIC_REPAIR
        and turn.repair_scope is None
        and SemanticToolName.UPDATE_OBJECT_STATE not in allowed_tools
    ):
        # The capability check above is authoritative; absence of an existing
        # target is not a denial of initial State for a declared joint creation.
        # Existing owners still require issued targets, and publication checks
        # the actual post-identity scope. Never widen a corrective call scope.
        allowed_tools = (*allowed_tools, SemanticToolName.UPDATE_OBJECT_STATE)
    object_by_handle = _records_by_handle(
        turn.context.resolved_objects,
        *(item.results.resolved_objects for item in turn.search_results),
        label="Object",
    )
    state_by_handle = {item.object_handle: item for item in turn.object_local_states}
    objects: list[ReconciliationObjectContext] = []
    for handle in turn.object_state_target_handles:
        issued = object_by_handle.get(handle)
        if issued is None:
            raise ValueError("reconciliation target identity is unavailable")
        state = state_by_handle.get(handle)
        entries = () if state is None else state.entries
        if any(entry.dimension is None for entry in entries):
            raise ValueError("legacy dimensionless State must be closed before reconciliation")
        adapter_scope: WriteScope = "direct" if state is None else state.write_scope
        objects.append(
            ReconciliationObjectContext(
                object=handle,
                representative_object_handle=(
                    None if state is None else state.representative_object_handle
                ),
                kind=issued.kind,
                canonical_name=issued.canonical_name,
                aliases=issued.aliases,
                write_scope=adapter_scope,
                beliefs=tuple(_belief_context(entry) for entry in entries),
                state_entry_count=None if state is None else state.state_entry_count,
                legacy_orientation=(
                    state.legacy_orientation
                    if state is not None and state.state_entry_count is not None
                    else None
                ),
            )
        )

    evidence_by_handle = _evidence_records_by_handle(
        turn.context.visible_evidence,
        *(item.results.visible_evidence for item in turn.search_results),
    )
    visible = tuple(evidence_by_handle[handle] for handle in turn.model_evidence_handles)
    missing_signal_types = tuple(item.handle.token for item in visible if item.signal_type is None)
    if missing_signal_types:
        raise SemanticHostDefect(
            "belief reconciliation requires signal types for visible Evidence: "
            + ", ".join(missing_signal_types)
        )
    source_by_handle = _records_by_handle(
        turn.context.source_context,
        *(item.results.source_context for item in turn.search_results),
        label="Source",
    )
    visible_source_handles = tuple(dict.fromkeys(item.source_handle for item in visible))
    evidence = tuple(
        ReconciliationEvidence(
            handle=item.handle,
            document_key=item.document_key,
            section_key=item.section_key,
            section_ordinal=item.section_ordinal,
            section_count=item.section_count,
            content=item.content,
            source_handle=item.source_handle,
            signal_type=cast(str, item.signal_type),
            recorded_at=item.recorded_at,
            source_created_at=item.source_created_at,
            source_updated_at=item.source_updated_at,
            source_item_key=item.source_item_key,
            surface=item.surface,
            parent_item_id=item.parent_item_id,
            revision_key=item.revision_key,
            predecessor_revision_key=item.predecessor_revision_key,
            quality_flags=item.quality_flags,
            bound_object_handles=item.bound_object_handles,
            author_object_handle=item.author_object_handle,
            references=item.references,
        )
        for item in visible
    )
    cutoff = max(item.recorded_at for item in evidence)
    catalog = signal_type_catalog()
    return BeliefReconciliationRequest(
        identity_pending=identity_pending,
        protocol_version=turn.protocol_version,
        signal_type_catalog_version=catalog.version,
        signal_types=tuple(
            ReconciliationSignalType(
                signal_type=item.signal_type,
                description=item.description,
            )
            for item in signal_type_definitions(value.signal_type for value in evidence)
        ),
        sources=tuple(
            ReconciliationSource(
                handle=source_by_handle[handle].handle,
                source_type=source_by_handle[handle].source_type,
                semantic_role=source_by_handle[handle].semantic_role,
                authority_notes=source_by_handle[handle].authority_notes,
                freshness_notes=source_by_handle[handle].freshness_notes,
            )
            for handle in visible_source_handles
        ),
        evidence=evidence,
        trigger_evidence_handles=turn.context.trigger.evidence_handles,
        object_catalog=tuple(
            ReconciliationIssuedObject(
                object=item.handle,
                kind=item.kind,
                canonical_name=item.canonical_name,
                aliases=item.aliases,
            )
            for item in object_by_handle.values()
        ),
        objects=tuple(objects),
        required_state_review_entry_handles=turn.required_state_review_entry_handles,
        state_discovery_omissions=turn.state_discovery_omissions,
        activated_investigations=turn.activated_investigations,
        goals=turn.goals,
        goal_lookup_results=turn.goal_lookup_results,
        goal_catalog_complete=turn.goal_catalog_complete,
        max_new_investigations_per_run=turn.max_new_investigations_per_run,
        remaining_new_investigations=turn.remaining_new_investigations,
        allowed_tools=tuple(
            item
            for item in allowed_tools
            if item
            in {
                SemanticToolName.SEARCH_MEMORY,
                SemanticToolName.UPDATE_OBJECT_STATE,
                SemanticToolName.UPDATE_GOAL,
                SemanticToolName.LOOKUP_GOALS,
                SemanticToolName.OPEN_INVESTIGATION,
                SemanticToolName.CONTINUE_INVESTIGATION,
                SemanticToolName.RESOLVE_INVESTIGATION,
                SemanticToolName.REJECT_INVESTIGATION,
                SemanticToolName.NO_CHANGE,
            }
        ),
        max_questions_per_search=turn.max_questions_per_search,
        remaining_search_rounds=turn.remaining_search_rounds,
        protocol_issue_codes=tuple(item.code for item in turn.protocol_issues),
        company_timeline_cutoff=cutoff,
        company_state_fallback_handle=turn.company_state_fallback_handle,
    )


def compile_reconciliation(
    request: BeliefReconciliationRequest,
    output: BeliefReconciliationOutput,
    *,
    complete_trigger_accounting: bool = False,
) -> SemanticTurnResponse:
    """Compile semantic belief reconciliation into existing trusted State calls."""

    if request.identity_pending:
        raise ValueError("identity investigation context cannot finalize State")

    if output.goal_lookup is not None:
        if SemanticToolName.LOOKUP_GOALS not in request.allowed_tools:
            raise ValueError("Goal lookup is not allowed")
        return SemanticTurnResponse(calls=(output.goal_lookup,))

    if output.search_questions:
        if SemanticToolName.SEARCH_MEMORY not in request.allowed_tools:
            raise ValueError("reconciliation Search is not allowed")
        if len(output.search_questions) > request.max_questions_per_search:
            raise ValueError("reconciliation Search exceeds the question budget")
        return SemanticTurnResponse(calls=(SearchCall(questions=output.search_questions),))

    _validate_investigation_assessment(request, output)

    object_by_handle = {item.object: item for item in request.objects}
    trigger_evidence = set(request.trigger_evidence_handles)
    accounted: set[RunHandle] = set()
    mechanical_no_change: set[RunHandle] = set()
    calls_by_object: dict[RunHandle, UpdateObjectStateCall] = {}
    if output.objects and SemanticToolName.UPDATE_OBJECT_STATE not in request.allowed_tools:
        raise ValueError("Object belief reconciliation is not allowed")

    for result in output.objects:
        target = object_by_handle.get(result.object)
        if target is None:
            raise ValueError("reconciliation output references an unissued Object")
        if target.write_scope == "visible_support_only":
            raise ValueError("visible-support-only Objects cannot be reconciled")
        if target.write_scope == "referenced_close_only" and result.beliefs:
            raise ValueError("referenced-close-only Objects may only remove beliefs")
        existing = {item.belief.token: item for item in target.beliefs}
        selected_entries = {
            *(handle.token for handle in result.keep),
            *(belief.belief.token for belief in result.beliefs if belief.belief is not None),
            *(removal.belief.token for removal in result.remove),
        }
        if any(
            entry.formation_mode == "synthesized" and token in selected_entries
            for token, entry in existing.items()
        ):
            raise ValueError(
                "Synthesized State is Learning-owned and read-only during Assimilation; "
                "preserve it and update only the underlying observed State"
            )
        active_statements = {_normalized_statement(item.statement) for item in target.beliefs}
        active_topics = {
            normalize_object_local_state_dimension(item.topic) for item in target.beliefs
        }
        additions: list[StateEntryAdd] = []
        revisions: list[StateEntryRevision] = []
        supports: list[StateEntrySupport] = []
        closures: list[StateEntryClosure] = []
        keeps: list[StateEntryKeep] = []
        for handle in result.keep:
            if handle.token not in existing:
                raise ValueError("reconciliation keeps an inactive or foreign belief")
            keeps.append(StateEntryKeep(entry=handle, reason="Explicitly reviewed as unaffected."))
        changed_existing: set[str] = set()

        for belief in result.beliefs:
            basis = _basis(request, belief.basis_evidence_handles)
            basis_triggers = trigger_evidence & set(basis)
            if belief.belief is None:
                accounted.update(basis_triggers)
                assert belief.topic is not None
                topic = normalize_object_local_state_dimension(belief.topic)
                statement = _normalized_statement(belief.statement)
                if topic in active_topics:
                    raise ValueError("reconciliation creates a duplicate active belief topic")
                if statement in active_statements:
                    raise ValueError("reconciliation creates a duplicate active belief statement")
                active_topics.add(topic)
                active_statements.add(statement)
                additions.append(
                    StateEntryAdd(
                        dimension=belief.topic,
                        lifecycle=(
                            belief.lifecycle
                            if belief.lifecycle is not None
                            else ObjectLocalStateLifecycle.CONTINUOUS
                        ),
                        epistemic_form=StateEntryEpistemicForm.GOVERNING_FACT,
                        statement=belief.statement,
                        basis_evidence_handles=basis,
                        contextual_objects=belief.contextual_objects,
                    )
                )
                continue

            predecessor = existing.get(belief.belief.token)
            if predecessor is None:
                raise ValueError("reconciliation references an inactive or foreign belief")
            if belief.topic is not None and normalize_object_local_state_dimension(
                belief.topic
            ) != normalize_object_local_state_dimension(predecessor.topic):
                raise ValueError("reconciliation existing belief topic changed")
            if belief.belief.token in changed_existing:
                raise ValueError("one existing belief may be reconciled only once")
            changed_existing.add(belief.belief.token)
            if belief.statement == predecessor.statement and set(belief.contextual_objects) == set(
                predecessor.contextual_object_handles
            ):
                independent_evidence = _independent_support_evidence(
                    request,
                    predecessor,
                    set(basis),
                )
                accounted.update(basis_triggers & independent_evidence)
                mechanical_no_change.update(basis_triggers - independent_evidence)
                if (
                    not independent_evidence
                    and belief.belief in request.required_state_review_entry_handles
                ):
                    keeps.append(
                        StateEntryKeep(
                            entry=belief.belief,
                            reason="Explicit current answer matches the issued answer.",
                        )
                    )
                supports.extend(
                    StateEntrySupport(
                        entry=belief.belief,
                        evidence_handle=handle,
                        reason=(
                            "The reconciled statement exactly matches the complete issued answer; "
                            "it cites this independent issued Evidence for that unchanged claim."
                        ),
                    )
                    for handle in basis
                    if handle in independent_evidence
                )
            else:
                accounted.update(basis_triggers)
                revisions.append(
                    StateEntryRevision(
                        entry=belief.belief,
                        support_mode=(
                            ObjectLocalStateRevisionSupportMode.EXTEND
                            if belief.retains_existing_meaning
                            else ObjectLocalStateRevisionSupportMode.REPLACE
                        ),
                        epistemic_form=StateEntryEpistemicForm.GOVERNING_FACT,
                        statement=belief.statement,
                        basis_evidence_handles=basis,
                        contextual_objects=belief.contextual_objects,
                    )
                )

        for removal in result.remove:
            if removal.belief.token not in existing:
                raise ValueError("reconciliation removes an inactive or foreign belief")
            if removal.belief.token in changed_existing:
                raise ValueError("one existing belief cannot be changed and removed")
            changed_existing.add(removal.belief.token)
            basis = _basis(request, removal.basis_evidence_handles)
            basis_triggers = trigger_evidence & set(basis)
            accounted.update(basis_triggers)
            closures.append(
                StateEntryClosure(
                    entry=removal.belief,
                    disposition=removal.disposition,
                    reason=removal.reason,
                    basis_evidence_handles=basis,
                )
            )

        if additions or revisions or closures or supports or keeps:
            calls_by_object[result.object] = UpdateObjectStateCall(
                object=result.object,
                add=tuple(additions),
                revise=tuple(revisions),
                close=tuple(closures),
                support=tuple(supports),
                keep=tuple(keeps),
            )

    reviewed: set[ObjectLocalStateEntryHandle] = set()
    for call in calls_by_object.values():
        reviewed.update(item.entry for item in call.keep)
        reviewed.update(item.entry for item in call.revise)
        reviewed.update(item.entry for item in call.close)
        reviewed.update(item.entry for item in call.support)
    if not set(request.required_state_review_entry_handles) <= reviewed:
        raise ValueError("required State review decision is missing")

    goal_updates, goal_rejection = _compile_goal_group(request, output)
    accounted.update(
        handle
        for update in goal_updates
        for handle in update.basis_evidence
        if handle in trigger_evidence
    )
    no_change = set(output.no_change_evidence_handles) | mechanical_no_change
    if not no_change <= trigger_evidence:
        raise ValueError("no-change accounting may reference only trigger Evidence")
    # A source may be unchanged locally yet support another accepted State operation.
    # Executable operations determine accounting; redundant no-change labels do not veto them.
    no_change -= accounted
    if (
        complete_trigger_accounting
        and goal_rejection is None
        and accounted | no_change != trigger_evidence
    ):
        raise ValueError("every trigger Evidence item must be accounted for exactly once")

    issued_objects = {item.object for item in request.object_catalog}
    visible_evidence = {item.handle for item in request.evidence}
    if output.open_investigations and (
        SemanticToolName.OPEN_INVESTIGATION not in request.allowed_tools
    ):
        raise ValueError("opening an Investigation is not allowed")
    for opening in output.open_investigations:
        if not set(opening.focus_objects) <= issued_objects:
            raise ValueError("Investigation focus references an unissued Object")
        if not set(opening.seed_evidence_handles) <= visible_evidence:
            raise ValueError("Investigation seed references unavailable Evidence")

    activated = {item.handle.token: item for item in request.activated_investigations}
    decision_tools = {
        InvestigationDisposition.KEEP_OPEN: SemanticToolName.CONTINUE_INVESTIGATION,
        InvestigationDisposition.RESOLVED: SemanticToolName.RESOLVE_INVESTIGATION,
        InvestigationDisposition.REJECTED: SemanticToolName.REJECT_INVESTIGATION,
    }
    for decision_call in output.investigation_decisions:
        decision = decision_call.decision()
        if decision.investigation.token not in activated:
            raise ValueError("Investigation decision references an unissued Investigation")
        if decision_tools[decision.disposition] not in request.allowed_tools:
            raise ValueError("Investigation decision is not allowed")
        if not set(decision.evidence_handles) <= visible_evidence:
            raise ValueError("Investigation decision references unavailable Evidence")

    if (
        not calls_by_object
        and not output.open_investigations
        and not output.investigation_decisions
        and not goal_updates
    ):
        if goal_rejection is not None:
            return SemanticTurnResponse(calls=(), goal_rejection=goal_rejection)
        return SemanticTurnResponse(
            calls=(NoChangeCall(reason="No cited State or Goal change was proposed."),)
        )
    decision_by_token = {call.investigation.token: call for call in output.investigation_decisions}
    ordered_calls = (
        *(
            calls_by_object[item.object]
            for item in request.objects
            if item.object in calls_by_object
        ),
        *goal_updates,
        *output.open_investigations,
        *(
            decision_by_token[item.handle.token]
            for item in request.activated_investigations
            if item.handle.token in decision_by_token
        ),
    )
    return SemanticTurnResponse(calls=ordered_calls, goal_rejection=goal_rejection)


def _compile_goal_group(
    request: BeliefReconciliationRequest, output: BeliefReconciliationOutput
) -> tuple[tuple[GoalUpdateCall, ...], GoalRejection | None]:
    if output.goal_rejection is not None:
        return (), output.goal_rejection
    if not output.goal_updates:
        return (), None
    objects = {item.object for item in request.object_catalog}
    evidence = {item.handle for item in request.evidence}
    goals = {item.handle for item in request.goals}
    try:
        if SemanticToolName.UPDATE_GOAL not in request.allowed_tools:
            raise ValueError("Goal updates are not allowed")
        touched = [item.goal for item in output.goal_updates if item.goal is not None]
        if len(touched) != len(set(touched)):
            raise ValueError("one Goal may be updated only once")
        for item in output.goal_updates:
            if item.owner is not None and item.owner not in objects:
                raise ValueError("Goal owner is unissued")
            if item.goal is not None and item.goal not in goals:
                raise ValueError("Goal is unissued")
            if not set(item.grounded_objects) <= objects:
                raise ValueError("Goal grounding is unissued")
            if not set(item.basis_evidence) <= evidence:
                raise ValueError("Goal basis requires visible Evidence")
    except ValueError:
        return (), GoalRejection(
            error_code="goal_proposal_invalid",
            proposal_digest=goal_digest(
                [item.model_dump(mode="json") for item in output.goal_updates]
            ),
        )
    return output.goal_updates, None


def _validate_investigation_assessment(
    request: BeliefReconciliationRequest,
    output: BeliefReconciliationOutput,
) -> None:
    can_open = SemanticToolName.OPEN_INVESTIGATION in request.allowed_tools
    assessment = output.investigation_assessment
    if not can_open:
        if assessment is not None:
            raise ValueError("Investigation assessment is unavailable when opening is not allowed")
        return
    if assessment is None:
        return
    if assessment.disposition == "open":
        if not output.open_investigations:
            raise ValueError("open assessment requires at least one new Investigation")
        return
    if output.open_investigations:
        raise ValueError("only an open assessment may create a new Investigation")
    if assessment.disposition == "covered_existing":
        activated = {item.handle for item in request.activated_investigations}
        if assessment.covered_investigation not in activated:
            raise ValueError("covered assessment references an unissued Investigation")


def _belief_context(entry: ObjectLocalStateEntryContext) -> ReconciliationBeliefContext:
    assert entry.dimension is not None
    return ReconciliationBeliefContext(
        belief=entry.entry,
        capability=entry.capability,
        formation_mode=entry.formation_mode,
        topic=entry.dimension,
        lifecycle=entry.lifecycle,
        statement=entry.statement,
        effective_at=entry.effective_at,
        basis_quality_flags=entry.basis_quality_flags,
        basis_evidence_handles=entry.supporting_evidence_handles,
        grounded_object_handles=entry.grounded_object_handles,
        contextual_object_handles=entry.contextual_object_handles,
        support_evidence_count=entry.support_evidence_count,
    )


def _records_by_handle[HandledRecord: _Handled](
    first: tuple[HandledRecord, ...],
    *rest: tuple[HandledRecord, ...],
    label: str,
) -> dict[RunHandle, HandledRecord]:
    records: dict[RunHandle, HandledRecord] = {}
    for item in (value for group in (first, *rest) for value in group):
        existing = records.get(item.handle)
        if existing is not None and existing != item:
            raise ValueError(f"reconciliation received conflicting {label} records")
        records[item.handle] = item
    return records


def _evidence_records_by_handle(
    first: tuple[ContextEvidence, ...],
    *rest: tuple[ContextEvidence, ...],
) -> dict[RunHandle, ContextEvidence]:
    records: dict[RunHandle, ContextEvidence] = {}
    for item in (value for group in (first, *rest) for value in group):
        existing = records.get(item.handle)
        records[item.handle] = item if existing is None else merge_context_evidence(existing, item)
    return records


def _basis(
    request: BeliefReconciliationRequest,
    handles: tuple[RunHandle, ...],
) -> tuple[RunHandle, ...]:
    visible = {item.handle for item in request.evidence}
    if not set(handles) <= visible:
        raise ValueError("reconciliation basis references unavailable Evidence")
    return handles


def _independent_support_evidence(
    request: BeliefReconciliationRequest,
    predecessor: ReconciliationBeliefContext,
    cited: set[RunHandle],
) -> set[RunHandle]:
    """Keep only visible, non-duplicate source lineages as optional support."""

    evidence = {item.handle: item for item in request.evidence}
    predecessor_lineages = {
        (item.source_handle, item.source_item_key)
        for handle in predecessor.basis_evidence_handles
        if (item := evidence.get(handle)) is not None and item.source_item_key is not None
    }
    independent: set[RunHandle] = set()
    for handle in cited:
        if handle in predecessor.basis_evidence_handles:
            continue
        candidate = evidence[handle]
        lineage = (candidate.source_handle, candidate.source_item_key)
        if candidate.source_item_key is not None and lineage in predecessor_lineages:
            continue
        independent.add(handle)
    return independent


def _normalized_statement(value: str) -> str:
    return " ".join(value.casefold().split())


def _is_reconciliation_turn(turn: SemanticTurnRequest) -> bool:
    return (
        turn.mode in {RunMode.ASSIMILATE, RunMode.RECONCILE}
        # Partial replacements need the original calls and frozen sibling scope.
        and turn.phase != SemanticPhase.SEMANTIC_REPAIR
        and turn.repair_scope is None
        and RunCapability.OBJECT_STATE in turn.capabilities
        and RunCapability.MEMORY_EDIT not in turn.capabilities
        # Required lineage reviews are carried and enforced by the native contract/compiler.
    )


class JointResponsePathError(ValueError):
    """A joint response error with one exact existing field or row to review."""

    def __init__(
        self,
        message: str,
        path: str,
        kind: str,
        *,
        required_state_reviews: tuple[dict[str, str], ...] = (),
    ) -> None:
        super().__init__(message)
        self.path = path
        self.kind = kind
        self.required_state_reviews = required_state_reviews


def resolve_initial_state(
    payload: dict[str, Any], result: dict[str, Any], turn: SemanticTurnRequest
) -> bytes:
    """Bind accepted creations in State owners and Investigation focus; parse normally afterward."""
    import json

    from fyralis.foundation import HandleKind
    from fyralis.retrieval import make_run_handle

    current = reconciliation_request(turn)
    objects = {item.object.token: item for item in current.objects}
    mappings = {}
    local_owners: dict[str, list[str]] = {}
    for source, local_ids in result["local_to_object_ids"].items():
        for local, identifier in local_ids.items():
            token = make_run_handle(
                turn.context.tenant_id, turn.context.snapshot, HandleKind.OBJECT, identifier
            ).token
            mappings[f"{source}/{local}"] = token
            local_owners.setdefault(local, []).append(token)
    # A bare creation reference is structural shorthand only when the accepted
    # identity batch resolves it to exactly one new Object. Issued owners above
    # still take precedence; ambiguous or invented local names remain invalid.
    for local, tokens in local_owners.items():
        if len(tokens) == 1 and local not in objects:
            mappings.setdefault(local, tokens[0])
    for index, row in enumerate(payload["response"]["objects"]):
        if row["object"] in objects:
            # Issued owners retain ordinary existing-State reconciliation and validation.
            continue
        resolved_token = mappings.get(row["object"])
        if resolved_token is None or resolved_token not in objects:
            if row["object"] in {item.object.token for item in current.object_catalog}:
                raise JointResponsePathError(
                    "Existing Object reference is outside the selected State targets. "
                    "Use lookup_objects with its exact name and the relevant source, read "
                    "the returned State context, then resubmit this supported row unchanged "
                    "unless that context requires a correction. Lookup does not bind identity "
                    "or grant publication authority.",
                    f"/response/objects/{index}/object",
                    "object_owner",
                )
            raise JointResponsePathError(
                "joint State requires an accepted new Object with empty State",
                f"/response/objects/{index}/object",
                "object_owner",
            )
        if objects[resolved_token].beliefs:
            raise JointResponsePathError(
                "joint State requires an accepted new Object with empty State",
                f"/response/objects/{index}",
                "object_row",
            )
        if row["remove"] or any(belief["belief"] is not None for belief in row["beliefs"]):
            raise JointResponsePathError(
                "joint submission can only establish initial State",
                f"/response/objects/{index}",
                "object_row",
            )
        row["object"] = resolved_token
    for opening in payload["response"]["open_investigations"]:
        opening["focus_objects"] = [mappings.get(ref, ref) for ref in opening["focus_objects"]]
    raw_goals = payload["response"].get("goal_updates", [])
    if isinstance(raw_goals, list):
        for update in raw_goals:
            if not isinstance(update, dict):
                continue
            owner = update.get("owner")
            if isinstance(owner, str):
                update["owner"] = mappings.get(owner, owner)
            grounded = update.get("grounded_objects")
            if isinstance(grounded, list) and all(isinstance(ref, str) for ref in grounded):
                update["grounded_objects"] = [mappings.get(ref, ref) for ref in grounded]
            contextual = update.get("contextual_objects")
            if isinstance(contextual, list) and all(isinstance(ref, str) for ref in contextual):
                update["contextual_objects"] = [mappings.get(ref, ref) for ref in contextual]
    for owner in payload["response"]["objects"]:
        for belief in owner["beliefs"]:
            contextual = belief.get("contextual_objects")
            if isinstance(contextual, list) and all(isinstance(ref, str) for ref in contextual):
                belief["contextual_objects"] = [mappings.get(ref, ref) for ref in contextual]
    # The ordinary parser checks every resulting focus against the issued Object catalog;
    # unresolved local names and invented handles remain invalid, and citations are never mapped.
    return json.dumps(payload).encode()
