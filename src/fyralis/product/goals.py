"""Read-only Goal Index and Focus projections for the product boundary."""

import asyncio
import base64
import hashlib
import json
from collections.abc import Awaitable, Callable, Mapping
from contextlib import suppress
from typing import Any, Literal, Protocol, cast
from urllib.parse import parse_qs
from uuid import uuid4

from psycopg import Connection
from pydantic import Field, SecretStr, ValidationError

from fyralis.answering import (
    GoalNextDenied,
    GoalNextRun,
    GroundedAnswer,
    PostgresGoalGapStore,
    PostgresGoalNextStore,
    QuestionNotAnswered,
    QuestionRequest,
    SavedGoalSelection,
    gap_principal_digest,
)
from fyralis.app import (
    STAFF_COLLECTIONS_SOURCE,
    STAFF_WORKFLOW_RECORD_SOURCE,
    AnalyticsNotFound,
    AnalyticsPreferences,
    AnalyticsResult,
    AnalyticsService,
    AuthorityBindingHttpApp,
    CompanyWorkInstallation,
    DecisionHttpApp,
    DelegationHttpApp,
    GoalApiHttpApp,
    GoalGapConditionRead,
    GoalGapDenied,
    GoalGapRead,
    GoalGraphHttpApp,
    GoalGraphService,
    GoalHostPolicy,
    GoalWithGap,
    InvoiceAnswerReader,
    PersonGoalHttpApp,
    PreferenceFinding,
    PresetSource,
    RuntimeApplication,
    ScenarioHttpApp,
    StaffCaseService,
    UploadRequest,
    next_inputs,
    release_inputs,
    unique_inputs,
)
from fyralis.evidence import Evidence, EvidenceLedger
from fyralis.foundation import (
    Contract,
    EvidenceId,
    HandleKind,
    ObjectId,
    PrincipalContext,
    RunHandle,
    RunId,
)
from fyralis.product.analytics_context import AnalyticsAccess, AnalyticsAskContext, AnalyticsDomain
from fyralis.product.artifacts import ProductArtifactHttpApp
from fyralis.product.ask import ProductAskHttpApp
from fyralis.product.availability import product_availability
from fyralis.product.changes import ProductChangeReader
from fyralis.product.demonstrations import ProductDemonstrationHttpApp
from fyralis.product.feedback import ProductFeedbackHttpApp
from fyralis.product.goal_work import ProductGoalWorkHttpApp
from fyralis.product.invoices import InvoiceAccess
from fyralis.product.session import BrowserIdentity, ProductBrowserSessionApp
from fyralis.product.work import ProductWorkHttpApp
from fyralis.product.workflow_workspace_analytics import WorkflowAnalyticsScope
from fyralis.retrieval import PostgresRetrieval, RetrievalSnapshot, make_run_handle
from fyralis.semantic_loop import (
    GoalGraphSnapshot,
    GoalNextAction,
    GoalNextAnswer,
    GoalNextGoal,
    GoalStoreConflict,
    GoalVersion,
    ObjectLocalStateConflict,
    ObjectLocalStateRecord,
    PostgresGoalStore,
    PostgresInvestigationStore,
    PostgresObjectLocalStateStore,
    SavedGoalContext,
    SavedGoalRecord,
)
from fyralis.tools import ArtifactRef


class ProductGoalSummary(Contract):
    superseded_by_goal_id: str | None = None
    goal_id: str
    version_id: str
    owner_object_id: ObjectId
    desired_state: str
    standing: str
    status: str
    close_reason: str | None = None
    grounded_object_ids: tuple[ObjectId, ...]
    contextual_object_ids: tuple[ObjectId, ...] = ()
    source_evidence_ids: tuple[str, ...] = ()
    updated_at: str
    last_supported_at: str | None = None
    creation_method: Literal["automatically_extracted", "externally_declared"]
    presentation_condition: Literal["achieved", "unknown"]


class ProductGoalAttention(Contract):
    goal_id: str
    source: Literal["pinned", "fyralis"]
    reason: str


class ProductGoalPreference(Contract):
    goal_id: str
    pinned: bool


class ProductMaterialChange(Contract):
    change_id: str
    goal_id: str
    summary: str
    occurred_at: str
    unread: bool


class ProductGoalImpact(Contract):
    """An update's explicit basis in current, authorized Goal completion checks."""

    goal_id: str
    goal_version_id: str
    goal_title: str
    assessment_id: str
    conditions: tuple[GoalGapConditionRead, ...]


class ProductStateChange(Contract):
    """An authorized recorded State revision, without an importance judgment."""

    change_id: str
    object_id: ObjectId
    object_name: str
    previous_statement: str | None
    current_statement: str
    occurred_at: str
    evidence_ids: tuple[str, ...]
    goal_impacts: tuple[ProductGoalImpact, ...] = ()


class ProductEvidenceSource(Contract):
    evidence_id: str
    content: str
    kind: str
    source_locator: str
    source_item_key: str
    source_created_at: str | None
    recorded_at: str
    source_updated_at: str | None = None
    artifact: ArtifactRef | None = Field(default=None, exclude_if=lambda value: value is None)

    @classmethod
    def from_evidence(cls, record: Evidence) -> "ProductEvidenceSource":
        source = record.candidate
        return cls(
            evidence_id=str(record.evidence_id),
            content=source.content,
            kind=source.kind.value,
            source_locator=source.source_locator,
            source_item_key=source.source_item_key,
            source_created_at=source.source_created_at.isoformat()
            if source.source_created_at
            else None,
            recorded_at=record.recorded_at.isoformat(),
            source_updated_at=source.source_updated_at.isoformat()
            if source.source_updated_at
            else None,
        )


class ProductCapability(Contract):
    object_id: ObjectId
    statement: str
    strength: str
    confidence: str
    evidence_ids: tuple[str, ...]


class ProductGoalIndex(Contract):
    snapshot: RetrievalSnapshot
    publication_sequence: int
    goals: tuple[ProductGoalSummary, ...]
    next_cursor: str | None = None


class ProductWorkstreamEvolution(Contract):
    event_id: str
    kind: Literal["observed_work", "work_state_changed", "goal_adopted", "goal_revised"]
    summary: str
    occurred_at: str
    evidence_ids: tuple[str, ...]


class ProductGoalWorkstream(Contract):
    workstream_id: str
    goal_id: str
    title: str
    actor_object_ids: tuple[str, ...]
    summary: str
    status: Literal["moving", "blocked", "waiting", "complete", "unknown"]
    target_condition_ids: tuple[str, ...]
    evolution_available: bool = False
    evolution: tuple[ProductWorkstreamEvolution, ...] = ()


class ProductGoalConditionCoverage(Contract):
    gap_condition_id: str
    label: str
    coverage: Literal["covered", "partially_covered", "uncovered", "unknown"]
    workstream_ids: tuple[str, ...]
    blocker_summary: str | None = None


class ProductTrajectoryState(Contract):
    object_id: ObjectId
    object_name: str
    state_version: int
    summary: str
    recorded_at: str
    evidence_ids: tuple[str, ...]


class ProductGoalTrajectory(Contract):
    started_at: str
    baseline_status: Literal["available", "partial", "unavailable"]
    start_states: tuple[ProductTrajectoryState, ...]
    current_states: tuple[ProductTrajectoryState, ...]


class ProductGoalCompletion(Contract):
    reason: str
    recorded_at: str
    evidence_ids: tuple[str, ...]


class ProductGoalFocus(Contract):
    decision_updates: tuple[dict[str, Any], ...] = ()
    connections: tuple[dict[str, Any], ...] = ()
    snapshot: RetrievalSnapshot
    goal: ProductGoalSummary
    gap: GoalGapRead
    history: tuple[ProductGoalSummary, ...]
    graph: GoalGraphSnapshot
    latest_next: GoalNextRun | None = None
    workstreams: tuple[ProductGoalWorkstream, ...] = ()
    execution_coverage: tuple[ProductGoalConditionCoverage, ...] = ()
    trajectory: ProductGoalTrajectory | None = None
    related_goals: tuple[ProductGoalSummary, ...] = ()
    completion: ProductGoalCompletion | None = None


class ProductGoalReviewItem(Contract):
    goal: ProductGoalSummary
    gap: GoalGapRead


class ProductGoalReviewQueue(Contract):
    snapshot: RetrievalSnapshot
    publication_sequence: int
    items: tuple[ProductGoalReviewItem, ...]
    next_cursor: str | None = None


class ProductGoalGap(Contract):
    goal_id: str
    gap: GoalGapRead


class ProductGoalRelevance(Contract):
    kind: Literal["owner", "participant", "dependency", "outcome", "intervention", "contribution"]
    related_goal_id: str | None = None
    relation_type: str | None = None
    rationale: str | None = None


class ProductPersonalGoal(Contract):
    decision_updates: tuple[dict[str, Any], ...] = ()
    goal: ProductGoalSummary
    recorded_reason: str
    relevance: tuple[ProductGoalRelevance, ...]
    gap: GoalGapRead
    latest_next: GoalNextRun | None = None


class ProductPersonalCore(Contract):
    person_name: str
    snapshot: RetrievalSnapshot
    publication_sequence: int
    items: tuple[ProductPersonalGoal, ...]
    graph: GoalGraphSnapshot
    coverage: str
    assessment_coverage: dict[str, Any] = Field(default_factory=dict, exclude_if=lambda v: not v)
    assessment_coverage_available: bool = True


class ProductCompanyContext(Contract):
    """An explicit bounded page of authorized context entries, separate from cheap cards."""

    snapshot: RetrievalSnapshot
    goal_id: str | None = None
    goal_version_id: str | None = None
    state_changes: tuple[ProductStateChange, ...]
    capabilities: tuple[ProductCapability, ...]
    trajectory: ProductGoalTrajectory | None = None
    next_cursor: str | None = None
    complete: bool


class ProductCompanyProjection(Contract):
    """Current Goal and review surfaces; semantic Attention is intentionally separate."""

    company_name: str
    decision_updates: tuple[dict[str, Any], ...] = ()
    goal_index: ProductGoalIndex
    review_queue: ProductGoalReviewQueue
    graph: GoalGraphSnapshot
    attention: tuple[ProductGoalAttention, ...]
    material_changes: tuple[ProductMaterialChange, ...]
    capabilities: tuple[ProductCapability, ...]
    state_changes: tuple[ProductStateChange, ...] = ()
    goal_gaps: tuple[ProductGoalGap, ...] = ()


GoalReadAuthorizer = Callable[[PrincipalContext, GoalVersion], bool]


class _GoalGaps(Protocol):
    def read_saved_answer(
        self,
        principal: PrincipalContext,
        goal_id: str,
        *,
        snapshot: RetrievalSnapshot | None = None,
        publication_sequence: int | None = None,
        selection: SavedGoalSelection | None = None,
    ) -> GoalWithGap: ...

    def read_goal(self, principal: PrincipalContext, goal_id: str) -> GoalVersion: ...

    def select_goal(
        self,
        principal: PrincipalContext,
        goal_id: str,
        *,
        snapshot: RetrievalSnapshot | None = None,
    ) -> tuple[GoalVersion, int]: ...

    def get(
        self,
        principal: PrincipalContext,
        goal_id: str,
        *,
        snapshot: RetrievalSnapshot | None = None,
        publication_sequence: int | None = None,
        include_connections: bool = True,
        require_current: bool = False,
    ) -> Any: ...

    def read_page(
        self,
        principal: PrincipalContext,
        goal_ids: tuple[str, ...],
        *,
        snapshot: RetrievalSnapshot | None = None,
        publication_sequence: int | None = None,
    ) -> dict[str, GoalWithGap]: ...


class _GoalNext(Protocol):
    def read(self, principal: PrincipalContext, goal_id: str, run_id: str) -> GoalNextRun: ...


def _saved_judgment_text(answer: GroundedAnswer) -> str:
    """Keep the complete authorized decision alongside its explanatory prose."""
    parts = [answer.rendered_text]
    for name in ("goal_gap", "goal_next"):
        judgment = getattr(answer, name)
        if judgment is not None:
            parts.append(f"Saved {name} (derived judgment): " + judgment.model_dump_json())
    return "\n".join(parts)


def _saved_next_summary(nxt: GoalNextAnswer) -> dict[str, Any]:
    item = nxt.recommendation
    if item is None:
        text = (
            "No next step was recommended."
            if nxt.status == "no_next"
            else "The saved context was insufficient to recommend a next step."
        )
    else:
        field = {"question": "question", "action": "statement", "goal": "desired_state"}[item.type]
        text = f"Saved next {item.type}: {getattr(item, field)}\n{item.rationale}"
    return {"text": text, "factual": False, "citations": []}


