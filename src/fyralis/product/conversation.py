"""Interpretation delegates to existing native commands; receipts describe actual effects."""

import logging
import re
from collections.abc import Callable
from typing import Any, cast

from fyralis.answering import GroundedAnswer, QuestionRequest
from fyralis.app import (
    AuthoringNotFound,
    CreateGoalRequest,
    GoalClarificationConflict,
    GoalClarificationService,
    GoalDeclarationConflict,
    GoalDeclarationService,
    HumanFeedbackRequest,
)
from fyralis.evidence import EvidenceLedger
from fyralis.execution import (
    AskPreparationContext,
    DecisionReply,
    GoalPursuitAuthorityError,
    PreparationCommand,
    PreparationFeedback,
    WorkConflict,
    WorkKind,
    WorkNotFound,
    WorkPreparationNeeded,
    WorkService,
)
from fyralis.foundation import EvidenceId, ObjectId, PrincipalContext
from fyralis.product.work_intent import (
    assessment_only,
    maintenance_end_specified,
    slack_sending_requested,
    work_requested,
    work_timing_blocker,
)
from fyralis.semantic_loop import HumanReplyTarget, MessageInterpretation
from fyralis.tools import ToolRef

_SLACK_SEND_TOOLS = frozenset({ToolRef(tool_id="slack.message.post", version=1)})


