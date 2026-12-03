"""Current Goal schema and decoder share host-fixed fields; no model or pilot contacts."""

import copy

import pytest

from fyralis.foundation import HandleKind, RunHandle
from fyralis.providers import goal_gap_wire
from fyralis.providers.codex_cli import _call_schema
from fyralis.semantic_loop import SemanticToolName
from tests.providers.test_goal_gap_answer import metadata
from tests.providers.test_goal_gap_answer import request as gap_request
from tests.support.answer_basis import authored_answer


def current_gap(*, person=False):
    request = gap_request().model_copy(update={"max_input_characters": 100_000})
    if person:
        source = request.context.resolved_objects[0]
        person = source.model_copy(
            update={
                "handle": RunHandle(kind=HandleKind.OBJECT, token="person:issued"),
                "kind": "person",
                "canonical_name": "Maya",
            }
        )
        request = request.model_copy(
            update={
                "context": request.context.model_copy(
                    update={
                        "resolved_objects": (*request.context.resolved_objects, person),
                    }
                )
            }
        )
    return request


def condition_schema(request):
    call = _call_schema(request, SemanticToolName.ANSWER)
    return call["properties"]["goal_gap"]["anyOf"][0]["properties"]["conditions"]["items"]


def sparse_gap():
    value = metadata()
    value["conditions"][0].pop("interventions")
    value["supporting_inquiries"] = []
    return value


def decode(request, raw):
    evidence = {"e1": request.context.visible_evidence[0].handle}
    objects = {item.handle.token: item.handle for item in request.context.resolved_objects}
    return goal_gap_wire.parse(request, raw, evidence=evidence, objects=objects, strict=True)[0]


def test_no_people_intervention_field_is_absent_and_native_empty_value_is_host_derived():
    request = current_gap()
    schema = condition_schema(request)
    assert "interventions" not in schema["properties"]
    assert "interventions" not in schema["required"]
    result = decode(request, sparse_gap())
    assert result.conditions[0].interventions == ()
    copied = sparse_gap()
    copied["conditions"][0]["interventions"] = []
    with pytest.raises(ValueError, match=r"interventions.*host_owned"):
        decode(request, copied)


def test_eligible_people_keep_required_explicit_semantic_no_intervention_choice():
    request = current_gap(person=True)
    schema = condition_schema(request)
    assert "interventions" in schema["required"]
    assert schema["properties"]["interventions"]["maxItems"] == 8
    with pytest.raises(ValueError, match="condition is incomplete"):
        decode(request, sparse_gap())
    explicit = sparse_gap()
    explicit["conditions"][0]["interventions"] = []
    assert decode(request, explicit).conditions[0].interventions == ()
    invalid = copy.deepcopy(explicit)
    invalid["conditions"][0]["interventions"] = None
    with pytest.raises((ValueError, TypeError)):
        decode(request, invalid)


def test_sparse_fixed_fields_do_not_default_required_semantic_siblings():
    request = current_gap()
    for field in ("summary", "status", "basis_evidence"):
        missing = sparse_gap()
        missing["conditions"][0].pop(field)
        with pytest.raises(ValueError, match="condition is incomplete"):
            decode(request, missing)
    for field in (
        "supporting_inquiries",
        "next_review_at",
        "review_reason",
        "review_basis_evidence",
    ):
        missing = sparse_gap()
        missing.pop(field)
        with pytest.raises(ValueError, match="missing"):
            decode(request, missing)


