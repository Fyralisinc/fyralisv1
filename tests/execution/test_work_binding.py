"""Selected-contract binding: semantic proposals remain subject to native admission."""

import json

import pytest

from fyralis.app.workflow_authoring import WorkflowCommand
from fyralis.execution.preparation_contracts import PreparationCommand
from tests.support.slack_jira_app import AskControl, installed, values
from tests.support.slack_jira_app import SelectionControl as WithoutBinding
from tests.support.slack_jira_simulator import company
from tests.support.slack_jira_unseen import MESSAGES, Control, SelectionControl


def test_shared_binding_preserves_origin_and_typed_unknown_names():
    from fyralis.execution.preparation_contracts import (
        BindingProposal,
        PreparationInputs,
        PreparationSlot,
        bind_values,
    )

    for origin in [
        {"kind": "ask", "question_run_id": "origin"},
        {
            "kind": "goal_next",
            "goal_id": "goal",
            "goal_version": "v1",
            "next_run_id": "next",
            "proposal_digest": "digest",
        },
        {"kind": "request_fulfillment", "request_id": "request", "expected_version": 1},
        {"kind": "request_gap", "request_id": "request", "expected_version": 1},
    ]:
        command = PreparationCommand(
            command_id="origin",
            instruction="Use the explicit case terms",
            outcome="Inspect case",
            context=origin,
            values={"unbound_label": ["destination"]},
        )
        inputs = PreparationInputs(
            slots=(
                PreparationSlot(
                    key="delivery_locations", type="reference", reference_kind="resource", many=True
                ),
                PreparationSlot(key="sample_limit", type="integer", minimum="1", maximum="5"),
                PreparationSlot(key="include_closed", type="boolean"),
            ),
            values=command.values,
            unknown_keys=("unbound_label",),
            locked_values={"sample_limit": 3},
        )
        proposal = BindingProposal(
            status="ready",
            values={
                "delivery_locations": ["destination"],
                "sample_limit": 3,
                "include_closed": False,
            },
            replaced_keys=("unbound_label",),
            explanation="Map the original label; retain exact origin terms.",
        )
        bound = bind_values(command, inputs, proposal)
        assert bound.context == command.context and bound.instruction == command.instruction
        with pytest.raises(ValueError, match="Account explicitly"):
            bind_values(command, inputs, proposal.model_copy(update={"replaced_keys": ()}))
        with pytest.raises(ValueError, match="native origin"):
            bind_values(
                command,
                inputs,
                proposal.model_copy(update={"values": {**proposal.values, "sample_limit": 4}}),
            )
        with pytest.raises(ValueError, match="boolean"):
            bind_values(
                command,
                inputs,
                proposal.model_copy(update={"values": {**proposal.values, "include_closed": "no"}}),
            )


