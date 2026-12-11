"""Independent ownership laws: semantic choices must not reconstruct host metadata."""

import pytest

from fyralis.execution.context import build_work_context
from fyralis.providers.capability_wire import capability_publication_schema
from fyralis.providers.learning_handles import LearningHandles
from fyralis.providers.work import _work_schema
from tests.execution.test_runner import frame


def test_capability_authoring_does_not_request_publication_identity_or_flat_metadata():
    schema = capability_publication_schema()
    assert "command_id" not in schema["properties"]
    choices = schema["properties"]["changes"]["items"]["anyOf"]
    for choice in choices:
        fields = choice["properties"]
        assert "expected_version" not in fields
        assert "capability_id" not in fields
        if fields["operation"].get("const") != "create":
            assert "provider_object_id" not in fields
            assert fields["target"]["type"] == "string"


def test_historical_canonical_publication_keeps_its_command_and_exact_bytes():
    from fyralis.semantic_loop.capabilities import (
        CapabilityPublication,
        normalize_capability_publication,
    )
    from tests.capabilities.test_core import create

    original = CapabilityPublication(command_id="immutable-old-command", changes=(create(),))
    restored = normalize_capability_publication(original.model_dump(mode="json"), ())
    assert restored == original
    assert restored.model_dump_json() == original.model_dump_json()


def test_learning_authors_never_declare_a_publication_receipt():
    from fyralis.providers.learning_wire import learning_effect_schema

    for branch in learning_effect_schema()["anyOf"]:
        fields = branch["properties"]["capability_review"]["properties"]
        assert fields["disposition"]["enum"] == ["retained", "not_supported"]
        assert "status" not in fields and "capability_ids" not in fields


def test_capability_selection_binds_exact_issued_version_without_model_copying_it():
    handles = LearningHandles()
    reference = {"capability_id": "opaque-system-id", "version": 7}
    issued = handles.issue({"capabilities": [{"record": {**reference, "name": "Route"}}]})
    selector = next(iter(issued["capability_choices"]))
    assert selector.startswith("C")
    assert handles.decode({"target": selector}) == {"target": reference}
    assert handles.issue({"capability": reference})["capability"] == selector


def test_work_completion_does_not_request_already_computed_receipt_list():
    from tests.tools.test_dispatch import P, setup

    dispatcher, _, _ = setup()
    context = build_work_context(frame=frame(), tools=dispatcher.discover(P))
    for choice in _work_schema(context)["properties"]["decision"]["anyOf"]:
        if choice["properties"]["kind"].get("const") == "invoke":
            invocation = choice["properties"]["invocation"]["properties"]
            assert "command_id" not in invocation
            assert "arguments_json" not in invocation
            assert "arguments" in invocation


def test_goal_choices_bind_execution_versions_and_authority_scope():
    from fyralis.providers import goal_next_wire
    from fyralis.semantic_loop.capabilities import CapabilityReference
    from fyralis.semantic_loop.goal_next import GoalNextDecisionAuthority, GoalNextExecutionRef
    from tests.providers.test_native_goal_hardening import saved_next

    _, turn, _ = saved_next()
    binding = GoalNextExecutionRef(
        capability=CapabilityReference(capability_id="immutable-capability", version=7),
        binding_version=9,
    )
    authority = GoalNextDecisionAuthority(
        authority_binding_id="approval-owner", version=3, required_scope="approval"
    )
    turn = turn.model_copy(
        update={
            "goal_next_context": turn.goal_next_context.model_copy(
                update={"execution_bindings": (binding,), "decision_authorities": (authority,)}
            )
        }
    )
    evidence = {e.handle.token: e.handle for e in turn.context.visible_evidence}
    objects = {o.handle.token: o.handle for o in turn.context.resolved_objects}
    schema = goal_next_wire.schema(turn, list(evidence), list(objects))
    variants = schema["properties"]["recommendation"]["anyOf"]
    action = next(
        v for v in variants if v.get("properties", {}).get("type", {}).get("const") == "action"
    )
    choice = action["properties"]["execution"]["anyOf"][0]
    if choice.get("type") == "null":
        choice = action["properties"]["execution"]["anyOf"][1]
    selector = choice["enum"][0]
    assert selector.startswith("execution:") and choice["type"] == "string"
    raw = {
        "status": "ready",
        "recommendation": {
            "type": "action",
            "execution": selector,
            "expectation": None,
            "no_expectation_reason": "No separately measurable parent benefit.",
            "statement": "Run the admitted check",
            "intended_effect": "Resolve the condition",
            "rationale": "The dated report establishes the prerequisite.",
            "constraints": "Only the admitted route",
            "subject_handles": [],
            "state_entry_version_ids": [],
            "capability_entry_version_ids": [],
            "existing_work_state_version_id": None,
            "existing_work_status": None,
            "basis_evidence": [next(iter(evidence))],
            "target_condition_ids": [c.condition_id for c in turn.goal_next_context.gap_conditions],
        },
    }
    result = goal_next_wire.parse(turn, raw, evidence=evidence, objects=objects)
    assert result.recommendation.execution == binding
    question = next(
        v for v in variants if v.get("properties", {}).get("type", {}).get("const") == "question"
    )
    request = question["properties"]["decision_request"]["anyOf"][0]
    assert "required_scope" not in request["properties"]
    assert "reviewed_investigation_ids" not in question["properties"]
    authored = {
        "status": "ready",
        "recommendation": {
            "type": "question",
            "purpose": "owner_choice",
            "question": "Which supported route should be selected?",
            "materiality": "The choice determines the next commitment.",
            "resolution_need": "The authorized owner's explicit selection.",
            "focus_objects": [next(iter(objects))],
            "basis_evidence": [next(iter(evidence))],
            "novelty_reason": "No equivalent choice inquiry is supplied.",
            "reuse_investigation_id": None,
            "rationale": "The report leaves this decision unresolved.",
            "decision_request": {
                "authority_binding_id": authority.authority_binding_id,
                "options": [{"option_id": "confirm", "description": "Confirm the reported route"}],
                "constraints": ["Confirm the reported prerequisite first"],
            },
        },
    }
    result = goal_next_wire.parse(turn, authored, evidence=evidence, objects=objects)
    assert result.recommendation.decision_request.required_scope == authority.required_scope
    assert result.recommendation.reviewed_investigation_ids == tuple(
        q.investigation_id for q in turn.question_uncertainties if q.investigation_id
    )
    authored["recommendation"]["decision_request"]["authority_binding_id"] = "unissued"
    with pytest.raises(ValueError, match="issued decision authority"):
        goal_next_wire.parse(turn, authored, evidence=evidence, objects=objects)


