import hashlib
import json
import re
import unicodedata
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any, Literal

from psycopg import Connection
from psycopg.rows import dict_row

from fyralis.evidence import EvidenceLedger, resolve_native_signal_type
from fyralis.foundation import (
    AccessLabel,
    Clock,
    EvidenceId,
    HandleKind,
    ObjectId,
    PrincipalContext,
    PropositionId,
    RunHandle,
    RunId,
    SourceInstanceId,
    TenantId,
)
from fyralis.objects import ResolutionKind, normalize_alias, visible_identity_representatives
from fyralis.objects import visible_identity_rows as _identity_definition_rows
from fyralis.retrieval._object_scope import (
    ObjectConstraintScope,
    resolve_object_scope,
)
from fyralis.retrieval.algebra import (
    PROGRAM_VERSION,
    CandidateDomain,
    ProgramSet,
    RelaxationLevel,
    RetrievalPathway,
    RetrievalProgram,
    build_program,
    generate_programs,
    plan_digest,
)
from fyralis.retrieval.api import CandidateSearchBackend
from fyralis.retrieval.errors import (
    RetrievalBudgetExceeded,
    RetrievalHandleError,
    RetrievalNotFound,
    RetrievalSourceReferenceError,
    RetrievalStaleSnapshot,
)
from fyralis.retrieval.execution import (
    _LEXICAL_TOKEN,
    DOCUMENT_SECTION_CAP_OMISSION,
    MAX_LEXICAL_SECTIONS_PER_DOCUMENT,
    ProgramExecution,
    _lexical_websearch_query,
    execute_canonical_program,
)
from fyralis.retrieval.fusion import (
    FUSION_VERSION,
    CandidateKey,
    CandidateReceipt,
    FusedCandidate,
    fuse,
    fuse_by_need,
    merge_round_robin,
    relevant_by_need,
)
from fyralis.retrieval.linked_references import read_linked_work_originals
from fyralis.retrieval.query import (
    COMPILER_VERSION,
    ActorLexiconEntry,
    CompiledQueryFrame,
    ConstraintState,
    ObjectLexiconEntry,
    SourceLexiconEntry,
    TimeConstraint,
    TimeRole,
    compile_questions,
)
from fyralis.retrieval.types import (
    ISSUE_REFERENCE_PATTERN,
    SOURCE_REFERENCE_BODY,
    SOURCE_REFERENCE_PATTERN,
    BootstrapMode,
    BootstrapRequest,
    BudgetReport,
    CandidateBackendResult,
    CanonicalExposure,
    ContextBundle,
    ContextEvidence,
    ContextObject,
    ContextProposition,
    ContextReference,
    ContextSource,
    ContextTrigger,
    CoverageLimitations,
    EvidenceHydration,
    ExposedEvidence,
    ExposedObject,
    ExposedProposition,
    InformationNeedCoverage,
    InformationNeedResult,
    ProgramReceiptSummary,
    ReconciliationCoverage,
    ReconciliationCoverageInput,
    RetrievalBudget,
    RetrievalLane,
    RetrievalLaneReport,
    RetrievalReason,
    RetrievalSnapshot,
    SearchAnchorSet,
    SearchReplayPayload,
    SearchRequest,
    SearchResultBundle,
    SourceReadPage,
    WhyRetrieved,
    make_run_handle,
)

ConnectionFactory = Callable[[], Connection[Any]]
MAX_PROGRAM_WORKERS = 4
MAX_MANDATORY_CLOSURE_RESULTS = 20
EXACT_BOOTSTRAP_SCORE = 20_000_000_000
SEARCH_FAIR_SCORE = 30_000_000_000
MAX_OPTIONAL_DOCUMENT_CHARACTERS = 12_000
MAX_THREAD_CONTEXT_REPLIES = 8
BOOTSTRAP_LEXICAL_OMISSION = "automatic lexical bootstrap selected a bounded subset of source terms"
_WORD = re.compile(r"[\w'-]+", re.UNICODE)
_ACTOR_LITERAL = re.compile(
    r"(?<!\w)(?:[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}|"
    r"[A-Za-z0-9._-]+:[A-Za-z0-9._-]+)(?!\w)"
)
_STOP_WORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "for",
        "how",
        "in",
        "is",
        "of",
        "on",
        "or",
        "status",
        "the",
        "to",
        "what",
        "when",
        "who",
        "why",
    }
)


@dataclass(frozen=True)
class _ReferenceRecord:
    text: str
    start: int | None
    end: int | None
    decision_key: str | None
    resolution_kind: ResolutionKind
    object_ids: tuple[ObjectId, ...]


@dataclass(frozen=True)
class _EvidenceRecord:
    evidence_id: EvidenceId
    sequence: int
    content: str
    source_id: SourceInstanceId
    descriptor_version: int
    source_locator: str
    recorded_at: datetime
    source_created_at: datetime | None
    source_updated_at: datetime | None
    author_locator: str | None
    source_item_key: str
    revision_key: str
    predecessor_revision_key: str | None
    revision_order: int | None
    attributes: tuple[tuple[str, str], ...]
    object_ids: frozenset[ObjectId]
    binding_ids: frozenset[str]
    author_object_id: ObjectId | None = None
    identity_support_evidence_ids: tuple[EvidenceId, ...] = ()
    references: tuple[_ReferenceRecord, ...] = ()
    document_key: str | None = None
    document_title: str | None = None
    document_revision_key: str | None = None
    section_key: str | None = None
    section_ordinal: int | None = None
    section_count: int | None = None
    section_kind: str | None = None
    heading_path: tuple[str, ...] = ()

    @property
    def context_object_ids(self) -> frozenset[ObjectId]:
        return frozenset(
            (
                *self.object_ids,
                *(o for r in self.references for o in r.object_ids),
                *((self.author_object_id,) if self.author_object_id is not None else ()),
            )
        )


@dataclass(frozen=True)
class _ObjectRecord:
    object_id: ObjectId
    kind: str
    canonical_name: str
    aliases: tuple[str, ...]


@dataclass(frozen=True)
class _SourceRecord:
    source_id: SourceInstanceId
    descriptor_version: int
    source_type: str
    semantic_role: str
    authority_notes: str
    freshness_notes: str


@dataclass(frozen=True)
class _PropositionRecord:
    proposition_id: PropositionId
    meaning: str
    object_ids: frozenset[ObjectId]
    basis_evidence_ids: frozenset[EvidenceId]
    corroborating_evidence_ids: frozenset[EvidenceId]
    proposition_version: int
    successor_id: PropositionId | None
    retired: bool
    retirement_reason: str | None
    retirement_evidence_ids: frozenset[EvidenceId]

    @property
    def is_current(self) -> bool:
        return self.successor_id is None and not self.retired

    @property
    def evidence_ids(self) -> frozenset[EvidenceId]:
        return frozenset(
            {
                *self.basis_evidence_ids,
                *self.corroborating_evidence_ids,
                *self.retirement_evidence_ids,
            }
        )


@dataclass(frozen=True)
class _State:
    evidence: dict[EvidenceId, _EvidenceRecord]
    objects: dict[ObjectId, _ObjectRecord]
    sources: dict[tuple[SourceInstanceId, int], _SourceRecord]
    propositions: dict[PropositionId, _PropositionRecord]


@dataclass(frozen=True)
class _PreparedEvidenceHydration:
    """Immutable originals within a caller's freshly checked canonical read view."""

    tenant_id: TenantId
    principal: PrincipalContext
    snapshot: RetrievalSnapshot
    state: _State

    def select(self, evidence_ids: tuple[EvidenceId, ...]) -> "_PreparedEvidenceHydration":
        """Retain already acquired originals in this requested scope, never issue them."""
        evidence = {
            identifier: self.state.evidence[identifier]
            for identifier in evidence_ids
            if identifier in self.state.evidence
        }
        objects = {
            identifier for record in evidence.values() for identifier in record.context_object_ids
        }
        sources = {(record.source_id, record.descriptor_version) for record in evidence.values()}
        return _PreparedEvidenceHydration(
            self.tenant_id,
            self.principal,
            self.snapshot,
            _State(
                evidence,
                {key: value for key, value in self.state.objects.items() if key in objects},
                {key: value for key, value in self.state.sources.items() if key in sources},
                {},
            ),
        )

    def merge(self, other: "_PreparedEvidenceHydration") -> "_PreparedEvidenceHydration":
        """Combine originals only inside the caller's same freshly checked read view."""
        if (self.tenant_id, self.principal, self.snapshot) != (
            other.tenant_id,
            other.principal,
            other.snapshot,
        ):
            raise RetrievalHandleError("prepared Evidence scope changed")
        for field in ("evidence", "objects", "sources"):
            old, new = getattr(self.state, field), getattr(other.state, field)
            if any(old[key] != new[key] for key in old.keys() & new.keys()):
                raise RetrievalHandleError("prepared Evidence view changed")
        return _PreparedEvidenceHydration(
            self.tenant_id,
            self.principal,
            self.snapshot,
            _State(
                {**self.state.evidence, **other.state.evidence},
                {**self.state.objects, **other.state.objects},
                {**self.state.sources, **other.state.sources},
                {},
            ),
        )

    def exposure_hint(self) -> CanonicalExposure:
        """Pure ID candidates only; consumers must still perform current-rights SQL."""
        object_ids = set(self.state.objects)
        return CanonicalExposure(
            snapshot=self.snapshot,
            evidence=tuple(
                ExposedEvidence(
                    handle=_handle(self.tenant_id, self.snapshot, HandleKind.EVIDENCE, str(eid)),
                    evidence_id=eid,
                    bound_object_ids=tuple(sorted(set(item.object_ids) & object_ids, key=str)),
                    author_object_id=(
                        item.author_object_id if item.author_object_id in object_ids else None
                    ),
                    identity_support_evidence_ids=item.identity_support_evidence_ids,
                )
                for eid, item in self.state.evidence.items()
            ),
            objects=tuple(
                ExposedObject(
                    handle=_handle(self.tenant_id, self.snapshot, HandleKind.OBJECT, str(oid)),
                    object_id=oid,
                )
                for oid in self.state.objects
            ),
            propositions=(),
            current_binding_ids=tuple(
                sorted(
                    {
                        binding
                        for item in self.state.evidence.values()
                        for binding in item.binding_ids
                    }
                )
            ),
        )


# Ordinary readers consume the Evidence contract, not storage-only search projections.
_EVIDENCE_RECORD_COLUMNS = ", ".join(
    "item." + name
    for name in (
        "tenant_id",
        "evidence_id",
        "evidence_sequence",
        "source_instance_id",
        "source_descriptor_version",
        "source_item_key",
        "revision_key",
        "predecessor_revision_key",
        "revision_order",
        "evidence_kind",
        "content",
        "source_created_at",
        "source_updated_at",
        "author_locator",
        "source_locator",
        "access_compartments",
        "attributes",
        "stable_payload_digest",
        "recorded_at",
        "historical_no_semantic_route",
    )
)


@dataclass(frozen=True)
class _Scored:
    score: int
    reasons: tuple[RetrievalReason, ...]


@dataclass(frozen=True)
class _LaneAllocation:
    candidates: tuple[FusedCandidate, ...]

    @property
    def proposition_ids(self) -> frozenset[PropositionId]:
        return frozenset(
            PropositionId(item.candidate.canonical_id)
            for item in self.candidates
            if item.candidate.domain == CandidateDomain.PROPOSITION
        )

    @property
    def evidence_ids(self) -> frozenset[EvidenceId]:
        return frozenset(
            EvidenceId(item.candidate.canonical_id)
            for item in self.candidates
            if item.candidate.domain == CandidateDomain.EVIDENCE
        )

    @property
    def domain_limits(self) -> tuple[int, int]:
        proposition_count = sum(
            item.candidate.domain == CandidateDomain.PROPOSITION for item in self.candidates
        )
        return proposition_count, len(self.candidates) - proposition_count


def _allocate_optional_lanes(
    fused: tuple[FusedCandidate, ...],
    *,
    mode: BootstrapMode,
    proposition_ids: frozenset[PropositionId],
    evidence_ids: frozenset[EvidenceId],
    required_proposition_ids: frozenset[PropositionId],
    required_evidence_ids: frozenset[EvidenceId],
    max_results: int,
) -> _LaneAllocation:
    """Preserve per-need coverage, with a mode-appropriate semantic floor."""

    available = tuple(
        item
        for item in fused
        if (
            item.candidate.domain == CandidateDomain.PROPOSITION
            and PropositionId(item.candidate.canonical_id) in proposition_ids
            and PropositionId(item.candidate.canonical_id) not in required_proposition_ids
        )
        or (
            item.candidate.domain == CandidateDomain.EVIDENCE
            and EvidenceId(item.candidate.canonical_id) in evidence_ids
            and EvidenceId(item.candidate.canonical_id) not in required_evidence_ids
        )
    )
    selected: list[FusedCandidate] = []
    selected_keys: set[CandidateKey] = set()
    need_ids = tuple(sorted({receipt.need_id for item in available for receipt in item.receipts}))

    def relevant(item: FusedCandidate, need_id: str) -> bool:
        return any(receipt.need_id == need_id for receipt in item.receipts)

    def append_first(need_id: str, domain: CandidateDomain) -> bool:
        for item in available:
            if (
                item.candidate.domain == domain
                and item.candidate not in selected_keys
                and relevant(item, need_id)
            ):
                selected.append(item)
                selected_keys.add(item.candidate)
                return True
        return False

    if mode == BootstrapMode.ANSWER:
        for need_id in need_ids:
            if len(selected) >= max_results:
                break
            if not append_first(need_id, CandidateDomain.PROPOSITION):
                append_first(need_id, CandidateDomain.EVIDENCE)
        domain_order: tuple[CandidateDomain, ...] | None = (
            CandidateDomain.PROPOSITION,
            CandidateDomain.EVIDENCE,
        )
    else:
        # Semantic Search needs the observations first. Cover every need once before
        # spending capacity on corroborating Memory from those same needs.
        for need_id in need_ids:
            if len(selected) >= max_results:
                break
            if not append_first(need_id, CandidateDomain.EVIDENCE):
                append_first(need_id, CandidateDomain.PROPOSITION)
        for need_id in need_ids:
            if len(selected) >= max_results:
                break
            append_first(need_id, CandidateDomain.PROPOSITION)
        domain_order = None

    if domain_order is None:
        for item in available:
            if len(selected) >= max_results:
                break
            if item.candidate not in selected_keys:
                selected.append(item)
                selected_keys.add(item.candidate)
    else:
        for domain in domain_order:
            for item in available:
                if len(selected) >= max_results:
                    break
                if item.candidate.domain == domain and item.candidate not in selected_keys:
                    selected.append(item)
                    selected_keys.add(item.candidate)

    return _LaneAllocation(candidates=tuple(selected))


def _document_neighbor_seed_ids(
    candidates: tuple[FusedCandidate, ...],
) -> frozenset[EvidenceId]:
    """Expand only ranked content candidates, never exact or title-navigation hits."""

    return frozenset(
        EvidenceId(item.candidate.canonical_id)
        for item in candidates
        if item.candidate.domain == CandidateDomain.EVIDENCE
        and not any(receipt.pathway == RetrievalPathway.EXACT for receipt in item.receipts)
        and not any(
            "document_title_navigation" in receipt.feature_codes for receipt in item.receipts
        )
    )


