"""One read-only next recommendation from an authorized, current Goal Gap."""

import json
from collections.abc import Callable, Generator, Iterator
from contextlib import contextmanager
from typing import Any, Literal

from psycopg import Connection
from psycopg.errors import SerializationFailure, UniqueViolation
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from fyralis.foundation import GOAL_DISCOVERY_LEADS, GOAL_MANAGED_DESTINATIONS

from fyralis.answering import (
    FrozenGoalNext,
    GapWatch,
    GoalExpectation,
    GoalNextAcceptance,
    GoalNextAcceptRequest,
    GoalNextConflict,
    GoalNextDenied,
    GoalNextNotReady,
    GoalNextOwnerChoice,
    GoalNextResolveRequest,
    GoalNextRun,
    GoalOutcomeConflict,
    PostgresGoalGapStore,
    PostgresGoalNextStore,
    PostgresGoalOutcomeStore,
    QuestionAnsweringError,
    QuestionAnsweringService,
    QuestionRequest,
    ReleasedGoalNext,
    ReleasedQuestionAnswer,
    drive_steps,
    gap_principal_digest,
)
from fyralis.app.capability_execution import CapabilityExecutionService
from fyralis.app.decisions import DecisionService, DecisionWriteRequest
from fyralis.app.goal_declarations import CreateGoalRequest, GoalDeclarationService
from fyralis.app.goal_feedback import (
    _original_packet_config,
    load_feedback,
    load_feedback_sources,
    lock_feedback,
)
from fyralis.app.goal_gap_inquiries import admit_inquiry_proposals, current_next_inquiry
from fyralis.app.goal_gaps import GoalGapAuthorizer, GoalGapService
from fyralis.app.goal_next_acceptance import (
    check_next_changes,
    fence_next,
    next_inputs,
    preserve_next_scope,
)
from fyralis.app.preparation import PreparationOrigin
from fyralis.execution import (
    CapabilityBindingRef,
    GoalPreparationContext,
    PreparationCommand,
    PreparationFeedback,
    WorkFrame,
    WorkInput,
    WorkRequest,
)
from fyralis.foundation import AccessLabel, Clock, HandleKind, PrincipalContext, RunId, SystemClock
from fyralis.retrieval import (
    PostgresRetrieval,
    RetrievalError,
    make_run_handle,
)
from fyralis.semantic_loop import (
    Decision,
    GoalNextAction,
    GoalNextConditionCandidate,
    GoalNextContext,
    GoalNextDecisionAuthority,
    GoalNextExecutionRef,
    GoalNextGoal,
    GoalNextGoalCandidate,
    GoalNextQuestion,
    GoalOutcomeContext,
    GoalVersion,
    LearningRunInput,
    PostgresGoalStore,
    SemanticExecutionConfig,
    SemanticRunConflict,
    goal_digest,
)
from fyralis.semantic_loop import GoalNextOperations


