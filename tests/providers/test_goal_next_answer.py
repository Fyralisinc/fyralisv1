"""Next is a typed proposal on a read-only answer, never a write tool."""

import json

import pytest
from pydantic import ValidationError

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_cli import _call_schema, _parse_transport_response
from fyralis.providers.wire_references import IssuedReferenceError
from fyralis.semantic_loop import (
    GoalNextConditionCandidate,
    GoalNextContext,
    GoalNextGoalCandidate,
    SemanticToolName,
)
from tests.providers.test_goal_gap_answer import request as gap_request


def request():
    return gap_request(enabled=False).model_copy(
        update={
            "goal_next_context": GoalNextContext(
                goal_version_id="gv1",
                gap_assessment_id="ga1",
                gap_text="Certificate unissued.",
                gap_conditions=(
                    GoalNextConditionCandidate(
                        condition_id="ga1:condition:1",
                        label="Certificate issued",
                        status="unsatisfied",
                    ),
                ),
                related_goals=(
                    GoalNextGoalCandidate(
                        goal_id="g2",
                        version_id="gv2",
                        desired_state="Obtain certificate",
                        status="active",
                    ),
                ),
            )
        }
    )


def raw(kind="action"):
    item = {
        "type": "action",
        "statement": "Request certificate issuance.",
        "intended_effect": "Remove the documented launch barrier.",
        "rationale": "The owner can submit the already prepared application.",
        "constraints": "Recommendation only; submission remains authorized separately.",
        "subject_handles": ["object-1"],
        "state_entry_version_ids": [],
        "capability_entry_version_ids": [],
        "existing_work_state_version_id": None,
        "existing_work_status": None,
        "basis_evidence": ["e1"],
        "target_condition_ids": ["ga1:condition:1"],
    }
    if kind == "goal":
        item = {
            "type": "goal",
            "desired_state": "Obtain certificate",
            "rationale": "This existing pursuit addresses the barrier.",
            "owner_handle": "object-1",
            "existing_goal_id": "g2",
            "basis_evidence": ["e1"],
            "target_condition_ids": ["ga1:condition:1"],
        }
    elif kind == "question":
        item = {
            "type": "question",
            "purpose": "factual",
            "question": "When is issuance possible?",
            "rationale": "Timing determines whether the current launch can proceed.",
            "materiality": "The certificate blocks launch.",
            "resolution_need": "Issuer confirmation",
            "focus_objects": ["object-1"],
            "basis_evidence": ["e1"],
            "reviewed_investigation_ids": [],
            "novelty_reason": "No equivalent inquiry supplied.",
            "reuse_investigation_id": None,
        }
    if kind in {"action", "goal"}:
        item.update(
            expectation={
                "parent_effect": "Remove the launch barrier.",
                "observation_basis": "Issuer confirmation and launch readiness.",
                "evaluation_horizon": None,
            },
            no_expectation_reason=None,
        )
    return {
        "calls": [
            {
                "tool": "answer",
                "segments": [
                    {"text": "Atlas is approved.", "factual": True, "citation_handles": ["e1"]}
                ],
                "coverage_statement": "Visible scope.",
                "goal_next": {"status": "ready", "recommendation": item},
            }
        ]
    }


@pytest.mark.parametrize("kind", ["question", "action", "goal"])
def test_typed_next_round_trip_and_context_projection(kind):
    turn = request()
    call = _parse_transport_response(turn, json.dumps(raw(kind)).encode()).calls[0]
    assert call.goal_next.recommendation.type == kind
    assert call.outcome().goal_next == call.goal_next
    assert "goal_next" in _call_schema(turn, SemanticToolName.ANSWER)["required"]
    prompt = CodexCliProvider(CodexCliConfig()).render_prompt(turn)
    assert "goal-next-v19" in prompt and '"gap_assessment_id":"ga1"' in prompt
    assert "Goal wording, State and prior Gap dates may be mistaken" in prompt
    assert "Every recommendation basis_evidence handle must also be a citation_handle" in prompt
    assert "MUST be type question and set that" in prompt
    assert '"goal_id":"g2"' in prompt