class PostgresRetrieval:
    """Authorized, deterministic Retrieval over canonical PostgreSQL records."""

    def __init__(
        self,
        connect: ConnectionFactory,
        *,
        candidate_backend: CandidateSearchBackend | None = None,
        clock: Clock | None = None,
        in_write_transaction: Callable[[], bool] | None = None,
    ) -> None:
        self._connect = connect
        self._candidate_backend = candidate_backend
        self._clock = clock
        self._in_write_transaction = in_write_transaction or (lambda: False)

    def _prepare_read(self, cursor: Any, *, in_write_transaction: bool = False) -> None:
        if not (in_write_transaction or self._in_write_transaction()):
            _read_only_repeatable(cursor)

    def freeze_snapshot(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        scope_id: RunId,
        *,
        snapshot: RetrievalSnapshot | None = None,
    ) -> RetrievalSnapshot:
        """Capture authorized cutoffs without acquiring or issuing company material."""
        _same_tenant(tenant_id, principal)
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._prepare_read(cursor)
            if snapshot is None:
                snapshot = self._pin_candidate_backend(
                    tenant_id,
                    _freeze_snapshot(
                        cursor,
                        tenant_id,
                        principal,
                        scope_id,
                        frozen_at=None if self._clock is None else self._clock.now(),
                    ),
                )
            else:
                _validate_snapshot(cursor, tenant_id, principal, snapshot)
            _validate_retrieval_versions(snapshot)
            return snapshot

    def context_for_evidence(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        scope_id: RunId,
        evidence_id: EvidenceId,
    ) -> ContextBundle:
        """Issue a native journal context for an exact original that was already selected."""
        _same_tenant(tenant_id, principal)
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._prepare_read(cursor)
            snapshot = _freeze_snapshot(
                cursor,
                tenant_id,
                principal,
                scope_id,
                frozen_at=None if self._clock is None else self._clock.now(),
            )
            state = _load_candidate_state(
                cursor,
                tenant_id,
                principal,
                snapshot,
                proposition_ids=frozenset(),
                evidence_ids=frozenset({evidence_id}),
                required_object_ids=frozenset(),
                include_historical=False,
            )
        if evidence_id not in state.evidence:
            raise RetrievalNotFound("Native journal original is no longer accessible")
        return _assemble_context(
            tenant_id=tenant_id,
            mode=BootstrapMode.ASSIMILATION,
            snapshot=snapshot,
            state=state,
            query="",
            trigger_evidence_ids=(evidence_id,),
            previous_evidence_id=None,
            reconciliation_instruction=None,
            requested_object_ids=frozenset(),
            directly_affected_ids=frozenset(),
            reconciliation_coverage=None,
            include_historical=False,
            strict_object_filter=False,
            budget=RetrievalBudget(),
            initial_omissions=("Only the selected original was loaded for native publication.",),
            planned_propositions={},
            planned_evidence={},
        )

    def bootstrap(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        request: BootstrapRequest,
        *,
        in_write_transaction: bool = False,
    ) -> ContextBundle:
        # Trusted atomic writers may borrow their existing REPEATABLE READ transaction.
        # They own its isolation and lifetime; ordinary retrieval remains read-only.
        _same_tenant(tenant_id, principal)
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._prepare_read(cursor, in_write_transaction=in_write_transaction)
            if request.snapshot is None:
                canonical_snapshot = _freeze_snapshot(
                    cursor,
                    tenant_id,
                    principal,
                    request.scope_id,
                    frozen_at=None if self._clock is None else self._clock.now(),
                )
                snapshot = self._pin_candidate_backend(tenant_id, canonical_snapshot)
            else:
                _validate_snapshot(cursor, tenant_id, principal, request.snapshot)
                snapshot = request.snapshot
            _validate_retrieval_versions(snapshot)
            return self._bounded_bootstrap(
                cursor,
                tenant_id,
                principal,
                snapshot,
                request,
                in_write_transaction=in_write_transaction,
            )

    def _bounded_bootstrap(
        self,
        cursor: Any,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        request: BootstrapRequest,
        *,
        in_write_transaction: bool = False,
    ) -> ContextBundle:
        current_trigger_ids = request.all_trigger_evidence_ids
        trigger_ids = frozenset(
            {
                *current_trigger_ids,
                *(
                    (request.previous_evidence_id,)
                    if request.previous_evidence_id is not None
                    else ()
                ),
            }
        )
        direct_ids = {
            *request.directly_affected_proposition_ids,
            *(
                ()
                if request.reconciliation_coverage is None
                else request.reconciliation_coverage.pending_target_ids
            ),
        }
        if request.previous_evidence_id is not None:
            direct_ids.update(
                _propositions_linked_to_evidence(
                    cursor,
                    tenant_id,
                    principal,
                    snapshot,
                    request.previous_evidence_id,
                )
            )
        seed_state = _load_candidate_state(
            cursor,
            tenant_id,
            principal,
            snapshot,
            proposition_ids=frozenset(direct_ids),
            evidence_ids=trigger_ids,
            required_object_ids=frozenset(request.object_ids),
            include_historical=True,
        )
        if trigger_ids - set(seed_state.evidence):
            raise RetrievalNotFound(
                "bootstrap Evidence is absent, inaccessible, or outside the snapshot"
            )
        if set(request.object_ids) - set(seed_state.objects):
            raise RetrievalNotFound(
                "bootstrap Object is absent, inaccessible, or outside the snapshot"
            )
        if request.mode == BootstrapMode.RECONCILIATION and direct_ids - set(
            seed_state.propositions
        ):
            raise RetrievalNotFound(
                "mandatory reconciliation target is absent, inaccessible, or outside the snapshot"
            )

        requested_scope = resolve_object_scope(
            cursor,
            tenant_id,
            snapshot.object_cutoff_version,
            request.object_ids,
            principal=principal,
            evidence_cutoff_sequence=snapshot.evidence_cutoff_sequence,
        )
        requested_representatives = {
            requested_scope.representative_for(item) for item in request.object_ids
        }
        required_object_ids = frozenset(requested_representatives)
        trigger_object_groups = tuple(
            seed_state.evidence[evidence_id].object_ids for evidence_id in current_trigger_ids
        )
        query = _bootstrap_query(request, seed_state)
        programs, exact_ids = _bootstrap_programs(
            tenant_id,
            snapshot,
            query,
            seed_state,
            trigger_ids,
            frozenset(direct_ids),
            required_object_ids,
            trigger_object_groups,
            vector_available=snapshot.candidate_backend is not None,
        )
        object_scope = resolve_object_scope(
            cursor,
            tenant_id,
            snapshot.object_cutoff_version,
            (
                object_id
                for program in programs
                for object_id in (*program.hard_object_ids, *program.soft_object_ids)
            ),
            principal=principal,
            evidence_cutoff_sequence=snapshot.evidence_cutoff_sequence,
        )
        candidate_limit = min(200, max(20, request.budget.max_results * 4))
        backend = self._backend_candidates(
            tenant_id,
            principal,
            query,
            snapshot,
            include_historical=True,
            required_object_ids=tuple(sorted(required_object_ids, key=str)),
            max_candidates=candidate_limit,
        )
        executions: list[ProgramExecution] = []
        canonical_programs: list[RetrievalProgram] = []
        for program in programs:
            if program.pathway == RetrievalPathway.VECTOR:
                executions.append(_vector_execution(program, backend))
            else:
                canonical_programs.append(program)
        if canonical_programs and in_write_transaction:
            # A borrowed writer connection cannot run concurrent nested savepoints.
            executions.extend(
                execute_canonical_program(
                    cursor,
                    tenant_id,
                    principal,
                    snapshot,
                    program,
                    exact_ids=exact_ids,
                    object_scope=object_scope,
                    max_candidates=candidate_limit,
                )
                for program in canonical_programs
            )
        elif canonical_programs:
            with ThreadPoolExecutor(
                max_workers=min(MAX_PROGRAM_WORKERS, len(canonical_programs)),
                thread_name_prefix="fyralis-bootstrap",
            ) as executor:
                executions.extend(
                    executor.map(
                        lambda program: self._execute_canonical_program(
                            tenant_id,
                            principal,
                            snapshot,
                            program,
                            exact_ids=exact_ids,
                            object_scope=object_scope,
                            max_candidates=candidate_limit,
                        ),
                        canonical_programs,
                    )
                )
        fused = fuse(tuple(receipt for item in executions for receipt in item.receipts))
        selected_candidates = fused[:candidate_limit]
        candidate_proposition_ids = frozenset(
            PropositionId(item.candidate.canonical_id)
            for item in selected_candidates
            if item.candidate.domain == CandidateDomain.PROPOSITION
        )
        candidate_evidence_ids = frozenset(
            EvidenceId(item.candidate.canonical_id)
            for item in selected_candidates
            if item.candidate.domain == CandidateDomain.EVIDENCE
        )
        thread_context: tuple[EvidenceId, ...] = ()
        thread_truncated = False
        if request.mode == BootstrapMode.ASSIMILATION:
            thread_context, thread_truncated = _load_thread_context(
                cursor, tenant_id, principal, snapshot, tuple(current_trigger_ids)
            )
        document_neighbors = _load_document_neighbors(
            cursor,
            tenant_id,
            principal,
            snapshot,
            _document_neighbor_seed_ids(selected_candidates),
        )
        neighbor_evidence_ids = frozenset(
            evidence_id for neighbors in document_neighbors.values() for evidence_id in neighbors
        )
        state = _load_candidate_state(
            cursor,
            tenant_id,
            principal,
            snapshot,
            proposition_ids=frozenset({*candidate_proposition_ids, *direct_ids}),
            evidence_ids=frozenset(
                {
                    *candidate_evidence_ids,
                    *neighbor_evidence_ids,
                    *trigger_ids,
                    *thread_context,
                }
            ),
            required_object_ids=required_object_ids,
            include_historical=True,
        )
        query_tokens = _tokens(query)
        planned_propositions: dict[PropositionId, _Scored] = {}
        for item in selected_candidates:
            if item.candidate.domain != CandidateDomain.PROPOSITION:
                continue
            proposition_id = PropositionId(item.candidate.canonical_id)
            proposition = state.propositions.get(proposition_id)
            if proposition is None:
                continue
            reasons: list[RetrievalReason] = []
            if required_object_ids and required_object_ids <= proposition.object_ids:
                reasons.append(RetrievalReason.OBJECT_INTERSECTION)
            if query_tokens & _tokens(proposition.meaning):
                reasons.append(RetrievalReason.LEXICAL)
            if any(receipt.pathway == RetrievalPathway.VECTOR for receipt in item.receipts):
                reasons.append(RetrievalReason.OPTIONAL_ACCELERATION)
            planned_propositions[proposition_id] = _Scored(
                score=item.score,
                reasons=_dedupe_reasons(reasons),
            )
        trigger_sources = {
            state.evidence[item].source_id for item in trigger_ids if item in state.evidence
        }
        direct_history = _history_closure(state.propositions, frozenset(direct_ids))
        for proposition_id, proposition in state.propositions.items():
            planned = planned_propositions.get(proposition_id)
            reasons = [] if planned is None else list(planned.reasons)
            score = 0 if planned is None else planned.score
            if proposition_id in direct_ids:
                reasons.append(RetrievalReason.DIRECT_TARGET)
                score = max(score, EXACT_BOOTSTRAP_SCORE)
            if proposition_id in direct_history:
                reasons.append(RetrievalReason.SUCCESSOR_HISTORY)
                score = max(score, EXACT_BOOTSTRAP_SCORE - 1)
            if proposition.evidence_ids & trigger_ids:
                reasons.append(RetrievalReason.PROVENANCE)
                score = max(score, EXACT_BOOTSTRAP_SCORE - 2)
            linked_sources = {
                state.evidence[evidence_id].source_id
                for evidence_id in proposition.evidence_ids
                if evidence_id in state.evidence
            }
            if trigger_sources & linked_sources:
                reasons.append(RetrievalReason.SOURCE_LOCAL)
            if reasons:
                planned_propositions[proposition_id] = _Scored(
                    score=score,
                    reasons=_dedupe_reasons(reasons),
                )
        for proposition_id, planned in tuple(planned_propositions.items()):
            if not planned.reasons:
                planned_propositions[proposition_id] = _Scored(
                    score=planned.score,
                    reasons=(RetrievalReason.FUSED,),
                )
        planned_evidence: dict[EvidenceId, _Scored] = {}
        for item in selected_candidates:
            if item.candidate.domain != CandidateDomain.EVIDENCE:
                continue
            evidence_id = EvidenceId(item.candidate.canonical_id)
            evidence = state.evidence.get(evidence_id)
            if evidence is None:
                continue
            reasons = []
            if required_object_ids and required_object_ids <= evidence.object_ids:
                reasons.append(RetrievalReason.OBJECT_INTERSECTION)
            if query_tokens & _tokens(evidence.content):
                reasons.append(RetrievalReason.LEXICAL)
            if evidence.source_id in trigger_sources:
                reasons.append(RetrievalReason.SOURCE_LOCAL)
            if any(receipt.pathway == RetrievalPathway.VECTOR for receipt in item.receipts):
                reasons.append(RetrievalReason.OPTIONAL_ACCELERATION)
            reasons.append(RetrievalReason.RECENT_EVIDENCE)
            if request.mode != BootstrapMode.ANSWER:
                reasons.append(RetrievalReason.COUNTEREVIDENCE_CANDIDATE)
            planned_evidence[evidence_id] = _Scored(
                score=item.score,
                reasons=_dedupe_reasons(reasons),
            )
        bootstrap_allocation = _allocate_optional_lanes(
            fused,
            mode=request.mode,
            proposition_ids=frozenset(planned_propositions),
            evidence_ids=frozenset(planned_evidence),
            required_proposition_ids=frozenset(direct_ids),
            required_evidence_ids=trigger_ids,
            max_results=request.budget.max_results,
        )
        for ordinal, item in enumerate(bootstrap_allocation.candidates):
            score = SEARCH_FAIR_SCORE - ordinal
            if item.candidate.domain == CandidateDomain.PROPOSITION:
                proposition_id = PropositionId(item.candidate.canonical_id)
                planned = planned_propositions[proposition_id]
                planned_propositions[proposition_id] = _Scored(
                    score=score,
                    reasons=planned.reasons,
                )
            else:
                evidence_id = EvidenceId(item.candidate.canonical_id)
                planned = planned_evidence[evidence_id]
                planned_evidence[evidence_id] = _Scored(
                    score=score,
                    reasons=planned.reasons,
                )
        for evidence_id in thread_context:
            planned_evidence[evidence_id] = _Scored(
                score=EXACT_BOOTSTRAP_SCORE,
                reasons=(RetrievalReason.SOURCE_CONTEXT,),
            )
        return _assemble_context(
            tenant_id=tenant_id,
            mode=request.mode,
            snapshot=snapshot,
            state=state,
            query=query,
            trigger_evidence_ids=current_trigger_ids,
            previous_evidence_id=request.previous_evidence_id,
            reconciliation_instruction=request.reconciliation_instruction,
            requested_object_ids=required_object_ids,
            directly_affected_ids=frozenset(request.directly_affected_proposition_ids),
            reconciliation_coverage=request.reconciliation_coverage,
            include_historical=True,
            strict_object_filter=request.mode == BootstrapMode.ANSWER and bool(request.object_ids),
            budget=request.budget,
            initial_omissions=(
                *_candidate_backend_omissions(snapshot),
                *_execution_omissions(executions),
                *((BOOTSTRAP_LEXICAL_OMISSION,) if _bootstrap_lexical_text(query) != query else ()),
                *(
                    ("Slack thread context omitted older replies outside its bounded window",)
                    if thread_truncated
                    else ()
                ),
            ),
            planned_propositions=planned_propositions,
            planned_evidence=planned_evidence,
            exclude_linked_planned_evidence=True,
            document_neighbors=document_neighbors,
            priority_evidence_ids=thread_context,
        )

    def search(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        request: SearchRequest,
    ) -> SearchResultBundle:
        return self._search(tenant_id, principal, request)[0]

    def search_with_source_pages(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        request: SearchRequest,
    ) -> tuple[SearchResultBundle, tuple[SourceReadPage, ...]]:
        """Issue canonical page proofs only for explicitly selected, fully emitted sources."""
        result, pages, _, _ = self._search(tenant_id, principal, request, source_pages=True)
        return result, pages

    def _search_with_replay_and_exposure(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        request: SearchRequest,
        *,
        source_pages: bool = True,
    ) -> tuple[
        SearchResultBundle,
        tuple[SourceReadPage, ...],
        SearchReplayPayload,
        CanonicalExposure,
        _PreparedEvidenceHydration,
    ]:
        """Hand off the Search's own authorized material, not a second original read."""
        result, pages, exposure, state = self._search(
            tenant_id,
            principal,
            request,
            source_pages=source_pages,
        )
        originals = _PreparedEvidenceHydration(
            tenant_id,
            principal,
            request.snapshot,
            state,
        ).select(tuple(item.evidence_id for item in exposure.evidence))
        return result, pages, _replay_payload_from_exposure(result, exposure), exposure, originals

    def _search(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        request: SearchRequest,
        *,
        source_pages: bool = False,
    ) -> tuple[SearchResultBundle, tuple[SourceReadPage, ...], CanonicalExposure, _State]:
        _same_tenant(tenant_id, principal)
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._prepare_read(cursor)
            _validate_snapshot(cursor, tenant_id, principal, request.snapshot)
            _validate_retrieval_versions(request.snapshot)
            (
                object_lexicon,
                source_lexicon,
                actor_lexicon,
                hard_object_ids,
            ) = _load_search_lexicons(
                cursor,
                tenant_id,
                principal,
                request.snapshot,
                request,
            )
            source_scopes: dict[str, str] = {}
            exact_sources, unavailable_source_questions = _exact_source_reads(
                cursor, tenant_id, principal, request, source_scopes=source_scopes
            )
            exact_sources.update(
                read_linked_work_originals(
                    cursor,
                    tenant_id,
                    principal,
                    request,
                    tuple(
                        question
                        for question in request.questions
                        if question not in exact_sources
                        and question not in unavailable_source_questions
                    ),
                )
            )
            frames = compile_questions(
                request.questions,
                request.anchors,
                frozen_at=request.snapshot.frozen_at,
                objects=object_lexicon,
                sources=source_lexicon,
                actors=actor_lexicon,
                trusted_hard_object_ids=tuple(sorted(str(item) for item in hard_object_ids)),
                exact_evidence_by_question=exact_sources,
            )
            program_sets = tuple(
                (
                    ProgramSet(need_id=frame.need_id, frame_digest=frame.frame_digest, programs=())
                    if frame.full_text in unavailable_source_questions
                    else generate_programs(
                        frame,
                        vector_available=request.snapshot.candidate_backend is not None,
                    )
                )
                for frame in frames
            )
            # A resolved direct read must not be displaced or padded by topical matches.
            program_sets = tuple(
                programs.model_copy(
                    update={
                        "programs": tuple(
                            p
                            for p in programs.programs
                            if p.pathway == RetrievalPathway.EXACT
                            and p.candidate_domain == CandidateDomain.EVIDENCE
                        )
                    }
                )
                if frame.full_text in exact_sources
                else programs
                for frame, programs in zip(frames, program_sets, strict=True)
            )
            object_scope = resolve_object_scope(
                cursor,
                tenant_id,
                request.snapshot.object_cutoff_version,
                (
                    object_id
                    for frame in frames
                    for object_id in (*frame.hard_object_ids, *frame.soft_object_ids)
                ),
                principal=principal,
                evidence_cutoff_sequence=request.snapshot.evidence_cutoff_sequence,
            )
            exact_ids = _resolve_exact_handles(
                cursor,
                tenant_id,
                principal,
                request.snapshot,
                frames,
            )
            executions: list[ProgramExecution] = []
            canonical_programs: list[RetrievalProgram] = []
            backend_by_need: dict[str, CandidateBackendResult | None] = {}
            for frame in frames:
                if (
                    frame.full_text in exact_sources
                    or frame.full_text in unavailable_source_questions
                ):
                    backend_by_need[frame.need_id] = None
                    continue
                backend_by_need[frame.need_id] = self._backend_candidates(
                    tenant_id,
                    principal,
                    frame.full_text,
                    request.snapshot,
                    include_historical=any(item.value == "history" for item in frame.hints),
                    required_object_ids=tuple(ObjectId(item) for item in frame.hard_object_ids),
                    max_candidates=min(200, max(20, request.budget.max_results * 4)),
                )
            for program_set in program_sets:
                backend = backend_by_need[program_set.need_id]
                for program in program_set.programs:
                    if program.pathway == RetrievalPathway.VECTOR:
                        execution = _vector_execution(program, backend)
                        executions.append(execution)
                    else:
                        canonical_programs.append(program)
            if canonical_programs:
                with ThreadPoolExecutor(
                    max_workers=min(MAX_PROGRAM_WORKERS, len(canonical_programs)),
                    thread_name_prefix="fyralis-retrieval",
                ) as executor:
                    executions.extend(
                        executor.map(
                            lambda program: self._execute_canonical_program(
                                tenant_id,
                                principal,
                                request.snapshot,
                                program,
                                exact_ids=exact_ids,
                                object_scope=object_scope,
                                max_candidates=min(200, max(20, request.budget.max_results * 4)),
                            ),
                            canonical_programs,
                        )
                    )
            executions.sort(key=lambda item: item.program_id)
            # Source reads are a bounded document scope, not mandatory admission
            # of every section. Keep their document/topic order through fusion.
            source_order = {
                program.program_id: {
                    exact_ids[handle]: rank
                    for rank, handle in enumerate(exact_sources[frame.full_text], 1)
                    if handle in exact_ids
                }
                for frame, programs in zip(frames, program_sets, strict=True)
                if frame.full_text in exact_sources
                for program in programs.programs
            }
            executions = [
                replace(
                    execution,
                    receipts=tuple(
                        replace(
                            receipt,
                            rank=source_order[execution.program_id].get(
                                receipt.candidate.canonical_id, receipt.rank
                            ),
                        )
                        for receipt in execution.receipts
                    ),
                )
                if execution.program_id in source_order
                else execution
                for execution in executions
            ]
            receipts = [receipt for execution in executions for receipt in execution.receipts]
            per_need_candidate_limit = min(
                200,
                max(20, request.budget.max_results * 4),
            )
            fused_by_need = {
                need_id: items[:per_need_candidate_limit]
                for need_id, items in fuse_by_need(tuple(receipts)).items()
            }
            fused = merge_round_robin(
                fused_by_need,
                limit=per_need_candidate_limit * len(frames),
            )
            fair_scores = {
                item.candidate: SEARCH_FAIR_SCORE - ordinal for ordinal, item in enumerate(fused)
            }
            historical_program_ids = frozenset(
                program.program_id
                for program_set in program_sets
                for program in program_set.programs
                if program.include_historical
            )
            historical_seed_ids = frozenset(
                PropositionId(item.candidate.canonical_id)
                for item in fused
                if item.candidate.domain == CandidateDomain.PROPOSITION
                and any(receipt.program_id in historical_program_ids for receipt in item.receipts)
            )
            document_neighbors = _load_document_neighbors(
                cursor,
                tenant_id,
                principal,
                request.snapshot,
                _document_neighbor_seed_ids(fused),
            )
            source_parents = _load_source_parents(
                cursor,
                tenant_id,
                principal,
                request.snapshot,
                tuple(
                    EvidenceId(item.candidate.canonical_id)
                    for item in fused
                    if item.candidate.domain == CandidateDomain.EVIDENCE
                ),
            )
            neighbor_evidence_ids = frozenset(source_parents.values()) | frozenset(
                evidence_id
                for neighbors in document_neighbors.values()
                for evidence_id in neighbors
            )
            state = _load_candidate_state(
                cursor,
                tenant_id,
                principal,
                request.snapshot,
                proposition_ids=frozenset(
                    PropositionId(item.candidate.canonical_id)
                    for item in fused
                    if item.candidate.domain == CandidateDomain.PROPOSITION
                ),
                evidence_ids=frozenset(
                    {
                        *(
                            EvidenceId(item.candidate.canonical_id)
                            for item in fused
                            if item.candidate.domain == CandidateDomain.EVIDENCE
                        ),
                        *neighbor_evidence_ids,
                        *(
                            EvidenceId(canonical_id)
                            for handle, canonical_id in exact_ids.items()
                            if handle.kind == HandleKind.EVIDENCE
                        ),
                    }
                ),
                required_object_ids=hard_object_ids,
                include_historical=bool(historical_seed_ids),
                historical_seed_ids=historical_seed_ids,
            )
            planned_propositions = {
                PropositionId(item.candidate.canonical_id): _Scored(
                    score=fair_scores[item.candidate],
                    reasons=_pathway_reasons(item.receipts),
                )
                for item in fused
                if item.candidate.domain == CandidateDomain.PROPOSITION
                and PropositionId(item.candidate.canonical_id) in state.propositions
            }
            planned_evidence = {
                EvidenceId(item.candidate.canonical_id): _Scored(
                    score=fair_scores[item.candidate],
                    reasons=_pathway_reasons(item.receipts),
                )
                for item in fused
                if item.candidate.domain == CandidateDomain.EVIDENCE
                and EvidenceId(item.candidate.canonical_id) in state.evidence
            }
            required_evidence_ids = frozenset(
                EvidenceId(canonical_id)
                for handle, canonical_id in exact_ids.items()
                if handle.kind == HandleKind.EVIDENCE
                and handle not in {h for handles in exact_sources.values() for h in handles}
            )
            required_proposition_ids = frozenset(
                PropositionId(canonical_id)
                for handle, canonical_id in exact_ids.items()
                if handle.kind == HandleKind.PROPOSITION
            )
            lane_allocation = _allocate_optional_lanes(
                fused,
                mode=request.anchors.mode,
                proposition_ids=frozenset(planned_propositions),
                evidence_ids=frozenset(planned_evidence),
                required_proposition_ids=required_proposition_ids,
                required_evidence_ids=required_evidence_ids,
                max_results=request.budget.max_results,
            )
            fair_optional_window = lane_allocation.candidates
            fair_optional_proposition_ids = lane_allocation.proposition_ids
            fair_optional_evidence_ids = lane_allocation.evidence_ids
            history_expansion_allowance = request.budget.max_results - len(fair_optional_window)
            proposition_limit, evidence_limit = lane_allocation.domain_limits
            planned_domain_limits = (
                proposition_limit + history_expansion_allowance,
                evidence_limit,
            )
            context = _assemble_context(
                tenant_id=tenant_id,
                mode=BootstrapMode.ANSWER,
                snapshot=request.snapshot,
                state=state,
                query="\n".join(request.questions),
                trigger_evidence_ids=(),
                previous_evidence_id=None,
                reconciliation_instruction=None,
                requested_object_ids=hard_object_ids,
                directly_affected_ids=frozenset(),
                reconciliation_coverage=None,
                include_historical=bool(historical_seed_ids),
                strict_object_filter=bool(request.hard_object_handles),
                budget=request.budget,
                initial_omissions=(
                    *_candidate_backend_omissions(request.snapshot),
                    *_execution_omissions(executions),
                ),
                planned_propositions=planned_propositions,
                planned_evidence=planned_evidence,
                required_evidence_ids=required_evidence_ids,
                required_proposition_ids=required_proposition_ids,
                planned_domain_limits=planned_domain_limits,
                historical_seed_ids=historical_seed_ids,
                fair_optional_proposition_ids=fair_optional_proposition_ids,
                fair_optional_evidence_ids=fair_optional_evidence_ids,
                history_expansion_allowance=history_expansion_allowance,
                document_neighbors=document_neighbors,
                source_parents=source_parents,
                source_read_evidence_ids=frozenset(
                    EvidenceId(exact_ids[handle])
                    for handles in exact_sources.values()
                    for handle in handles
                    if handle in exact_ids
                ),
            )
            result_count = len(
                {
                    *(item.handle for item in context.propositions),
                    *context.evidence_candidates,
                    *context.counterevidence_candidates,
                }
            )
            returned = {
                *(item.handle for item in context.propositions),
                *context.evidence_candidates,
                *context.counterevidence_candidates,
            }
            by_need = relevant_by_need(fused)
            need_by_program = {
                program.program_id: program_set.need_id
                for program_set in program_sets
                for program in program_set.programs
            }
            executions_by_need = {
                frame.need_id: tuple(
                    item for item in executions if need_by_program[item.program_id] == frame.need_id
                )
                for frame in frames
            }
            information_needs = tuple(
                _information_need_result(
                    tenant_id,
                    request.snapshot,
                    frame,
                    program_set,
                    executions_by_need[frame.need_id],
                    by_need.get(frame.need_id, ()),
                    returned,
                    context.budget_report.truncated,
                    fair_optional_evidence_ids,
                    context.retrieval_coverage.omissions,
                    (
                        ("source_read_unavailable",)
                        if frame.full_text in unavailable_source_questions
                        else ()
                    ),
                )
                for frame, program_set in zip(frames, program_sets, strict=True)
            )
            result = SearchResultBundle(
                source_read_scopes=source_scopes,
                request=request,
                results=context,
                information_needs=information_needs,
                plan_digest=plan_digest(program_sets),
                result_count=result_count,
                searched_sources=context.retrieval_coverage.searched_sources,
                cutoff=request.snapshot,
                coverage_limitations=context.retrieval_coverage,
                why_retrieved=context.why_retrieved,
                budget_consumed=context.budget_report,
            )
            pages: list[SourceReadPage] = []
            if source_pages:
                emitted = {item.handle: item for item in context.visible_evidence}
                for locator in dict.fromkeys(request.source_reads):
                    scope_request = request.model_copy(update={"source_reads": (locator,)})
                    scopes, _ = _exact_source_reads(
                        cursor, tenant_id, principal, scope_request, complete=True
                    )
                    handles = scopes[request.questions[0]]
                    ids = _resolve_context_handles(
                        cursor, tenant_id, principal, request.snapshot, handles, HandleKind.EVIDENCE
                    )
                    by_handle = {
                        _handle(
                            tenant_id, request.snapshot, HandleKind.EVIDENCE, str(identifier)
                        ): EvidenceId(identifier)
                        for identifier in ids
                    }
                    ordered = tuple(by_handle[handle] for handle in handles)
                    offset = 0
                    while offset < len(ordered):
                        selected = ordered[offset : offset + 6]
                        if any(
                            identifier not in state.evidence
                            or _handle(
                                tenant_id, request.snapshot, HandleKind.EVIDENCE, str(identifier)
                            )
                            not in emitted
                            for identifier in selected
                        ):
                            break  # Membership alone cannot certify an unread body.
                        page = _source_page(
                            tenant_id,
                            request.snapshot,
                            locator,
                            ordered,
                            offset,
                            lambda selected: _hydrate_state_evidence(
                                tenant_id, request.snapshot, state, selected
                            ),
                            source_scope_id=source_scopes[locator],
                        )
                        if any(emitted.get(item.handle) != item for item in page.context.evidence):
                            break
                        pages.append(page)
                        if page.next_offset is None:
                            break
                        offset = page.next_offset
            return (
                result,
                tuple(pages),
                _canonical_exposure_from_state(tenant_id, context, state),
                state,
            )

    def expose(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        context: ContextBundle,
        *,
        _known_exposure: CanonicalExposure | None = None,
    ) -> CanonicalExposure:
        """Resolve issued handles for trusted runtime code, never for the model."""
        return self._expose(
            tenant_id, principal, context, historical=False, _known_exposure=_known_exposure
        )

    def expose_historical(
        self, tenant_id: TenantId, principal: PrincipalContext, context: ContextBundle
    ) -> CanonicalExposure:
        """Recover frozen mappings; caller must reauthorize every canonical input today."""
        return self._expose(tenant_id, principal, context, historical=True)

    def _expose(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        context: ContextBundle,
        *,
        historical: bool,
        _known_exposure: CanonicalExposure | None = None,
    ) -> CanonicalExposure:
        return self._expose_many(
            tenant_id,
            principal,
            (context,),
            historical=historical,
            _known_exposure=_known_exposure,
        )[0]

    def _expose_many(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        contexts: tuple[ContextBundle, ...],
        *,
        historical: bool,
        _known_exposure: CanonicalExposure | None = None,
    ) -> tuple[CanonicalExposure, ...]:
        """Read a shared frozen namespace once, retaining each context's own projection."""
        _same_tenant(tenant_id, principal)
        groups: dict[str, list[tuple[int, ContextBundle]]] = {}
        for index, context in enumerate(contexts):
            if context.tenant_id != tenant_id:
                raise RetrievalHandleError("context tenant does not match exposure tenant")
            groups.setdefault(context.snapshot.model_dump_json(), []).append((index, context))
        results: dict[int, CanonicalExposure] = {}
        for group in groups.values():
            snapshot = group[0][1].snapshot
            known = (
                _known_exposure
                if _known_exposure is not None and _known_exposure.snapshot == snapshot
                else None
            )
            with (
                self._connect() as connection,
                connection.transaction(),
                connection.cursor(row_factory=dict_row) as cursor,
            ):
                self._prepare_read(cursor)
                _validate_snapshot(cursor, tenant_id, principal, snapshot, historical=historical)
                evidence_ids = _resolve_context_handles(
                    cursor,
                    tenant_id,
                    principal,
                    snapshot,
                    tuple(dict.fromkeys(e.handle for _, c in group for e in c.visible_evidence)),
                    HandleKind.EVIDENCE,
                    _known_ids=tuple(str(e.evidence_id) for e in known.evidence) if known else (),
                )
                proposition_ids = _resolve_context_handles(
                    cursor,
                    tenant_id,
                    principal,
                    snapshot,
                    tuple(dict.fromkeys(p.handle for _, c in group for p in c.propositions)),
                    HandleKind.PROPOSITION,
                    _known_ids=tuple(str(p.proposition_id) for p in known.propositions)
                    if known
                    else (),
                )
                object_ids = _resolve_context_handles(
                    cursor,
                    tenant_id,
                    principal,
                    snapshot,
                    tuple(dict.fromkeys(o.handle for _, c in group for o in c.resolved_objects)),
                    HandleKind.OBJECT,
                    _known_ids=tuple(str(o.object_id) for o in known.objects) if known else (),
                )
                state = _load_candidate_state(
                    cursor,
                    tenant_id,
                    principal,
                    snapshot,
                    proposition_ids=frozenset(PropositionId(i) for i in proposition_ids),
                    evidence_ids=frozenset(EvidenceId(i) for i in evidence_ids),
                    required_object_ids=frozenset(ObjectId(i) for i in object_ids),
                    include_historical=True,
                )
            for index, context in group:
                results[index] = _canonical_exposure_from_state(tenant_id, context, state)
        return tuple(results[i] for i in range(len(contexts)))

    def document_neighbor_ids(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        handles: tuple[RunHandle, ...],
    ) -> dict[str, tuple[EvidenceId, ...]]:
        """Exact adjacent sections, within the frozen revision and current authority."""
        _same_tenant(tenant_id, principal)
        if (
            not 1 <= len(handles) <= 8
            or len(set(handles)) != len(handles)
            or any(handle.kind != HandleKind.EVIDENCE for handle in handles)
        ):
            raise RetrievalHandleError(
                "document reads require one to eight unique Evidence handles"
            )
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._prepare_read(cursor)
            _validate_snapshot(cursor, tenant_id, principal, snapshot)
            identifiers = tuple(
                EvidenceId(value)
                for value in _resolve_context_handles(
                    cursor, tenant_id, principal, snapshot, handles, HandleKind.EVIDENCE
                )
            )
            state = _load_candidate_state(
                cursor,
                tenant_id,
                principal,
                snapshot,
                proposition_ids=frozenset(),
                evidence_ids=frozenset(identifiers),
                required_object_ids=frozenset(),
                include_historical=False,
            )
            if set(state.evidence) != set(identifiers):
                raise RetrievalHandleError("document seed is incomplete or unauthorized")
            neighbors = _load_document_neighbors(
                cursor, tenant_id, principal, snapshot, identifiers
            )
            return {
                _handle(
                    tenant_id, snapshot, HandleKind.EVIDENCE, str(identifier)
                ).token: neighbors.get(identifier, ())
                for identifier in identifiers
            }

    def _resolve_evidence_handles(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        handles: tuple[RunHandle, ...],
        *,
        _known_exposure: CanonicalExposure | None = None,
    ) -> tuple[EvidenceId, ...]:
        """Resolve exact IDs with current authority, without loading original bodies."""
        _same_tenant(tenant_id, principal)
        if len(handles) != len(set(handles)) or any(h.kind != HandleKind.EVIDENCE for h in handles):
            raise RetrievalHandleError("exact Evidence hydration requires unique Evidence handles")
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            self._prepare_read(cursor)
            _validate_snapshot(cursor, tenant_id, principal, snapshot)
            identifiers = _resolve_context_handles(
                cursor,
                tenant_id,
                principal,
                snapshot,
                handles,
                HandleKind.EVIDENCE,
                _known_ids=tuple(str(item.evidence_id) for item in _known_exposure.evidence)
                if _known_exposure is not None and _known_exposure.snapshot == snapshot
                else (),
            )
        return tuple(EvidenceId(value) for value in identifiers)

    def hydrate_evidence_handles(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        handles: tuple[RunHandle, ...],
    ) -> EvidenceHydration:
        """Resolve issued opaque references, then use the existing authorized exact reader."""
        return self.hydrate_evidence(
            tenant_id,
            principal,
            snapshot,
            self._resolve_evidence_handles(tenant_id, principal, snapshot, handles),
        )

    def hydrate_evidence(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        evidence_ids: tuple[EvidenceId, ...],
    ) -> EvidenceHydration:
        """Hydrate exact frozen Evidence IDs for a trusted, already-bounded caller."""

        return self._prepare_evidence_hydration(
            tenant_id,
            principal,
            snapshot,
            evidence_ids,
        )[0]

    def hydrate_historical_evidence(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        evidence_ids: tuple[EvidenceId, ...],
    ) -> EvidenceHydration:
        """Read frozen originals with today's access; never admit a fresh model request."""
        return self._prepare_evidence_hydration(
            tenant_id,
            principal,
            snapshot,
            evidence_ids,
            historical=True,
        )[0]

    def _prepare_evidence_hydration(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        evidence_ids: tuple[EvidenceId, ...],
        *,
        previous: _PreparedEvidenceHydration | None = None,
        historical: bool = False,
    ) -> tuple[EvidenceHydration, _PreparedEvidenceHydration]:
        """Extend exact originals only after the caller's fresh canonical/access check.

        Public hydration never supplies a previous view. The batch workspace alone
        supplies one after checking its revision; recovery/publication load afresh.
        Raw sequence metadata preserves full-hydration ordering when an older original
        is read later. Do not use a previously rendered/truncated context as this input.
        """

        _same_tenant(tenant_id, principal)
        if len(evidence_ids) != len(set(evidence_ids)):
            raise RetrievalHandleError("exact Evidence hydration IDs must be unique")
        if previous is not None and (
            previous.tenant_id != tenant_id
            or previous.principal != principal
            or previous.snapshot != snapshot
            or not set(previous.state.evidence) <= set(evidence_ids)
        ):
            previous = None
        old = previous.state if previous is not None else _State({}, {}, {}, {})
        missing = frozenset(evidence_ids) - old.evidence.keys()
        if not evidence_ids or (previous is not None and not missing):
            prepared = _PreparedEvidenceHydration(tenant_id, principal, snapshot, old)
            ordered = tuple(sorted(evidence_ids, key=lambda e: (old.evidence[e].sequence, str(e))))
            return _hydrate_state_evidence(tenant_id, snapshot, old, ordered), prepared
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._prepare_read(cursor)
            _validate_snapshot(cursor, tenant_id, principal, snapshot, historical=historical)
            state = _load_candidate_state(
                cursor,
                tenant_id,
                principal,
                snapshot,
                proposition_ids=frozenset(),
                evidence_ids=frozenset(missing),
                required_object_ids=frozenset(),
                include_historical=historical,
            )
        if set(state.evidence) != set(missing):
            raise RetrievalHandleError("exact Evidence hydration is incomplete or unauthorized")
        state = _State(
            {**old.evidence, **state.evidence},
            {**old.objects, **state.objects},
            {**old.sources, **state.sources},
            {},
        )
        return _hydrate_state_evidence(
            tenant_id,
            snapshot,
            state,
            tuple(
                sorted(
                    evidence_ids,
                    key=lambda identifier: (state.evidence[identifier].sequence, str(identifier)),
                )
            ),
        ), _PreparedEvidenceHydration(tenant_id, principal, snapshot, state)

    def _resolve_source_read(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        source_locator: str,
        *,
        scope: Literal["item", "conversation"] = "item",
        historical: bool = False,
        _cursor: Any = None,
    ) -> tuple[str, tuple[EvidenceId, ...]]:
        """Resolve exact frozen membership; historical callers recheck current source access."""
        _same_tenant(tenant_id, principal)
        if scope not in {"item", "conversation"}:
            raise ValueError("Source scope must be item or conversation")
        request = SearchRequest(
            questions=("Read the complete authorized source",),
            source_reads=(source_locator,),
            snapshot=snapshot,
            anchors=SearchAnchorSet(mode=BootstrapMode.ANSWER),
        )

        def resolve(cursor: Any) -> tuple[str, tuple[EvidenceId, ...]]:
            source_scopes: dict[str, str] = {}
            source_members: dict[str, tuple[EvidenceId, ...]] = {}
            _exact_source_reads(
                cursor,
                tenant_id,
                principal,
                request,
                complete=True,
                source_scopes=source_scopes,
                source_members=source_members,
            )
            if scope == "conversation":
                return _slack_conversation_scope(
                    cursor, tenant_id, principal, snapshot, source_members[source_locator][0]
                )
            return source_scopes[source_locator], source_members[source_locator]

        # Only the fresh page batch supplies a cursor, after validating its exact
        # tenant/principal/snapshot. Ordinary acquisition still owns its transaction.
        if _cursor is not None:
            return resolve(_cursor)
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._prepare_read(cursor)
            _validate_snapshot(cursor, tenant_id, principal, snapshot, historical=historical)
            return resolve(cursor)

    def read_source_page(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        source_locator: str,
        *,
        scope: Literal["item", "conversation"] = "item",
        offset: int | None = 0,
        _issued_pages: tuple[SourceReadPage, ...] | None = None,
    ) -> SourceReadPage:
        """Read an exact document/root/comment scope without ranked-result or section cuts."""
        if offset is not None and offset < 0:
            raise ValueError("Source page offset must be nonnegative")
        source_scope_id, ordered = self._resolve_source_read(
            tenant_id,
            principal,
            snapshot,
            source_locator,
            scope=scope,
        )
        return self._read_resolved_source_page(
            tenant_id,
            principal,
            snapshot,
            source_locator,
            source_scope_id,
            ordered,
            offset=offset,
            _issued_pages=_issued_pages,
            scope=scope,
        )

    def reauthorize_source_pages(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        pages: tuple[SourceReadPage, ...],
        *,
        historical: bool = False,
    ) -> Iterator[SourceReadPage]:
        """Recheck saved page slices after resolving each source membership once.

        This local batch owns no cache beyond this fresh read-only operation. Historical
        receipts retain their frozen mappings across unrelated entitlement changes, but
        every original member still requires current access. New acquisition stays strict.
        """
        _same_tenant(tenant_id, principal)
        if not pages:
            return
        resolved: dict[tuple[str, str], tuple[str, tuple[EvidenceId, ...]]] = {}
        for page in pages:
            if page.snapshot != snapshot:
                raise RetrievalStaleSnapshot("Source page belongs to another snapshot")
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._prepare_read(cursor)
            _validate_snapshot(cursor, tenant_id, principal, snapshot, historical=historical)
            for page in pages:
                key = (page.source_locator, page.read_scope)
                if key not in resolved:
                    resolved[key] = self._resolve_source_read(
                        tenant_id,
                        principal,
                        snapshot,
                        page.source_locator,
                        scope=page.read_scope,
                        historical=historical,
                        _cursor=cursor,
                    )
        if historical:
            members = tuple(
                dict.fromkeys(member for _, ordered in resolved.values() for member in ordered)
            )
            visible = EvidenceLedger(self._connect).visible_ids(tenant_id, members, principal)
            if visible != frozenset(members):
                raise RetrievalNotFound("Saved source membership is no longer authorized")
        for page in pages:
            source_scope_id, ordered = resolved[(page.source_locator, page.read_scope)]
            # Yield incrementally so the caller rejects the first changed page before
            # attempting a later offset that may no longer exist after withdrawal.
            yield self._read_resolved_source_page(
                tenant_id,
                principal,
                snapshot,
                page.source_locator,
                source_scope_id,
                ordered,
                offset=page.offset,
                _issued_pages=(page,),
                scope=page.read_scope,
            )

    def _read_resolved_source_page(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        source_locator: str,
        source_scope_id: str,
        ordered: tuple[EvidenceId, ...],
        *,
        scope: Literal["item", "conversation"] = "item",
        offset: int | None,
        _issued_pages: tuple[SourceReadPage, ...] | None,
    ) -> SourceReadPage:
        if _issued_pages is not None:
            previous = tuple(
                page
                for page in _issued_pages
                if page.read_scope == scope
                and (
                    page.source_scope_id == source_scope_id
                    or (page.source_scope_id is None and page.source_locator == source_locator)
                )
            )
            if offset is None:
                offset = (
                    (
                        previous[-1].next_offset
                        if previous[-1].next_offset is not None
                        else previous[-1].offset
                    )
                    if previous
                    else 0
                )
            expected = previous[-1].next_offset if previous else 0
            if not any(page.offset == offset for page in previous) and offset != expected:
                raise ValueError(f"Continue source at its exact next_offset ({expected})")
        offset = 0 if offset is None else offset
        # Membership and current visibility were resolved above. Evidence bodies and
        # their frozen projections already issued to this question need not be hydrated
        # again merely because another accepted navigation spelling was used.
        for page in _issued_pages or ():
            if (
                page.snapshot == snapshot
                and page.read_scope == scope
                and page.offset == offset
                and page.total_records == len(ordered)
                and page.evidence_ids == ordered[offset : offset + len(page.evidence_ids)]
            ):
                return page.model_copy(
                    update={
                        "source_locator": source_locator,
                        "source_scope_id": source_scope_id,
                    }
                )
        return _source_page(
            tenant_id,
            snapshot,
            source_locator,
            ordered,
            offset,
            lambda selected: self.hydrate_evidence(tenant_id, principal, snapshot, selected),
            source_scope_id=source_scope_id,
            read_scope=scope,
        )

    def source_scope_basis(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        source_locator: str,
    ) -> tuple[AccessLabel, str]:
        """Execution labels include complete-scope metadata, not only this page's text.

        Reuse the same native exact-scope and permission readers. Only labels are loaded
        for undelivered originals; source paging must not hydrate the whole document.
        """
        _same_tenant(tenant_id, principal)
        request = SearchRequest(
            questions=("Read the complete authorized source",),
            source_reads=(source_locator,),
            snapshot=snapshot,
            anchors=SearchAnchorSet(mode=BootstrapMode.ANSWER),
        )
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._prepare_read(cursor)
            _validate_snapshot(cursor, tenant_id, principal, snapshot)
            scopes, _ = _exact_source_reads(cursor, tenant_id, principal, request, complete=True)
            ids = _resolve_context_handles(
                cursor,
                tenant_id,
                principal,
                snapshot,
                scopes[request.questions[0]],
                HandleKind.EVIDENCE,
            )
            rows = cursor.execute(
                "SELECT access_compartments FROM evidence.items WHERE tenant_id=%s "
                "AND evidence_id=ANY(%s)",
                (str(tenant_id), list(ids)),
            ).fetchall()
            if len(rows) != len(ids):
                raise RetrievalHandleError("Complete source restriction closure is unavailable")
            label = AccessLabel(
                tenant_id=tenant_id,
                required_compartments=frozenset(
                    c for row in rows for c in row["access_compartments"]
                ),
            )
        digest = hashlib.sha256(json.dumps(sorted(ids), separators=(",", ":")).encode()).hexdigest()
        return label, digest

    def make_search_replay_payload(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        result: SearchResultBundle,
    ) -> SearchReplayPayload:
        """Resolve content-free canonical references for one already-authorized Search."""

        _same_tenant(tenant_id, principal)
        context = result.results
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._prepare_read(cursor)
            _validate_snapshot(cursor, tenant_id, principal, context.snapshot)

            def ids(handles: tuple[RunHandle, ...], kind: HandleKind) -> tuple[str, ...]:
                resolved = _resolve_context_handles(
                    cursor, tenant_id, principal, context.snapshot, handles, kind
                )
                by_handle = {
                    _handle(tenant_id, context.snapshot, kind, canonical_id): canonical_id
                    for canonical_id in resolved
                }
                try:
                    return tuple(by_handle[handle] for handle in handles)
                except KeyError as error:
                    raise RetrievalHandleError(
                        "Search replay contains an unresolvable issued handle"
                    ) from error

            evidence_ids = ids(
                tuple(item.handle for item in context.visible_evidence), HandleKind.EVIDENCE
            )
            object_ids = ids(
                tuple(item.handle for item in context.resolved_objects), HandleKind.OBJECT
            )
            current_ids = ids(
                tuple(item.handle for item in context.current_propositions),
                HandleKind.PROPOSITION,
            )
            historical_ids = ids(
                tuple(item.handle for item in context.historical_predecessors),
                HandleKind.PROPOSITION,
            )
            direct_ids = ids(
                tuple(item.handle for item in context.directly_affected_propositions),
                HandleKind.PROPOSITION,
            )
        return _replay_payload_from_ids(
            result,
            evidence_ids,
            object_ids,
            current_ids,
            historical_ids,
            direct_ids,
        )

    def hydrate_search_replay(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        request: SearchRequest,
        payload: SearchReplayPayload,
    ) -> SearchResultBundle:
        """Hydrate exact recorded Search members without compiling or ranking again."""
        return self._hydrate_search_replay_with_exposure(
            tenant_id,
            principal,
            request,
            payload,
        )[0]

    def _hydrate_search_replay_with_exposure(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        request: SearchRequest,
        payload: SearchReplayPayload,
    ) -> tuple[SearchResultBundle, CanonicalExposure]:
        """Hydrate exact recorded Search members without compiling or ranking again."""

        _same_tenant(tenant_id, principal)
        proposition_ids = frozenset(
            {
                *payload.current_proposition_ids,
                *payload.historical_proposition_ids,
                *payload.directly_affected_proposition_ids,
            }
        )
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._prepare_read(cursor)
            _validate_snapshot(cursor, tenant_id, principal, request.snapshot)
            state = _load_candidate_state(
                cursor,
                tenant_id,
                principal,
                request.snapshot,
                proposition_ids=proposition_ids,
                evidence_ids=frozenset(payload.evidence_ids),
                required_object_ids=frozenset(payload.object_ids),
                include_historical=True,
                historical_seed_ids=proposition_ids,
            )
        if set(state.evidence) != set(payload.evidence_ids):
            raise RetrievalHandleError("replay Evidence is incomplete or unauthorized")
        if not proposition_ids <= set(state.propositions):
            raise RetrievalHandleError("replay Proposition is incomplete or unauthorized")
        if not set(payload.object_ids) <= set(state.objects):
            raise RetrievalHandleError("replay Object is incomplete or unavailable")
        selected_evidence = set(payload.evidence_ids)
        source_by_handle = {
            _context_source(tenant_id, request.snapshot, item).handle: _context_source(
                tenant_id, request.snapshot, item
            )
            for item in state.sources.values()
        }
        try:
            sources = tuple(source_by_handle[handle] for handle in payload.source_handles)
        except KeyError as error:
            raise RetrievalHandleError("replay source is incomplete or unauthorized") from error

        def propositions(ids: tuple[PropositionId, ...]) -> tuple[ContextProposition, ...]:
            return tuple(
                _context_proposition(
                    tenant_id,
                    request.snapshot,
                    state.propositions[item],
                    selected_evidence,
                    proposition_ids,
                )
                for item in ids
            )

        context = ContextBundle(
            tenant_id=tenant_id,
            mode=BootstrapMode.ANSWER,
            snapshot=request.snapshot,
            trigger=ContextTrigger(
                mode=BootstrapMode.ANSWER,
                question="\n".join(request.questions),
            ),
            resolved_objects=tuple(
                _context_object(tenant_id, request.snapshot, state.objects[item])
                for item in payload.object_ids
            ),
            source_context=sources,
            current_propositions=propositions(payload.current_proposition_ids),
            historical_predecessors=propositions(payload.historical_proposition_ids),
            directly_affected_propositions=propositions(payload.directly_affected_proposition_ids),
            counterevidence_candidates=tuple(
                _handle(tenant_id, request.snapshot, HandleKind.EVIDENCE, str(item))
                for item in payload.counterevidence_candidate_ids
            ),
            visible_evidence=tuple(
                _context_evidence(
                    tenant_id,
                    request.snapshot,
                    state.evidence[item],
                    visible_object_ids=set(payload.object_ids),
                    source_type=state.sources[
                        (state.evidence[item].source_id, state.evidence[item].descriptor_version)
                    ].source_type,
                )
                for item in payload.evidence_ids
            ),
            unsettled_reconciliation_coverage=payload.unsettled_reconciliation_coverage,
            retrieval_coverage=payload.retrieval_coverage,
            budget_report=payload.budget_report,
            why_retrieved=payload.why_retrieved,
            evidence_candidates=tuple(
                _handle(tenant_id, request.snapshot, HandleKind.EVIDENCE, str(item))
                for item in payload.evidence_candidate_ids
            ),
        )
        result = SearchResultBundle(
            request=request,
            results=context,
            information_needs=payload.information_needs,
            plan_digest=payload.plan_digest,
            result_count=payload.result_count,
            searched_sources=context.retrieval_coverage.searched_sources,
            cutoff=request.snapshot,
            coverage_limitations=context.retrieval_coverage,
            why_retrieved=context.why_retrieved,
            budget_consumed=context.budget_report,
        )
        return result, _canonical_exposure_from_state(tenant_id, context, state)

    def _pin_candidate_backend(
        self,
        tenant_id: TenantId,
        snapshot: RetrievalSnapshot,
    ) -> RetrievalSnapshot:
        if self._candidate_backend is None:
            return snapshot
        try:
            pin = self._candidate_backend.freeze_generation(tenant_id, snapshot)
        except Exception:
            return snapshot.model_copy(
                update={
                    "candidate_backend_omission": (
                        "optional candidate backend unavailable; canonical PostgreSQL used"
                    )
                }
            )
        if pin is None or (
            pin.indexed_semantic_version < snapshot.semantic_cutoff_version
            or pin.indexed_evidence_sequence < snapshot.evidence_cutoff_sequence
        ):
            return snapshot.model_copy(
                update={
                    "candidate_backend_omission": (
                        "optional candidate backend stale; canonical PostgreSQL used"
                    )
                }
            )
        return snapshot.model_copy(update={"candidate_backend": pin})

    def _backend_candidates(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        query: str,
        snapshot: RetrievalSnapshot,
        *,
        include_historical: bool,
        required_object_ids: tuple[ObjectId, ...],
        max_candidates: int,
    ) -> CandidateBackendResult | None:
        pin = snapshot.candidate_backend
        if pin is None:
            return None
        if self._candidate_backend is None:
            raise RetrievalStaleSnapshot("pinned candidate backend is unavailable")
        try:
            result = self._candidate_backend.search_candidates(
                tenant_id,
                principal,
                query,
                snapshot,
                include_historical=include_historical,
                required_object_ids=required_object_ids,
                max_candidates=max_candidates,
            )
        except Exception as error:
            raise RetrievalStaleSnapshot("pinned candidate backend is unavailable") from error
        if (
            result.generation_id != pin.generation_id
            or result.model_id != pin.model_id
            or result.model_digest != pin.model_digest
            or result.evidence_cutoff_sequence != snapshot.evidence_cutoff_sequence
            or result.semantic_cutoff_version != snapshot.semantic_cutoff_version
        ):
            raise RetrievalStaleSnapshot("candidate backend result does not match its frozen pin")
        return result

    def _execute_canonical_program(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        program: RetrievalProgram,
        *,
        exact_ids: dict[RunHandle, str],
        object_scope: ObjectConstraintScope,
        max_candidates: int,
    ) -> ProgramExecution:
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._prepare_read(cursor)
            _validate_snapshot(cursor, tenant_id, principal, snapshot)
            return execute_canonical_program(
                cursor,
                tenant_id,
                principal,
                snapshot,
                program,
                exact_ids=exact_ids,
                object_scope=object_scope,
                max_candidates=max_candidates,
            )