class ProductConversation:
    def __init__(
        self,
        feedback: GoalClarificationService,
        *,
        owners: frozenset[ObjectId],
        goal_reader: Callable[..., Any],
        work: WorkService | None = None,
        work_references: Callable[
            [PrincipalContext, QuestionRequest], frozenset[str]
        ] = lambda p, r: frozenset(),
        workflow_authoring: Any = None,
        workflow_references: Callable[
            [PrincipalContext, QuestionRequest], frozenset[str]
        ] = lambda p, r: frozenset(),
        goal_declarations: GoalDeclarationService | None = None,
        goal_owner: ObjectId | None = None,
        resolve_goal_owner: Callable[[PrincipalContext, str], ObjectId | None] = lambda *_: None,
    ):
        self.feedback, self.owners, self.goal_reader = feedback, owners, goal_reader
        self.work = work
        # Host readers may return IDs from saved, currently authorized conversation receipts.
        # Client-supplied message_context and quoted/source prose never install a reference.
        self.work_references = work_references
        self.workflow_authoring, self.workflow_references = workflow_authoring, workflow_references
        self.goal_declarations, self.goal_owner = goal_declarations, goal_owner
        self.resolve_goal_owner = resolve_goal_owner

    def reply_target(
        self,
        principal: PrincipalContext,
        *,
        goal_id: str | None = None,
        work_id: str | None = None,
        message: str = "",
    ) -> HumanReplyTarget | None:
        if self.work is None:
            return None
        if work_id is None:
            match = re.match(
                r"^(?:please\s+)?(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?)?"
                r"(?:reply|respond|answer)\s+(?:to\s+)?work\s+([\w:-]+)",
                message.lstrip(),
                re.I,
            )
            work_id = match[1] if match else None
        service = getattr(self.work, "goal_pursuit_service", None)
        state = None
        if work_id is None and service is not None and goal_id is not None:
            goal = service.runtime.goal_gaps.read_goal(principal, goal_id)
            state = service.pursuits.find(principal, goal_id, goal.version_id)
            if state is not None:
                work_id = state.work_id
        if work_id is not None:
            try:
                frame = self.work.read(principal, work_id)
            except WorkNotFound:
                if state is None:
                    return None
            else:
                if goal_id is not None and frame.request.goal_id != goal_id:
                    raise PermissionError("The selected work belongs to another Goal")
                wait = frame.wait
                if (
                    frame.status == "waiting"
                    and wait
                    and wait.reason == "human_decision"
                    and wait.native_decision_id is None
                ):
                    return HumanReplyTarget(
                        kind="work",
                        record_id=work_id,
                        version=frame.version,
                        question_key=wait.key,
                        question=wait.question,
                        basis_digest=wait.decision.basis_digest if wait.decision else None,
                    )
        if service is None or state is None:
            return None
        target = service.reply_target(principal, state.pursuit_id)
        return HumanReplyTarget.model_validate(target) if target is not None else None

    def apply(self, request: QuestionRequest, answer: GroundedAnswer) -> dict[str, Any]:
        interpretation = answer.message_interpretation
        explicit = request.message_assignment
        if request.workspace_scope is not None and explicit is None and interpretation is not None:
            if interpretation.work_outcome is None or interpretation.work_control is not None:
                return {
                    "action_message": "Open the relevant Work or workflow review to make that change."
                }
            interpretation = MessageInterpretation(
                work_outcome=interpretation.work_outcome,
                work_passage=interpretation.work_passage,
                work_kind=interpretation.work_kind,
                work_values=interpretation.work_values,
            )
        creation = interpretation.create_record if interpretation is not None else None
        if explicit is None and creation is not None:
            message = request.user_message or ""
            if not _creation_requested(creation.kind, message, creation.passage):
                return {
                    "action_message": "Give a direct instruction for the Goal or workflow to create."
                }
            if creation.kind == "goal":
                assert creation.desired_state is not None
                return self._create_goal(
                    request,
                    creation.desired_state,
                    creation.owner,
                    pursue=creation.pursue and _new_goal_pursuit_requested(creation.passage),
                )
        if explicit == "add_workflow" or (explicit is None and creation is not None):
            assert request.user_message is not None
            if self.workflow_authoring is None:
                return {"action_message": "Workflow creation is unavailable in this workspace."}
            command_id = str(request.question_run_id)
            try:
                workflow = self.workflow_authoring.begin_draft(
                    request.principal,
                    PreparationCommand(
                        command_id=command_id,
                        instruction=request.user_message,
                        outcome=request.user_message[:2000],
                        context=AskPreparationContext(question_run_id=command_id),
                    ),
                )
            except PermissionError:
                return {
                    "action_message": "Your current role cannot create workflows in this workspace."
                }
            return {"workflow": workflow}
        if explicit is not None:
            assert request.user_message is not None
            interpretation = MessageInterpretation(
                work_outcome=request.user_message[:2000],
                work_passage=request.user_message,
                work_kind="execute",
                complete_goal=explicit != "work",
            )
        if interpretation is None:
            return {}
        result: dict[str, Any] = {}
        if interpretation.goal_reply is not None:
            reply = interpretation.goal_reply
            target = request.message_reply_target
            service = getattr(self.work, "goal_pursuit_service", None)
            if (
                not request.user_message
                or reply.passage not in request.user_message
                or not _control_requested("reply", request.user_message, reply.passage)
            ):
                return {"action_message": "Give your direct answer to the current Goal question."}
            if (
                service is None
                or target is None
                or target.kind != "goal_pursuit"
                or target.record_id != reply.pursuit_id
            ):
                return {"action_message": "Read the current Goal question before answering."}
            try:
                state = service.reply_pursuit(
                    request.principal,
                    target,
                    command_id=str(request.question_run_id),
                    clarification=reply.passage,
                )
                return {"goal_pursuit": state.model_dump(mode="json")}
            except (PermissionError, WorkNotFound):
                return {"action_message": "This Goal answer is unavailable under current access."}
            except (WorkConflict, ValueError) as error:
                return {"action_message": str(error)}
        if interpretation.workflow_control is not None:
            control = interpretation.workflow_control
            message = request.user_message or ""
            if control.passage not in message:
                raise ValueError("Workflow controls require a verbatim current instruction")
            if control.operation == "approve_trial" and (blocker := work_timing_blocker(message)):
                return {"action_message": blocker}
            if not _workflow_control_requested(control.operation, message, control.passage):
                result["action_message"] = (
                    "Give a direct instruction and specify whether the change is for this case "
                    "or future cases."
                )
            elif not (
                re.search(
                    r"(?<![\w:-])" + re.escape(control.authoring_id) + r"(?![\w-]|:[\w:-])",
                    control.passage.splitlines()[0],
                )
                or control.authoring_id in self.workflow_references(request.principal, request)
            ):
                result["action_message"] = "Open the saved workflow review you want to change."
            elif self.workflow_authoring is None:
                result["action_message"] = "Workflow teaching is currently unavailable."
            else:
                try:
                    self.workflow_authoring.read(request.principal, control.authoring_id)
                    # Native replay precedes fresh revision CAS; interrupted finalizers
                    # recover their prior command even when its reviewed revision is old.
                    result["workflow"] = self.workflow_authoring.record_control(
                        request.principal,
                        control.authoring_id,
                        command_id=str(request.question_run_id),
                        expected_revision=control.expected_revision,
                        target_digest=control.target_digest,
                        operation=control.operation,
                        passage=control.passage,
                    )
                except (PermissionError, WorkNotFound, AuthoringNotFound):
                    result["action_message"] = (
                        "This workflow review is unavailable under your current access."
                    )
                except (WorkConflict, ValueError) as error:
                    result["action_message"] = str(error)
        if interpretation.work_control is not None:
            kind = interpretation.work_control
            work_id = interpretation.work_id
            passage = interpretation.work_passage
            assert work_id is not None and passage is not None
            if not request.user_message or passage not in request.user_message:
                raise ValueError("Work controls require a verbatim current instruction")
            if kind == "resume" and (blocker := work_timing_blocker(request.user_message)):
                return {"action_message": blocker}
            if not _control_requested(kind, request.user_message, passage):
                result["action_message"] = (
                    "Give a direct instruction for the work you want to change."
                )
            elif not (
                re.search(
                    r"(?<![\w:-])" + re.escape(work_id) + r"(?![\w-]|:[\w:-])",
                    passage.splitlines()[0],
                )
                or work_id in self.work_references(request.principal, request)
                or work_id == request.message_work_id
                or (
                    request.message_reply_target is not None
                    and request.message_reply_target.kind == "work"
                    and request.message_reply_target.record_id == work_id
                )
            ):
                result["action_message"] = (
                    "Specify the exact work to change or open its saved conversation."
                )
            elif self.work is None:
                result["action_message"] = "Work controls are currently unavailable."
            else:
                try:
                    target = request.message_reply_target if kind == "reply" else None
                    decision = None
                    if kind == "reply":
                        if target is None or target.kind != "work" or target.record_id != work_id:
                            self.work.read(request.principal, work_id)
                            raise WorkConflict(
                                "Read the current human decision question before answering"
                            )
                        choice = interpretation.work_decision_choice
                        if target.basis_digest is not None:
                            if choice is None or not _decision_requested(choice, work_id, passage):
                                raise WorkConflict(
                                    "Explicitly choose approve or revise for this exact decision"
                                )
                            decision = DecisionReply(
                                basis_digest=target.basis_digest, choice=choice
                            )
                        elif choice is not None:
                            raise WorkConflict(
                                "This question needs an answer, not a decision choice"
                            )
                    controlled = self.work.control_intent_response(
                        request.principal,
                        work_id,
                        command_id=str(request.question_run_id),
                        kind=kind,
                        message=passage,
                        expected_version=target.version if target else None,
                        wait_key=target.question_key if target else None,
                        decision=decision,
                    )
                    if controlled.kind == "work":
                        result["work"] = controlled.work.model_dump(mode="json")
                    else:
                        result["action_message"] = (
                            "The change is confirmed. Work details are unavailable under current access."
                        )
                except (PermissionError, WorkNotFound):
                    result["action_message"] = "This work is unavailable under your current access."
                except (WorkConflict, ValueError) as error:
                    result["action_message"] = str(error)
        if interpretation.work_outcome is not None:
            if (
                not request.user_message
                or not interpretation.work_passage
                or interpretation.work_passage not in request.user_message
            ):
                raise ValueError("Work proposals require a verbatim current instruction")
            pursue_selected = interpretation.complete_goal and request.goal_id is not None
            if (
                interpretation.complete_goal
                and request.goal_id is None
                and re.search(
                    r"\b(?:this|that|the|my|our|selected|existing)\s+(?:goal|objective)\b",
                    interpretation.work_passage,
                    re.I,
                )
            ):
                return {**result, "action_message": "Which Goal would you like me to pursue?"}
            if explicit is None:
                requested = (
                    _goal_delegation_requested(request.user_message, interpretation.work_passage)
                    if pursue_selected
                    else work_requested(
                        request.user_message,
                        interpretation.work_passage,
                        maintenance=interpretation.work_kind == "maintain_outcome",
                    )
                )
                if not requested:
                    return {
                        **result,
                        "action_message": "Give a direct instruction for the work you want to start.",
                    }
            result["work_proposal"] = {
                "outcome": interpretation.work_outcome,
                "kind": interpretation.work_kind,
                "status": "needs_scope",
                "message": "Prepared work needs its exact inputs, completion checks "
                "and permitted scope.",
            }
            timing_blocker = work_timing_blocker(request.user_message)
            if timing_blocker is not None:
                result["work_proposal"].update(status="needs_clarification", message=timing_blocker)
            elif self.work is not None:
                try:
                    work = None
                    pursuit = None
                    selected = None
                    selector = getattr(self.work, "prepare_intent_command", None)
                    if (
                        not pursue_selected
                        and interpretation.work_kind == "execute"
                        and slack_sending_requested(interpretation.work_passage)
                        and not self.work.runner.dispatcher.discover(
                            request.principal, refs=_SLACK_SEND_TOOLS
                        )
                    ):
                        selected = PreparationFeedback(
                            status="unavailable",
                            message="Slack sending is unavailable in this workspace for your account.",
                        )
                    elif pursue_selected:
                        prepare_goal = getattr(self.work, "prepare_goal", None)
                        if request.goal_id is None or not callable(prepare_goal):
                            selected = PreparationFeedback(
                                status="unavailable",
                                message="Open a Goal with enabled Goal execution.",
                            )
                        else:
                            prepared = prepare_goal(
                                request.principal,
                                str(request.question_run_id),
                                request.user_message,
                                request.goal_id,
                                request.message_goal_version_id,
                                **(
                                    {"assessment_only": True}
                                    if explicit == "assess_goal"
                                    or assessment_only(request.user_message)
                                    else {}
                                ),
                            )
                            if isinstance(prepared, PreparationFeedback):
                                selected = prepared
                            else:
                                from fyralis.execution import GoalPursuit

                                if isinstance(prepared, GoalPursuit):
                                    pursuit = prepared
                                else:
                                    work = prepared  # Saved legacy admission recovery.
                    elif self.workflow_authoring is not None and callable(selector):
                        native_command = PreparationCommand(
                            command_id=str(request.question_run_id),
                            instruction=request.user_message,
                            outcome=interpretation.work_outcome,
                            kind=cast(WorkKind, interpretation.work_kind),
                            context=AskPreparationContext(
                                question_run_id=str(request.question_run_id)
                            ),
                            values=interpretation.work_values,
                        )
                        selected = selector(request.principal, native_command)
                        if (
                            isinstance(selected, PreparationFeedback)
                            and selected.slot == "method"
                            and selected.status in {"unavailable", "needs_clarification"}
                        ):
                            if native_command.kind != "maintain_outcome":
                                result["workflow"] = self.workflow_authoring.begin(
                                    request.principal, native_command
                                )
                                result.pop("work_proposal", None)
                                return result
                            has_end = maintenance_end_specified(
                                native_command.values.get("ends_at")
                            )
                            selected = PreparationFeedback(
                                status=selected.status if has_end else "needs_clarification",
                                slot="method" if has_end else "ends_at",
                                message=(
                                    "This request needs an approved monitoring method. "
                                    + selected.message
                                    if has_end
                                    else "Specify the end date, time and timezone. "
                                    "This request also needs an approved monitoring method."
                                ),
                            )
                    if isinstance(selected, PreparationCommand):
                        prepared = self.work.prepare_command(request.principal, selected)
                        if isinstance(prepared, PreparationFeedback):
                            result["work_proposal"].update(
                                status=prepared.status, message=prepared.message
                            )
                        else:
                            work = prepared
                    elif isinstance(selected, PreparationFeedback):
                        result["work_proposal"].update(
                            status=selected.status, message=selected.message
                        )
                    elif work is None and pursuit is None:
                        work = self.work.prepare_intent(
                            request.principal,
                            str(request.question_run_id),
                            request.user_message,
                            interpretation.work_outcome,
                            str(interpretation.work_kind),
                            values=interpretation.work_values,
                        )
                except WorkPreparationNeeded as error:
                    work = None
                    result["work_proposal"].update(
                        status=error.result.status,
                        message=error.result.question
                        or "This work needs a permitted company procedure.",
                    )
                except WorkConflict as error:
                    work = None
                    result["work_proposal"].update(status="needs_clarification", message=str(error))
                except GoalPursuitAuthorityError as error:
                    work = None
                    result["work_proposal"].update(status="denied", message=str(error))
                except PermissionError:
                    work = None
                    result["work_proposal"].update(
                        status="not_authorized",
                        message=(
                            "This goal is no longer available to your account. Reopen it to check access."
                            if pursue_selected
                            else "Your account does not have access to the resources needed for this work."
                        ),
                    )
                else:
                    if work is None:
                        explain = getattr(self.work.prepare, "explain", None)
                        if callable(explain):
                            detail = explain(
                                request.principal,
                                request.user_message,
                                interpretation.work_outcome,
                                str(interpretation.work_kind),
                            )
                            if detail is not None and detail.status != "resolved":
                                result["work_proposal"].update(
                                    status=detail.status,
                                    message=detail.question
                                    or "This work needs a permitted company procedure.",
                                )
                if work is not None:
                    result["work"] = work.model_dump(mode="json")
                    del result["work_proposal"]
                elif pursuit is not None:
                    result["goal_pursuit"] = pursuit.model_dump(mode="json")
                    del result["work_proposal"]
        if interpretation.report_kind != "none":
            if not request.user_message or any(
                p not in request.user_message for p in interpretation.report_passages
            ):
                raise ValueError("Report must come from the exact current message")
            command = HumanFeedbackRequest(
                command_id=str(request.question_run_id)
                + ":report:"
                + (request.message_goal_version_id or answer.goal_version_id or "company"),
                text=request.user_message,
                kind=interpretation.report_kind,
                goal_id=request.goal_id,
                goal_version_id=request.message_goal_version_id or answer.goal_version_id,
                context=request.message_context,
            )
            report: dict[str, Any] = {"kind": command.kind}
            try:
                report.update(
                    self.feedback.submit_feedback(
                        request.principal,
                        command,
                        owner_object_ids=self.owners,
                    )
                )
            except GoalClarificationConflict as error:
                report.update(
                    status="needs_review", message=str(error), retry=command.model_dump(mode="json")
                )
            except PermissionError:
                report.update(
                    status="not_saved", message="You don't have permission to save this report."
                )
            except Exception:
                logging.getLogger(__name__).exception("Conversational report could not be saved")
                report.update(
                    status="unconfirmed",
                    message="Fyralis could not confirm that your update was saved. "
                    "Retry here safely.",
                    retry=command.model_dump(mode="json"),
                )
            result["report"] = report
        if interpretation.action is not None:
            if not request.goal_id:
                result["action_message"] = "Choose a Goal so I can prepare that change."
                return result
            try:
                focus = self.goal_reader(request.principal, request.goal_id)
                if interpretation.action == "open_goal":
                    result["visual_result"] = {"type": "goal_focus", "goal_id": request.goal_id}
                elif interpretation.action == "refresh_next":
                    if focus.gap.assessment_id is None or focus.gap.freshness != "current":
                        result["action_message"] = (
                            "Review the current Goal assessment before refreshing its next step."
                        )
                    else:
                        result["proposed_action"] = {
                            "type": "refresh_goal_next",
                            "goal_id": request.goal_id,
                            "goal_version_id": focus.goal.version_id,
                            "gap_assessment_id": focus.gap.assessment_id,
                            "confirmation_required": True,
                        }
                else:
                    result["proposed_action"] = {
                        "type": "set_goal_pin",
                        "goal_id": request.goal_id,
                        "goal_version_id": focus.goal.version_id,
                        "pinned": interpretation.action == "pin",
                        "confirmation_required": True,
                    }
            except PermissionError:
                result["action_message"] = "This Goal is no longer accessible."
            except Exception:
                logging.getLogger(__name__).exception("Conversational action could not be prepared")
                result["action_message"] = (
                    "The change could not be prepared. "
                    "Your message and any saved report remain here."
                )
        return result

    def _create_goal(
        self, request: QuestionRequest, desired_state: str, owner: str | None, *, pursue: bool
    ) -> dict[str, Any]:
        if self.goal_declarations is None:
            return {"action_message": "Goal creation is unavailable in this workspace."}
        principal = request.principal
        owner_id = self.goal_owner if owner is None else self.resolve_goal_owner(principal, owner)
        if owner_id is None:
            return {"action_message": "Include an authorized Goal owner in your request."}
        command_id = str(request.question_run_id)
        try:
            declaration = self.goal_declarations.create(
                principal,
                CreateGoalRequest(
                    command_id=command_id,
                    owner_object_id=owner_id,
                    desired_state=desired_state.strip(),
                ),
            )
        except PermissionError:
            return {"action_message": "Your current role cannot create this Goal."}
        except GoalDeclarationConflict as error:
            return {"action_message": str(error)}
        goal = declaration.goal
        result: dict[str, Any] = {
            "created_goal_id": goal.goal_id,
            "visual_result": {"type": "goal_focus", "goal_id": goal.goal_id},
            "action_message": "Your Goal is saved.",
        }
        if not pursue:
            return result
        if blocker := work_timing_blocker(request.user_message or ""):
            return {**result, "action_message": "Goal saved. " + blocker}
        start = getattr(self.work, "prepare_goal", None)
        if not callable(start):
            return {
                **result,
                "action_message": "Goal saved. Pursuit is unavailable in this workspace.",
            }
        try:
            state = start(
                principal, command_id, request.user_message, goal.goal_id, goal.version_id
            )
        except (PermissionError, WorkNotFound):
            return {
                **result,
                "action_message": "Goal saved. Pursuit needs a current permitted scope.",
            }
        except (WorkConflict, ValueError) as error:
            return {**result, "action_message": "Goal saved. " + str(error)}
        if isinstance(state, PreparationFeedback):
            return {**result, "action_message": "Goal saved. " + state.message}
        return {**result, "goal_pursuit": state.model_dump(mode="json")}

    def read(self, principal: PrincipalContext, receipt: dict[str, Any]) -> dict[str, Any]:
        if goal_id := receipt.get("created_goal_id"):
            try:
                self.goal_reader(principal, goal_id)
            except (PermissionError, KeyError):
                return {"action_message": "This Goal is unavailable under your current access."}
        if receipt.get("workflow"):
            if self.workflow_authoring is None:
                receipt = {key: value for key, value in receipt.items() if key != "workflow"}
                receipt["action_message"] = "Workflow teaching is currently unavailable."
            else:
                try:
                    receipt = {
                        **receipt,
                        "workflow": self.workflow_authoring.read(
                            principal, receipt["workflow"]["authoring_id"]
                        ),
                    }
                except (PermissionError, AuthoringNotFound):
                    receipt = {key: value for key, value in receipt.items() if key != "workflow"}
                    receipt["action_message"] = (
                        "This workflow review is unavailable under your current access."
                    )
        if receipt.get("work"):
            if self.work is None:
                receipt = {k: v for k, v in receipt.items() if k != "work"}
                receipt["action_message"] = "Work is currently unavailable."
            else:
                saved = receipt["work"]
                receipt = {
                    **receipt,
                    "work": self.work.read(principal, saved["request"]["command_id"]).model_dump(
                        mode="json"
                    ),
                }
        if saved := receipt.get("goal_pursuit"):
            service = self.work.goal_pursuit_service if self.work is not None else None
            try:
                if service is None:
                    raise PermissionError("Goal assignments are unavailable")
                receipt = {
                    **receipt,
                    "goal_pursuit": service.read_pursuit(principal, saved["pursuit_id"]).model_dump(
                        mode="json"
                    ),
                }
            except (PermissionError, KeyError):
                receipt = {key: value for key, value in receipt.items() if key != "goal_pursuit"}
                receipt["action_message"] = (
                    "This Goal assignment is unavailable under your current access."
                )
        report = receipt.get("report")
        if report and report.get("evidence_id"):
            item = EvidenceLedger(self.feedback._connect).get(
                principal.tenant_id,
                EvidenceId(report["evidence_id"]),
                principal,
            )
            if item is None:
                return {
                    **receipt,
                    "report": {
                        "status": "unavailable",
                        "message": "The saved report is no longer accessible.",
                    },
                }
        return receipt