@pytest.mark.parametrize(
    "field,value",
    [
        ("subject_handles", ["invented"]),
        ("basis_evidence", ["invented"]),
        ("state_entry_version_ids", ["invented"]),
        ("capability_entry_version_ids", ["invented"]),
        ("existing_work_state_version_id", "invented"),
        ("target_condition_ids", ["invented"]),
    ],
)
def test_reject_unissued_next_references(field, value):
    value_raw = raw()
    value_raw["calls"][0]["goal_next"]["recommendation"][field] = value
    with pytest.raises((ValueError, ValidationError)):
        _parse_transport_response(request(), json.dumps(value_raw).encode())


@pytest.mark.parametrize(
    "kind,field,value",
    [
        ("action", "basis_evidence", ["stale-prior-question"]),
        ("action", "subject_handles", ["stale-prior-question"]),
        ("question", "focus_objects", ["stale-prior-question"]),
        ("goal", "owner_handle", "stale-prior-question"),
    ],
)
def test_stale_nested_next_reference_is_actionable_and_correctable(kind, field, value):
    output = raw(kind)
    output["calls"][0]["goal_next"]["recommendation"][field] = value
    with pytest.raises(IssuedReferenceError, match=field) as failure:
        _parse_transport_response(request(), json.dumps(output).encode())
    issue = failure.value
    assert issue.field == "goal_next.recommendation." + field
    assert issue.kind == ("Evidence" if field == "basis_evidence" else "Object")
    assert issue.eligible == (("e1",) if field == "basis_evidence" else ("object-1",))
    corrected = _parse_transport_response(request(), json.dumps(raw(kind)).encode())
    assert corrected.calls[0].goal_next.recommendation.type == kind


def test_reject_read_only_status_inquiry_labeled_as_action():
    value = raw()
    item = value["calls"][0]["goal_next"]["recommendation"]
    item.update(
        statement="Establish the current status of approval and shipment.",
        intended_effect="Resolve which milestone is actually next and whether approval blocks it.",
        rationale="The visible record does not establish the current completion status.",
        constraints="Treat this as a read-only status determination.",
    )
    with pytest.raises(ValueError, match="goal_next_action_is_read_only_inquiry"):
        _parse_transport_response(request(), json.dumps(value).encode())


def test_approval_evidence_question_cannot_release_as_an_action():
    value = raw()
    value["calls"][0]["goal_next"]["recommendation"].update(
        statement="Has Bob approved the exact write changing the queue from legacy to blue?",
        intended_effect="Establish whether the required exact-write approval exists.",
        rationale="Approval determines whether the configuration route can be used.",
        constraints="Read-only proposal; obtain dated approval evidence before execution.",
        expectation=None,
        no_expectation_reason="This is an approval-evidence question, not prospective work.",
    )
    with pytest.raises(ValueError, match="goal_next_action_is_read_only_inquiry"):
        _parse_transport_response(request(), json.dumps(value).encode())


def test_pursuit_expectation_contract_preserves_advisory_exemption():
    from fyralis.semantic_loop.goal_next import GoalNextOperations

    value = raw()
    value["calls"][0]["goal_next"]["recommendation"].update(
        expectation=None, no_expectation_reason="No material falsifiable parent benefit applies."
    )
    advisory = request()
    assert _parse_transport_response(advisory, json.dumps(value).encode())
    operations = GoalNextOperations(
        tools=(),
        resource_ids=("company-files",),
        oneoff_available=True,
        handoffs=("action", "factual", "owner_choice"),
    )
    pursuit = advisory.model_copy(
        update={
            "goal_next_context": advisory.goal_next_context.model_copy(
                update={"operations": operations}
            )
        }
    )
    with pytest.raises(ValueError, match="goal_next_pursuit_expectation_required"):
        _parse_transport_response(pursuit, json.dumps(value).encode())
    branches = _call_schema(pursuit, SemanticToolName.ANSWER)["properties"]["goal_next"][
        "properties"
    ]["recommendation"]["anyOf"]
    action = next(
        b for b in branches if b.get("properties", {}).get("type", {}).get("const") == "action"
    )
    assert action["properties"]["expectation"]["type"] == "object"
    assert action["properties"]["no_expectation_reason"] == {"type": "null"}


def test_authoring_approval_routes_are_optional_but_cannot_name_undisclosed_tools():
    from fyralis.providers.workflow_authoring import WorkflowAuthoringRequest

    fields = dict(
        draft_id="draft", provider_object_id="fixture", instruction="Do the work", tools=()
    )
    assert "approval_bindings" not in WorkflowAuthoringRequest(**fields).model_dump(mode="json")
    with pytest.raises(ValidationError, match="issued write tools"):
        WorkflowAuthoringRequest(**fields, approval_bindings={"unknown.write": "approval-1"})