def _candidate_backend_omissions(snapshot: RetrievalSnapshot) -> tuple[str, ...]:
    if snapshot.candidate_backend_omission is None:
        return ()
    return (snapshot.candidate_backend_omission,)


def _execution_omissions(executions: list[ProgramExecution]) -> tuple[str, ...]:
    return tuple(
        dict.fromkeys(omission for execution in executions for omission in execution.omissions)
    )


def _vector_execution(
    program: RetrievalProgram,
    backend: CandidateBackendResult | None,
) -> ProgramExecution:
    if backend is None:
        return ProgramExecution(
            program.program_id,
            program.pathway,
            (),
            unavailable=True,
            omissions=("no pinned vector candidate backend was available",),
        )
    if (
        program.soft_object_ids
        or program.soft_source_ids
        or program.hard_source_ids
        or program.hard_actor_locators
        or program.time_constraints
    ):
        return ProgramExecution(
            program.program_id,
            program.pathway,
            (),
            unavailable=True,
            omissions=("pinned vector backend cannot enforce this program's filters",),
        )
    if program.candidate_domain == CandidateDomain.PROPOSITION:
        candidates = tuple(
            (str(item.proposition_id), item.rank) for item in backend.proposition_hits
        )
    else:
        candidates = tuple(
            (str(item), rank) for rank, item in enumerate(backend.evidence_ids, start=1)
        )
    return ProgramExecution(
        program.program_id,
        program.pathway,
        tuple(
            CandidateReceipt(
                need_id=program.need_id,
                program_id=program.program_id,
                pathway=program.pathway,
                candidate=CandidateKey(program.candidate_domain, canonical_id),
                rank=rank,
                feature_codes=(program.pathway.value, program.relaxation.value),
            )
            for canonical_id, rank in candidates
        ),
    )


def _pathway_reasons(receipts: tuple[CandidateReceipt, ...]) -> tuple[RetrievalReason, ...]:
    mapping = {
        RetrievalPathway.EXACT: RetrievalReason.EXACT_REFERENCE,
        RetrievalPathway.LEXICAL: RetrievalReason.LEXICAL,
        RetrievalPathway.VECTOR: RetrievalReason.SEMANTIC,
        RetrievalPathway.OBJECT: RetrievalReason.OBJECT_INTERSECTION,
        RetrievalPathway.SOURCE: RetrievalReason.SOURCE,
        RetrievalPathway.ACTOR: RetrievalReason.ACTOR,
        RetrievalPathway.TIME: RetrievalReason.TEMPORAL,
        RetrievalPathway.PROVENANCE: RetrievalReason.PROVENANCE,
        RetrievalPathway.LIFECYCLE: RetrievalReason.LIFECYCLE,
        RetrievalPathway.REVISION: RetrievalReason.REVISION,
    }
    reasons = [mapping[item.pathway] for item in receipts]
    if len({item.program_id for item in receipts}) > 1:
        reasons.append(RetrievalReason.FUSED)
    return _dedupe_reasons(reasons)


def _information_need_result(
    tenant_id: TenantId,
    snapshot: RetrievalSnapshot,
    frame: CompiledQueryFrame,
    program_set: ProgramSet,
    executions: tuple[ProgramExecution, ...],
    relevant: tuple[CandidateKey, ...],
    returned: set[RunHandle],
    merged_truncated: bool,
    protected_evidence_ids: frozenset[EvidenceId] = frozenset(),
    assembly_omissions: tuple[str, ...] = (),
    additional_omissions: tuple[str, ...] = (),
) -> InformationNeedResult:
    relevant_handles = tuple(
        handle
        for item in relevant
        if (
            handle := _handle(
                tenant_id,
                snapshot,
                (
                    HandleKind.EVIDENCE
                    if item.domain == CandidateDomain.EVIDENCE
                    else HandleKind.PROPOSITION
                ),
                item.canonical_id,
            )
        )
        in returned
    )
    unavailable = tuple(
        dict.fromkeys(item.pathway.value for item in executions if item.unavailable)
    )
    omissions = list(frame.unresolved)
    omissions.extend(additional_omissions)
    if program_set.capped:
        omissions.append("program_cap_reached")
    omissions.extend(omission for item in executions for omission in item.omissions)
    missing_protected = any(
        item.domain == CandidateDomain.EVIDENCE
        and EvidenceId(item.canonical_id) in protected_evidence_ids
        and _handle(
            tenant_id,
            snapshot,
            HandleKind.EVIDENCE,
            item.canonical_id,
        )
        not in returned
        for item in relevant
    )
    if missing_protected:
        omissions.extend(
            item for item in assembly_omissions if item.startswith("selected_evidence_omitted_by_")
        )
    omitted_relevant = len(relevant_handles) < len(relevant)
    document_cap_applied = any(
        DOCUMENT_SECTION_CAP_OMISSION in item.omissions for item in executions
    )
    return InformationNeedResult(
        need_id=frame.need_id,
        ordinal=frame.ordinal,
        question=frame.full_text,
        relevant_handles=relevant_handles,
        coverage=InformationNeedCoverage(
            programs_attempted=len(program_set.programs),
            unavailable_pathways=unavailable,
            omissions=tuple(dict.fromkeys(omissions)),
            truncated=merged_truncated or omitted_relevant or document_cap_applied,
        ),
        program_receipts=tuple(
            ProgramReceiptSummary(
                program_id=item.program_id,
                pathway=item.pathway.value,
                candidate_count=len(item.receipts),
                unavailable=item.unavailable,
            )
            for item in executions
        ),
    )