class ProductGoalService:
    """Product reads keep authorization and snapshot selection in the application boundary."""

    def __init__(
        self,
        *,
        retrieval: PostgresRetrieval,
        goals: PostgresGoalStore,
        gaps: _GoalGaps,
        goal_next: _GoalNext,
        graph: GoalGraphService,
        object_states: PostgresObjectLocalStateStore,
        connect: Callable[[], Connection[Any]],
        authorizer: GoalReadAuthorizer,
        decision_reader: Callable[[PrincipalContext, str], tuple[dict[str, Any], ...]]
        | None = None,
    ) -> None:
        (
            self._retrieval,
            self._goals,
            self._gaps,
            self._goal_next,
            self._graph,
            self._states,
            self._connect,
            self._authorizer,
        ) = (
            retrieval,
            goals,
            gaps,
            goal_next,
            graph,
            object_states,
            connect,
            authorizer,
        )
        self._evidence = EvidenceLedger(connect)
        self._inquiries = PostgresInvestigationStore(connect)
        self._changes = ProductChangeReader(connect)
        self._decision_reader = decision_reader

    def _decision_updates(
        self, principal: PrincipalContext, goal_id: str
    ) -> tuple[dict[str, Any], ...]:
        if self._decision_reader is None:
            return ()
        return tuple(
            {"goal_id": goal_id, **item} for item in self._decision_reader(principal, goal_id)
        )

    def _decision_candidates(
        self, principal: PrincipalContext, goal_ids: tuple[str, ...]
    ) -> set[str]:
        if self._decision_reader is None or not goal_ids:
            return set()
        # Discovery only: each matching result still passes the native authorized reader.
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT related_goal_ids FROM semantic_runs.decision_versions "
                "WHERE tenant_id=%s AND decision_status='committed' "
                "AND related_goal_ids && %s::text[]",
                (str(principal.tenant_id), list(goal_ids)),
            ).fetchall()
        return {value for row in rows for value in row[0]} & set(goal_ids)

    def change_sequence(self, principal: PrincipalContext) -> str:
        return self._changes.sequence(principal)

    def ask_attention(
        self,
        principal: PrincipalContext,
        person: ObjectId | None,
        *,
        owner_object_ids: frozenset[ObjectId],
        rank_reader: Callable[..., Any] | None = None,
        waiting_reader: Callable[[PrincipalContext, ObjectId], Any] | None = None,
    ) -> dict[str, Any]:
        if person is None:
            return {
                "type": "goal_attention",
                "goal_ids": [],
                "emphasis_goal_ids": [],
                "goals": [],
                "complete": False,
                "next_cursor": None,
                "coverage": "A personal identity is not configured for this session.",
            }
        core = self.personal_projection(principal, person, owner_object_ids=owner_object_ids)
        ranked = None
        if rank_reader is not None:
            with suppress(PermissionError):
                ranked = rank_reader(principal, person)
        cards = {
            card["goal_id"]: card
            for card in (ranked or {}).get("cards", ())
            if (ranked or {}).get("freshness") == "current" and card.get("person_id") == str(person)
        }
        ids: list[str] = []
        reasons: list[dict[str, Any]] = []
        for item in core.items:
            if (
                item.goal.status != "active"
                or item.gap.freshness != "current"
                or item.gap.goal_version_id != item.goal.version_id
            ):
                continue
            interventions = [
                intervention
                for condition in item.gap.conditions
                if condition.status != "satisfied"
                for intervention in condition.interventions
                if intervention.person_id == str(person)
            ]
            card = cards.get(item.goal.goal_id, {})
            personal_next = (
                item.goal.standing == "declared"
                and card.get("goal_version_id") == item.goal.version_id
                and card.get("next_move")
                and card.get("next_support")
                and not (item.latest_next and item.latest_next.acceptance)
            )
            if not interventions and not personal_next:
                continue
            ids.append(item.goal.goal_id)
            reasons.append(
                {
                    "goal_id": item.goal.goal_id,
                    "reasons": [i.reason for i in interventions] or [card["next_reason"]],
                }
            )
        if waiting_reader is not None:
            waiting = waiting_reader(principal, person)
            for request in waiting.items:
                for goal_id in request.blocking_goal_ids:
                    if not self._goal_is_visible(
                        principal, goal_id, owner_object_ids=owner_object_ids
                    ):
                        continue
                    reason = next((item for item in reasons if item["goal_id"] == goal_id), None)
                    if reason is not None:
                        reason["reasons"].append(request.why)
                    else:
                        ids.append(goal_id)
                        reasons.append({"goal_id": goal_id, "reasons": [request.why]})
        titles = {
            item.goal.goal_id: (
                item.gap.brief.title if item.gap.brief is not None else item.goal.desired_state
            )
            for item in core.items
            if item.goal.goal_id in ids
        }
        remaining = tuple(goal_id for goal_id in ids if goal_id not in titles)
        for start in range(0, len(remaining), 32):
            selected = self._goals.load(
                principal.tenant_id,
                principal,
                core.snapshot,
                goal_ids=remaining[start : start + 32],
            ).goals
            titles.update(
                {
                    goal.goal_id: goal.desired_state
                    for goal in selected
                    if goal.owner_object_id in owner_object_ids
                    and self._authorizer(principal, goal)
                }
            )
        return {
            "type": "goal_attention",
            "goal_ids": ids,
            "emphasis_goal_ids": [],
            "goals": [
                {"goal_id": goal_id, "title": titles[goal_id]}
                for goal_id in ids
                if goal_id in titles
            ],
            "reasons": reasons,
            "complete": False,
            "next_cursor": None,
            "coverage": core.coverage,
            "assessment_coverage_available": core.assessment_coverage_available,
        }

    def ask_changes(
        self,
        principal: PrincipalContext,
        goal_id: str | None,
        *,
        owner_object_ids: frozenset[ObjectId],
        company_name: str,
    ) -> dict[str, Any]:
        if goal_id is not None:
            snapshot = self._bootstrap(principal)
            selected = self._goals.load(
                principal.tenant_id, principal, snapshot, goal_ids=(goal_id,)
            )
            if (
                len(selected.goals) != 1
                or selected.goals[0].owner_object_id not in owner_object_ids
                or not self._authorizer(principal, selected.goals[0])
            ):
                raise GoalGapDenied("Product Goal is absent or inaccessible")
            history = self._goals.history(
                principal.tenant_id,
                principal,
                snapshot,
                goal_id=goal_id,
                publication_sequence=selected.publication_sequence,
            )
            return {
                "type": "model_diff",
                "changes": [
                    {
                        "change_id": "goal:" + item.version_id,
                        "goal_id": goal_id,
                        "summary": item.desired_state,
                        "occurred_at": item.created_at.isoformat(),
                        "unread": False,
                    }
                    for item in history
                ],
                "complete": len(history) == selected.goals[0].version,
                "next_cursor": None,
                "coverage": "Up to 32 authorized Goal record revisions for the selected goal.",
            }
        projection = self.company_projection(
            principal,
            owner_object_ids=owner_object_ids,
            company_name=company_name,
            include_state=False,
        )
        return {
            "type": "model_diff",
            "changes": [item.model_dump(mode="json") for item in projection.material_changes],
            "complete": projection.goal_index.next_cursor is None,
            "next_cursor": projection.goal_index.next_cursor,
            "coverage": (
                "Goal record changes in this bounded catalog page; "
                "company State changes are available in Updates."
            ),
        }

    def evidence(
        self, principal: PrincipalContext, evidence_id: str, *, workflow_only: bool = False
    ) -> ProductEvidenceSource | None:
        record = self._evidence.get(principal.tenant_id, EvidenceId(evidence_id), principal)
        if record is None or (
            workflow_only
            and record.candidate.source_instance_id
            not in {STAFF_COLLECTIONS_SOURCE, STAFF_WORKFLOW_RECORD_SOURCE}
        ):
            return None
        return ProductEvidenceSource.from_evidence(record)

    def index(
        self,
        principal: PrincipalContext,
        *,
        owner_object_ids: frozenset[ObjectId],
        cursor: str | None = None,
        limit: int = 20,
        query: str = "",
        status: str | None = None,
        standing: str | None = None,
        pinned: bool | None = None,
    ) -> ProductGoalIndex:
        if not owner_object_ids:
            raise GoalGapDenied("Product Goal reading is not configured")
        filters = self._catalog_filters(query, status, standing, pinned)
        snapshot, publication_sequence, after_goal_id = self._index_cursor(
            principal, cursor, filters=filters
        )
        page = self._goals.load_page(
            principal.tenant_id,
            principal,
            snapshot,
            owner_object_ids=tuple(sorted(owner_object_ids, key=str)),
            publication_sequence=publication_sequence,
            after_goal_id=after_goal_id,
            limit=limit,
            query=query.strip(),
            status=status,
            standing=standing,
            pinned=pinned,
        )
        visible = tuple(goal for goal in page.snapshot.goals if self._authorizer(principal, goal))
        creation_methods = self._creation_methods(
            principal, tuple(goal.goal_id for goal in visible)
        )
        source_dates = self._source_observed_dates(principal, visible)
        return ProductGoalIndex(
            snapshot=snapshot,
            publication_sequence=page.snapshot.publication_sequence,
            goals=tuple(
                self._summary(
                    goal, creation_methods[goal.goal_id], source_dates.get(goal.version_id)
                )
                for goal in visible
            ),
            next_cursor=(
                None
                if page.next_goal_id is None
                else self._encode_cursor(
                    snapshot,
                    page.snapshot.publication_sequence,
                    page.next_goal_id,
                    filters=filters,
                )
            ),
        )

    @staticmethod
    def _uses_saved_goal_context(request: QuestionRequest) -> bool:
        return (
            request.config.product_question
            and request.config.prompt_version.startswith(
                ("product-ask-v34-", "product-ask-v35-", "product-ask-v36-", "product-ask-v37-")
            )
            and request.goal_id is not None
            # An explicit State choice is an existing exact-record read, not a
            # request to synthesize over the saved Goal assessment.
            and not request.state_candidate_version_ids
            and request.message_assignment is None
        )

    def select_question_goal(self, request: QuestionRequest) -> QuestionRequest:
        """Pin the authorized Goal and saved record IDs without loading their evidence."""
        if not self._uses_saved_goal_context(request) or request.goal_id is None:
            return request
        goal, publication = self._gaps.select_goal(
            request.principal, request.goal_id, snapshot=request.snapshot
        )
        if not self._authorizer(request.principal, goal):
            raise GoalGapDenied("Goal is inaccessible")
        if request.message_goal_version_id not in (None, goal.version_id):
            # Ordinary Ask can still answer about a past selection. The native report
            # command retains the submitted version for its explicit correction flow.
            return request
        view = PostgresGoalGapStore(self._connect).get_view(request.principal, goal.version_id)
        assessment_id = view.latest_assessment_id if view is not None else None
        next_run_id = self._latest_next_id(
            request.principal, goal.goal_id, goal.version_id, assessment_id, released_only=True
        )
        return QuestionRequest.model_validate_json(
            request.model_copy(
                update={
                    "goal_publication_sequence": publication,
                    "goal_saved_selection": SavedGoalSelection(
                        assessment_id=assessment_id,
                        next_run_id=next_run_id,
                    ),
                }
            ).model_dump_json()
        )

    def enrich_question(self, request: QuestionRequest) -> QuestionRequest:
        """Authorize selected saved judgments and their complete input closure for Ask."""
        if not self._uses_saved_goal_context(request) or request.goal_id is None:
            return request
        if request.goal_saved_context is not None:
            if request.goal_saved_context.goal_id != request.goal_id:
                raise GoalGapDenied("Saved context belongs to another selected Goal")
            return request
        selection = request.goal_saved_selection
        current = self._gaps.read_saved_answer(
            request.principal,
            request.goal_id,
            snapshot=request.snapshot,
            publication_sequence=request.goal_publication_sequence,
            **({"selection": selection} if selection is not None else {}),
        )
        if not self._authorizer(request.principal, current.goal):
            raise GoalGapDenied("Goal is inaccessible")
        if (
            request.message_goal_version_id is not None
            and request.message_goal_version_id != current.goal.version_id
        ):
            # The message still refers to the founder's original version. Do not
            # relabel it or attach a different version's saved assessment. Ordinary
            # authorized Ask can answer; report admission separately returns the
            # existing needs-review receipt for explicit correction.
            return request
        records = []
        dependencies = list(request.goal_feedback_inputs)
        originals = list(request.context_evidence_ids)
        gap = current.current_gap
        if gap.answer is not None and gap.assessment_id is not None:
            assessment = PostgresGoalGapStore(self._connect).get_assessment(
                request.principal, gap.assessment_id
            )
            if (
                assessment is None
                or assessment.goal_id != request.goal_id
                or assessment.goal_version_id != current.goal.version_id
                or assessment.released.answer != gap.answer
            ):
                raise GoalGapDenied("Authorized saved assessment no longer matches its receipt")
            records.append(
                SavedGoalRecord(
                    kind="assessment",
                    record_id=gap.assessment_id,
                    freshness=cast(Literal["current", "stale", "historical"], gap.freshness),
                    text=_saved_judgment_text(gap.answer),
                )
            )
            dependencies.extend(release_inputs(assessment.released))
            originals.extend(c.evidence_id for s in gap.answer.segments for c in s.citations)
            latest = (
                self._latest_next(request.principal, request.goal_id, gap)
                if selection is None
                else self._read_next(request.principal, request.goal_id, selection.next_run_id)
            )
            if (
                latest is not None
                and latest.answer is not None
                and latest.freshness != "unavailable"
            ):
                store = PostgresGoalNextStore(self._connect)
                row = store.get(request.principal, run_id=latest.run_id)
                result = None if row is None or row["released"] is None else store.released(row)
                if (
                    result is None
                    or result.frozen.gap.goal_id != request.goal_id
                    or result.frozen.command.expected_goal_version_id != current.goal.version_id
                    or result.frozen.gap.assessment_id != gap.assessment_id
                    or result.released.answer != latest.answer
                ):
                    raise GoalGapDenied("Authorized saved Next no longer matches its receipt")
                records.append(
                    SavedGoalRecord(
                        kind="next",
                        record_id=latest.run_id,
                        freshness=latest.freshness,
                        text=_saved_judgment_text(latest.answer),
                    )
                )
                dependencies.extend(next_inputs(result))
                originals.extend(c.evidence_id for s in latest.answer.segments for c in s.citations)
        supplied = {record.kind for record in records}
        kinds: tuple[Literal["assessment", "next"], ...] = ("assessment", "next")
        return QuestionRequest.model_validate_json(
            request.model_copy(
                update={
                    "goal_saved_selection": None,
                    "goal_saved_context": SavedGoalContext(
                        goal_id=current.goal.goal_id,
                        goal_version_id=current.goal.version_id,
                        records=tuple(records),
                        not_supplied=tuple(kind for kind in kinds if kind not in supplied),
                    ),
                    "goal_feedback_inputs": unique_inputs(tuple(dependencies)),
                    "context_evidence_ids": tuple(dict.fromkeys(originals)),
                }
            ).model_dump_json()
        )

    def ask_saved(
        self, principal: PrincipalContext, goal_id: str | None, kind: str
    ) -> dict[str, Any]:
        try:
            return self._ask_saved(principal, goal_id, kind)
        except GoalGapDenied as error:
            raise PermissionError("Saved Goal record is inaccessible") from error

    def _ask_saved(
        self, principal: PrincipalContext, goal_id: str | None, kind: str
    ) -> dict[str, Any]:
        """Small existing-record reads, without graph/workstream expansion or inference."""
        if kind == "inquiries":
            snapshot = self._bootstrap(principal)
            focus: tuple[ObjectId, ...] = ()
            if goal_id is not None:
                goals = self._goals.load(
                    principal.tenant_id, principal, snapshot, goal_ids=(goal_id,)
                ).goals
                if len(goals) != 1 or not self._authorizer(principal, goals[0]):
                    raise GoalGapDenied("Goal is inaccessible")
                focus = (goals[0].owner_object_id, *goals[0].grounded_object_ids)
            page = self._inquiries.search_open(
                principal.tenant_id,
                principal,
                "",
                "",
                focus,
                evidence_cutoff_sequence=snapshot.evidence_cutoff_sequence,
                limit=20,
                snapshot=snapshot,
            )
            texts = [
                "Recorded open inquiry: " + item.question + " Needed: " + item.resolution_need
                for item in page.items
            ]
            note = (
                f"Showing {len(page.items)} of {page.total} visible company-wide recorded "
                "inquiries, with selected Goal topics prioritized when provided. "
                "These are unanswered questions, not facts or exhaustive unknowns."
            )
            return {
                "answer": "\n".join([*texts, note]),
                "coverage_statement": note,
                "segments": [
                    {"text": text, "factual": False, "citations": []}
                    for text in (texts or ["No visible open inquiry is recorded."])
                ],
            }
        if goal_id is None:
            raise GoalGapDenied("A saved Goal read requires a selected Goal")
        if kind == "goal":
            snapshot = self._bootstrap(principal)
            goals = self._goals.load(
                principal.tenant_id, principal, snapshot, goal_ids=(goal_id,)
            ).goals
            if len(goals) != 1 or not self._authorizer(principal, goals[0]):
                raise GoalGapDenied("Goal is inaccessible")
            goal = goals[0]
            text = (
                "Recorded Goal intent: "
                + goal.desired_state
                + ". Recorded status: "
                + goal.status
                + ". Intent and status do not establish completion."
            )
            return {
                "answer": text,
                "segments": [{"text": text, "factual": False, "citations": []}],
                "coverage_statement": (
                    "Current authorized Goal record; no progress assessment was generated."
                ),
            }
        current = self._gaps.get(principal, goal_id, include_connections=False)
        if not self._authorizer(principal, current.goal):
            raise GoalGapDenied("Goal is inaccessible")
        record = (
            current.current_gap
            if kind == "gap"
            else self._latest_next(principal, goal_id, current.current_gap)
        )
        answer = None if record is None else record.answer
        freshness = "unavailable" if record is None else record.freshness
        label = "assessment" if kind == "gap" else "next step"
        note = (
            f"Saved {label}: {freshness}. Reading the existing record; "
            "no new assessment or recommendation was generated."
        )
        text = note if answer is None else answer.rendered_text + "\n" + note
        summary = None
        if kind == "gap" and answer is not None and current.current_gap.brief is not None:
            brief = current.current_gap.brief
            citations = {c.evidence_id: c for segment in answer.segments for c in segment.citations}
            if brief.evidence_ids and all(
                evidence_id in citations for evidence_id in brief.evidence_ids
            ):
                summary = {
                    "text": brief.position,
                    "factual": True,
                    "citations": [
                        citations[evidence_id].model_dump(mode="json")
                        for evidence_id in brief.evidence_ids
                    ],
                }
        if kind == "next" and answer is not None and answer.goal_next is not None:
            summary = _saved_next_summary(answer.goal_next)
            text = summary["text"] + "\n" + text
        return {
            **({"summary_segment": summary} if summary is not None else {}),
            "answer": text,
            "freshness": freshness,
            "coverage_statement": note
            if answer is None
            else answer.coverage_statement + "\n" + note,
            "segments": [
                *([summary] if kind == "next" and summary is not None else []),
                *(
                    [{"text": note, "factual": False, "citations": []}]
                    if answer is None
                    else [segment.model_dump(mode="json") for segment in answer.segments]
                ),
            ],
        }

    def authorize_private_ask_goal(self, principal: PrincipalContext, goal_id: str) -> None:
        """Authorize private conversation metadata without assembling Goal detail."""
        goal = self._gaps.read_goal(principal, goal_id)
        if not self._authorizer(principal, goal):
            raise GoalGapDenied("Product Goal is absent or inaccessible")
        self._graph.authorize_read(principal, goal)

    def focus(
        self, principal: PrincipalContext, goal_id: str, *, include_state: bool = True
    ) -> ProductGoalFocus:
        # Retry once if a concurrent revision lands between the Gap and history reads.
        for _ in range(2):
            current = self._gaps.get(principal, goal_id)
            if not self._authorizer(principal, current.goal):
                raise GoalGapDenied("Product Goal is absent or inaccessible")
            context = self._bootstrap(principal)
            selected = self._goals.load(
                principal.tenant_id, principal, context, goal_ids=(goal_id,)
            )
            if len(selected.goals) != 1 or selected.goals[0].version_id != current.goal.version_id:
                continue
            history = self._goals.history(
                principal.tenant_id,
                principal,
                context,
                goal_id=goal_id,
                publication_sequence=selected.publication_sequence,
            )
            creation_method = self._creation_methods(principal, (goal_id,))[goal_id]
            source_dates = self._source_observed_dates(principal, history)
            latest_next = self._latest_next(principal, goal_id, current.current_gap)
            work_next = latest_next
            if latest_next is not None and latest_next.answer is None:
                work_next = self._latest_next(
                    principal, goal_id, current.current_gap, completed_only=True
                )
            graph = self._graph.read(principal, goal_id)
            workstreams = self._workstreams(
                principal,
                context,
                current.goal,
                work_next,
                graph=graph,
            )
            trajectory = (
                self._trajectory(
                    principal,
                    context,
                    current.goal,
                    history,
                )
                if include_state
                else None
            )
            related_ids = sorted(
                {
                    endpoint
                    for relation in graph.relations
                    if relation.status == "active"
                    for endpoint in (relation.parent_goal_id, relation.child_goal_id)
                    if endpoint != goal_id
                }
                | {
                    endpoint
                    for route in graph.routes
                    for endpoint in (route.parent_goal_id, *route.requirement_goal_ids)
                    if endpoint != goal_id
                }
            )
            related: list[GoalVersion] = []
            for start in range(0, len(related_ids), 32):
                candidates = self._goals.load(
                    principal.tenant_id,
                    principal,
                    context,
                    goal_ids=tuple(related_ids[start : start + 32]),
                    publication_sequence=selected.publication_sequence,
                ).goals
                for candidate in candidates:
                    if not self._authorizer(principal, candidate):
                        continue
                    try:
                        self._gaps.get(
                            principal,
                            candidate.goal_id,
                            snapshot=context,
                            publication_sequence=selected.publication_sequence,
                        )
                    except GoalGapDenied:
                        continue
                    related.append(candidate)
            allowed_ids = {goal_id, *(g.goal_id for g in related)}
            graph = GoalGraphSnapshot(
                relations=tuple(
                    r for r in graph.relations if {r.parent_goal_id, r.child_goal_id} <= allowed_ids
                ),
                routes=tuple(
                    r
                    for r in graph.routes
                    if {r.parent_goal_id, *r.requirement_goal_ids} <= allowed_ids
                ),
            )
            related_methods = self._creation_methods(principal, tuple(g.goal_id for g in related))
            related_dates = self._source_observed_dates(principal, tuple(related))
            completion = None
            if current.goal.status == "closed" and current.goal.close_reason == "achieved":
                for offset, version in enumerate(history):
                    if (
                        version.version != current.goal.version - offset
                        or version.status != "closed"
                        or version.close_reason != "achieved"
                    ):
                        break
                    if version.operation == "close":
                        completion = ProductGoalCompletion(
                            reason=version.reason,
                            recorded_at=version.created_at.isoformat(),
                            evidence_ids=tuple(
                                str(value) for value in version.operation_evidence_ids
                            ),
                        )
                        break
            return ProductGoalFocus(
                completion=completion,
                decision_updates=self._decision_updates(principal, goal_id),
                connections=current.connections,
                snapshot=context,
                goal=self._summary(
                    current.goal, creation_method, source_dates.get(current.goal.version_id)
                ),
                gap=current.current_gap,
                history=tuple(
                    self._summary(item, creation_method, source_dates.get(item.version_id))
                    for item in history
                ),
                graph=graph,
                latest_next=latest_next,
                workstreams=workstreams,
                execution_coverage=self._coverage(current.current_gap, workstreams),
                trajectory=trajectory,
                related_goals=tuple(
                    self._summary(g, related_methods[g.goal_id], related_dates.get(g.version_id))
                    for g in related
                ),
            )
        raise GoalStoreConflict("Goal changed while constructing its product Focus")

    def personal_projection(
        self,
        principal: PrincipalContext,
        person: ObjectId,
        *,
        owner_object_ids: frozenset[ObjectId],
    ) -> ProductPersonalCore:
        """Project saved interventions and canonical connections; never interpret source text.

        Follow dependencies below direct involvement and outcomes above it independently.
        An ancestor supplies context, not a reason to pull every sibling into the person's work.
        Shared assessments/Next remain the only progress/action read authority.
        """
        snapshot = self._bootstrap(principal)
        with self._connect() as connection:
            person_row = connection.execute(
                "SELECT canonical_name FROM objects.objects WHERE tenant_id=%s AND object_id=%s "
                "AND object_kind='person' AND created_registry_version<=%s "
                "AND objects.identity_visible(tenant_id,object_id,%s,%s::text[])",
                (
                    str(principal.tenant_id),
                    str(person),
                    snapshot.object_cutoff_version,
                    str(principal.principal_id),
                    sorted(principal.compartments),
                ),
            ).fetchone()
        if person_row is None or not owner_object_ids:
            raise GoalGapDenied("Personal Goal reading is not configured or accessible")
        goals: dict[str, GoalVersion] = {}
        reasons: dict[str, list[ProductGoalRelevance]] = {}
        cursor = None
        publication: int | None = None
        gap_reads: dict[str, GoalGapRead] = {}

        def allowed(goal: GoalVersion, *, require_current: bool = False) -> bool:
            if not (
                goal.owner_object_id in owner_object_ids
                and goal.status == "active"
                and self._authorizer(principal, goal)
            ):
                return False
            existing = gap_reads.get(goal.goal_id)
            if existing is not None and existing.goal_version_id == goal.version_id:
                return True
            try:
                gap_reads[goal.goal_id] = self._gaps.get(
                    principal,
                    goal.goal_id,
                    snapshot=snapshot,
                    publication_sequence=publication,
                    include_connections=False,
                    require_current=require_current,
                ).current_gap
            except GoalGapDenied:
                return False
            return True

        while True:
            page = self._goals.load_page(
                principal.tenant_id,
                principal,
                snapshot,
                object_ids=(person,),
                owner_object_ids=(person,),
                publication_sequence=publication,
                after_goal_id=cursor,
                limit=32,
            )
            publication = page.snapshot.publication_sequence
            for goal in page.snapshot.goals:
                if allowed(goal):
                    goals[goal.goal_id] = goal
                    reasons[goal.goal_id] = [
                        ProductGoalRelevance(
                            kind="owner" if goal.owner_object_id == person else "participant"
                        )
                    ]
            cursor = page.next_goal_id
            if cursor is None:
                break

        # Shared assessments can establish an intervention beyond recorded participation.
        # Only this exact assessment's own replies can justify a stale card. Discovery
        # still requires the native Gap reader before returning any content.
        with self._connect() as connection:
            assessed = connection.execute(
                """WITH saved AS (
                   SELECT v.goal_id, a.record,
                     EXISTS (
                       SELECT 1 FROM evidence.items reply
                       WHERE reply.tenant_id=v.tenant_id
                         AND reply.source_instance_id IN (
                           'fyralis:human-goal-clarifications:v1','fyralis:human-feedback:v1')
                         AND reply.author_locator=%s
                         AND reply.attributes @> jsonb_build_array(
                           jsonb_build_array('goal_id',v.goal_id),
                           jsonb_build_array('goal_version_id',v.goal_version_id),
                           jsonb_build_array('assessment_id',v.latest_assessment_id),
                           jsonb_build_array('authenticated_principal_id',%s::text))
                         AND reply.access_compartments <@ %s::text[]
                     ) AS contributed
                   FROM semantic_runs.goal_gap_views v
                   JOIN semantic_runs.goal_gap_assessments a
                     ON a.tenant_id=v.tenant_id AND a.assessment_id=v.latest_assessment_id
                   WHERE v.tenant_id=%s AND v.principal_digest=%s
                   )
                   SELECT goal_id, record->'released'->'receipt'->'inputs'->'exposure'->'snapshot',
                     jsonb_path_query_array(record,
                       '$.released.answer.goal_gap.conditions[*].interventions[*].person.token'),
                     contributed
                   FROM saved
                   WHERE ((COALESCE(record->'released'->'receipt'->'inputs'->'object_ids',
                                  '[]'::jsonb) ? %s
                     AND EXISTS (
                     SELECT 1 FROM jsonb_array_elements(
                       record->'released'->'answer'->'goal_gap'->'conditions') c,
                       jsonb_array_elements(COALESCE(c->'interventions','[]'::jsonb)) i
                     )) OR contributed)
                   ORDER BY goal_id""",
                (
                    "person-object:" + str(person),
                    str(principal.principal_id),
                    sorted(principal.compartments),
                    str(principal.tenant_id),
                    gap_principal_digest(principal),
                    str(person),
                ),
            ).fetchall()
        for goal_id, issued_snapshot, intervention_handles, contributed in assessed:
            # Match the same issued Person handle used by the canonical Gap projection,
            # including People issued through State beyond exposure.objects. This only
            # excludes unrelated candidates; every retained candidate is freshly authorized.
            if not contributed:
                person_handle = make_run_handle(
                    principal.tenant_id,
                    RetrievalSnapshot.model_validate_json(json.dumps(issued_snapshot)),
                    HandleKind.OBJECT,
                    str(person),
                )
                if person_handle.token not in intervention_handles:
                    continue
            selected = self._goals.load(
                principal.tenant_id,
                principal,
                snapshot,
                goal_ids=(goal_id,),
                publication_sequence=publication,
            )
            if not selected.goals or not allowed(
                selected.goals[0], require_current=not contributed
            ):
                continue
            goal = selected.goals[0]
            gap = gap_reads[goal_id]
            if gap.goal_version_id != goal.version_id:
                continue
            if gap.freshness == "stale" and any(
                reply.actor_object_id == person for reply in gap.clarification_replies
            ):
                goals[goal_id] = goal
                reasons.setdefault(goal_id, []).append(
                    ProductGoalRelevance(
                        kind="contribution",
                        rationale=(
                            "Your reply is saved. An updated assessment is needed "
                            "to establish what still needs you."
                        ),
                    )
                )
                continue
            if gap.freshness != "current":
                continue
            involvement = [
                i for c in gap.conditions for i in c.interventions if i.person_id == str(person)
            ]
            if not involvement:
                continue
            goals[goal_id] = goal
            reasons.setdefault(goal_id, []).append(ProductGoalRelevance(kind="intervention"))

        direct = tuple(goals)
        relations = {}
        graphs: dict[str, GoalGraphSnapshot | None] = {}
        for direction in ("dependency", "outcome"):
            frontier, visited = list(direct), set()
            while frontier:
                unread = tuple(
                    dict.fromkeys(goal_id for goal_id in frontier if goal_id not in graphs)
                )
                if unread:
                    # A hidden planning anchor must not hide the Goal itself.
                    loaded = self._graph.read_by_goal(principal, unread)
                    graphs.update((goal_id, loaded.get(goal_id)) for goal_id in unread)
                following = []
                for goal_id in frontier:
                    if goal_id in visited:
                        continue
                    visited.add(goal_id)
                    graph = graphs[goal_id]
                    if graph is None:
                        continue
                    for relation in graph.relations:
                        if relation.status != "active":
                            continue
                        origin, destination = (
                            (relation.parent_goal_id, relation.child_goal_id)
                            if direction == "dependency"
                            else (relation.child_goal_id, relation.parent_goal_id)
                        )
                        if origin != goal_id:
                            continue
                        if destination not in goals:
                            selected = self._goals.load(
                                principal.tenant_id,
                                principal,
                                snapshot,
                                goal_ids=(destination,),
                                publication_sequence=publication,
                            )
                            if not selected.goals or not allowed(selected.goals[0]):
                                continue
                            goals[destination] = selected.goals[0]
                        relations[relation.relation_id] = relation
                        reason = ProductGoalRelevance(
                            kind="dependency" if direction == "dependency" else "outcome",
                            related_goal_id=origin,
                            relation_type=relation.relation_type,
                            rationale=relation.rationale,
                        )
                        if reason not in reasons.setdefault(destination, []):
                            reasons[destination].append(reason)
                        following.append(destination)
                frontier = following
        methods = self._creation_methods(principal, tuple(goals))
        dates = self._source_observed_dates(principal, tuple(goals.values()))
        decision_candidates = self._decision_candidates(principal, tuple(goals))
        items = []
        for goal in goals.values():
            gap = gap_reads[goal.goal_id]
            items.append(
                ProductPersonalGoal(
                    decision_updates=(
                        self._decision_updates(principal, goal.goal_id)
                        if goal.goal_id in decision_candidates
                        else ()
                    ),
                    goal=self._summary(goal, methods[goal.goal_id], dates.get(goal.version_id)),
                    relevance=tuple(reasons[goal.goal_id]),
                    recorded_reason=goal.reason,
                    gap=gap,
                    latest_next=self._latest_next(principal, goal.goal_id, gap),
                )
            )
        assert publication is not None

        # Order only by the assessor's saved priority and type; no CEO/name heuristic.
        def attention_order(item: ProductPersonalGoal) -> tuple[int, int]:
            interventions = [
                i
                for c in item.gap.conditions
                for i in c.interventions
                if i.person_id == str(person) and item.gap.freshness == "current"
            ]
            return min(
                (
                    ({"now": 0, "next": 1, "uncertain": 2}[i.priority], 0 if i.kind == "act" else 1)
                    for i in interventions
                ),
                default=(3, 0),
            )

        items.sort(key=attention_order)
        return ProductPersonalCore(
            person_name=person_row[0],
            snapshot=snapshot,
            publication_sequence=publication,
            items=tuple(items),
            graph=GoalGraphSnapshot(relations=tuple(relations.values())),
            coverage=(
                "Saved assessments of where you can help, plus recorded goal connections. "
                "Assessment dates describe the available evidence, not a live company check. "
                "Missing assessments or participant links can leave relevant work undiscovered."
            ),
        )

    def assessment_coverage(
        self,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot | None = None,
        *,
        owner_object_ids: frozenset[ObjectId],
    ) -> dict[str, Any]:
        """Count saved work over authorized heads; do not certify semantic freshness."""
        if not owner_object_ids:
            raise GoalGapDenied("Product company reading is not configured")
        snapshot = snapshot or self._bootstrap(principal)
        goals = tuple(
            goal
            for goal in self._goals.active_catalog(
                principal.tenant_id, principal, snapshot, tuple(owner_object_ids)
            )
            if self._authorizer(principal, goal)
        )
        versions = {goal.goal_id: goal.version_id for goal in goals}
        with self._connect() as connection:
            views = connection.execute(
                "SELECT v.goal_id,a.record->>'goal_version_id',v.latest_assessment_id FROM "
                "semantic_runs.goal_gap_views v LEFT JOIN semantic_runs.goal_gap_assessments a "
                "ON a.tenant_id=v.tenant_id AND a.assessment_id=v.latest_assessment_id "
                "WHERE v.tenant_id=%s AND v.principal_digest=%s "
                "AND v.goal_id=ANY(%s::text[])",
                (str(principal.tenant_id), gap_principal_digest(principal), list(versions)),
            ).fetchall()
            refreshes = connection.execute(
                """SELECT DISTINCT ON (r.view_id) r.status FROM
                semantic_runs.goal_gap_refreshes r JOIN semantic_runs.goal_gap_views v
                  ON v.tenant_id=r.tenant_id AND v.view_id=r.view_id
                WHERE r.tenant_id=%s AND r.principal_digest=%s
                  AND r.refresh_id=r.canonical_refresh_id AND v.goal_id=ANY(%s::text[])
                ORDER BY r.view_id,r.created_at DESC,r.refresh_order DESC""",
                (str(principal.tenant_id), gap_principal_digest(principal), list(versions)),
            ).fetchall()
        assessed = {goal_id for goal_id, _, assessment_id in views if assessment_id is not None}
        matching = {
            goal_id
            for goal_id, version_id, assessment_id in views
            if assessment_id is not None and version_id == versions[goal_id]
        }
        return {
            "scope": "company",
            "active_goals": len(goals),
            "assessed_goals": len(assessed),
            "current_goal_version_assessments": len(matching),
            "pending_refreshes": sum(row[0] in {"pending", "running"} for row in refreshes),
            "failed_refreshes": sum(row[0] in {"failed", "indeterminate"} for row in refreshes),
            "assessment_freshness_checked": False,
        }

    def _latest_next(
        self,
        principal: PrincipalContext,
        goal_id: str,
        gap: GoalGapRead,
        *,
        completed_only: bool = False,
    ) -> GoalNextRun | None:
        run_id = self._latest_next_id(
            principal,
            goal_id,
            gap.goal_version_id,
            gap.assessment_id,
            completed_only=completed_only,
        )
        return self._read_next(principal, goal_id, run_id)

    def _latest_next_id(
        self,
        principal: PrincipalContext,
        goal_id: str,
        goal_version_id: str,
        assessment_id: str | None,
        *,
        completed_only: bool = False,
        released_only: bool = False,
    ) -> str | None:
        if assessment_id is None:
            return None
        with self._connect() as connection:
            row = connection.execute(
                "SELECT run_id, released IS NOT NULL FROM semantic_runs.goal_next_runs "
                "WHERE tenant_id=%s AND principal_id=%s AND goal_id=%s "
                + ("AND status='completed' " if completed_only else "")
                + "AND frozen->'command'->>'expected_goal_version_id'=%s "
                "AND frozen->'command'->>'expected_gap_assessment_id'=%s "
                "ORDER BY created_at DESC,run_id DESC LIMIT 1",
                (
                    str(principal.tenant_id),
                    str(principal.principal_id),
                    goal_id,
                    goal_version_id,
                    assessment_id,
                ),
            ).fetchone()
        return row[0] if row is not None and (row[1] or not released_only) else None

    def _read_next(
        self,
        principal: PrincipalContext,
        goal_id: str,
        run_id: str | None,
    ) -> GoalNextRun | None:
        if run_id is None:
            return None
        try:
            return self._goal_next.read(principal, goal_id, run_id)
        except GoalNextDenied:
            return None

    def _workstreams(
        self,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        goal: GoalVersion,
        latest: GoalNextRun | None,
        *,
        graph: GoalGraphSnapshot | None = None,
    ) -> tuple[ProductGoalWorkstream, ...]:
        """Keep explicitly adopted children and currently evidenced work beyond latest Next."""
        with self._connect() as connection:
            rows = connection.execute(
                """SELECT run_id FROM semantic_runs.goal_next_runs
                WHERE tenant_id=%s AND principal_id=%s AND goal_id=%s AND status='completed'
                  AND (acceptance->>'status' IN ('goal','reused_goal') OR
                    released->'released'->'answer'->'goal_next'->'recommendation'->>'existing_work_state_version_id'
                    IS NOT NULL)
                ORDER BY created_at DESC,run_id DESC""",
                (str(principal.tenant_id), str(principal.principal_id), goal.goal_id),
            ).fetchall()
        runs = {latest.run_id: latest} if latest is not None else {}
        for (run_id,) in rows:
            if run_id in runs:
                continue
            try:
                runs[run_id] = self._goal_next.read(principal, goal.goal_id, run_id)
            except (GoalNextDenied, GoalGapDenied):
                continue
        result: dict[str, ProductGoalWorkstream] = {}
        object_ids = tuple(
            dict.fromkeys(
                (goal.owner_object_id, *goal.grounded_object_ids, *goal.contextual_object_ids)
            )
        )
        for run in runs.values():
            if run.goal_version_id != goal.version_id:
                # A revised intent does not inherit an old recommendation's work relationship.
                # Explicit current graph links below can independently retain a child.
                continue
            for work in self._next_workstreams(principal, snapshot, goal, run):
                item = (
                    run.answer.goal_next.recommendation
                    if run.answer and run.answer.goal_next
                    else None
                )
                if isinstance(item, GoalNextAction):
                    lineage = self._state_entry_evolution(
                        principal, snapshot, goal, item.existing_work_state_version_id or ""
                    )
                    if not lineage:
                        continue
                    state = self._states.load(principal.tenant_id, principal, snapshot, object_ids)
                    current_entries = {
                        entry.entry_version_id: entry
                        for target in state.targets
                        for entry in (target.current.active_entries if target.current else ())
                    }
                    newest_id = lineage[-1].event_id.removeprefix("state-entry:")
                    current_entry = current_entries.get(newest_id)
                    if current_entry is None:
                        continue
                    key = "state-work:" + current_entry.entry_id
                    work = work.model_copy(
                        update={
                            "workstream_id": key,
                            "summary": current_entry.statement,
                            "status": item.existing_work_status
                            if newest_id == item.existing_work_state_version_id
                            else "unknown",
                            "actor_object_ids": self._people(
                                principal, current_entry.contextual_object_ids
                            ),
                            "evolution": lineage,
                        }
                    )
                else:
                    child_id = run.acceptance.destination_id if run.acceptance else None
                    children = (
                        self._goals.load(
                            principal.tenant_id, principal, snapshot, goal_ids=(child_id,)
                        ).goals
                        if child_id
                        else ()
                    )
                    if len(children) != 1 or not self._authorizer(principal, children[0]):
                        continue
                    child = children[0]
                    key = "goal-work:" + child.goal_id
                    work = work.model_copy(
                        update={
                            "workstream_id": key,
                            "title": child.desired_state,
                            "actor_object_ids": self._people(principal, (child.owner_object_id,)),
                            "status": "complete"
                            if child.status == "closed" and child.close_reason == "achieved"
                            else "unknown",
                        }
                    )
                    if child.status == "closed" and child.close_reason != "achieved":
                        continue
                result.setdefault(key, work)
        if graph is None:
            try:
                graph = self._graph.read(principal, goal.goal_id)
            except PermissionError:
                graph = GoalGraphSnapshot()
        child_ids = {
            relation.child_goal_id
            for relation in graph.relations
            if relation.parent_goal_id == goal.goal_id and relation.status == "active"
        } | {
            child
            for route in graph.routes
            if route.parent_goal_id == goal.goal_id and route.status == "active"
            for child in route.requirement_goal_ids
        }
        for child_id in sorted(child_ids):
            if "goal-work:" + child_id in result:
                continue
            children = self._goals.load(
                principal.tenant_id, principal, snapshot, goal_ids=(child_id,)
            ).goals
            if len(children) != 1 or not self._authorizer(principal, children[0]):
                continue
            child = children[0]
            if child.status == "closed" and child.close_reason != "achieved":
                continue
            key = "goal-work:" + child_id
            evolution = self._goal_workstream_evolution(principal, snapshot, child_id)
            result[key] = ProductGoalWorkstream(
                workstream_id=key,
                goal_id=goal.goal_id,
                title=child.desired_state,
                actor_object_ids=self._people(principal, (child.owner_object_id,)),
                summary=(
                    "Explicitly linked intermediate goal; "
                    "execution status requires its own assessment."
                ),
                status="complete" if child.status == "closed" else "unknown",
                target_condition_ids=(),
                evolution_available=bool(evolution),
                evolution=evolution,
            )
        return tuple(result.values())

    def _people(
        self, principal: PrincipalContext, candidates: tuple[ObjectId, ...]
    ) -> tuple[str, ...]:
        if not candidates:
            return ()
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT object_id FROM objects.objects WHERE tenant_id=%s "
                "AND object_id=ANY(%s::text[]) AND object_kind='person' "
                "AND objects.identity_visible(tenant_id,object_id,%s,%s::text[]) "
                "ORDER BY object_id",
                (
                    str(principal.tenant_id),
                    list(candidates),
                    str(principal.principal_id),
                    sorted(principal.compartments),
                ),
            ).fetchall()
        return tuple(str(row[0]) for row in rows)

    def _next_workstreams(
        self,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        goal: GoalVersion,
        latest: GoalNextRun | None,
    ) -> tuple[ProductGoalWorkstream, ...]:
        if latest is None or latest.answer is None or latest.answer.goal_next is None:
            return ()
        item = latest.answer.goal_next.recommendation
        if isinstance(item, GoalNextAction):
            if item.existing_work_state_version_id is None or item.existing_work_status is None:
                return ()
            evidence_ids = ProductGoalService._basis_evidence_ids(latest, item.basis_evidence)
            evolution = self._state_entry_evolution(
                principal,
                snapshot,
                goal,
                item.existing_work_state_version_id,
            ) or (
                ProductWorkstreamEvolution(
                    event_id="next:" + latest.run_id + ":observed-work",
                    kind="observed_work",
                    summary="Existing work was evidenced when this Next was assessed.",
                    occurred_at=latest.answer.snapshot.frozen_at.isoformat(),
                    evidence_ids=evidence_ids,
                ),
            )
            return (
                ProductGoalWorkstream(
                    workstream_id="next:" + latest.run_id,
                    goal_id=goal.goal_id,
                    title=item.statement,
                    actor_object_ids=(),
                    summary=item.intended_effect,
                    status=item.existing_work_status,
                    target_condition_ids=item.target_condition_ids,
                    evolution_available=True,
                    evolution=evolution,
                ),
            )
        if not isinstance(item, GoalNextGoal) or latest.acceptance is None:
            return ()
        if latest.acceptance.status not in {"goal", "reused_goal"}:
            return ()
        evidence_ids = ProductGoalService._basis_evidence_ids(latest, item.basis_evidence)
        evolution = self._goal_workstream_evolution(
            principal,
            snapshot,
            latest.acceptance.destination_id,
        ) or (
            ProductWorkstreamEvolution(
                event_id="next:" + latest.run_id + ":goal-adopted",
                kind="goal_adopted",
                summary="An intermediate Goal was accepted for independent tracking.",
                occurred_at=latest.answer.snapshot.frozen_at.isoformat(),
                evidence_ids=evidence_ids,
            ),
        )
        return (
            ProductGoalWorkstream(
                workstream_id="next:" + latest.run_id,
                goal_id=goal.goal_id,
                title=item.desired_state,
                actor_object_ids=(),
                summary=item.rationale,
                status="waiting",
                target_condition_ids=item.target_condition_ids,
                evolution_available=True,
                evolution=evolution,
            ),
        )

    def _state_entry_evolution(
        self,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        goal: GoalVersion,
        target_version_id: str,
    ) -> tuple[ProductWorkstreamEvolution, ...]:
        object_ids = tuple(
            dict.fromkeys(
                (goal.owner_object_id, *goal.grounded_object_ids, *goal.contextual_object_ids)
            )
        )
        state = self._states.load(principal.tenant_id, principal, snapshot, object_ids)
        entries: dict[str, Any] = {}
        for target in state.targets:
            if target.current is None:
                continue
            try:
                history = self._states.load_history(
                    principal.tenant_id,
                    principal,
                    snapshot,
                    target.current,
                )
            except ObjectLocalStateConflict:
                history = ()
            versions = (*history, target.current)
            for version in versions:
                for entry in version.active_entries:
                    entries[entry.entry_version_id] = entry
        target_entry = entries.get(target_version_id)
        if target_entry is None:
            return ()
        lineage = sorted(
            (entry for entry in entries.values() if entry.entry_id == target_entry.entry_id),
            key=lambda entry: (entry.created_at, entry.entry_version_id),
        )
        return tuple(
            ProductWorkstreamEvolution(
                event_id="state-entry:" + entry.entry_version_id,
                kind="observed_work" if index == 0 else "work_state_changed",
                summary=entry.statement,
                occurred_at=entry.created_at.isoformat(),
                evidence_ids=tuple(str(value) for value in entry.full_support_evidence_ids),
            )
            for index, entry in enumerate(lineage)
        )

    def _goal_workstream_evolution(
        self,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        goal_id: str | None,
    ) -> tuple[ProductWorkstreamEvolution, ...]:
        if goal_id is None:
            return ()
        selected = self._goals.load(
            principal.tenant_id,
            principal,
            snapshot,
            goal_ids=(goal_id,),
        )
        if len(selected.goals) != 1 or not self._authorizer(principal, selected.goals[0]):
            return ()
        versions = self._goals.history(
            principal.tenant_id,
            principal,
            snapshot,
            goal_id=goal_id,
            publication_sequence=selected.publication_sequence,
        )
        return tuple(
            ProductWorkstreamEvolution(
                event_id="goal:" + version.version_id,
                kind="goal_adopted" if version.version == 1 else "goal_revised",
                summary=version.desired_state,
                occurred_at=version.created_at.isoformat(),
                evidence_ids=tuple(str(value) for value in version.operation_evidence_ids),
            )
            for version in sorted(versions, key=lambda item: item.version)
            if self._authorizer(principal, version)
        )

    @staticmethod
    def _basis_evidence_ids(latest: GoalNextRun, handles: tuple[RunHandle, ...]) -> tuple[str, ...]:
        assert latest.answer is not None
        evidence_by_handle = {
            citation.handle: str(citation.evidence_id)
            for segment in latest.answer.segments
            for citation in segment.citations
        }
        return tuple(
            evidence_by_handle[handle] for handle in handles if handle in evidence_by_handle
        )

    @staticmethod
    def _coverage(
        gap: GoalGapRead, workstreams: tuple[ProductGoalWorkstream, ...]
    ) -> tuple[ProductGoalConditionCoverage, ...]:
        return tuple(
            ProductGoalConditionCoverage(
                gap_condition_id=condition.condition_id,
                label=condition.label,
                coverage=(
                    "covered"
                    if condition.status == "satisfied"
                    or any(
                        work.status in {"moving", "complete"}
                        for work in workstreams
                        if condition.condition_id in work.target_condition_ids
                    )
                    else "partially_covered"
                    if any(
                        condition.condition_id in work.target_condition_ids for work in workstreams
                    )
                    else "unknown"
                    if condition.status == "unknown"
                    else "uncovered"
                ),
                workstream_ids=tuple(
                    work.workstream_id
                    for work in workstreams
                    if condition.condition_id in work.target_condition_ids
                ),
                blocker_summary=condition.summary if condition.status == "blocked" else None,
            )
            for condition in gap.conditions
        )

    def _trajectory(
        self,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        goal: GoalVersion,
        history: tuple[GoalVersion, ...],
        *,
        state: Any | None = None,
    ) -> ProductGoalTrajectory:
        started_at = min((item.created_at for item in history), default=goal.created_at)
        object_ids = tuple(
            dict.fromkeys(
                (goal.owner_object_id, *goal.grounded_object_ids, *goal.contextual_object_ids)
            )
        )
        if state is None:
            state = self._states.load(principal.tenant_id, principal, snapshot, object_ids)
        else:
            object_ids = tuple(target.object_id for target in state.targets)
        start_states: list[ProductTrajectoryState] = []
        current_states: list[ProductTrajectoryState] = []
        for target in state.targets:
            current = target.current
            if current is None:
                continue
            name = target.canonical_name or str(target.object_id)
            current_states.append(self._trajectory_state(current, name))
            if current.created_at <= started_at:
                baseline = current
            else:
                try:
                    state_history = self._states.load_history(
                        principal.tenant_id,
                        principal,
                        snapshot,
                        current,
                        before=started_at,
                        max_candidates=1,
                    )
                except ObjectLocalStateConflict:
                    # A current State can be visible through authorized entry support even when
                    # its original access-scope history is not readable under this principal.
                    state_history = ()
                baseline = next(iter(state_history), None)
            if baseline is not None:
                start_states.append(self._trajectory_state(baseline, name))
        return ProductGoalTrajectory(
            started_at=started_at.isoformat(),
            baseline_status=(
                "unavailable"
                if not start_states
                else "available"
                if len(start_states) == len(object_ids)
                else "partial"
            ),
            start_states=tuple(start_states),
            current_states=tuple(current_states),
        )

    @staticmethod
    def _trajectory_state(record: Any, object_name: str) -> ProductTrajectoryState:
        summary = record.summary or " ".join(item.statement for item in record.active_entries)
        return ProductTrajectoryState(
            object_id=record.object_id,
            object_name=object_name,
            state_version=record.state_version,
            summary=summary,
            recorded_at=record.created_at.isoformat(),
            evidence_ids=tuple(str(item) for item in record.supporting_evidence_ids),
        )

    def review_queue(
        self,
        principal: PrincipalContext,
        *,
        owner_object_ids: frozenset[ObjectId],
        cursor: str | None = None,
        limit: int = 20,
    ) -> ProductGoalReviewQueue:
        index = self.index(
            principal,
            owner_object_ids=owner_object_ids,
            cursor=cursor,
            limit=limit,
        )
        gaps = self._gaps.read_page(
            principal, tuple(goal.goal_id for goal in index.goals if goal.status == "active")
        )
        return ProductGoalReviewQueue(
            snapshot=index.snapshot,
            publication_sequence=index.publication_sequence,
            items=self._review_items(principal, index, gap_views=gaps),
            next_cursor=index.next_cursor,
        )

    def _state_goal_impacts(
        self, principal: PrincipalContext, index: ProductGoalIndex, state: Any
    ) -> dict[str, tuple[ProductGoalImpact, ...]]:
        entries = {
            entry.entry_version_id: entry
            for target in state.targets
            if target.current is not None
            for entry in target.current.active_entries
        }
        goals = {goal.goal_id: goal for goal in index.goals if goal.status == "active"}
        if not entries or not goals:
            return {}
        # Discovery is not authority. Only latest assessments which actually received these
        # exact versions are candidates; shared Objects or original sources are insufficient.
        with self._connect() as connection:
            candidates = connection.execute(
                """SELECT v.goal_id,a.assessment_id,
                          a.record->'released'->'receipt'->'inputs'->'state_entry_ids',
                          a.record->'released'->'answer'
                   FROM semantic_runs.goal_gap_views v
                   JOIN semantic_runs.goal_gap_assessments a
                     ON a.tenant_id=v.tenant_id AND a.assessment_id=v.latest_assessment_id
                   WHERE v.tenant_id=%s AND v.principal_digest=%s
                     AND v.goal_id=ANY(%s) AND a.created_at<=%s
                     AND v.completed_generation=v.requested_generation
                     AND a.record->>'outcome'='published'
                     AND a.record->'released'->'receipt'->'inputs'->'state_entry_ids' ?| %s::text[]
                   ORDER BY v.goal_id""",
                (
                    str(principal.tenant_id),
                    gap_principal_digest(principal),
                    list(goals),
                    index.snapshot.frozen_at,
                    list(entries),
                ),
            ).fetchall()
        impacts: dict[str, list[ProductGoalImpact]] = {}
        for goal_id, assessment_id, input_ids, raw_answer in candidates:
            answer = GroundedAnswer.model_validate_json(json.dumps(raw_answer))
            if answer.goal_gap is None:
                continue
            # Only the immutable condition basis can establish impact. Input exposure
            # alone is common and must not trigger a full assessment read for the page.
            cited = {
                citation.handle: str(citation.evidence_id)
                for segment in answer.segments
                for citation in segment.citations
            }
            condition_sources = tuple(
                {cited[handle] for handle in condition.basis_evidence}
                for condition in answer.goal_gap.conditions
            )
            matching = {
                version_id: set(entries[version_id].full_support_evidence_ids)
                for version_id in set(input_ids) & entries.keys()
            }
            matching = {
                version_id: support
                for version_id, support in matching.items()
                if support and any(support <= basis for basis in condition_sources)
            }
            if not matching:
                continue
            try:
                current = self._gaps.get(
                    principal,
                    goal_id,
                    snapshot=index.snapshot,
                    publication_sequence=index.publication_sequence or None,
                    include_connections=False,
                )
            except GoalGapDenied:
                continue
            gap = current.current_gap
            if (
                not self._authorizer(principal, current.goal)
                or current.goal.version_id != goals[goal_id].version_id
                or gap.goal_version_id != current.goal.version_id
                or gap.freshness != "current"
                or gap.assessment_id != assessment_id
            ):
                continue
            for version_id in sorted(matching):
                support = matching[version_id]
                conditions = tuple(
                    condition
                    for condition in gap.conditions
                    if support and support <= set(condition.evidence_ids)
                )
                if conditions:
                    impacts.setdefault(version_id, []).append(
                        ProductGoalImpact(
                            goal_id=goal_id,
                            goal_version_id=current.goal.version_id,
                            goal_title=(
                                gap.brief.title if gap.brief else current.goal.desired_state
                            ),
                            assessment_id=assessment_id,
                            conditions=conditions,
                        )
                    )
        return {key: tuple(values) for key, values in impacts.items()}

    def _state_changes(
        self,
        principal: PrincipalContext,
        index: ProductGoalIndex,
        state: Any,
        *,
        limit: int | None = 24,
        impacts: dict[str, tuple[ProductGoalImpact, ...]] | None = None,
    ) -> tuple[ProductStateChange, ...]:
        if impacts is None:
            impacts = self._state_goal_impacts(principal, index, state)
        changes: list[ProductStateChange] = []
        for target in state.targets:
            if target.current is None:
                continue
            history: tuple[ObjectLocalStateRecord, ...] = ()
            if any(entry.predecessor_version_id for entry in target.current.active_entries):
                try:
                    history = self._states.load_history(
                        principal.tenant_id, principal, index.snapshot, target.current
                    )
                except ObjectLocalStateConflict:
                    history = ()
            prior_entries = {
                entry.entry_version_id: entry
                for version in history
                for entry in version.active_entries
            }
            for entry in target.current.active_entries:
                predecessor = prior_entries.get(entry.predecessor_version_id or "")
                if predecessor is not None and predecessor.statement == entry.statement:
                    continue
                changes.append(
                    ProductStateChange(
                        change_id="state-entry:" + entry.entry_version_id,
                        object_id=target.object_id,
                        object_name=target.canonical_name or str(target.object_id),
                        previous_statement=(predecessor.statement if predecessor else None),
                        current_statement=entry.statement,
                        occurred_at=entry.created_at.isoformat(),
                        evidence_ids=tuple(str(value) for value in entry.full_support_evidence_ids),
                        goal_impacts=impacts.get(entry.entry_version_id, ()),
                    )
                )
        changes.sort(key=lambda item: (item.occurred_at, item.change_id), reverse=True)
        return tuple(changes if limit is None else changes[:limit])

    def context(
        self,
        principal: PrincipalContext,
        *,
        owner_object_ids: frozenset[ObjectId],
        goal_id: str | None = None,
        cursor: str | None = None,
        limit: int = 20,
    ) -> ProductCompanyContext:
        """Read at most `limit` entries, with authorized, frozen continuation.

        A shared company owner is discovery scope, not proof of relevance to a Goal.
        Only current assessed impacts enter Goal context. Broader context stays available
        through the company endpoint. Object batches bound reads; entry cursors bound output.
        """
        if not owner_object_ids:
            raise GoalGapDenied("Product company reading is not configured")
        if not 1 <= limit <= 20:
            raise ValueError("Context entry limit must be between 1 and 20")
        after: str | None = None
        after_entry: str | None = None
        expected_version: str | None = None
        snapshot = None
        if cursor is not None:
            try:
                payload = json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))
                if payload["goal_id"] != goal_id:
                    raise ValueError("Context scope changed")
                snapshot = RetrievalSnapshot.model_validate_json(json.dumps(payload["snapshot"]))
                after = payload["after_object_id"]
                after_entry = payload.get("after_entry")
                expected_version = payload["goal_version_id"]
                if after is not None and not isinstance(after, str):
                    raise ValueError("Invalid context target")
                if after_entry is not None and not isinstance(after_entry, str):
                    raise ValueError("Invalid context entry")
            except (KeyError, TypeError, ValueError, UnicodeError) as error:
                raise ValueError("Invalid company context cursor") from error
        snapshot = self._bootstrap(principal, snapshot)
        goals: tuple[GoalVersion, ...]
        if goal_id is not None:
            selected = self._goals.load(
                principal.tenant_id, principal, snapshot, goal_ids=(goal_id,)
            ).goals
            if len(selected) != 1 or selected[0].owner_object_id not in owner_object_ids:
                raise GoalGapDenied("Product Goal is absent or inaccessible")
            goals = selected
        else:
            goals = self._goals.active_catalog(
                principal.tenant_id, principal, snapshot, tuple(owner_object_ids)
            )
        goals = tuple(goal for goal in goals if self._authorizer(principal, goal))
        if goal_id is not None and not goals:
            raise GoalGapDenied("Product Goal is absent or inaccessible")
        version_id = goals[0].version_id if goal_id is not None else None
        if expected_version is not None and expected_version != version_id:
            raise GoalStoreConflict("Goal changed; reopen its current context")
        objects = sorted(
            {
                object_id
                for goal in goals
                for object_id in (
                    goal.owner_object_id,
                    *goal.grounded_object_ids,
                    *goal.contextual_object_ids,
                )
                if after is None or str(object_id) > after
            },
            key=str,
        )
        selected_objects = tuple(objects[:20])
        state = self._states.load(principal.tenant_id, principal, snapshot, selected_objects)
        methods = self._creation_methods(principal, tuple(goal.goal_id for goal in goals))
        index = ProductGoalIndex(
            snapshot=snapshot,
            publication_sequence=0,
            goals=tuple(self._summary(goal, methods[goal.goal_id]) for goal in goals),
        )
        impacts = self._state_goal_impacts(principal, index, state)
        changes = self._state_changes(principal, index, state, limit=None, impacts=impacts)
        if goal_id is not None:
            changes = tuple(
                change
                for change in changes
                if any(impact.goal_id == goal_id for impact in change.goal_impacts)
            )
        entries = {
            entry.entry_version_id: (target, entry)
            for target in state.targets
            for entry in (target.current.active_entries if target.current else ())
        }
        # One continuation orders both kinds of cards. No entry is silently lost to a cap.
        cards: list[tuple[str, str, Any]] = [
            (f"{change.occurred_at}|{change.change_id}|change", "change", change)
            for change in changes
        ]
        cards.extend(
            (
                f"{entry.created_at.isoformat()}|state-entry:{entry_id}|capability",
                "capability",
                ProductCapability(
                    object_id=target.object_id,
                    statement=entry.statement,
                    strength=entry.capability.strength,
                    confidence=entry.capability.confidence,
                    evidence_ids=tuple(str(value) for value in entry.full_support_evidence_ids),
                ),
            )
            for entry_id, (target, entry) in entries.items()
            if entry.capability is not None
            and (
                goal_id is None
                or any(impact.goal_id == goal_id for impact in impacts.get(entry_id, ()))
            )
        )
        cards.sort(key=lambda card: card[0], reverse=True)
        if after_entry is not None:
            cards = [card for card in cards if card[0] < after_entry]
        page = cards[:limit]
        more_entries = len(cards) > limit
        next_cursor = None
        if more_entries or len(objects) > len(selected_objects):
            next_cursor = (
                base64.urlsafe_b64encode(
                    json.dumps(
                        {
                            "snapshot": snapshot.model_dump(mode="json"),
                            "goal_id": goal_id,
                            "goal_version_id": version_id,
                            "after_object_id": after if more_entries else str(selected_objects[-1]),
                            "after_entry": page[-1][0] if more_entries else None,
                        },
                        separators=(",", ":"),
                    ).encode()
                )
                .decode()
                .rstrip("=")
            )
        return ProductCompanyContext(
            snapshot=snapshot,
            goal_id=goal_id,
            goal_version_id=version_id,
            state_changes=tuple(card for _, kind, card in page if kind == "change"),
            capabilities=tuple(card for _, kind, card in page if kind == "capability"),
            next_cursor=next_cursor,
            complete=next_cursor is None,
        )

    def company_projection(
        self,
        principal: PrincipalContext,
        *,
        owner_object_ids: frozenset[ObjectId],
        company_name: str = "Company",
        evidence_owner_object_ids: frozenset[ObjectId] = frozenset(),
        cursor: str | None = None,
        limit: int = 20,
        include_state: bool = True,
        query: str = "",
        status: str | None = None,
        standing: str | None = None,
        pinned: bool | None = None,
    ) -> ProductCompanyProjection:
        index = self.index(
            principal,
            owner_object_ids=owner_object_ids,
            cursor=cursor,
            limit=limit,
            query=query,
            status=status,
            standing=standing,
            pinned=pinned,
        )
        gap_views = self._gaps.read_page(
            principal,
            tuple(goal.goal_id for goal in index.goals if goal.status == "active"),
            snapshot=index.snapshot,
            publication_sequence=index.publication_sequence,
        )
        review_items = self._review_items(principal, index, gap_views=gap_views)
        read_ids = self._read_notification_ids(
            principal,
            tuple("goal:" + goal.version_id for goal in index.goals),
        )
        changes = tuple(
            ProductMaterialChange(
                change_id="goal:" + goal.version_id,
                goal_id=goal.goal_id,
                summary=goal.desired_state,
                occurred_at=goal.updated_at,
                unread=("goal:" + goal.version_id) not in read_ids,
            )
            for goal in sorted(index.goals, key=lambda item: item.updated_at, reverse=True)
        )
        object_ids = tuple(
            sorted(
                {
                    value
                    for goal in index.goals
                    for value in (*goal.grounded_object_ids, *goal.contextual_object_ids)
                },
                key=str,
            )
        )
        state = (
            self._states.load(principal.tenant_id, principal, index.snapshot, object_ids)
            if include_state
            else None
        )
        capabilities = tuple(
            ProductCapability(
                object_id=target.object_id,
                statement=entry.statement,
                strength=entry.capability.strength,
                confidence=entry.capability.confidence,
                evidence_ids=tuple(str(value) for value in entry.full_support_evidence_ids),
            )
            for target in (state.targets if state is not None else ())
            for entry in (target.current.active_entries if target.current else ())
            if entry.capability is not None
        )
        attention: list[ProductGoalAttention] = [
            ProductGoalAttention(
                goal_id=goal_id,
                source="pinned",
                reason="Pinned by you.",
            )
            for goal_id in sorted(self._pinned_goal_ids(principal))
            if goal_id in {goal.goal_id for goal in index.goals}
        ]
        already_visible = {item.goal_id for item in attention}
        for item in review_items:
            if item.goal.goal_id in already_visible:
                continue
            freshness = item.gap.freshness
            if freshness == "unassessed":
                reason = "Current Gap has not been assessed."
            elif freshness == "stale":
                reason = "The current Gap needs reassessment."
            elif freshness == "unavailable":
                reason = "The current Gap is temporarily unavailable."
            else:
                continue
            attention.append(
                ProductGoalAttention(
                    goal_id=item.goal.goal_id,
                    source="fyralis",
                    reason=reason,
                )
            )
        decision_candidates = self._decision_candidates(
            principal, tuple(goal.goal_id for goal in index.goals)
        )
        return ProductCompanyProjection(
            decision_updates=tuple(
                update
                for goal in index.goals
                for update in (
                    self._decision_updates(principal, goal.goal_id)
                    if goal.goal_id in decision_candidates
                    else ()
                )
            ),
            company_name=company_name,
            goal_index=index,
            review_queue=ProductGoalReviewQueue(
                snapshot=index.snapshot,
                publication_sequence=index.publication_sequence,
                items=review_items,
                next_cursor=index.next_cursor,
            ),
            graph=self._graph.read_many(principal, tuple(goal.goal_id for goal in index.goals)),
            attention=tuple(attention),
            material_changes=changes,
            capabilities=capabilities,
            state_changes=self._state_changes(principal, index, state) if state is not None else (),
            goal_gaps=tuple(
                ProductGoalGap(goal_id=goal_id, gap=view.current_gap)
                for goal_id, view in gap_views.items()
            ),
        )

    def set_goal_preference(
        self,
        principal: PrincipalContext,
        goal_id: str,
        *,
        pinned: bool,
        owner_object_ids: frozenset[ObjectId],
    ) -> ProductGoalPreference:
        if not self._goal_is_visible(principal, goal_id, owner_object_ids=owner_object_ids):
            raise GoalGapDenied("Product Goal is absent or inaccessible")
        with self._connect() as connection:
            if pinned:
                connection.execute(
                    "INSERT INTO semantic_runs.product_goal_pins "
                    "(tenant_id,principal_id,goal_id) VALUES (%s,%s,%s) "
                    "ON CONFLICT (tenant_id,principal_id,goal_id) DO NOTHING",
                    (str(principal.tenant_id), str(principal.principal_id), goal_id),
                )
            else:
                connection.execute(
                    "DELETE FROM semantic_runs.product_goal_pins "
                    "WHERE tenant_id=%s AND principal_id=%s AND goal_id=%s",
                    (str(principal.tenant_id), str(principal.principal_id), goal_id),
                )
        return ProductGoalPreference(goal_id=goal_id, pinned=pinned)

    def _goal_is_visible(
        self,
        principal: PrincipalContext,
        goal_id: str,
        *,
        owner_object_ids: frozenset[ObjectId],
    ) -> bool:
        goals = self._goals.load(
            principal.tenant_id, principal, self._bootstrap(principal), goal_ids=(goal_id,)
        ).goals
        return bool(
            len(goals) == 1
            and goals[0].owner_object_id in owner_object_ids
            and self._authorizer(principal, goals[0])
        )

    def _pinned_goal_ids(self, principal: PrincipalContext) -> set[str]:
        with self._connect() as connection:
            return {
                row[0]
                for row in connection.execute(
                    "SELECT goal_id FROM semantic_runs.product_goal_pins "
                    "WHERE tenant_id=%s AND principal_id=%s",
                    (str(principal.tenant_id), str(principal.principal_id)),
                )
            }

    def mark_notification_read(
        self,
        principal: PrincipalContext,
        notification_id: str,
        *,
        owner_object_ids: frozenset[ObjectId],
    ) -> None:
        snapshot = self._bootstrap(principal)
        versions = self._goals.load_versions(
            principal.tenant_id,
            principal,
            snapshot,
            (notification_id.removeprefix("goal:"),) if notification_id.startswith("goal:") else (),
        )
        visible = False
        if len(versions) == 1:
            version = versions[0]
            current = self._goals.load(
                principal.tenant_id, principal, snapshot, goal_ids=(version.goal_id,)
            ).goals
            visible = bool(
                current
                and current[0].version_id == version.version_id
                and version.owner_object_id in owner_object_ids
                and self._authorizer(principal, version)
            )
        if not visible:
            raise ValueError("Unknown notification")
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO semantic_runs.product_notification_reads "
                "(tenant_id,principal_id,notification_id) VALUES (%s,%s,%s) "
                "ON CONFLICT DO NOTHING",
                (str(principal.tenant_id), str(principal.principal_id), notification_id),
            )

    def _read_notification_ids(
        self, principal: PrincipalContext, notification_ids: tuple[str, ...]
    ) -> set[str]:
        if not notification_ids:
            return set()
        with self._connect() as connection:
            return {
                row[0]
                for row in connection.execute(
                    "SELECT notification_id FROM semantic_runs.product_notification_reads "
                    "WHERE tenant_id=%s AND principal_id=%s AND notification_id=ANY(%s)",
                    (str(principal.tenant_id), str(principal.principal_id), list(notification_ids)),
                )
            }

    def _review_items(
        self,
        principal: PrincipalContext,
        index: ProductGoalIndex,
        *,
        gap_views: dict[str, GoalWithGap],
    ) -> tuple[ProductGoalReviewItem, ...]:
        items: list[ProductGoalReviewItem] = []
        for summary in index.goals:
            if summary.status != "active":
                continue
            current = gap_views[summary.goal_id]
            if current.goal.status == "active" and current.current_gap.freshness in {
                "unassessed",
                "stale",
                "unavailable",
            }:
                if current.goal.version_id != summary.version_id:
                    summary = self._summary(
                        current.goal,
                        summary.creation_method,
                        self._source_observed_dates(principal, (current.goal,)).get(
                            current.goal.version_id
                        ),
                    )
                items.append(ProductGoalReviewItem(goal=summary, gap=current.current_gap))
        return tuple(items)

    def _creation_methods(
        self, principal: PrincipalContext, goal_ids: tuple[str, ...]
    ) -> dict[str, Literal["automatically_extracted", "externally_declared"]]:
        if not goal_ids:
            return {}
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT versions.goal_id,
                       bool_or(descriptors.source_type = 'human_goal_declaration')
                FROM semantic_runs.goal_versions AS versions
                CROSS JOIN LATERAL jsonb_array_elements_text(
                    versions.record -> 'operation_evidence_ids'
                ) AS support(evidence_id)
                JOIN evidence.items AS items
                  ON items.tenant_id = versions.tenant_id
                 AND items.evidence_id = support.evidence_id
                JOIN evidence.source_descriptors AS descriptors
                  ON descriptors.tenant_id = items.tenant_id
                 AND descriptors.source_instance_id = items.source_instance_id
                 AND descriptors.descriptor_version = items.source_descriptor_version
                WHERE versions.tenant_id = %s
                  AND versions.version = 1
                  AND versions.goal_id = ANY(%s::text[])
                GROUP BY versions.goal_id
                """,
                (str(principal.tenant_id), list(goal_ids)),
            ).fetchall()
        methods: dict[str, Literal["automatically_extracted", "externally_declared"]] = {
            goal_id: "externally_declared" if external else "automatically_extracted"
            for goal_id, external in rows
        }
        if set(methods) != set(goal_ids):
            raise GoalStoreConflict("Goal creation Evidence is unavailable")
        return methods

    def _index_cursor(
        self,
        principal: PrincipalContext,
        cursor: str | None,
        *,
        filters: dict[str, Any] | None = None,
    ) -> tuple[RetrievalSnapshot, int | None, str | None]:
        if cursor is None:
            return self._bootstrap(principal), None, None
        try:
            padded = cursor + "=" * (-len(cursor) % 4)
            payload = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
            snapshot = RetrievalSnapshot.model_validate_json(json.dumps(payload["snapshot"]))
            publication = int(payload["publication_sequence"])
            after = str(payload["after_goal_id"])
            if payload.get("filters", {}) != (filters or {}):
                raise ValueError("Goal search changed; start a new page")
        except (KeyError, TypeError, ValueError, UnicodeError, json.JSONDecodeError) as error:
            raise ValueError("Invalid product Goal cursor") from error
        # Bootstrap validates principal, tenant, access policy, and frozen cutoffs.
        return self._bootstrap(principal, snapshot), publication, after

    def _bootstrap(
        self, principal: PrincipalContext, snapshot: RetrievalSnapshot | None = None
    ) -> RetrievalSnapshot:
        scope_id = (
            snapshot.scope_id if snapshot is not None else RunId("product-goals:" + uuid4().hex)
        )
        return self._retrieval.freeze_snapshot(
            principal.tenant_id,
            principal,
            scope_id,
            snapshot=snapshot,
        )

    @staticmethod
    def _encode_cursor(
        snapshot: RetrievalSnapshot,
        publication_sequence: int,
        after_goal_id: str,
        *,
        filters: dict[str, Any] | None = None,
    ) -> str:
        payload = json.dumps(
            {
                "snapshot": snapshot.model_dump(mode="json"),
                "publication_sequence": publication_sequence,
                "after_goal_id": after_goal_id,
                "filters": filters or {},
            },
            separators=(",", ":"),
        ).encode("utf-8")
        return base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")

    @staticmethod
    def _catalog_filters(
        query: str, status: str | None, standing: str | None, pinned: bool | None
    ) -> dict[str, Any]:
        if (
            len(query) > 400
            or status not in {None, "active", "closed"}
            or standing not in {None, "declared", "inferred"}
        ):
            raise ValueError("Unsupported Goal search")
        return {
            key: value
            for key, value in {
                "q": query.strip(),
                "status": status,
                "standing": standing,
                "pinned": pinned,
            }.items()
            if value is not None and value != ""
        }

    def _source_observed_dates(
        self, principal: PrincipalContext, versions: tuple[GoalVersion, ...]
    ) -> dict[str, str]:
        evidence_ids = sorted(
            {
                str(evidence_id)
                for version in versions
                for evidence_id in version.supporting_evidence_ids
            }
        )
        if not evidence_ids:
            return {}
        with self._connect() as connection:
            rows = connection.execute(
                """SELECT evidence_id,
                          CASE WHEN source_instance_id='fyralis:human-goal-declarations:v1'
                               THEN COALESCE(source_created_at, recorded_at)
                               ELSE COALESCE(source_updated_at, source_created_at) END
                   FROM evidence.items WHERE tenant_id=%s AND evidence_id=ANY(%s::text[])""",
                (str(principal.tenant_id), evidence_ids),
            ).fetchall()
        dates = {str(evidence_id): observed_at for evidence_id, observed_at in rows}
        return {
            version.version_id: latest.isoformat()
            for version in versions
            if (
                latest := max(
                    (
                        dates[str(evidence_id)]
                        for evidence_id in version.supporting_evidence_ids
                        if dates.get(str(evidence_id)) is not None
                    ),
                    default=None,
                )
            )
            is not None
        }

    @staticmethod
    def _summary(
        goal: GoalVersion,
        creation_method: Literal["automatically_extracted", "externally_declared"],
        last_supported_at: str | None = None,
    ) -> ProductGoalSummary:
        return ProductGoalSummary(
            superseded_by_goal_id=goal.superseded_by_goal_id,
            goal_id=goal.goal_id,
            version_id=goal.version_id,
            owner_object_id=goal.owner_object_id,
            desired_state=goal.desired_state,
            standing=goal.standing,
            status=goal.status,
            close_reason=goal.close_reason,
            grounded_object_ids=goal.grounded_object_ids,
            contextual_object_ids=goal.contextual_object_ids,
            source_evidence_ids=tuple(str(value) for value in goal.supporting_evidence_ids),
            updated_at=goal.created_at.isoformat(),
            last_supported_at=last_supported_at,
            creation_method=creation_method,
            presentation_condition=(
                "achieved"
                if goal.status == "closed" and goal.close_reason == "achieved"
                else "unknown"
            ),
        )


class ProductGoalHttpApp:
    """Mount GET /goals and GET /goals/{id}/focus without changing Goal commands."""

    def __init__(
        self,
        service: ProductGoalService,
        *,
        authenticate: Callable[[Mapping[str, str]], PrincipalContext | None],
        owner_object_ids: frozenset[ObjectId],
        company_name: str = "Company",
        evidence_owner_object_ids: frozenset[ObjectId] = frozenset(),
    ) -> None:
        self._service, self._authenticate, self._owners = service, authenticate, owner_object_ids
        self._company_name = company_name
        self._evidence_owners = owner_object_ids | evidence_owner_object_ids

    async def __call__(
        self,
        scope: Mapping[str, Any],
        receive: Callable[[], Awaitable[dict[str, Any]]],
        send: Callable[[dict[str, Any]], Awaitable[None]],
    ) -> None:
        if scope["type"] != "http":
            raise ValueError("Product Goal adapter accepts HTTP only")
        path = str(scope.get("path", ""))
        goal_id: str | None = None
        evidence_id: str | None = None
        route: str | None
        notification_id: str | None = None
        if path == "/goals":
            route = "index"
        elif path in {"/company/home", "/company/projection", "/company/cards"}:
            route = "company_projection"
        elif path == "/company/review-queue":
            route = "review_queue"
        elif path == "/company/context":
            route = "context"
        elif path == "/company/assessment-coverage":
            route = "assessment_coverage"
        elif path == "/events":
            route = "events"
        elif path.startswith("/evidence/"):
            evidence_id = path.removeprefix("/evidence/")
            route = "evidence" if bool(evidence_id) and "/" not in evidence_id else None
        elif path.startswith("/notifications/") and path.endswith("/read"):
            notification_id = path.removeprefix("/notifications/").removesuffix("/read")
            route = "notification_read" if notification_id else None
        elif path.startswith("/goals/") and path.endswith("/home-preference"):
            goal_id = path.removeprefix("/goals/").removesuffix("/home-preference")
            route = "home_preference" if bool(goal_id) and "/" not in goal_id else None
        elif path.startswith("/goals/") and path.endswith("/focus"):
            goal_id = path.removeprefix("/goals/").removesuffix("/focus")
            route = "focus" if bool(goal_id) and "/" not in goal_id else None
        elif path.startswith("/goals/") and path.endswith("/context"):
            goal_id = path.removeprefix("/goals/").removesuffix("/context")
            route = "context" if bool(goal_id) and "/" not in goal_id else None
        else:
            route = None
        if route is None:
            await self._send(send, 404, {"error": "not_found"})
            return
        expected_method = (
            "POST"
            if route == "notification_read"
            else "PUT"
            if route == "home_preference"
            else "GET"
        )
        if scope.get("method") != expected_method:
            await self._send(send, 405, {"error": "method_not_allowed"}, allow=expected_method)
            return
        headers = {
            key.decode("latin-1").lower(): value.decode("latin-1")
            for key, value in scope.get("headers", ())
        }
        try:
            principal = await asyncio.to_thread(self._authenticate, headers)
        except Exception:
            await self._send(send, 500, {"error": "authentication_unavailable"})
            return
        if principal is None:
            await self._send(send, 401, {"error": "authentication_required"})
            return
        try:
            query = parse_qs(scope.get("query_string", b"").decode("utf-8"), strict_parsing=True)
            allowed = (
                {"cursor", "limit", "q", "status", "standing", "pinned"}
                if route in {"index", "company_projection"}
                else {"cursor", "limit"}
                if route in {"review_queue", "context"}
                else {"context"}
                if route == "focus"
                else set()
            )
            if set(query) - allowed or any(len(v) != 1 for v in query.values()):
                raise ValueError("Unsupported query parameters")
            if route == "focus" and query.get("context", ["full"])[0] not in {"brief", "full"}:
                raise ValueError("Unsupported Focus context")
            result: (
                ProductCompanyProjection
                | ProductGoalIndex
                | ProductGoalFocus
                | ProductGoalReviewQueue
            )
            if route == "notification_read":
                assert notification_id is not None
                await asyncio.to_thread(
                    self._service.mark_notification_read,
                    principal,
                    notification_id,
                    owner_object_ids=self._owners,
                )
                await self._send(send, 200, {"notification_id": notification_id, "unread": False})
                return
            if route == "evidence":
                assert evidence_id is not None
                workflow_only = not self._evidence_owners
                source = await asyncio.to_thread(
                    self._service.evidence,
                    principal,
                    evidence_id,
                    workflow_only=workflow_only,
                )
                if source is None:
                    if workflow_only:
                        raise GoalGapDenied("Product company reading is not configured")
                    await self._send(send, 404, {"error": "source_not_found"})
                else:
                    await self._send(send, 200, source.model_dump(mode="json"))
                return
            if route == "home_preference":
                assert goal_id is not None
                body = bytearray()
                while True:
                    message = await receive()
                    body.extend(message.get("body", b""))
                    if len(body) > 16_384:
                        raise ValueError("Preference request is too large")
                    if not message.get("more_body", False):
                        break
                preference = ProductGoalPreference.model_validate_json(body)
                if preference.goal_id != goal_id:
                    raise ValueError("Preference Goal does not match route")
                preference_result = await asyncio.to_thread(
                    self._service.set_goal_preference,
                    principal,
                    goal_id,
                    pinned=preference.pinned,
                    owner_object_ids=self._owners,
                )
                await self._send(send, 200, preference_result.model_dump(mode="json"))
                return
            if route == "events":
                if not self._owners:
                    raise GoalGapDenied("Product company reading is not configured")
                sequence = await asyncio.to_thread(self._service.change_sequence, principal)
                await self._send_event(send, sequence)
                return
            if route == "context":
                context = await asyncio.to_thread(
                    self._service.context,
                    principal,
                    owner_object_ids=self._owners,
                    goal_id=goal_id,
                    cursor=query.get("cursor", [None])[0],
                    limit=int(query.get("limit", ["20"])[0]),
                )
                await self._send(send, 200, context.model_dump(mode="json"))
                return
            if route == "assessment_coverage":
                coverage = await asyncio.to_thread(
                    self._service.assessment_coverage,
                    principal,
                    owner_object_ids=self._owners,
                )
                await self._send(send, 200, coverage)
                return
            if "pinned" in query and query["pinned"][0] not in {"true", "false"}:
                raise ValueError("Unsupported pin filter")
            catalog_filters = {
                "query": query.get("q", [""])[0],
                "status": query.get("status", [None])[0],
                "standing": query.get("standing", [None])[0],
                "pinned": (query["pinned"][0] == "true") if "pinned" in query else None,
            }
            if route == "index":
                result = await asyncio.to_thread(
                    self._service.index,
                    principal,
                    owner_object_ids=self._owners,
                    cursor=query.get("cursor", [None])[0],
                    limit=int(query.get("limit", ["20"])[0]),
                    **catalog_filters,
                )
            elif route == "review_queue":
                result = await asyncio.to_thread(
                    self._service.review_queue,
                    principal,
                    owner_object_ids=self._owners,
                    cursor=query.get("cursor", [None])[0],
                    limit=int(query.get("limit", ["20"])[0]),
                )
            elif route == "company_projection":
                result = await asyncio.to_thread(
                    self._service.company_projection,
                    principal,
                    owner_object_ids=self._owners,
                    company_name=self._company_name,
                    cursor=query.get("cursor", [None])[0],
                    limit=int(query.get("limit", ["20"])[0]),
                    include_state=path != "/company/cards",
                    **catalog_filters,
                )
            else:
                assert goal_id is not None
                result = await asyncio.to_thread(
                    self._service.focus,
                    principal,
                    goal_id,
                    include_state=query.get("context", ["full"])[0] != "brief",
                )
            await self._send(send, 200, result.model_dump(mode="json"))
        except GoalGapDenied:
            await self._send(send, 403, {"error": "goal_read_denied"})
        except (GoalStoreConflict, ValidationError, ValueError, UnicodeError):
            await self._send(send, 400, {"error": "invalid_goal_read"})
        except Exception:
            await self._send(send, 500, {"error": "goal_read_unavailable"})

    @staticmethod
    async def _send_event(
        send: Callable[[dict[str, Any]], Awaitable[None]], publication_sequence: str
    ) -> None:
        body = (
            "retry: 15000\nevent: invalidate\ndata: "
            + json.dumps({"publication_sequence": publication_sequence})
            + "\n\n"
        ).encode()
        await send(
            {
                "type": "http.response.start",
                "status": 200,
                "headers": [
                    (b"content-type", b"text/event-stream"),
                    (b"cache-control", b"no-cache"),
                    (b"content-length", str(len(body)).encode()),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})

    @staticmethod
    async def _send(
        send: Callable[[dict[str, Any]], Awaitable[None]],
        status: int,
        payload: dict[str, Any],
        *,
        allow: str | None = None,
    ) -> None:
        body = json.dumps(payload, separators=(",", ":")).encode()
        headers = [
            (b"content-type", b"application/json; charset=utf-8"),
            (b"content-length", str(len(body)).encode()),
            (b"cache-control", b"no-store"),
            (b"x-content-type-options", b"nosniff"),
        ]
        if allow is not None:
            headers.append((b"allow", allow.encode()))
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": body})


class ProductGoalApiHttpApp:
    """Product host that adds read projections without making the core host depend on product."""

    def __init__(
        self,
        runtime: RuntimeApplication,
        *,
        bearer_secret: SecretStr,
        policy: GoalHostPolicy,
        ask_enabled: bool = True,
        management_creation_enabled: bool = False,
        invoice_access: InvoiceAccess | None = None,
        invoice_review: Any = None,
        invoice_reconciliation: Any = None,
        analytics_access: Mapping[AnalyticsDomain, AnalyticsAccess] | None = None,
        analytics_service: AnalyticsService | None = None,
        commitment_tracking: Any = None,
        staff_questions: Any = None,
        case_planner: Any = None,
        shaurya_workspace: bool = False,
        record_followups_enabled: bool = False,
        shaurya_follow_up_issuer: bool = False,
        reporting_timezone: str = "Asia/Kathmandu",
        workflow_analytics_scopes: Mapping[str, WorkflowAnalyticsScope] | None = None,
        importer_setups: Mapping[str, Mapping[str, PresetSource]] | None = None,
        workflow_read_cases: StaffCaseService | None = None,
    ) -> None:
        self._legacy = GoalApiHttpApp(runtime, bearer_secret=bearer_secret, policy=policy)
        from fyralis.product.runtime_settings import ProductRuntimeSettingsHttpApp

        self._settings = ProductRuntimeSettingsHttpApp(
            runtime.runtime_settings, self._legacy.authenticate
        )
        from fyralis.product.workflow_authoring import ProductWorkflowAuthoringHttpApp

        self._workflow_authoring = ProductWorkflowAuthoringHttpApp(
            runtime.workflow_authoring, authenticate=self._legacy.authenticate
        )
        importer_only = bool(getattr(runtime.work_installation, "import_targets", None))
        self._work = ProductWorkHttpApp(
            None if importer_only else runtime.work,
            authenticate=self._legacy.authenticate,
            management_requests=(
                runtime.answering.product_requests
                if shaurya_workspace and not importer_only
                else None
            ),
            management_actor=policy.actor_object_id,
            management_workflow=runtime.workflow_authoring,
            management_decisions=runtime.decision_service,
        )
        installation = runtime.work_installation
        self._analytics = None
        self._management_ask = None
        workflow_analytics = None
        analytics_reader = None
        analytics_preferences = None
        access = dict(analytics_access or {})
        if access:
            from fyralis.product.analytics import ProductAnalyticsHttpApp

            if analytics_service is None:
                if installation is None:
                    raise ValueError("Analytics requires an installed ERP workspace")
                analytics_service = AnalyticsService(
                    installation.artifacts,
                    can_import=lambda p, domain: (
                        p == policy.principal and access.get(domain) == "import"
                    ),
                )
            service = analytics_service

            def authorize_analytics(p: PrincipalContext, domain: AnalyticsDomain) -> None:
                if p != policy.principal or domain not in access:
                    raise PermissionError("The selected analytics workspace is unavailable")

            if shaurya_workspace and workflow_analytics_scopes:
                from fyralis.product.workflow_workspace_analytics import WorkflowWorkspaceAnalytics

                workflow_analytics = WorkflowWorkspaceAnalytics(
                    service,
                    scopes=workflow_analytics_scopes,
                    authorize=authorize_analytics,
                )

            def read_analytics(
                p: PrincipalContext, context: AnalyticsAskContext
            ) -> AnalyticsResult:
                authorize_analytics(p, context.domain)
                try:
                    return service.query(
                        p,
                        context.domain,
                        as_of=context.as_of,
                        revision=context.revision,
                        filters=context.filters,
                    )
                except AnalyticsNotFound:
                    raise QuestionNotAnswered(
                        "Import an accepted ERP export for this view"
                    ) from None

            def visible_findings(
                p: PrincipalContext, domain: AnalyticsDomain
            ) -> tuple[PreferenceFinding, ...]:
                authorize_analytics(p, domain)
                try:
                    snapshot = service.query(p, domain)
                except AnalyticsNotFound:
                    return ()
                return tuple(
                    PreferenceFinding(
                        finding_id=f.finding_id,
                        category=f.category,
                        amount=f.amount,
                        unit=f.unit,
                        status=f.status,
                        description=f.description,
                        snapshot_revision=snapshot.snapshot.logical_revision,
                        source=f.source,
                        source_rows=f.source_rows,
                    )
                    for f in snapshot.findings
                )

            collections_model = getattr(installation, "workflow_authoring_model", None)
            from fyralis.app import ReceivablesCaseEvidence

            case_evidence = (
                ReceivablesCaseEvidence(
                    runtime.evidence,
                    installation.authority,
                    installation.clock.now,
                    runtime.objects,
                )
                if installation is not None and "receivables" in access
                else None
            )
            analytics_preferences = AnalyticsPreferences(
                runtime.connect,
                visible_findings,
                collection_source=service.collection_source,
                comparison_source=service.comparison_source,
                **({"clock": installation.clock.now} if installation else {}),
                interpret_promise=getattr(collections_model, "interpret_collection_promise", None),
                case_evidence=case_evidence,
            )
            self._analytics = ProductAnalyticsHttpApp(
                service,
                self._legacy.authenticate,
                access,
                preferences=analytics_preferences,
                case_evidence=case_evidence,
            )
            analytics_reader = read_analytics
            from fyralis.app import ManagementBriefing
            from fyralis.product.management_ask import ManagementAsk

            self._management_ask = ManagementAsk(
                runtime.connect,
                ManagementBriefing(
                    service,
                    lambda p: access if p == policy.principal else (),
                    follow_up_context=analytics_preferences.follow_up_context,
                ),
                runtime.answering.management_brief_interpreter,
                writable=ask_enabled and not getattr(installation, "saved_reads_only", False),
            )
        self._invoice_review = invoice_review
        self._invoice_report_feedback = runtime.goal_clarifications
        self._staff_questions = staff_questions
        self._shaurya_workspace = shaurya_workspace
        self._staff_cases = getattr(installation, "staff_cases", None)
        self._staff_case_reviews = None
        self._staff_case_planner = case_planner
        staff_preset_activation = None
        if self._staff_cases is not None:
            from fyralis.app import ActivationReviews

            self._staff_case_reviews = ActivationReviews(
                cast(CompanyWorkInstallation, installation).connect,
                cast(CompanyWorkInstallation, installation).clock.now,
            )
            presets = getattr(installation, "staff_presets", None)
            if presets is not None:
                from fyralis.app import STAFF_PRESET_PREFIX
                from fyralis.product.staff_cases import StaffPresetActivation

                staff_preset_activation = StaffPresetActivation(
                    self._staff_cases,
                    self._staff_case_reviews,
                    presets.preview_plan,
                    {name: presets.title(STAFF_PRESET_PREFIX + name) for name in presets.configs},
                )
            proposer = getattr(runtime.answering, "staff_subscription_proposer", None)
            if (
                case_planner is None
                and proposer is not None
                and runtime.workflow_authoring is not None
            ):
                from fyralis.app import plan_subscription

                self._staff_case_planner = lambda p, aid, text: plan_subscription(
                    runtime.workflow_authoring, p, aid, text, proposer
                )
        self._commitment_tracking = commitment_tracking
        self._invoices = None
        if invoice_access is not None:
            if installation is None:
                raise ValueError("Invoice access requires the native Work installation")
            from fyralis.product.invoices import ProductInvoiceHttpApp

            self._invoices = ProductInvoiceHttpApp(
                installation.artifacts,
                self._legacy.authenticate,
                invoice_access,
                reconciliation=invoice_reconciliation,
            )
        self._work.context = (
            (
                lambda p: {
                    **installation.context(p),
                    "improvement_available": installation.improvement is not None,
                }
            )
            if installation
            else None
        )
        self._work.improvement = installation.read_improvement if installation else None
        upload = installation.upload if installation else None
        if invoice_access is not None:
            from fyralis.app import InvoiceExports

            def invoice_profile_upload(
                p: PrincipalContext, args: UploadRequest, raw: bytes
            ) -> ArtifactRef:
                if args.resource_id in InvoiceExports.managed_resources:
                    raise PermissionError("Use the invoice import or approved report operation")
                return cast(CompanyWorkInstallation, installation).upload(p, args, raw)

            upload = invoice_profile_upload
        self._artifacts = ProductArtifactHttpApp(
            installation.artifacts if installation else None,
            authenticate=self._legacy.authenticate,
            upload=upload,
            import_targets=getattr(installation, "import_targets", None),
            capture=installation.capture if installation else None,
            authorize_read=installation.authorize_artifact_read if installation else None,
        )
        self._goal_work = ProductGoalWorkHttpApp(
            runtime.goal_next, runtime.capability_execution, authenticate=self._legacy.authenticate
        )
        self._demonstrations = ProductDemonstrationHttpApp(
            runtime.demonstrations, authenticate=self._legacy.authenticate
        )
        goal_service = ProductGoalService(
            retrieval=runtime.retrieval,
            goals=runtime.goals,
            gaps=runtime.goal_gaps,
            goal_next=runtime.goal_next,
            graph=runtime.goal_graphs,
            object_states=runtime.object_states,
            connect=runtime.connect,
            authorizer=policy.product_goal_authorizer,
            decision_reader=runtime.decision_service.committed_updates_for_goal,
        )
        self._product = ProductGoalHttpApp(
            goal_service,
            authenticate=self._legacy.authenticate,
            owner_object_ids=policy.product_goal_owner_object_ids,
            company_name=policy.company_name,
            evidence_owner_object_ids=policy.human_report_owner_object_ids,
        )
        self._graph = GoalGraphHttpApp(
            runtime.goal_graphs,
            authenticate=self._legacy.authenticate,
        )
        self._authority = AuthorityBindingHttpApp(
            runtime.authority_binding_service,
            authenticate=self._legacy.authenticate,
        )
        self._decisions = DecisionHttpApp(
            runtime.decision_service,
            authenticate=self._legacy.authenticate,
            actor_object_id=policy.actor_object_id,
        )
        self._personal_goals = PersonGoalHttpApp(
            runtime.person_goals,
            authenticate=self._legacy.authenticate,
            actor_object_id=policy.actor_object_id,
            company_name=policy.company_name,
            core_reader=lambda principal, person: goal_service.personal_projection(
                principal,
                person,
                owner_object_ids=policy.product_goal_owner_object_ids,
            ).model_dump(mode="json"),
        )
        self._delegations = DelegationHttpApp(
            runtime.delegation_service,
            authenticate=self._legacy.authenticate,
            actor_object_id=policy.actor_object_id,
        )
        self._scenarios = ScenarioHttpApp(
            runtime.scenario_service,
            authenticate=self._legacy.authenticate,
            actor_object_id=policy.actor_object_id,
        )
        from fyralis.product.human_inquiries import ProductHumanInquiryHttpApp

        self._human_inquiries = ProductHumanInquiryHttpApp(
            runtime.human_inquiries,
            authenticate=self._legacy.authenticate,
            report_owner_object_ids=policy.human_report_owner_object_ids
            | policy.clarification_owner_object_ids,
            contact_policy=policy.human_contact_policy,
        )
        from fyralis.app import read_understanding
        from fyralis.product.human_inquiries import ProductUnderstandingHttpApp

        read_owners = policy.product_goal_owner_object_ids | policy.human_report_owner_object_ids
        self._understanding = ProductUnderstandingHttpApp(
            lambda p, context: read_understanding(runtime, p, context, read_owners),
            lambda p, query, selected: runtime.human_inquiries.context_options(
                p, read_owners, query, selected, reporting=False
            ),
            authenticate=self._legacy.authenticate,
        )
        self._feedback = ProductFeedbackHttpApp(
            runtime.goal_clarifications,
            authenticate=self._legacy.authenticate,
            owner_object_ids=policy.clarification_owner_object_ids
            | policy.human_report_owner_object_ids,
        )
        self._workflow_workspace = None
        self._workspace_attention = None
        self._record_followups = None
        if shaurya_workspace:
            from fyralis.product.management_delegation import management_delegation_available
            from fyralis.product.workflow_understanding import CaseUnderstandingReader
            from fyralis.product.workflow_workspace import WorkflowWorkspace
            from fyralis.product.workspace_attention import WorkspaceAttention

            read_cases = workflow_read_cases or self._staff_cases
            self._workflow_workspace = WorkflowWorkspace(
                read_cases,
                analytics=workflow_analytics,
                installation=installation,
                importer_setups=importer_setups,
                reporting_timezone=reporting_timezone,
                management_available=lambda principal: management_delegation_available(
                    principal,
                    runtime.work,
                    runtime.answering.product_requests,
                    installation=installation,
                    workflow=runtime.workflow_authoring,
                    can_start=management_creation_enabled,
                ),
                understanding=CaseUnderstandingReader(
                    runtime,
                    read_owners=read_owners,
                    staff_collections=(
                        read_cases.collection_evidence if read_cases is not None else None
                    ),
                    report_owners=(
                        policy.human_report_owner_object_ids | policy.clarification_owner_object_ids
                    ),
                ),
            )
            if record_followups_enabled and staff_questions and staff_questions.channel == "web":
                from fyralis.app import RecordFollowUps
                from fyralis.product.record_followups import WorkspaceFollowUps

                issuer = (
                    staff_questions.actor(policy.principal) if shaurya_follow_up_issuer else None
                )
                store = RecordFollowUps(
                    staff_questions,
                    issuer=issuer,
                    reporting_timezone=reporting_timezone,
                    **({"clock": installation.clock.now} if installation else {}),
                )
                self._record_followups = WorkspaceFollowUps(self._workflow_workspace, store)
            self._workspace_attention = WorkspaceAttention(
                record_followups=(
                    self._record_followups.attention if self._record_followups else None
                ),
                connect=runtime.connect,
                actor_object_id=policy.actor_object_id,
                decisions=runtime.decision_service,
                work=runtime.work,
                workspace=self._workflow_workspace,
                staff_questions=(
                    staff_questions
                    if staff_questions and staff_questions.channel == "simulated_whatsapp"
                    else None
                ),
                web_staff_questions=(
                    staff_questions
                    if staff_questions and staff_questions.channel == "web"
                    else None
                ),
            )
        from fyralis.product.conversation import ProductConversation

        self._ask = ProductAskHttpApp(
            runtime.answering,
            invoice_reader=InvoiceAnswerReader(installation.artifacts)
            if self._invoices is not None and installation is not None
            else None,
            analytics_reader=analytics_reader,
            workspace_reader=(
                self._workflow_workspace.resolve_ask if self._workflow_workspace else None
            ),
            workspace_discovery=self._workflow_workspace,
            cited_original=installation.cited_original
            if shaurya_workspace and installation
            else None,
            follow_up_preferences=analytics_preferences
            if not getattr(installation, "saved_reads_only", False)
            else None,
            staff_presets=staff_preset_activation,
            understanding_reader=lambda p, context: read_understanding(
                runtime, p, context, read_owners
            ),
            understanding_owner_object_ids=read_owners,
            question_config=(
                runtime.answering.product_config if runtime.runtime_settings else None
            ),
            allow_execution=ask_enabled,
            work=runtime.work,
            conversation=ProductConversation(
                runtime.goal_clarifications,
                work=runtime.work,
                workflow_authoring=runtime.workflow_authoring,
                workflow_references=runtime.workflow_authoring.conversation_references
                if runtime.workflow_authoring
                else (lambda p, r: frozenset()),
                owners=policy.clarification_owner_object_ids | policy.human_report_owner_object_ids,
                goal_reader=lambda principal, goal_id: goal_service.focus(
                    principal, goal_id, include_state=False
                ),
            ),
            record_reader=goal_service.ask_saved,
            question_context_reader=goal_service.enrich_question,
            question_goal_selector=goal_service.select_question_goal,
            object_reader=runtime.objects,
            authenticate=self._legacy.authenticate,
            goal_reader=lambda principal, goal_id: goal_service.focus(
                principal, goal_id, include_state=False
            ),
            authorize_goal=goal_service.authorize_private_ask_goal,
            actor_object_id=policy.actor_object_id,
            personal_reader=lambda principal: goal_service.ask_attention(
                principal,
                policy.actor_object_id,
                owner_object_ids=policy.product_goal_owner_object_ids,
                rank_reader=runtime.person_goals.read,
                waiting_reader=lambda principal, person: runtime.decision_service.waiting_on_you(
                    principal, actor_object_id=person
                ),
            ),
            changes_reader=lambda principal, goal_id: goal_service.ask_changes(
                principal,
                goal_id,
                owner_object_ids=policy.product_goal_owner_object_ids,
                company_name=policy.company_name,
            ),
        )
        from fyralis.product.workspace_actions import WorkspaceActions

        # Other transports receive these exact installed owners. The signed
        # principal and native source/review guards still authorize every call.
        self.workspace_actions = WorkspaceActions(
            work=self._work.service,
            authoring=runtime.workflow_authoring,
            presets=staff_preset_activation,
            workspace=self._workflow_workspace,
            follow_ups=self._record_followups,
            attention=self._workspace_attention,
            feedback=runtime.goal_clarifications,
            feedback_owners=policy.human_report_owner_object_ids
            | policy.clarification_owner_object_ids,
            evidence=runtime.evidence,
        )
        self._ask.workspace_actions = self.workspace_actions
        self.ask_application = self._ask

        from fyralis_gateway_web import WebChannel

        from fyralis.app.gateway_runtime import web_installation_identity
        from fyralis.product.gateway_application import ProductGatewayApplication

        # This stable binding identifies the configured host, not a browser session.
        # Native authentication remains decisive for every forwarded exchange.
        self.web_channel = WebChannel(
            web_installation_identity(
                policy.principal,
                str(policy.actor_object_id) if policy.actor_object_id is not None else None,
            ),
            policy.principal,
            ProductGatewayApplication(
                self._ask,
                workspace_actions=self.workspace_actions,
                native_http=self._native_dispatch,
            ),
        )

    async def __call__(
        self,
        scope: Mapping[str, Any],
        receive: Callable[[], Awaitable[dict[str, Any]]],
        send: Callable[[dict[str, Any]], Awaitable[None]],
    ) -> None:
        if scope["type"] != "http":
            await self._native_dispatch(scope, receive, send)
            return
        await self.web_channel(scope, receive, send)

    async def _native_dispatch(
        self,
        scope: Mapping[str, Any],
        receive: Callable[[], Awaitable[dict[str, Any]]],
        send: Callable[[dict[str, Any]], Awaitable[None]],
    ) -> None:
        path = str(scope.get("path", ""))
        parts = path.strip("/").split("/")
        if scope["type"] == "http" and parts[:2] == ["workspace", "follow-ups"]:
            from fyralis.product.record_followups import WorkspaceFollowUps, follow_up_response

            principal = self._legacy.authenticate(
                {
                    key.decode("latin-1").lower(): value.decode("latin-1")
                    for key, value in scope.get("headers", ())
                }
            )
            await follow_up_response(
                cast(WorkspaceFollowUps, self._record_followups), principal, scope, receive, send
            )
            return
        if scope["type"] == "http" and parts[:2] == ["workspace", "attention"]:
            if self._workspace_attention is None:
                await ProductAskHttpApp._send(send, 404, {"error": "workspace_unavailable"})
                return
            from fyralis.product.workspace_attention import attention_response

            principal = self._legacy.authenticate(
                {
                    k.decode("latin-1").lower(): v.decode("latin-1")
                    for k, v in scope.get("headers", ())
                }
            )
            await attention_response(self._workspace_attention, principal, scope, receive, send)
            return
        if scope["type"] == "http" and parts[:2] == ["work", "staff-cases"]:
            from fyralis.product.staff_cases import staff_case_response

            principal = self._legacy.authenticate(
                {
                    k.decode("latin-1").lower(): v.decode("latin-1")
                    for k, v in scope.get("headers", ())
                }
            )
            if (
                len(parts) > 2
                and parts[2] in {"workspace", "setup"}
                and not self._shaurya_workspace
            ):
                await ProductAskHttpApp._send(send, 404, {"error": "workspace_unavailable"})
                return
            await staff_case_response(
                self._staff_cases,
                self._staff_case_reviews,
                self._staff_case_planner,
                principal,
                scope,
                receive,
                send,
                workspace=self._workflow_workspace,
            )
            return
        if scope["type"] == "http" and parts[:2] in (
            ["work", "staff-questions"],
            ["work", "web-staff-questions"],
        ):
            from fyralis.product.staff_questions import staff_question_response

            principal = self._legacy.authenticate(
                {
                    k.decode("latin-1").lower(): v.decode("latin-1")
                    for k, v in scope.get("headers", ())
                }
            )
            await staff_question_response(self._staff_questions, principal, scope, receive, send)
            return
        if scope["type"] == "http" and (
            parts[:2] in (["ask", "commitments"], ["work", "commitments"])
        ):
            if self._commitment_tracking is None:
                await ProductAskHttpApp._send(send, 403, {"error": "commitment_access_denied"})
            else:
                from fyralis.product.commitments import commitment_response

                principal = self._legacy.authenticate(
                    {
                        k.decode("latin-1").lower(): v.decode("latin-1")
                        for k, v in scope.get("headers", ())
                    }
                )
                if principal is None:
                    await ProductAskHttpApp._send(send, 401, {"error": "authentication_required"})
                else:
                    await commitment_response(
                        self._commitment_tracking, principal, scope, receive, send
                    )
            return
        if scope["type"] == "http" and path == "/ask/management":
            if self._management_ask is None:
                await ProductAskHttpApp._send(
                    send, 403, {"error": "management_brief_access_denied"}
                )
            else:
                principal = self._legacy.authenticate(
                    {
                        k.decode("latin-1").lower(): v.decode("latin-1")
                        for k, v in scope.get("headers", ())
                    }
                )
                if principal is None:
                    await ProductAskHttpApp._send(send, 401, {"error": "authentication_required"})
                else:
                    await self._management_ask.respond(principal, scope, receive, send)
            return
        if scope["type"] == "http" and path.startswith("/analytics/"):
            if self._analytics is None:
                await ProductAskHttpApp._send(send, 403, {"error": "analytics_access_denied"})
            else:
                await self._analytics(scope, receive, send)
            return
        if (
            scope["type"] == "http"
            and path.startswith("/jagadamba/whatsapp/intake")
            and self._invoice_review is not None
            and (self._invoices is not None or path.endswith("/report"))
        ):
            headers = {
                key.decode("latin-1").lower(): value.decode("latin-1")
                for key, value in scope.get("headers", ())
            }
            principal = self._legacy.authenticate(headers)
            if principal is None:
                await ProductAskHttpApp._send(send, 401, {"error": "authentication_required"})
                return
            if await self._invoice_review.handle(
                scope, receive, send, principal, feedback=self._invoice_report_feedback
            ):
                return
        if scope["type"] == "http" and self._invoices is not None:
            if path == "/invoices" or path.startswith("/invoices/"):
                await self._invoices(scope, receive, send)
                return
            if scope.get("method") in {"POST", "PUT", "PATCH", "DELETE"} and parts[0] == "goals":
                await ProductAskHttpApp._send(send, 403, {"error": "goal_actions_unavailable"})
                return
        if scope["type"] == "http" and path == "/runtime-settings":
            await self._settings(scope, receive, send)
            return
        if (
            scope["type"] == "http"
            and len(parts) in {4, 5}
            and parts[0] == "goals"
            and parts[2] == "pursuits"
        ):
            await self._goal_work(scope, receive, send)
            return
        if (
            scope["type"] == "http"
            and len(parts) == 5
            and parts[0] == "goals"
            and parts[2] == "next"
            and parts[4] == "work"
        ):
            await self._goal_work(scope, receive, send)
            return
        if scope["type"] == "http" and path.startswith("/workflows/authoring/"):
            await self._workflow_authoring(scope, receive, send)
            return
        if scope["type"] == "http" and (
            path == "/demonstrations" or path.startswith("/demonstrations/")
        ):
            await self._demonstrations(scope, receive, send)
            return
        if scope["type"] == "http" and (path == "/work" or path.startswith("/work/")):
            await self._work(scope, receive, send)
            return
        if scope["type"] == "http" and (path == "/artifacts" or path.startswith("/artifacts/")):
            await self._artifacts(scope, receive, send)
            return
        if scope["type"] == "http" and path in {"/understanding", "/understanding/context"}:
            await self._understanding(scope, receive, send)
            return
        if scope["type"] == "http" and (
            path.startswith("/media/")
            or path == "/human-questions"
            or path.startswith("/human-questions/")
            or (path == "/human-reports" or path.startswith("/human-reports/"))
        ):
            await self._human_inquiries(scope, receive, send)
            return
        if scope["type"] == "http" and path == "/ask/feedback":
            await self._feedback(scope, receive, send)
            return
        if scope["type"] == "http" and path == "/company/personal-goals":
            await self._personal_goals(scope, receive, send)
            return
        if scope["type"] == "http" and (path == "/ask" or path.startswith("/ask/")):
            await self._ask(scope, receive, send)
            return
        if scope["type"] == "http" and (path == "/delegations" or path.startswith("/delegations/")):
            await self._delegations(scope, receive, send)
            return
        if scope["type"] == "http" and (path == "/scenarios" or path.startswith("/scenarios/")):
            await self._scenarios(scope, receive, send)
            return
        if scope["type"] == "http" and (
            path == "/waiting-on-you"
            or path.startswith("/decisions/")
            or ("/decisions/" in path and path.startswith("/goals/"))
        ):
            await self._decisions(scope, receive, send)
            return
        if scope["type"] == "http" and (
            (path == "/goals" and scope.get("method") == "GET")
            or (path == "/company/home" and scope.get("method") == "GET")
            or (path == "/company/cards" and scope.get("method") == "GET")
            or (path == "/company/context" and scope.get("method") == "GET")
            or (path == "/company/assessment-coverage" and scope.get("method") == "GET")
            or (path == "/company/projection" and scope.get("method") == "GET")
            or (path == "/company/review-queue" and scope.get("method") == "GET")
            or (path == "/events" and scope.get("method") == "GET")
            or (path.startswith("/evidence/") and scope.get("method") == "GET")
            or (path.startswith("/notifications/") and path.endswith("/read"))
            or (path.startswith("/goals/") and path.endswith("/focus"))
            or (path.startswith("/goals/") and path.endswith("/context"))
            or (path.startswith("/goals/") and path.endswith("/home-preference"))
        ):
            await self._product(scope, receive, send)
            return
        if scope["type"] == "http" and scope.get("method") == "PUT":
            path_parts = str(scope.get("path", "")).split("/")
            if len(path_parts) == 5 and path_parts[3] in {"relations", "routes"}:
                await self._graph(scope, receive, send)
                return
            if len(path_parts) == 5 and path_parts[3] == "authority":
                await self._authority(scope, receive, send)
                return
        await self._legacy(scope, receive, send)


class ProductGoalBrowserHttpApp(ProductBrowserSessionApp):
    """Ready-to-mount browser host with cookie/CSRF and the full product API."""

    def __init__(
        self,
        runtime: RuntimeApplication,
        *,
        bearer_secret: SecretStr,
        policy: GoalHostPolicy,
        origin: str,
        secure_cookie: bool = True,
        operation_availability: Mapping[str, bool] | None = None,
        direct_local_access: bool = False,
        require_session_context: bool = False,
        release_id: str | None = None,
        invoice_access: InvoiceAccess | None = None,
        invoice_review: Any = None,
        invoice_reconciliation: Any = None,
        analytics_access: Mapping[AnalyticsDomain, AnalyticsAccess] | None = None,
        analytics_service: AnalyticsService | None = None,
        commitment_tracking: Any = None,
        staff_questions: Any = None,
        case_planner: Any = None,
        shaurya_workspace: bool = False,
        shaurya_workflow_home: bool = False,
        shaurya_morning_brief: bool = False,
        shaurya_follow_up_issuer: bool = False,
        reporting_timezone: str = "Asia/Kathmandu",
        workflow_analytics_scopes: Mapping[str, WorkflowAnalyticsScope] | None = None,
        importer_setups: Mapping[str, Mapping[str, PresetSource]] | None = None,
        workflow_read_cases: StaffCaseService | None = None,
    ) -> None:
        operations, owner_options = product_availability(runtime, policy)
        if runtime.runtime_settings is not None:
            operations["runtime_settings"] = runtime.runtime_settings.permitted(policy.principal)
        if operation_availability is not None:
            operations = {
                name: permitted and operation_availability.get(name, permitted)
                for name, permitted in operations.items()
            }
        if getattr(runtime.work_installation, "import_targets", None):
            operations.update(ask=False, work=False, work_navigation=False)
        if shaurya_workspace:
            operations["shaurya_workspace"] = True
            if direct_local_access and shaurya_workflow_home:
                operations["shaurya_workflow_home"] = True
            if shaurya_morning_brief:
                operations["shaurya_morning_brief"] = True
        record_followups_enabled = bool(
            shaurya_workspace
            and require_session_context
            and staff_questions
            and staff_questions.channel == "web"
            and not getattr(runtime.work_installation, "saved_reads_only", False)
        )
        can_issue_followups = bool(
            record_followups_enabled
            and shaurya_follow_up_issuer
            and getattr(runtime.work_installation, "staff_cases", None)
        )
        if can_issue_followups:
            operations["shaurya_follow_up_issuer"] = True
        if (
            workflow_read_cases is not None
            or getattr(runtime.work_installation, "staff_cases", None) is not None
        ):
            operations["staff_case_subscriptions"] = True
        if staff_questions is not None:
            staff_questions.actor(policy.principal)
            channel_key = (
                "web_staff_questions"
                if staff_questions.channel == "web"
                else "simulated_staff_questions"
            )
            operations.update({channel_key: True, "work_navigation": True})
        if commitment_tracking is not None:
            try:
                member = commitment_tracking.member(policy.principal)
            except PermissionError:
                pass
            else:
                operations.update(
                    commitment_tracking=True, commitment_review=member.lead, work_navigation=True
                )
        if invoice_access is not None:
            operations.update(
                invoices=True,
                invoice_import=invoice_access == "import",
                invoice_review=invoice_review is not None,
                invoice_reconcile=invoice_reconciliation is not None,
                goal_create=False,
            )
        if analytics_access:
            operations.update(analytics=True, management_brief=True, goal_create=False)
            for domain, access in analytics_access.items():
                operations["analytics_" + domain] = True
                operations["analytics_import_" + domain] = access == "import"
                operations["analytics_preferences_" + domain] = True
        capability_options: tuple[dict[str, str], ...] = ()
        if (
            operations.get("capability_requests")
            and policy.capability_provider_object_id is not None
        ):
            provider = runtime.objects.get(
                policy.principal.tenant_id, policy.capability_provider_object_id, policy.principal
            )
            if provider is not None:
                capability_options = (
                    {"object_id": str(provider.object_id), "name": provider.canonical_name},
                )
        super().__init__(
            ProductGoalApiHttpApp(
                runtime,
                bearer_secret=bearer_secret,
                policy=policy,
                ask_enabled=operations["ask"],
                management_creation_enabled=operations["ask"] and operations["work"],
                invoice_access=invoice_access,
                invoice_review=invoice_review,
                invoice_reconciliation=invoice_reconciliation,
                analytics_access=analytics_access,
                analytics_service=analytics_service,
                commitment_tracking=commitment_tracking,
                staff_questions=staff_questions,
                case_planner=case_planner,
                shaurya_workspace=shaurya_workspace,
                record_followups_enabled=record_followups_enabled,
                shaurya_follow_up_issuer=can_issue_followups,
                reporting_timezone=reporting_timezone,
                workflow_analytics_scopes=workflow_analytics_scopes,
                importer_setups=importer_setups,
                workflow_read_cases=workflow_read_cases,
            ),
            bearer_secret=bearer_secret,
            origin=origin,
            secure_cookie=secure_cookie,
            actor_object_id=None if policy.actor_object_id is None else str(policy.actor_object_id),
            operation_availability=operations,
            company_name=policy.company_name if shaurya_workspace else None,
            reporting_timezone=reporting_timezone if shaurya_workspace else None,
            goal_owner_options=owner_options if operations["goal_create"] else (),
            direct_local_access=direct_local_access,
            capability_provider_options=capability_options,
            identity=BrowserIdentity(
                tenant_id=str(policy.principal.tenant_id),
                principal_id=str(policy.principal.principal_id),
                actor_object_id=None
                if policy.actor_object_id is None
                else str(policy.actor_object_id),
                policy_revision=hashlib.sha256(policy.model_dump_json().encode()).hexdigest(),
            ),
            require_session_context=require_session_context,
            release_id=release_id,
        )
