import hashlib
import json
import re
import unicodedata
from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Any, Protocol, cast

from psycopg import Connection
from psycopg.rows import dict_row
from pydantic import Field, model_validator

from fyralis.foundation import (
    Clock,
    Contract,
    EvidenceId,
    ObjectId,
    PrincipalContext,
    PropositionId,
    RunId,
    SystemClock,
    TenantId,
)
from fyralis.objects import (
    visible_identity_family_members,
    visible_identity_representatives,
)
from fyralis.retrieval import RetrievalSnapshot
from fyralis.semantic_loop.inquiry_lookup import (
    InquiryReviewRequired,
    InvestigationLookupItem,
    InvestigationLookupPage,
    rank_open_inquiries,
    review_inquiry_opening,
    validate_inquiry_supersession,
)
from fyralis.semantic_loop.inquiry_view import CurrentInquiry, current_inquiry
from fyralis.semantic_loop.object_states import (
    _current_evidence_visible,
    _evidence_visible_at_snapshot,
    _visible_evidence_ids,
    _visible_evidence_ids_now_and_at,
)
from fyralis.semantic_loop.types import (
    InquiryReadReceipt,
    InvestigationActivationRoute,
    InvestigationDisposition,
    InvestigationDurability,
    InvestigationEffectReceipt,
    InvestigationHandle,
    InvestigationSelection,
    InvestigationSettlementReceipt,
    QuestionUncertainty,
)

ConnectionFactory = Callable[[], Connection[Any]]
NonEmpty = Annotated[str, Field(min_length=1)]
_WORD = re.compile(r"[\w'-]+", re.UNICODE)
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
_GENERIC_RESOLUTION_WORDS = frozenset(
    {
        "block",
        "blocked",
        "blocking",
        "confirm",
        "confirmed",
        "dependency",
        "evidence",
        "owner",
        "project",
        "reject",
        "rejected",
        "report",
        "reported",
        "status",
    }
)
_MAX_STATE_EVIDENCE = 256


class InvestigationStoreError(RuntimeError):
    """Frontier state could not be safely read or changed."""


class InvestigationStoreConflict(InvestigationStoreError):
    """A replay or concurrent effect disagreed with durable frontier state."""


class InvestigationReadDenied(InvestigationStoreConflict):
    """A historical Inquiry's captured inputs are no longer visible to its reader."""


class InvestigationReviewRequired(InvestigationStoreConflict):
    """No opening committed; current candidate review is required before publication."""


class InvestigationInputsChanged(InvestigationStoreConflict):
    """The authorized inquiry state differs from the issued read."""


class InvestigationCapacityExceeded(InvestigationStoreError):
    """The tenant's bounded open-investigation backlog is full."""