def _assemble_context(
    *,
    tenant_id: TenantId,
    mode: BootstrapMode,
    snapshot: RetrievalSnapshot,
    state: _State,
    query: str,
    trigger_evidence_ids: tuple[EvidenceId, ...],
    previous_evidence_id: EvidenceId | None,
    reconciliation_instruction: str | None,
    requested_object_ids: frozenset[ObjectId],
    directly_affected_ids: frozenset[PropositionId],
    reconciliation_coverage: ReconciliationCoverageInput | None,
    include_historical: bool,
    strict_object_filter: bool,
    budget: RetrievalBudget,
    initial_omissions: tuple[str, ...],
    planned_propositions: dict[PropositionId, _Scored],
    planned_evidence: dict[EvidenceId, _Scored],
    required_evidence_ids: frozenset[EvidenceId] = frozenset(),
    required_proposition_ids: frozenset[PropositionId] = frozenset(),
    exclude_linked_planned_evidence: bool = False,
    planned_domain_limits: tuple[int, int] | None = None,
    historical_seed_ids: frozenset[PropositionId] | None = None,
    fair_optional_proposition_ids: frozenset[PropositionId] | None = None,
    fair_optional_evidence_ids: frozenset[EvidenceId] = frozenset(),
    history_expansion_allowance: int = 0,
    document_neighbors: dict[EvidenceId, tuple[EvidenceId, ...]] | None = None,
    source_parents: dict[EvidenceId, EvidenceId] | None = None,
    source_read_evidence_ids: frozenset[EvidenceId] = frozenset(),
    priority_evidence_ids: tuple[EvidenceId, ...] = (),
) -> ContextBundle:
    mandatory_evidence_ids = frozenset(
        {
            *trigger_evidence_ids,
            *((previous_evidence_id,) if previous_evidence_id is not None else ()),
        }
    )
    trigger_objects = frozenset(
        object_id
        for evidence_id in mandatory_evidence_ids
        for object_id in state.evidence[evidence_id].object_ids
    )
    object_filter = frozenset({*requested_object_ids, *trigger_objects})
    automatic_direct = frozenset(
        proposition.proposition_id
        for proposition in state.propositions.values()
        if previous_evidence_id is not None and previous_evidence_id in proposition.evidence_ids
    )
    pending_target_ids = (
        frozenset()
        if reconciliation_coverage is None
        else frozenset(reconciliation_coverage.pending_target_ids)
    )
    if mode == BootstrapMode.RECONCILIATION:
        direct_ids = directly_affected_ids
    else:
        direct_ids = frozenset({*directly_affected_ids, *automatic_direct, *pending_target_ids})
    visible_direct_ids = direct_ids & set(state.propositions)
    if mode == BootstrapMode.RECONCILIATION and direct_ids != visible_direct_ids:
        raise RetrievalNotFound(
            "mandatory reconciliation target is absent, inaccessible, or outside the snapshot"
        )
    omissions = list(initial_omissions)
    if direct_ids - visible_direct_ids:
        omissions.append("one or more directly affected records were unavailable")
    if mandatory_evidence_ids and not trigger_objects:
        omissions.append("trigger Evidence has no resolved Object binding at the frozen cutoff")

    scored_propositions: dict[PropositionId, _Scored] = {}
    for proposition in state.propositions.values():
        if strict_object_filter and object_filter and not object_filter <= proposition.object_ids:
            continue
        if not include_historical and not proposition.is_current:
            continue
        if (planned := planned_propositions.get(proposition.proposition_id)) is not None:
            scored_propositions[proposition.proposition_id] = planned

    selected_history_seeds = (
        frozenset(scored_propositions)
        if historical_seed_ids is None
        else historical_seed_ids & set(scored_propositions)
    )
    selected_history_closure = (
        _history_closure(state.propositions, selected_history_seeds)
        if include_historical and selected_history_seeds
        else frozenset()
    )
    if selected_history_closure:
        for proposition_id in selected_history_closure - set(scored_propositions):
            proposition = state.propositions[proposition_id]
            scored_propositions[proposition_id] = _Scored(
                score=100 + (2 if proposition.is_current else 0),
                reasons=(RetrievalReason.SUCCESSOR_HISTORY,),
            )

    ordered_propositions = sorted(
        scored_propositions,
        key=lambda proposition_id: (
            -scored_propositions[proposition_id].score,
            not state.propositions[proposition_id].is_current,
            str(proposition_id),
        ),
    )
    selected_evidence = {*mandatory_evidence_ids, *required_evidence_ids}
    selected_objects = {
        *object_filter,
        *(
            object_id
            for evidence_id in selected_evidence
            for object_id in state.evidence[evidence_id].context_object_ids
        ),
    }
    selected_propositions: list[PropositionId] = []
    considered_propositions: set[PropositionId] = set()
    selected_evidence_candidates = (
        sorted(required_evidence_ids, key=str) if mode == BootstrapMode.ANSWER else []
    )
    selected_counterevidence = (
        [] if mode == BootstrapMode.ANSWER else sorted(required_evidence_ids, key=str)
    )
    consumed_results = 0
    mandatory_results = len(required_evidence_ids)
    consumed_characters = _context_cost(
        state,
        selected_evidence,
        selected_objects,
        set(),
    )
    if consumed_characters > budget.max_characters:
        raise RetrievalBudgetExceeded("mandatory trigger context exceeds the character budget")
    omitted_proposition_results = 0
    omitted_evidence_results = 0
    document_omitted_results = 0
    consumed_proposition_results = 0
    consumed_evidence_results = 0
    optional_document_usage: dict[tuple[SourceInstanceId, str, str], tuple[int, int]] = {}
    remaining_history_expansion = history_expansion_allowance

    # Native antecedents explain a trigger before unrelated optional memory competes
    # for space. They consume the same optional allowance, never become triggers and
    # never cause mandatory-context overflow. Keep complete originals or report omission.
    for evidence_id in priority_evidence_ids:
        if evidence_id in selected_evidence or evidence_id not in state.evidence:
            continue
        evidence = state.evidence[evidence_id]
        next_evidence = {*selected_evidence, evidence_id}
        next_objects = {*selected_objects, *evidence.context_object_ids}
        cost = _context_cost(state, next_evidence, next_objects, set())
        if consumed_results >= budget.max_results or cost > budget.max_characters:
            omissions.append("native thread context omitted by the existing Retrieval budget")
            omitted_evidence_results += 1
            continue
        selected_evidence = next_evidence
        selected_objects = next_objects
        selected_counterevidence.append(evidence_id)
        consumed_results += 1
        consumed_evidence_results += 1
        consumed_characters = cost

    for proposition_id in ordered_propositions:
        if proposition_id in considered_propositions:
            continue
        candidate_group = (
            _history_closure(state.propositions, frozenset({proposition_id}))
            if proposition_id in selected_history_closure
            else frozenset({proposition_id})
        )
        full_ordered_group = tuple(
            item
            for item in ordered_propositions
            if item in candidate_group and item not in selected_propositions
        )
        ordered_group = full_ordered_group
        mandatory_group = bool(
            set(full_ordered_group) & {*visible_direct_ids, *required_proposition_ids}
        )
        used_history_expansion = 0
        if fair_optional_proposition_ids is not None and not mandatory_group:
            planned_group = tuple(
                item for item in full_ordered_group if item in fair_optional_proposition_ids
            )
            expansion_group = tuple(
                item for item in full_ordered_group if item not in fair_optional_proposition_ids
            )
            allowed_expansion = min(remaining_history_expansion, len(expansion_group))
            ordered_group = tuple(
                item
                for item in full_ordered_group
                if item in planned_group or item in expansion_group[:allowed_expansion]
            )
            used_history_expansion = allowed_expansion
            omitted_proposition_results += len(full_ordered_group) - len(ordered_group)
        considered_propositions.update(full_ordered_group)
        if not ordered_group:
            continue
        dependency_evidence = {
            evidence_id
            for item in ordered_group
            for evidence_id in state.propositions[item].evidence_ids
            if evidence_id in state.evidence
        }
        dependency_objects = {
            object_id
            for item in ordered_group
            for object_id in state.propositions[item].object_ids
            if object_id in state.objects
        }
        next_evidence = {*selected_evidence, *dependency_evidence}
        next_objects = {
            *selected_objects,
            *dependency_objects,
            *(oid for eid in dependency_evidence for oid in state.evidence[eid].context_object_ids),
        }
        next_propositions = {*selected_propositions, *ordered_group}
        next_cost = _context_cost(state, next_evidence, next_objects, next_propositions)
        if (
            (
                mandatory_group
                and mandatory_results + len(ordered_group) > MAX_MANDATORY_CLOSURE_RESULTS
            )
            or (
                not mandatory_group
                and planned_domain_limits is not None
                and consumed_proposition_results + len(ordered_group) > planned_domain_limits[0]
            )
            or (not mandatory_group and consumed_results + len(ordered_group) > budget.max_results)
            or next_cost > budget.max_characters
        ):
            omitted_proposition_results += len(ordered_group)
            continue
        selected_evidence = next_evidence
        selected_objects = next_objects
        selected_propositions.extend(ordered_group)
        if mandatory_group:
            mandatory_results += len(ordered_group)
        else:
            consumed_results += len(ordered_group)
            consumed_proposition_results += len(ordered_group)
            remaining_history_expansion -= used_history_expansion
        consumed_characters = next_cost

    if mode == BootstrapMode.RECONCILIATION and not visible_direct_ids <= set(
        selected_propositions
    ):
        raise RetrievalBudgetExceeded(
            "mandatory reconciliation target history exceeds the Retrieval budget"
        )
    if not required_proposition_ids <= set(selected_propositions):
        raise RetrievalBudgetExceeded("explicit exact Proposition exceeds the Retrieval budget")

    linked_memory_evidence = {
        evidence_id
        for proposition in state.propositions.values()
        for evidence_id in proposition.evidence_ids
    }
    scored_evidence: dict[EvidenceId, _Scored] = {}
    for evidence in state.evidence.values():
        if evidence.evidence_id in mandatory_evidence_ids:
            continue
        if (
            evidence.evidence_id in linked_memory_evidence
            and exclude_linked_planned_evidence
            and evidence.evidence_id not in required_evidence_ids
            and evidence.evidence_id not in priority_evidence_ids
        ):
            continue
        if strict_object_filter and object_filter and not object_filter <= evidence.object_ids:
            continue
        if (planned := planned_evidence.get(evidence.evidence_id)) is not None:
            scored_evidence[evidence.evidence_id] = planned

    ordered_evidence = sorted(
        scored_evidence,
        key=lambda item: (
            item not in fair_optional_evidence_ids,
            -scored_evidence[item].score,
            -state.evidence[item].sequence,
            str(item),
        ),
    )
    seed_evidence_ids = frozenset(ordered_evidence)
    queued_evidence = set(ordered_evidence)
    for position, evidence_id in enumerate(ordered_evidence):
        if evidence_id in required_evidence_ids or evidence_id in priority_evidence_ids:
            continue
        evidence = state.evidence[evidence_id]
        document_group: tuple[SourceInstanceId, str, str] | None = None
        if (
            mode == BootstrapMode.ANSWER
            and evidence.document_key is not None
            and evidence_id not in source_read_evidence_ids
        ):
            document_group = (
                evidence.source_id,
                evidence.document_key,
                evidence.document_revision_key or evidence.revision_key,
            )
            document_count, document_characters = optional_document_usage.get(
                document_group,
                (0, 0),
            )
            if (
                document_count >= MAX_LEXICAL_SECTIONS_PER_DOCUMENT
                or document_characters + len(evidence.content) > MAX_OPTIONAL_DOCUMENT_CHARACTERS
            ):
                document_omitted_results += 1
                continue
        next_evidence = {*selected_evidence, evidence_id}
        next_objects = {*selected_objects, *evidence.context_object_ids}
        next_cost = _context_cost(
            state,
            next_evidence,
            next_objects,
            set(selected_propositions),
        )
        evidence_result_limit = (
            None
            if planned_domain_limits is None
            else planned_domain_limits[1]
            + max(0, planned_domain_limits[0] - consumed_proposition_results)
        )
        result_limited = (
            evidence_result_limit is not None
            and consumed_evidence_results + 1 > evidence_result_limit
        ) or consumed_results + 1 > budget.max_results
        character_limited = next_cost > budget.max_characters
        if result_limited or character_limited:
            if evidence_id in fair_optional_evidence_ids:
                omissions.append(
                    "selected_evidence_omitted_by_character_budget"
                    if character_limited
                    else "selected_evidence_omitted_by_result_budget"
                )
            omitted_evidence_results += 1
            continue
        selected_evidence = next_evidence
        selected_objects = next_objects
        if mode == BootstrapMode.ANSWER:
            selected_evidence_candidates.append(evidence_id)
        else:
            selected_counterevidence.append(evidence_id)
        consumed_results += 1
        consumed_evidence_results += 1
        consumed_characters = next_cost
        if document_group is not None:
            document_count, document_characters = optional_document_usage.get(
                document_group,
                (0, 0),
            )
            optional_document_usage[document_group] = (
                document_count + 1,
                document_characters + len(evidence.content),
            )
        parent_id = (source_parents or {}).get(evidence_id)
        if (
            parent_id is not None
            and parent_id in state.evidence
            and parent_id not in selected_evidence
            and parent_id not in ordered_evidence[: position + 1]
        ):
            if parent_id in ordered_evidence[position + 1 :]:
                ordered_evidence.remove(parent_id)
            previous = scored_evidence.get(parent_id, _Scored(score=0, reasons=()))
            scored_evidence[parent_id] = _Scored(
                score=previous.score,
                reasons=tuple(dict.fromkeys((*previous.reasons, RetrievalReason.SOURCE_PARENT))),
            )
            queued_evidence.add(parent_id)
            ordered_evidence.insert(position + 1, parent_id)
        if evidence_id in seed_evidence_ids:
            for neighbor_id in (document_neighbors or {}).get(evidence_id, ()):
                if (
                    neighbor_id in queued_evidence
                    or neighbor_id in selected_evidence
                    or neighbor_id in linked_memory_evidence
                    or neighbor_id not in state.evidence
                ):
                    continue
                queued_evidence.add(neighbor_id)
                scored_evidence[neighbor_id] = _Scored(
                    score=0,
                    reasons=(RetrievalReason.DOCUMENT_NEIGHBOR,),
                )
                ordered_evidence.append(neighbor_id)

    if omitted_proposition_results or omitted_evidence_results:
        omissions.append("deterministic result budget omitted lower-ranked candidates")
    if document_omitted_results:
        omissions.append(DOCUMENT_SECTION_CAP_OMISSION)
    if any(
        state.propositions[item].successor_id is not None
        and state.propositions[item].successor_id not in state.propositions
        for item in selected_propositions
    ):
        omissions.append("one or more lifecycle successors were inaccessible")
    if any(
        state.propositions[item].retired and state.propositions[item].retirement_reason is None
        for item in selected_propositions
    ):
        omissions.append("one or more retirement explanations were inaccessible")
    coverage, coverage_omissions = _reconciliation_coverage(
        tenant_id,
        mode,
        reconciliation_coverage,
        snapshot,
        state,
        frozenset(selected_propositions),
    )
    omissions.extend(coverage_omissions)

    selected_sources = {
        (state.evidence[evidence_id].source_id, state.evidence[evidence_id].descriptor_version)
        for evidence_id in selected_evidence
    }
    source_context = tuple(
        _context_source(tenant_id, snapshot, state.sources[key])
        for key in sorted(selected_sources, key=lambda item: (str(item[0]), item[1]))
    )
    context_evidence = tuple(
        _context_evidence(
            tenant_id,
            snapshot,
            state.evidence[evidence_id],
            visible_object_ids=frozenset(selected_objects) & set(state.objects),
            source_type=state.sources[
                (
                    state.evidence[evidence_id].source_id,
                    state.evidence[evidence_id].descriptor_version,
                )
            ].source_type,
        )
        for evidence_id in sorted(
            selected_evidence,
            key=lambda item: (state.evidence[item].sequence, str(item)),
        )
    )
    context_objects = tuple(
        _context_object(tenant_id, snapshot, state.objects[object_id])
        for object_id in sorted(selected_objects, key=str)
        if object_id in state.objects
    )
    proposition_context = {
        proposition_id: _context_proposition(
            tenant_id,
            snapshot,
            state.propositions[proposition_id],
            selected_evidence,
            frozenset(selected_propositions),
        )
        for proposition_id in selected_propositions
    }
    current = tuple(
        proposition_context[item]
        for item in selected_propositions
        if state.propositions[item].is_current
    )
    historical = tuple(
        proposition_context[item]
        for item in selected_propositions
        if not state.propositions[item].is_current
    )
    direct = tuple(
        proposition_context[item] for item in selected_propositions if item in visible_direct_ids
    )
    why = _why_retrieved(
        tenant_id=tenant_id,
        snapshot=snapshot,
        selected_propositions=selected_propositions,
        selected_evidence_candidates=selected_evidence_candidates,
        selected_counterevidence=selected_counterevidence,
        trigger_evidence_ids=trigger_evidence_ids,
        previous_evidence_id=previous_evidence_id,
        scored_propositions=scored_propositions,
        scored_evidence=scored_evidence,
    )
    searched_sources = tuple(item.handle for item in source_context)
    lane_evidence_omissions = omitted_evidence_results + document_omitted_results
    omitted_results = omitted_proposition_results + lane_evidence_omissions
    budget_report = BudgetReport(
        max_results=budget.max_results,
        max_characters=budget.max_characters,
        consumed_results=consumed_results,
        consumed_characters=consumed_characters,
        omitted_results=omitted_results,
        mandatory_closure_results=mandatory_results,
        lane_reports=(
            RetrievalLaneReport(
                lane=RetrievalLane.PROPOSITION,
                offered_results=consumed_proposition_results + omitted_proposition_results,
                selected_results=consumed_proposition_results,
                omitted_results=omitted_proposition_results,
            ),
            RetrievalLaneReport(
                lane=RetrievalLane.EVIDENCE,
                offered_results=consumed_evidence_results + lane_evidence_omissions,
                selected_results=consumed_evidence_results,
                omitted_results=lane_evidence_omissions,
            ),
        ),
        truncated=bool(omitted_results),
    )
    coverage_truncated = (
        bool(omitted_results)
        or DOCUMENT_SECTION_CAP_OMISSION in omissions
        or "Slack thread context omitted older replies outside its bounded window" in omissions
    )
    retrieval_coverage = CoverageLimitations(
        searched_sources=searched_sources,
        evidence_cutoff_sequence=snapshot.evidence_cutoff_sequence,
        semantic_cutoff_version=snapshot.semantic_cutoff_version,
        object_cutoff_version=snapshot.object_cutoff_version,
        binding_cutoff_sequence=snapshot.binding_cutoff_sequence,
        document_catalog_version=snapshot.document_catalog_version,
        document_entitlement_version=snapshot.document_entitlement_version,
        access_policy_version=snapshot.access_policy_version,
        access_scope_digest=snapshot.access_scope_digest,
        omissions=tuple(dict.fromkeys(omissions)),
        truncated=coverage_truncated,
    )
    trigger = ContextTrigger(
        mode=mode,
        evidence_handles=tuple(
            _handle(
                tenant_id,
                snapshot,
                HandleKind.EVIDENCE,
                str(evidence_id),
            )
            for evidence_id in trigger_evidence_ids
        ),
        previous_evidence_handle=(
            None
            if previous_evidence_id is None
            else _handle(
                tenant_id,
                snapshot,
                HandleKind.EVIDENCE,
                str(previous_evidence_id),
            )
        ),
        question=query if mode == BootstrapMode.ANSWER else None,
        reconciliation_instruction=(
            reconciliation_instruction if mode == BootstrapMode.RECONCILIATION else None
        ),
    )
    return ContextBundle(
        tenant_id=tenant_id,
        mode=mode,
        snapshot=snapshot,
        trigger=trigger,
        resolved_objects=context_objects,
        source_context=source_context,
        current_propositions=current,
        historical_predecessors=historical,
        directly_affected_propositions=direct,
        counterevidence_candidates=tuple(
            _handle(tenant_id, snapshot, HandleKind.EVIDENCE, str(evidence_id))
            for evidence_id in selected_counterevidence
        ),
        visible_evidence=context_evidence,
        unsettled_reconciliation_coverage=coverage,
        retrieval_coverage=retrieval_coverage,
        budget_report=budget_report,
        why_retrieved=why,
        evidence_candidates=tuple(
            _handle(tenant_id, snapshot, HandleKind.EVIDENCE, str(evidence_id))
            for evidence_id in selected_evidence_candidates
        ),
    )


def _read_only_repeatable(cursor: Any) -> None:
    cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")


def _freeze_snapshot(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    scope_id: Any,
    *,
    frozen_at: datetime | None = None,
) -> RetrievalSnapshot:
    cursor.execute(
        """
        SELECT
            COALESCE(%s::timestamptz, transaction_timestamp()) AS frozen_at,
            COALESCE((SELECT last_evidence_sequence FROM evidence.tenant_sequences
                      WHERE tenant_id = %s), 0) AS evidence_cutoff,
            COALESCE((SELECT last_semantic_version FROM memory.tenant_versions
                      WHERE tenant_id = %s), 0) AS semantic_cutoff,
            COALESCE((SELECT last_object_version FROM objects.registry_versions
                      WHERE tenant_id = %s), 0) AS object_cutoff,
            COALESCE((SELECT last_binding_sequence FROM objects.binding_sequences
                      WHERE tenant_id = %s), 0) AS binding_cutoff,
            COALESCE((SELECT last_catalog_version
                      FROM evidence.document_catalog_versions
                      WHERE tenant_id = %s), 0) AS document_catalog_version,
            COALESCE((SELECT last_entitlement_version
                      FROM evidence.document_entitlement_versions
                      WHERE tenant_id = %s), 0) AS document_entitlement_version
        """,
        (
            frozen_at,
            str(tenant_id),
            str(tenant_id),
            str(tenant_id),
            str(tenant_id),
            str(tenant_id),
            str(tenant_id),
        ),
    )
    row = cursor.fetchone()
    if row is None:
        raise RuntimeError("failed to freeze Retrieval snapshot")
    return RetrievalSnapshot(
        scope_id=scope_id,
        frozen_at=row["frozen_at"],
        evidence_cutoff_sequence=int(row["evidence_cutoff"]),
        semantic_cutoff_version=int(row["semantic_cutoff"]),
        object_cutoff_version=int(row["object_cutoff"]),
        binding_cutoff_sequence=int(row["binding_cutoff"]),
        document_catalog_version=int(row["document_catalog_version"]),
        document_entitlement_version=int(row["document_entitlement_version"]),
        access_policy_version=principal.policy_version,
        access_scope_digest=_access_scope_digest(principal),
    )


def _validate_snapshot(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    snapshot: RetrievalSnapshot,
    *,
    historical: bool = False,
) -> None:
    if principal.policy_version != snapshot.access_policy_version:
        raise RetrievalStaleSnapshot("access policy version changed after bootstrap")
    if _access_scope_digest(principal) != snapshot.access_scope_digest:
        raise RetrievalStaleSnapshot("principal access scope changed after bootstrap")
    current = _freeze_snapshot(cursor, tenant_id, principal, snapshot.scope_id)
    requested = (
        snapshot.evidence_cutoff_sequence,
        snapshot.semantic_cutoff_version,
        snapshot.object_cutoff_version,
        snapshot.binding_cutoff_sequence,
        snapshot.document_catalog_version,
        snapshot.document_entitlement_version,
    )
    available = (
        current.evidence_cutoff_sequence,
        current.semantic_cutoff_version,
        current.object_cutoff_version,
        current.binding_cutoff_sequence,
        current.document_catalog_version,
        current.document_entitlement_version,
    )
    if any(
        requested_item > available_item
        for requested_item, available_item in zip(requested, available, strict=True)
    ):
        raise RetrievalStaleSnapshot("requested canonical snapshot is not available")
    if (
        not historical
        and snapshot.document_entitlement_version != current.document_entitlement_version
    ):
        raise RetrievalStaleSnapshot("document entitlement version changed after bootstrap")


def _validate_retrieval_versions(snapshot: RetrievalSnapshot) -> None:
    if (
        snapshot.compiler_version != COMPILER_VERSION
        or snapshot.program_version != PROGRAM_VERSION
        or snapshot.fusion_version != FUSION_VERSION
    ):
        raise RetrievalStaleSnapshot(
            "requested deterministic Retrieval implementation is not available"
        )


def _identity_visible_rows(
    cursor: Any,
    rows: list[Any],
    tenant_id: TenantId,
    principal: PrincipalContext,
    evidence_cutoff: int,
    *,
    object_cutoff_version: int,
) -> list[Any]:
    rows = _identity_definition_rows(cursor, rows, tenant_id, principal, evidence_cutoff)
    visible = visible_identity_representatives(
        cursor,
        tenant_id,
        principal,
        tuple(ObjectId(row["object_id"]) for row in rows),
        object_cutoff_version,
        evidence_cutoff,
    )
    return [row for row in rows if ObjectId(row["object_id"]) in visible]