def test_current_execution_wire_offers_factual_read_without_a_verifier():
    from fyralis.semantic_loop.goal_next import GoalNextOperations, GoalNextTool

    turn = request()
    operations = GoalNextOperations(
        tools=(
            GoalNextTool(
                tool_id="ticket.read",
                version=1,
                description="Read a stored ticket.",
                effect="read",
                resource_ids=("issue-100",),
                input_schema={"type": "object", "properties": {"issue": {"type": "string"}}},
                output_schema={"type": "object", "properties": {"title": {"type": "string"}}},
            ),
        ),
        resource_ids=("issue-100",),
        oneoff_available=False,
        handoffs=("factual",),
    )
    turn = turn.model_copy(
        update={
            "goal_next_context": turn.goal_next_context.model_copy(
                update={"operations": operations}
            ),
            "prompt_version": "pilot:goal-next-v21",
        }
    )
    schema = _call_schema(turn, SemanticToolName.ANSWER)
    branches = schema["properties"]["goal_next"]["properties"]["recommendation"]["anyOf"]
    (question,) = [branch["properties"] for branch in branches if "properties" in branch]
    assert question["purpose"] == {"type": "string", "const": "factual"}
    assert question["required_tool_outputs"]["minItems"] == 1


@pytest.mark.parametrize("adapter", ["cli", "api"])
def test_next_discloses_oneoff_composition_and_progress_after_reconciliation(adapter):
    import httpx2

    from fyralis.providers.ask_responses import AskResponsesProvider
    from fyralis.semantic_loop.goal_next import (
        GoalNextOperations,
        GoalNextTool,
        GoalNextVerification,
    )

    provider = (
        AskResponsesProvider(
            CodexCliConfig(),
            invoke=lambda *_: pytest.fail("No model contact"),
            client=httpx2.Client(
                transport=httpx2.MockTransport(lambda _: pytest.fail("No external contact"))
            ),
        )
        if adapter == "api"
        else CodexCliProvider(CodexCliConfig())
    )
    try:
        turn = request()
        operations = GoalNextOperations(
            tools=(
                GoalNextTool(
                    tool_id="ticket.read",
                    version=1,
                    description="Read a saved comment.",
                    effect="read",
                    resource_ids=("issue-100",),
                ),
            ),
            resource_ids=("issue-100",),
            oneoff_available=True,
            handoffs=("action",),
            verification_profiles=(
                GoalNextVerification(
                    profile_id="exact-saved-comment",
                    tool_id="ticket.read",
                    version=1,
                    pointer="/verified",
                    expected=True,
                    semantics="Check the exact approved text.",
                    requires_resources=True,
                    required_profiles=(),
                ),
            ),
        )
        context = turn.goal_next_context.model_copy(update={"operations": operations})
        prompt = provider.render_prompt(turn.model_copy(update={"goal_next_context": context}))
        assert "fixed steps and dependencies, not runtime if/else or skip guards" in prompt
        assert "completed read-only reconciliation" in prompt
        assert "do not reintroduce the same unsupported conditional" in prompt
        assert "Do not invent atomicity or skip requirements" in prompt
        assert "explicit requirement cannot be enforced" in prompt
        assert '"profile_id":"exact-saved-comment"' in prompt
        assert '"pointer":"/verified"' in prompt
        assert '"resource_ids":["issue-100"]' in prompt
    finally:
        if adapter == "api":
            provider.close()