def _creation_requested(kind: str, message: str, passage: str) -> bool:
    if not _goal_delegation_requested(message, passage):
        return False
    prefix = (
        r"^(?:please\s+)?(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?)?"
        "(?:(?:i\\s+(?:want|need)\\s+you\\s+to|i(?:['\u2019]d|\\s+would)\\s+like\\s+you\\s+to)\\s+)?"
        r"(?:create|draft|add|set|make|turn|build|define|save|write|register|start)\b"
    )
    noun = (
        r"(?:goal|objective)" if kind == "goal" else r"(?:workflow|reusable\s+(?:process|method))"
    )
    return bool(re.match(prefix, passage, re.I) and re.search(r"\b" + noun + r"\b", passage, re.I))


def _new_goal_pursuit_requested(passage: str) -> bool:
    if re.search(
        "\\b(?:don't|don\u2019t|do not|without|after approval|if approved)\\b", passage, re.I
    ):
        return False
    directive = re.search(
        r"\b(?:and|then)\s+(?:please\s+)?(?:pursue|start\s+(?:pursuing|working|work)"
        r"|begin\s+(?:pursuing|working|work)|get\s+(?:started|to work)|work\s+(?:on|toward))\b",
        passage,
        re.I,
    )
    return directive is not None and not re.search(
        r"\b(?:after|before|until|when|unless|if)\b",
        passage[directive.end() :],
        re.I,
    )