class InvestigationActivationRecord(Contract):
    investigation_id: NonEmpty
    handle: InvestigationHandle
    focus_object_ids: Annotated[tuple[ObjectId, ...], Field(min_length=1, max_length=8)]
    question: Annotated[str, Field(min_length=1, max_length=1_000)]
    materiality: Annotated[str, Field(min_length=1)]
    resolution_need: Annotated[str, Field(min_length=1, max_length=2_000)]
    working_state: Annotated[str, Field(min_length=1)] | None = None
    next_needed: Annotated[str, Field(min_length=1, max_length=2_000)] | None = None
    progress_count: Annotated[int, Field(ge=0)] = 0
    no_progress_count: Annotated[int, Field(ge=0)] = 0
    created_at: datetime
    created_evidence_sequence: Annotated[int, Field(ge=1)]
    last_evaluated_evidence_sequence: Annotated[int, Field(ge=1)]
    matching_evidence_sequence: Annotated[int, Field(ge=1)]
    matching_evidence_ids: Annotated[tuple[EvidenceId, ...], Field(min_length=1)]
    activation_routes: Annotated[tuple[InvestigationActivationRoute, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def valid_match(self) -> "InvestigationActivationRecord":
        if len(self.focus_object_ids) != len(set(self.focus_object_ids)):
            raise ValueError("investigation focus Object IDs must be unique")
        if tuple(sorted(self.focus_object_ids, key=str)) != self.focus_object_ids:
            raise ValueError("investigation focus Object IDs must be ordered")
        if len(self.activation_routes) != len(set(self.activation_routes)):
            raise ValueError("investigation activation routes must be unique")
        if len(self.matching_evidence_ids) != len(set(self.matching_evidence_ids)):
            raise ValueError("matching investigation Evidence IDs must be unique")
        return self


class InvestigationActivation(Contract):
    records: tuple[InvestigationActivationRecord, ...] = ()
    question_uncertainties: tuple[QuestionUncertainty, ...] = ()
    question_read_receipts: tuple[InquiryReadReceipt, ...] = ()
    expired_investigation_ids: tuple[NonEmpty, ...] = ()
    open_investigation_backlog: Annotated[int, Field(ge=0)] = 0

    @model_validator(mode="after")
    def unique_records(self) -> "InvestigationActivation":
        identities = [item.investigation_id for item in self.records]
        if len(identities) != len(set(identities)):
            raise ValueError("activated investigations must be unique")
        if len(self.expired_investigation_ids) != len(set(self.expired_investigation_ids)):
            raise ValueError("expired investigations must be unique")
        if set(identities) & set(self.expired_investigation_ids):
            raise ValueError("one investigation cannot be activated and expired")
        return self


class InvestigationOpenEffect(Contract):
    effect_ordinal: Annotated[int, Field(ge=1)]
    question: Annotated[str, Field(min_length=1, max_length=1_000)]
    normalized_question: NonEmpty
    materiality: Annotated[str, Field(min_length=1)]
    resolution_need: Annotated[str, Field(min_length=1, max_length=2_000)]
    focus_object_ids: Annotated[tuple[ObjectId, ...], Field(min_length=1)]
    seed_evidence_ids: Annotated[tuple[EvidenceId, ...], Field(min_length=1, max_length=8)]
    access_compartments: tuple[str, ...] = ()

    # Host-bound authorization provenance, distinct from semantic seed/focus. Omission
    # preserves immutable historical opening digests and normal/Learning producers.
    input_evidence_ids: tuple[EvidenceId, ...] = Field(default=(), exclude_if=lambda v: not v)
    input_object_ids: tuple[ObjectId, ...] = Field(default=(), exclude_if=lambda v: not v)

    # Optional only for immutable pre-lookup receipts. Current candidates are checked at admission.
    reviewed_investigation_ids: tuple[str, ...] = ()
    novelty_reason: Annotated[str, Field(min_length=1, max_length=2_000)] | None = None
    reuse_investigation_id: str | None = None

    @model_validator(mode="after")
    def coherent_opening(self) -> "InvestigationOpenEffect":
        if self.normalized_question != normalize_investigation_question(self.question):
            raise ValueError("normalized investigation question does not match its text")
        if len(self.seed_evidence_ids) != len(set(self.seed_evidence_ids)):
            raise ValueError("investigation seed Evidence IDs must be unique")
        if len(self.focus_object_ids) != len(set(self.focus_object_ids)):
            raise ValueError("investigation focus Object IDs must be unique")
        if tuple(sorted(self.focus_object_ids, key=str)) != self.focus_object_ids:
            raise ValueError("investigation focus Object IDs must be ordered")
        if tuple(sorted(set(self.access_compartments))) != self.access_compartments:
            raise ValueError("investigation access compartments must be sorted and unique")
        for values in (self.input_evidence_ids, self.input_object_ids):
            if tuple(sorted(set(values))) != values:
                raise ValueError("investigation input IDs must be sorted and unique")
        if self.input_evidence_ids and not set(self.seed_evidence_ids) <= set(
            self.input_evidence_ids
        ):
            raise ValueError("investigation input Evidence must include its seeds")
        if self.input_object_ids and not set(self.focus_object_ids) <= set(self.input_object_ids):
            raise ValueError("investigation input Objects must include its focus")
        return self


class InvestigationDecisionEffect(Contract):
    effect_ordinal: Annotated[int, Field(ge=1)]
    investigation_id: NonEmpty
    disposition: InvestigationDisposition
    reason: NonEmpty
    evidence_ids: tuple[EvidenceId, ...] = ()
    matched_evidence_sequence: Annotated[int, Field(ge=1)]
    working_state: Annotated[str, Field(min_length=1)] | None = None
    next_needed: Annotated[str, Field(min_length=1, max_length=2_000)] | None = None
    durability: InvestigationDurability | None = None
    represented_by_proposition_id: PropositionId | None = None

    @model_validator(mode="after")
    def unique_evidence(self) -> "InvestigationDecisionEffect":
        if len(self.evidence_ids) != len(set(self.evidence_ids)):
            raise ValueError("investigation decision Evidence IDs must be unique")
        if self.disposition == InvestigationDisposition.KEEP_OPEN:
            if (self.working_state is None) != (self.next_needed is None):
                raise ValueError("keep_open working state and next needed must be paired")
        elif self.working_state is not None or self.next_needed is not None:
            raise ValueError("only keep_open may update investigation working state")
        if self.disposition == InvestigationDisposition.RESOLVED:
            if (
                self.durability == InvestigationDurability.LOCAL_ONLY
                and self.represented_by_proposition_id is not None
            ):
                raise ValueError("local-only settlement cannot name a Proposition")
            if self.durability is None and self.represented_by_proposition_id is not None:
                raise ValueError("legacy settlement cannot name a Proposition")
        elif self.durability is not None or self.represented_by_proposition_id is not None:
            raise ValueError("only resolved investigations carry settlement metadata")
        return self


class InvestigationStore(Protocol):
    def read_current(
        self, principal: PrincipalContext, investigation_ids: tuple[str, ...]
    ) -> tuple[CurrentInquiry, ...]: ...

    def open_count(self, tenant_id: TenantId, principal: PrincipalContext) -> int: ...

    def activate(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        semantic_run_id: RunId,
        trigger_evidence_ids: tuple[EvidenceId, ...],
        *,
        evidence_cutoff_sequence: int,
        max_results: int,
        inactivity_window: int,
        focus_suppression_after_no_progress: int = 3,
        snapshot: RetrievalSnapshot | None = None,
        selections: tuple[InvestigationSelection, ...] = (),
    ) -> InvestigationActivation: ...

    def read_for_question(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        question: str,
        object_ids: tuple[ObjectId, ...],
        *,
        evidence_cutoff_sequence: int,
        max_results: int,
        include_ids: bool = False,
        snapshot: RetrievalSnapshot | None = None,
        investigation_ids: tuple[str, ...] = (),
    ) -> InvestigationActivation: ...

    def reauthorize_activation(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        activation: InvestigationActivation,
    ) -> None: ...

    def reauthorize_question_reads(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        receipts: tuple[InquiryReadReceipt, ...],
        *,
        evidence_cutoff_sequence: int,
        snapshot: RetrievalSnapshot,
        historical: bool = False,
        committed_run_id: RunId | None = None,
        committed_effects: tuple[InvestigationDecisionEffect, ...] = (),
    ) -> None: ...

    def search_open(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        question: str,
        resolution_need: str,
        focus_object_ids: tuple[ObjectId, ...],
        *,
        evidence_cutoff_sequence: int,
        offset: int = 0,
        limit: int = 20,
        snapshot: RetrievalSnapshot | None = None,
    ) -> InvestigationLookupPage: ...

    def validate_opening(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        opening: InvestigationOpenEffect,
        *,
        evidence_cutoff_sequence: int,
        snapshot: RetrievalSnapshot | None = None,
    ) -> None: ...

    def apply_effects(
        self,
        tenant_id: TenantId,
        semantic_run_id: RunId,
        openings: tuple[InvestigationOpenEffect, ...],
        decisions: tuple[InvestigationDecisionEffect, ...],
        *,
        max_open: int,
        inactivity_window: int,
        expired_investigation_ids: tuple[str, ...] = (),
        principal: PrincipalContext | None = None,
        snapshot: RetrievalSnapshot | None = None,
    ) -> InvestigationEffectReceipt: ...


class PostgresInvestigationStore:
    """Bounded noncanonical frontier using existing Evidence and Object bindings."""

    def __init__(self, connect: ConnectionFactory, *, clock: Clock | None = None) -> None:
        self._connect = connect
        self._clock = clock or SystemClock()

    def open_count(self, tenant_id: TenantId, principal: PrincipalContext) -> int:
        """Read tenant admission occupancy, including inaccessible inquiries, without text."""
        if principal.tenant_id != tenant_id:
            raise InvestigationStoreConflict("investigation Principal and tenant must match")
        with self._connect() as connection:
            row = connection.execute(
                "SELECT count(*) FROM semantic_runs.investigations "
                "WHERE tenant_id=%s AND status='open'",
                (str(tenant_id),),
            ).fetchone()
        assert row is not None
        return int(row[0])

    def activate(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        semantic_run_id: RunId,
        trigger_evidence_ids: tuple[EvidenceId, ...],
        *,
        evidence_cutoff_sequence: int,
        max_results: int,
        inactivity_window: int,
        focus_suppression_after_no_progress: int = 3,
        snapshot: RetrievalSnapshot | None = None,
        selections: tuple[InvestigationSelection, ...] = (),
    ) -> InvestigationActivation:
        if principal.tenant_id != tenant_id:
            raise InvestigationStoreConflict("investigation Principal and tenant must match")
        selected = {item.investigation_id: item for item in selections}
        if (
            len(selected) != len(selections)
            or len(selections) > max_results
            or any(not set(item.evidence_ids) <= set(trigger_evidence_ids) for item in selections)
        ):
            raise InvestigationStoreConflict(
                "inquiry selection exceeds its trigger scope or budget"
            )
        if not trigger_evidence_ids or max_results == 0:
            return InvestigationActivation()
        if len(trigger_evidence_ids) != len(set(trigger_evidence_ids)):
            raise InvestigationStoreConflict("trigger Evidence IDs must be unique")
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _tenant_lock(cursor, tenant_id)
            cursor.execute(
                """
                SELECT evidence_id, evidence_sequence, content,
                       source_instance_id, source_item_key
                FROM evidence.items
                WHERE tenant_id = %s
                  AND evidence_id = ANY(%s)
                  AND evidence_sequence <= %s
                  AND access_compartments <@ %s::text[]
                ORDER BY evidence_sequence, evidence_id
                """,
                (
                    str(tenant_id),
                    [str(item) for item in trigger_evidence_ids],
                    evidence_cutoff_sequence,
                    sorted(principal.compartments),
                ),
            )
            trigger_rows = cursor.fetchall()
            if len(trigger_rows) != len(trigger_evidence_ids) or not _support_visible(
                cursor, tenant_id, principal, trigger_evidence_ids, snapshot
            ):
                raise InvestigationStoreConflict(
                    "investigation activation requires visible frozen trigger Evidence"
                )
            trigger_content = {
                EvidenceId(row["evidence_id"]): row["content"] for row in trigger_rows
            }
            trigger_lineage = {
                EvidenceId(row["evidence_id"]): (
                    row["source_instance_id"],
                    row["source_item_key"],
                )
                for row in trigger_rows
            }
            current_sequence = max(int(row["evidence_sequence"]) for row in trigger_rows)
            cursor.execute(
                """
                SELECT count(*)
                FROM semantic_runs.investigations
                WHERE tenant_id = %s
                  AND status = 'open'
                  AND frontier_contract_version <> 2
                """,
                (str(tenant_id),),
            )
            legacy_row = cursor.fetchone()
            assert legacy_row is not None
            if int(legacy_row["count"]):
                raise InvestigationStoreConflict(
                    "open v1 investigations must be closed before frontier v2 activation"
                )
            # Global ingestion sequence is not inquiry inactivity: bulk source imports can
            # jump thousands of unrelated records between two semantic evaluations.
            # Preserve unresolved inquiries until an explicit semantic lifecycle decision.
            expired: tuple[str, ...] = ()
            cursor.execute(
                """
                SELECT binding.evidence_id,
                       array_agg(DISTINCT object.object_id ORDER BY object.object_id) AS object_ids
                FROM objects.current_evidence_bindings AS binding
                JOIN objects.evidence_binding_decisions AS decision
                  ON decision.tenant_id = binding.tenant_id
                 AND decision.binding_id = binding.binding_id
                 AND decision.resolution_kind = 'resolved'
                JOIN objects.evidence_binding_objects AS object
                  ON object.tenant_id = binding.tenant_id
                 AND object.binding_id = binding.binding_id
                WHERE binding.tenant_id = %s
                  AND binding.evidence_id = ANY(%s)
                GROUP BY binding.evidence_id
                """,
                (
                    str(tenant_id),
                    [str(item) for item in trigger_evidence_ids],
                ),
            )
            trigger_objects = {
                EvidenceId(row["evidence_id"]): {
                    ObjectId(item) for item in (row["object_ids"] or ())
                }
                for row in cursor.fetchall()
            }
            cursor.execute(
                """
                SELECT investigation.investigation_id,
                       investigation.question,
                       investigation.materiality,
                       investigation.resolution_need,
                       investigation.focus_object_ids,
                       investigation.working_state,
                       investigation.next_needed,
                       investigation.progress_count,
                       investigation.no_progress_count,
                       investigation.created_at,
                       investigation.created_evidence_sequence,
                       investigation.last_evaluated_evidence_sequence,
                       investigation.state_evidence_ids,
                       investigation.input_evidence_ids, investigation.input_object_ids,
                       ARRAY(SELECT seed.evidence_id
                         FROM semantic_runs.investigation_seed_evidence seed
                         WHERE seed.tenant_id=investigation.tenant_id
                           AND seed.investigation_id=investigation.investigation_id
                         ORDER BY seed.evidence_id) AS seed_evidence_ids,
                       COALESCE(
                           (
                               SELECT jsonb_agg(
                                   DISTINCT jsonb_build_array(
                                       evidence.source_instance_id,
                                       evidence.source_item_key
                                   )
                               )
                               FROM evidence.items AS evidence
                               WHERE evidence.tenant_id = investigation.tenant_id
                                 AND (
                                     evidence.evidence_id = ANY(
                                         investigation.state_evidence_ids
                                     )
                                     OR EXISTS (
                                         SELECT 1
                                         FROM semantic_runs.investigation_seed_evidence AS seed
                                         WHERE seed.tenant_id = investigation.tenant_id
                                           AND seed.investigation_id =
                                               investigation.investigation_id
                                           AND seed.evidence_id = evidence.evidence_id
                                     )
                                 )
                           ),
                           '[]'::jsonb
                       ) AS lineage_roots
                FROM semantic_runs.investigations AS investigation
                WHERE investigation.tenant_id = %s
                  AND investigation.status = 'open'
                  AND investigation.frontier_contract_version = 2
                  AND investigation.created_by_run <> %s
                  AND investigation.created_evidence_sequence <= %s
                  AND investigation.last_evaluated_evidence_sequence <= %s
                  AND (investigation.access_compartments || investigation.state_access_compartments)
                      <@ %s::text[]
                ORDER BY investigation.last_evaluated_evidence_sequence,
                         investigation.investigation_id
                """,
                (
                    str(tenant_id),
                    str(semantic_run_id),
                    evidence_cutoff_sequence,
                    evidence_cutoff_sequence,
                    sorted(principal.compartments),
                ),
            )
            candidates = _visible_inquiry_rows(
                cursor, tenant_id, principal, cursor.fetchall(), snapshot
            )
            if not set(selected) <= {row["investigation_id"] for row in candidates}:
                raise InvestigationStoreConflict(
                    "selected inquiry is not an open visible inquiry in the frozen snapshot"
                )
            ranked: list[
                tuple[
                    int,
                    int,
                    str,
                    dict[str, Any],
                    tuple[EvidenceId, ...],
                    tuple[InvestigationActivationRoute, ...],
                ]
            ] = []
            for row in candidates:
                focus = {ObjectId(item) for item in row["focus_object_ids"]}
                resolution_terms = _resolution_terms(row["resolution_need"])
                lineage_roots = {(item[0], item[1]) for item in row["lineage_roots"]}
                matched_ids: set[EvidenceId] = set()
                route_set: set[InvestigationActivationRoute] = set()
                for evidence_id, content in trigger_content.items():
                    overlap = focus & trigger_objects.get(evidence_id, set())
                    exact_focus = len(focus) >= 2 and len(overlap) >= min(2, len(focus))
                    focus_resolution = (
                        bool(overlap) and len(resolution_terms & _terms(content)) >= 2
                    )
                    direct_lineage = trigger_lineage[evidence_id] in lineage_roots
                    if int(row["no_progress_count"]) >= focus_suppression_after_no_progress:
                        focus_resolution = False
                    evidence_routes = (
                        InvestigationActivationRoute.EXACT_FOCUS if exact_focus else None,
                        (
                            InvestigationActivationRoute.FOCUS_RESOLUTION
                            if focus_resolution
                            else None
                        ),
                        (InvestigationActivationRoute.DIRECT_LINEAGE if direct_lineage else None),
                    )
                    selected_routes = tuple(item for item in evidence_routes if item is not None)
                    if selected_routes:
                        matched_ids.add(evidence_id)
                        route_set.update(selected_routes)
                matched = tuple(sorted(matched_ids, key=str))
                routes = tuple(
                    route for route in InvestigationActivationRoute if route in route_set
                )
                selection = selected.get(row["investigation_id"])
                if selection is not None:
                    matched = tuple(sorted(set(matched) | set(selection.evidence_ids), key=str))
                    routes = (*routes, InvestigationActivationRoute.MODEL_SELECTION)
                if not matched:
                    continue
                lane = min(
                    {
                        InvestigationActivationRoute.EXACT_FOCUS: 0,
                        InvestigationActivationRoute.DIRECT_LINEAGE: 1,
                        InvestigationActivationRoute.FOCUS_RESOLUTION: 2,
                        InvestigationActivationRoute.MODEL_SELECTION: -1,
                    }[route]
                    for route in routes
                )
                ranked.append(
                    (
                        lane,
                        int(row["last_evaluated_evidence_sequence"]),
                        row["investigation_id"],
                        row,
                        matched,
                        routes,
                    )
                )
            ranked.sort(key=lambda item: (item[0], item[1], item[2]))
            records = tuple(
                InvestigationActivationRecord(
                    investigation_id=row["investigation_id"],
                    handle=_investigation_handle(
                        tenant_id, semantic_run_id, row["investigation_id"]
                    ),
                    focus_object_ids=tuple(
                        sorted((ObjectId(item) for item in row["focus_object_ids"]), key=str)
                    ),
                    question=row["question"],
                    materiality=row["materiality"],
                    resolution_need=row["resolution_need"],
                    working_state=row["working_state"],
                    next_needed=row["next_needed"],
                    progress_count=int(row["progress_count"]),
                    no_progress_count=int(row["no_progress_count"]),
                    created_at=row["created_at"],
                    created_evidence_sequence=int(row["created_evidence_sequence"]),
                    last_evaluated_evidence_sequence=int(row["last_evaluated_evidence_sequence"]),
                    matching_evidence_sequence=current_sequence,
                    matching_evidence_ids=matched,
                    activation_routes=routes,
                )
                for _, _, _, row, matched, routes in ranked[:max_results]
            )
            cursor.execute(
                """
                SELECT count(*)
                FROM semantic_runs.investigations
                WHERE tenant_id = %s AND status = 'open'
                """,
                (str(tenant_id),),
            )
            count_row = cursor.fetchone()
            assert count_row is not None
            return InvestigationActivation(
                records=records,
                expired_investigation_ids=expired,
                open_investigation_backlog=int(count_row["count"]),
            )

    def read_current(
        self, principal: PrincipalContext, investigation_ids: tuple[str, ...]
    ) -> tuple[CurrentInquiry, ...]:
        return tuple(
            inquiry
            for inquiry, _ in self.read_current_with_state_evidence(principal, investigation_ids)
        )

    def read_current_with_state_evidence(
        self, principal: PrincipalContext, investigation_ids: tuple[str, ...]
    ) -> tuple[tuple[CurrentInquiry, tuple[EvidenceId, ...]], ...]:
        """Read exact canonical IDs with current authority; preserve historical receipts."""
        identifiers = tuple(dict.fromkeys(investigation_ids))
        if not identifiers:
            return ()
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """SELECT inquiry.*, ARRAY (
                    SELECT seed.evidence_id FROM semantic_runs.investigation_seed_evidence seed
                    WHERE seed.tenant_id=inquiry.tenant_id
                      AND seed.investigation_id=inquiry.investigation_id
                ) AS seed_evidence_ids
                FROM semantic_runs.investigations inquiry
                WHERE tenant_id=%s AND investigation_id=ANY(%s) AND frontier_contract_version=2
                  AND (access_compartments || state_access_compartments)<@%s::text[]""",
                (str(principal.tenant_id), list(identifiers), sorted(principal.compartments)),
            )
            rows = cursor.fetchall()
            visible = {
                row["investigation_id"]: row
                for row in _visible_inquiry_rows(
                    cursor, principal.tenant_id, principal, rows, None, include_focus=True
                )
            }
        result: list[tuple[CurrentInquiry, tuple[EvidenceId, ...]]] = []
        for identifier in identifiers:
            row = visible.get(identifier)
            if row is None:
                result.append(
                    (CurrentInquiry(investigation_id=identifier, status="unavailable"), ())
                )
                continue
            view = current_inquiry(row)
            result.append(
                (
                    CurrentInquiry(
                        investigation_id=identifier,
                        status=row["status"],
                        question=row["question"],
                        working_state=view["working_state"],
                        next_needed=view["next_needed"],
                    ),
                    tuple(EvidenceId(item) for item in row["state_evidence_ids"]),
                )
            )
        return tuple(result)

    def read_for_question(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        question: str,
        object_ids: tuple[ObjectId, ...],
        *,
        evidence_cutoff_sequence: int,
        max_results: int,
        include_ids: bool = False,
        snapshot: RetrievalSnapshot | None = None,
        investigation_ids: tuple[str, ...] = (),
    ) -> InvestigationActivation:
        """Select visible uncertainty without activation, expiration or lifecycle writes.

        The question journal freezes this bounded read alongside its State context. Inquiry text
        is orientation about an unresolved question, not factual support or permission to settle it.
        """
        if principal.tenant_id != tenant_id:
            raise InvestigationStoreConflict("investigation Principal and tenant must match")
        if max_results == 0:
            return InvestigationActivation()
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            object_ids = visible_identity_family_members(
                cursor,
                tenant_id,
                principal,
                object_ids,
                None if snapshot is None else snapshot.object_cutoff_version,
            )
            rows = _question_inquiry_rows(
                cursor, tenant_id, principal, evidence_cutoff_sequence, investigation_ids
            )
            terms = _terms(question)
            focus = set(map(str, object_ids))
            ranked = []
            for row in rows:
                overlap = len(focus & set(row["focus_object_ids"]))
                text_overlap = len(terms & _terms(row["question"] + " " + row["resolution_need"]))
                if overlap or text_overlap >= 2:
                    ranked.append((-overlap, -text_overlap, str(row["investigation_id"]), row))
            ranked.sort(key=lambda item: item[:3])

            # Visibility only removes candidates. Start with the best matches and advance
            # past inaccessible rows until the original visible ranking is filled.
            selected = []
            for offset in range(0, len(ranked), max_results):
                batch = [entry[3] for entry in ranked[offset : offset + max_results]]
                selected.extend(
                    _visible_inquiry_rows(cursor, tenant_id, principal, batch, snapshot)
                )
                if len(selected) >= max_results:
                    break
        selected = selected[:max_results]
        return InvestigationActivation(
            question_read_receipts=tuple(_inquiry_read_receipt(row) for row in selected),
            question_uncertainties=tuple(
                QuestionUncertainty(
                    investigation_id=row["investigation_id"] if include_ids else None,
                    question=row["question"],
                    materiality=row["materiality"],
                    resolution_need=row["resolution_need"],
                    working_state=row["working_state"],
                    next_needed=row["next_needed"],
                )
                for row in selected
            ),
        )

    def reauthorize_activation(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        activation: InvestigationActivation,
    ) -> None:
        """Authorize frozen content without reranking or changing the saved work frontier."""
        if len(activation.question_uncertainties) != len(activation.question_read_receipts):
            raise InvestigationStoreConflict("saved inquiry input has no authorization receipt")
        identifiers = {item.investigation_id for item in activation.records}
        identifiers.update(item.investigation_id for item in activation.question_read_receipts)
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            if not _inquiry_writers_visible(
                cursor, tenant_id, principal, tuple(identifiers), snapshot
            ):
                raise InvestigationStoreConflict("saved inquiry activation is no longer authorized")

    def reauthorize_question_reads(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        receipts: tuple[InquiryReadReceipt, ...],
        *,
        evidence_cutoff_sequence: int,
        snapshot: RetrievalSnapshot,
        historical: bool = False,
        committed_run_id: RunId | None = None,
        committed_effects: tuple[InvestigationDecisionEffect, ...] = (),
    ) -> None:
        if principal.tenant_id != tenant_id:
            raise InvestigationStoreConflict("investigation Principal and tenant must match")
        if not receipts:
            return
        if historical:
            # Receipts are frozen trusted inputs. Later resolution must not erase their history.
            with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    "SELECT investigation_id, access_compartments, state_access_compartments "
                    "FROM semantic_runs.investigations "
                    "WHERE tenant_id=%s AND investigation_id=ANY(%s) "
                    "AND (access_compartments || state_access_compartments) <@ %s::text[]",
                    (
                        str(tenant_id),
                        [r.investigation_id for r in receipts],
                        sorted(principal.compartments),
                    ),
                )
                current = {row["investigation_id"]: row for row in cursor.fetchall()}
                frozen_rows = []
                for receipt in receipts:
                    row = current.get(receipt.investigation_id)
                    if row is None:
                        raise InvestigationReadDenied("historical inquiry input is inaccessible")
                    frozen_rows.append(
                        {
                            **row,
                            "state_evidence_ids": receipt.evidence_ids,
                            "seed_evidence_ids": (),
                            "input_evidence_ids": (),
                            "input_object_ids": receipt.object_ids,
                        }
                    )
                if len(
                    _visible_inquiry_rows(cursor, tenant_id, principal, frozen_rows, snapshot)
                ) != len(frozen_rows):
                    raise InvestigationReadDenied("historical inquiry input is inaccessible")
            return
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            rows = _visible_inquiry_rows(
                cursor,
                tenant_id,
                principal,
                _question_inquiry_rows(
                    cursor,
                    tenant_id,
                    principal,
                    evidence_cutoff_sequence,
                    tuple(r.investigation_id for r in receipts),
                ),
                snapshot,
                require_focus=True,
            )
            # Equality below binds every actual focus to the receipt's requested IDs.
            # Scalar selection with question="" therefore overlaps a visible family iff
            # at least one exact focus has a readable representative. Other receipts'
            # visible identities cannot supply that missing per-row focus.
            current_receipts = {row["investigation_id"]: _inquiry_read_receipt(row) for row in rows}
        changed = tuple(
            receipt
            for receipt in receipts
            if current_receipts.get(receipt.investigation_id) != receipt
        )
        if not changed:
            return
        # Current equality already proved the issued inputs visible. For changed or
        # resolved rows, check their frozen support before distinguishing stale input
        # from an access denial or accepting this run's own committed resolution.
        self.reauthorize_question_reads(
            tenant_id,
            principal,
            changed,
            evidence_cutoff_sequence=evidence_cutoff_sequence,
            snapshot=snapshot,
            historical=True,
        )
        effects = {effect.investigation_id: effect for effect in committed_effects}
        for receipt in changed:
            effect = effects.get(receipt.investigation_id)
            if (
                committed_run_id is not None
                and effect is not None
                and effect.disposition == InvestigationDisposition.RESOLVED
            ):
                with (
                    self._connect() as connection,
                    connection.cursor(row_factory=dict_row) as cursor,
                ):
                    row = cursor.execute(
                        "SELECT status,closed_by_run,last_effect_run,last_effect_ordinal,"
                        "last_effect_disposition,last_effect_digest,close_reason "
                        "FROM semantic_runs.investigations "
                        "WHERE tenant_id=%s AND investigation_id=%s",
                        (str(tenant_id), receipt.investigation_id),
                    ).fetchone()
                    if row is not None and (
                        row["status"] == "resolved"
                        and row["closed_by_run"] == row["last_effect_run"] == str(committed_run_id)
                        and row["last_effect_ordinal"] == effect.effect_ordinal
                        and row["last_effect_disposition"] == "resolved"
                        and row["last_effect_digest"] == _decision_digest(effect)
                        and row["close_reason"] == effect.reason
                        and _writer_support_visible(
                            cursor, tenant_id, principal, effect.evidence_ids, snapshot
                        )
                    ):
                        continue
            raise InvestigationInputsChanged(
                "question inquiry input changed or became inaccessible"
            )

    def lock_writer(self, tenant_id: TenantId, *, investigation_ids: tuple[str, ...] = ()) -> None:
        """Caller owns the surrounding transaction and Goal/routing lock order."""
        with self._connect() as connection, connection.cursor() as cursor:
            _tenant_lock(cursor, tenant_id)
            if investigation_ids:
                cursor.execute(
                    "SELECT investigation_id FROM semantic_runs.investigations "
                    "WHERE tenant_id=%s AND investigation_id=ANY(%s) FOR SHARE",
                    (str(tenant_id), list(investigation_ids)),
                )

    def current_open_ids(
        self, principal: PrincipalContext, identifiers: tuple[str, ...]
    ) -> frozenset[str]:
        """Resolve known issued identities without ranking or changing inquiry state."""
        if len(identifiers) > 32:
            raise ValueError("Current inquiry lookup exceeds its bound")
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                "SELECT investigation_id FROM semantic_runs.investigations "
                "WHERE tenant_id=%s AND investigation_id=ANY(%s) AND status='open'",
                (str(principal.tenant_id), list(identifiers)),
            )
            rows = cursor.fetchall()
            return frozenset(
                row["investigation_id"]
                for row in rows
                if _inquiry_writers_visible(
                    cursor, principal.tenant_id, principal, (row["investigation_id"],), None
                )
            )

    def search_open(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        question: str,
        resolution_need: str,
        focus_object_ids: tuple[ObjectId, ...],
        *,
        evidence_cutoff_sequence: int,
        offset: int = 0,
        limit: int = 20,
        snapshot: RetrievalSnapshot | None = None,
    ) -> InvestigationLookupPage:
        """Read the authorized backlog without changing the activation shortlist."""
        if tenant_id != principal.tenant_id:
            raise InvestigationStoreConflict("investigation Principal and tenant must match")
        if offset < 0 or not 1 <= limit <= 50:
            raise ValueError("Investigation lookup requires offset >= 0 and limit 1..50")
        ranked = self._search_open_candidates(
            tenant_id,
            principal,
            question,
            resolution_need,
            focus_object_ids,
            evidence_cutoff_sequence=evidence_cutoff_sequence,
            snapshot=snapshot,
        )
        stop = offset + limit
        return InvestigationLookupPage(
            items=ranked[offset:stop],
            total=len(ranked),
            next_offset=stop if stop < len(ranked) else None,
        )

    def _search_open_candidates(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        question: str,
        resolution_need: str,
        focus_object_ids: tuple[ObjectId, ...],
        *,
        evidence_cutoff_sequence: int,
        snapshot: RetrievalSnapshot | None,
    ) -> tuple[InvestigationLookupItem, ...]:
        if tenant_id != principal.tenant_id:
            raise InvestigationStoreConflict("investigation Principal and tenant must match")
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            focus_object_ids = visible_identity_family_members(
                cursor,
                tenant_id,
                principal,
                focus_object_ids,
                None if snapshot is None else snapshot.object_cutoff_version,
            )
            cursor.execute(
                """SELECT investigation_id, question, resolution_need, focus_object_ids,
                          access_compartments || state_access_compartments
                          AS access_compartments, state_evidence_ids,
                          input_evidence_ids, input_object_ids,
                          ARRAY(SELECT seed.evidence_id
                            FROM semantic_runs.investigation_seed_evidence seed
                            WHERE seed.tenant_id=investigations.tenant_id
                              AND seed.investigation_id=investigations.investigation_id
                            ORDER BY seed.evidence_id) AS seed_evidence_ids
                   FROM semantic_runs.investigations
                   WHERE tenant_id = %s AND status = 'open' AND frontier_contract_version = 2
                     AND (access_compartments || state_access_compartments) <@ %s::text[]
                     AND created_evidence_sequence <= %s
                     AND last_evaluated_evidence_sequence <= %s""",
                (
                    str(tenant_id),
                    sorted(principal.compartments),
                    evidence_cutoff_sequence,
                    evidence_cutoff_sequence,
                ),
            )
            candidates = tuple(
                _lookup_item(row)
                for row in _visible_inquiry_rows(
                    cursor, tenant_id, principal, cursor.fetchall(), snapshot
                )
            )
        return rank_open_inquiries(candidates, question, resolution_need, focus_object_ids)

    def validate_opening(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        opening: InvestigationOpenEffect,
        *,
        evidence_cutoff_sequence: int,
        snapshot: RetrievalSnapshot | None = None,
    ) -> None:
        # Admission needs the complete current ranking, not repeated page scans of it.
        candidates = self._search_open_candidates(
            tenant_id,
            principal,
            "" if opening.reuse_investigation_id else opening.question,
            "" if opening.reuse_investigation_id else opening.resolution_need,
            opening.focus_object_ids,
            evidence_cutoff_sequence=evidence_cutoff_sequence,
            snapshot=snapshot,
        )
        if opening.reuse_investigation_id is None and any(
            normalize_investigation_question(item.question) == opening.normalized_question
            and item.access_compartments == opening.access_compartments
            and set(item.focus_object_ids) == set(opening.focus_object_ids)
            and item.resolution_need == opening.resolution_need
            for item in candidates
        ):
            return
        try:
            review_inquiry_opening(
                tuple(candidates),
                reviewed_ids=opening.reviewed_investigation_ids,
                novelty_reason=opening.novelty_reason,
                reuse_id=opening.reuse_investigation_id,
                access_compartments=opening.access_compartments,
            )
        except InquiryReviewRequired as error:
            raise InquiryReviewRequired(
                str(error) + "; use lookup_investigations before opening"
            ) from error
        except ValueError as error:
            raise ValueError(str(error) + "; use lookup_investigations before opening") from error

    def supersede(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        semantic_run_id: RunId,
        investigation_id: str,
        canonical_investigation_id: str,
        reason: str,
    ) -> None:
        """Explicitly retire a duplicate; never claim that its unknown was answered."""
        if principal.tenant_id != tenant_id or not reason.strip():
            raise InvestigationStoreConflict(
                "Supersession requires matching Principal and a reason"
            )
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _tenant_lock(cursor, tenant_id)
            cursor.execute(
                """SELECT *, access_compartments || state_access_compartments AS full_access
                   FROM semantic_runs.investigations WHERE tenant_id=%s
                     AND investigation_id=ANY(%s)
                     AND (access_compartments || state_access_compartments) <@ %s::text[]
                   FOR UPDATE""",
                (
                    str(tenant_id),
                    [investigation_id, canonical_investigation_id],
                    sorted(principal.compartments),
                ),
            )
            rows = {
                row["investigation_id"]: row
                for row in cursor.fetchall()
                if _inquiry_writer_visible(
                    cursor, tenant_id, principal, row["investigation_id"], None
                )
            }
            if len(rows) != 2:
                raise InvestigationStoreConflict(
                    "Supersession requires two visible distinct inquiries"
                )
            source, canonical = rows[investigation_id], rows[canonical_investigation_id]
            if source["status"] == "superseded":
                if (
                    source["superseded_by_investigation_id"] == canonical_investigation_id
                    and source["closed_by_run"] == str(semantic_run_id)
                    and source["close_reason"] == reason
                ):
                    return
                raise InvestigationStoreConflict("Supersession replay changed")
            try:
                validate_inquiry_supersession(
                    _lookup_item(
                        {**source, "access_compartments": source["full_access"]}
                    ).model_copy(update={"status": source["status"]}),
                    _lookup_item(
                        {**canonical, "access_compartments": canonical["full_access"]}
                    ).model_copy(update={"status": canonical["status"]}),
                )
            except ValueError as error:
                raise InvestigationStoreConflict(str(error)) from error
            cursor.execute(
                """UPDATE semantic_runs.investigations
                   SET status='superseded', superseded_by_investigation_id=%s,
                       closed_by_run=%s, closed_at=%s, close_reason=%s
                   WHERE tenant_id=%s AND investigation_id=%s""",
                (
                    canonical_investigation_id,
                    str(semantic_run_id),
                    self._clock.now(),
                    reason,
                    str(tenant_id),
                    investigation_id,
                ),
            )

    def apply_effects(
        self,
        tenant_id: TenantId,
        semantic_run_id: RunId,
        openings: tuple[InvestigationOpenEffect, ...],
        decisions: tuple[InvestigationDecisionEffect, ...],
        *,
        max_open: int,
        inactivity_window: int,
        expired_investigation_ids: tuple[str, ...] = (),
        principal: PrincipalContext | None = None,
        snapshot: RetrievalSnapshot | None = None,
    ) -> InvestigationEffectReceipt:
        ordinals = [item.effect_ordinal for item in openings] + [
            item.effect_ordinal for item in decisions
        ]
        if len(ordinals) != len(set(ordinals)):
            raise InvestigationStoreConflict("investigation effect ordinals must be unique")
        opened: list[str] = []
        deduplicated: list[str] = []
        kept: list[str] = []
        resolved: list[str] = []
        rejected: list[str] = []
        settlements: list[InvestigationSettlementReceipt] = []
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _tenant_lock(cursor, tenant_id)
            for opening in openings:
                seed_rows = _seed_rows(cursor, tenant_id, opening.seed_evidence_ids)
                input_rows = _seed_rows(
                    cursor, tenant_id, opening.input_evidence_ids or opening.seed_evidence_ids
                )
                if not _writer_support_visible(
                    cursor,
                    tenant_id,
                    principal,
                    opening.input_evidence_ids or opening.seed_evidence_ids,
                    snapshot,
                ) or not _input_objects_visible(
                    cursor, tenant_id, principal, opening.input_object_ids, snapshot
                ):
                    raise InvestigationStoreConflict("investigation admission unavailable")
                derived_access = tuple(
                    sorted(set().union(*(set(row["access_compartments"]) for row in input_rows)))
                )
                if derived_access != opening.access_compartments:
                    raise InvestigationStoreConflict(
                        "investigation access must be derived from its complete input Evidence"
                    )
                effect_digest = hashlib.sha256(opening.model_dump_json().encode()).hexdigest()
                cursor.execute(
                    """SELECT effect_digest, investigation_id, disposition
                       FROM semantic_runs.investigation_opening_admissions
                       WHERE tenant_id=%s AND semantic_run_id=%s AND effect_ordinal=%s""",
                    (str(tenant_id), str(semantic_run_id), opening.effect_ordinal),
                )
                admitted = cursor.fetchone()
                if admitted is not None:
                    if admitted["effect_digest"] != effect_digest:
                        raise InvestigationStoreConflict(
                            "investigation opening admission replay changed"
                        )
                    (opened if admitted["disposition"] == "opened" else deduplicated).append(
                        admitted["investigation_id"]
                    )
                    continue
                cursor.execute(
                    """
                    SELECT investigation_id, question, normalized_question, materiality,
                           resolution_need, focus_object_ids, access_compartments,
                           frontier_contract_version, input_evidence_ids, input_object_ids
                    FROM semantic_runs.investigations
                    WHERE tenant_id = %s AND created_by_run = %s AND creation_ordinal = %s
                    """,
                    (str(tenant_id), str(semantic_run_id), opening.effect_ordinal),
                )
                replay = cursor.fetchone()
                if replay is not None:
                    cursor.execute(
                        """
                        SELECT evidence_id
                        FROM semantic_runs.investigation_seed_evidence
                        WHERE tenant_id = %s AND investigation_id = %s
                        ORDER BY evidence_sequence, evidence_id
                        """,
                        (str(tenant_id), replay["investigation_id"]),
                    )
                    replay_seed_ids = tuple(
                        EvidenceId(item["evidence_id"]) for item in cursor.fetchall()
                    )
                    if (
                        replay["question"] != opening.question
                        or replay["normalized_question"] != opening.normalized_question
                        or replay["materiality"] != opening.materiality
                        or replay["resolution_need"] != opening.resolution_need
                        or tuple(ObjectId(item) for item in replay["focus_object_ids"])
                        != opening.focus_object_ids
                        or int(replay["frontier_contract_version"]) != 2
                        or tuple(replay["access_compartments"]) != opening.access_compartments
                        or replay_seed_ids != opening.seed_evidence_ids
                        or tuple(replay["input_evidence_ids"]) != opening.input_evidence_ids
                        or tuple(replay["input_object_ids"]) != opening.input_object_ids
                    ):
                        raise InvestigationStoreConflict("investigation creation replay changed")
                    opened.append(replay["investigation_id"])
                    continue
                cursor.execute(
                    """
                    SELECT investigation_id
                    FROM semantic_runs.investigations
                    WHERE tenant_id = %s AND status = 'open'
                      AND normalized_question = %s
                      AND access_compartments = %s::text[]
                      AND focus_object_ids = %s::text[]
                      AND resolution_need = %s
                    """,
                    (
                        str(tenant_id),
                        opening.normalized_question,
                        list(opening.access_compartments),
                        list(opening.focus_object_ids),
                        opening.resolution_need,
                    ),
                )
                duplicate = cursor.fetchone()
                if duplicate is not None and opening.reuse_investigation_id is None:
                    if not _inquiry_writer_visible(
                        cursor, tenant_id, principal, duplicate["investigation_id"], snapshot
                    ):
                        raise InvestigationStoreConflict("investigation admission unavailable")
                    deduplicated.append(duplicate["investigation_id"])
                    _record_opening_admission(
                        cursor,
                        tenant_id,
                        semantic_run_id,
                        opening,
                        effect_digest,
                        duplicate["investigation_id"],
                        "reused",
                    )
                    continue
                cursor.execute(
                    """SELECT investigation_id, question, resolution_need, focus_object_ids,
                              access_compartments || state_access_compartments
                          AS access_compartments, state_evidence_ids, input_evidence_ids,
                          input_object_ids,
                          ARRAY(SELECT seed.evidence_id
                            FROM semantic_runs.investigation_seed_evidence seed
                            WHERE seed.tenant_id=inquiry.tenant_id
                              AND seed.investigation_id=inquiry.investigation_id)
                            AS seed_evidence_ids
                       FROM semantic_runs.investigations inquiry
                       WHERE tenant_id = %s AND status = 'open' AND frontier_contract_version = 2
                         AND created_by_run <> %s
                         AND (access_compartments || state_access_compartments) <@ %s::text[]""",
                    (str(tenant_id), str(semantic_run_id), list(opening.access_compartments)),
                )
                rows = cursor.fetchall()
                if principal is not None:
                    # Fresh for each opening: an earlier admission may have changed state.
                    # Writer eligibility requires all saved inputs, not visible focus.
                    rows = _visible_inquiry_rows(cursor, tenant_id, principal, rows, snapshot)
                else:
                    rows = [
                        row
                        for row in rows
                        if _inquiry_writer_visible(
                            cursor, tenant_id, principal, row["investigation_id"], snapshot
                        )
                    ]
                candidates = rank_open_inquiries(
                    tuple(_lookup_item(row) for row in rows),
                    "" if opening.reuse_investigation_id else opening.question,
                    "" if opening.reuse_investigation_id else opening.resolution_need,
                    opening.focus_object_ids,
                )
                try:
                    reused = review_inquiry_opening(
                        candidates,
                        reviewed_ids=opening.reviewed_investigation_ids,
                        novelty_reason=opening.novelty_reason,
                        reuse_id=opening.reuse_investigation_id,
                        access_compartments=opening.access_compartments,
                    )
                except InquiryReviewRequired as error:
                    raise InvestigationReviewRequired(str(error)) from error
                except ValueError as error:
                    raise InvestigationStoreConflict(str(error)) from error
                if reused is not None:
                    deduplicated.append(reused)
                    _record_opening_admission(
                        cursor, tenant_id, semantic_run_id, opening, effect_digest, reused, "reused"
                    )
                    continue
                cursor.execute(
                    """
                    SELECT count(*)
                    FROM semantic_runs.investigations
                    WHERE tenant_id = %s AND status = 'open'
                    """,
                    (str(tenant_id),),
                )
                count_row = cursor.fetchone()
                assert count_row is not None
                if int(count_row["count"]) >= max_open:
                    raise InvestigationCapacityExceeded(
                        "open investigation backlog reached its configured cap"
                    )
                investigation_id = _investigation_id(
                    tenant_id, semantic_run_id, opening.effect_ordinal
                )
                creation_sequence = max(int(row["evidence_sequence"]) for row in input_rows)
                cursor.execute(
                    """
                    INSERT INTO semantic_runs.investigations (
                        tenant_id, investigation_id, question, normalized_question, status,
                        access_compartments, created_by_run, creation_ordinal, created_at,
                        created_evidence_sequence, last_matched_evidence_sequence,
                        last_evaluated_evidence_sequence, expires_after_evidence_sequence,
                        frontier_contract_version, materiality, resolution_need, focus_object_ids,
                        input_evidence_ids, input_object_ids
                    ) VALUES (
                        %s, %s, %s, %s, 'open', %s, %s, %s, %s,
                        %s, %s, %s, %s, 2, %s, %s, %s, %s, %s
                    )
                    """,
                    (
                        str(tenant_id),
                        investigation_id,
                        opening.question,
                        opening.normalized_question,
                        list(opening.access_compartments),
                        str(semantic_run_id),
                        opening.effect_ordinal,
                        self._clock.now(),
                        creation_sequence,
                        creation_sequence,
                        creation_sequence,
                        creation_sequence + inactivity_window,
                        opening.materiality,
                        opening.resolution_need,
                        [str(item) for item in opening.focus_object_ids],
                        list(opening.input_evidence_ids),
                        list(opening.input_object_ids),
                    ),
                )
                cursor.executemany(
                    """
                    INSERT INTO semantic_runs.investigation_seed_evidence (
                        tenant_id, investigation_id, evidence_id, evidence_sequence
                    ) VALUES (%s, %s, %s, %s)
                    """,
                    [
                        (
                            str(tenant_id),
                            investigation_id,
                            row["evidence_id"],
                            int(row["evidence_sequence"]),
                        )
                        for row in seed_rows
                    ],
                )
                opened.append(investigation_id)
                _record_opening_admission(
                    cursor,
                    tenant_id,
                    semantic_run_id,
                    opening,
                    effect_digest,
                    investigation_id,
                    "opened",
                )
            for decision_effect in decisions:
                cursor.execute(
                    """
                    SELECT *
                    FROM semantic_runs.investigations
                    WHERE tenant_id = %s AND investigation_id = %s
                    FOR UPDATE
                    """,
                    (str(tenant_id), decision_effect.investigation_id),
                )
                row = cursor.fetchone()
                if row is None:
                    raise InvestigationStoreConflict("issued investigation no longer exists")
                if row["last_effect_run"] == str(semantic_run_id):
                    if (
                        int(row["last_effect_ordinal"]) != decision_effect.effect_ordinal
                        or row["last_effect_disposition"] != decision_effect.disposition.value
                        or row["last_effect_digest"] != _decision_digest(decision_effect)
                    ):
                        raise InvestigationStoreConflict("investigation decision replay changed")
                    _append_disposition(
                        decision_effect.disposition,
                        decision_effect.investigation_id,
                        kept,
                        resolved,
                        rejected,
                    )
                    if (
                        decision_effect.disposition == InvestigationDisposition.RESOLVED
                        and decision_effect.durability is not None
                    ):
                        settlements.append(
                            InvestigationSettlementReceipt(
                                investigation_id=decision_effect.investigation_id,
                                durability=decision_effect.durability,
                                represented_by_proposition_id=(
                                    decision_effect.represented_by_proposition_id
                                ),
                            )
                        )
                    continue
                if not _inquiry_writer_visible(
                    cursor, tenant_id, principal, decision_effect.investigation_id, snapshot
                ) or not _writer_support_visible(
                    cursor, tenant_id, principal, decision_effect.evidence_ids, snapshot
                ):
                    raise InvestigationStoreConflict("investigation admission unavailable")
                if row["status"] != "open":
                    raise InvestigationStoreConflict(
                        "only an open issued investigation may be decided"
                    )
                basis_rows = (
                    _seed_rows(cursor, tenant_id, decision_effect.evidence_ids)
                    if decision_effect.evidence_ids
                    else ()
                )
                state_access = sorted(
                    set(row["state_access_compartments"]).union(
                        *(set(item["access_compartments"]) for item in basis_rows)
                    )
                )
                state_evidence_ids = tuple(
                    sorted(
                        {
                            *(EvidenceId(item) for item in row["state_evidence_ids"]),
                            *decision_effect.evidence_ids,
                        },
                        key=str,
                    )
                )
                if len(state_evidence_ids) > _MAX_STATE_EVIDENCE:
                    raise InvestigationStoreConflict(
                        "investigation working-state Evidence basis exceeded its bounded cap"
                    )
                if decision_effect.disposition == InvestigationDisposition.KEEP_OPEN:
                    current_state = (row["working_state"], row["next_needed"])
                    next_state = (
                        decision_effect.working_state,
                        decision_effect.next_needed,
                    )
                    new_evidence = set(decision_effect.evidence_ids) - {
                        EvidenceId(item) for item in row["state_evidence_ids"]
                    }
                    made_progress = current_state != next_state and bool(new_evidence)
                    cursor.execute(
                        """
                        UPDATE semantic_runs.investigations
                        SET last_matched_evidence_sequence = GREATEST(
                                last_matched_evidence_sequence, %s
                            ),
                            last_evaluated_evidence_sequence = GREATEST(
                                last_evaluated_evidence_sequence, %s
                            ),
                            expires_after_evidence_sequence = CASE
                                WHEN %s THEN GREATEST(
                                    expires_after_evidence_sequence, %s
                                )
                                ELSE expires_after_evidence_sequence
                            END,
                            working_state = %s,
                            next_needed = %s,
                            state_evidence_ids = %s,
                            state_access_compartments = %s,
                            progress_count = progress_count + CASE WHEN %s THEN 1 ELSE 0 END,
                            no_progress_count = CASE
                                WHEN %s THEN 0 ELSE no_progress_count + 1
                            END,
                            last_progress_evidence_sequence = CASE
                                WHEN %s THEN %s ELSE last_progress_evidence_sequence
                            END,
                            last_effect_run = %s,
                            last_effect_ordinal = %s,
                            last_effect_disposition = %s,
                            last_effect_digest = %s
                        WHERE tenant_id = %s AND investigation_id = %s
                        """,
                        (
                            decision_effect.matched_evidence_sequence,
                            decision_effect.matched_evidence_sequence,
                            made_progress,
                            decision_effect.matched_evidence_sequence + inactivity_window,
                            decision_effect.working_state,
                            decision_effect.next_needed,
                            [str(item) for item in state_evidence_ids],
                            state_access,
                            made_progress,
                            made_progress,
                            made_progress,
                            decision_effect.matched_evidence_sequence,
                            str(semantic_run_id),
                            decision_effect.effect_ordinal,
                            decision_effect.disposition.value,
                            _decision_digest(decision_effect),
                            str(tenant_id),
                            decision_effect.investigation_id,
                        ),
                    )
                else:
                    cursor.execute(
                        """
                        UPDATE semantic_runs.investigations
                        SET status = %s,
                            last_matched_evidence_sequence = GREATEST(
                                last_matched_evidence_sequence, %s
                            ),
                            last_evaluated_evidence_sequence = GREATEST(
                                last_evaluated_evidence_sequence, %s
                            ),
                            state_evidence_ids = %s,
                            state_access_compartments = %s,
                            progress_count = progress_count + 1,
                            no_progress_count = 0,
                            last_progress_evidence_sequence = %s,
                            closed_by_run = %s,
                            closed_at = %s,
                            close_reason = %s,
                            close_durability = %s,
                            represented_by_proposition_id = %s,
                            last_effect_run = %s,
                            last_effect_ordinal = %s,
                            last_effect_disposition = %s,
                            last_effect_digest = %s
                        WHERE tenant_id = %s AND investigation_id = %s
                        """,
                        (
                            decision_effect.disposition.value,
                            decision_effect.matched_evidence_sequence,
                            decision_effect.matched_evidence_sequence,
                            [str(item) for item in state_evidence_ids],
                            state_access,
                            decision_effect.matched_evidence_sequence,
                            str(semantic_run_id),
                            self._clock.now(),
                            decision_effect.reason,
                            (
                                None
                                if decision_effect.durability is None
                                else decision_effect.durability.value
                            ),
                            (
                                None
                                if decision_effect.represented_by_proposition_id is None
                                else str(decision_effect.represented_by_proposition_id)
                            ),
                            str(semantic_run_id),
                            decision_effect.effect_ordinal,
                            decision_effect.disposition.value,
                            _decision_digest(decision_effect),
                            str(tenant_id),
                            decision_effect.investigation_id,
                        ),
                    )
                _append_disposition(
                    decision_effect.disposition,
                    decision_effect.investigation_id,
                    kept,
                    resolved,
                    rejected,
                )
                if (
                    decision_effect.disposition == InvestigationDisposition.RESOLVED
                    and decision_effect.durability is not None
                ):
                    settlements.append(
                        InvestigationSettlementReceipt(
                            investigation_id=decision_effect.investigation_id,
                            durability=decision_effect.durability,
                            represented_by_proposition_id=(
                                decision_effect.represented_by_proposition_id
                            ),
                        )
                    )
            cursor.execute(
                """
                SELECT count(*)
                FROM semantic_runs.investigations
                WHERE tenant_id = %s AND status = 'open'
                """,
                (str(tenant_id),),
            )
            count_row = cursor.fetchone()
            assert count_row is not None
            return InvestigationEffectReceipt(
                opened_investigation_ids=tuple(opened),
                # Reuse is an opening acknowledgement, not a second lifecycle effect.
                # An activated inquiry may also be carried/updated in this transaction.
                deduplicated_investigation_ids=tuple(
                    identifier
                    for identifier in dict.fromkeys(deduplicated)
                    if identifier not in {*kept, *resolved, *rejected}
                ),
                kept_open_investigation_ids=tuple(kept),
                resolved_investigation_ids=tuple(resolved),
                rejected_investigation_ids=tuple(rejected),
                expired_investigation_ids=expired_investigation_ids,
                open_investigation_backlog=int(count_row["count"]),
                settlements=tuple(settlements),
            )