@pytest.mark.parametrize("unknown", [False, True])
def test_binding_contact_checkpoint_and_unknown_usage_do_not_retry(tenant, instant, unknown):
    from types import SimpleNamespace

    from fyralis.app.workflow_authoring import AuthoringConflict, WorkflowAuthoringService
    from fyralis.app.workflow_authoring_store import AuthoringFrame
    from fyralis.execution.preparation_contracts import (
        BindingProposal,
        CapabilityBindingRef,
        PreparationFeedback,
        PreparationInputs,
        PreparationSlot,
    )
    from tests.retrieval.conftest import principal

    p = principal(tenant)
    frame = AuthoringFrame(
        authoring_id="binding-checkpoint",
        revision=1,
        phase="drafting",
        command=PreparationCommand(
            command_id="binding-checkpoint",
            instruction="Research the named scope",
            outcome="A current ticket",
            context={"kind": "ask", "question_run_id": "binding-checkpoint"},
        ),
        policy_digest="policy",
        actor_object_id="actor",
        provider_object_id="provider",
        instruction_evidence_id="instruction",
        updated_at=instant,
        method=CapabilityBindingRef(
            capability_id="chosen", capability_version=1, binding_version=1
        ),
        applicability_checked=True,
        calls_reserved=1,
    )
    head = {"frame": frame}
    current = {"allowed": True}
    contacts = []

    def save(principal, old, command_id, digest, **updates):
        head["frame"] = old.model_copy(update={**updates, "revision": old.revision + 1})
        return head["frame"]

    def authorize(*args, **kwargs):
        if not current["allowed"]:
            raise PermissionError("Authority changed during binding")

    def bind(request):
        contacts.append(request)
        if unknown:
            raise RuntimeError("Controlled lost binding response")
        current["allowed"] = False
        return BindingProposal(
            status="ready", values={"scope": "named"}, explanation="Retain the explicit scope"
        )

    def prepare(principal, command):
        if command.values:
            return SimpleNamespace(request=SimpleNamespace(command_id=command.command_id))
        return PreparationFeedback(
            status="needs_clarification",
            message="Provide scope",
            inputs=PreparationInputs(slots=(PreparationSlot(key="scope", type="string"),)),
        )

    service = WorkflowAuthoringService.__new__(WorkflowAuthoringService)
    service.policy = SimpleNamespace(max_model_calls=2)
    service.model = SimpleNamespace(bind=bind)
    service.host = SimpleNamespace(work=SimpleNamespace(prepare_command=prepare))
    service._save, service._authorize = save, authorize
    service.store = SimpleNamespace(command=lambda *args: {}, read=lambda *args: head["frame"])
    if unknown:
        with pytest.raises(RuntimeError, match="lost binding response"):
            service._prepare_selected(p, frame, "advance", "intent")
        checkpoint = head["frame"]
        assert checkpoint.binding_pending and checkpoint.calls_reserved == 2
        with pytest.raises(AuthoringConflict, match="unsettled"):
            service.command(
                p,
                frame.authoring_id,
                WorkflowCommand(command_id="advance", expected_revision=1, operation="advance"),
            )
        assert len(contacts) == 1 and head["frame"] == checkpoint
    else:
        with pytest.raises(PermissionError, match="Authority changed"):
            service._prepare_selected(p, frame, "advance", "intent")
        checkpoint = head["frame"]
        assert not checkpoint.binding_pending and checkpoint.stage_result_json
        assert checkpoint.command.values == {"scope": "named"}
        current["allowed"] = True
        restored = service._prepare_selected(p, checkpoint, "advance", "intent")
        assert restored.phase == "trial" and restored.calls_reserved == 2
        assert len(contacts) == 1 and restored.method == frame.method


def test_native_case_correction_no_method_authority_or_rejected_evidence(
    connection_factory, tmp_path
):
    with company(tmp_path) as (_, url):
        s = installed(
            connection_factory, tmp_path / "files", url, Control(), AskControl(), WithoutBinding()
        )
        first = s.service.begin(
            s.principal,
            PreparationCommand(
                command_id="correct-case",
                instruction=MESSAGES["B"],
                outcome="Research the issue",
                context={"kind": "ask", "question_run_id": "correct-case"},
                values={"permitted_resources": values("B")["resources"]},
            ),
        )

        def act(frame, identity, operation, **payload):
            return s.service.command(
                s.principal,
                first["authoring_id"],
                WorkflowCommand(
                    command_id=identity,
                    expected_revision=frame["revision"],
                    operation=operation,
                    target_digest=frame["review_digest"],
                    payload=payload,
                ),
            )

        pending = act(first, "select", "advance")
        assert pending["phase"] == "needs_input" and pending["preparation_feedback"]["inputs"]

        def evidence_count():
            with connection_factory() as c:
                return c.execute("SELECT count(*) FROM evidence.items").fetchone()[0]

        before = evidence_count()
        with pytest.raises(ValueError):
            act(pending, "bad-format", "answer", message="Use my original resource list")
        assert evidence_count() == before
        corrected = act(
            pending,
            "explicit-values",
            "answer",
            message="Use my original resource list",
            values=values("B"),
        )
        current = act(corrected, "continue", "advance")
        assert current["method"] == pending["method"] and current["trial_work_id"]
        assert current["calls_reserved"] == 1 and not current["can_author"]
        assert act(corrected, "continue", "advance")["trial_work_id"] == current["trial_work_id"]