def _workflow_control_requested(kind: str, message: str, passage: str) -> bool:
    if not message.lstrip().startswith(passage) or passage.lstrip().startswith(
        ('"', "'", "`", ">")
    ):
        return False
    text = passage.lstrip()
    if re.match(r"^(?:if|suppose|imagine|what|how|why|whether|should)\b", text, re.IGNORECASE):
        return False
    if kind == "answer":
        return "?" not in text and re.match(r"^(?:could|would|can)\b", text, re.I) is None
    if kind == "save_method" and not re.search(
        r"\b(?:method|workflow|approach|next time|future|reuse)\b", text, re.I
    ):
        return False
    if kind == "revise_method" and not re.search(
        r"\b(?:future|next time|every|always|from now on|saved method|saved workflow)\b", text, re.I
    ):
        return False
    if kind == "revise_case" and not re.search(
        r"\b(?:this case|this run|this trial|just this|only this|for now)\b", text, re.I
    ):
        return False
    polite = r"(?:please\s+)?(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?)?"
    verbs = {
        "approve_trial": r"(?:run|execute|start|go ahead)",
        "save_method": r"(?:save|remember|use .*(?:next time|future|every time))",
        "cancel": r"(?:cancel|stop|abort)",
        "revise_case": r"(?:change|update|use|count|include|exclude|treat|flag|keep|only|for)",
        "revise_method": r"(?:change|update|use|count|include|exclude|treat|flag|keep|only|for)",
    }
    return re.match(r"^" + polite + verbs[kind] + r"\b", text, re.I) is not None


