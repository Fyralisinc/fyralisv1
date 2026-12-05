"""The Ask conversation and its signed workflow-review controls."""

from __future__ import annotations

from fyralis.connectors.operations.workflow_records import RecordCheck


async def ask(request, text, *, request_id, thread_id):
    import asyncio

    response = await request(
        "POST",
        "/api/ask",
        {
            "mode": "auto",
            "question": text,
            "message_text": text,
            "request_id": request_id,
            "thread_id": thread_id,
        },
        status=(200, 202),
    )
    body = response[0] if isinstance(response, tuple) else response
    deadline = asyncio.get_running_loop().time() + 240
    while (
        body.get("status") in {"pending", "running"}
        and asyncio.get_running_loop().time() < deadline
    ):
        await asyncio.sleep(0.1)
        response = await request("GET", "/api/ask/" + body["conversation_id"], status=(200, 202))
        body = response[0] if isinstance(response, tuple) else response
    assert (body.get("message_receipt") or {}).get("workflow"), body
    return body["message_receipt"]["workflow"]


async def command(request, frame, operation, *, command_id, **payload):
    response = await request(
        "POST",
        f"/api/workflows/authoring/{frame['authoring_id']}/commands",
        {
            "command_id": command_id,
            "expected_revision": frame["revision"],
            "operation": operation,
            "target_digest": frame.get("review_digest"),
            "payload": payload,
        },
    )
    body = response[0] if isinstance(response, tuple) else response
    return body["workflow"]


async def refresh(request, frame):
    response = await request("GET", f"/api/workflows/authoring/{frame['authoring_id']}")
    body = response[0] if isinstance(response, tuple) else response
    return body["workflow"]