def test_structured_presentation_keeps_authored_claims_and_extra_prose_separate():
    from fyralis.semantic_loop import AnswerCall, AnswerSegment
    from fyralis.semantic_loop.goal_gap_admission import _project_structured_goal_grounding
    from fyralis.semantic_loop.goal_next import GoalNextAnswer, GoalNextQuestion
    from tests.providers.test_native_goal_hardening import saved_next

    _, turn, _ = saved_next()
    source = turn.context.visible_evidence[0].handle
    owner = turn.context.resolved_objects[0].handle
    question = GoalNextQuestion(
        question="Who can resolve the dated prerequisite?",
        purpose="factual",
        materiality="It changes the next commitment",
        resolution_need="A dated answer",
        focus_objects=(owner,),
        basis_evidence=(source,),
        novelty_reason="This exact answer is missing",
        rationale="The dated source leaves it unresolved.",
    )
    # A source already cited for other prose does not render the structured claim.
    extra = AnswerSegment(text="The dated report exists.", factual=True, citation_handles=(source,))
    answer = AnswerCall(
        segments=(extra,),
        coverage_statement="Only the selected dated record",
        goal_next=GoalNextAnswer(status="ready", recommendation=question),
    ).outcome()
    rendered = _project_structured_goal_grounding(answer, {})
    assert rendered.segments[0] == extra
    assert rendered.segments[-1].text == question.rationale
    assert rendered.segments[-1].citation_handles == (source,)
    assert _project_structured_goal_grounding(rendered, {}) == rendered


def test_goal_next_host_rationale_compiles_full_selected_state_citations():
    from fyralis.foundation import HandleKind, RunHandle
    from fyralis.semantic_loop import AnswerCall, AnswerSegment
    from fyralis.semantic_loop.goal_gap_admission import _project_structured_goal_grounding
    from fyralis.semantic_loop.goal_next import GoalNextAction, GoalNextAnswer

    direct = RunHandle(kind=HandleKind.EVIDENCE, token="original-policy")
    state_source = RunHandle(kind=HandleKind.EVIDENCE, token="original-qa-correction")
    statement = AnswerSegment(
        text="The policy is on record.", factual=True, citation_handles=(direct,)
    )
    recommendation = GoalNextAction(
        statement="Read the current configuration.",
        intended_effect="Confirm whether the approved write is necessary.",
        rationale="The policy and corrected cohort record establish a bounded read.",
        constraints="Use the authorized scope.",
        subject_handles=(),
        state_entry_version_ids=("corrected-cohort",),
        capability_entry_version_ids=(),
        basis_evidence=(direct,),
        no_expectation_reason="Only the current configuration is being read.",
    )
    answer = AnswerCall(
        segments=(statement,),
        coverage_statement="Available policy and cohort evidence.",
        goal_next=GoalNextAnswer(status="ready", recommendation=recommendation),
    ).outcome()
    support = {"corrected-cohort": frozenset({state_source})}
    rendered = _project_structured_goal_grounding(answer, support)
    prose, rationale = rendered.segments
    assert prose == statement
    assert rationale.text == recommendation.rationale
    assert rationale.state_entry_version_ids == ("corrected-cohort",)
    assert rationale.citation_handles == (direct, state_source)
    assert rendered.goal_next == answer.goal_next
    assert _project_structured_goal_grounding(rendered, support) == rendered


