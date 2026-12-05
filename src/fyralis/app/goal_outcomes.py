"""On-demand outcome assessment, immutable history and ordinary Goal Gap follow-up."""

import json
from collections.abc import Callable
from typing import Any, Literal

from psycopg import Connection
from psycopg.errors import SerializationFailure, UniqueViolation
from psycopg.types.json import Jsonb

from fyralis.answering import (
    FrozenGoalOutcome,
    GoalExpectationRead,
    GoalOutcomeConflict,
    GoalOutcomeDenied,
    GoalOutcomeEvaluateRequest,
    GoalOutcomeObservationRequest,
    GoalOutcomeRun,
    PostgresGoalGapStore,
    PostgresGoalNextStore,
    PostgresGoalOutcomeStore,
    QuestionAnsweringService,
    QuestionRequest,
    ReleasedGoalNext,
    ReleasedQuestionAnswer,
    gap_principal_digest,
)
from fyralis.app.goal_declarations import GoalDeclarationAuthorizer
from fyralis.app.goal_feedback import (
    _original_packet_config,
    authorize_inputs,
    load_feedback_sources,
    lock_feedback,
    next_inputs,
    release_inputs,
    unique_inputs,
)
from fyralis.app.goal_gaps import GoalGapAuthorizer, GoalGapService
from fyralis.app.goal_next_acceptance import check_next_changes, lock_next_inputs
from fyralis.foundation import (
    Clock,
    EvidenceId,
    FyralisError,
    ObjectId,
    PrincipalContext,
    RunId,
    SystemClock,
)
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop import SemanticExecutionConfig, goal_digest