def test_current_capability_selection_uses_one_map_and_rejects_copied_metadata():
    from fyralis.semantic_loop.capabilities import CapabilityView
    from tests.capabilities.test_core import apply, create

    (record,) = apply((create(),))
    request = current_gap().model_copy(
        update={"capability_context": (CapabilityView(record=record),)}
    )
    schema = condition_schema(request)
    capability_schema = schema["properties"]["capability_uses"]["items"]["properties"]["capability"]
    (choice,) = capability_schema["enum"]
    assert goal_gap_wire.capability_choices(request.capability_context)[choice] == record
    wire = sparse_gap()
    use = {
        "capability": {"capability_id": record.capability_id, "version": record.version},
        "step_keys": ["deploy"],
        "application": "Use the reported bounded release route.",
    }
    wire["conditions"][0]["capability_uses"] = [use]
    with pytest.raises(ValueError, match=r"capability_metadata_host_owned.*GC"):
        decode(request, wire)
    # The explicit correction chooses the emitted selector, without changing meaning.
    corrected = copy.deepcopy(wire)
    corrected["conditions"][0]["capability_uses"][0]["capability"] = choice
    result = decode(request, corrected)
    selected = result.conditions[0].capability_uses[0]
    assert selected.capability.capability_id == record.capability_id
    assert selected.capability.version == record.version and selected.step_keys == ("deploy",)
    wrong = copy.deepcopy(corrected)
    wrong["conditions"][0]["capability_uses"][0]["capability"] = "GCnotissued"
    with pytest.raises(ValueError, match="issued capability"):
        decode(request, wrong)
    # Explicit historical unbounded wire qualification preserves canonical DTO bytes.
    historical = request.model_copy(update={"max_input_characters": None})
    assert (
        decode(historical, wire).conditions[0].capability_uses
        == result.conditions[0].capability_uses
    )


def test_current_fixed_field_guidance_and_schema_agree_and_no_capabilities_cannot_copy_uses():
    request = current_gap()
    text = goal_gap_wire.guidance(request)
    assert "No eligible Person choices" in text and "Use interventions=[]" not in text
    assert "interventions" not in condition_schema(request)["properties"]
    copied = sparse_gap()
    copied["conditions"][0]["capability_uses"] = []
    with pytest.raises(ValueError, match="capability_uses_not_enabled"):
        decode(request, copied)
    with_people = current_gap(person=True)
    assert "Use interventions=[]" in goal_gap_wire.guidance(with_people)


def test_actual_mcp_no_people_omission_then_explicit_copied_field_correction_completes():
    import asyncio

    from fyralis.providers import CodexCliConfig, CodexCliProvider
    from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
    from tests.providers.test_goal_source_batches import sdk_for
    from tests.providers.test_goal_source_prerequisites import NativeSession, _case

    request, raw = _case()
    request = request.model_copy(update={"max_input_characters": 100_000})
    native = NativeSession(request)
    tools = CodexCliProvider(
        CodexCliConfig(executable="/providers-disabled/codex")
    )._goal_reasoning_tools(native)

    async def actor():
        with CodexSearchMcpServer(None, goal_reasoning_tools=tools) as server:
            async with sdk_for(server) as sdk:
                packet = (await sdk.call_tool("read_goal_reasoning", {})).structured_content
                output = authored_answer(raw, packet["response_schema"])
                assert "interventions" not in output["calls"][0]["goal_gap"]["conditions"][0]
                for source in ("e1", "e_human", "e_condition"):
                    continuation = None
                    while True:
                        page = (
                            await sdk.call_tool(
                                "read_goal_source",
                                {
                                    "source": source,
                                    **({"continuation": continuation} if continuation else {}),
                                },
                            )
                        ).structured_content
                        assert page.get("status") != "rejected", page
                        continuation = page["continuation"]
                        if continuation is None:
                            break
                copied = copy.deepcopy(output)
                copied["calls"][0]["goal_gap"]["conditions"][0]["interventions"] = []
                rejection = await sdk.call_tool("submit_goal_reasoning", {"result": copied})
                assert not rejection.is_error  # Native structured rejection, not transport failure.
                assert rejection.structured_content["status"] == "rejected"
                assert (
                    "interventions_host_owned_without_people"
                    in rejection.structured_content["reason"]
                )
                assert not native.accepted
                accepted = (
                    await sdk.call_tool("submit_goal_reasoning", {"result": output})
                ).structured_content
                assert accepted["status"] == "completed", accepted

    asyncio.run(actor())
    assert len(native.accepted) == 1
    assert native.accepted[0].calls[0].goal_gap.conditions[0].interventions == ()