def test_outcome_renders_each_authored_layer_with_only_its_selected_support():
    from fyralis.semantic_loop import AnswerCall, AnswerSegment
    from fyralis.semantic_loop.goal_gap_admission import _project_structured_goal_grounding
    from fyralis.semantic_loop.goal_outcomes import GoalOutcomeAnswer, GoalOutcomeLayer
    from tests.providers.test_native_goal_hardening import saved_next

    _, turn, _ = saved_next()
    source = turn.context.visible_evidence[0].handle
    outcome = GoalOutcomeAnswer(
        execution_outcome="unknown",
        execution_summary="Execution remains unconfirmed.",
        execution_basis=(source,),
        immediate_effect=GoalOutcomeLayer(
            status="inconclusive",
            summary="The immediate effect remains unconfirmed.",
            basis_evidence=(source,),
        ),
        parent_effect=GoalOutcomeLayer(
            status="inconclusive",
            summary="The parent benefit remains unconfirmed.",
            basis_evidence=(source,),
        ),
        observation_sufficiency="Only the dated source is available.",
        concurrent_changes="No independent causal attribution is established.",
        disposition="continue_observing",
        disposition_reason="A later original report is needed.",
    )
    extra = AnswerSegment(text="Keep this uncertainty visible.", factual=False, citation_handles=())
    answer = AnswerCall(
        segments=(extra,),
        coverage_statement="Only the supplied dated source.",
        goal_outcome=outcome,
    ).outcome()
    rendered = _project_structured_goal_grounding(answer, {})
    assert rendered.segments[0] == extra
    assert [s.text for s in rendered.segments[1:]] == [
        "Execution (unknown): Execution remains unconfirmed.",
        "Immediate effect (inconclusive): The immediate effect remains unconfirmed.",
        "Parent effect (inconclusive): The parent benefit remains unconfirmed.",
        "Observation limits: Only the dated source is available. "
        "No independent causal attribution is established.",
        "Review: continue_observing. A later original report is needed.",
    ]
    assert all(s.citation_handles == (source,) for s in rendered.segments[1:])
    assert _project_structured_goal_grounding(rendered, {}) == rendered


def test_goal_review_readers_advance_cursors_only_after_successful_read():
    from contextlib import suppress

    from tests.goals.test_goal_review_core import session as goal_session
    from tests.goals.test_person_goal_core import session as person_session

    for core, attribute, read in (
        (goal_session(), "_read", "read_source"),
        (person_session(), "_read_source", "source"),
    ):
        calls = []

        def page(source, offset, calls=calls):
            calls.append(offset)
            if len(calls) == 2:
                raise ValueError("Temporary read failure")
            return {
                "handle": source,
                "offset": offset,
                "text": "A bounded original page.",
                "next_offset": offset + 100,
            }

        setattr(core, attribute, page)
        getattr(core, read)("E1")
        with suppress(ValueError):
            getattr(core, read)("E1")
        getattr(core, read)("E1")
        assert calls == [0, 100, 100]