class GoalOutcomeService:
    def __init__(
        self,
        connect: Callable[[], Connection[Any]],
        *,
        answering: QuestionAnsweringService,
        retrieval: PostgresRetrieval,
        gaps: GoalGapService,
        config: SemanticExecutionConfig,
        authorizer: GoalGapAuthorizer | None = None,
        observation_authorizer: GoalDeclarationAuthorizer | None = None,
        clock: Clock | None = None,
    ) -> None:
        self.pursuit_guard: Callable[[PrincipalContext, str], None] | None = None
        self._connect, self._answering, self._retrieval = connect, answering, retrieval
        self._gaps, self._config, self._authorizer = gaps, config, authorizer
        self._clock = clock or SystemClock()
        self._observation_authorizer = observation_authorizer
        self._store, self._next = PostgresGoalOutcomeStore(connect), PostgresGoalNextStore(connect)

    def _load(
        self, principal: PrincipalContext, goal_id: str, expectation_id: str
    ) -> tuple[dict[str, Any], ReleasedGoalNext]:
        row = self._store.expectation(principal, expectation_id)
        if row is None or row["goal_id"] != goal_id:
            raise GoalOutcomeDenied("Expectation is absent or inaccessible")
        baseline_row = self._next.get(principal, run_id=row["next_run_id"])
        if baseline_row is None:
            raise GoalOutcomeDenied("Expectation origin is inaccessible")
        baseline = self._next.released(baseline_row)
        try:
            authorize_inputs(self._answering, principal, next_inputs(baseline))
        except (FyralisError, PermissionError) as error:
            raise GoalOutcomeDenied("Expectation original inputs are inaccessible") from error
        return row, baseline

    def maintain(
        self, principal: PrincipalContext, *, limit: int = 1, goal_ids: tuple[str, ...] = ()
    ) -> tuple[int, int]:
        """Evaluate changed observations/review timers and recover exact saved receipts."""
        from fyralis.app.goal_outcome_maintenance import maintain_outcomes

        return maintain_outcomes(self, principal, limit=limit, goal_ids=goal_ids)

    def read(
        self, principal: PrincipalContext, goal_id: str, expectation_id: str
    ) -> GoalExpectationRead:
        row, _ = self._load(principal, goal_id, expectation_id)
        latest = (
            self.read_evaluation(principal, goal_id, expectation_id, row["latest_assessment_id"])
            if row["latest_assessment_id"]
            else None
        )
        return GoalExpectationRead(
            expectation=self._store.payload(row),
            status=row["status"],
            latest_assessment_id=row["latest_assessment_id"],
            latest_assessment=latest,
        )

    def list(
        self, principal: PrincipalContext, goal_id: str, *, cursor: str = "", limit: int = 20
    ) -> dict[str, Any]:
        if not 1 <= limit <= 100:
            raise ValueError("Limit must be between 1 and 100")
        self._gaps.get(principal, goal_id)
        # Return only authorized IDs as cursors; fixed scan bound never exposes skipped counts.
        with self._connect() as conn:
            ids = conn.execute(
                "SELECT expectation_id FROM semantic_runs.goal_expectations "
                "WHERE tenant_id=%s AND principal_id=%s AND goal_id=%s AND expectation_id>%s "
                "ORDER BY expectation_id LIMIT 256",
                (str(principal.tenant_id), str(principal.principal_id), goal_id, cursor),
            ).fetchall()
        items = []
        for (eid,) in ids:
            try:
                value = self.read(principal, goal_id, eid)
            except GoalOutcomeDenied:
                continue
            items.append(value)
            if len(items) == limit:
                break
        return {
            "items": [item.model_dump(mode="json") for item in items],
            "next_cursor": items[-1].expectation.expectation_id if len(items) == limit else None,
            "complete": False,
        }

    def history(
        self,
        principal: PrincipalContext,
        goal_id: str,
        expectation_id: str,
        *,
        cursor: str = "",
        limit: int = 20,
    ) -> dict[str, Any]:
        self._load(principal, goal_id, expectation_id)
        if not 1 <= limit <= 100:
            raise ValueError("Limit must be between 1 and 100")
        with self._connect() as conn:
            ids = conn.execute(
                "SELECT assessment_id FROM semantic_runs.goal_outcome_assessments "
                "WHERE tenant_id=%s AND principal_id=%s AND expectation_id=%s AND assessment_id>%s "
                "ORDER BY assessment_id LIMIT 256",
                (str(principal.tenant_id), str(principal.principal_id), expectation_id, cursor),
            ).fetchall()
        items = []
        for (aid,) in ids:
            try:
                items.append(self.read_evaluation(principal, goal_id, expectation_id, aid))
            except GoalOutcomeDenied:
                continue
            if len(items) == limit:
                break
        return {
            "items": [item.model_dump(mode="json") for item in items],
            "next_cursor": items[-1].assessment_id if len(items) == limit else None,
            "complete": False,
        }

    def observations(
        self,
        principal: PrincipalContext,
        goal_id: str,
        expectation_id: str,
        *,
        cursor: str = "",
        limit: int = 20,
    ) -> dict[str, Any]:
        """Read bounded original reports so a person can select an explicit correction."""
        from fyralis.evidence import EvidenceLedger
        from fyralis.objects import ObjectRegistry

        if not 1 <= limit <= 50 or (cursor and (not cursor.isdecimal() or int(cursor) < 1)):
            raise ValueError("Observation pagination is invalid")
        self._load(principal, goal_id, expectation_id)
        goal = self._gaps.get(principal, goal_id).goal
        grant = (
            None
            if self._observation_authorizer is None
            else self._observation_authorizer(principal, goal.owner_object_id)
        )
        can_correct = grant is not None and grant.required_compartments <= principal.compartments
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT evidence_id,evidence_sequence FROM evidence.items "
                "WHERE tenant_id=%s AND source_instance_id='fyralis:human-goal-outcomes:v1' "
                "AND attributes @> %s AND access_compartments <@ %s "
                + ("AND evidence_sequence < %s " if cursor else "")
                + "ORDER BY evidence_sequence DESC LIMIT %s",
                (
                    str(principal.tenant_id),
                    Jsonb([["goal_id", goal_id], ["expectation_id", expectation_id]]),
                    sorted(principal.compartments),
                    *((int(cursor),) if cursor else ()),
                    limit + 1,
                ),
            ).fetchall()
        ledger = EvidenceLedger(self._connect)
        objects = ObjectRegistry(self._connect, ledger)
        reports = {
            str(report.evidence_id): report
            for report in ledger.get_many(
                principal.tenant_id, tuple(row[0] for row in rows), principal
            )
        }
        items = []
        for evidence_id, _sequence in rows[:limit]:
            report = reports.get(str(evidence_id))
            if report is None:
                continue
            attributes = dict(report.candidate.attributes)
            actor_id = attributes.get("actor_object_id")
            actor = (
                objects.get(principal.tenant_id, ObjectId(actor_id), principal)
                if actor_id
                else None
            )
            items.append(
                {
                    "evidence_id": str(report.evidence_id),
                    "text": report.candidate.content,
                    "reported_at": (
                        report.candidate.source_created_at or report.recorded_at
                    ).isoformat(),
                    "author_name": actor.canonical_name if actor is not None else None,
                    "corrects_evidence_id": attributes.get("corrects_evidence_id") or None,
                    "can_correct": can_correct,
                }
            )
        return {
            "items": items,
            "next_cursor": str(rows[limit - 1][1]) if len(rows) > limit and items else None,
            "complete": len(rows) <= limit and len(reports) == len(rows),
        }

    def evaluate(
        self,
        principal: PrincipalContext,
        goal_id: str,
        expectation_id: str,
        command: GoalOutcomeEvaluateRequest,
        *,
        business_assessment_id: str | None = None,
    ) -> GoalOutcomeRun:
        if self.pursuit_guard is not None:
            self.pursuit_guard(principal, goal_id)
        expectation_row, baseline = self._load(principal, goal_id, expectation_id)
        goal = self._gaps.get(principal, goal_id).goal
        if self._authorizer is None or not self._authorizer(principal, goal):
            raise GoalOutcomeDenied("Outcome evaluation is not authorized")
        run_id = (
            "goal-outcome:"
            + goal_digest(
                [str(principal.tenant_id), str(principal.principal_id), command.command_id]
            )[:32]
        )
        row = self._store.assessment(principal, run_id)
        replayed = row is not None
        if row is None:
            if command.expected_assessment_id != expectation_row["latest_assessment_id"]:
                raise GoalOutcomeConflict("Assessment head changed")
            expectation = self._store.payload(expectation_row)
            inputs = next_inputs(baseline)
            context = expectation.context
            prior_sources: tuple[EvidenceId, ...] = ()
            if command.expected_assessment_id:
                prior = self.read_evaluation(
                    principal, goal_id, expectation_id, command.expected_assessment_id
                )
                prior_row = self._store.assessment(principal, prior.assessment_id)
                assert prior_row is not None and prior_row["released"] is not None
                prior_release = ReleasedQuestionAnswer.model_validate_json(
                    json.dumps(prior_row["released"])
                )
                prior_sources = tuple(
                    citation.evidence_id
                    for segment in prior_release.answer.segments
                    for citation in segment.citations
                )
                inputs = unique_inputs((*inputs, *release_inputs(prior_release)))
                context = context.model_copy(
                    update={
                        "prior_assessment": "\n".join(
                            s.text for s in prior_release.answer.segments
                        )[:2000]
                    }
                )
            change_snapshot = PostgresGoalGapStore(self._connect).capture_change_snapshot()
            question = (
                "Evaluate the frozen expectation as of "
                + self._clock.now().isoformat()
                + ". Search original outcome observations and separate "
                "execution, immediate effect and parent benefit."
            )
            snapshot = self._retrieval.freeze_snapshot(
                principal.tenant_id, principal, RunId(run_id)
            )
            request = QuestionRequest(
                tenant_id=principal.tenant_id,
                principal=principal,
                question_run_id=RunId(run_id),
                question=question,
                snapshot=snapshot,
                goal_id=goal_id,
                goal_outcome_context=context,
                goal_feedback_inputs=inputs,
                required_evidence_ids=command.source_evidence_ids,
                context_evidence_ids=tuple(
                    dict.fromkeys(
                        (
                            *command.source_evidence_ids,
                            *load_feedback_sources(
                                self._connect,
                                principal,
                                goal_id,
                                snapshot,
                                expectation_id=expectation_id,
                            ),
                            *prior_sources,
                            *(
                                citation.evidence_id
                                for segment in baseline.released.answer.segments
                                for citation in segment.citations
                            ),
                        )
                    )
                ),
                config=SemanticExecutionConfig.model_validate(
                    (
                        _original_packet_config(self._config, search_rounds=1)
                        if command.source_evidence_ids
                        else self._config
                    ).model_dump()
                    | {
                        "goal_gap": False,
                        "max_search_rounds": min(self._config.max_search_rounds, 1),
                        "prompt_version": self._config.prompt_version + ":goal-outcome-v2",
                    }
                ),
            )
            frozen = FrozenGoalOutcome(
                command=command,
                expectation_id=expectation_id,
                question=request,
                change_snapshot=change_snapshot,
            )
            self._store.register(principal, frozen)
            row = self._store.assessment(principal, run_id)
        assert row is not None
        frozen = self._store.frozen(row)
        if (
            frozen.command != command
            or frozen.expectation_id != expectation_id
            or frozen.question.goal_id != goal_id
        ):
            raise GoalOutcomeConflict("Evaluation command belongs to different inputs")
        self._answering.reauthorize_feedback(frozen.question)
        if row["status"] != "completed" and (
            self._store.claim(principal, run_id) or self._next.semantic_complete(principal, run_id)
        ):
            try:
                released = self._answering.ask_with_receipt(frozen.question)
                self._finish(
                    principal,
                    expectation_row,
                    baseline,
                    frozen,
                    released,
                    business_assessment_id=business_assessment_id,
                )
            except Exception as error:
                with self._connect() as conn:
                    conn.execute(
                        "UPDATE semantic_runs.goal_outcome_assessments SET "
                        "status='failed',failure_code=%s "
                        "WHERE tenant_id=%s AND assessment_id=%s AND status='running'",
                        (
                            getattr(error, "error_code", None) or type(error).__name__,
                            str(principal.tenant_id),
                            run_id,
                        ),
                    )
                if isinstance(error, (GoalOutcomeConflict, GoalOutcomeDenied)):
                    raise
                if not isinstance(error, FyralisError):
                    raise
        self._follow_up(principal, goal_id, run_id)
        return self.read_evaluation(principal, goal_id, expectation_id, run_id).model_copy(
            update={"replayed": replayed}
        )

    def _finish(
        self,
        principal: PrincipalContext,
        expectation_row: dict[str, Any],
        baseline: ReleasedGoalNext,
        frozen: FrozenGoalOutcome,
        released: ReleasedQuestionAnswer,
        *,
        business_assessment_id: str | None = None,
    ) -> None:
        details = released.answer.goal_outcome
        if details is None:
            raise GoalOutcomeConflict("No admitted outcome assessment")
        self._answering.reauthorize(principal, released)
        check = baseline.model_copy(
            update={
                "released": released,
                "frozen": baseline.frozen.model_copy(
                    update={"change_snapshot": frozen.change_snapshot}
                ),
            }
        )
        business = self._gaps.get(principal, expectation_row["goal_id"], include_connections=False)
        goal = business.goal
        covered_by = None
        if (
            business_assessment_id is not None
            and business.current_gap.freshness == "current"
            and business.current_gap.assessment_id == business_assessment_id
        ):
            assessment = self._gaps._store.get_assessment(principal, business_assessment_id)
            cited = {
                c.evidence_id for segment in released.answer.segments for c in segment.citations
            }
            if assessment is not None and cited <= set(assessment.released.receipt.evidence_ids):
                covered_by = business_assessment_id
        try:
            with self._connect() as conn, conn.transaction():
                conn.execute("SET TRANSACTION ISOLATION LEVEL SERIALIZABLE")
                parents = conn.execute(
                    "SELECT parent_goal_id FROM semantic_runs.goal_child_origins "
                    "WHERE tenant_id=%s AND child_goal_id=%s",
                    (str(principal.tenant_id), expectation_row["goal_id"]),
                ).fetchall()
                for affected in sorted({expectation_row["goal_id"], *(r[0] for r in parents)}):
                    lock_feedback(conn, principal, affected)
                lock_next_inputs(conn, principal, check)
                if self._authorizer is None or not self._authorizer(principal, goal):
                    raise GoalOutcomeDenied("Outcome evaluation permission changed")
                head = conn.execute(
                    "SELECT latest_assessment_id FROM semantic_runs.goal_expectations "
                    "WHERE tenant_id=%s AND expectation_id=%s FOR UPDATE",
                    (str(principal.tenant_id), frozen.expectation_id),
                ).fetchone()
                promote = head == (frozen.command.expected_assessment_id,)
                try:
                    check_next_changes(
                        conn, principal, check, capability_reader=self._answering.capability_reader
                    )
                except ValueError:
                    promote = False
                preserve_gap = (
                    promote
                    and covered_by is not None
                    and conn.execute(
                        "SELECT 1 FROM semantic_runs.goal_gap_views WHERE tenant_id=%s AND "
                        "principal_digest=%s AND goal_id=%s AND latest_assessment_id=%s AND "
                        "requested_generation=completed_generation FOR UPDATE",
                        (
                            str(principal.tenant_id),
                            gap_principal_digest(principal),
                            goal.goal_id,
                            covered_by,
                        ),
                    ).fetchone()
                    is not None
                )
                updated = conn.execute(
                    "UPDATE semantic_runs.goal_outcome_assessments SET "
                    "status='completed',released=%s,promoted=%s,followup=%s,failure_code=NULL "
                    "WHERE tenant_id=%s AND assessment_id=%s AND "
                    "status<>'completed' RETURNING assessment_id",
                    (
                        Jsonb(released.model_dump(mode="json")),
                        promote,
                        "not_applicable" if preserve_gap else "pending" if promote else "none",
                        str(principal.tenant_id),
                        str(frozen.question.question_run_id),
                    ),
                ).fetchone()
                if promote and updated:
                    conn.execute(
                        "UPDATE semantic_runs.goal_expectations SET "
                        "status=%s,latest_assessment_id=%s "
                        "WHERE tenant_id=%s AND expectation_id=%s",
                        (
                            details.lifecycle,
                            str(frozen.question.question_run_id),
                            str(principal.tenant_id),
                            frozen.expectation_id,
                        ),
                    )
                    conn.execute(
                        "UPDATE semantic_runs.goal_gap_views SET "
                        "requested_generation=requested_generation+1 "
                        "WHERE tenant_id=%s AND principal_digest=%s AND (goal_id=%s OR goal_id IN "
                        "(SELECT parent_goal_id FROM "
                        "semantic_runs.goal_child_origins WHERE tenant_id=%s AND "
                        "child_goal_id=%s)) AND (%s::text IS NULL OR latest_assessment_id IS DISTINCT FROM %s)",
                        (
                            str(principal.tenant_id),
                            gap_principal_digest(principal),
                            expectation_row["goal_id"],
                            str(principal.tenant_id),
                            expectation_row["goal_id"],
                            covered_by if preserve_gap else None,
                            covered_by,
                        ),
                    )
        except (SerializationFailure, UniqueViolation) as error:
            raise GoalOutcomeConflict(
                "Concurrent outcome publication; retry the command"
            ) from error

    def read_evaluation(
        self, principal: PrincipalContext, goal_id: str, expectation_id: str, assessment_id: str
    ) -> GoalOutcomeRun:
        expectation_row, baseline = self._load(principal, goal_id, expectation_id)
        row = self._store.assessment(principal, assessment_id)
        if row is None or row["expectation_id"] != expectation_id:
            raise GoalOutcomeDenied("Assessment is absent or inaccessible")
        frozen = self._store.frozen(row)
        answer = None
        freshness: Literal["current", "historical", "unavailable"] = "unavailable"
        try:
            self._answering.reauthorize_feedback(frozen.question)
            if row["released"] is not None:
                released = ReleasedQuestionAnswer.model_validate_json(json.dumps(row["released"]))
                authorize_inputs(self._answering, principal, release_inputs(released))
                answer = released.answer
                freshness = (
                    "current"
                    if expectation_row["latest_assessment_id"] == assessment_id
                    else "historical"
                )
                try:
                    self._answering.reauthorize(principal, released)
                    check = baseline.model_copy(
                        update={
                            "released": released,
                            "frozen": baseline.frozen.model_copy(
                                update={"change_snapshot": frozen.change_snapshot}
                            ),
                        }
                    )
                    with self._connect() as conn:
                        check_next_changes(
                            conn,
                            principal,
                            check,
                            capability_reader=self._answering.capability_reader,
                        )
                except (ValueError, FyralisError):
                    freshness = "historical"
        except (FyralisError, PermissionError) as error:
            raise GoalOutcomeDenied("Assessment input is no longer accessible") from error
        status = row["status"]
        if row["failure_code"] == "provider_call_indeterminate" or (
            status == "running" and self._next.indeterminate(principal, assessment_id)
        ):
            status = "indeterminate"
        return GoalOutcomeRun(
            assessment_id=assessment_id,
            expectation_id=expectation_id,
            status=status,
            answer=answer,
            freshness=freshness,
            failure_code=row["failure_code"],
            followup=row["followup"],
        )

    def observe(
        self,
        principal: PrincipalContext,
        goal_id: str,
        expectation_id: str,
        request: GoalOutcomeObservationRequest,
    ) -> dict[str, Any]:
        from fyralis.app.goal_outcome_observations import submit_observation

        return submit_observation(
            self,
            self._connect,
            principal,
            goal_id,
            expectation_id,
            request,
            authorizer=self._observation_authorizer,
            clock=self._clock,
        )

    def _follow_up(self, principal: PrincipalContext, goal_id: str, assessment_id: str) -> None:
        row = self._store.assessment(principal, assessment_id)
        if row is None or row["followup"] != "pending":
            return
        try:
            current = self._gaps.get(principal, goal_id, include_connections=False)
            disposition = "not_applicable" if current.goal.status != "active" else "completed"
            if disposition == "completed":
                self._gaps.request_refresh(principal, goal_id, "outcome:" + assessment_id)
        except (FyralisError, PermissionError, ValueError):
            return
        with self._connect() as conn:
            conn.execute(
                "UPDATE semantic_runs.goal_outcome_assessments SET followup=%s "
                "WHERE tenant_id=%s AND assessment_id=%s AND followup='pending'",
                (disposition, str(principal.tenant_id), assessment_id),
            )