def _decision_requested(choice: str, work_id: str, passage: str) -> bool:
    header = (
        r"^(?:please\s+)?(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?)?"
        r"(?:reply|respond|answer)\s+(?:to\s+)?work\s+"
    )
    text = re.sub(header + re.escape(work_id) + r"\s*:\s*", "", passage, flags=re.I)
    if "?" in text or text.lstrip().startswith(('"', "'", "`", ">")):
        return False
    if choice == "approve":
        return (
            re.fullmatch(
                r"(?:please\s+)?(?:i\s+)?(?:approve|accept)"
                r"(?:\s+(?:this(?:\s+exact)?(?:\s+(?:change|action|decision|request))?|it))?[.!]?",
                text.strip(),
                re.I,
            )
            is not None
        )
    verbs = r"(?:revise|reject|request\s+revision)"
    return re.match(r"^(?:please\s+)?(?:i\s+)?" + verbs + r"\b", text.strip(), re.I) is not None


def _goal_delegation_requested(message: str, passage: str) -> bool:
    """The typed interpretation supplies intent. Check its current authored passage."""

    text, directive = message.lstrip(), passage.lstrip()
    offset = text.find(directive)
    if offset < 0:
        return False
    preceding = text[:offset].rstrip()
    if preceding and not preceding.endswith((".", "!", "?")):
        return False
    if directive.startswith(('"', "'", "“", "\u2018", "\x60", ">")) or any(
        quote.start() <= offset < quote.end()
        for quote in re.finditer(
            "\"[^\"]*\"|“[^”]*”|\u2018[^\u2019]*\u2019|(?<!\\w)\\'[^\\'\\n]*\\'(?!\\w)|"
            r"\x60[^\x60]*\x60|^[ \t]*>[^\n]*",
            text,
            re.M,
        )
    ):
        return False
    non_directive = (
        r"^(?:please\s+)?(?:if|unless|imagine|suppose|hypothetically|"
        "never|do\\s+not|don['\u2019]t|hold\\s+off|"
        "i\\s+(?:do\\s+not|don['\u2019]t)\\s+(?:want|need)\\s+you\\s+to)\\b"
    )
    information_request = (
        r"^(?:(?:can|could|would|will)\s+you\s+)?(?:please\s+)?"
        r"(?:explain|tell\s+me|describe|summarize|outline)\b"
    )
    information_question = directive.rstrip().endswith("?") and re.match(
        r"^(?:what|how|why|where|when|which|who|whether|is|are|has|have|do|does|did|should)\b",
        directive,
        re.I,
    )
    return not (
        re.match(non_directive, text, re.I)
        or re.match(non_directive, directive, re.I)
        or re.match(information_request, directive, re.I)
        or information_question
    )