def test_native_invalid_selection_is_settled_and_explicitly_recoverable(
    connection_factory, tmp_path
):
    from fyralis.execution.preparation_contracts import CapabilityBindingRef
    from fyralis.execution.workflow_authoring import WorkflowApplicabilityReason, WorkflowSelection

    class WrongThenGood(SelectionControl):
        calls = 0

        def select(self, request):
            self.calls += 1
            if self.calls == 1:
                ref = CapabilityBindingRef(
                    capability_id="unissued", capability_version=1, binding_version=1
                )
                return WorkflowSelection(
                    status="applicable",
                    selection=ref,
                    reasons=(
                        WorkflowApplicabilityReason(
                            method=ref, reason="Unissued", source_refs=("foreign",)
                        ),
                    ),
                )
            return super().select(request)

    model = WrongThenGood()
    with company(tmp_path) as (_, url):
        s = installed(connection_factory, tmp_path / "files", url, Control(), AskControl(), model)
        first = s.service.begin(
            s.principal,
            PreparationCommand(
                command_id="bad-selection",
                instruction=MESSAGES["B"],
                outcome="Research",
                context={"kind": "ask", "question_run_id": "bad-selection"},
                values=values("B"),
            ),
        )

        def advance(frame, identity):
            return s.service.command(
                s.principal,
                first["authoring_id"],
                WorkflowCommand(
                    command_id=identity, expected_revision=frame["revision"], operation="advance"
                ),
            )

        failed = advance(first, "select-wrong")
        assert failed["phase"] == "blocked" and failed["feedback"]
        assert s.service.store.read(s.principal, first["authoring_id"]).stage_command_id is None
        current = advance(failed, "explicit-retry")
        assert current["trial_work_id"] and current["calls_reserved"] == 2 and model.calls == 2


def test_no_method_is_unavailable_then_explicitly_reconsidered(connection_factory, tmp_path):
    from fyralis.execution.workflow_authoring import WorkflowSelection

    class Model(SelectionControl):
        absent = True

        def select(self, request):
            return (
                WorkflowSelection(status="no_applicable_method")
                if self.absent
                else super().select(request)
            )

    model = Model()
    with company(tmp_path) as (_, url):
        s = installed(connection_factory, tmp_path / "files", url, Control(), AskControl(), model)
        first = s.service.begin(
            s.principal,
            PreparationCommand(
                command_id="absent",
                instruction=MESSAGES["B"],
                outcome="Research",
                context={"kind": "ask", "question_run_id": "absent"},
                values=values("B"),
            ),
        )

        def advance(frame, key):
            return s.service.command(
                s.principal,
                first["authoring_id"],
                WorkflowCommand(
                    command_id=key, expected_revision=frame["revision"], operation="advance"
                ),
            )

        absent = advance(first, "look-first")
        assert absent["phase"] == "blocked" and "No applicable" in absent["message"]
        model.absent = False
        ready = advance(absent, "explicit-look-again")
        assert ready["trial_work_id"] and ready["calls_reserved"] == 2