def normalize_investigation_question(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def _decision_digest(effect: InvestigationDecisionEffect) -> str:
    return hashlib.sha256(effect.model_dump_json().encode()).hexdigest()


def _seed_rows(
    cursor: Any,
    tenant_id: TenantId,
    evidence_ids: tuple[EvidenceId, ...],
) -> tuple[dict[str, Any], ...]:
    cursor.execute(
        """
        SELECT evidence_id, evidence_sequence, access_compartments
        FROM evidence.items
        WHERE tenant_id = %s AND evidence_id = ANY(%s)
        ORDER BY evidence_sequence, evidence_id
        """,
        (str(tenant_id), [str(item) for item in evidence_ids]),
    )
    rows = tuple(cursor.fetchall())
    if len(rows) != len(evidence_ids):
        raise InvestigationStoreConflict("investigation Evidence belongs to another tenant")
    return rows


def _tenant_lock(cursor: Any, tenant_id: TenantId) -> None:
    cursor.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (str(tenant_id),))


def _investigation_id(tenant_id: TenantId, run_id: RunId, ordinal: int) -> str:
    digest = hashlib.sha256(f"{tenant_id}:{run_id}:{ordinal}".encode()).hexdigest()[:32]
    return f"inv_{digest}"


def _investigation_handle(
    tenant_id: TenantId,
    run_id: RunId,
    investigation_id: str,
) -> InvestigationHandle:
    digest = hashlib.sha256(
        f"{tenant_id}:{run_id}:investigation:{investigation_id}".encode()
    ).hexdigest()[:24]
    return InvestigationHandle(token=f"ih_{digest}")


