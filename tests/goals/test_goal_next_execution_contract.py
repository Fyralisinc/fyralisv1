"""The executing Next offer constrains every provider and native admission path."""

import json
import subprocess
from pathlib import Path

import httpx2
import pytest

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.ask_responses import AskResponsesProvider
from fyralis.providers.codex_cli import _parse_transport_response
from fyralis.providers.goal_next_wire import execution_choices, guidance, schema
from fyralis.semantic_loop import (
    CapabilityReference,
    GoalExpectationDraft,
    GoalNextAction,
    GoalNextAnswer,
    GoalNextDecisionAuthority,
    GoalNextGoal,
    SemanticModelProtocolError,
)
from fyralis.semantic_loop.goal_next import GoalNextExecutionRef, GoalNextOperations
from fyralis.semantic_loop.goal_next_admission import (
    GoalNextAdmissionError,
    validate_goal_next,
    validate_goal_next_execution_choice,
)
from tests.goals.test_goal_next_core import next_core as next_core
from tests.goals.test_goal_next_core import resolve_next
from tests.providers.test_goal_next_answer import raw, request

SAVED = GoalNextExecutionRef(
    capability=CapabilityReference(capability_id="saved-read", version=2), binding_version=3
)


def offer(
    *,
    oneoff=True,
    handoffs=("action", "factual", "owner_choice", "managed_goal"),
    managed=("g2",),
    saved=True,
):
    turn = request()
    context = turn.goal_next_context
    return turn.model_copy(
        update={
            "goal_next_context": context.model_copy(
                update={
                    "operations": GoalNextOperations(
                        tools=(),
                        resource_ids=("synthetic",),
                        oneoff_available=oneoff,
                        handoffs=handoffs,
                        managed_goal_ids=managed,
                    ),
                    "execution_bindings": (SAVED,) if saved else (),
                    "decision_authorities": (
                        GoalNextDecisionAuthority(
                            authority_binding_id="owner-1", version=2, required_scope="decision"
                        ),
                    ),
                }
            )
        }
    )


def output(choice, turn=None):
    value = raw(
        "question"
        if choice in {"factual", "owner_choice"}
        else "goal"
        if choice == "managed_goal"
        else "action"
    )
    item = value["calls"][0]["goal_next"]["recommendation"]
    if choice == "saved":
        item.update(
            execution=next(iter(execution_choices(turn or offer()))),
            statement="Establish the current status using the installed read method.",
            intended_effect="Resolve which milestone needs the next intervention.",
            constraints="Read-only status determination through the issued saved method.",
        )
    elif choice == "owner_choice":
        item.update(
            purpose="owner_choice",
            decision_request={
                "authority_binding_id": "owner-1",
                "required_scope": "decision",
                "options": [{"option_id": "wait", "description": "Wait for confirmation."}],
                "constraints": [],
            },
        )
    return value


def parsed(turn, value):
    return _parse_transport_response(turn, json.dumps(value).encode()).calls[0].goal_next


@pytest.mark.parametrize("choice", ["saved", "action", "factual", "owner_choice", "managed_goal"])
def test_each_offered_choice_crosses_wire_and_native_admission(choice):
    turn = offer()
    answer = parsed(turn, output(choice))
    validate_goal_next(answer, turn)  # Same check applies to native/scripted typed outputs.
    validate_goal_next_execution_choice(answer.recommendation, turn.goal_next_context)
    assert answer.status == "ready"


@pytest.mark.parametrize("status", ["no_next", "insufficient_context"])
def test_no_supported_next_remains_an_explicit_non_execution_result(status):
    turn = offer(oneoff=False, handoffs=(), managed=(), saved=False)
    value = raw()
    value["calls"][0]["goal_next"] = {"status": status, "recommendation": None}
    assert parsed(turn, value).status == status
    assert schema(turn, ["e1"], ["object-1"])["properties"]["recommendation"] == {
        "anyOf": [{"type": "null"}]
    }


