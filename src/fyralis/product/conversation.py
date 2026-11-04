"""Interpretation delegates to existing native commands; receipts describe actual effects."""

import logging
import re
from collections.abc import Callable
from typing import Any, cast

from fyralis.answering import GroundedAnswer, QuestionRequest
from fyralis.app.goal_clarifications import (
    GoalClarificationConflict,
    GoalClarificationService,
    HumanFeedbackRequest,
)
from fyralis.app.workflow_authoring_store import AuthoringNotFound
from fyralis.evidence import EvidenceLedger
from fyralis.execution import WorkConflict, WorkNotFound, WorkPreparationNeeded, WorkService
from fyralis.execution.preparation_contracts import (
    AskPreparationContext,
    PreparationCommand,
    PreparationFeedback,
    WorkKind,
)
from fyralis.foundation import EvidenceId, ObjectId, PrincipalContext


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
    ):
        self.feedback, self.owners, self.goal_reader = feedback, owners, goal_reader
        self.work = work
        # Host readers may return IDs from saved, currently authorized conversation receipts.
        # Client-supplied message_context and quoted/source prose never install a reference.
        self.work_references = work_references
        self.workflow_authoring, self.workflow_references = workflow_authoring, workflow_references

    def apply(self, request: QuestionRequest, answer: GroundedAnswer) -> dict[str, Any]:
        interpretation = answer.message_interpretation
        if interpretation is None:
            return {}
        result: dict[str, Any] = {}
        if interpretation.workflow_control is not None:
            control = interpretation.workflow_control
            message = request.user_message or ""
            if control.passage not in message:
                raise ValueError("Workflow controls require a verbatim current instruction")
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
            ):
                result["action_message"] = (
                    "Specify the exact work to change or open its saved conversation."
                )
            elif self.work is None:
                result["action_message"] = "Work controls are currently unavailable."
            else:
                try:
                    controlled = self.work.control_intent(
                        request.principal,
                        work_id,
                        command_id=str(request.question_run_id),
                        kind=kind,
                        message=passage,
                    )
                    result["work"] = controlled.model_dump(mode="json")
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
            result["work_proposal"] = {
                "outcome": interpretation.work_outcome,
                "kind": interpretation.work_kind,
                "status": "needs_scope",
                "message": "Prepared work needs its exact inputs, completion checks "
                "and permitted scope.",
            }
            if self.work is not None:
                try:
                    work = None
                    selected = None
                    selector = getattr(self.work, "prepare_intent_command", None)
                    if self.workflow_authoring is not None and callable(selector):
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
                            result["workflow"] = self.workflow_authoring.begin(
                                request.principal, native_command
                            )
                            result.pop("work_proposal", None)
                            return result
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
                    else:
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
                except PermissionError:
                    work = None
                    result["work_proposal"].update(
                        status="not_authorized",
                        message="This work needs a current permitted company scope.",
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

    def read(self, principal: PrincipalContext, receipt: dict[str, Any]) -> dict[str, Any]:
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
