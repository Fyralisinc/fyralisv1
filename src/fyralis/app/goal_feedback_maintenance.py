"""Bounded native processing of attributed Goal feedback before derived maintenance."""

from collections.abc import Callable
from typing import Any, Literal

from psycopg.rows import dict_row

from fyralis.app.compose import RuntimeApplication
from fyralis.app.goal_feedback import GOAL_FEEDBACK_SOURCES as _SOURCES
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.foundation import Contract, EvidenceId, ObjectId, PrincipalContext, RunId
from fyralis.semantic_loop import GoalVersion, RunCapability


class GoalFeedbackMaintenanceResult(Contract):
    status: Literal["idle", "completed", "pending", "needs_attention", "failed"]
    processed: int = 0
    refreshes_requested: int = 0
    pending: bool = False
    evidence_ids: tuple[str, ...] = ()
    batch_ids: tuple[str, ...] = ()
    error: str | None = None
    pending_evidence_id: str | None = None
    pending_batch_id: str | None = None


class GoalFeedbackMaintenance:
    """Discover only native feedback in an explicitly authorized source-processing scope.

    Each source uses the existing shared runner with stable single-source membership. A prior
    unfinished batch requires explicit recovery: its database receipt cannot distinguish an
    operator pause from a crash. Completed publication may finish native acknowledgement.
    """

    def __init__(
        self,
        app: RuntimeApplication,
        runner: SharedIdentityBatchRunner,
        *,
        owner_object_ids: frozenset[ObjectId],
        authorizer: Callable[[PrincipalContext, GoalVersion], bool],
    ) -> None:
        if not owner_object_ids:
            raise ValueError("Feedback maintenance requires an explicit Goal owner scope")
        if not {RunCapability.SEARCH, RunCapability.OBJECT_STATE} <= app.normal_write_capabilities:
            raise ValueError("Feedback maintenance requires native source-processing capabilities")
        self._app, self._runner = app, runner
        self._owners, self._authorize = owner_object_ids, authorizer

    def run_once(
        self,
        principal: PrincipalContext,
        *,
        goal_ids: tuple[str, ...] = (),
        limit: int = 1,
    ) -> GoalFeedbackMaintenanceResult:
        if not 1 <= limit <= 16:
            raise ValueError("Feedback maintenance limit must be between 1 and 16")
        processed: list[str] = []
        batches: list[str] = []
        refreshes_requested = 0

        def result(
            status: Literal["idle", "completed", "pending", "needs_attention", "failed"],
            *,
            pending: bool = False,
            error: str | None = None,
            pending_evidence_id: str | None = None,
            pending_batch_id: str | None = None,
        ) -> GoalFeedbackMaintenanceResult:
            return GoalFeedbackMaintenanceResult(
                status=status,
                processed=len(processed),
                pending=pending,
                evidence_ids=tuple(processed),
                batch_ids=tuple(batches),
                error=error,
                refreshes_requested=refreshes_requested,
                pending_evidence_id=pending_evidence_id,
                pending_batch_id=pending_batch_id,
            )

        try:
            refreshes_requested += self._request_completed_refreshes(principal, goal_ids, limit)
        except Exception as error:
            return result("needs_attention", pending=True, error=type(error).__name__)
        for _ in range(limit):
            candidate = self._candidate(principal, goal_ids)
            if candidate is None:
                pending = bool(self._completed_refresh_candidates(principal, goal_ids, 1))
                return result(
                    "pending"
                    if pending
                    else "completed"
                    if processed or refreshes_requested
                    else "idle",
                    pending=pending,
                )
            source = EvidenceId(candidate["evidence_id"])
            if not self._authorized(principal, source, candidate["attributes"]):
                return result("needs_attention", pending=True, error="feedback_scope_unavailable")
            if candidate["batch_status"] in {"running", "retryable"}:
                return result(
                    "needs_attention",
                    pending=True,
                    error="existing_feedback_batch_requires_explicit_recovery",
                    pending_evidence_id=str(source),
                    pending_batch_id=candidate["batch_id"],
                )
            if candidate["batch_status"] == "failed":
                return result(
                    "failed",
                    pending=True,
                    error="feedback_batch_failed",
                    pending_evidence_id=str(source),
                    pending_batch_id=candidate["batch_id"],
                )
            if candidate["leased"]:
                return result(
                    "needs_attention",
                    pending=True,
                    error="feedback_route_is_leased",
                    pending_evidence_id=str(source),
                )
            try:
                outcome = self._runner.run(
                    principal,
                    (source,),
                    route_event_ids=(candidate["event_id"],)
                    if candidate["identity_ready"]
                    else None,
                )
            except Exception as error:
                return result(
                    "failed",
                    pending=True,
                    error=type(error).__name__,
                    pending_evidence_id=str(source),
                )
            batches.append(outcome.batch.batch_id)
            if not outcome.acknowledged or outcome.batch.status != "complete":
                return result(
                    "failed",
                    pending=True,
                    error="feedback_assimilation_incomplete",
                    pending_evidence_id=str(source),
                    pending_batch_id=outcome.batch.batch_id,
                )
            processed.append(str(source))
            try:
                refreshes_requested += self._request_completed_refreshes(principal, goal_ids, limit)
            except Exception as error:
                return result("needs_attention", pending=True, error=type(error).__name__)
        pending = self._candidate(principal, goal_ids) is not None or bool(
            self._completed_refresh_candidates(principal, goal_ids, 1)
        )
        return result("pending" if pending else "completed", pending=pending)

    def _request_completed_refreshes(
        self, principal: PrincipalContext, goal_ids: tuple[str, ...], limit: int
    ) -> int:
        # A valid report can leave State unchanged. Its native completion still warrants an
        # assessment. Existing command receipts close the acknowledgement/scheduling crash gap.
        rows = self._completed_refresh_candidates(principal, goal_ids, limit)
        for row in rows:
            if not self._authorized(principal, EvidenceId(row["evidence_id"]), row["attributes"]):
                raise PermissionError("Completed feedback is no longer authorized")
            self._app.goal_gaps.request_automatic_refresh(principal, row["goal_id"], row["command"])
        return len(rows)

    def _completed_refresh_candidates(
        self, principal: PrincipalContext, goal_ids: tuple[str, ...], limit: int
    ) -> list[dict[str, Any]]:
        with self._app.connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            return cursor.execute(
                """SELECT item.evidence_id,attrs.value AS attributes,goal.goal_id,
                          'feedback:'||item.evidence_id||':'||goal.goal_id AS command
                   FROM evidence.items item
                   CROSS JOIN LATERAL (
                     SELECT jsonb_object_agg(pair->>0,pair->>1) AS value
                     FROM jsonb_array_elements(item.attributes) pair
                   ) attrs
                   JOIN semantic_runs.goal_entries entry ON entry.tenant_id=item.tenant_id
                   JOIN semantic_runs.goal_versions goal
                     ON goal.tenant_id=entry.tenant_id AND goal.goal_id=entry.goal_id
                     AND goal.version=entry.current_version
                   WHERE item.tenant_id=%s AND item.source_instance_id=ANY(%s)
                     AND item.access_compartments <@ %s::text[]
                     AND attrs.value->>'authenticated_principal_id'=%s
                     AND goal.record->>'owner_object_id'=ANY(%s)
                     AND goal.record->>'status'='active'
                     AND (goal.goal_id=attrs.value->>'goal_id' OR goal.goal_id=ANY(
                       string_to_array(attrs.value->>'related_goal_ids',',')))
                     AND (cardinality(%s::text[])=0 OR goal.goal_id=ANY(%s))
                     AND EXISTS (
                       SELECT 1 FROM workflow_assimilation.batch_members member
                       JOIN workflow_assimilation.batches batch
                         USING (tenant_id,batch_id)
                       JOIN evidence.route_outbox route
                         ON route.tenant_id=member.tenant_id AND route.event_id=member.event_id
                       WHERE member.tenant_id=item.tenant_id
                         AND member.evidence_id=item.evidence_id
                         AND batch.status='complete' AND route.status='published')
                     AND NOT EXISTS (
                       SELECT 1 FROM evidence.route_outbox route
                       WHERE route.tenant_id=item.tenant_id AND route.evidence_id=item.evidence_id
                         AND route.semantic_route='assimilate' AND route.status<>'published')
                     AND NOT EXISTS (
                       SELECT 1 FROM semantic_runs.goal_gap_refreshes refresh
                       WHERE refresh.tenant_id=item.tenant_id AND refresh.principal_id=%s
                         AND refresh.command_id=
                           'automatic:feedback:'||item.evidence_id||':'||goal.goal_id)
                   ORDER BY item.evidence_sequence,goal.goal_id LIMIT %s""",
                (
                    str(principal.tenant_id),
                    list(_SOURCES),
                    sorted(principal.compartments),
                    str(principal.principal_id),
                    sorted(map(str, self._owners)),
                    list(goal_ids),
                    list(goal_ids),
                    str(principal.principal_id),
                    limit,
                ),
            ).fetchall()

    def _authorized(
        self, principal: PrincipalContext, source: EvidenceId, attributes: dict[str, str]
    ) -> bool:
        if self._app.evidence.get(principal.tenant_id, source, principal) is None:
            return False
        goal_id = attributes.get("goal_id")
        ids = (
            (goal_id,)
            if goal_id
            else tuple(
                value for value in attributes.get("related_goal_ids", "").split(",") if value
            )
        )
        snapshot = self._app.retrieval.freeze_snapshot(
            principal.tenant_id, principal, RunId("goal-feedback-authorization")
        )
        goals = self._app.goals.load(principal.tenant_id, principal, snapshot, goal_ids=ids).goals
        return (
            bool(ids)
            and {goal.goal_id for goal in goals} == set(ids)
            and all(
                goal.owner_object_id in self._owners and self._authorize(principal, goal)
                for goal in goals
            )
        )

    def _candidate(
        self, principal: PrincipalContext, goal_ids: tuple[str, ...]
    ) -> dict[str, Any] | None:
        with self._app.connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            return cursor.execute(
                """SELECT route.event_id,route.evidence_id,route.identity_ready,
                          route.status='processing' AND route.lease_until>clock_timestamp()
                            AS leased,
                          attrs.value AS attributes,batch.status AS batch_status,batch.batch_id
                   FROM evidence.route_outbox route
                   JOIN evidence.items item USING(tenant_id,evidence_id)
                   CROSS JOIN LATERAL (
                     SELECT jsonb_object_agg(pair->>0,pair->>1) AS value
                     FROM jsonb_array_elements(item.attributes) pair
                   ) attrs
                   LEFT JOIN workflow_assimilation.batch_members member
                     ON member.tenant_id=route.tenant_id AND member.event_id=route.event_id
                   LEFT JOIN workflow_assimilation.batches batch
                     ON batch.tenant_id=member.tenant_id AND batch.batch_id=member.batch_id
                   WHERE route.tenant_id=%s AND route.status<>'published'
                     AND route.semantic_route='assimilate'
                     AND route.reassessment_of_event_id IS NULL
                     AND item.source_instance_id=ANY(%s)
                     AND item.access_compartments <@ %s::text[]
                     AND attrs.value->>'authenticated_principal_id'=%s
                     AND EXISTS (
                       SELECT 1 FROM semantic_runs.goal_entries entry
                       JOIN semantic_runs.goal_versions goal
                         ON goal.tenant_id=entry.tenant_id AND goal.goal_id=entry.goal_id
                         AND goal.version=entry.current_version
                       WHERE entry.tenant_id=route.tenant_id
                         AND goal.record->>'owner_object_id'=ANY(%s)
                         AND (goal.goal_id=attrs.value->>'goal_id' OR goal.goal_id=ANY(
                           string_to_array(attrs.value->>'related_goal_ids',',')))
                         AND (cardinality(%s::text[])=0 OR goal.goal_id=ANY(%s)))
                   ORDER BY route.created_at,route.event_id LIMIT 1""",
                (
                    str(principal.tenant_id),
                    list(_SOURCES),
                    sorted(principal.compartments),
                    str(principal.principal_id),
                    sorted(map(str, self._owners)),
                    list(goal_ids),
                    list(goal_ids),
                ),
            ).fetchone()