@pytest.mark.parametrize(
    "case,code",
    [
        ("action_handoff", "goal_next_handoff_unavailable"),
        ("action_no_oneoff", "goal_next_oneoff_unavailable"),
        ("forged_saved", "goal_next_execution_not_issued"),
        ("existing_work", "goal_next_existing_work_not_resumable"),
        ("factual_handoff", "goal_next_handoff_unavailable"),
        ("factual_no_oneoff", "goal_next_oneoff_unavailable"),
        ("owner_handoff", "goal_next_handoff_unavailable"),
        ("owner_missing_request", "goal_next_owner_choice_request_required"),
        ("owner_wrong_scope", "goal_next_decision_authority_not_issued"),
        ("owner_wrong_authority", "goal_next_decision_authority_not_issued"),
        ("new_goal", "goal_next_managed_goal_required"),
        ("unmanaged_goal", "goal_next_managed_goal_not_eligible"),
        ("closed_goal", "goal_next_managed_goal_not_eligible"),
        ("legacy_unspecified_goal", "goal_next_managed_goal_not_eligible"),
        ("goal_handoff", "goal_next_managed_goal_not_eligible"),
    ],
)
def test_unavailable_choice_gets_actionable_native_feedback(case, code):
    kind = (
        "managed_goal"
        if "goal" in case
        else "owner_choice"
        if case.startswith("owner")
        else "factual"
        if case.startswith("factual")
        else "saved"
        if case == "forged_saved"
        else "action"
    )
    turn, value = offer(), output(kind)
    context = turn.goal_next_context
    operations = context.operations
    item = value["calls"][0]["goal_next"]["recommendation"]
    if case.endswith("handoff"):
        operations = operations.model_copy(update={"handoffs": ()})
    elif case.endswith("no_oneoff"):
        operations = operations.model_copy(update={"oneoff_available": False})
    elif case == "forged_saved":
        selection = item["execution"]
        item["execution"] = "execution:foreign"
        with pytest.raises(ValueError, match="issued execution choice") as rejected:
            parsed(turn, value)
        assert selection in str(rejected.value)
        item["execution"] = selection
        canonical = parsed(turn, value).recommendation
        forged = canonical.model_copy(
            update={
                "execution": SAVED.model_copy(update={"binding_version": SAVED.binding_version + 1})
            }
        )
        with pytest.raises(GoalNextAdmissionError, match=code) as rejected:
            validate_goal_next_execution_choice(forged, context)
        assert len(rejected.value.correction) > 40
        return
    elif case == "existing_work":
        item.update(
            existing_work_state_version_id="observed-work-state", existing_work_status="moving"
        )
    elif case == "owner_missing_request":
        item["decision_request"] = None
    elif case == "owner_wrong_scope":
        item["decision_request"]["required_scope"] = "approval"
    elif case == "owner_wrong_authority":
        item["decision_request"]["authority_binding_id"] = "foreign-authority"
    elif case == "new_goal":
        item["existing_goal_id"] = None
    elif case in {"unmanaged_goal", "legacy_unspecified_goal"}:
        operations = operations.model_copy(
            update={"managed_goal_ids": () if case == "unmanaged_goal" else None}
        )
    elif case == "closed_goal":
        context = context.model_copy(
            update={
                "related_goals": (context.related_goals[0].model_copy(update={"status": "closed"}),)
            }
        )
    turn = turn.model_copy(
        update={"goal_next_context": context.model_copy(update={"operations": operations})}
    )
    with pytest.raises(GoalNextAdmissionError, match=code) as rejected:
        parsed(turn, value)
    assert rejected.value.correction != code and len(rejected.value.correction) > 40


def test_advisory_choices_and_legacy_serialization_remain_compatible():
    advisory = request()
    for kind in ("action", "goal", "question"):
        value = raw(kind)
        if kind == "goal":
            value["calls"][0]["goal_next"]["recommendation"]["existing_goal_id"] = None
        assert parsed(advisory, value).status == "ready"
    legacy = GoalNextOperations(
        tools=(), resource_ids=("synthetic",), oneoff_available=True, handoffs=("action",)
    )
    encoded = legacy.model_dump_json()
    assert "managed_goal_ids" not in encoded
    assert GoalNextOperations.model_validate_json(encoded).managed_goal_ids is None
    assert GoalNextOperations.model_validate_json(encoded).model_dump_json() == encoded


def test_schema_only_offers_executable_choices_and_exact_owner_scope():
    turn = offer(oneoff=False, handoffs=("action", "owner_choice", "managed_goal"))
    branches = schema(turn, ["e1"], ["object-1"])["properties"]["recommendation"]["anyOf"]
    action = next(
        b for b in branches if b.get("properties", {}).get("type", {}).get("const") == "action"
    )
    assert action["properties"]["execution"] == {
        "type": "string",
        "enum": list(execution_choices(turn)),
    }
    assert action["properties"]["existing_work_state_version_id"] == {"type": "null"}
    assert action["properties"]["existing_work_status"] == {"type": "null"}
    question = next(
        b for b in branches if b.get("properties", {}).get("type", {}).get("const") == "question"
    )
    assert question["properties"]["purpose"]["const"] == "owner_choice"
    decision = question["properties"]["decision_request"]["anyOf"]
    assert len(decision) == 1
    assert decision[0]["properties"]["authority_binding_id"]["const"] == "owner-1"
    assert "required_scope" not in decision[0]["properties"]
    value = output("owner_choice")
    del value["calls"][0]["goal_next"]["recommendation"]["decision_request"]["required_scope"]
    assert parsed(turn, value).recommendation.decision_request.required_scope == "decision"
    goal = next(
        b for b in branches if b.get("properties", {}).get("type", {}).get("const") == "goal"
    )
    assert goal["properties"]["existing_goal_id"] == {"type": "string", "enum": ["g2"]}