def _terms(value: str) -> frozenset[str]:
    return frozenset(
        token
        for token in (item.casefold() for item in _WORD.findall(value))
        if len(token) >= 2 and token not in _STOP_WORDS
    )


def _resolution_terms(value: str) -> frozenset[str]:
    return _terms(value) - _GENERIC_RESOLUTION_WORDS


def _append_disposition(
    disposition: InvestigationDisposition,
    investigation_id: str,
    kept: list[str],
    resolved: list[str],
    rejected: list[str],
) -> None:
    {
        InvestigationDisposition.KEEP_OPEN: kept,
        InvestigationDisposition.RESOLVED: resolved,
        InvestigationDisposition.REJECTED: rejected,
    }[disposition].append(investigation_id)


def _lookup_item(row: dict[str, Any]) -> InvestigationLookupItem:
    return InvestigationLookupItem(
        investigation_id=row["investigation_id"],
        question=row["question"],
        resolution_need=row["resolution_need"],
        focus_object_ids=tuple(ObjectId(item) for item in row["focus_object_ids"]),
        access_compartments=tuple(sorted(set(row["access_compartments"]))),
    )


def _record_opening_admission(
    cursor: Any,
    tenant_id: TenantId,
    semantic_run_id: RunId,
    opening: InvestigationOpenEffect,
    digest: str,
    investigation_id: str,
    disposition: str,
) -> None:
    cursor.execute(
        """INSERT INTO semantic_runs.investigation_opening_admissions
           (tenant_id,semantic_run_id,effect_ordinal,effect_digest,investigation_id,disposition)
           VALUES (%s,%s,%s,%s,%s,%s)""",
        (
            str(tenant_id),
            str(semantic_run_id),
            opening.effect_ordinal,
            digest,
            investigation_id,
            disposition,
        ),
    )