def test_search_only_cannot_complete_write_then_actual_effect_completes(
    connection_factory, tmp_path
):
    from fyralis.execution import WorkDecision
    from fyralis.execution.contracts import WorkPlan, WorkPlanStep
    from fyralis.tools import ToolInvocation, ToolRef

    class ReadOnly:
        def next(self, context):
            f = context.frame
            step = f.request.step_bindings[0].key
            if not f.plan_history:
                return WorkDecision(
                    kind="plan",
                    plan=WorkPlan(
                        version=1,
                        reason="Audit predicate",
                        steps=(WorkPlanStep(key=step, action="Create the requested ticket"),),
                        completion_keys=tuple(c.key for c in f.request.checks),
                    ),
                )
            if not f.results:
                return WorkDecision(
                    kind="invoke",
                    step_key=step,
                    invocation=ToolInvocation(
                        command_id="read-only",
                        tool=ToolRef(tool_id="jira.issues.search", version=1),
                        arguments_json=json.dumps(
                            {"resource_id": "project:55", "text": "inventory"}
                        ),
                    ),
                )
            return WorkDecision(kind="complete", evidence_commands=(f.results[0].command_id,))

    with company(tmp_path) as (state, url):
        s = installed(
            connection_factory,
            tmp_path / "files",
            url,
            ReadOnly(),
            AskControl(),
            SelectionControl(),
        )
        first = s.service.begin(
            s.principal,
            PreparationCommand(
                command_id="predicate",
                instruction=MESSAGES["B"],
                outcome="Create a sourced ticket",
                context={"kind": "ask", "question_run_id": "predicate"},
                values=values("B"),
            ),
        )
        ready = s.service.command(
            s.principal,
            first["authoring_id"],
            WorkflowCommand(command_id="select", expected_revision=1, operation="advance"),
        )
        for _ in range(4):
            frame = s.host.work.tick(s.principal, ready["trial_work_id"])
        assert frame.status != "completed" and not state["writes"]
        s.host.work.runner.model = Control()
        for _ in range(20):
            frame = s.host.work.tick(s.principal, ready["trial_work_id"])
            if frame.status in {"completed", "needs_attention", "failed", "waiting"}:
                break
        assert frame.status == "completed", frame.model_dump_json()
        assert len([v for v in state["writes"] if v[0] == "/rest/api/3/issue"]) == 1


@pytest.mark.parametrize("proposed", [{}, {"permitted_resources": values("B")["resources"]}])
def test_selected_schema_binding_precedes_native_work(connection_factory, tmp_path, proposed):
    class Model(SelectionControl):
        def __init__(self):
            self.bindings = []

        def bind(self, request):
            from fyralis.execution.preparation_contracts import BindingProposal

            self.bindings.append(request)
            assert request.command.instruction == MESSAGES["B"]
            assert request.command.values == proposed
            assert request.inputs.slots[0].key == "resources"
            assert request.inputs.slots[0].many
            return BindingProposal(
                status="ready",
                values=values("B"),
                replaced_keys=tuple(proposed),
                explanation="Map the explicit original scope.",
            )

    model = Model()
    with company(tmp_path) as (_, url):
        s = installed(connection_factory, tmp_path / "files", url, Control(), AskControl(), model)
        first = s.service.begin(
            s.principal,
            PreparationCommand(
                command_id="bind-case",
                instruction=MESSAGES["B"],
                outcome="Research the supplied issue",
                context={"kind": "ask", "question_run_id": "bind-case"},
                values=proposed,
            ),
        )
        current = s.service.command(
            s.principal,
            first["authoring_id"],
            WorkflowCommand(
                command_id="select-bind",
                expected_revision=first["revision"],
                operation="advance",
            ),
        )
        assert current["trial_work_id"], current
        assert len(model.bindings) == 1
        assert current["calls_reserved"] == 2
        frame = s.host.work.read_saved(s.principal, current["trial_work_id"])
        assert frame.request.resource_ids == frozenset(values("B")["resources"])
        assert current["instruction"] == MESSAGES["B"]
        assert s.service.read(s.principal, first["authoring_id"])["method"] == current["method"]
        # Native simulation includes the acknowledged-create readback fault only when enabled.
        for _ in range(20):
            frame = s.host.work.tick(s.principal, current["trial_work_id"])
            if frame.status in {"completed", "failed", "waiting", "needs_attention"}:
                break
        assert frame.status == "completed", frame
