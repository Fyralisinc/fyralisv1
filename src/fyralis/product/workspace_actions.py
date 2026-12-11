"""Transport-neutral, closed access to the workspace's existing native services.

This is an adapter, not an executor. Native owners retain authorization, expected
versions, review tokens, idempotency, uncertain effects and durable outcomes.
"""

from __future__ import annotations

import inspect
import json
from typing import Any

from fyralis.foundation import PrincipalContext


def _json(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    if isinstance(value, tuple | list):
        return [_json(item) for item in value]
    if isinstance(value, dict):
        return {key: _json(item) for key, item in value.items()}
    return value


def _validated(model: Any, value: dict[str, Any]) -> Any:
    # The transport supplies JSON dates and exact decimal strings, just like web.
    return model.model_validate_json(json.dumps(value))


class WorkspaceActions:
    """Only explicitly installed owners are available; CEO is not a grant."""

    def __init__(
        self,
        *,
        work: Any = None,
        authoring: Any = None,
        presets: Any = None,
        workspace: Any = None,
        follow_ups: Any = None,
        attention: Any = None,
        feedback: Any = None,
        feedback_owners: frozenset[Any] = frozenset(),
        evidence: Any = None,
    ) -> None:
        self.work, self.authoring, self.presets = work, authoring, presets
        self.workspace, self.follow_ups, self.attention = workspace, follow_ups, attention
        self.feedback, self.feedback_owners = feedback, feedback_owners
        self.evidence = evidence

    def _owner(self, name: str) -> Any:
        owner = getattr(self, name)
        if owner is None:
            raise PermissionError(f"{name} is unavailable in this configured workspace")
        return owner

    def execute(
        self,
        principal: PrincipalContext,
        operation: str,
        arguments: dict[str, Any],
        *,
        request_id: str,
    ) -> dict[str, Any]:
        """Dispatch one bounded command, preserving its native payload and receipt."""
        if len(json.dumps(arguments).encode()) > 128_000:
            raise ValueError("Shorten the workspace command")
        args = dict(arguments)
        if operation == "capabilities":
            if args:
                raise ValueError("Capabilities takes no arguments")
            available = [
                name
                for name in (
                    "work",
                    "authoring",
                    "presets",
                    "workspace",
                    "follow_ups",
                    "attention",
                    "feedback",
                )
                if getattr(self, name) is not None
            ]
            operations = {
                "work": "work.list, work.read, work.prepare, work.submit, work.control, work.tools",
                "authoring": "workflow.read, workflow.command",
                "presets": "preset.choices, preset.preview, preset.read, preset.confirm, preset.setup, preset.review_setup, preset.reply_review, preset.promise_review, monitor.read, monitor.control",
                "workspace": "workspace.index, workspace.detail, workspace.setup, workspace.case_evidence, workspace.metric",
                "follow_ups": "follow_up.context, follow_up.issue, follow_up.read, follow_up.share, follow_up.revoke, follow_up.accept, follow_up.update, follow_up.shared, follow_up.shared_record",
                "attention": "attention.read",
                "feedback": "feedback.submit",
            }
            return {
                "available": available,
                "authority": "Native role and source grants apply",
                "operations": {name: operations[name] for name in available},
                "guidance": "Use the exact native review token, current revision and source selection from the preceding read. Registered tools execute through controlled Work.",
            }
        if operation.startswith("work."):
            result = self._work(principal, operation.removeprefix("work."), args, request_id)
        elif operation.startswith("workflow."):
            owner = self._owner("authoring")
            aid = self._key(args.pop("authoring_id"))
            if operation == "workflow.read":
                self._empty(args)
                result = owner.read(principal, aid)
            elif operation == "workflow.command":
                from fyralis.app import WorkflowCommand

                command = _validated(WorkflowCommand, {**args, "command_id": request_id})
                result = owner.command(principal, aid, command)
            else:
                raise ValueError("Unsupported workflow operation")
        elif operation.startswith("preset.") or operation.startswith("monitor."):
            result = self._preset(principal, operation, args, request_id)
        elif operation.startswith("follow_up."):
            result = self._follow_up(
                principal, operation.removeprefix("follow_up."), args, request_id
            )
        elif operation.startswith("workspace."):
            owner = self._owner("workspace")
            action = operation.removeprefix("workspace.")
            if action == "index":
                self._empty(args)
                result = owner.index(principal)
            elif action in {"detail", "setup", "case_evidence", "metric"}:
                # Each named reader reconstructs source membership itself.
                reader = getattr(owner, action)
                try:
                    inspect.signature(reader).bind(principal, **args)
                except TypeError as error:
                    raise ValueError(
                        "Use the required fields of the selected workspace read; remove unknown fields."
                    ) from error
                for key, value in args.items():
                    if key == "offset":
                        if type(value) is not int or value < 0:
                            raise ValueError("Use a nonnegative integer offset")
                    elif value is not None and (
                        not isinstance(value, str) or not 1 <= len(value) <= 200
                    ):
                        raise ValueError("Use one bounded text selector for each workspace field")
                result = reader(principal, **args)
            else:
                raise ValueError("Unsupported workspace read")
        elif operation == "attention.read":
            self._empty(args)
            result = self._owner("attention").read(principal)
        elif operation == "feedback.submit":
            from fyralis.app import HumanFeedbackOrigin, HumanFeedbackRequest

            self._owner("evidence")
            request = _validated(HumanFeedbackRequest, {**args, "command_id": request_id})
            result = self._owner("feedback").submit_feedback(
                principal,
                request,
                owner_object_ids=self.feedback_owners,
                origin=HumanFeedbackOrigin(channel="ask"),
            )
        else:
            raise ValueError("Unsupported workspace operation; ask for capabilities")
        envelope = {"operation": operation, "request_id": request_id, "result": _json(result)}
        if operation == "preset.confirm":
            # Keep the canonical native acknowledgement unchanged across channels.
            # Display context is separately fenced against the exact reviewed plan.
            preview = self._owner("presets").read(principal, arguments["token"])
            envelope["staff_case_confirmation"] = {
                "plan": _json(preview.plan),
                "title": preview.title,
                "activation_reused": result["subscription_id"] != arguments["token"],
            }
        if operation == "workspace.detail":
            from fyralis.answering import WorkspaceAskScope
            from fyralis.product.workflow_workspace import WorkflowWorkspaceDetail

            # Only the native typed read can issue a selected source scope. A
            # similarly shaped dictionary from another adapter supplies no authority.
            if (
                isinstance(result, WorkflowWorkspaceDetail)
                and result.subscription_id
                and result.snapshot_id
            ):
                envelope["workspace_scope"] = WorkspaceAskScope(
                    subscription_id=result.subscription_id,
                    snapshot_id=result.snapshot_id,
                    case_id=result.selection_id,
                ).model_dump(mode="json")
                # The complete native receipt remains available for the fresh
                # delivery fence; the chat shows bounded fields of this exact read.
                lines = [result.label, "Source coverage: " + result.coverage]
                if result.selected_record is not None:
                    record = result.selected_record
                    lines.extend(
                        (
                            record.label[:300],
                            "Status: " + record.status,
                            (record.reason or "")[:700],
                        )
                    )
                    for cell in record.cells[:8]:
                        lines.append(
                            cell.label[:100]
                            + ": "
                            + (cell.value or "Not recorded")[:500]
                            + (" " + cell.unit if cell.unit else "")
                        )
                elif result.selected_case is not None:
                    selected = result.selected_case
                    lines.extend((" / ".join(selected.key)[:300], "Status: " + selected.status))
                    if selected.next_actor:
                        lines.append("Next actor: " + selected.next_actor[:200])
                    lines.extend(
                        measure.label[:100]
                        + ": "
                        + str(measure.value)[:500]
                        + (" " + measure.unit if measure.unit else "")
                        for measure in selected.measures[:8]
                    )
                for source in result.sources[:4]:
                    lines.append(
                        "Original: "
                        + str(source.evidence_id)[:200]
                        + " · revision "
                        + str(source.revision)
                    )
                envelope["answer"] = "\n".join(lines)[:7500]
        return envelope

    @staticmethod
    def _empty(args: dict[str, Any]) -> None:
        if args:
            raise ValueError("Unexpected workspace arguments")

    @staticmethod
    def _key(value: Any) -> str:
        if not isinstance(value, str) or not 1 <= len(value) <= 200:
            raise ValueError("Use one bounded text identifier from the current native read")
        return value

    def _work(
        self, principal: PrincipalContext, action: str, args: dict[str, Any], request_id: str
    ) -> Any:
        from fyralis.execution import (
            PreparationCommand,
            PreparationFeedback,
            WorkConflict,
            WorkNotFound,
            WorkRequest,
        )
        from fyralis.product.work import WorkControl
        from fyralis.product.work_replies import read_detail

        owner = self._owner("work")
        if action == "read":
            wid = self._key(args.pop("work_id"))
            self._empty(args)
            return read_detail(owner, principal, wid)
        if action == "list":
            if set(args) - {"status", "cursor", "goal_id"}:
                raise ValueError("Unsupported Work filter")
            for key, value in args.items():
                if value is not None:
                    if key == "cursor":
                        if not isinstance(value, str) or not 1 <= len(value) <= 2000:
                            raise ValueError("Use the text cursor returned by the native Work list")
                    else:
                        self._key(value)
            if args.get("status") is not None and args["status"] not in {
                "queued",
                "running",
                "waiting",
                "needs_attention",
                "completed",
                "failed",
                "cancelled",
            }:
                raise ValueError("Use a supported native Work status")
            return owner.list(principal, **args)
        if action == "prepare":
            context = args.get("context", {"kind": "ask"})
            if isinstance(context, dict) and context.get("kind") == "ask":
                # The admitted transport event is the current native Ask origin.
                # A handset cannot know its provider event ID before sending.
                args["context"] = {**context, "question_run_id": request_id}
            command = _validated(PreparationCommand, {**args, "command_id": request_id})
            if command.context.kind == "goal_completion":
                # Same web guard: old whole-Goal jobs are recovery-only.
                owner.read(principal, command.command_id)
            if owner.prepare_intent_command is not None:
                command = owner.prepare_intent_command(principal, command)
            prepared = (
                command
                if isinstance(command, PreparationFeedback)
                else owner.prepare_command(principal, command)
            )
            if isinstance(prepared, PreparationFeedback):
                # Unissued alternatives/labels have no retained native read fence.
                return self._preparation_feedback(prepared.status)
            return prepared
        if action == "submit":
            request = _validated(WorkRequest, args)
            # The reviewed preparation owns this identity. A second chat message
            # submits that exact prepared request; it must not rename it.
            try:
                prior = owner.read(principal, request.command_id)
            except WorkNotFound:
                prior = None
            if prior is not None:
                if prior.request != request:
                    raise WorkConflict("The prepared request changed; reopen its native review")
                return prior
            return owner.submit(principal, request)
        if action == "control":
            wid = self._key(args.pop("work_id"))
            command = _validated(WorkControl, {**args, "command_id": request_id})
            return owner.control_response(principal, wid, **command.model_dump())
        if action == "tools":
            self._empty(args)
            return owner.runner.dispatcher.discover(principal)
        raise ValueError(
            "Unsupported Work operation; use native Work for registered tool execution"
        )

    @staticmethod
    def _preparation_feedback(status: str) -> dict[str, str]:
        messages = {
            "needs_clarification": "This Work request needs clarification. Read the available method/tool inputs and prepare a corrected request.",
            "unavailable": "This configured workspace cannot prepare that Work. Read its available methods and choose a supported operation.",
            "denied": "This Work request is outside the signed operator's current authority. Ask the workspace owner to review the required role and source grants.",
        }
        return {"status": status, "message": messages[status]}

    def _preset(
        self, principal: PrincipalContext, operation: str, args: dict[str, Any], request_id: str
    ) -> Any:
        from fyralis.app import (
            CollectionsPromiseReview,
            MonitorControl,
            StaffCaseReplyReview,
            control_monitor,
            monitor_view,
        )
        from fyralis.product.staff_preset_setup import read_preset_setup, review_preset_setup

        owner = self._owner("presets")
        if operation == "preset.choices":
            self._empty(args)
            return owner.choices(principal)
        if operation == "preset.preview":
            preset = self._key(args.pop("preset"))
            self._empty(args)
            if preset not in owner.choices(principal):
                raise PermissionError("Choose a preset available to the signed operator")
            return owner.preview(principal, request_id, preset)
        if operation in {"preset.read", "preset.confirm"}:
            token = self._key(args.pop("token"))
            self._empty(args)
            if operation == "preset.read":
                return owner.read(principal, token)
            subscription_id, binding = owner.reviews.confirm(principal, token, owner.cases)
            return {"subscription_id": subscription_id, "method": binding}
        if operation == "preset.setup":
            preset = self._key(args.pop("preset"))
            self._empty(args)
            return read_preset_setup(owner.cases, principal, preset)
        if operation == "preset.review_setup":
            preset = self._key(args.pop("preset"))
            return review_preset_setup(
                owner.cases,
                owner.reviews,
                principal,
                preset,
                json.dumps({**args, "request_id": request_id}).encode(),
            )
        if operation in {"preset.reply_review", "preset.promise_review"}:
            sid, cid = self._key(args.pop("subscription_id")), self._key(args.pop("case_id"))
            model, method = (
                (StaffCaseReplyReview, owner.cases.review_reply)
                if operation == "preset.reply_review"
                else (CollectionsPromiseReview, owner.cases.review_collection_promise)
            )
            return method(principal, sid, cid, _validated(model, args)).model_dump(
                mode="json", exclude={"pending", "needs_run"}
            )
        sid = self._key(args.pop("subscription_id"))
        if operation == "monitor.read":
            self._empty(args)
            return monitor_view(owner.cases, principal, sid)
        if operation == "monitor.control":
            command = _validated(MonitorControl, {**args, "command_id": request_id})
            return control_monitor(owner.cases, principal, sid, command)
        raise ValueError("Unsupported preset or monitor operation")

    def _follow_up(
        self, principal: PrincipalContext, action: str, args: dict[str, Any], request_id: str
    ) -> Any:
        from fyralis.app import FollowUpUpdateCommand
        from fyralis.product.record_followups import RecordSelection, RequestFollowUp, ShareFollowUp

        owner = self._owner("follow_ups")
        if action == "context":
            return owner.context(principal, _validated(RecordSelection, args))
        if action == "issue":
            return owner.issue(
                principal, _validated(RequestFollowUp, {**args, "command_id": request_id})
            )
        if action == "shared":
            self._empty(args)
            return owner.shared(principal)
        fid = self._key(args.pop("follow_up_id"))
        if action == "share":
            return owner.share(principal, fid, _validated(ShareFollowUp, args))
        if action == "update":
            return owner.add_update(
                principal,
                fid,
                _validated(FollowUpUpdateCommand, {**args, "command_id": request_id}),
            )
        if action in {"read", "accept", "revoke", "shared_record"}:
            self._empty(args)
            return getattr(owner, action)(principal, fid)
        raise ValueError("Unsupported follow-up operation")

    def authorize(
        self,
        principal: PrincipalContext,
        operation: str,
        arguments: dict[str, Any],
        result: dict[str, Any],
    ) -> None:
        """Fresh delivery fence. Never replay a mutation to authorize its reply."""
        if operation == "capabilities":
            return
        if operation.startswith("work."):
            from fyralis.product.work_replies import read_detail

            owner = self._owner("work")
            payload = result.get("result", {})
            if (
                operation == "work.prepare"
                and isinstance(payload, dict)
                and payload.get("status") in {"needs_clarification", "unavailable", "denied"}
            ):
                if payload != self._preparation_feedback(payload["status"]):
                    raise PermissionError("Unissued preparation feedback contains protected fields")
                return
            frame = payload.get("work", payload) if isinstance(payload, dict) else {}
            wid = arguments.get("work_id") or frame.get("request", {}).get("command_id")
            if wid:
                current = (
                    read_detail(owner, principal, wid)
                    if operation == "work.read"
                    else owner.read(principal, wid)
                )
                expected = payload if operation == "work.read" else frame
                if _json(current) != expected:
                    raise PermissionError("Work changed; request its current status")
            elif operation == "work.list":
                # Listing membership can change: require exact fresh visible result.
                if _json(owner.list(principal, **arguments)) != payload:
                    raise PermissionError("Work listing changed; request a fresh status")
            elif operation == "work.tools":
                if _json(owner.runner.dispatcher.discover(principal)) != payload:
                    raise PermissionError("Available tools changed")
            else:
                raise PermissionError("Native Work receipt is unavailable")
            return
        if operation.startswith("workflow."):
            current = self._owner("authoring").read(principal, arguments["authoring_id"])
            if _json(current) != result["result"]:
                raise PermissionError("Workflow changed; review its current revision")
            return
        if operation.startswith("preset."):
            owner = self._owner("presets")
            if operation in {"preset.reply_review", "preset.promise_review"}:
                cases = owner.cases.cases(principal, arguments["subscription_id"])
                current = next(
                    (case for case in cases if case.case_id == arguments["case_id"]), None
                )
                if (
                    current is None
                    or current.model_dump(mode="json", exclude={"pending", "needs_run"})
                    != result["result"]
                ):
                    raise PermissionError("Reviewed case changed")
                return
            token = arguments.get("token") or result.get("result", {}).get("token")
            if token:
                current = _json(owner.read(principal, token))
                if operation == "preset.confirm":
                    sid, method = owner.reviews.acknowledgement(principal, token)
                    if result["result"] != {"subscription_id": sid, "method": _json(method)}:
                        raise PermissionError(
                            "The activation receipt identifies a different installation"
                        )
                    display = result.get("staff_case_confirmation")
                    # Historical saved receipts lack display context; their native
                    # acknowledgement still passes the original exact receipt fence.
                    if display is not None and display != {
                        "plan": current["plan"],
                        "title": current.get("title"),
                        "activation_reused": sid != token,
                    }:
                        raise PermissionError(
                            "The activation display differs from its reviewed plan"
                        )
                elif current != result["result"]:
                    raise PermissionError("Preset review changed")
            elif operation in {"preset.choices", "preset.setup"}:
                fresh = self.execute(principal, operation, arguments, request_id="delivery-read")
                if fresh["result"] != result["result"]:
                    raise PermissionError("Preset source or role changed; review again")
            else:
                raise PermissionError("Native review receipt is unavailable")
            return
        if operation.startswith("monitor."):
            from fyralis.app import monitor_view

            current = _json(
                monitor_view(self._owner("presets").cases, principal, arguments["subscription_id"])
            )
            saved = {key: value for key, value in result["result"].items() if key != "receipt"}
            if current != saved:
                raise PermissionError("Monitor changed; request its current status")
            return
        if operation.startswith("follow_up."):
            owner = self._owner("follow_ups")
            fid = arguments.get("follow_up_id") or result.get("result", {}).get("id")
            if fid:
                reader = (
                    owner.shared_record if operation == "follow_up.shared_record" else owner.read
                )
                if _json(reader(principal, fid)) != result["result"]:
                    raise PermissionError("Follow-up changed; request its current status")
            else:
                fresh = self.execute(principal, operation, arguments, request_id="delivery-read")
                if fresh["result"] != result["result"]:
                    raise PermissionError("Follow-up context changed")
            return
        if operation.startswith("workspace.") or operation == "attention.read":
            fresh = self.execute(principal, operation, arguments, request_id="delivery-read")
            if fresh["result"] != result["result"]:
                raise PermissionError("Workspace sources changed; request a fresh read")
            return
        if operation == "feedback.submit":
            from fyralis.foundation import EvidenceId

            eid = EvidenceId(result["result"]["evidence_id"])
            if self._owner("evidence").get(principal.tenant_id, eid, principal) is None:
                raise PermissionError("Saved report is no longer visible")
            return
        raise PermissionError("Use the authorized saved Ask receipt for this result")