class GoalNextService:
    def __init__(
        self,
        connect: Callable[[], Connection[Any]],
        *,
        answering: QuestionAnsweringService,
        retrieval: PostgresRetrieval,
        goals: PostgresGoalStore,
        gaps: GoalGapService,
        gap_store: PostgresGoalGapStore,
        config: SemanticExecutionConfig,
        authorizer: GoalGapAuthorizer | None = None,
        inquiry_authorizer: GoalGapAuthorizer | None = None,
        declarations: GoalDeclarationService | None = None,
        decisions: DecisionService | None = None,
        clock: Clock | None = None,
        reasoner: Callable[..., GoalNextRun] | None = None,
        execution_options: Callable[
            [PrincipalContext, GoalVersion], tuple[GoalNextExecutionRef, ...]
        ]
        | None = None,
    ) -> None:
        self.pursuit_guard: Callable[[PrincipalContext, str], None] | None = None
        self.pursuit_operations: (
            Callable[[PrincipalContext, GoalVersion], GoalNextOperations | None] | None
        ) = None
        self._reasoner = reasoner
        self._execution_options = execution_options
        self._connect, self._answering, self._retrieval = connect, answering, retrieval
        self._goals, self._gaps, self._gap_store = goals, gaps, gap_store
        self._config, self._authorizer = config, authorizer
        self._store = PostgresGoalNextStore(connect)
        self._inquiry_authorizer = inquiry_authorizer
        self._declarations = declarations
        self._decisions = decisions
        self._clock = clock or SystemClock()

    @staticmethod
    def run_id(principal: PrincipalContext, command_id: str) -> str:
        return (
            "goal-next:"
            + goal_digest([str(principal.tenant_id), str(principal.principal_id), command_id])[:32]
        )

    def authorized(self, principal: PrincipalContext, goal: GoalVersion) -> bool:
        return self._authorizer is not None and self._authorizer(principal, goal)

    def saved_command(
        self, principal: PrincipalContext, goal_id: str, command_id: str
    ) -> GoalNextResolveRequest | None:
        """Recover an existing command identity; resolve still authorizes all inputs."""
        row = self._store.get(principal, run_id=self.run_id(principal, command_id))
        if row is None or row["goal_id"] != goal_id:
            return None
        return self._store.frozen(row).command

    def resolve(
        self, principal: PrincipalContext, goal_id: str, command: GoalNextResolveRequest
    ) -> GoalNextRun:
        if self._reasoner is not None:
            if self.pursuit_guard is not None:
                self.pursuit_guard(principal, goal_id)
            return self._reasoner(principal, goal_id, command)
        return drive_steps(
            self.resolve_steps(principal, goal_id, command), self._answering.ask_with_receipt
        )

    def resolve_steps(
        self,
        principal: PrincipalContext,
        goal_id: str,
        command: GoalNextResolveRequest,
        *,
        learning_run_inputs: tuple[LearningRunInput, ...] = (),
        prepare_question: Callable[[QuestionRequest], None] | None = None,
    ) -> Generator[QuestionRequest, ReleasedQuestionAnswer, GoalNextRun]:
        if self.pursuit_guard is not None:
            self.pursuit_guard(principal, goal_id)
        run_id = self.run_id(principal, command.command_id)
        row = self._store.get(principal, run_id=run_id)
        replayed = row is not None
        if row is None:
            frozen = self.prepare(principal, goal_id, command)
            if learning_run_inputs:
                frozen = frozen.model_copy(
                    update={
                        "question": frozen.question.model_copy(
                            update={"learning_run_inputs": learning_run_inputs}
                        )
                    }
                )
            self._store.register(principal, frozen)
            row = self._store.get(principal, run_id=run_id)
        assert row is not None
        frozen = self._store.frozen(row)
        if frozen.command != command or frozen.gap.goal_id != goal_id:
            raise GoalNextConflict("Next command belongs to different inputs")
        if learning_run_inputs and frozen.question.learning_run_inputs != learning_run_inputs:
            raise GoalNextConflict("Recover the original frozen Next in its own conversation")
        if row["status"] != "completed":
            self.reauthorize(principal, frozen, current=False)
            # A running request owns inference. A retry can recover only an already
            # completed semantic journal, never repeat indeterminate provider work.
            claimed = self._store.claim(principal, run_id)
            if claimed or self._store.semantic_complete(principal, run_id):
                try:
                    self._store.finish(
                        principal,
                        (
                            yield from self.compute_steps(
                                principal, frozen, prepare_question=prepare_question
                            )
                        ),
                    )
                except BaseException as error:
                    if isinstance(error, GeneratorExit):
                        raise  # Closing unfinished work does not acknowledge a known failure.
                    try:
                        self._store.fail(
                            principal,
                            run_id,
                            getattr(error, "error_code", None) or type(error).__name__,
                        )
                    except BaseException as secondary:
                        if secondary is not error:
                            error.add_note(
                                "Goal Next failure receipt also failed: " + type(secondary).__name__
                            )
                        raise error from None
                    if not isinstance(error, QuestionAnsweringError):
                        raise
        return self.read(principal, goal_id, run_id).model_copy(update={"replayed": replayed})

    def maintain(
        self, principal: PrincipalContext, *, limit: int = 1, goal_ids: tuple[str, ...] = ()
    ) -> tuple[int, int]:
        """Prepare saved Next once per current assessment; recover the original command only."""
        processed = failed = 0
        for goal_id, command in self.pending_commands(principal, limit=limit, goal_ids=goal_ids):
            try:
                result = self.resolve(principal, goal_id, command)
            except (GoalNextDenied, GoalNextNotReady, GoalNextConflict):
                # Authority or the pinned assessment changed before preparation; spend nothing.
                continue
            except Exception:
                # Native resolution preserves its own failed/indeterminate execution receipt.
                failed += 1
            else:
                failed += result.status in {"failed", "indeterminate"}
            processed += 1
            if processed >= limit:
                break
        return processed, failed

    def pending_commands(
        self,
        principal: PrincipalContext,
        *,
        limit: int = 1,
        goal_ids: tuple[str, ...] = (),
    ) -> tuple[tuple[str, GoalNextResolveRequest], ...]:
        if not 0 <= limit <= 16:
            raise ValueError("Next maintenance limit must be between 0 and 16")
        if not limit or self._authorizer is None:
            return ()
        with self._connect() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """SELECT g.record,v.latest_assessment_id,n.command_id
                   FROM semantic_runs.goal_gap_views v
                   JOIN semantic_runs.goal_entries e
                     ON e.tenant_id=v.tenant_id AND e.goal_id=v.goal_id
                   JOIN semantic_runs.goal_versions g
                     ON g.tenant_id=e.tenant_id AND g.goal_id=e.goal_id
                     AND g.version=e.current_version AND g.version_id=v.goal_version_id
                   LEFT JOIN LATERAL (
                     SELECT command_id,run_id,status FROM semantic_runs.goal_next_runs
                     WHERE tenant_id=v.tenant_id AND principal_id=%s AND goal_id=v.goal_id
                       AND frozen->'command'->>'expected_goal_version_id'=v.goal_version_id
                       AND frozen->'command'->>'expected_gap_assessment_id'=v.latest_assessment_id
                     ORDER BY created_at DESC,run_id DESC LIMIT 1
                   ) n ON true
                   WHERE v.tenant_id=%s AND v.principal_digest=%s
                     AND (cardinality(%s::text[])=0 OR v.goal_id=ANY(%s))
                     AND v.latest_assessment_id IS NOT NULL
                     AND v.completed_generation=v.requested_generation
                     AND (v.next_due_at IS NULL OR v.next_due_at>%s)
                     AND g.record->>'status'='active' AND g.record->>'standing'='declared'
                     AND (n.run_id IS NULL OR n.status='pending'
                          OR (n.status IN ('running','failed') AND EXISTS (
                            SELECT 1 FROM semantic_runs.runs r WHERE r.tenant_id=v.tenant_id
                              AND r.semantic_run_id=n.run_id AND r.status='completed'
                              AND r.terminal_outcome->>'disposition'='answered'
                              AND jsonb_typeof(r.terminal_outcome->'answer')='object')))
                   ORDER BY v.updated_at,v.view_id""",
                (
                    str(principal.principal_id),
                    str(principal.tenant_id),
                    gap_principal_digest(principal),
                    list(goal_ids),
                    list(goal_ids),
                    self._clock.now(),
                ),
            )
            candidates = cur.fetchall()
        commands = []
        for candidate in candidates:
            goal = GoalVersion.model_validate_json(json.dumps(candidate["record"]))
            if not self.authorized(principal, goal):
                continue
            commands.append(
                (
                    goal.goal_id,
                    GoalNextResolveRequest(
                        command_id=candidate["command_id"]
                        or "automatic:" + candidate["latest_assessment_id"],
                        expected_goal_version_id=goal.version_id,
                        expected_gap_assessment_id=candidate["latest_assessment_id"],
                    ),
                )
            )
            if len(commands) >= limit:
                break
        return tuple(commands)

    def read(self, principal: PrincipalContext, goal_id: str, run_id: str) -> GoalNextRun:
        return self._read_release(principal, goal_id, run_id)[0]

    def _read_release(
        self, principal: PrincipalContext, goal_id: str, run_id: str, *, current: bool = True
    ) -> tuple[GoalNextRun, ReleasedGoalNext | None]:
        """Authorize one saved release for its actual purpose, without duplicate hydration."""
        row = self._store.get(principal, run_id=run_id)
        if row is None or row["goal_id"] != goal_id:
            raise GoalNextDenied("Next run is absent or inaccessible")
        result = None if row["released"] is None else self._store.released(row)
        frozen = self._store.frozen(row) if result is None else result.frozen
        freshness: Literal["current", "historical", "unavailable"] = (
            "current" if current else "historical"
        )
        try:
            with self._answering.authorization_boundary():
                # Current authorization includes the complete saved input closure. Do not
                # hydrate it first as historical and then repeat the same work as current.
                self.reauthorize(principal, frozen, current=current)
                if result is not None:
                    if current:
                        self._answering.reauthorize(principal, result.released)
                        self.check_state_versions(
                            principal, result.released.receipt.state_entry_ids
                        )
                        with self._connect() as connection:
                            check_next_changes(
                                connection,
                                principal,
                                result,
                                capability_reader=self._answering.capability_reader,
                            )
                    else:
                        self._answering.reauthorize_saved(principal, result.released)
        except (GoalNextConflict, QuestionAnsweringError, SemanticRunConflict) as error:
            if isinstance(error, SemanticRunConflict) and str(error) not in {
                "question input became inaccessible or changed",
                "question inquiry input changed or became inaccessible",
                "historical inquiry input is inaccessible",
            }:
                raise  # Receipt/configuration defects are not ordinary saved-input denial.
            if not current:
                raise GoalNextDenied("Saved Next inputs are no longer accessible") from error
            freshness = "historical"
            try:
                with self._answering.authorization_boundary():
                    self.reauthorize(principal, frozen, current=False)
                    if result is not None:
                        self._answering.reauthorize_saved(principal, result.released)
            except (QuestionAnsweringError, RetrievalError, SemanticRunConflict) as error:
                if isinstance(error, SemanticRunConflict) and str(error) not in {
                    "question input became inaccessible or changed",
                    "historical inquiry input is inaccessible",
                }:
                    raise
                raise GoalNextDenied("Saved Next inputs are no longer accessible") from error
        except RetrievalError as error:
            raise GoalNextDenied("Saved Next inputs are no longer accessible") from error
        acceptance = (
            GoalNextAcceptance.model_validate_json(json.dumps(row["acceptance"]))
            if row["acceptance"] is not None
            else None
        )
        if acceptance is not None and acceptance.status in {"goal", "reused_goal"}:
            assert acceptance.destination_id is not None
            self._gaps.get(principal, acceptance.destination_id, include_connections=False)
        visible = GoalNextRun(
            goal_id=frozen.gap.goal_id,
            goal_version_id=frozen.command.expected_goal_version_id,
            gap_assessment_id=frozen.command.expected_gap_assessment_id,
            run_id=run_id,
            status=(
                "indeterminate"
                if row["failure_code"] == "provider_call_indeterminate"
                or (row["status"] == "running" and self._store.indeterminate(principal, run_id))
                else row["status"]
            ),
            freshness=freshness,
            answer=None if result is None else result.released.answer,
            proposal_digest=row["proposal_digest"],
            failure_code=row["failure_code"],
            acceptance=acceptance,
            followup_pending=row["followup_pending"],
            owner_choice=self._owner_choice(principal, result, acceptance),
            current_inquiry=(
                None
                if result is None or not current
                else current_next_inquiry(
                    self._connect,
                    principal,
                    result.released,
                    frozen.gap.assessment_id,
                    acceptance.destination_id
                    if acceptance is not None and acceptance.status == "inquiry"
                    else None,
                )
            ),
        )
        return visible, result

    def _owner_choice(
        self,
        principal: PrincipalContext,
        result: ReleasedGoalNext | None,
        acceptance: GoalNextAcceptance | None,
    ) -> GoalNextOwnerChoice | None:
        item = (
            result.released.answer.goal_next.recommendation
            if result is not None and result.released.answer.goal_next is not None
            else None
        )
        if not isinstance(item, GoalNextQuestion) or item.purpose != "owner_choice":
            return None
        if acceptance is not None and acceptance.destination_id and self._decisions is not None:
            decision = self._decisions.get(principal, acceptance.destination_id)
            return GoalNextOwnerChoice(
                status="recorded" if decision.status == "committed" else "ready",
                decision_id=decision.decision_id,
            )
        missing = []
        if self._decisions is None:
            missing.append("decision_service_unavailable")
        if item.decision_request is None:
            missing.extend(("supported_options", "matching_authority"))
        elif self._decisions is not None and result is not None:
            context = result.frozen.question.goal_next_context
            issued = (
                {a.authority_binding_id: a for a in context.decision_authorities} if context else {}
            )
            proposed = item.decision_request
            frozen_authority = issued.get(proposed.authority_binding_id)
            current = {
                a.binding_id: a
                for a in self._decisions.available_authorities(principal, result.frozen.gap.goal_id)
            }
            authority = current.get(proposed.authority_binding_id)
            if (
                frozen_authority is None
                or authority is None
                or authority.version != frozen_authority.version
                or authority.scope != proposed.required_scope
            ):
                missing.append("matching_current_authority")
        if result is not None and len(next_inputs(result)[0]) > 64:
            missing.append("bounded_source_context")
        return GoalNextOwnerChoice(
            status="missing_requirements" if missing else "ready",
            missing_requirements=tuple(missing),
        )

    def preparation_origin(
        self,
        principal: PrincipalContext,
        command: PreparationCommand,
        *,
        current: bool = True,
    ) -> PreparationOrigin:
        context = command.context
        if not isinstance(context, GoalPreparationContext):
            raise ValueError("Use the exact native Goal Next context")
        visible, released = self._read_release(
            principal, context.goal_id, context.next_run_id, current=current
        )
        if (
            visible.status != "completed"
            or (current and visible.freshness != "current")
            or visible.proposal_digest != context.proposal_digest
            or visible.goal_version_id != context.goal_version
        ):
            raise GoalNextConflict("Launch requires the exact current released Next")
        assert released is not None
        proposal = released.released.answer.goal_next
        item = proposal.recommendation if proposal else None
        if not isinstance(item, GoalNextAction) or item.execution is None:
            raise GoalNextConflict("This recommendation has no issued execution binding")
        if command.outcome != item.statement or command.instruction != item.statement:
            raise GoalNextConflict("Preparation must preserve the released Goal Next outcome")
        assert released.frozen.question.snapshot is not None
        goals = self._goals.load_versions(
            principal.tenant_id,
            principal,
            released.frozen.question.snapshot,
            (context.goal_version,),
        )
        if len(goals) != 1:
            raise PermissionError("The exact Goal source is no longer accessible")
        goal = goals[0]
        source = WorkInput(
            key="goal",
            kind="goal",
            reference=context.goal_id,
            version=goal.version_id,
            content_json=goal.model_dump_json(),
            access=AccessLabel(
                tenant_id=principal.tenant_id, required_compartments=principal.compartments
            ),
        )
        return PreparationOrigin(
            CapabilityBindingRef(
                capability_id=item.execution.capability.capability_id,
                capability_version=item.execution.capability.version,
                binding_version=item.execution.binding_version,
            ),
            (source,),
        )

    def authorize_work_input(self, principal: PrincipalContext, item: WorkInput) -> bool:
        if item.kind != "goal" or item.key != "goal":
            return False
        try:
            goal = GoalVersion.model_validate_json(item.content_json)
            snapshot = self._retrieval.freeze_snapshot(
                principal.tenant_id,
                principal,
                RunId("work-goal-read:" + goal_digest([item.reference, item.version])[:32]),
            )
            visible = self._goals.load_versions(
                principal.tenant_id, principal, snapshot, (item.version,)
            )
            return (
                len(visible) == 1
                and visible[0] == goal
                and goal.goal_id == item.reference
                and self.authorized(principal, goal)
                and item.access
                == AccessLabel(
                    tenant_id=principal.tenant_id, required_compartments=principal.compartments
                )
            )
        except ValueError:
            return False

    def work_input_is_current(self, principal: PrincipalContext, item: WorkInput) -> bool:
        if not self.authorize_work_input(principal, item):
            return False
        goal = self._gaps.get(principal, item.reference, include_connections=False).goal
        return (
            goal.version_id == item.version
            and goal.status == "active"
            and goal.standing == "declared"
        )

    def _adopt_work_launch(
        self,
        principal: PrincipalContext,
        goal_id: str,
        run_id: str,
        visible: GoalNextRun,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        """Manual launch uses the same native adoption transaction as pursuit handoff."""
        if visible.proposal_digest is None:
            raise GoalNextConflict("Work launch requires a current proposal digest")
        with self._connect() as connection, connection.transaction():
            connection.execute("SET TRANSACTION ISOLATION LEVEL SERIALIZABLE")
            self.accept(
                principal,
                goal_id,
                run_id,
                GoalNextAcceptRequest(
                    command_id="work-adopt:" + run_id,
                    expected_goal_version_id=visible.goal_version_id,
                    expected_gap_assessment_id=visible.gap_assessment_id,
                    proposal_digest=visible.proposal_digest,
                ),
                _connection=connection,
            )
            row = connection.execute(
                "SELECT work_launch FROM semantic_runs.goal_next_runs WHERE tenant_id=%s AND run_id=%s FOR UPDATE",
                (str(principal.tenant_id), run_id),
            ).fetchone()
            if row is None:
                raise GoalNextConflict("Adopted Next launch row is unavailable")
            if row[0] is not None:
                saved: dict[str, Any] = row[0]
                left, right = dict(saved["value"]), dict(payload["value"])
                left.pop("command_id", None)
                right.pop("command_id", None)
                if saved["kind"] != payload["kind"] or left != right:
                    raise GoalNextConflict("This Next already has a different Work launch")
                return saved
            connection.execute(
                "UPDATE semantic_runs.goal_next_runs SET work_launch=%s WHERE tenant_id=%s AND run_id=%s",
                (Jsonb(payload), str(principal.tenant_id), run_id),
            )
        return payload

    def launch_prepared_work(
        self,
        principal: PrincipalContext,
        goal_id: str,
        run_id: str,
        *,
        command_id: str,
        proposal_digest: str,
        values: dict[str, Any],
        execution: CapabilityExecutionService,
    ) -> WorkFrame | PreparationFeedback:
        visible = self.read(principal, goal_id, run_id)
        self._guard_pursuit_launch(principal, visible, execution)
        row = self._store.get(principal, run_id=run_id)
        if row is None or visible.status != "completed":
            raise GoalNextConflict("Launch requires a released Next")
        result = self._store.released(row)
        proposal = result.released.answer.goal_next
        item = proposal.recommendation if proposal else None
        if not isinstance(item, GoalNextAction) or item.execution is None:
            raise GoalNextConflict("This recommendation has no issued execution binding")
        command = PreparationCommand(
            command_id=command_id,
            instruction=item.statement,
            outcome=item.statement,
            context=GoalPreparationContext(
                goal_id=goal_id,
                goal_version=visible.goal_version_id,
                next_run_id=run_id,
                proposal_digest=proposal_digest,
            ),
            selection=CapabilityBindingRef(
                capability_id=item.execution.capability.capability_id,
                capability_version=item.execution.capability.version,
                binding_version=item.execution.binding_version,
            ),
            values=values,
        )
        preparer = execution.work.prepare_command_request
        if preparer is None:
            raise GoalNextConflict("Native Work preparation is unavailable")
        prepared = preparer(principal, command)
        if isinstance(prepared, PreparationFeedback):
            return prepared
        intent = self._adopt_work_launch(
            principal,
            goal_id,
            run_id,
            visible,
            {"kind": "prepared", "value": command.model_dump(mode="json")},
        )
        command = PreparationCommand.model_validate_json(json.dumps(intent["value"]))
        return execution.work.prepare_command(principal, command)

    def launch_work(
        self,
        principal: PrincipalContext,
        goal_id: str,
        run_id: str,
        request: WorkRequest,
        *,
        proposal_digest: str,
        execution: CapabilityExecutionService,
    ) -> WorkFrame:
        visible = self.read(principal, goal_id, run_id)
        self._guard_pursuit_launch(principal, visible, execution)
        if (
            visible.status != "completed"
            or visible.freshness != "current"
            or visible.proposal_digest != proposal_digest
        ):
            raise GoalNextConflict("Launch requires the exact current released Next")
        row = self._store.get(principal, run_id=run_id)
        assert row is not None
        result = self._store.released(row)
        proposal = result.released.answer.goal_next
        item = proposal.recommendation if proposal else None
        if not isinstance(item, GoalNextAction) or item.execution is None:
            raise GoalNextConflict("This recommendation has no issued execution binding")
        if (
            request.goal_id != goal_id
            or request.goal_version != visible.goal_version_id
            or request.goal_next_run_id != run_id
            or request.outcome != item.statement
        ):
            raise GoalNextConflict("Work must preserve the released Goal, Next and outcome")
        self.reauthorize(principal, result.frozen, current=True)
        goal = self._gaps.get(principal, goal_id, include_connections=False).goal
        context = WorkInput(
            key="goal",
            kind="goal",
            reference=goal_id,
            version=goal.version_id,
            content_json=goal.model_dump_json(),
            access=AccessLabel(
                tenant_id=principal.tenant_id, required_compartments=principal.compartments
            ),
        )
        intent = self._adopt_work_launch(
            principal,
            goal_id,
            run_id,
            visible,
            {"kind": "request", "value": request.model_dump(mode="json")},
        )
        request = WorkRequest.model_validate_json(json.dumps(intent["value"]))
        return execution.submit(
            principal,
            item.execution.capability,
            item.execution.binding_version,
            request,
            extra_inputs=(context,),
        )

    @staticmethod
    def _guard_pursuit_launch(
        principal: PrincipalContext, visible: GoalNextRun, execution: CapabilityExecutionService
    ) -> None:
        coordinator = getattr(execution.work, "goal_pursuit_service", None)
        if coordinator is not None:
            state = coordinator.pursuits.find(principal, visible.goal_id, visible.goal_version_id)
            if state is not None and state.status not in {"achieved", "cancelled"}:
                raise GoalNextConflict("Use the active pursuit's admitted Work and native controls")

    def accept(
        self,
        principal: PrincipalContext,
        goal_id: str,
        run_id: str,
        request: GoalNextAcceptRequest,
        *,
        _connection: Connection[Any] | None = None,
    ) -> GoalNextRun:
        visible = self.read(principal, goal_id, run_id)
        row = self._store.get(principal, run_id=run_id)
        assert row is not None
        if row["status"] != "completed" or request.proposal_digest != row["proposal_digest"]:
            raise GoalNextConflict("Accept requires the exact released proposal")
        result = self._store.released(row)
        frozen = result.frozen
        if (
            request.expected_goal_version_id != frozen.command.expected_goal_version_id
            or request.expected_gap_assessment_id != frozen.command.expected_gap_assessment_id
        ):
            raise GoalNextConflict("Acceptance pins do not match the saved proposal")
        if visible.acceptance is not None:
            if _connection is None:
                self._follow_up(principal, result, visible.acceptance)
            return self.read(principal, goal_id, run_id).model_copy(update={"replayed": True})
        if visible.freshness != "current":
            raise GoalNextConflict("Next is historical; resolve again before accepting")
        goal = self.reauthorize(principal, frozen, current=True)
        assert goal is not None
        self._answering.reauthorize(principal, result.released)
        proposal = result.released.answer.goal_next
        if proposal is None or proposal.recommendation is None:
            raise GoalNextConflict("Next has no proposal to accept")
        item = proposal.recommendation
        if (
            isinstance(item, GoalNextQuestion)
            and item.purpose == "factual"
            and (self._inquiry_authorizer is None or not self._inquiry_authorizer(principal, goal))
        ):
            raise GoalNextDenied("Inquiry admission is not authorized")

        @contextmanager
        def accepting_connection() -> Iterator[Connection[Any]]:
            if _connection is not None:
                yield _connection
            else:
                with self._connect() as connection:
                    yield connection

        try:
            with accepting_connection() as connection, connection.transaction():
                if _connection is None:
                    connection.execute("SET TRANSACTION ISOLATION LEVEL SERIALIZABLE")
                try:
                    lock_feedback(connection, principal, goal_id)
                except GoalOutcomeConflict as error:
                    raise GoalNextConflict(str(error)) from error
                self.check_feedback(principal, frozen)
                fence_next(
                    connection,
                    principal,
                    result,
                    capability_reader=self._answering.capability_reader,
                )
                saved = connection.execute(
                    "SELECT acceptance FROM semantic_runs.goal_next_runs "
                    "WHERE tenant_id=%s AND run_id=%s FOR UPDATE",
                    (str(principal.tenant_id), run_id),
                ).fetchone()
                if saved is not None and saved[0] is not None:
                    accepted = GoalNextAcceptance.model_validate_json(json.dumps(saved[0]))
                else:

                    @contextmanager
                    def borrowed() -> Iterator[Connection[Any]]:
                        yield connection

                    accepted = GoalNextAcceptance(
                        command_id=request.command_id, status="recommendation_only"
                    )
                    if isinstance(item, GoalNextQuestion):
                        if item.purpose == "owner_choice":
                            availability = self._owner_choice(principal, result, None)
                            assert availability is not None
                            destination = None
                            if availability.status == "ready":
                                assert (
                                    self._decisions is not None
                                    and item.decision_request is not None
                                )
                                preserve_next_scope(connection, principal, result)
                                decision_id = (
                                    "decision-next:"
                                    + goal_digest([str(principal.tenant_id), run_id])[:32]
                                )
                                requested = item.decision_request
                                decision_context = frozen.question.goal_next_context
                                assert decision_context is not None
                                written = self._decisions.create_in_transaction(
                                    connection,
                                    principal,
                                    DecisionWriteRequest(
                                        command_id="next-request:" + run_id,
                                        expected_version=0,
                                        decision=Decision(
                                            decision_id=decision_id,
                                            question=item.question,
                                            blocking_reason=item.materiality,
                                            authority_binding_id=requested.authority_binding_id,
                                            authority_binding_version=next(
                                                a.version
                                                for a in decision_context.decision_authorities
                                                if a.authority_binding_id
                                                == requested.authority_binding_id
                                            ),
                                            required_scope=requested.required_scope,
                                            related_goal_ids=(goal_id,),
                                            options=requested.options,
                                            constraints=requested.constraints,
                                            basis_evidence_ids=next_inputs(result)[0],
                                        ),
                                    ),
                                    expected_authority_version=next(
                                        a.version
                                        for a in decision_context.decision_authorities
                                        if a.authority_binding_id == requested.authority_binding_id
                                    ),
                                )
                                destination = written.decision_id
                            accepted = accepted.model_copy(
                                update={
                                    "status": "owner_choice",
                                    "destination_id": destination,
                                    "rejection_code": "decision_requirements_missing"
                                    if availability.status == "missing_requirements"
                                    else None,
                                }
                            )
                        else:
                            preserve_next_scope(connection, principal, result)
                            evidence, objects = next_inputs(result)
                            admission = admit_inquiry_proposals(
                                borrowed,
                                principal,
                                result.released,
                                (item,),
                                config=self._config,
                                clock=self._clock,
                                extra_evidence_ids=evidence,
                                extra_object_ids=objects,
                            )
                            accepted = accepted.model_copy(
                                update={
                                    "status": "inquiry"
                                    if admission.status == "admitted"
                                    else "rejected",
                                    "destination_id": admission.questions[0].investigation_id
                                    if admission.questions
                                    else None,
                                    "rejection_code": admission.rejection_code,
                                }
                            )
                    elif isinstance(item, GoalNextGoal):
                        if item.existing_goal_id is not None:
                            accepted = accepted.model_copy(
                                update={
                                    "status": "reused_goal",
                                    "destination_id": item.existing_goal_id,
                                }
                            )
                        else:
                            if self._declarations is None:
                                raise GoalNextDenied("Goal declaration is not configured")
                            preserve_next_scope(connection, principal, result)
                            _, objects = next_inputs(result)
                            snapshot = result.released.answer.snapshot
                            owners = {
                                make_run_handle(
                                    principal.tenant_id, snapshot, HandleKind.OBJECT, str(oid)
                                ): oid
                                for oid in objects
                            }
                            owner = owners.get(item.owner_handle)
                            if owner is None:
                                raise GoalNextDenied("Goal owner is unavailable")
                            child = self._declarations.create_in_transaction(
                                connection,
                                principal,
                                CreateGoalRequest(
                                    command_id="next-accept:" + run_id,
                                    owner_object_id=owner,
                                    desired_state=item.desired_state,
                                ),
                            )
                            connection.execute(
                                "INSERT INTO semantic_runs.goal_child_origins "
                                "(tenant_id,child_goal_id,child_version_id,parent_goal_id,"
                                "parent_version_id,gap_assessment_id,next_run_id,"
                                "acceptance_command_id) "
                                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                                (
                                    str(principal.tenant_id),
                                    child.goal.goal_id,
                                    child.goal.version_id,
                                    goal_id,
                                    request.expected_goal_version_id,
                                    request.expected_gap_assessment_id,
                                    run_id,
                                    request.command_id,
                                ),
                            )
                            accepted = accepted.model_copy(
                                update={
                                    "status": "goal",
                                    "destination_id": child.goal.goal_id,
                                    "destination_version_id": child.goal.version_id,
                                }
                            )
                    if accepted.status == "inquiry" and (
                        self._inquiry_authorizer is None
                        or not self._inquiry_authorizer(principal, goal)
                    ):
                        raise GoalNextDenied("Inquiry admission permission changed")
                    if isinstance(item, (GoalNextAction, GoalNextGoal)):
                        if item.expectation is None and item.no_expectation_reason is None:
                            raise GoalNextConflict(
                                "Legacy proposal requires re-resolution for an expectation"
                            )
                        if item.expectation is not None:
                            now = self._clock.now()
                            eid = (
                                "goal-expectation:"
                                + goal_digest([str(principal.tenant_id), run_id])[:32]
                            )
                            expectation = GoalExpectation(
                                expectation_id=eid,
                                goal_id=goal_id,
                                next_run_id=run_id,
                                acceptance_command_id=request.command_id,
                                proposal_digest=request.proposal_digest,
                                accepted_at=now,
                                context=GoalOutcomeContext(
                                    expectation_id=eid,
                                    parent_goal_version_id=frozen.gap.goal_version_id,
                                    basis_gap_assessment_id=frozen.gap.assessment_id,
                                    chosen_next=item.statement
                                    if isinstance(item, GoalNextAction)
                                    else item.desired_state,
                                    immediate_effect=item.intended_effect
                                    if isinstance(item, GoalNextAction)
                                    else item.desired_state,
                                    expectation=item.expectation,
                                    predicted_at=result.released.answer.snapshot.frozen_at.isoformat(),
                                    accepted_at=now.isoformat(),
                                ),
                            )
                            PostgresGoalOutcomeStore.create(connection, principal, expectation)
                            accepted = accepted.model_copy(update={"expectation_id": eid})
                        else:
                            accepted = accepted.model_copy(
                                update={"no_expectation_reason": item.no_expectation_reason}
                            )
                    pending = accepted.status in {"inquiry", "goal"}
                    connection.execute(
                        "UPDATE semantic_runs.goal_next_runs SET acceptance=%s,followup_pending=%s "
                        "WHERE tenant_id=%s AND run_id=%s",
                        (
                            Jsonb(accepted.model_dump(mode="json")),
                            pending,
                            str(principal.tenant_id),
                            run_id,
                        ),
                    )
        except (SerializationFailure, UniqueViolation) as error:
            if _connection is not None and isinstance(error, SerializationFailure):
                raise  # The owner can replay the complete aborted transaction.
            raise GoalNextConflict("Concurrent acceptance or reused acceptance command") from error
        if _connection is not None:
            return visible.model_copy(update={"acceptance": accepted})
        self._follow_up(principal, result, accepted)
        return self.read(principal, goal_id, run_id)

    def _follow_up(
        self, principal: PrincipalContext, result: ReleasedGoalNext, accepted: GoalNextAcceptance
    ) -> None:
        run_id = str(result.frozen.question.question_run_id)
        row = self._store.get(principal, run_id=run_id)
        if row is None or not row["followup_pending"]:
            return
        try:
            if accepted.status == "inquiry" and accepted.destination_id is not None:
                self._gap_store.add_watches(
                    principal,
                    result.frozen.gap.view_id,
                    (GapWatch(kind="investigation", key=accepted.destination_id),),
                )
            if accepted.status == "goal" and accepted.destination_id is not None:
                self._gaps.request_refresh(principal, accepted.destination_id, run_id + ":child")
            self._gaps.request_refresh(principal, result.frozen.gap.goal_id, run_id + ":parent")
        except Exception:
            # The canonical destination already committed. Its durable flag survives
            # a restart; explicit acceptance replay retries this idempotent follow-up.
            return
        with self._connect() as connection:
            connection.execute(
                "UPDATE semantic_runs.goal_next_runs SET followup_pending=false "
                "WHERE tenant_id=%s AND run_id=%s",
                (str(principal.tenant_id), run_id),
            )

    def prepare(
        self, principal: PrincipalContext, goal_id: str, command: GoalNextResolveRequest
    ) -> FrozenGoalNext:
        with self._answering.authorization_boundary():
            change_snapshot = self._gap_store.capture_change_snapshot()
            current = self._gaps.get(principal, goal_id, include_connections=False)
            if self._authorizer is None or not self._authorizer(principal, current.goal):
                raise GoalNextDenied("Next resolution is not authorized")
            if current.goal.standing != "declared":
                raise GoalNextDenied(
                    "Proposed Goal requires explicit adoption before Next execution"
                )
            if current.goal.status != "active":
                raise GoalNextNotReady("inactive")
            gap = current.current_gap
            if gap.freshness != "current" or gap.assessment_id is None:
                raise GoalNextNotReady("needs_gap_refresh")
            if (
                current.goal.version_id != command.expected_goal_version_id
                or gap.assessment_id != command.expected_gap_assessment_id
            ):
                raise GoalNextConflict("Goal or Gap assessment changed")
            assessment = self._gap_store.get_assessment(principal, gap.assessment_id)
            if assessment is None:
                raise GoalNextDenied("Gap assessment is unavailable")
            # The native current Gap read above already authorized this exact release.
            # Keep the immutable record binding instead of repeating its full closure.
            if (
                assessment.goal_id != goal_id
                or assessment.goal_version_id != current.goal.version_id
                or assessment.released.answer != gap.answer
            ):
                raise GoalNextDenied("Gap assessment changed after its authorized read")
            run_id = RunId(
                "goal-next:"
                + goal_digest(
                    [str(principal.tenant_id), str(principal.principal_id), command.command_id]
                )[:32]
            )
            question = (
                f"As of {self._clock.now().isoformat()}, what is the single next useful commitment "
                "for this Goal, given its current Gap? "
                "Consider relevant existing work, inquiries and Goals before proposing anything new. "
                "Find grounded capability, availability, access and authority relevant to that step. "
                "Return a Question, an Action recommendation or a Goal proposal with a cited rationale."
            )
            # Preparation needs a frozen boundary, not a discarded discovery result.
            # Question answering constructs the one actual context after Goal orientation.
            snapshot = self._retrieval.freeze_snapshot(principal.tenant_id, principal, run_id)
            catalog = self._goals.load(
                principal.tenant_id,
                principal,
                snapshot,
                object_ids=(current.goal.owner_object_id, *current.goal.grounded_object_ids),
                limit=GOAL_DISCOVERY_LEADS,
                status="active",
            )
            related = tuple(g for g in catalog.goals if g.goal_id != goal_id)
            gap_text = assessment.released.answer.rendered_text
            if len(gap_text) > 20_000:
                # Orientation is bounded; the frozen assessment and originals stay complete.
                note = "\n[Explanation abbreviated; use the structured conditions and cited originals.]"
                gap_text = gap_text[: 20_000 - len(note)] + note
            operations = (
                self.pursuit_operations(principal, current.goal)
                if self.pursuit_operations
                else None
            )
            if operations is not None and operations.managed_goal_ids:
                managed = self._goals.load(
                    principal.tenant_id,
                    principal,
                    snapshot,
                    goal_ids=operations.managed_goal_ids,
                    limit=GOAL_MANAGED_DESTINATIONS,
                    publication_sequence=catalog.publication_sequence,
                )
                related = tuple({g.goal_id: g for g in (*related, *managed.goals)}.values())
            next_context = GoalNextContext(
                operations=operations,
                correction_feedback=command.correction_feedback,
                execution_bindings=self._execution_options(principal, current.goal)
                if self._execution_options is not None
                else (),
                goal_version_id=current.goal.version_id,
                gap_assessment_id=assessment.assessment_id,
                gap_text=gap_text,
                gap_conditions=tuple(
                    GoalNextConditionCandidate(
                        condition_id=f"{assessment.assessment_id}:condition:{index}",
                        label=condition.label,
                        status=condition.status,
                    )
                    for index, condition in enumerate(
                        (
                            assessment.released.answer.goal_gap.conditions
                            if assessment.released.answer.goal_gap is not None
                            else ()
                        ),
                        start=1,
                    )
                ),
                related_goals=tuple(
                    GoalNextGoalCandidate(
                        goal_id=g.goal_id,
                        version_id=g.version_id,
                        desired_state=g.desired_state,
                        status=g.status,
                    )
                    for g in related
                ),
                related_goals_complete=catalog.complete,
                decision_authorities=tuple(
                    GoalNextDecisionAuthority(
                        authority_binding_id=a.binding_id,
                        version=a.version,
                        required_scope=a.scope,
                    )
                    for a in (
                        self._decisions.available_authorities(principal, goal_id)
                        if self._decisions is not None
                        else ()
                    )
                    if a.scope != "goal_route_edit"
                ),
            )
            feedback, feedback_inputs = load_feedback(
                self._connect, self._answering, principal, goal_id
            )
            capability_context = (
                self._answering.capability_reader.catalog(
                    principal,
                    (current.goal.owner_object_id, *current.goal.grounded_object_ids),
                    query=current.goal.desired_state[:1000],
                    cutoff=snapshot.evidence_cutoff_sequence,
                )
                if self._answering.capability_reader is not None
                else ()
            )
            capability_sources = (
                self._answering.capability_reader.source_evidence_ids(principal, capability_context)
                if capability_context and self._answering.capability_reader is not None
                else ()
            )
            assessment_request = assessment.released.receipt.request
            assessment_context = assessment_request.goal_assessment_context
            required = tuple(
                dict.fromkeys(
                    (
                        *assessment_request.required_evidence_ids,
                        *(
                            assessment_context.required_evidence_ids
                            if assessment_context is not None
                            else ()
                        ),
                    )
                )
            )
            packet_config = (
                _original_packet_config(self._config, search_rounds=1) if required else self._config
            )
            request = QuestionRequest(
                required_evidence_ids=required,
                capability_context=capability_context,
                goal_feedback_context=feedback if feedback.episodes else None,
                goal_feedback_inputs=feedback_inputs,
                context_evidence_ids=tuple(
                    dict.fromkeys(
                        (
                            *required,
                            *load_feedback_sources(self._connect, principal, goal_id, snapshot),
                            *(
                                citation.evidence_id
                                for segment in assessment.released.answer.segments
                                for citation in segment.citations
                            ),
                            *current.goal.operation_evidence_ids,
                            *current.goal.supporting_evidence_ids,
                            *capability_sources,
                        )
                    )
                ),
                tenant_id=principal.tenant_id,
                principal=principal,
                question_run_id=run_id,
                question=question,
                goal_id=goal_id,
                snapshot=snapshot,
                goal_publication_sequence=catalog.publication_sequence,
                goal_next_context=next_context,
                config=SemanticExecutionConfig.model_validate(
                    packet_config.model_dump()
                    | {
                        "goal_gap": False,
                        "prompt_version": self._config.prompt_version + ":goal-next-v21",
                        "max_search_rounds": min(self._config.max_search_rounds, 1),
                    }
                ),
            )
            return FrozenGoalNext(
                change_snapshot=change_snapshot,
                command=command,
                question=request,
                gap=assessment,
                related_goals=related,
            )

    def compute(self, principal: PrincipalContext, frozen: FrozenGoalNext) -> ReleasedGoalNext:
        return drive_steps(self.compute_steps(principal, frozen), self._answering.ask_with_receipt)

    def compute_steps(
        self,
        principal: PrincipalContext,
        frozen: FrozenGoalNext,
        *,
        prepare_question: Callable[[QuestionRequest], None] | None = None,
    ) -> Generator[QuestionRequest, ReleasedQuestionAnswer, ReleasedGoalNext]:
        with self._answering.authorization_boundary():
            goal = self.reauthorize(principal, frozen, current=True)
            assert goal is not None
            if goal.standing != "declared":
                raise GoalNextDenied(
                    "Proposed Goal requires explicit adoption before Next execution"
                )
            if self._authorizer is None or not self._authorizer(principal, goal):
                raise GoalNextDenied("Next resolution is not authorized")
            if prepare_question is not None:
                # This callback only advances answer_steps to its native request.
                # The enclosing reader scope ends before the question is yielded or
                # the coordinator opens the semantic journal/model conversation.
                prepare_question(frozen.question)
        released = yield frozen.question
        with self._answering.authorization_boundary():
            if released.answer.goal_next is None:
                raise GoalNextConflict("No validated Next was released")
            result = ReleasedGoalNext(frozen=frozen, released=released)
            self.reauthorize(principal, frozen, current=True)
            self._answering.reauthorize(principal, released)
            self.check_state_versions(principal, released.receipt.state_entry_ids)
            with self._connect() as connection:
                check_next_changes(
                    connection,
                    principal,
                    result,
                    capability_reader=self._answering.capability_reader,
                )
            return result

    def reauthorize(
        self, principal: PrincipalContext, frozen: FrozenGoalNext, *, current: bool
    ) -> GoalVersion | None:
        with self._answering.authorization_boundary():
            if principal != frozen.question.principal:
                raise GoalNextDenied("Next belongs to another authorized scope")
            # The current Gap reader below already authorizes this exact assessment's
            # complete receipt. Historical recovery has no such current view to reuse.
            if not current:
                self._gaps.reauthorize_assessment(principal, frozen.gap, current=False)
            snapshot = frozen.question.snapshot
            assert snapshot is not None
            if frozen.related_goals:
                visible = self._goals.load(
                    principal.tenant_id,
                    principal,
                    snapshot,
                    goal_ids=tuple(g.goal_id for g in frozen.related_goals),
                    limit=len(frozen.related_goals),
                    publication_sequence=frozen.question.goal_publication_sequence,
                )
                if {g.version_id for g in visible.goals} != {
                    g.version_id for g in frozen.related_goals
                }:
                    raise GoalNextDenied("Related Goal input is no longer authorized")
            self._answering.reauthorize_feedback(frozen.question)
            if current:
                self.check_feedback(principal, frozen)
                view = self._gaps.read_saved_answer(principal, frozen.gap.goal_id)
                if view.goal.standing != "declared":
                    raise GoalNextDenied(
                        "Proposed Goal requires explicit adoption before Next execution"
                    )
                if (
                    view.goal.status != "active"
                    or view.goal.version_id != frozen.command.expected_goal_version_id
                    or view.current_gap.assessment_id != frozen.command.expected_gap_assessment_id
                    or view.current_gap.freshness != "current"
                ):
                    raise GoalNextConflict("Next input assessment is no longer current")
                self.check_state_versions(principal, frozen.gap.released.receipt.state_entry_ids)
                with self._connect() as conn:
                    if frozen.related_goals:
                        heads = conn.execute(
                            "SELECT v.version_id FROM semantic_runs.goal_entries e "
                            "JOIN semantic_runs.goal_versions v ON v.tenant_id=e.tenant_id "
                            "AND v.goal_id=e.goal_id AND v.version=e.current_version "
                            "WHERE e.tenant_id=%s AND e.goal_id=ANY(%s)",
                            (str(principal.tenant_id), [g.goal_id for g in frozen.related_goals]),
                        ).fetchall()
                        if {r[0] for r in heads} != {g.version_id for g in frozen.related_goals}:
                            raise GoalNextConflict("Related Goal changed")
            return view.goal if current else None

    def check_feedback(self, principal: PrincipalContext, frozen: FrozenGoalNext) -> None:
        feedback, _ = load_feedback(self._connect, self._answering, principal, frozen.gap.goal_id)
        current = feedback if feedback.episodes else None
        if current != frozen.question.goal_feedback_context:
            raise GoalNextConflict("Goal feedback changed; resolve again")

    def check_state_versions(self, principal: PrincipalContext, versions: tuple[str, ...]) -> None:
        if not versions:
            return
        with self._connect() as conn:
            changed = conn.execute(
                "SELECT 1 FROM semantic_runs.object_local_state_entry_versions old "
                "JOIN semantic_runs.object_local_state_entry_versions newer "
                "ON newer.tenant_id=old.tenant_id AND newer.object_id=old.object_id "
                "AND newer.access_scope_digest=old.access_scope_digest "
                "AND newer.entry_id=old.entry_id AND newer.entry_version>old.entry_version "
                "WHERE old.tenant_id=%s AND old.entry_version_id=ANY(%s) LIMIT 1",
                (str(principal.tenant_id), list(versions)),
            ).fetchone()
        if changed is not None:
            raise GoalNextConflict("Referenced State changed")