@pytest.mark.parametrize("adapter", ["cli", "api"])
def test_native_next_rule_survives_the_provider_correction_boundary(tmp_path, adapter):
    import subprocess
    from pathlib import Path

    from fyralis.semantic_loop import SemanticModelProtocolError

    value = raw()
    value["calls"][0]["goal_next"]["recommendation"].update(
        statement="Reuse the existing inquiry to establish current status.",
        constraints="Read-only inquiry; no configuration writes.",
    )

    def runner(command, prompt, workspace, timeout):
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(value))
        return subprocess.CompletedProcess(command, 0, "", "")

    turn = request()
    if adapter == "api":
        import httpx2

        from fyralis.providers.ask_responses import AskResponsesProvider

        turn = turn.model_copy(update={"max_input_characters": 100_000})
        # The bounded product wire compiles State categories and segment support
        # from one issued selection list before native admission sees the Action.
        call = value["calls"][0]
        for segment in call["segments"]:
            segment["basis"] = segment.pop("citation_handles")
        action = call["goal_next"]["recommendation"]
        action["state_support"] = action.pop("state_entry_version_ids") + action.pop(
            "capability_entry_version_ids"
        )
        action.pop("execution", None)
        provider = AskResponsesProvider(
            CodexCliConfig(),
            invoke=lambda *_: {
                "status": "completed",
                "output": [
                    {
                        "type": "message",
                        "content": [{"type": "output_text", "text": json.dumps(value)}],
                    }
                ],
            },
            client=httpx2.Client(
                transport=httpx2.MockTransport(
                    lambda _: pytest.fail("No external contact is permitted")
                )
            ),
        )
    else:
        provider = CodexCliProvider(CodexCliConfig(), runner=runner)
    try:
        with pytest.raises(SemanticModelProtocolError) as rejected:
            provider.deliberate(turn)
        assert rejected.value.issues == ("goal_next_action_is_read_only_inquiry",)
    finally:
        if adapter == "api":
            provider.close()


def test_allow_execution_action_with_post_action_verification():
    value = raw()
    item = value["calls"][0]["goal_next"]["recommendation"]
    item.update(
        statement="Submit the prepared certificate application and verify the issuer receipt.",
        intended_effect="Start the established issuance process and retain its receipt.",
        rationale="The prepared application and submission route are already documented.",
        constraints="Submission remains separately authorized.",
    )
    parsed = _parse_transport_response(request(), json.dumps(value).encode())
    assert parsed.calls[0].goal_next.recommendation.type == "action"


def test_no_next_not_missing_output_and_ordinary_qa_unchanged():
    value = raw()
    value["calls"][0]["goal_next"] = {"status": "no_next", "recommendation": None}
    assert (
        _parse_transport_response(request(), json.dumps(value).encode()).calls[0].goal_next.status
        == "no_next"
    )
    del value["calls"][0]["goal_next"]
    with pytest.raises(ValueError, match="required"):
        _parse_transport_response(request(), json.dumps(value).encode())
    turn = gap_request(enabled=False)
    assert "goal_next" not in _call_schema(turn, SemanticToolName.ANSWER)["properties"]
    assert "goal-next-v19" not in CodexCliProvider(CodexCliConfig()).render_prompt(turn)
    assert _parse_transport_response(turn, json.dumps(value).encode()).calls[0].goal_next is None


def test_closed_or_unissued_goal_cannot_be_reused():
    turn = request()
    context = turn.goal_next_context
    turn = turn.model_copy(
        update={
            "goal_next_context": context.model_copy(
                update={
                    "related_goals": (
                        context.related_goals[0].model_copy(update={"status": "closed"}),
                    )
                }
            )
        }
    )
    with pytest.raises(ValueError, match="goal_not_issued"):
        _parse_transport_response(turn, json.dumps(raw("goal")).encode())


def test_owner_choice_native_wire_uses_only_issued_authority_and_declared_options():
    from fyralis.semantic_loop import GoalNextDecisionAuthority

    turn = request()
    turn = turn.model_copy(
        update={
            "goal_next_context": turn.goal_next_context.model_copy(
                update={
                    "decision_authorities": (
                        GoalNextDecisionAuthority(
                            authority_binding_id="approval-1", version=2, required_scope="approval"
                        ),
                    ),
                }
            )
        }
    )
    value = raw("question")
    item = value["calls"][0]["goal_next"]["recommendation"]
    item.update(
        purpose="owner_choice",
        decision_request={
            "authority_binding_id": "approval-1",
            "required_scope": "approval",
            "options": [{"option_id": "wait", "description": "Wait for confirmation."}],
            "constraints": [],
        },
    )
    parsed = _parse_transport_response(turn, json.dumps(value).encode())
    assert parsed.calls[0].goal_next.recommendation.decision_request.options[0].option_id == "wait"
    prompt = CodexCliProvider(CodexCliConfig()).render_prompt(turn)
    assert '"authority_binding_id":"approval-1"' in prompt
    assert "only a later authorized human choice commits it" in prompt
    item["decision_request"]["authority_binding_id"] = "invented"
    with pytest.raises(ValueError, match="authority_not_issued"):
        _parse_transport_response(turn, json.dumps(value).encode())