def _load_search_lexicons(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    snapshot: RetrievalSnapshot,
    request: SearchRequest,
) -> tuple[
    tuple[ObjectLexiconEntry, ...],
    tuple[SourceLexiconEntry, ...],
    tuple[ActorLexiconEntry, ...],
    frozenset[ObjectId],
]:
    phrases = sorted(
        {phrase for question in request.questions for phrase in _question_phrases(question)}
    )
    object_tokens = [
        handle.token for handle in (*request.anchors.object_handles, *request.hard_object_handles)
    ]
    cursor.execute(
        """
        WITH matched AS (
            SELECT object.object_id
            FROM objects.objects AS object
            WHERE object.tenant_id = %s
              AND object.created_registry_version <= %s
              AND (
                  object.normalized_name = ANY(%s::text[])
                  OR ('h_' || substr(encode(sha256(convert_to(
                      %s || ':' || %s || ':' || %s || ':object:' || object.object_id,
                      'UTF8'
                  )), 'hex'), 1, 24)) = ANY(%s::text[])
              )
            UNION
            SELECT alias.object_id
            FROM objects.object_aliases AS alias
            WHERE alias.tenant_id = %s
              AND alias.created_registry_version <= %s
              AND alias.normalized_alias = ANY(%s::text[])
        )
        SELECT object.*,
               COALESCE(array_agg(alias.alias ORDER BY alias.normalized_alias)
                        FILTER (WHERE alias.alias_id IS NOT NULL), '{}') AS aliases
        FROM matched
        JOIN objects.objects AS object
          ON object.tenant_id = %s AND object.object_id = matched.object_id
        LEFT JOIN objects.object_aliases AS alias
          ON alias.tenant_id = object.tenant_id
         AND alias.object_id = object.object_id
         AND alias.created_registry_version <= %s
        GROUP BY object.tenant_id, object.object_id
        ORDER BY object.object_id
        """,
        (
            str(tenant_id),
            snapshot.object_cutoff_version,
            phrases,
            str(tenant_id),
            str(snapshot.scope_id),
            snapshot.access_scope_digest,
            object_tokens,
            str(tenant_id),
            snapshot.object_cutoff_version,
            phrases,
            str(tenant_id),
            snapshot.object_cutoff_version,
        ),
    )
    object_rows = _identity_visible_rows(
        cursor,
        cursor.fetchall(),
        tenant_id,
        principal,
        snapshot.evidence_cutoff_sequence,
        object_cutoff_version=snapshot.object_cutoff_version,
    )
    object_rows = [
        row
        for row in object_rows
        if any(
            normalize_alias(name) in phrases for name in (row["canonical_name"], *row["aliases"])
        )
        or _handle(tenant_id, snapshot, HandleKind.OBJECT, str(row["object_id"])).token
        in object_tokens
    ]
    object_scope = resolve_object_scope(
        cursor,
        tenant_id,
        snapshot.object_cutoff_version,
        (ObjectId(row["object_id"]) for row in object_rows),
        principal=principal,
        evidence_cutoff_sequence=snapshot.evidence_cutoff_sequence,
    )
    object_entries = tuple(
        ObjectLexiconEntry(
            object_id=str(object_scope.representative_for(ObjectId(row["object_id"]))),
            handle=_handle(
                tenant_id,
                snapshot,
                HandleKind.OBJECT,
                str(row["object_id"]),
            ),
            names=(row["canonical_name"], *tuple(row["aliases"])),
        )
        for row in object_rows
    )
    object_by_handle = {item.handle: ObjectId(item.object_id) for item in object_entries}
    try:
        hard_object_ids = frozenset(
            object_by_handle[handle] for handle in request.hard_object_handles
        )
    except KeyError as error:
        raise RetrievalHandleError(
            "search Object handle was not issued for the frozen scope"
        ) from error

    source_tokens = [handle.token for handle in request.anchors.source_handles]
    cursor.execute(
        """
        WITH matching AS MATERIALIZED (
            SELECT descriptor.*
            FROM evidence.source_descriptors AS descriptor
            WHERE descriptor.tenant_id = %s
              AND (
                  descriptor.source_instance_id = ANY(%s::text[])
                  OR ('h_' || substr(encode(sha256(convert_to(
                      %s || ':' || %s || ':' || %s || ':source_instance:' ||
                      descriptor.source_instance_id || ':' || descriptor.descriptor_version,
                      'UTF8'
                  )), 'hex'), 1, 24)) = ANY(%s::text[])
              )
        )
        SELECT descriptor.*
        FROM matching AS descriptor
        CROSS JOIN LATERAL (
            -- One visible record establishes this descriptor, regardless of its
            -- history size. Keep the bounded probe instead of a corpus semi-join.
            SELECT 1
            FROM evidence.items AS item
            WHERE item.tenant_id = descriptor.tenant_id
              AND item.source_instance_id = descriptor.source_instance_id
              AND item.source_descriptor_version = descriptor.descriptor_version
              AND item.evidence_sequence <= %s
              AND item.access_compartments <@ %s::text[]
              AND evidence.document_evidence_visible_at(
                  item.tenant_id, item.evidence_id, %s, %s::text[], %s, %s
              )
            LIMIT 1
        ) AS visible
        ORDER BY descriptor.source_instance_id, descriptor.descriptor_version
        """,
        (
            str(tenant_id),
            phrases,
            str(tenant_id),
            str(snapshot.scope_id),
            snapshot.access_scope_digest,
            source_tokens,
            snapshot.evidence_cutoff_sequence,
            sorted(principal.compartments),
            str(principal.principal_id),
            sorted(principal.compartments),
            snapshot.document_catalog_version,
            snapshot.document_entitlement_version,
        ),
    )
    source_entries = tuple(
        SourceLexiconEntry(
            source_id=str(row["source_instance_id"]),
            handle=_handle(
                tenant_id,
                snapshot,
                HandleKind.SOURCE_INSTANCE,
                f"{row['source_instance_id']}:{row['descriptor_version']}",
            ),
            searchable_text=" ".join(
                (
                    row["source_type"],
                    row["semantic_role"],
                    row["authority_notes"],
                    row["freshness_notes"],
                )
            ),
            names=(row["source_type"],),
        )
        for row in cursor.fetchall()
    )

    actor_literals = sorted(
        {
            match.group(0)
            for question in request.questions
            for match in _ACTOR_LITERAL.finditer(question)
        }
    )
    cursor.execute(
        """
        SELECT DISTINCT author_locator
        FROM evidence.items AS item
        WHERE item.tenant_id = %s
          AND item.evidence_sequence <= %s
          AND item.access_compartments <@ %s::text[]
          AND evidence.document_evidence_visible_at(
              item.tenant_id, item.evidence_id, %s, %s::text[], %s, %s
          )
          AND item.author_locator = ANY(%s::text[])
        ORDER BY author_locator
        """,
        (
            str(tenant_id),
            snapshot.evidence_cutoff_sequence,
            sorted(principal.compartments),
            str(principal.principal_id),
            sorted(principal.compartments),
            snapshot.document_catalog_version,
            snapshot.document_entitlement_version,
            actor_literals,
        ),
    )
    actor_entries = tuple(
        ActorLexiconEntry(locator=row["author_locator"]) for row in cursor.fetchall()
    )
    return object_entries, source_entries, actor_entries, hard_object_ids


def _question_phrases(value: str) -> frozenset[str]:
    words = [
        item
        for item in re.findall(r"[\w@.:+%-]+", unicodedata.normalize("NFKC", value).casefold())
        if item
    ]
    return frozenset(
        " ".join(words[start:end])
        for start in range(len(words))
        for end in range(start + 1, min(len(words), start + 6) + 1)
    )


def _hydrate_state_evidence(
    tenant_id: TenantId,
    snapshot: RetrievalSnapshot,
    state: _State,
    evidence_ids: tuple[EvidenceId, ...],
) -> EvidenceHydration:
    records = tuple(state.evidence[identifier] for identifier in evidence_ids)
    object_ids = frozenset(obj for item in records for obj in item.context_object_ids)
    source_keys = {(item.source_id, item.descriptor_version) for item in records}
    return EvidenceHydration(
        evidence=tuple(
            _context_evidence(
                tenant_id,
                snapshot,
                item,
                visible_object_ids=object_ids,
                source_type=state.sources[(item.source_id, item.descriptor_version)].source_type,
            )
            for item in records
        ),
        objects=tuple(
            _context_object(tenant_id, snapshot, state.objects[identifier])
            for identifier in sorted(object_ids, key=str)
        ),
        sources=tuple(
            _context_source(tenant_id, snapshot, state.sources[key])
            for key in sorted(source_keys, key=lambda value: (str(value[0]), value[1]))
        ),
    )


def _source_page(
    tenant_id: TenantId,
    snapshot: RetrievalSnapshot,
    source_locator: str,
    ordered: tuple[EvidenceId, ...],
    offset: int,
    hydrate: Callable[[tuple[EvidenceId, ...]], EvidenceHydration],
    *,
    source_scope_id: str | None = None,
    read_scope: Literal["item", "conversation"] = "item",
) -> SourceReadPage:
    """One page definition for direct reads and acquisition-time coverage proofs."""
    if offset >= len(ordered):
        raise ValueError("Source page offset is beyond the authorized source scope")
    selected = ordered[offset : offset + 6]
    context = hydrate(selected)
    while len(selected) > 1 and len(context.model_dump_json()) > 24_000:
        selected = selected[:-1]
        context = hydrate(selected)
    by_handle = {item.handle: item for item in context.evidence}
    context = context.model_copy(
        update={
            "evidence": tuple(
                by_handle[_handle(tenant_id, snapshot, HandleKind.EVIDENCE, str(item))]
                for item in selected
            )
        }
    )
    end = offset + len(selected)
    return SourceReadPage(
        source_locator=source_locator,
        read_scope=read_scope,
        source_scope_id=source_scope_id,
        snapshot=snapshot,
        offset=offset,
        total_records=len(ordered),
        next_offset=end if end < len(ordered) else None,
        evidence_ids=selected,
        context=context,
    )


def _notion_page_id(reference: str) -> str | None:
    """Normalize native Notion page URLs, never arbitrary hosts or URL query text."""
    from urllib.parse import urlsplit

    parsed = urlsplit(reference)
    host = (parsed.hostname or "").casefold()
    if parsed.scheme not in {"http", "https", "notion"} or not (
        host in {"app.notion.com", "notion.so", "www.notion.so"}
        or host.endswith(".notion.site")
        or parsed.scheme == "notion"
    ):
        return None
    match = re.search(
        r"(?:^|[-/])([a-f0-9]{32}|[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12})$",
        parsed.path.rstrip("/"),
        re.IGNORECASE,
    )
    return None if match is None else match.group(1).replace("-", "").casefold()