def _control_requested(kind: str, message: str, passage: str) -> bool:
    """Fail closed on source quotes and questions even if interpretation proposes a control.

    The model supplies understanding, not authority. Host context resolves the work separately;
    a supported current directive must lead the actual user message. Unrecognized phrasing asks
    for clarification rather than silently acting on a quoted instruction.
    """
    if not message.lstrip().startswith(passage) or passage.lstrip().startswith(
        ('"', "'", "`", ">")
    ):
        return False
    polite = r"(?:please\s+)?(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?)?"
    verbs = {
        "cancel": r"(?:cancel|stop|abort)",
        "resume": r"(?:resume|continue)",
        "steer": r"(?:change|update|use|send|route|ask|switch|make|set|replace|do|don't)",
        "reply": r"(?:reply|respond|answer)",
    }
    if re.match(r"^" + polite + verbs[kind] + r"\b", passage.lstrip(), re.IGNORECASE):
        return True
    if kind != "reply":
        return False
    # A direct answer may be a name or short statement rather than an imperative. It is only
    # usable after native control_intent binds an exact current human-decision wait.
    return (
        "?" not in passage
        and re.match(
            r"^(?:if|suppose|imagine|what|how|why|whether|could|would|can|should)\b",
            passage.lstrip(),
            re.IGNORECASE,
        )
        is None
    )