def test_issued_capabilities_keep_required_explicit_semantic_applicability_choice():
    from fyralis.semantic_loop.capabilities import CapabilityView
    from tests.capabilities.test_core import apply, create

    (record,) = apply((create(),))
    request = current_gap().model_copy(
        update={"capability_context": (CapabilityView(record=record),)}
    )
    assert "capability_uses" in condition_schema(request)["required"]
    with pytest.raises(ValueError, match="capability_uses_required"):
        decode(request, sparse_gap())
    explicit = sparse_gap()
    explicit["conditions"][0]["capability_uses"] = []
    assert decode(request, explicit).conditions[0].capability_uses == ()


def current_next(*, execution=False, authority=False):
    from fyralis.semantic_loop import GoalNextDecisionAuthority
    from tests.providers.test_goal_next_answer import execution_request
    from tests.providers.test_goal_next_answer import request as next_request

    request = (execution_request() if execution else next_request()).model_copy(
        update={
            "max_input_characters": 100_000,
        }
    )
    if authority:
        request = request.model_copy(
            update={
                "goal_next_context": request.goal_next_context.model_copy(
                    update={
                        "decision_authorities": (
                            GoalNextDecisionAuthority(
                                authority_binding_id="authority:issued",
                                version=1,
                                required_scope="approval",
                            ),
                        ),
                    }
                )
            }
        )
    return request


def next_payload(kind):
    from tests.providers.test_goal_next_answer import raw

    output = raw(kind)["calls"][0]["goal_next"]
    item = output["recommendation"]
    item.pop("reviewed_investigation_ids", None)
    if kind == "action":
        item.pop("state_entry_version_ids")
        item.pop("capability_entry_version_ids")
        item["state_support"] = []
    return output


def decode_next(request, raw):
    from fyralis.providers import goal_next_wire

    return goal_next_wire.parse(
        request,
        raw,
        evidence={"e1": request.context.visible_evidence[0].handle},
        objects={item.handle.token: item.handle for item in request.context.resolved_objects},
    )


@pytest.mark.parametrize(
    "kind,field,choice",
    [
        ("action", "execution", "execution"),
        ("question", "decision_request", "authority"),
    ],
)
def test_next_exact_zero_choice_fields_are_host_derived_but_available_choices_require_a_decision(
    kind, field, choice
):
    from fyralis.providers import goal_next_wire

    without = current_next()
    schema = goal_next_wire.schema(without, ["e1"], ["object-1"])
    branch = next(
        node
        for node in schema["properties"]["recommendation"]["anyOf"]
        if node.get("properties", {}).get("type", {}).get("const") == kind
    )
    assert field not in branch["properties"] and field not in branch["required"]
    payload = next_payload(kind)
    result = decode_next(without, payload)
    assert getattr(result.recommendation, field) is None
    copied = copy.deepcopy(payload)
    copied["recommendation"][field] = None
    with pytest.raises(ValueError, match="host_owned_without_choices"):
        decode_next(without, copied)
    guidance = goal_next_wire.guidance(without)
    assert "omit " + field in guidance

    available = current_next(**{choice: True})
    schema = goal_next_wire.schema(available, ["e1"], ["object-1"])
    branch = next(
        node
        for node in schema["properties"]["recommendation"]["anyOf"]
        if node.get("properties", {}).get("type", {}).get("const") == kind
    )
    assert field in branch["required"]
    with pytest.raises(ValueError, match="selection_required"):
        decode_next(available, payload)
    # The author explicitly selects no route or governed decision here. The
    # null has semantic meaning because alternatives were actually issued.
    assert getattr(decode_next(available, copied).recommendation, field) is None