@pytest.mark.parametrize(
    "handoffs,oneoff,saved,managed,expected",
    [
        ((), False, False, (), set()),
        (("action",), False, True, (), {"action"}),
        (("action",), True, False, (), {"action"}),
        (("factual",), True, False, (), {"question:factual"}),
        (("factual",), False, True, (), set()),
        (("owner_choice",), False, False, (), {"question:owner_choice"}),
        (("managed_goal",), False, False, ("g2",), {"goal"}),
        (("managed_goal",), False, False, (), set()),
    ],
)
def test_schema_choice_matrix_follows_the_host_offer(handoffs, oneoff, saved, managed, expected):
    turn = offer(handoffs=handoffs, oneoff=oneoff, saved=saved, managed=managed)
    branches = schema(turn, ["e1"], ["object-1"])["properties"]["recommendation"]["anyOf"]
    actual = set()
    for branch in branches:
        properties = branch.get("properties", {})
        kind = properties.get("type", {}).get("const")
        if kind == "question":
            kind += ":" + properties["purpose"]["const"]
        if kind is not None:
            actual.add(kind)
    assert actual == expected


def test_managed_offer_does_not_hide_other_related_goal_context_or_authorize_it():
    turn = offer()
    related = turn.goal_next_context.related_goals
    context = turn.goal_next_context.model_copy(
        update={"related_goals": (*related, related[0].model_copy(update={"goal_id": "unmanaged"}))}
    )
    turn = turn.model_copy(update={"goal_next_context": context})
    assert len(context.related_goals) == 2
    branches = schema(turn, ["e1"], ["object-1"])["properties"]["recommendation"]["anyOf"]
    goal = next(
        b for b in branches if b.get("properties", {}).get("type", {}).get("const") == "goal"
    )
    assert goal["properties"]["existing_goal_id"]["enum"] == ["g2"]
    value = raw("goal")
    value["calls"][0]["goal_next"]["recommendation"]["existing_goal_id"] = "unmanaged"
    with pytest.raises(GoalNextAdmissionError, match="goal_next_managed_goal_not_eligible"):
        parsed(turn, value)