def _slack_conversation_scope(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    snapshot: RetrievalSnapshot,
    seed_id: EvidenceId,
) -> tuple[str, tuple[EvidenceId, ...]]:
    """Selected native Slack thread at the frozen cutoff, under current source access."""
    cursor.execute(
        "SELECT source_instance_id,source_locator,attributes FROM evidence.items "
        "WHERE tenant_id=%s AND evidence_id=%s",
        (str(tenant_id), str(seed_id)),
    )
    seed = cursor.fetchone()
    locator = seed["source_locator"]
    thread = dict(seed["attributes"]).get("slack_thread_timestamp", "")
    prefix, _, timestamp = locator.rpartition("/")
    if (
        not locator.startswith("slack://")
        or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", thread)
        or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", timestamp)
    ):
        raise ValueError("Conversation scope requires a native Slack thread identity")
    root = prefix + "/" + thread
    cursor.execute(
        """
        SELECT item.evidence_id,item.source_locator
        FROM evidence.items item
        WHERE item.tenant_id=%s AND item.source_instance_id=%s
          AND item.evidence_sequence<=%s
          AND left(item.source_locator,length(%s))=%s
          AND substring(item.source_locator FROM '[^/]+$') ~ '^[0-9]+([.][0-9]+)?$'
          AND (item.source_locator=%s OR item.attributes @>
               jsonb_build_array(jsonb_build_array('slack_thread_timestamp',%s::text)))
          AND NOT EXISTS (
              SELECT 1 FROM evidence.items newer
              WHERE newer.tenant_id=item.tenant_id
                AND newer.source_instance_id=item.source_instance_id
                AND newer.source_locator=item.source_locator
                AND newer.evidence_sequence>item.evidence_sequence
                AND newer.evidence_sequence<=%s
          )
          AND item.access_compartments <@ %s::text[]
          AND evidence.document_evidence_visible_at(
              item.tenant_id,item.evidence_id,%s,%s::text[],%s,%s
          )
        ORDER BY (item.source_locator=%s) DESC,
                 substring(item.source_locator FROM '[^/]+$')::numeric,item.evidence_id
        """,
        (
            str(tenant_id),
            seed["source_instance_id"],
            snapshot.evidence_cutoff_sequence,
            prefix + "/",
            prefix + "/",
            root,
            thread,
            snapshot.evidence_cutoff_sequence,
            sorted(principal.compartments),
            str(principal.principal_id),
            sorted(principal.compartments),
            snapshot.document_catalog_version,
            snapshot.document_entitlement_version,
            root,
        ),
    )
    members = tuple(EvidenceId(row["evidence_id"]) for row in cursor.fetchall())
    if not members:
        raise RetrievalNotFound("Conversation is not available in the authorized snapshot")
    scope_id = hashlib.sha256(
        json.dumps(
            [
                str(tenant_id),
                snapshot.model_dump(mode="json"),
                seed["source_instance_id"],
                root,
                "conversation",
            ],
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()
    return scope_id, members


def _exact_source_reads(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    request: SearchRequest,
    *,
    complete: bool = False,
    source_scopes: dict[str, str] | None = None,
    source_members: dict[str, tuple[EvidenceId, ...]] | None = None,
) -> tuple[dict[str, tuple[RunHandle, ...]], frozenset[str]]:
    """Resolve explicit direct reads without treating arbitrary URLs as authority."""
    result: dict[str, tuple[RunHandle, ...]] = {}
    unavailable: set[str] = set()
    reads: list[tuple[str, str, bool, str, bool, str | None]] = [
        (request.questions[0], reference, True, request.questions[0], False, None)
        for reference in request.source_reads
    ]
    issued_evidence = {h.token: h for h in request.anchors.shown_evidence_handles}
    for question in request.questions:
        if request.source_reads and question == request.questions[0]:
            continue
        evidence_read = re.fullmatch(r"\s*evidence:([^\s]+)\s*", question, re.IGNORECASE)
        if evidence_read is not None:
            handle = issued_evidence.get(evidence_read.group(1))
            if handle is None:
                raise RetrievalHandleError(
                    "Exact Evidence read requires an issued Evidence reference"
                )
            result[question] = (handle,)
            continue
        # Retain the original explicit command shorthand for existing callers.
        match = re.fullmatch(
            r"\s*(?:read|open|fetch|show)\s+<?"
            rf"({SOURCE_REFERENCE_BODY})>?"
            r"(?:\s+about\s+(.+))?\s*",
            question,
            flags=re.IGNORECASE,
        )
        if match is not None:
            reads.append((question, match.group(1), False, match.group(2) or "", False, None))
        citing_match = re.fullmatch(
            r"\s*(sources|evidence|documents|issues|messages)\s+"
            r"(?:citing|referencing|linking to)\s+<?([a-z][a-z0-9+.-]*://[^\s<>]+)>?\s*",
            question,
            flags=re.IGNORECASE,
        )
        if citing_match is not None:
            source_type = {"issues": "jira", "messages": "slack", "documents": "document"}.get(
                citing_match.group(1).casefold()
            )
            reads.append((question, citing_match.group(2), False, "", True, source_type))
    for question, reference, family, topic, citing, source_type in reads:
        if not re.fullmatch(SOURCE_REFERENCE_PATTERN, reference):
            raise RetrievalSourceReferenceError(
                "Source read requires an exact locator or issue key",
                code="invalid_source_reference",
            )
        issue_key = re.fullmatch(ISSUE_REFERENCE_PATTERN, reference) is not None
        notion_id = _notion_page_id(reference)
        # Native block locators are exact registered sections, not page aliases.
        # In particular, an unavailable block must not fall back to the whole page.
        if not citing and reference.partition("#")[2].startswith("block="):
            notion_id = None
        if notion_id is None:
            reference_pattern = re.escape(reference)
            if citing:
                reference_pattern += r"(?:$|[?#.,;!\s<>()\[\]|])"
        else:
            page_pattern = "-?".join(
                (notion_id[:8], notion_id[8:12], notion_id[12:16], notion_id[16:20], notion_id[20:])
            )
            reference_pattern = (
                r"(?:https?://(?:app\.notion\.com|(?:www\.)?notion\.so|"
                r"[a-z0-9.-]+\.notion\.site)|notion://[^/]+)/"
                r"[^\s<>()\[\]|]*" + page_pattern + r"(?:$|[?#/\s<>()\[\]|])"
            )
        # Every supported UUID spelling contains its first eight hex digits intact.
        # CASE skips the full alias regex for unrelated locators without granting access.
        cursor.execute(
            """
            WITH candidates AS MATERIALIZED (
                SELECT item.tenant_id,item.evidence_id,item.source_locator,
                       item.source_instance_id,item.source_descriptor_version,
                       item.evidence_kind,item.evidence_sequence,item.access_compartments
                FROM evidence.items AS item
                WHERE item.tenant_id=%s AND item.evidence_sequence<=%s
                  AND ((%s AND item.content ~* %s) OR (NOT %s AND (item.source_locator=%s OR
                       (CASE WHEN strpos(lower(item.source_locator), %s::text)>0
                             THEN item.source_locator ~* %s ELSE false END) OR
                       (%s AND
                        regexp_replace(item.source_locator, '^.*/', '')=%s) OR
                       (%s AND item.source_locator ~ '^jira:issue:[^:]+$'
                        AND item.attributes @> jsonb_build_array(
                            jsonb_build_array('jira_issue_key',%s::text))) OR
                       EXISTS (
                           SELECT 1 FROM evidence.document_revision_sections AS section
                           JOIN evidence.document_revisions AS revision
                             ON revision.tenant_id=section.tenant_id
                            AND revision.source_instance_id=section.source_instance_id
                            AND revision.document_key=section.document_key
                            AND revision.revision_key=section.revision_key
                           WHERE section.tenant_id=item.tenant_id
                             AND section.evidence_id=item.evidence_id
                             AND revision.source_locator=%s
                       ))))
            )
            SELECT item.evidence_id, item.source_locator, item.source_instance_id
            FROM candidates AS item
            WHERE item.access_compartments <@ %s::text[]
              AND evidence.document_evidence_visible_at(
                  item.tenant_id,item.evidence_id,%s,%s::text[],%s,%s
              )
              AND (%s::text IS NULL OR (%s='document' AND item.evidence_kind='document') OR EXISTS (
                  SELECT 1 FROM evidence.source_descriptors descriptor
                  WHERE descriptor.tenant_id=item.tenant_id
                    AND descriptor.source_instance_id=item.source_instance_id
                    AND descriptor.descriptor_version=item.source_descriptor_version
                    AND descriptor.source_type=%s
              ))
            ORDER BY item.evidence_sequence DESC
            """,
            (
                str(tenant_id),
                request.snapshot.evidence_cutoff_sequence,
                citing,
                reference_pattern,
                citing,
                reference,
                notion_id[:8] if notion_id is not None else None,
                reference_pattern,
                issue_key,
                reference,
                bool(re.fullmatch(r"[A-Z][A-Z0-9]+-\d+", reference)),
                reference,
                reference,
                sorted(principal.compartments),
                str(principal.principal_id),
                sorted(principal.compartments),
                request.snapshot.document_catalog_version,
                request.snapshot.document_entitlement_version,
                source_type,
                source_type,
                source_type,
            ),
        )
        rows = cursor.fetchall()
        if not rows:
            if family or len(request.questions) == 1:
                raise RetrievalNotFound(
                    "Requested source is not available in the authorized snapshot"
                )
            unavailable.add(question)
            continue
        if citing:
            result[question] = tuple(
                _handle(tenant_id, request.snapshot, HandleKind.EVIDENCE, row["evidence_id"])
                for row in rows
            )
            continue
        if (
            issue_key
            and len({(row["source_instance_id"], row["source_locator"]) for row in rows}) != 1
        ):
            raise RetrievalSourceReferenceError(
                "Source key is ambiguous; use its exact locator", code="ambiguous_source_reference"
            )
        if len({row["source_instance_id"] for row in rows}) != 1:
            raise RetrievalSourceReferenceError(
                "Source locator is ambiguous across source instances",
                code="ambiguous_source_reference",
            )
        root = rows[0]
        selected = [root]
        # The registered active revision owns the root/section distinction. A page
        # alias must not use its newest section locator as the document's root.
        cursor.execute(
            """
            WITH scopes AS (
                SELECT seed.*, revision.source_locator AS root_locator, head.catalog_version,
                       (revision.source_locator=%s) AS exact_root,
                       (seed.source_locator=%s AND revision.source_locator<>%s) AS exact_section
                FROM evidence.document_head_transitions AS head
                JOIN evidence.document_revisions AS revision
                  ON revision.tenant_id=head.tenant_id
                 AND revision.source_instance_id=head.source_instance_id
                 AND revision.document_key=head.document_key
                 AND revision.revision_key=head.revision_key
                JOIN evidence.document_revision_sections AS seed
                  ON seed.tenant_id=head.tenant_id
                 AND seed.source_instance_id=head.source_instance_id
                 AND seed.document_key=head.document_key
                 AND seed.revision_key=head.revision_key
                WHERE head.tenant_id=%s AND seed.evidence_id=ANY(%s::text[])
                  AND head.is_active
                  AND head.catalog_version=(
                      SELECT max(candidate.catalog_version)
                      FROM evidence.document_head_transitions AS candidate
                      WHERE candidate.tenant_id=head.tenant_id
                        AND candidate.source_instance_id=head.source_instance_id
                        AND candidate.document_key=head.document_key
                        AND candidate.catalog_version<=%s
                  )
                  AND ((seed.source_locator=%s AND revision.source_locator<>%s)
                       OR revision.source_locator=%s
                       OR (%s::text IS NOT NULL AND revision.source_locator ~* %s))
            ), selected_scope AS (
                SELECT * FROM scopes
                ORDER BY exact_root DESC,exact_section DESC,catalog_version DESC,evidence_id DESC
                LIMIT 1
            )
            SELECT sibling.evidence_id, item.content,
                   CASE WHEN scope.exact_section THEN scope.source_locator
                        ELSE scope.root_locator END AS scope_locator
            FROM selected_scope AS scope
            JOIN evidence.document_revision_sections AS sibling
              ON sibling.tenant_id=scope.tenant_id
             AND sibling.source_instance_id=scope.source_instance_id
             AND sibling.document_key=scope.document_key
             AND sibling.revision_key=scope.revision_key
             AND (NOT scope.exact_section OR sibling.evidence_id=scope.evidence_id)
            JOIN evidence.items AS item
              ON item.tenant_id=sibling.tenant_id AND item.evidence_id=sibling.evidence_id
            WHERE item.evidence_sequence<=%s
              AND item.access_compartments <@ %s::text[]
              AND evidence.document_evidence_visible_at(
                  item.tenant_id,item.evidence_id,%s,%s::text[],%s,%s
              )
            ORDER BY sibling.ordinal, sibling.evidence_id
            """,
            (
                reference,
                reference,
                reference,
                str(tenant_id),
                [row["evidence_id"] for row in rows],
                request.snapshot.document_catalog_version,
                reference,
                reference,
                reference,
                notion_id,
                reference_pattern,
                request.snapshot.evidence_cutoff_sequence,
                sorted(principal.compartments),
                str(principal.principal_id),
                sorted(principal.compartments),
                request.snapshot.document_catalog_version,
                request.snapshot.document_entitlement_version,
            ),
        )
        sections = cursor.fetchall()
        if sections:
            root["scope_locator"] = sections[0]["scope_locator"]
            terms = set(re.findall(r"\w{3,}", topic.casefold()))
            # Cheap lexical orientation within the already authorized document;
            # no global topical candidates or model-selected source authority.
            if not complete:
                sections.sort(
                    key=lambda row: -len(terms & set(re.findall(r"\w+", row["content"].casefold())))
                )
            selected = sections
        if family:
            # Resolve the root first so a bare key cannot silently mix Jira instances.
            cursor.execute(
                """
                SELECT DISTINCT ON (item.source_locator)
                       item.evidence_id, item.source_locator
                FROM evidence.items AS item
                WHERE item.tenant_id=%s AND item.evidence_sequence<=%s
                  AND item.source_instance_id=%s
                  AND item.access_compartments <@ %s::text[]
                  AND evidence.document_evidence_visible_at(
                      item.tenant_id,item.evidence_id,%s,%s::text[],%s,%s
                  )
                  AND starts_with(item.source_locator, %s)
                ORDER BY item.source_locator, item.evidence_sequence DESC
                """,
                (
                    str(tenant_id),
                    request.snapshot.evidence_cutoff_sequence,
                    root["source_instance_id"],
                    sorted(principal.compartments),
                    str(principal.principal_id),
                    sorted(principal.compartments),
                    request.snapshot.document_catalog_version,
                    request.snapshot.document_entitlement_version,
                    root.get("scope_locator", root["source_locator"])
                    + (
                        ":comment:"
                        if root["source_locator"].startswith("jira:issue:")
                        else "/comment/"
                    ),
                ),
            )
            selected.extend(cursor.fetchall())
        if source_scopes is not None and family:
            # Computed from the resolver's root, never a caller alias or page slice.
            # Snapshot fixes revisions/membership; source instance and the selected
            # root/section locator keep independently registered scopes distinct.
            source_scopes[reference] = hashlib.sha256(
                json.dumps(
                    [
                        str(tenant_id),
                        request.snapshot.model_dump(mode="json"),
                        root["source_instance_id"],
                        root.get("scope_locator", root["source_locator"]),
                    ],
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode()
            ).hexdigest()
        if source_members is not None and family:
            source_members[reference] = tuple(
                dict.fromkeys(EvidenceId(row["evidence_id"]) for row in selected)
            )
        result[question] = tuple(
            dict.fromkeys(
                (
                    *result.get(question, ()),
                    *(
                        _handle(
                            tenant_id, request.snapshot, HandleKind.EVIDENCE, row["evidence_id"]
                        )
                        for row in selected
                    ),
                )
            )
        )
    if len(unavailable) == len(request.questions):
        raise RetrievalNotFound("Requested sources are not available in the authorized snapshot")
    return result, frozenset(unavailable)


def _resolve_exact_handles(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    snapshot: RetrievalSnapshot,
    frames: tuple[CompiledQueryFrame, ...],
) -> dict[RunHandle, str]:
    evidence_handles = {handle for frame in frames for handle in frame.explicit_evidence_handles}
    proposition_handles = {
        handle for frame in frames for handle in frame.explicit_proposition_handles
    }
    result: dict[RunHandle, str] = {}
    if evidence_handles:
        cursor.execute(
            """
            SELECT evidence_id
            FROM evidence.items AS item
            WHERE item.tenant_id = %s
              AND item.evidence_sequence <= %s
              AND item.access_compartments <@ %s::text[]
              AND evidence.document_evidence_visible_at(
                  item.tenant_id, item.evidence_id, %s, %s::text[], %s, %s
              )
              AND ('h_' || substr(encode(sha256(convert_to(
                  %s || ':' || %s || ':' || %s || ':evidence:' || item.evidence_id,
                  'UTF8'
              )), 'hex'), 1, 24)) = ANY(%s::text[])
            """,
            (
                str(tenant_id),
                snapshot.evidence_cutoff_sequence,
                sorted(principal.compartments),
                str(principal.principal_id),
                sorted(principal.compartments),
                snapshot.document_catalog_version,
                snapshot.document_entitlement_version,
                str(tenant_id),
                str(snapshot.scope_id),
                snapshot.access_scope_digest,
                [item.token for item in evidence_handles],
            ),
        )
        for row in cursor.fetchall():
            canonical_id = str(row["evidence_id"])
            result[_handle(tenant_id, snapshot, HandleKind.EVIDENCE, canonical_id)] = canonical_id
    if proposition_handles:
        cursor.execute(
            """
            SELECT proposition_id
            FROM memory.propositions
            WHERE tenant_id = %s
              AND created_semantic_version <= %s
              AND access_compartments <@ %s::text[]
              AND ('h_' || substr(encode(sha256(convert_to(
                  %s || ':' || %s || ':' || %s || ':proposition:' || proposition_id,
                  'UTF8'
              )), 'hex'), 1, 24)) = ANY(%s::text[])
            """,
            (
                str(tenant_id),
                snapshot.semantic_cutoff_version,
                sorted(principal.compartments),
                str(tenant_id),
                str(snapshot.scope_id),
                snapshot.access_scope_digest,
                [item.token for item in proposition_handles],
            ),
        )
        for row in cursor.fetchall():
            canonical_id = str(row["proposition_id"])
            result[_handle(tenant_id, snapshot, HandleKind.PROPOSITION, canonical_id)] = (
                canonical_id
            )
    return result


def _replay_payload_from_exposure(
    result: SearchResultBundle,
    exposure: CanonicalExposure,
) -> SearchReplayPayload:
    if result.results.snapshot != exposure.snapshot:
        raise RetrievalHandleError("Search handoff exposure snapshot changed")
    by_handle = {
        **{item.handle: str(item.evidence_id) for item in exposure.evidence},
        **{item.handle: str(item.object_id) for item in exposure.objects},
        **{item.handle: str(item.proposition_id) for item in exposure.propositions},
    }

    def ids(rows: tuple[Any, ...]) -> tuple[str, ...]:
        try:
            return tuple(by_handle[item.handle] for item in rows)
        except KeyError as error:
            raise RetrievalHandleError(
                "Search handoff contains an unresolvable issued handle"
            ) from error

    context = result.results
    return _replay_payload_from_ids(
        result,
        ids(context.visible_evidence),
        ids(context.resolved_objects),
        ids(context.current_propositions),
        ids(context.historical_predecessors),
        ids(context.directly_affected_propositions),
    )


def _replay_payload_from_ids(
    result: SearchResultBundle,
    evidence_ids: tuple[str, ...],
    object_ids: tuple[str, ...],
    current_ids: tuple[str, ...],
    historical_ids: tuple[str, ...],
    direct_ids: tuple[str, ...],
) -> SearchReplayPayload:
    context = result.results
    evidence_by_handle = {
        item.handle: EvidenceId(canonical_id)
        for item, canonical_id in zip(context.visible_evidence, evidence_ids, strict=True)
    }
    return SearchReplayPayload(
        evidence_ids=tuple(EvidenceId(item) for item in evidence_ids),
        object_ids=tuple(ObjectId(item) for item in object_ids),
        current_proposition_ids=tuple(PropositionId(item) for item in current_ids),
        historical_proposition_ids=tuple(PropositionId(item) for item in historical_ids),
        directly_affected_proposition_ids=tuple(PropositionId(item) for item in direct_ids),
        source_handles=tuple(item.handle for item in context.source_context),
        evidence_candidate_ids=tuple(
            evidence_by_handle[item] for item in context.evidence_candidates
        ),
        counterevidence_candidate_ids=tuple(
            evidence_by_handle[item] for item in context.counterevidence_candidates
        ),
        unsettled_reconciliation_coverage=context.unsettled_reconciliation_coverage,
        retrieval_coverage=context.retrieval_coverage,
        budget_report=context.budget_report,
        why_retrieved=context.why_retrieved,
        information_needs=result.information_needs,
        plan_digest=result.plan_digest,
        result_count=result.result_count,
    )


def _canonical_exposure_from_state(
    tenant_id: TenantId,
    context: ContextBundle,
    state: _State,
) -> CanonicalExposure:
    """Project the exact namespace from the raw state this read already authorized."""
    evidence_handles = {item.handle for item in context.visible_evidence}
    object_handles = {item.handle for item in context.resolved_objects}
    proposition_handles = {item.handle for item in context.propositions}
    evidence = tuple(
        ExposedEvidence(
            handle=handle,
            evidence_id=item.evidence_id,
            bound_object_ids=tuple(sorted(item.object_ids, key=str)),
            author_object_id=item.author_object_id,
            identity_support_evidence_ids=item.identity_support_evidence_ids,
        )
        for item in state.evidence.values()
        if (
            handle := _handle(
                tenant_id,
                context.snapshot,
                HandleKind.EVIDENCE,
                str(item.evidence_id),
            )
        )
        in evidence_handles
    )
    objects = tuple(
        ExposedObject(handle=handle, object_id=item.object_id)
        for item in state.objects.values()
        if (
            handle := _handle(
                tenant_id,
                context.snapshot,
                HandleKind.OBJECT,
                str(item.object_id),
            )
        )
        in object_handles
    )
    exposed_object_ids = {item.object_id for item in objects}
    evidence = tuple(
        item.model_copy(
            update={
                "bound_object_ids": tuple(
                    object_id
                    for object_id in item.bound_object_ids
                    if object_id in exposed_object_ids
                ),
                "author_object_id": item.author_object_id
                if item.author_object_id in exposed_object_ids
                else None,
            }
        )
        for item in evidence
    )
    propositions = tuple(
        ExposedProposition(
            handle=handle,
            proposition_id=item.proposition_id,
            proposition_version=item.proposition_version,
        )
        for item in state.propositions.values()
        if (
            handle := _handle(
                tenant_id,
                context.snapshot,
                HandleKind.PROPOSITION,
                str(item.proposition_id),
            )
        )
        in proposition_handles
    )
    if {item.handle for item in evidence} != evidence_handles:
        raise RetrievalHandleError("context contains an unresolvable Evidence handle")
    if {item.handle for item in objects} != object_handles:
        raise RetrievalHandleError("context contains an unresolvable Object handle")
    if {item.handle for item in propositions} != proposition_handles:
        raise RetrievalHandleError("context contains an unresolvable Proposition handle")
    exposed_evidence_ids = {item.evidence_id for item in evidence}
    binding_ids = tuple(
        sorted(
            {
                binding_id
                for evidence_id in exposed_evidence_ids
                for binding_id in state.evidence[evidence_id].binding_ids
            }
        )
    )
    return CanonicalExposure(
        snapshot=context.snapshot,
        evidence=tuple(sorted(evidence, key=lambda item: str(item.handle))),
        objects=tuple(sorted(objects, key=lambda item: str(item.handle))),
        propositions=tuple(sorted(propositions, key=lambda item: str(item.handle))),
        current_binding_ids=binding_ids,
    )


def _resolve_context_handles(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    snapshot: RetrievalSnapshot,
    handles: tuple[RunHandle, ...],
    kind: HandleKind,
    *,
    _known_ids: tuple[str, ...] = (),
) -> tuple[str, ...]:
    if not handles:
        return ()
    hinted = {
        _handle(tenant_id, snapshot, kind, identifier): identifier for identifier in _known_ids
    }
    known_handles = tuple(handle for handle in handles if handle in hinted)
    unknown = tuple(handle for handle in handles if handle not in hinted)
    # Restrict only a completely known batch. Unknown/mixed handles keep the
    # original exact resolver, so a partial hint cannot hide a valid result.
    point_ids = (
        tuple(dict.fromkeys(hinted[h] for h in known_handles))
        if known_handles and not unknown
        else ()
    )
    tokens = [item.token for item in handles]
    if kind == HandleKind.EVIDENCE:
        cursor.execute(
            f"""
            SELECT evidence_id AS canonical_id
            FROM evidence.items AS item
            WHERE item.tenant_id = %s
              {"AND item.evidence_id = ANY(%s::text[])" if point_ids else ""}
              AND item.evidence_sequence <= %s
              AND item.access_compartments <@ %s::text[]
              AND evidence.document_evidence_visible_at(
                  item.tenant_id, item.evidence_id, %s, %s::text[], %s, %s
              )
              AND ('h_' || substr(encode(sha256(convert_to(
                  %s || ':' || %s || ':' || %s || ':evidence:' || item.evidence_id,
                  'UTF8'
              )), 'hex'), 1, 24)) = ANY(%s::text[])
            """,
            (
                str(tenant_id),
                *((list(point_ids),) if point_ids else ()),
                snapshot.evidence_cutoff_sequence,
                sorted(principal.compartments),
                str(principal.principal_id),
                sorted(principal.compartments),
                snapshot.document_catalog_version,
                snapshot.document_entitlement_version,
                str(tenant_id),
                str(snapshot.scope_id),
                snapshot.access_scope_digest,
                tokens,
            ),
        )
    elif kind == HandleKind.PROPOSITION:
        cursor.execute(
            f"""
            SELECT proposition_id AS canonical_id
            FROM memory.propositions
            WHERE tenant_id = %s
              {"AND proposition_id = ANY(%s::text[])" if point_ids else ""}
              AND created_semantic_version <= %s
              AND access_compartments <@ %s::text[]
              AND ('h_' || substr(encode(sha256(convert_to(
                  %s || ':' || %s || ':' || %s || ':proposition:' || proposition_id,
                  'UTF8'
              )), 'hex'), 1, 24)) = ANY(%s::text[])
            """,
            (
                str(tenant_id),
                *((list(point_ids),) if point_ids else ()),
                snapshot.semantic_cutoff_version,
                sorted(principal.compartments),
                str(tenant_id),
                str(snapshot.scope_id),
                snapshot.access_scope_digest,
                tokens,
            ),
        )
    elif kind == HandleKind.OBJECT:
        cursor.execute(
            f"""
            SELECT object_id AS canonical_id
            FROM objects.objects
            WHERE tenant_id = %s
              {"AND object_id = ANY(%s::text[])" if point_ids else ""}
              AND created_registry_version <= %s
              AND ('h_' || substr(encode(sha256(convert_to(
                  %s || ':' || %s || ':' || %s || ':object:' || object_id,
                  'UTF8'
              )), 'hex'), 1, 24)) = ANY(%s::text[])
            """,
            (
                str(tenant_id),
                *((list(point_ids),) if point_ids else ()),
                snapshot.object_cutoff_version,
                str(tenant_id),
                str(snapshot.scope_id),
                snapshot.access_scope_digest,
                tokens,
            ),
        )
    else:
        raise ValueError("unsupported context handle kind")
    canonical_ids = tuple(sorted(str(row["canonical_id"]) for row in cursor.fetchall()))
    if len(canonical_ids) != len(set(handles)):
        raise RetrievalHandleError("context contains an unresolvable issued handle")
    return canonical_ids


def _load_source_authors(
    cursor: Any,
    tenant_id: TenantId,
    snapshot: RetrievalSnapshot,
    evidence_rows: list[dict[str, Any]],
) -> dict[EvidenceId, ObjectId]:
    """Resolve only registered native author references for already visible Evidence."""
    if not evidence_rows:
        return {}
    cursor.execute(
        """SELECT item.evidence_id, ref.object_id
        FROM evidence.items item JOIN objects.object_source_refs ref
          ON ref.tenant_id=item.tenant_id AND ref.source_instance_id=item.source_instance_id
         AND ref.reference_namespace='author' AND ref.reference_value=item.author_locator
        WHERE item.tenant_id=%s AND item.evidence_id=ANY(%s::text[])
          AND ref.created_registry_version <= %s""",
        (
            str(tenant_id),
            [str(row["evidence_id"]) for row in evidence_rows],
            snapshot.object_cutoff_version,
        ),
    )
    return {EvidenceId(row["evidence_id"]): ObjectId(row["object_id"]) for row in cursor.fetchall()}


def _identity_support_by_evidence(rows: list[Any]) -> dict[EvidenceId, tuple[EvidenceId, ...]]:
    """Retain the exact proofs of the frozen source bindings actually issued by this read."""
    result: dict[EvidenceId, set[EvidenceId]] = {}
    for row in rows:
        if row["resolution_kind"] not in {"resolved", "attributed"}:
            continue
        result.setdefault(EvidenceId(row["evidence_id"]), set()).update(
            EvidenceId(value) for value in row["identity_support"]
        )
    return {key: tuple(sorted(value, key=str)) for key, value in result.items()}


def _load_candidate_state(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    snapshot: RetrievalSnapshot,
    *,
    proposition_ids: frozenset[PropositionId],
    evidence_ids: frozenset[EvidenceId],
    required_object_ids: frozenset[ObjectId],
    include_historical: bool,
    historical_seed_ids: frozenset[PropositionId] | None = None,
) -> _State:
    compartments = sorted(principal.compartments)
    selected_propositions = set(proposition_ids)
    history_seeds = (
        selected_propositions
        if historical_seed_ids is None
        else selected_propositions & set(historical_seed_ids)
    )
    if include_historical and history_seeds:
        cursor.execute(
            """
            WITH RECURSIVE history(proposition_id) AS (
                SELECT unnest(%s::text[])
                UNION
                SELECT CASE
                           WHEN link.predecessor_id = history.proposition_id
                           THEN link.successor_id
                           ELSE link.predecessor_id
                       END
                FROM memory.proposition_links AS link
                JOIN history
                  ON history.proposition_id IN (link.predecessor_id, link.successor_id)
                WHERE link.tenant_id = %s
                  AND link.created_semantic_version <= %s
            )
            SELECT proposition.proposition_id
            FROM history
            JOIN memory.propositions AS proposition
              ON proposition.tenant_id = %s
             AND proposition.proposition_id = history.proposition_id
            WHERE proposition.created_semantic_version <= %s
              AND proposition.access_compartments <@ %s::text[]
            """,
            (
                [str(item) for item in history_seeds],
                str(tenant_id),
                snapshot.semantic_cutoff_version,
                str(tenant_id),
                snapshot.semantic_cutoff_version,
                compartments,
            ),
        )
        selected_propositions.update(
            PropositionId(row["proposition_id"]) for row in cursor.fetchall()
        )

    proposition_object_ids: set[ObjectId] = set()
    dependency_evidence_ids: set[EvidenceId] = set(evidence_ids)
    if selected_propositions:
        raw_proposition_ids = [str(item) for item in selected_propositions]
        cursor.execute(
            """
            SELECT object_id
            FROM memory.proposition_objects
            WHERE tenant_id = %s AND proposition_id = ANY(%s::text[])
            """,
            (str(tenant_id), raw_proposition_ids),
        )
        proposition_object_ids.update(ObjectId(row["object_id"]) for row in cursor.fetchall())
        cursor.execute(
            """
            SELECT evidence_id
            FROM memory.proposition_evidence
            WHERE tenant_id = %s
              AND proposition_id = ANY(%s::text[])
              AND linked_semantic_version <= %s
            UNION
            SELECT retirement_evidence.evidence_id
            FROM memory.proposition_retirement_evidence AS retirement_evidence
            JOIN memory.proposition_retirements AS retirement
              ON retirement.tenant_id = retirement_evidence.tenant_id
             AND retirement.proposition_id = retirement_evidence.proposition_id
            WHERE retirement.tenant_id = %s
              AND retirement.proposition_id = ANY(%s::text[])
              AND retirement.retired_semantic_version <= %s
            """,
            (
                str(tenant_id),
                raw_proposition_ids,
                snapshot.semantic_cutoff_version,
                str(tenant_id),
                raw_proposition_ids,
                snapshot.semantic_cutoff_version,
            ),
        )
        dependency_evidence_ids.update(EvidenceId(row["evidence_id"]) for row in cursor.fetchall())

    raw_evidence_ids = [str(item) for item in dependency_evidence_ids]
    if raw_evidence_ids:
        cursor.execute(
            f"""
            SELECT {_EVIDENCE_RECORD_COLUMNS} FROM evidence.items AS item
            WHERE item.tenant_id = %s
              AND item.evidence_id = ANY(%s::text[])
              AND item.evidence_sequence <= %s
              AND item.access_compartments <@ %s::text[]
              AND (
                  NOT EXISTS (
                      SELECT 1 FROM evidence.document_revision_sections AS section
                      WHERE section.tenant_id=item.tenant_id
                        AND section.evidence_id=item.evidence_id
                  )
                  OR evidence.document_evidence_visible_at(
                      item.tenant_id, item.evidence_id, %s, %s::text[], %s, %s
                  )
              )
            ORDER BY item.evidence_sequence, item.evidence_id
            """,
            (
                str(tenant_id),
                raw_evidence_ids,
                snapshot.evidence_cutoff_sequence,
                compartments,
                str(principal.principal_id),
                compartments,
                snapshot.document_catalog_version,
                snapshot.document_entitlement_version,
            ),
        )
        evidence_rows = cursor.fetchall()
    else:
        evidence_rows = []
    document_metadata = _load_document_metadata(
        cursor,
        tenant_id,
        snapshot,
        (EvidenceId(row["evidence_id"]) for row in evidence_rows),
    )
    authors = _load_source_authors(cursor, tenant_id, snapshot, evidence_rows)
    visible_evidence_ids = [str(row["evidence_id"]) for row in evidence_rows]
    reference_rows = []
    bound_raw: dict[EvidenceId, set[ObjectId]] = {}
    binding_ids: dict[EvidenceId, set[str]] = {}
    if visible_evidence_ids:
        cursor.execute(
            """
            WITH ranked AS (
                SELECT decision.*,
                       row_number() OVER (
                           PARTITION BY decision.evidence_id,
                                        decision.decision_key,
                                        decision.mention_start,
                                        decision.mention_end
                           ORDER BY decision.binding_sequence DESC, decision.binding_id
                       ) AS rank
                FROM objects.evidence_binding_decisions AS decision
                WHERE decision.tenant_id = %s
                  AND decision.evidence_id = ANY(%s::text[])
                  AND decision.binding_sequence <= %s
            )
            SELECT ranked.evidence_id, ranked.binding_id, ranked.resolution_kind,
                   COALESCE(ranked.subject, ranked.mention_text) AS mention_text,
                   ranked.mention_start, ranked.mention_end, ranked.decision_key,
                   binding.object_id, COALESCE(proof.evidence_ids, '{}') AS identity_support
            FROM ranked
            LEFT JOIN objects.evidence_binding_objects AS binding
              ON binding.tenant_id = ranked.tenant_id
             AND binding.binding_id = ranked.binding_id
            LEFT JOIN objects.contextual_binding_support proof
              ON proof.tenant_id=ranked.tenant_id AND proof.binding_id=ranked.binding_id
            WHERE ranked.rank = 1
              AND NOT EXISTS (
                  SELECT 1 FROM objects.contextual_binding_support support
                  WHERE support.tenant_id=ranked.tenant_id AND support.binding_id=ranked.binding_id
                    AND NOT objects.identity_support_visible(
                        support.tenant_id, support.evidence_ids, %s, %s::text[])
              )
              AND NOT EXISTS (
                  SELECT 1 FROM unnest(proof.evidence_ids) sid
                  LEFT JOIN evidence.items e ON e.tenant_id=ranked.tenant_id AND e.evidence_id=sid
                  WHERE e.evidence_id IS NULL OR e.evidence_sequence>%s
                    OR (EXISTS (SELECT 1 FROM evidence.document_revision_sections section
                         WHERE section.tenant_id=e.tenant_id AND section.evidence_id=e.evidence_id)
                        AND NOT evidence.document_evidence_visible_at(
                            e.tenant_id,e.evidence_id,%s,%s::text[],%s,%s))
              )
            ORDER BY ranked.evidence_id, ranked.mention_start, binding.ordinal
            """,
            (
                str(tenant_id),
                visible_evidence_ids,
                snapshot.binding_cutoff_sequence,
                str(principal.principal_id),
                sorted(principal.compartments),
                snapshot.evidence_cutoff_sequence,
                str(principal.principal_id),
                sorted(principal.compartments),
                snapshot.document_catalog_version,
                snapshot.document_entitlement_version,
            ),
        )
        reference_rows = cursor.fetchall()
        for row in reference_rows:
            evidence_id = EvidenceId(row["evidence_id"])
            binding_ids.setdefault(evidence_id, set()).add(row["binding_id"])
            if row["resolution_kind"] == "resolved" and row["object_id"] is not None:
                bound_raw.setdefault(evidence_id, set()).add(ObjectId(row["object_id"]))

    raw_object_ids = {
        *required_object_ids,
        *(ObjectId(r["object_id"]) for r in reference_rows if r["object_id"] is not None),
        *proposition_object_ids,
        *authors.values(),
        *(item for values in bound_raw.values() for item in values),
    }
    merge_targets = _load_merge_lineage(
        cursor,
        tenant_id,
        snapshot.object_cutoff_version,
        raw_object_ids,
        principal=principal,
        evidence_cutoff_sequence=snapshot.evidence_cutoff_sequence,
    )
    object_ids = {
        *raw_object_ids,
        *(_representative_object_id(item, merge_targets) for item in raw_object_ids),
    }
    if object_ids:
        cursor.execute(
            """
            SELECT object.*,
                   COALESCE(array_agg(alias.alias ORDER BY alias.normalized_alias)
                            FILTER (WHERE alias.alias_id IS NOT NULL), '{}') AS aliases
            FROM objects.objects AS object
            LEFT JOIN objects.object_aliases AS alias
              ON alias.tenant_id = object.tenant_id
             AND alias.object_id = object.object_id
             AND alias.created_registry_version <= %s
            WHERE object.tenant_id = %s
              AND object.object_id = ANY(%s::text[])
              AND object.created_registry_version <= %s
            GROUP BY object.tenant_id, object.object_id
            ORDER BY object.object_id
            """,
            (
                snapshot.object_cutoff_version,
                str(tenant_id),
                [str(item) for item in object_ids],
                snapshot.object_cutoff_version,
            ),
        )
        objects = {
            ObjectId(row["object_id"]): _ObjectRecord(
                object_id=ObjectId(row["object_id"]),
                kind=row["object_kind"],
                canonical_name=row["canonical_name"],
                aliases=tuple(row["aliases"]),
            )
            for row in _identity_visible_rows(
                cursor,
                cursor.fetchall(),
                tenant_id,
                principal,
                snapshot.evidence_cutoff_sequence,
                object_cutoff_version=snapshot.object_cutoff_version,
            )
        }
    else:
        objects = {}

    references = _reference_records(reference_rows, objects, merge_targets)
    identity_support = _identity_support_by_evidence(reference_rows)
    evidence = {
        evidence_id: _EvidenceRecord(
            evidence_id=evidence_id,
            sequence=int(row["evidence_sequence"]),
            content=row["content"],
            source_id=SourceInstanceId(row["source_instance_id"]),
            descriptor_version=int(row["source_descriptor_version"]),
            source_locator=row["source_locator"],
            recorded_at=row["recorded_at"],
            source_created_at=row["source_created_at"],
            source_updated_at=row["source_updated_at"],
            author_locator=row["author_locator"],
            source_item_key=row["source_item_key"],
            revision_key=row["revision_key"],
            predecessor_revision_key=row["predecessor_revision_key"],
            revision_order=(None if row["revision_order"] is None else int(row["revision_order"])),
            attributes=tuple((str(item[0]), str(item[1])) for item in row["attributes"]),
            object_ids=frozenset(
                _representative_object_id(item, merge_targets)
                for item in bound_raw.get(evidence_id, set())
                if _representative_object_id(item, merge_targets) in objects
            ),
            binding_ids=frozenset(binding_ids.get(evidence_id, set())),
            author_object_id=(
                _representative_object_id(authors[evidence_id], merge_targets)
                if evidence_id in authors
                and _representative_object_id(authors[evidence_id], merge_targets) in objects
                else None
            ),
            references=references.get(evidence_id, ()),
            identity_support_evidence_ids=identity_support.get(evidence_id, ()),
            **document_metadata.get(evidence_id, {}),
        )
        for row in evidence_rows
        for evidence_id in (EvidenceId(row["evidence_id"]),)
    }
    sources = _load_sources(cursor, tenant_id, evidence)
    propositions = _load_propositions(
        cursor,
        tenant_id,
        compartments,
        snapshot.semantic_cutoff_version,
        evidence,
        objects,
        proposition_ids=frozenset(selected_propositions),
        merge_targets=merge_targets,
    )
    return _State(
        evidence=evidence,
        objects=objects,
        sources=sources,
        propositions=propositions,
    )


def _load_merge_lineage(
    cursor: Any,
    tenant_id: TenantId,
    object_cutoff: int,
    seeds: set[ObjectId],
    *,
    principal: PrincipalContext,
    evidence_cutoff_sequence: int,
) -> dict[ObjectId, ObjectId]:
    return {
        source: target
        for source, target in visible_identity_representatives(
            cursor,
            tenant_id,
            principal,
            tuple(sorted(seeds, key=str)),
            object_cutoff,
            evidence_cutoff_sequence,
        ).items()
        if source != target
    }


def _load_state(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    snapshot: RetrievalSnapshot,
) -> _State:
    compartments = sorted(principal.compartments)
    cursor.execute(
        f"""
        SELECT {_EVIDENCE_RECORD_COLUMNS} FROM evidence.items AS item
        WHERE item.tenant_id = %s
          AND item.evidence_sequence <= %s
          AND item.access_compartments <@ %s::text[]
          AND evidence.document_evidence_visible_at(
              item.tenant_id, item.evidence_id, %s, %s::text[], %s, %s
          )
        ORDER BY item.evidence_sequence, item.evidence_id
        """,
        (
            str(tenant_id),
            snapshot.evidence_cutoff_sequence,
            compartments,
            str(principal.principal_id),
            compartments,
            snapshot.document_catalog_version,
            snapshot.document_entitlement_version,
        ),
    )
    evidence_rows = cursor.fetchall()
    document_metadata = _load_document_metadata(
        cursor,
        tenant_id,
        snapshot,
        (EvidenceId(row["evidence_id"]) for row in evidence_rows),
    )
    authors = _load_source_authors(cursor, tenant_id, snapshot, evidence_rows)

    cursor.execute(
        """
        SELECT object.*,
               COALESCE(array_agg(alias.alias ORDER BY alias.normalized_alias)
                        FILTER (WHERE alias.alias_id IS NOT NULL), '{}') AS aliases
        FROM objects.objects AS object
        LEFT JOIN objects.object_aliases AS alias
          ON alias.tenant_id = object.tenant_id
         AND alias.object_id = object.object_id
         AND alias.created_registry_version <= %s
        WHERE object.tenant_id = %s
          AND object.created_registry_version <= %s
        GROUP BY object.tenant_id, object.object_id
        ORDER BY object.object_id
        """,
        (
            snapshot.object_cutoff_version,
            str(tenant_id),
            snapshot.object_cutoff_version,
        ),
    )
    objects = {
        ObjectId(row["object_id"]): _ObjectRecord(
            object_id=ObjectId(row["object_id"]),
            kind=row["object_kind"],
            canonical_name=row["canonical_name"],
            aliases=tuple(row["aliases"]),
        )
        for row in _identity_visible_rows(
            cursor,
            cursor.fetchall(),
            tenant_id,
            principal,
            snapshot.evidence_cutoff_sequence,
            object_cutoff_version=snapshot.object_cutoff_version,
        )
    }
    merge_targets = _load_merge_lineage(
        cursor,
        tenant_id,
        snapshot.object_cutoff_version,
        set(objects),
        principal=principal,
        evidence_cutoff_sequence=snapshot.evidence_cutoff_sequence,
    )

    cursor.execute(
        """
        WITH ranked AS (
            SELECT decision.*,
                   row_number() OVER (
                       PARTITION BY decision.evidence_id,
                                    decision.decision_key,
                                    decision.mention_start,
                                    decision.mention_end
                       ORDER BY decision.binding_sequence DESC, decision.binding_id
                   ) AS rank
            FROM objects.evidence_binding_decisions AS decision
            WHERE decision.tenant_id = %s
              AND decision.binding_sequence <= %s
        )
        SELECT ranked.evidence_id, ranked.binding_id, ranked.resolution_kind,
                   COALESCE(ranked.subject, ranked.mention_text) AS mention_text,
                   ranked.mention_start, ranked.mention_end, ranked.decision_key, binding.object_id,
                   COALESCE(proof.evidence_ids, '{}') AS identity_support
        FROM ranked
        LEFT JOIN objects.evidence_binding_objects AS binding
          ON binding.tenant_id = ranked.tenant_id
         AND binding.binding_id = ranked.binding_id
        LEFT JOIN objects.contextual_binding_support proof
          ON proof.tenant_id=ranked.tenant_id AND proof.binding_id=ranked.binding_id
        WHERE ranked.rank = 1
              AND NOT EXISTS (
                  SELECT 1 FROM objects.contextual_binding_support support
                  WHERE support.tenant_id=ranked.tenant_id AND support.binding_id=ranked.binding_id
                    AND NOT objects.identity_support_visible(
                        support.tenant_id, support.evidence_ids, %s, %s::text[])
              )
              AND NOT EXISTS (
                  SELECT 1 FROM unnest(proof.evidence_ids) sid
                  LEFT JOIN evidence.items e ON e.tenant_id=ranked.tenant_id AND e.evidence_id=sid
                  WHERE e.evidence_id IS NULL OR e.evidence_sequence>%s
                    OR (EXISTS (SELECT 1 FROM evidence.document_revision_sections section
                         WHERE section.tenant_id=e.tenant_id AND section.evidence_id=e.evidence_id)
                        AND NOT evidence.document_evidence_visible_at(
                            e.tenant_id,e.evidence_id,%s,%s::text[],%s,%s))
              )
        ORDER BY ranked.evidence_id, ranked.mention_start, binding.ordinal
        """,
        (
            str(tenant_id),
            snapshot.binding_cutoff_sequence,
            str(principal.principal_id),
            sorted(principal.compartments),
            snapshot.evidence_cutoff_sequence,
            str(principal.principal_id),
            sorted(principal.compartments),
            snapshot.document_catalog_version,
            snapshot.document_entitlement_version,
        ),
    )
    bound_objects: dict[EvidenceId, set[ObjectId]] = {}
    binding_ids: dict[EvidenceId, set[str]] = {}
    reference_rows = cursor.fetchall()
    for row in reference_rows:
        evidence_id = EvidenceId(row["evidence_id"])
        binding_ids.setdefault(evidence_id, set()).add(row["binding_id"])
        if row["resolution_kind"] != "resolved" or row["object_id"] is None:
            continue
        object_id = _representative_object_id(ObjectId(row["object_id"]), merge_targets)
        if object_id in objects:
            bound_objects.setdefault(evidence_id, set()).add(object_id)

    references = _reference_records(reference_rows, objects, merge_targets)
    identity_support = _identity_support_by_evidence(reference_rows)
    evidence = {
        evidence_id: _EvidenceRecord(
            evidence_id=evidence_id,
            sequence=int(row["evidence_sequence"]),
            content=row["content"],
            source_id=SourceInstanceId(row["source_instance_id"]),
            descriptor_version=int(row["source_descriptor_version"]),
            source_locator=row["source_locator"],
            recorded_at=row["recorded_at"],
            source_created_at=row["source_created_at"],
            source_updated_at=row["source_updated_at"],
            author_locator=row["author_locator"],
            source_item_key=row["source_item_key"],
            revision_key=row["revision_key"],
            predecessor_revision_key=row["predecessor_revision_key"],
            revision_order=(None if row["revision_order"] is None else int(row["revision_order"])),
            attributes=tuple((str(item[0]), str(item[1])) for item in row["attributes"]),
            object_ids=frozenset(bound_objects.get(evidence_id, set())),
            binding_ids=frozenset(binding_ids.get(evidence_id, set())),
            author_object_id=(
                _representative_object_id(authors[evidence_id], merge_targets)
                if evidence_id in authors
                and _representative_object_id(authors[evidence_id], merge_targets) in objects
                else None
            ),
            references=references.get(evidence_id, ()),
            identity_support_evidence_ids=identity_support.get(evidence_id, ()),
            **document_metadata.get(evidence_id, {}),
        )
        for row in evidence_rows
        for evidence_id in (EvidenceId(row["evidence_id"]),)
    }
    sources = _load_sources(cursor, tenant_id, evidence)
    propositions = _load_propositions(
        cursor,
        tenant_id,
        compartments,
        snapshot.semantic_cutoff_version,
        evidence,
        objects,
        merge_targets=merge_targets,
    )
    return _State(
        evidence=evidence,
        objects=objects,
        sources=sources,
        propositions=propositions,
    )


def _representative_object_id(
    object_id: ObjectId,
    merge_targets: dict[ObjectId, ObjectId],
) -> ObjectId:
    current = object_id
    visited: set[ObjectId] = set()
    while current in merge_targets:
        if current in visited:
            raise RuntimeError("Object merge lineage contains a cycle")
        visited.add(current)
        current = merge_targets[current]
    return current


def _load_thread_context(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    snapshot: RetrievalSnapshot,
    seed_ids: tuple[EvidenceId, ...],
) -> tuple[tuple[EvidenceId, ...], bool]:
    """Root plus eight preceding Slack messages; no recursive or future expansion.

    Membership comes from native source/channel/thread identity, never lexical similarity.
    Results are round-robin across triggers before the ordinary context budget is applied.
    """
    if not seed_ids:
        return (), False
    cursor.execute(
        "SELECT evidence_id,source_instance_id,source_locator,attributes FROM evidence.items "
        "WHERE tenant_id=%s AND evidence_id=ANY(%s)",
        (str(tenant_id), list(seed_ids)),
    )
    seeds = []
    for row in cursor.fetchall():
        locator = row["source_locator"]
        thread = dict(row["attributes"]).get("slack_thread_timestamp")
        if not locator.startswith("slack://") or not thread:
            continue
        prefix, _, timestamp = locator.rpartition("/")
        if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", timestamp):
            continue
        if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", thread):
            continue
        seeds.append(
            {
                "seed": str(row["evidence_id"]),
                "source": row["source_instance_id"],
                "prefix": prefix + "/",
                "root": prefix + "/" + thread,
                "thread": thread,
                "timestamp": timestamp,
            }
        )
    if not seeds:
        return (), False
    cursor.execute(
        """
        SELECT seed.seed,seed.root,context.evidence_id,context.source_locator
        FROM jsonb_to_recordset(%s::jsonb) AS seed(
            seed text,source text,prefix text,root text,thread text,timestamp text
        )
        CROSS JOIN LATERAL (
            SELECT recent.* FROM (
                SELECT DISTINCT ON (item.source_locator)
                    item.evidence_id,item.source_locator,
                    substring(item.source_locator FROM '[^/]+$')::numeric AS message_time
                FROM evidence.items AS item
                WHERE item.tenant_id=%s AND item.source_instance_id=seed.source
                  AND item.evidence_sequence<=%s
                  AND left(item.source_locator,length(seed.prefix))=seed.prefix
                  AND substring(item.source_locator FROM '[^/]+$') ~ '^[0-9]+([.][0-9]+)?$'
                  AND CASE
                      WHEN substring(item.source_locator FROM '[^/]+$') ~ '^[0-9]+([.][0-9]+)?$'
                      THEN substring(item.source_locator FROM '[^/]+$')::numeric
                  END < seed.timestamp::numeric
                  AND (item.source_locator=seed.root OR item.attributes @>
                       jsonb_build_array(jsonb_build_array('slack_thread_timestamp',seed.thread)))
                  AND item.access_compartments <@ %s::text[]
                  AND evidence.document_evidence_visible_at(
                      item.tenant_id,item.evidence_id,%s,%s::text[],%s,%s
                  )
                ORDER BY item.source_locator,item.evidence_sequence DESC
            ) AS recent
            ORDER BY (recent.source_locator=seed.root) DESC,recent.message_time DESC
            LIMIT %s
        ) AS context
        ORDER BY seed.seed,(context.source_locator=seed.root) DESC,context.message_time DESC
        """,
        (
            json.dumps(seeds),
            str(tenant_id),
            snapshot.evidence_cutoff_sequence,
            sorted(principal.compartments),
            str(principal.principal_id),
            sorted(principal.compartments),
            snapshot.document_catalog_version,
            snapshot.document_entitlement_version,
            MAX_THREAD_CONTEXT_REPLIES + 2,
        ),
    )
    groups: dict[str, list[EvidenceId]] = {}
    truncated = False
    rows_by_seed: dict[str, list[Any]] = {}
    for row in cursor.fetchall():
        rows_by_seed.setdefault(row["seed"], []).append(row)
    for seed, rows in rows_by_seed.items():
        root = [row for row in rows if row["source_locator"] == row["root"]]
        replies = [row for row in rows if row["source_locator"] != row["root"]]
        truncated |= len(replies) > MAX_THREAD_CONTEXT_REPLIES
        # The immediate antecedent gets first chance when only one result fits.
        selected = [*replies[:1], *root, *replies[1:MAX_THREAD_CONTEXT_REPLIES]]
        groups[seed] = [EvidenceId(row["evidence_id"]) for row in selected]
    ordered = []
    for position in range(MAX_THREAD_CONTEXT_REPLIES + 1):
        for seed in sorted(groups):
            group = groups[seed]
            if position < len(group) and group[position] not in ordered:
                ordered.append(group[position])
    return tuple(ordered), truncated


def _load_source_parents(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    snapshot: RetrievalSnapshot,
    seed_ids: tuple[EvidenceId, ...],
) -> dict[EvidenceId, EvidenceId]:
    """Load one authorized Slack thread root per candidate, without recursive expansion."""
    if not seed_ids:
        return {}
    cursor.execute(
        "SELECT evidence_id,source_instance_id,source_locator,attributes FROM evidence.items "
        "WHERE tenant_id=%s AND evidence_id=ANY(%s)",
        (str(tenant_id), list(seed_ids)),
    )
    requested: dict[EvidenceId, tuple[str, str]] = {}
    for row in cursor.fetchall():
        timestamp = dict(row["attributes"]).get("slack_thread_timestamp")
        locator = row["source_locator"]
        if timestamp and locator.startswith("slack://"):
            parent = locator.rsplit("/", 1)[0] + "/" + timestamp
            if parent != locator:
                requested[EvidenceId(row["evidence_id"])] = (row["source_instance_id"], parent)
    if not requested:
        return {}
    cursor.execute(
        """
        SELECT item.evidence_id,item.source_instance_id,item.source_locator
        FROM evidence.items AS item
        WHERE item.tenant_id=%s AND item.evidence_sequence<=%s
          AND item.source_locator=ANY(%s)
          AND item.access_compartments <@ %s::text[]
          AND evidence.document_evidence_visible_at(
              item.tenant_id,item.evidence_id,%s,%s::text[],%s,%s
          )
        ORDER BY item.evidence_sequence DESC
        """,
        (
            str(tenant_id),
            snapshot.evidence_cutoff_sequence,
            [locator for _, locator in requested.values()],
            sorted(principal.compartments),
            str(principal.principal_id),
            sorted(principal.compartments),
            snapshot.document_catalog_version,
            snapshot.document_entitlement_version,
        ),
    )
    parents: dict[tuple[str, str], EvidenceId] = {}
    for row in cursor.fetchall():
        parents.setdefault(
            (row["source_instance_id"], row["source_locator"]), EvidenceId(row["evidence_id"])
        )
    return {child: parents[key] for child, key in requested.items() if key in parents}


def _load_document_neighbors(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    snapshot: RetrievalSnapshot,
    seed_evidence_ids: Iterable[EvidenceId],
) -> dict[EvidenceId, tuple[EvidenceId, ...]]:
    """Load previous/next sections from each seed's frozen active revision.

    The normalizer does not currently persist parent-section links, so heading paths are not
    guessed into a parent relationship here.
    """

    raw_ids = [str(item) for item in seed_evidence_ids]
    if not raw_ids or snapshot.document_catalog_version == 0:
        return {}
    compartments = sorted(principal.compartments)
    cursor.execute(
        """
        WITH seeds AS (
            SELECT section.tenant_id, section.source_instance_id, section.document_key,
                   section.revision_key, section.evidence_id, section.ordinal
            FROM evidence.document_head_transitions AS head
            JOIN evidence.document_revision_sections AS section
              ON section.tenant_id = head.tenant_id
             AND section.source_instance_id = head.source_instance_id
             AND section.document_key = head.document_key
             AND section.revision_key = head.revision_key
            WHERE head.tenant_id = %s
              AND section.evidence_id = ANY(%s::text[])
              AND head.is_active
              AND head.catalog_version = (
                  SELECT max(candidate.catalog_version)
                  FROM evidence.document_head_transitions AS candidate
                  WHERE candidate.tenant_id = head.tenant_id
                    AND candidate.source_instance_id = head.source_instance_id
                    AND candidate.document_key = head.document_key
                    AND candidate.catalog_version <= %s
              )
        )
        SELECT seed.evidence_id AS seed_evidence_id,
               neighbor.evidence_id AS neighbor_evidence_id
        FROM seeds AS seed
        JOIN evidence.document_revision_sections AS neighbor
          ON neighbor.tenant_id = seed.tenant_id
         AND neighbor.source_instance_id = seed.source_instance_id
         AND neighbor.document_key = seed.document_key
         AND neighbor.revision_key = seed.revision_key
         AND neighbor.ordinal IN (seed.ordinal - 1, seed.ordinal + 1)
        JOIN evidence.items AS item
          ON item.tenant_id = neighbor.tenant_id
         AND item.evidence_id = neighbor.evidence_id
        WHERE item.evidence_sequence <= %s
          AND item.access_compartments <@ %s::text[]
          AND evidence.document_evidence_visible_at(
              item.tenant_id, item.evidence_id, %s, %s::text[], %s, %s
          )
        ORDER BY seed.evidence_id,
                 CASE WHEN neighbor.ordinal < seed.ordinal THEN 1 ELSE 2 END,
                 neighbor.evidence_id
        """,
        (
            str(tenant_id),
            raw_ids,
            snapshot.document_catalog_version,
            snapshot.evidence_cutoff_sequence,
            compartments,
            str(principal.principal_id),
            compartments,
            snapshot.document_catalog_version,
            snapshot.document_entitlement_version,
        ),
    )
    neighbors: dict[EvidenceId, list[EvidenceId]] = {}
    for row in cursor.fetchall():
        neighbors.setdefault(EvidenceId(row["seed_evidence_id"]), []).append(
            EvidenceId(row["neighbor_evidence_id"])
        )
    return {seed: tuple(items) for seed, items in neighbors.items()}


def _load_document_metadata(
    cursor: Any,
    tenant_id: TenantId,
    snapshot: RetrievalSnapshot,
    evidence_ids: Iterable[EvidenceId],
) -> dict[EvidenceId, dict[str, Any]]:
    raw_ids = [str(item) for item in evidence_ids]
    if not raw_ids or snapshot.document_catalog_version == 0:
        return {}
    cursor.execute(
        """
        SELECT section.evidence_id, section.document_key,
               revision.title AS document_title,
               section.revision_key AS document_revision_key,
               section.section_key, section.ordinal AS section_ordinal,
               (SELECT count(*) FROM evidence.document_revision_sections AS sibling
                WHERE sibling.tenant_id=section.tenant_id
                  AND sibling.source_instance_id=section.source_instance_id
                  AND sibling.document_key=section.document_key
                  AND sibling.revision_key=section.revision_key) AS section_count,
               section.section_kind, section.heading_path
        FROM evidence.document_head_transitions AS head
        JOIN evidence.document_revisions AS revision
          ON revision.tenant_id = head.tenant_id
         AND revision.source_instance_id = head.source_instance_id
         AND revision.document_key = head.document_key
         AND revision.revision_key = head.revision_key
        JOIN evidence.document_revision_sections AS section
          ON section.tenant_id = head.tenant_id
         AND section.source_instance_id = head.source_instance_id
         AND section.document_key = head.document_key
         AND section.revision_key = head.revision_key
        WHERE head.tenant_id = %s
          AND section.evidence_id = ANY(%s::text[])
          AND head.is_active
          AND head.catalog_version = (
              SELECT max(candidate.catalog_version)
              FROM evidence.document_head_transitions AS candidate
              WHERE candidate.tenant_id = head.tenant_id
                AND candidate.source_instance_id = head.source_instance_id
                AND candidate.document_key = head.document_key
                AND candidate.catalog_version <= %s
          )
        ORDER BY section.evidence_id
        """,
        (str(tenant_id), raw_ids, snapshot.document_catalog_version),
    )
    return {
        EvidenceId(row["evidence_id"]): {
            "document_key": row["document_key"],
            "document_title": row["document_title"],
            "document_revision_key": row["document_revision_key"],
            "section_key": row["section_key"],
            "section_ordinal": int(row["section_ordinal"]),
            "section_count": int(row["section_count"]),
            "section_kind": row["section_kind"],
            "heading_path": tuple(row["heading_path"]),
        }
        for row in cursor.fetchall()
    }


def _load_sources(
    cursor: Any,
    tenant_id: TenantId,
    evidence: dict[EvidenceId, _EvidenceRecord],
) -> dict[tuple[SourceInstanceId, int], _SourceRecord]:
    keys = sorted(
        {(item.source_id, item.descriptor_version) for item in evidence.values()},
        key=lambda item: (str(item[0]), item[1]),
    )
    if not keys:
        return {}
    cursor.execute(
        """
        SELECT descriptor.*
        FROM unnest(%s::text[], %s::bigint[]) AS requested(source_instance_id, version)
        JOIN evidence.source_descriptors AS descriptor
          ON descriptor.tenant_id = %s
         AND descriptor.source_instance_id = requested.source_instance_id
         AND descriptor.descriptor_version = requested.version
        ORDER BY descriptor.source_instance_id, descriptor.descriptor_version
        """,
        (
            [str(source_id) for source_id, _ in keys],
            [version for _, version in keys],
            str(tenant_id),
        ),
    )
    result = {
        (
            SourceInstanceId(row["source_instance_id"]),
            int(row["descriptor_version"]),
        ): _SourceRecord(
            source_id=SourceInstanceId(row["source_instance_id"]),
            descriptor_version=int(row["descriptor_version"]),
            source_type=row["source_type"],
            semantic_role=row["semantic_role"],
            authority_notes=row["authority_notes"],
            freshness_notes=row["freshness_notes"],
        )
        for row in cursor.fetchall()
    }
    if set(result) != set(keys):
        raise RuntimeError("Evidence references a missing SourceDescriptor")
    return result


def _load_propositions(
    cursor: Any,
    tenant_id: TenantId,
    compartments: list[str],
    semantic_cutoff: int,
    visible_evidence: dict[EvidenceId, _EvidenceRecord],
    visible_objects: dict[ObjectId, _ObjectRecord],
    *,
    proposition_ids: frozenset[PropositionId] | None = None,
    merge_targets: dict[ObjectId, ObjectId] | None = None,
) -> dict[PropositionId, _PropositionRecord]:
    query = """
        SELECT * FROM memory.propositions
        WHERE tenant_id = %s
          AND created_semantic_version <= %s
          AND access_compartments <@ %s::text[]
    """
    parameters: list[object] = [str(tenant_id), semantic_cutoff, compartments]
    if proposition_ids is not None:
        if not proposition_ids:
            return {}
        query += " AND proposition_id = ANY(%s::text[])"
        parameters.append([str(item) for item in proposition_ids])
    query += " ORDER BY proposition_id"
    cursor.execute(query, tuple(parameters))
    rows = cursor.fetchall()
    loaded_proposition_ids = tuple(PropositionId(row["proposition_id"]) for row in rows)
    if not loaded_proposition_ids:
        return {}
    raw_ids = [str(item) for item in loaded_proposition_ids]
    cursor.execute(
        """
        SELECT proposition_id, object_id FROM memory.proposition_objects
        WHERE tenant_id = %s AND proposition_id = ANY(%s)
        ORDER BY proposition_id, object_id
        """,
        (str(tenant_id), raw_ids),
    )
    object_links: dict[PropositionId, set[ObjectId]] = {}
    for row in cursor.fetchall():
        object_id = ObjectId(row["object_id"])
        if merge_targets is not None:
            object_id = _representative_object_id(object_id, merge_targets)
        if object_id in visible_objects:
            object_links.setdefault(PropositionId(row["proposition_id"]), set()).add(object_id)
    cursor.execute(
        """
        SELECT proposition_id, evidence_id, role
        FROM memory.proposition_evidence
        WHERE tenant_id = %s
          AND proposition_id = ANY(%s)
          AND linked_semantic_version <= %s
        ORDER BY proposition_id, evidence_id
        """,
        (str(tenant_id), raw_ids, semantic_cutoff),
    )
    all_basis: dict[PropositionId, set[EvidenceId]] = {}
    basis: dict[PropositionId, set[EvidenceId]] = {}
    corroborating: dict[PropositionId, set[EvidenceId]] = {}
    for row in cursor.fetchall():
        evidence_id = EvidenceId(row["evidence_id"])
        proposition_id = PropositionId(row["proposition_id"])
        if row["role"] == "basis":
            all_basis.setdefault(proposition_id, set()).add(evidence_id)
        if evidence_id not in visible_evidence:
            continue
        target = basis if row["role"] == "basis" else corroborating
        target.setdefault(proposition_id, set()).add(evidence_id)
    cursor.execute(
        """
        SELECT predecessor_id, successor_id
        FROM memory.proposition_links
        WHERE tenant_id = %s
          AND predecessor_id = ANY(%s)
          AND created_semantic_version <= %s
        """,
        (str(tenant_id), raw_ids, semantic_cutoff),
    )
    successors = {
        PropositionId(row["predecessor_id"]): PropositionId(row["successor_id"])
        for row in cursor.fetchall()
    }
    cursor.execute(
        """
        SELECT proposition_id, reason
        FROM memory.proposition_retirements
        WHERE tenant_id = %s
          AND proposition_id = ANY(%s)
          AND retired_semantic_version <= %s
        """,
        (str(tenant_id), raw_ids, semantic_cutoff),
    )
    retirement_reasons = {
        PropositionId(row["proposition_id"]): row["reason"] for row in cursor.fetchall()
    }
    cursor.execute(
        """
        SELECT retirement.proposition_id, retirement_evidence.evidence_id
        FROM memory.proposition_retirements AS retirement
        JOIN memory.proposition_retirement_evidence AS retirement_evidence
          ON retirement_evidence.tenant_id = retirement.tenant_id
         AND retirement_evidence.proposition_id = retirement.proposition_id
        WHERE retirement.tenant_id = %s
          AND retirement.proposition_id = ANY(%s)
          AND retirement.retired_semantic_version <= %s
        ORDER BY retirement.proposition_id, retirement_evidence.evidence_id
        """,
        (str(tenant_id), raw_ids, semantic_cutoff),
    )
    retirement_all: dict[PropositionId, set[EvidenceId]] = {}
    for row in cursor.fetchall():
        retirement_all.setdefault(PropositionId(row["proposition_id"]), set()).add(
            EvidenceId(row["evidence_id"])
        )
    cursor.execute(
        """
        SELECT action.target_proposition_id, count(*) AS mutations
        FROM memory.memory_commit_actions AS action
        JOIN memory.memory_commits AS commit
          ON commit.tenant_id = action.tenant_id
         AND commit.commit_id = action.commit_id
        WHERE action.tenant_id = %s
          AND action.target_proposition_id = ANY(%s)
          AND commit.semantic_version <= %s
        GROUP BY action.target_proposition_id
        """,
        (str(tenant_id), raw_ids, semantic_cutoff),
    )
    mutations = {
        PropositionId(row["target_proposition_id"]): int(row["mutations"])
        for row in cursor.fetchall()
    }
    result: dict[PropositionId, _PropositionRecord] = {}
    for row in rows:
        proposition_id = PropositionId(row["proposition_id"])
        basis_ids = frozenset(basis.get(proposition_id, set()))
        if not basis_ids or basis_ids != frozenset(all_basis.get(proposition_id, set())):
            continue
        all_retirement_ids = frozenset(retirement_all.get(proposition_id, set()))
        visible_retirement_ids = all_retirement_ids & set(visible_evidence)
        retirement_visible = all_retirement_ids == visible_retirement_ids
        result[proposition_id] = _PropositionRecord(
            proposition_id=proposition_id,
            meaning=row["meaning"],
            object_ids=frozenset(object_links.get(proposition_id, set())),
            basis_evidence_ids=basis_ids,
            corroborating_evidence_ids=frozenset(corroborating.get(proposition_id, set())),
            proposition_version=1 + mutations.get(proposition_id, 0),
            successor_id=successors.get(proposition_id),
            retired=proposition_id in retirement_reasons,
            retirement_reason=(
                retirement_reasons.get(proposition_id) if retirement_visible else None
            ),
            retirement_evidence_ids=(visible_retirement_ids if retirement_visible else frozenset()),
        )
    return result


def _bootstrap_query(request: BootstrapRequest, state: _State) -> str:
    if request.question is not None:
        return request.question
    parts = [request.reconciliation_instruction or ""]
    parts.extend(
        state.evidence[evidence_id].content
        for evidence_id in (*request.all_trigger_evidence_ids, request.previous_evidence_id)
        if evidence_id is not None
    )
    return " ".join(part for part in parts if part)


def _bootstrap_lexical_text(query: str) -> str:
    """Keep an automatic batch query bounded without favoring only its first source."""
    terms = [term.strip('"') for term in _lexical_websearch_query(query).split(" OR ")]
    limit = 24
    if len(terms) <= limit:
        return query
    issued = set(terms)
    original_case: dict[str, str] = {}
    for match in _LEXICAL_TOKEN.finditer(query):
        token = match.group().casefold()
        if token in issued:
            original_case.setdefault(token, match.group())
    names = [
        index
        for index, term in enumerate(terms)
        if len(term) >= 4 and original_case[term][0].isupper()
    ]
    name_count = min(8, len(names))
    selected = {
        names[(2 * index + 1) * len(names) // (2 * name_count)] for index in range(name_count)
    }
    remaining = [index for index in range(len(terms)) if index not in selected]
    slots = limit - len(selected)
    for slot in range(slots):
        window = remaining[slot * len(remaining) // slots : (slot + 1) * len(remaining) // slots]
        selected.add(
            max(
                window,
                key=lambda index: (
                    terms[index].isalpha(),
                    len(terms[index]) >= 4,
                    min(len(terms[index]), 12),
                    -index,
                ),
            )
        )
    return " ".join(terms[index] for index in sorted(selected))


def _propositions_linked_to_evidence(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    snapshot: RetrievalSnapshot,
    evidence_id: EvidenceId,
) -> frozenset[PropositionId]:
    cursor.execute(
        """
        SELECT proposition.proposition_id
        FROM memory.proposition_evidence AS link
        JOIN memory.propositions AS proposition
          ON proposition.tenant_id = link.tenant_id
         AND proposition.proposition_id = link.proposition_id
        WHERE link.tenant_id = %s
          AND link.evidence_id = %s
          AND link.linked_semantic_version <= %s
          AND proposition.created_semantic_version <= %s
          AND proposition.access_compartments <@ %s::text[]
        ORDER BY proposition.proposition_id
        """,
        (
            str(tenant_id),
            str(evidence_id),
            snapshot.semantic_cutoff_version,
            snapshot.semantic_cutoff_version,
            sorted(principal.compartments),
        ),
    )
    return frozenset(PropositionId(row["proposition_id"]) for row in cursor.fetchall())


def _bootstrap_programs(
    tenant_id: TenantId,
    snapshot: RetrievalSnapshot,
    query: str,
    seed_state: _State,
    trigger_ids: frozenset[EvidenceId],
    direct_ids: frozenset[PropositionId],
    required_object_ids: frozenset[ObjectId],
    trigger_object_groups: tuple[frozenset[ObjectId], ...],
    *,
    vector_available: bool,
) -> tuple[tuple[RetrievalProgram, ...], dict[RunHandle, str]]:
    visible_direct = tuple(sorted(direct_ids & set(seed_state.propositions), key=str))
    visible_triggers = tuple(sorted(trigger_ids & set(seed_state.evidence), key=str))
    evidence_handles = tuple(
        _handle(tenant_id, snapshot, HandleKind.EVIDENCE, str(item)) for item in visible_triggers
    )
    proposition_handles = tuple(
        _handle(tenant_id, snapshot, HandleKind.PROPOSITION, str(item)) for item in visible_direct
    )
    exact_ids = {
        **dict(zip(evidence_handles, (str(item) for item in visible_triggers), strict=True)),
        **dict(zip(proposition_handles, (str(item) for item in visible_direct), strict=True)),
    }
    programs: list[RetrievalProgram] = []

    def add(
        domain: CandidateDomain,
        pathway: RetrievalPathway,
        *,
        full_text: str | None = None,
        exact_handles: tuple[RunHandle, ...] = (),
        hard_object_ids: tuple[str, ...] = (),
        hard_source_ids: tuple[str, ...] = (),
        hard_actor_locators: tuple[str, ...] = (),
        time_constraints: tuple[TimeConstraint, ...] = (),
        relaxation: RelaxationLevel = RelaxationLevel.STRUCTURAL,
    ) -> None:
        programs.append(
            build_program(
                need_id="need-1",
                candidate_domain=domain,
                pathway=pathway,
                full_text=full_text,
                exact_handles=exact_handles,
                hard_object_ids=hard_object_ids,
                hard_source_ids=hard_source_ids,
                hard_actor_locators=hard_actor_locators,
                time_constraints=time_constraints,
                include_historical=True,
                input_state=ConstraintState.RESOLVED_NONEMPTY,
                relaxation=relaxation,
            )
        )

    if evidence_handles:
        add(CandidateDomain.EVIDENCE, RetrievalPathway.EXACT, exact_handles=evidence_handles)
    if proposition_handles:
        add(
            CandidateDomain.PROPOSITION,
            RetrievalPathway.EXACT,
            exact_handles=proposition_handles,
        )
    object_groups = {
        tuple(sorted(str(item) for item in group))
        for group in (required_object_ids, *trigger_object_groups)
        if group
    }
    for object_ids in sorted(object_groups):
        for domain in (CandidateDomain.EVIDENCE, CandidateDomain.PROPOSITION):
            add(domain, RetrievalPathway.OBJECT, hard_object_ids=object_ids)

    object_ids = tuple(sorted(str(item) for item in required_object_ids))

    seed_evidence = tuple(seed_state.evidence[item] for item in visible_triggers)
    source_ids = tuple(sorted({str(item.source_id) for item in seed_evidence}))
    if source_ids:
        for domain in (CandidateDomain.EVIDENCE, CandidateDomain.PROPOSITION):
            add(domain, RetrievalPathway.SOURCE, hard_source_ids=source_ids)
    actors = tuple(sorted({item.author_locator for item in seed_evidence if item.author_locator}))
    if actors:
        add(CandidateDomain.EVIDENCE, RetrievalPathway.ACTOR, hard_actor_locators=actors)
    if seed_evidence:
        recorded_times = tuple(item.recorded_at for item in seed_evidence)
        for domain in (CandidateDomain.EVIDENCE, CandidateDomain.PROPOSITION):
            add(
                domain,
                RetrievalPathway.TIME,
                time_constraints=(
                    TimeConstraint(
                        role=TimeRole.RECORDED,
                        start=min(recorded_times),
                        end=max(recorded_times),
                    ),
                ),
            )

    for pathway in (
        RetrievalPathway.LEXICAL,
        *((RetrievalPathway.VECTOR,) if vector_available else ()),
    ):
        for domain in (CandidateDomain.EVIDENCE, CandidateDomain.PROPOSITION):
            add(
                domain,
                pathway,
                full_text=_bootstrap_lexical_text(query)
                if pathway == RetrievalPathway.LEXICAL
                else query,
                hard_object_ids=object_ids,
                relaxation=RelaxationLevel.HARD_ONLY,
            )
    if evidence_handles:
        add(
            CandidateDomain.PROPOSITION,
            RetrievalPathway.PROVENANCE,
            exact_handles=evidence_handles,
        )
        add(
            CandidateDomain.EVIDENCE,
            RetrievalPathway.REVISION,
            exact_handles=evidence_handles,
        )
    if proposition_handles:
        add(
            CandidateDomain.EVIDENCE,
            RetrievalPathway.PROVENANCE,
            exact_handles=proposition_handles,
        )
        add(
            CandidateDomain.PROPOSITION,
            RetrievalPathway.LIFECYCLE,
            exact_handles=proposition_handles,
        )
    unique = {item.program_id: item for item in programs}
    max_programs = 24 + (2 * max(0, len(object_groups) - 1))
    if len(unique) > max_programs:
        raise RuntimeError("trusted bootstrap program portfolio exceeds its bounded cap")
    return tuple(unique.values()), exact_ids


def _history_closure(
    propositions: dict[PropositionId, _PropositionRecord],
    seeds: frozenset[PropositionId],
) -> frozenset[PropositionId]:
    predecessors = {
        item.successor_id: item.proposition_id
        for item in propositions.values()
        if item.successor_id is not None
    }
    result = set(seeds)
    frontier = list(seeds)
    while frontier:
        item = frontier.pop()
        neighbors = (propositions[item].successor_id, predecessors.get(item))
        for neighbor in neighbors:
            if neighbor is not None and neighbor in propositions and neighbor not in result:
                result.add(neighbor)
                frontier.append(neighbor)
    return frozenset(result)


def _reconciliation_coverage(
    tenant_id: TenantId,
    mode: BootstrapMode,
    coverage_input: ReconciliationCoverageInput | None,
    snapshot: RetrievalSnapshot,
    state: _State,
    selected_proposition_ids: frozenset[PropositionId],
) -> tuple[ReconciliationCoverage, tuple[str, ...]]:
    if coverage_input is None:
        if mode == BootstrapMode.RECONCILIATION:
            return (
                ReconciliationCoverage(
                    scope_id=None,
                    complete=False,
                    note="No reconciliation scope coverage was supplied.",
                ),
                ("reconciliation scope coverage was not supplied",),
            )
        return (
            ReconciliationCoverage(
                scope_id=None,
                complete=True,
                note="No reconciliation scope applies to this retrieval.",
            ),
            (),
        )
    requested_pending = frozenset(coverage_input.pending_target_ids)
    visible_pending = requested_pending & set(state.propositions)
    returned_pending = visible_pending & selected_proposition_ids
    pending_ids = tuple(sorted(returned_pending, key=str))
    pending_handles = tuple(
        _handle(tenant_id, snapshot, HandleKind.PROPOSITION, str(item)) for item in pending_ids
    )
    missing_count = len(requested_pending - returned_pending)
    complete = coverage_input.complete and not requested_pending
    note = coverage_input.note
    omissions: list[str] = []
    if not complete:
        omissions.append("reconciliation coverage is incomplete")
    if missing_count:
        note = f"{note} {missing_count} pending target(s) were inaccessible or omitted."
        omissions.append("one or more reconciliation targets were inaccessible or omitted")
    return (
        ReconciliationCoverage(
            scope_id=coverage_input.scope_id,
            pending_target_handles=pending_handles,
            complete=complete,
            note=note,
        ),
        tuple(omissions),
    )


def _context_cost(
    state: _State,
    evidence_ids: set[EvidenceId],
    object_ids: set[ObjectId],
    proposition_ids: set[PropositionId],
) -> int:
    evidence_cost = sum(
        len(state.evidence[item].content)
        + len(state.evidence[item].source_locator)
        + sum(len(r.text) + 64 + 40 * len(r.object_ids) for r in state.evidence[item].references)
        for item in evidence_ids
        if item in state.evidence
    )
    object_cost = sum(
        len(state.objects[item].canonical_name)
        + len(state.objects[item].kind)
        + sum(len(alias) for alias in state.objects[item].aliases)
        for item in object_ids
        if item in state.objects
    )
    proposition_cost = sum(
        len(state.propositions[item].meaning)
        + len(state.propositions[item].retirement_reason or "")
        for item in proposition_ids
    )
    source_keys = {
        (state.evidence[item].source_id, state.evidence[item].descriptor_version)
        for item in evidence_ids
        if item in state.evidence
    }
    source_cost = sum(
        len(state.sources[key].source_type)
        + len(state.sources[key].semantic_role)
        + len(state.sources[key].authority_notes)
        + len(state.sources[key].freshness_notes)
        for key in source_keys
    )
    return evidence_cost + object_cost + proposition_cost + source_cost


def _reference_records(
    rows: list[Any], objects: dict[ObjectId, _ObjectRecord], merge_targets: dict[ObjectId, ObjectId]
) -> dict[EvidenceId, tuple[_ReferenceRecord, ...]]:
    grouped: dict[str, list[Any]] = {}
    for row in rows:
        grouped.setdefault(row["binding_id"], []).append(row)
    result: dict[EvidenceId, list[_ReferenceRecord]] = {}
    for members in grouped.values():
        row = members[0]
        ids = tuple(
            dict.fromkeys(
                _representative_object_id(ObjectId(r["object_id"]), merge_targets)
                for r in members
                if r["object_id"] is not None
            )
        )
        if not set(ids) <= set(objects):
            continue  # Never expose partial alternatives or collective membership.
        kind = ResolutionKind(row["resolution_kind"])
        result.setdefault(EvidenceId(row["evidence_id"]), []).append(
            _ReferenceRecord(
                row["mention_text"],
                row["mention_start"],
                row["mention_end"],
                row.get("decision_key"),
                kind,
                ids,
            )
        )
    return {
        key: tuple(
            sorted(
                value,
                key=lambda r: (
                    -1 if r.start is None else r.start,
                    -1 if r.end is None else r.end,
                    r.decision_key or "",
                    r.text,
                ),
            )
        )
        for key, value in result.items()
    }


def _context_evidence(
    tenant_id: TenantId,
    snapshot: RetrievalSnapshot,
    evidence: _EvidenceRecord,
    *,
    visible_object_ids: set[ObjectId] | frozenset[ObjectId],
    source_type: str | None = None,
) -> ContextEvidence:
    attributes = dict(evidence.attributes)
    thread_timestamp = attributes.get("slack_thread_timestamp")
    parent_locator = (
        evidence.source_locator.rsplit("/", 1)[0] + "/" + thread_timestamp
        if thread_timestamp and evidence.source_locator.startswith("slack://")
        else None
    )
    if parent_locator == evidence.source_locator:
        parent_locator = None
    return ContextEvidence(
        parent_source_locator=parent_locator,
        handle=_handle(tenant_id, snapshot, HandleKind.EVIDENCE, str(evidence.evidence_id)),
        content=evidence.content,
        source_handle=_source_handle(tenant_id, snapshot, evidence),
        source_locator=evidence.source_locator,
        signal_type=resolve_native_signal_type(
            evidence.source_id,
            evidence.attributes,
            source_type=source_type,
            document_key=evidence.document_key,
        ),
        surface=dict(evidence.attributes).get("surface"),
        parent_item_id=attributes.get("parent_item_id")
        or (thread_timestamp if parent_locator else None),
        recorded_at=evidence.recorded_at,
        source_created_at=evidence.source_created_at,
        source_updated_at=evidence.source_updated_at,
        author_locator=evidence.author_locator,
        author_object_handle=(
            _handle(tenant_id, snapshot, HandleKind.OBJECT, str(evidence.author_object_id))
            if evidence.author_object_id is not None
            and evidence.author_object_id in visible_object_ids
            else None
        ),
        source_item_key=evidence.source_item_key,
        revision_key=evidence.revision_key,
        predecessor_revision_key=evidence.predecessor_revision_key,
        quality_flags=_quality_flags(evidence.attributes),
        references=tuple(
            ContextReference(
                text=r.text,
                start=r.start,
                end=r.end,
                decision_key=r.decision_key,
                resolution_kind=r.resolution_kind,
                object_handles=tuple(
                    _handle(tenant_id, snapshot, HandleKind.OBJECT, str(o)) for o in r.object_ids
                ),
            )
            for r in sorted(
                evidence.references,
                key=lambda r: (
                    -1 if r.start is None else r.start,
                    -1 if r.end is None else r.end,
                    r.decision_key or "",
                    r.text,
                ),
            )
            if set(r.object_ids) <= visible_object_ids
        ),
        bound_object_handles=tuple(
            _handle(tenant_id, snapshot, HandleKind.OBJECT, str(object_id))
            for object_id in sorted(evidence.object_ids & visible_object_ids, key=str)
        ),
        document_key=evidence.document_key,
        document_title=evidence.document_title,
        document_revision_key=evidence.document_revision_key,
        section_key=evidence.section_key,
        section_ordinal=evidence.section_ordinal,
        section_count=evidence.section_count,
        section_kind=evidence.section_kind,
        heading_path=evidence.heading_path,
    )


def _quality_flags(attributes: tuple[tuple[str, str], ...]) -> tuple[str, ...]:
    return tuple(
        sorted(
            key.removeprefix("quality.")
            for key, value in attributes
            if key.startswith("quality.") and value.casefold() in {"1", "true", "yes"}
        )
    )


def _context_object(
    tenant_id: TenantId,
    snapshot: RetrievalSnapshot,
    item: _ObjectRecord,
) -> ContextObject:
    return ContextObject(
        handle=_handle(tenant_id, snapshot, HandleKind.OBJECT, str(item.object_id)),
        kind=item.kind,
        canonical_name=item.canonical_name,
        aliases=item.aliases,
    )


def _context_source(
    tenant_id: TenantId,
    snapshot: RetrievalSnapshot,
    item: _SourceRecord,
) -> ContextSource:
    return ContextSource(
        handle=_handle(
            tenant_id,
            snapshot,
            HandleKind.SOURCE_INSTANCE,
            f"{item.source_id}:{item.descriptor_version}",
        ),
        source_type=item.source_type,
        semantic_role=item.semantic_role,
        authority_notes=item.authority_notes,
        freshness_notes=item.freshness_notes,
        descriptor_version=item.descriptor_version,
    )


def _context_proposition(
    tenant_id: TenantId,
    snapshot: RetrievalSnapshot,
    item: _PropositionRecord,
    selected_evidence: set[EvidenceId],
    selected_propositions: frozenset[PropositionId],
) -> ContextProposition:
    def evidence_handle(evidence_id: EvidenceId) -> RunHandle:
        return _handle(
            tenant_id,
            snapshot,
            HandleKind.EVIDENCE,
            str(evidence_id),
        )

    return ContextProposition(
        handle=_handle(tenant_id, snapshot, HandleKind.PROPOSITION, str(item.proposition_id)),
        meaning=item.meaning,
        object_handles=tuple(
            _handle(tenant_id, snapshot, HandleKind.OBJECT, str(object_id))
            for object_id in sorted(item.object_ids, key=str)
        ),
        basis_evidence_handles=tuple(
            evidence_handle(evidence_id)
            for evidence_id in sorted(item.basis_evidence_ids & selected_evidence, key=str)
        ),
        visible_corroborating_evidence_handles=tuple(
            evidence_handle(evidence_id)
            for evidence_id in sorted(
                item.corroborating_evidence_ids & selected_evidence,
                key=str,
            )
        ),
        proposition_version=item.proposition_version,
        is_current=item.is_current,
        superseded_by_handle=(
            None
            if item.successor_id is None or item.successor_id not in selected_propositions
            else _handle(
                tenant_id,
                snapshot,
                HandleKind.PROPOSITION,
                str(item.successor_id),
            )
        ),
        retirement_reason=item.retirement_reason,
        retirement_evidence_handles=tuple(
            evidence_handle(evidence_id)
            for evidence_id in sorted(item.retirement_evidence_ids & selected_evidence, key=str)
        ),
    )


def _why_retrieved(
    *,
    tenant_id: TenantId,
    snapshot: RetrievalSnapshot,
    selected_propositions: list[PropositionId],
    selected_evidence_candidates: list[EvidenceId],
    selected_counterevidence: list[EvidenceId],
    trigger_evidence_ids: tuple[EvidenceId, ...],
    previous_evidence_id: EvidenceId | None,
    scored_propositions: dict[PropositionId, _Scored],
    scored_evidence: dict[EvidenceId, _Scored],
) -> tuple[WhyRetrieved, ...]:
    items = []
    for trigger_evidence_id in trigger_evidence_ids:
        items.append(
            WhyRetrieved(
                handle=_handle(
                    tenant_id,
                    snapshot,
                    HandleKind.EVIDENCE,
                    str(trigger_evidence_id),
                ),
                reasons=(RetrievalReason.TRIGGER,),
                score=200,
            )
        )
    if previous_evidence_id is not None:
        items.append(
            WhyRetrieved(
                handle=_handle(
                    tenant_id,
                    snapshot,
                    HandleKind.EVIDENCE,
                    str(previous_evidence_id),
                ),
                reasons=(RetrievalReason.PREVIOUS_REVISION,),
                score=199,
            )
        )
    items.extend(
        WhyRetrieved(
            handle=_handle(
                tenant_id,
                snapshot,
                HandleKind.PROPOSITION,
                str(proposition_id),
            ),
            reasons=scored_propositions[proposition_id].reasons,
            score=scored_propositions[proposition_id].score,
        )
        for proposition_id in selected_propositions
    )
    items.extend(
        WhyRetrieved(
            handle=_handle(tenant_id, snapshot, HandleKind.EVIDENCE, str(evidence_id)),
            reasons=scored_evidence[evidence_id].reasons,
            score=scored_evidence[evidence_id].score,
        )
        for evidence_id in (*selected_evidence_candidates, *selected_counterevidence)
    )
    return tuple(sorted(items, key=lambda item: (-item.score, str(item.handle))))


def _source_handle(
    tenant_id: TenantId,
    snapshot: RetrievalSnapshot,
    evidence: _EvidenceRecord,
) -> RunHandle:
    return _handle(
        tenant_id,
        snapshot,
        HandleKind.SOURCE_INSTANCE,
        f"{evidence.source_id}:{evidence.descriptor_version}",
    )


def _handle(
    tenant_id: TenantId,
    snapshot: RetrievalSnapshot,
    kind: HandleKind,
    canonical_id: str,
) -> RunHandle:
    return make_run_handle(tenant_id, snapshot, kind, canonical_id)


def _tokens(value: str) -> frozenset[str]:
    return frozenset(
        token
        for token in (item.casefold() for item in _WORD.findall(value))
        if len(token) >= 2 and token not in _STOP_WORDS
    )


def _dedupe_reasons(values: list[RetrievalReason]) -> tuple[RetrievalReason, ...]:
    return tuple(dict.fromkeys(values))


def _same_tenant(tenant_id: TenantId, principal: PrincipalContext) -> None:
    if tenant_id != principal.tenant_id:
        raise RetrievalNotFound("canonical retrieval cannot cross tenants")


def _access_scope_digest(principal: PrincipalContext) -> str:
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