def _question_inquiry_rows(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    evidence_cutoff_sequence: int,
    investigation_ids: tuple[str, ...],
) -> list[dict[str, Any]]:
    """The same current question-read predicate, shared by selection and exact replay."""
    cursor.execute(
        """SELECT question, materiality, resolution_need, working_state, next_needed,
                  focus_object_ids, investigation_id, last_evaluated_evidence_sequence,
                  state_evidence_ids, access_compartments, state_access_compartments,
                  input_evidence_ids, input_object_ids,
                  ARRAY(SELECT seed.evidence_id
                    FROM semantic_runs.investigation_seed_evidence seed
                    WHERE seed.tenant_id=investigations.tenant_id
                      AND seed.investigation_id=investigations.investigation_id
                    ORDER BY seed.evidence_id) AS seed_evidence_ids
           FROM semantic_runs.investigations
           WHERE tenant_id = %s AND status = 'open' AND frontier_contract_version = 2
             AND (access_compartments || state_access_compartments) <@ %s::text[]
             AND created_evidence_sequence <= %s
             AND last_evaluated_evidence_sequence <= %s
             AND (%s OR investigation_id=ANY(%s))
           ORDER BY last_evaluated_evidence_sequence DESC, investigation_id""",
        (
            str(tenant_id),
            sorted(principal.compartments),
            evidence_cutoff_sequence,
            evidence_cutoff_sequence,
            not investigation_ids,
            list(investigation_ids),
        ),
    )
    return cast(list[dict[str, Any]], cursor.fetchall())