class RecordTeachingModel:
    """Provider fixture builds a proposed method from supplied source/rule shapes.

    Production owns compilation, independent checks, consent, dispatch and saving.
    """

    def __init__(
        self,
        name,
        question,
        recipient,
        rule,
        case_id="first-trial",
        *,
        staff_questions: dict[str, str] | None = None,
        measures: tuple[RecordCheck, ...] = (),
    ):
        self.name = name
        self.rule, self.case_id = rule, case_id
        self.staff_questions = dict(staff_questions or {})
        self.staff_questions.setdefault(recipient, question)
        self.measures = measures

    def source_refs(self, rule):
        return tuple(
            dict.fromkeys(
                operand.source for check in (rule, *self.measures) for operand in check.sources
            )
        )

    def values(self, rule, case_id):
        values = {
            "case": case_id,
            "reports": {"native_id": "workflow-reports"},
        }
        for i, (recipient, question) in enumerate(self.staff_questions.items()):
            suffix = str(i) if i else ""
            values["question" + suffix] = question
            values["recipient" + suffix] = recipient
            values["chat" + suffix] = {"native_id": "staff-sim:" + recipient}
        for i, ref in enumerate(self.source_refs(rule)):
            values[f"workspace{i}"] = {"native_id": ref.resource_id}
            values[f"artifact{i}"] = ref.artifact_id
            values[f"revision{i}"] = ref.logical_revision
        return values

    def propose(self, request):
        from fyralis.providers.workflow_authoring import WorkflowAuthoringProposal
        from tests.support.workflow_teaching_scenarios import _source_identity

        def tool(name):
            return {"tool_id": name, "version": 1}

        def slot(key):
            return {"kind": "slot", "slot": key}

        def literal(value):
            return {"kind": "literal", "value": value}

        steps, arguments, handoffs = [], [], []
        tools = {}

        def step(key, tool_name, action, *, depends_on=()):
            steps.append(
                {
                    "key": key,
                    "tools": [tool(tool_name)],
                    "action": action,
                    "depends_on": depends_on,
                }
            )
            tools[key] = tool(tool_name)

        def argument(step_key, pointer, source):
            arguments.append(
                {
                    "target_step": step_key,
                    "target_tool": tools[step_key],
                    "argument_pointer": pointer,
                    "source": source,
                }
            )

        def handoff(origin, result_pointer, destination, arg_pointer):
            handoffs.append(
                {
                    "source_step": origin,
                    "source_tool": tools[origin],
                    "output_pointer": result_pointer,
                    "target_step": destination,
                    "target_tool": tools[destination],
                    "argument_pointer": arg_pointer,
                }
            )

        vals = self.values(self.rule, self.case_id)
        slots = [
            {"key": "case", "type": "string"},
            {"key": "work_id", "type": "string"},
            {"key": "reports", "type": "reference", "reference_kind": "workspace"},
        ]
        resources = [{"slot": "reports", "role": "destination"}]
        originals = {ref: i for i, ref in enumerate(self.source_refs(self.rule))}
        for ref, i in originals.items():
            key = f"original{i}"
            step(key, "artifact.head", "Read the approved original " + ref.artifact_id)
            slots.append(
                {"key": f"workspace{i}", "type": "reference", "reference_kind": "workspace"}
            )
            resources.append({"slot": f"workspace{i}", "role": "input"})
            slots.extend(
                [
                    {"key": f"artifact{i}", "type": "string"},
                    {"key": f"revision{i}", "type": "integer"},
                ]
            )
            argument(
                key, "/resource_id", {"kind": "slot", "slot": f"workspace{i}", "field": "native_id"}
            )
            argument(key, "/artifact_id", slot(f"artifact{i}"))
            argument(key, "/revision", slot(f"revision{i}"))

        original_steps = tuple(f"original{i}" for i in originals.values())
        reply_steps = []
        for i, recipient in enumerate(self.staff_questions):
            suffix = str(i) if i else ""
            send, reply, chat = ("send" + suffix, "reply" + suffix, "chat" + suffix)
            recipient_slot, question_slot = "recipient" + suffix, "question" + suffix
            slots.extend(
                [
                    {"key": recipient_slot, "type": "string"},
                    {"key": question_slot, "type": "string"},
                    {"key": chat, "type": "reference", "reference_kind": "staff_channel"},
                ]
            )
            resources.append({"slot": chat, "role": "target"})
            step(
                send,
                "staff.question.send",
                f"Ask {recipient} for the information they own and retain the signed question.",
                depends_on=(reply_steps[-1],) if reply_steps else original_steps,
            )
            argument(send, "/case_id", slot("case"))
            argument(send, "/recipient", slot(recipient_slot))
            argument(send, "/question", slot(question_slot))
            step(
                reply,
                "staff.question.read",
                f"Wait for {recipient}, then read their quoted reply and corrections.",
                depends_on=(send,),
            )
            argument(reply, "/recipient", slot(recipient_slot))
            handoff(send, "/native_id", reply, "/question_id")
            reply_steps.append(reply)

        def bind_check(step_key, prefix, check):
            fields = check.model_dump(mode="json", exclude_defaults=True, exclude={"sources"})
            for field, value in fields.items():
                argument(step_key, f"{prefix}/{field}", literal(value))
            for i, operand in enumerate(check.sources):
                path = f"{prefix}/sources/{i}"
                origin = f"original{originals[operand.source]}"
                handoff(origin, "/artifacts/0", step_key, path + "/source")
                config = operand.model_dump(mode="json", exclude_defaults=True, exclude={"source"})
                for field, value in config.items():
                    argument(step_key, f"{path}/{field}", literal(value))

        if self.measures:
            step(
                "measure",
                "records.measure",
                "Calculate additional measures from the approved original records.",
                depends_on=original_steps,
            )
            for i, check in enumerate(self.measures):
                bind_check("measure", f"/checks/{i}", check)
        step(
            "report",
            "records.report",
            "Compare the original records and save the result for this case.",
            depends_on=(*reply_steps, *(["measure"] if self.measures else [])),
        )
        argument("report", "/output_id", slot("work_id"))
        step(
            "verify",
            "records.verify",
            "Independently compare the saved result with the same original records.",
            depends_on=("report",),
        )
        handoff("report", "/artifacts/0", "verify", "/report")
        for key in ("report", "verify"):
            bind_check(key, "/request", self.rule)
        scope = "Reviewed internal source files and simulated employee messages."
        draft = {
            "name": self.name,
            "outcome": {
                "description": request.instruction,
                "outputs": ["Verified internal case report."],
            },
            "context": {"applicability": [scope], "sources": []},
            "method": {
                "steps": steps,
                "rules": [
                    {
                        "key": "compare",
                        "description": "Use original records for verification.",
                        "enforcement": "check",
                        "target": "verified",
                        "explanation": "Compare the report's contents and original sources.",
                    }
                ],
            },
            "checks": {
                "coverage": [
                    {"rule_key": "compare", "check_key": "verified", "profile_id": "record-report"}
                ]
            },
            "limits": {
                "scope": scope,
                "effects": ["read", "write"],
                "stop_conditions": ["Wait for the authorized employee."],
            },
            "preparation": {
                "slots": slots,
                "resources": resources,
                "checks": [
                    {
                        "key": "verified",
                        "description": "Check saved report against its source originals.",
                        "tool": tools["verify"],
                        "pointer": "/valid",
                        "expected": literal(True),
                        "resources": [{"slot": "reports"}],
                        "dependencies": [
                            {"slot": f"workspace{originals[ref]}"}
                            for ref in dict.fromkeys(
                                operand.source for operand in self.rule.sources
                            )
                        ],
                    }
                ],
                "slot_arguments": arguments,
                "handoffs": handoffs,
            },
        }
        return WorkflowAuthoringProposal(
            kind="draft",
            draft=_source_identity(draft, request),
            values=vals,
            explanation="Review the staff question, original records and report check.",
        )