@pytest.mark.parametrize("adapter", ["cli", "api"])
def test_each_provider_rejects_then_accepts_the_corrected_offer(tmp_path, adapter):
    turn = offer(oneoff=False, handoffs=("action",), managed=())
    invalid, valid = raw("goal"), output("saved", turn)
    if adapter == "api":
        for response in (invalid, valid):
            for segment in response["calls"][0]["segments"]:
                segment["basis"] = segment.pop("citation_handles")
        action = valid["calls"][0]["goal_next"]["recommendation"]
        action["state_support"] = action.pop("state_entry_version_ids") + action.pop(
            "capability_entry_version_ids"
        )
    values = iter((invalid, valid))
    prompts = []

    def runner(command, prompt, workspace, timeout):
        prompts.append(prompt)
        Path(command[command.index("--output-last-message") + 1]).write_text(
            json.dumps(next(values))
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    def invoke(body, send):
        prompts.append(body["instructions"])
        return {
            "status": "completed",
            "output": [
                {
                    "type": "message",
                    "content": [{"type": "output_text", "text": json.dumps(next(values))}],
                }
            ],
        }

    if adapter == "api":
        turn = turn.model_copy(update={"max_input_characters": 100_000})
        provider = AskResponsesProvider(
            CodexCliConfig(),
            invoke=invoke,
            client=httpx2.Client(
                transport=httpx2.MockTransport(lambda _: pytest.fail("No external contact"))
            ),
        )
    else:
        provider = CodexCliProvider(CodexCliConfig(), runner=runner)
    try:
        with pytest.raises(SemanticModelProtocolError) as rejected:
            provider.deliberate(turn)
        assert rejected.value.issues == ("goal_next_managed_goal_not_eligible",)
        corrected = provider.deliberate(turn)
        assert corrected.calls[0].goal_next.recommendation.execution == SAVED
        assert len(prompts) == 2 and all(guidance(turn) in prompt for prompt in prompts)
    finally:
        if adapter == "api":
            provider.close()


def test_native_next_repairs_unmanaged_goal_before_release_and_replays(next_core):
    _app, model, reader, _goal, _gap, service = next_core
    # The shared evaluation fixture disables repair; allow one controlled native correction.
    service._config = service._config.model_copy(update={"max_semantic_repairs": 1})
    operations = offer().goal_next_context.operations.model_copy(update={"managed_goal_ids": ()})
    service.pursuit_operations = lambda *_: operations
    turns = []

    def recommend(turn, source, proposal):
        turns.append(turn)
        expectation = GoalExpectationDraft(
            parent_effect="Certificate issuance removes the launch barrier.",
            observation_basis="Dated issuer confirmation and current launch readiness.",
        )
        common = dict(
            basis_evidence=(source.handle,),
            expectation=expectation,
            target_condition_ids=tuple(
                c.condition_id for c in turn.goal_next_context.gap_conditions
            ),
        )
        if len(turns) == 1:
            item = GoalNextGoal(
                desired_state="Establish the current certificate status.",
                rationale="Current status determines the next commitment.",
                owner_handle=proposal.recommendation.focus_objects[0],
                **common,
            )
        else:
            assert turn.repair_scope is not None
            assert tuple(issue.code for issue in turn.repair_scope.issues) == (
                "goal_next_managed_goal_required",
            )
            item = GoalNextAction(
                statement="Submit the prepared certificate application.",
                intended_effect="Start the documented issuance process.",
                rationale="A supported concrete route is available.",
                constraints="Preserve exact native approvals.",
                subject_handles=(),
                state_entry_version_ids=(),
                capability_entry_version_ids=(),
                **common,
            )
        return GoalNextAnswer(status="ready", recommendation=item)

    model.recommendation = recommend
    released, command = resolve_next(next_core, "execution-contract-correction")
    assert released.status == "completed", (
        released.failure_code,
        [tuple(i.code for i in turn.protocol_issues) for turn in turns],
    )
    assert released.answer.goal_next.recommendation.type == "action"
    assert len(turns) == 2
    replay = service.resolve(reader, released.goal_id, command)
    assert (
        replay.replayed and replay.proposal_digest == released.proposal_digest and len(turns) == 2
    )


def test_action_without_saved_method_requires_the_offered_oneoff_route():
    turn = request()
    turn = turn.model_copy(
        update={
            "goal_next_context": turn.goal_next_context.model_copy(
                update={
                    "operations": GoalNextOperations(
                        tools=(),
                        resource_ids=("synthetic",),
                        oneoff_available=False,
                        handoffs=("action",),
                    )
                }
            )
        }
    )
    with pytest.raises(ValueError, match="goal_next_oneoff_unavailable"):
        _parse_transport_response(turn, json.dumps(raw()).encode())


@pytest.mark.parametrize(
    "choice,destination,accepts",
    [
        ("action", "/confirmed_hours", True),
        ("action", "/staffing_by_window", False),
        ("action", "/rows/0/revision", True),
        ("action", "/rows/0/staffing", False),
        ("factual", "/confirmed_hours", True),
        ("factual", "/staffing_by_window", False),
    ],
)
def test_model_wire_checks_the_exact_offered_result_field(choice, destination, accepts):
    from fyralis.semantic_loop.goal_next import GoalNextTool

    turn = offer()
    tool = GoalNextTool(
        tool_id="simulated.capacity",
        version=2,
        description="Read the staffing report.",
        effect="read",
        output_schema={
            "type": "object",
            "properties": {
                "confirmed_hours": {"type": "integer"},
                "rows": {"type": "array", "items": {"$ref": "#/$defs/CapacityRevision"}},
            },
            "$defs": {
                "CapacityRevision": {
                    "type": "object",
                    "properties": {"revision": {"type": "string"}},
                }
            },
        },
    )
    context = turn.goal_next_context
    turn = turn.model_copy(
        update={
            "goal_next_context": context.model_copy(
                update={
                    "operations": context.operations.model_copy(update={"tools": (tool,)}),
                }
            )
        }
    )
    value = output(choice)
    recommendation = value["calls"][0]["goal_next"]["recommendation"]
    with pytest.raises(GoalNextAdmissionError, match="goal_next_tool_outputs_required"):
        parsed(turn, value)
    recommendation["required_tool_outputs"] = [
        {"tool_id": tool.tool_id, "version": tool.version, "pointer": destination},
    ]
    if accepts:
        assert parsed(turn, value).recommendation.required_tool_outputs[0].pointer == destination
    else:
        with pytest.raises(GoalNextAdmissionError, match="goal_next_tool_output_not_offered"):
            parsed(turn, value)