def _inquiry_read_receipt(row: dict[str, Any]) -> InquiryReadReceipt:
    payload = {
        key: row[key]
        for key in (
            "question",
            "materiality",
            "resolution_need",
            "working_state",
            "next_needed",
            "focus_object_ids",
            "investigation_id",
            "last_evaluated_evidence_sequence",
            "state_evidence_ids",
            "seed_evidence_ids",
            "access_compartments",
            "state_access_compartments",
        )
    }
    # Empty defaults must not change immutable pre-provenance inquiry read digests.
    payload.update(
        {key: row[key] for key in ("input_evidence_ids", "input_object_ids") if row.get(key)}
    )
    return InquiryReadReceipt(
        investigation_id=row["investigation_id"],
        digest=hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest(),
        evidence_ids=_support_ids(row),
        object_ids=tuple(
            sorted(set(row["focus_object_ids"]) | set(row.get("input_object_ids", ())))
        ),
    )


def _support_ids(row: dict[str, Any]) -> tuple[EvidenceId, ...]:
    return tuple(
        EvidenceId(value)
        for value in sorted(
            set(row["state_evidence_ids"])
            | set(row["seed_evidence_ids"])
            | set(row.get("input_evidence_ids", ()))
        )
    )


def _input_objects_visible(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext | None,
    object_ids: tuple[ObjectId, ...],
    snapshot: RetrievalSnapshot | None,
) -> bool:
    if not object_ids:
        return True
    if principal is None or principal.tenant_id != tenant_id:
        return False
    return set(
        visible_identity_representatives(
            cursor,
            tenant_id,
            principal,
            object_ids,
            None if snapshot is None else snapshot.object_cutoff_version,
        )
    ) == set(object_ids)