def test_advertised_source_routes_exact_acquisition_and_host_owned_pages():
    import asyncio

    import httpx2
    from mcp.client.session import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    from fyralis.foundation import EvidenceId, HandleKind, RunHandle
    from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
    from fyralis.semantic_loop import SemanticToolName
    from tests.providers.test_goal_reference_continuity import boundary
    from tests.providers.test_native_goal_hardening import saved_next

    port, tools, _ = boundary()
    _, template, _ = saved_next()
    source = port.value.context.visible_evidence[0].model_copy(
        update={
            "handle": RunHandle(kind=HandleKind.EVIDENCE, token="h_advertised_source"),
            "content": "The selected original retains a precise dated qualification. " * 700,
            "references": (),
        }
    )
    port.identities[source.handle.token] = EvidenceId("advertised-source")
    state = template.object_local_states[0]
    entry = state.entries[0].model_copy(
        update={
            "supporting_evidence_handles": (source.handle,),
            "corroborating_evidence_handles": (),
            "support_evidence_count": 1,
        }
    )
    port.value = port.value.model_copy(
        update={
            "object_local_states": (state.model_copy(update={"entries": (entry,)}),),
            "allowed_tools": (*port.value.allowed_tools, SemanticToolName.SEARCH_MEMORY),
        }
    )
    acquired = []

    def exact_read(value):
        acquired.append(value.questions)
        port.value = port.value.model_copy(
            update={
                "context": port.value.context.model_copy(
                    update={"visible_evidence": (*port.value.context.visible_evidence, source)}
                ),
                "model_evidence_handles": (*port.value.model_evidence_handles, source.handle),
            }
        )

    port.turn.execute_search = exact_read

    async def actor(server):
        async with (
            httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as http,
            streamable_http_client(server.url, http_client=http) as streams,
            ClientSession(*streams) as sdk,
        ):
            await sdk.initialize()
            packet = (await sdk.call_tool("read_goal_reasoning", {})).structured_content
            leads = packet["context_delta"]["source_leads"]["replace"]
            assert any(source.handle.token in v["original_references"] for v in leads)
            first = (
                await sdk.call_tool("read_goal_source", {"source": source.handle.token})
            ).structured_content
            assert first["offset"] == 0 and first["next_offset"] is not None
            assert "context_update" in first
            second = (
                await sdk.call_tool(
                    "read_goal_source",
                    {"source": source.handle.token, "continuation": first["continuation"]},
                )
            ).structured_content
            assert second["offset"] == first["next_offset"]
            assert (
                first["content"] + second["content"]
                == source.content[: len(first["content"]) + len(second["content"])]
            )

    with CodexSearchMcpServer(None, goal_reasoning_tools=tools) as server:
        asyncio.run(actor(server))
    assert acquired == [(str(source.handle),)]


@pytest.mark.parametrize("issued_versions", [(7,), (7, 8)])
def test_request_assessment_uses_its_fixed_issued_target(issued_versions):
    from fyralis.providers.learning_wire import decode_learning_effect, learning_effect_schema
    from fyralis.semantic_loop.capabilities import (
        CapabilityDefinition,
        CapabilityGrounding,
        CapabilityRecord,
        CapabilityReference,
        CapabilityStep,
        CapabilitySupport,
        CapabilityView,
    )
    from fyralis.semantic_loop.capability_inquiries import (
        CapabilityNeed,
        validate_capability_need_result,
    )
    from tests.providers.test_learning_selection_preparation import _question

    context = _question().initial
    entry = context.trajectories[0].entries[0]
    ref = CapabilityReference(capability_id="fixed-capability", version=7)
    record = CapabilityRecord(
        capability_id=ref.capability_id,
        version=ref.version,
        definition_version=1,
        provider_object_id=context.owner_candidates[0].object_id,
        status="active",
        definition=CapabilityDefinition(
            name="Scoped route",
            outcome="Scoped outcome",
            steps=(
                CapabilityStep(
                    key="check",
                    action="Check this route",
                    role="Engineer",
                    support=(CapabilitySupport(entry_version_id=entry.entry_version_id),),
                ),
            ),
        ),
        assessment=CapabilityGrounding(
            basis="reported_action",
            scope="Only this report",
            observations=(CapabilitySupport(entry_version_id=entry.entry_version_id),),
            limits=("No recurrence inferred",),
        ),
    )
    context = context.model_copy(
        update={
            "capability_context": tuple(
                CapabilityView(record=record.model_copy(update={"version": version}))
                for version in issued_versions
            ),
            "capability_need": CapabilityNeed(
                capability=ref,
                requested_outcome="Deliver the result",
                materiality="This changes the request",
            ),
            "target_entry_version_id": None,
        }
    )
    schema = learning_effect_schema(context=context)
    for branch in schema["anyOf"]:
        if "request_assessment" in branch["properties"]:
            assert "capability" not in branch["properties"]["request_assessment"]["properties"]
    output, issues = decode_learning_effect(
        {
            "result": {
                "decision": "no_candidate",
                "reason": "Only this bounded request is assessed",
                "request_assessment": {
                    "status": "conditional",
                    "summary": "Confirmation is still needed",
                    "missing_conditions": ["Obtain confirmation"],
                    "observations": [
                        {"entry_version_id": entry.entry_version_id, "quote": entry.statement}
                    ],
                },
            }
        },
        context,
    )
    assert not issues, issues
    assert output.request_assessment.capability == CapabilityReference(
        capability_id=ref.capability_id, version=max(issued_versions)
    )
    if len(issued_versions) > 1:
        with pytest.raises(ValueError, match="latest issued"):
            validate_capability_need_result(
                context,
                output.model_copy(
                    update={
                        "request_assessment": output.request_assessment.model_copy(
                            update={"capability": ref}
                        )
                    }
                ),
            )