def execution_request(*, binding_version=3):
    from fyralis.semantic_loop.capabilities import CapabilityReference
    from fyralis.semantic_loop.goal_next import GoalNextExecutionRef

    turn = request()
    return turn.model_copy(
        update={
            "goal_next_context": turn.goal_next_context.model_copy(
                update={
                    "execution_bindings": (
                        GoalNextExecutionRef(
                            capability=CapabilityReference(
                                capability_id="capability:certificate", version=7
                            ),
                            binding_version=binding_version,
                        ),
                    ),
                }
            ),
        }
    )


def test_execution_wire_selects_one_issued_choice_and_host_binds_exact_metadata():
    from fyralis.providers import goal_next_wire

    turn = execution_request()
    projected = goal_next_wire.model_context(turn)
    assert "execution_bindings" not in projected
    (option,) = projected["execution_choices"]
    schema = _call_schema(turn, SemanticToolName.ANSWER)
    variants = schema["properties"]["goal_next"]["properties"]["recommendation"]["anyOf"]
    action = next(
        item
        for item in variants
        if item.get("properties", {}).get("type", {}).get("const") == "action"
    )
    selection = action["properties"]["execution"]["anyOf"][0]
    assert selection == {"type": "string", "enum": [option["selection"]]}
    prompt = CodexCliProvider(CodexCliConfig()).render_prompt(turn)
    assert '"execution_choices"' in prompt and '"execution_bindings"' not in prompt
    value = raw()
    value["calls"][0]["goal_next"]["recommendation"]["execution"] = option["selection"]
    answer = _parse_transport_response(turn, json.dumps(value).encode()).calls[0].goal_next
    assert answer.recommendation.execution == turn.goal_next_context.execution_bindings[0]
    # Canonical durable answers continue to carry exact metadata and decode unchanged.
    from fyralis.semantic_loop import GoalNextAnswer

    assert GoalNextAnswer.model_validate_json(answer.model_dump_json()) == answer


def test_execution_choice_rejects_unknown_and_stale_then_corrects_from_current_options():
    from fyralis.providers import goal_next_wire

    old = execution_request()
    old_choice = next(iter(goal_next_wire.execution_choices(old)))
    current = execution_request(binding_version=4)
    value = raw()
    value["calls"][0]["goal_next"]["recommendation"]["execution"] = old_choice
    with pytest.raises(ValueError, match="issued execution choice") as failure:
        _parse_transport_response(current, json.dumps(value).encode())
    current_choice = next(iter(goal_next_wire.execution_choices(current)))
    assert current_choice in str(failure.value)
    value["calls"][0]["goal_next"]["recommendation"]["execution"] = current_choice
    corrected = _parse_transport_response(current, json.dumps(value).encode()).calls[0].goal_next
    assert corrected.recommendation.execution.binding_version == 4
    assert corrected.recommendation.execution.capability.version == 7
    value["calls"][0]["goal_next"]["recommendation"]["execution"] = (
        current.goal_next_context.execution_bindings[0].model_dump(mode="json")
    )
    with pytest.raises(ValueError, match="issued execution choice"):
        _parse_transport_response(current, json.dumps(value).encode())


def test_execution_choices_bind_scope_and_ignore_unrelated_option_order():
    from fyralis.foundation import RunId
    from fyralis.providers import goal_next_wire

    turn = execution_request()
    choice = next(iter(goal_next_wire.execution_choices(turn)))
    other_scope = turn.model_copy(
        update={
            "context": turn.context.model_copy(
                update={
                    "snapshot": turn.context.snapshot.model_copy(
                        update={"scope_id": RunId("other-next")}
                    ),
                }
            )
        }
    )
    assert choice not in goal_next_wire.execution_choices(other_scope)
    one = turn.goal_next_context.execution_bindings[0]
    two = one.model_copy(update={"binding_version": 8})
    expanded = turn.model_copy(
        update={
            "goal_next_context": turn.goal_next_context.model_copy(
                update={"execution_bindings": (one, two)}
            )
        }
    )
    reordered = expanded.model_copy(
        update={
            "goal_next_context": turn.goal_next_context.model_copy(
                update={"execution_bindings": (two, one)}
            )
        }
    )
    assert goal_next_wire.execution_choices(expanded) == goal_next_wire.execution_choices(reordered)