def _row_inputs_visible(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    row: dict[str, Any],
    snapshot: RetrievalSnapshot | None,
) -> bool:
    return _support_visible(cursor, tenant_id, principal, _support_ids(row), snapshot) and (
        _input_objects_visible(
            cursor, tenant_id, principal, tuple(row.get("input_object_ids", ())), snapshot
        )
    )


def _visible_inquiry_rows(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    rows: list[dict[str, Any]],
    snapshot: RetrievalSnapshot | None,
    *,
    include_focus: bool = False,
    require_focus: bool = False,
) -> list[dict[str, Any]]:
    """Authorize a fresh read's union once, retaining each inquiry's complete input scope.

    A private or missing input hides only its own rows. The sets live for this read only;
    later lookup pages, validation, publication and recovery still authorize independently.
    Current projections additionally require visible focus Objects, as before.
    """
    if not rows:
        return []
    support = [_support_ids(row) for row in rows]
    evidence_ids = tuple(sorted({identifier for ids in support for identifier in ids}))
    visible_evidence = (
        _visible_evidence_ids(cursor, tenant_id, principal, evidence_ids)
        if snapshot is None
        else _visible_evidence_ids_now_and_at(cursor, tenant_id, principal, evidence_ids, snapshot)
    )
    objects = [
        set(row.get("input_object_ids", ()))
        | (set(row["focus_object_ids"]) if include_focus else set())
        for row in rows
    ]
    object_ids = tuple(
        sorted(
            {
                ObjectId(value)
                for row, ids in zip(rows, objects, strict=True)
                for value in (ids | (set(row["focus_object_ids"]) if require_focus else set()))
            }
        )
    )
    visible_objects = visible_identity_representatives(
        cursor,
        tenant_id,
        principal,
        object_ids,
        None if snapshot is None else snapshot.object_cutoff_version,
    )
    return [
        row
        for row, evidence, identities in zip(rows, support, objects, strict=True)
        if set(evidence) <= visible_evidence
        and identities <= visible_objects.keys()
        and (not require_focus or bool(set(row["focus_object_ids"]) & visible_objects.keys()))
    ]