def qualification_artifact(frame, command_id, csv_text):
    import json

    from fyralis.app.workflow_authoring_store import intent_digest

    work_id = "workflow:" + intent_digest([frame["authoring_id"], command_id])[:32] + ":trial:1"
    return {
        "resource_id": "workflow-reports",
        "artifact_id": work_id,
        "format": "csv",
        "expected_json": json.dumps(csv_text),
    }


class ReplyThenReadModel:
    """Mechanical Work model. Only the addressed human's native event can resume a wait."""

    def __init__(self):
        from types import SimpleNamespace

        from tests.support.workflow_teaching_scenarios import GenericWorkModel

        self.base = GenericWorkModel(SimpleNamespace(procedures={}), parallel_reads=True)

    def next(self, context):
        import json

        from fyralis.execution import WorkDecision, WorkWait

        frame = context.frame
        decision = self.base.next(context)
        if (
            decision.kind != "invoke"
            or decision.invocation is None
            or decision.invocation.tool.tool_id != "staff.question.read"
        ):
            return decision
        dependencies = {
            ref.source_command_id
            for ref in decision.input_references
            if ref.target_pointer == "/question_id" and ref.output_pointer == "/native_id"
        }
        sends = [
            result
            for result in frame.results
            if result.command_id in dependencies
            and result.command_id not in frame.invalidated_commands
            and result.tool.tool_id == "staff.question.send"
            and result.status == "completed"
        ]
        if len(sends) != 1:
            raise ValueError("Staff reply read requires one confirmed originating send")
        sent = sends[0]
        question_id = json.loads(sent.data_json)["native_id"]
        if any(
            item.key.startswith("staff-reply:")
            and json.loads(item.content_json).get("question_id") == question_id
            for item in frame.inputs
        ):
            return decision
        return WorkDecision(
            kind="wait",
            step_key=decision.step_key,
            wait=WorkWait(
                key="staff-response-" + question_id,
                reason="external_event",
                originating_action_id=sent.command_id,
                question="Wait for the addressed employee's reply.",
                expires_at=frame.request.deadline,
            ),
        )