def test_frozen_v19_saved_route_uses_original_canonical_wire_and_current_versions():
    import jsonschema

    from fyralis.providers import goal_next_wire

    turn = execution_request().model_copy(
        update={
            "prompt_version": "pilot:goal-next-v19",
            "max_input_characters": 100_000,
        }
    )
    binding = turn.goal_next_context.execution_bindings[0].model_dump(mode="json")
    value = raw()
    recommendation = value["calls"][0]["goal_next"]["recommendation"]
    recommendation["execution"] = binding
    assert goal_next_wire.model_context(turn)["execution_bindings"] == [binding]
    assert "execution_choices" not in goal_next_wire.guidance(turn)
    route_schema = goal_next_wire.schema(turn, ["e1"], ["object-1"])
    action_branch = next(
        option
        for option in route_schema["properties"]["recommendation"]["anyOf"]
        if option.get("properties", {}).get("type", {}).get("const") == "action"
    )
    jsonschema.validate(binding, action_branch["properties"]["execution"])
    assert "citation_handles" in json.dumps(_call_schema(turn, SemanticToolName.ANSWER))
    parsed = _parse_transport_response(turn, json.dumps(value).encode())
    assert parsed.calls[0].goal_next.recommendation.execution.model_dump(mode="json") == binding
    recommendation["execution"] = {**binding, "binding_version": binding["binding_version"] + 1}
    with pytest.raises(ValueError, match="goal_next_execution_not_issued"):
        _parse_transport_response(turn, json.dumps(value).encode())
    current = turn.model_copy(
        update={
            "prompt_version": "pilot:goal-next-v20",
            "instructions": "Host structured Goal grounding: v2 (goal-next-v20).\n",
        }
    )
    assert "execution_bindings" not in goal_next_wire.model_context(current)
    assert "goal-next-v20" in goal_next_wire.guidance(current)
    assert "basis" in json.dumps(_call_schema(current, SemanticToolName.ANSWER))


def test_full_goal_next_catalog_fits_with_exact_shared_tool_schemas():
    from fyralis.providers.product_ask_cli import ProductAskCliProvider
    from fyralis.semantic_loop.goal_next import GoalNextOperations, GoalNextTool

    definition = {
        "type": "object",
        "properties": {
            f"field_{i}": {"type": "string", "title": f"Artifact field {i}"} for i in range(75)
        },
    }
    input_schema = {
        "type": "object",
        "properties": {"item": {"$ref": "#/$defs/Artifact"}},
        "$defs": {"Artifact": definition},
    }
    output_schema = {
        "type": "object",
        "properties": {"result": {"$ref": "#/$defs/Artifact"}},
        "$defs": {"Artifact": definition},
    }
    tools = tuple(
        GoalNextTool(
            tool_id=f"tool.{i}",
            version=1,
            description="Inspect an artifact.",
            effect="read",
            input_schema=input_schema,
            output_schema=output_schema,
        )
        for i in range(30)
    )
    turn = request()
    context = turn.goal_next_context.model_copy(
        update={
            "operations": GoalNextOperations(
                tools=tools, resource_ids=(), oneoff_available=False, handoffs=()
            ),
        }
    )
    old = turn.model_copy(
        update={
            "goal_next_context": context,
            "max_input_characters": 100_000,
            "prompt_version": "pilot:goal-next-v20",
        }
    )
    from fyralis.semantic_loop import SemanticModelPreflightError

    provider = ProductAskCliProvider(CodexCliConfig())
    with pytest.raises(SemanticModelPreflightError, match="question_input_budget_exceeded"):
        provider.preflight(old)
    current = old.model_copy(update={"prompt_version": "pilot:goal-next-v21"})
    for adapter in (provider, CodexCliProvider(CodexCliConfig())):
        adapter.preflight(current)
        assert "schema_catalog" in adapter.render_prompt(current)
    prompt = provider.render_prompt(current)
    assert "Choose just one useful next commitment" in prompt
    assert "Every factual paragraph" not in prompt
    assert "FINAL ANSWER CHECK" not in prompt
    offered = provider.render_payload(current)["goal_next_context"]["operations"]
    catalog = offered["schema_catalog"]
    assert len(catalog) == 3
    assert [tool["tool_id"] for tool in offered["tools"]] == [tool.tool_id for tool in tools]
    for card, original in zip(offered["tools"], tools, strict=True):
        for field in ("input_schema", "output_schema"):
            schema = dict(catalog[card[field + "_ref"]])
            schema["$defs"] = {name: catalog[key] for name, key in schema["$defs"].items()}
            assert schema == getattr(original, field)
    assert current.goal_next_context.operations.tools == tools