def _support_visible(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    evidence_ids: tuple[EvidenceId, ...],
    snapshot: RetrievalSnapshot | None,
) -> bool:
    return _current_evidence_visible(cursor, tenant_id, principal, evidence_ids) and (
        snapshot is None
        or _evidence_visible_at_snapshot(cursor, tenant_id, principal, snapshot, evidence_ids)
    )


def _writer_support_visible(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext | None,
    evidence_ids: tuple[EvidenceId, ...],
    snapshot: RetrievalSnapshot | None,
) -> bool:
    if principal is not None:
        return principal.tenant_id == tenant_id and _support_visible(
            cursor, tenant_id, principal, evidence_ids, snapshot
        )
    # Old direct fixture writers carried no Principal. Preserve only their nondocument
    # behavior; document entitlements cannot be inferred from compartment labels.
    cursor.execute(
        "SELECT 1 FROM evidence.document_revision_sections "
        "WHERE tenant_id=%s AND evidence_id=ANY(%s) LIMIT 1",
        (str(tenant_id), list(evidence_ids)),
    )
    return cursor.fetchone() is None


def _inquiry_writer_visible(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext | None,
    investigation_id: str,
    snapshot: RetrievalSnapshot | None,
) -> bool:
    return _inquiry_writers_visible(cursor, tenant_id, principal, (investigation_id,), snapshot)


def _inquiry_writers_visible(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext | None,
    investigation_ids: tuple[str, ...],
    snapshot: RetrievalSnapshot | None,
    *,
    checked_inputs: set[str] | None = None,
) -> bool:
    """Authorize all saved inquiry inputs with one union of their required support."""
    identifiers = set(investigation_ids)
    if not identifiers:
        return True
    cursor.execute(
        """SELECT investigation_id, state_evidence_ids,
           access_compartments, state_access_compartments,
           input_evidence_ids, input_object_ids,
           ARRAY(SELECT seed.evidence_id FROM semantic_runs.investigation_seed_evidence seed
             WHERE seed.tenant_id=inquiry.tenant_id
               AND seed.investigation_id=inquiry.investigation_id) AS seed_evidence_ids
           FROM semantic_runs.investigations inquiry
           WHERE tenant_id=%s AND investigation_id=ANY(%s)""",
        (str(tenant_id), sorted(identifiers)),
    )
    rows = cursor.fetchall()
    if {row["investigation_id"] for row in rows} != identifiers or (
        principal is not None
        and any(
            not set((*row["access_compartments"], *row["state_access_compartments"]))
            <= principal.compartments
            for row in rows
        )
    ):
        return False
    evidence_ids = tuple(sorted({identifier for row in rows for identifier in _support_ids(row)}))
    object_ids = tuple(
        sorted({ObjectId(value) for row in rows for value in row["input_object_ids"]})
    )
    if checked_inputs is None:
        return _writer_support_visible(
            cursor, tenant_id, principal, evidence_ids, snapshot
        ) and _input_objects_visible(cursor, tenant_id, principal, object_ids, snapshot)
    # Inquiry rows and their current compartments are always read above. Only the
    # same support/identity predicates share an existing uninterrupted read boundary.
    scope = hashlib.sha256(
        json.dumps(
            [
                str(tenant_id),
                principal.model_dump(mode="json") if principal is not None else None,
                snapshot.model_dump(mode="json") if snapshot is not None else None,
            ],
            sort_keys=True,
        ).encode()
    ).hexdigest()
    evidence_keys = {i: f"inquiry-evidence:{scope}:{i}" for i in evidence_ids}
    object_keys = {i: f"inquiry-object:{scope}:{i}" for i in object_ids}
    pending_evidence = tuple(i for i, key in evidence_keys.items() if key not in checked_inputs)
    pending_objects = tuple(i for i, key in object_keys.items() if key not in checked_inputs)
    if pending_evidence and not _writer_support_visible(
        cursor, tenant_id, principal, pending_evidence, snapshot
    ):
        return False
    if pending_objects and not _input_objects_visible(
        cursor, tenant_id, principal, pending_objects, snapshot
    ):
        return False
    checked_inputs.update((*evidence_keys.values(), *object_keys.values()))
    return True
