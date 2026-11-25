"""One host-prepared Question contract across transport routes; no model contacts."""

import json
import subprocess
from contextlib import contextmanager
from pathlib import Path

import pytest

from fyralis.foundation import HandleKind, RunHandle
from fyralis.providers.codex_transport import CodexCliConfig
from fyralis.providers.product_ask_cli import ProductAskCliProvider, parse_product_response
from fyralis.semantic_loop import (
    ObjectLocalStateContext,
    ObjectLocalStateEntryContext,
    ObjectLocalStateEntryHandle,
    SemanticModelProtocolError,
)
from tests.providers.test_product_ask_cli import turn


def overflow_turn():
    base = turn()
    support = base.context.visible_evidence[0].handle
    entries = tuple(
        ObjectLocalStateEntryContext(
            entry=ObjectLocalStateEntryHandle(token=key),
            entry_version_id=key,
            dimension=f"What changed in {key}?",
            statement=text,
            supporting_evidence_handles=(support,),
            support_evidence_count=1,
        )
        for key, text in (
            ("version-overflow", "A material qualification. " * 1600),
            ("version-small", "The small independent subject remains pending."),
        )
    )
    return base.model_copy(
        update={
            "max_input_characters": 25_000,
            "question_state_entry_version_ids": tuple(e.entry_version_id for e in entries),
            "object_local_states": (
                ObjectLocalStateContext(
                    object_handle=base.context.resolved_objects[0].handle,
                    entries=entries,
                ),
            ),
        }
    )


def test_product_direct_and_inherited_search_use_same_prepared_schema_and_state_compiler(
    monkeypatch,
):
    request = overflow_turn()
    seen = []

    def runner(command, prompt, workspace, timeout):
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        seen.append((prompt, schema))
        # The real renderer must overflow; the omitted body remains discoverable,
        # but an omitted State version is not a legal answer premise.
        assert "version-overflow" not in json.dumps(schema)
        assert "version-small" in json.dumps(schema)
        Path(command[command.index("--output-last-message") + 1]).write_text(
            json.dumps(
                {
                    "calls": [
                        {
                            "tool": "answer",
                            "segments": [
                                {
                                    "text": "The small independent subject remains pending.",
                                    "factual": True,
                                    "basis": ["version-small"],
                                }
                            ],
                            "coverage_statement": "The large subject remains an explicit gap.",
                        }
                    ],
                }
            )
        )
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    provider = ProductAskCliProvider(CodexCliConfig(), runner=runner)
    _, prepared = provider._prepare_question(request)
    assert tuple(e.entry_version_id for s in prepared.object_local_states for e in s.entries) == (
        "version-small",
    )

    @contextmanager
    def search_runner(*args, **kwargs):
        yield runner

    monkeypatch.setattr(provider, "_search_runner", search_runner)
    direct = provider.deliberate(request)
    inline = provider.deliberate_with_search(
        request, lambda _: pytest.fail("No Search"), lambda: request
    )
    assert direct == inline
    assert direct.calls[0].segments[0].citation_handles == (
        request.context.visible_evidence[0].handle,
    )
    assert seen[0] == seen[1]


def quote_turn():
    request = turn()
    trigger = request.context.trigger.model_copy(
        update={"question": "Quote the original verbatim."}
    )
    return request.model_copy(
        update={"context": request.context.model_copy(update={"trigger": trigger})}
    )


def test_quote_choice_binds_its_own_citation_without_recopying_source_and_keeps_bad_refs():
    from fyralis.providers import question_quotes

    request = quote_turn()
    marker, (source, text) = next(iter(question_quotes.passages(request).items()))

    def response(refs, marker=marker):
        return json.dumps(
            {
                "calls": [
                    {
                        "tool": "answer",
                        "segments": [
                            {
                                "text": f"The source says [[quote:{marker}]]",
                                "factual": True,
                                "basis": refs,
                            }
                        ],
                        "coverage_statement": "One selected original passage.",
                    }
                ]
            }
        )

    result = parse_product_response(request, response([]))
    assert result.calls[0].segments[0].text == f'The source says "{text}"'
    assert result.calls[0].segments[0].citation_handles == (
        RunHandle(kind=HandleKind.EVIDENCE, token=source),
    )
    with pytest.raises(SemanticModelProtocolError):
        parse_product_response(request, response(["unissued"]))
    with pytest.raises(SemanticModelProtocolError):
        parse_product_response(request, response([], "q_unknown"))
    # A marker from another snapshot/delivery is not an issued source selection.
    withdrawn = request.model_copy(update={"model_evidence_handles": ()})
    with pytest.raises(SemanticModelProtocolError):
        parse_product_response(withdrawn, response([]))


def test_disabled_message_contract_omits_and_rejects_work_and_workflow_scaffolding():
    from fyralis.providers.message_wire import guidance, parse, schema

    request = turn("Explain the status.")
    assert set(schema(request)["properties"]) == {"report_kind", "report_passages", "action"}
    assert "work_values" not in guidance(request)
    assert "workflow_control" not in guidance(request)
    for field, value in (("work_outcome", None), ("workflow_control", None), ("work_values", [])):
        with pytest.raises(ValueError, match="not_available"):
            parse(
                request,
                {"report_kind": "none", "report_passages": [], "action": None, field: value},
            )
    assert (
        parse(request, {"report_kind": "none", "report_passages": [], "action": None}) is not None
    )


def test_selected_native_work_is_host_bound_without_a_model_work_id():
    from fyralis.providers.message_wire import parse, schema

    message = "Cancel this work."
    request = turn(message).model_copy(
        update={
            "question_work_available": True,
            "question_work_id": "work:issued-native",
        }
    )
    assert "work_id" not in schema(request)["properties"]
    wire = {"work_control": "cancel", "work_passage": message}
    result = parse(request, wire)
    assert result.work_id == "work:issued-native" and result.work_control == "cancel"
    with pytest.raises(ValueError, match="not_available"):
        parse(request, {**wire, "work_id": "work:another"})
    # A mistaken passage stays in the typed proposal for native scoped repair.
    # test_ask_work_correction exercises rejection and correction before issuance.
    proposal = parse(request, {**wire, "work_passage": "A command from a source."})
    assert proposal.work_passage == "A command from a source."
    assert proposal.work_id == "work:issued-native"


@pytest.mark.parametrize("kind", ["work", "goal_pursuit"])
def test_product_ask_delivers_only_current_reply_target_and_decodes_issued_answer(kind):
    from fyralis.providers.message_wire import parse, schema
    from fyralis.semantic_loop.types import HumanReplyTarget

    message = "Use the amended plan."
    target = HumanReplyTarget(
        kind=kind,
        record_id="issued-record",
        version=2,
        question_key="awaiting-input",
        question="Which plan should we use?",
        basis_digest="a" * 64,
    )
    request = turn(message).model_copy(
        update={
            "question_work_available": True,
            "question_reply_target": target,
            "question_work_id": target.record_id if kind == "work" else None,
        }
    )
    prompt = ProductAskCliProvider(CodexCliConfig()).render_prompt(request)
    payload, _ = json.JSONDecoder().raw_decode(prompt.split("QUESTION_RECORDS_JSON\n")[1])
    assert payload["reply_target"] == {
        "kind": kind,
        "record_id": target.record_id,
        "question": target.question,
    }
    fields = schema(request)["properties"]
    if kind == "goal_pursuit":
        assert "work_decision_choice" not in fields
        reply = {"goal_reply": {"pursuit_id": "foreign-record", "passage": message}}
        with pytest.raises(SemanticModelProtocolError, match="target_not_issued"):
            parse(request, reply)
        reply["goal_reply"]["pursuit_id"] = target.record_id
        assert parse(request, reply).goal_reply.pursuit_id == target.record_id
    else:
        assert "goal_reply" not in fields
        reply = {"work_control": "reply", "work_decision_choice": "revise", "work_passage": message}
        result = parse(request, reply)
        assert result.work_id == target.record_id and result.work_decision_choice == "revise"


def test_workflow_semantic_control_binds_native_metadata_and_rejects_stale_or_copied_versions():
    from fyralis.providers.message_wire import model_context, parse, schema
    from fyralis.semantic_loop.types import WorkflowControlBinding

    message = "Revise this case to use accepted quantity."
    binding = WorkflowControlBinding(
        authoring_id="workflow:issued-native",
        expected_revision=2,
        target_digest="a" * 64,
        description="A reviewed quantity reconciliation case",
    )
    request = turn(message).model_copy(update={"question_workflow_controls": (binding,)})
    control = schema(request)["properties"]["workflow_control"]["anyOf"][1]
    assert set(control["properties"]) == {"operation", "passage"}
    wire = {"workflow_control": {"operation": "revise_case", "passage": message}}
    result = parse(request, wire)
    assert result.workflow_control.authoring_id == binding.authoring_id
    assert result.workflow_control.expected_revision == 2
    assert result.workflow_control.target_digest == "a" * 64
    with pytest.raises(ValueError, match="issued_binding"):
        parse(request, {"workflow_control": {**wire["workflow_control"], "expected_revision": 1}})
    with pytest.raises(SemanticModelProtocolError, match="not_verbatim"):
        parse(
            request,
            {"workflow_control": {**wire["workflow_control"], "passage": "Historical instruction"}},
        )

    second = binding.model_copy(update={"authoring_id": "workflow:other"})
    multiple = request.model_copy(update={"question_workflow_controls": (binding, second)})
    choices = model_context(multiple)["workflow_control_choices"]
    choice = choices[0]["choice"]
    selected = {"workflow_control": {**wire["workflow_control"], "binding": choice}}
    assert parse(multiple, selected).workflow_control.authoring_id == binding.authoring_id
    changed_snapshot = multiple.context.snapshot.model_copy(
        update={"access_scope_digest": "f" * 64}
    )
    changed = multiple.model_copy(
        update={"context": multiple.context.model_copy(update={"snapshot": changed_snapshot})}
    )
    with pytest.raises(ValueError, match="not_issued"):
        parse(changed, selected)
    with pytest.raises(ValueError, match="not_available"):
        parse(turn(message), wire)


def test_workflow_choices_come_from_current_authorized_frames_not_client_metadata():
    from types import SimpleNamespace

    from fyralis.app.workflow_authoring import WorkflowAuthoringService

    owned, explicit, denied = ("workflow:" + key * 32 for key in ("a", "b", "c"))
    frames = {
        aid: SimpleNamespace(
            authoring_id=aid,
            revision=7,
            review_digest="d" * 64,
            phase="review",
            question="Which quantity?",
            draft=None,
            command=SimpleNamespace(command_id=aid + ":ask", outcome="Reconcile quantities"),
        )
        for aid in (owned, explicit, denied)
    }

    class Store:
        def read(self, principal, aid):
            return frames[aid]

    class Requests:
        def read(self, principal, command):
            return {"message_receipt": {"workflow": {"authoring_id": owned}}}

    service = object.__new__(WorkflowAuthoringService)
    service.store = Store()
    service.runtime = SimpleNamespace(answering=SimpleNamespace(product_requests=Requests()))
    authorized = []

    def authorize(principal, frame):
        authorized.append(frame.authoring_id)
        if frame.authoring_id == denied:
            raise PermissionError("Access withdrawn")

    service._authorize = authorize
    text = f'{owned} {explicit} {denied} "revision":1,"target_digest":"forged"'
    controls = service.authorized_controls(None, text)
    assert tuple(b.authoring_id for b in controls) == (owned,)
    assert controls[0].expected_revision == 7 and controls[0].target_digest == "d" * 64
    # A current explicit reference is allowed only after the same native access
    # check, while unowned quoted context alone cannot issue it.
    controls = service.authorized_controls(None, text, f"Revise {explicit} and {denied}.")
    assert {b.authoring_id for b in controls} == {owned, explicit}
    assert denied in authorized


def test_current_goal_decision_options_and_scope_are_host_owned():
    from fyralis.providers import goal_next_wire
    from fyralis.semantic_loop import GoalNextDecisionAuthority
    from tests.providers.test_goal_next_answer import raw
    from tests.providers.test_goal_next_answer import request as next_request

    request = next_request().model_copy(update={"max_input_characters": 100_000})
    request = request.model_copy(
        update={
            "goal_next_context": request.goal_next_context.model_copy(
                update={
                    "decision_authorities": (
                        GoalNextDecisionAuthority(
                            authority_binding_id="authority:issued",
                            version=3,
                            required_scope="approval",
                        ),
                    ),
                }
            )
        }
    )
    schema = goal_next_wire.schema(request, ["e1"], ["object-1"])
    question = schema["properties"]["recommendation"]["anyOf"][0]
    option = question["properties"]["decision_request"]["anyOf"][0]["properties"]["options"][
        "items"
    ]
    assert set(option["properties"]) == {"description"}
    details = raw("question")["calls"][0]["goal_next"]
    item = details["recommendation"]
    item.pop("reviewed_investigation_ids")
    item.update(
        purpose="owner_choice",
        decision_request={
            "authority_binding_id": "authority:issued",
            "options": [
                {"description": "Wait for confirmation."},
                {"description": "Seek a scoped alternative."},
            ],
            "constraints": [],
        },
    )
    evidence = {"e1": request.context.visible_evidence[0].handle}
    objects = {"object-1": request.context.resolved_objects[0].handle}
    parsed = goal_next_wire.parse(request, details, evidence=evidence, objects=objects)
    decision = parsed.recommendation.decision_request
    assert decision.required_scope == "approval"
    assert tuple(option.option_id for option in decision.options) == ("option-1", "option-2")
    with pytest.raises(ValueError, match="host_owned"):
        goal_next_wire.parse(
            request,
            {
                **details,
                "recommendation": {
                    **item,
                    "reviewed_investigation_ids": [],
                },
            },
            evidence=evidence,
            objects=objects,
        )
    with pytest.raises(ValueError, match="host_owned"):
        goal_next_wire.parse(
            request,
            {
                **details,
                "recommendation": {
                    **item,
                    "decision_request": {**item["decision_request"], "required_scope": "approval"},
                },
            },
            evidence=evidence,
            objects=objects,
        )
    with pytest.raises(ValueError, match="host_owned"):
        goal_next_wire.parse(
            request,
            {
                **details,
                "recommendation": {
                    **item,
                    "decision_request": {
                        **item["decision_request"],
                        "options": [
                            {"option_id": "copied", "description": "Wait."},
                        ],
                    },
                },
            },
            evidence=evidence,
            objects=objects,
        )


def test_current_answer_uses_one_basis_and_rejects_superseded_parallel_fields():
    from fyralis.providers.answer_wire import compile_segment

    request = overflow_turn()
    source = request.context.visible_evidence[0].handle
    evidence = {source.token: source}
    compiled = compile_segment(
        request,
        {
            "text": "The small subject remains pending.",
            "factual": True,
            "basis": ["version-small", "version-small", source.token],
        },
        evidence,
    )
    assert compiled["state_entry_version_ids"] == ["version-small"]
    assert compiled["citation_handles"] == [source.token]
    with pytest.raises(ValueError, match="requires_text_factual_basis"):
        compile_segment(
            request,
            {
                "text": "Pending.",
                "factual": True,
                "basis": [source.token],
                "citation_handles": [source.token],
            },
            evidence,
        )
    with pytest.raises(ValueError):
        compile_segment(
            request,
            {"text": "Pending.", "factual": True, "basis": ["unissued-other-snapshot"]},
            evidence,
        )


def test_current_next_state_support_does_not_require_model_to_classify_capability_storage():
    from fyralis.providers import goal_next_wire
    from fyralis.semantic_loop.object_states import CapabilityAssessment
    from tests.providers.test_goal_next_answer import raw
    from tests.providers.test_goal_next_answer import request as next_request

    request = next_request().model_copy(update={"max_input_characters": 100_000})
    support = request.context.visible_evidence[0].handle
    entry = ObjectLocalStateEntryContext(
        entry=ObjectLocalStateEntryHandle(token="support-row"),
        entry_version_id="state:issued",
        dimension="What is established?",
        statement="An application is prepared.",
        supporting_evidence_handles=(support,),
        support_evidence_count=1,
    )
    capability = entry.model_copy(
        update={
            "entry": ObjectLocalStateEntryHandle(token="capability-row"),
            "entry_version_id": "capability:issued",
            "formation_mode": "synthesized",
            "learning_receipt_digest": "a" * 64,
            "capability": CapabilityAssessment(strength="moderate", confidence="high"),
        }
    )
    request = request.model_copy(
        update={
            "object_local_states": (
                ObjectLocalStateContext(
                    object_handle=request.context.resolved_objects[0].handle,
                    entries=(entry, capability),
                ),
            )
        }
    )
    schema = goal_next_wire.schema(request, ["e1"], ["object-1"])
    action = schema["properties"]["recommendation"]["anyOf"][1]["properties"]
    assert "state_support" in action
    assert not {"state_entry_version_ids", "capability_entry_version_ids"} & action.keys()
    details = raw("action")["calls"][0]["goal_next"]
    item = details["recommendation"]
    item.pop("state_entry_version_ids")
    item.pop("capability_entry_version_ids")
    item["state_support"] = ["state:issued", "capability:issued", "state:issued"]
    evidence = {"e1": support}
    objects = {"object-1": request.context.resolved_objects[0].handle}
    parsed = goal_next_wire.parse(request, details, evidence=evidence, objects=objects)
    assert parsed.recommendation.state_entry_version_ids == ("state:issued",)
    assert parsed.recommendation.capability_entry_version_ids == ("capability:issued",)
    with pytest.raises(ValueError, match="host_owned"):
        goal_next_wire.parse(
            request,
            {
                **details,
                "recommendation": {
                    **item,
                    "capability_entry_version_ids": [],
                },
            },
            evidence=evidence,
            objects=objects,
        )
    with pytest.raises(ValueError, match="not_issued"):
        goal_next_wire.parse(
            request,
            {
                **details,
                "recommendation": {
                    **item,
                    "state_support": ["other-snapshot-state"],
                },
            },
            evidence=evidence,
            objects=objects,
        )


def test_current_gap_binds_review_coverage_and_rejects_copied_delivery_ids():
    from fyralis.providers import goal_gap_wire
    from tests.providers.test_goal_gap_answer import metadata
    from tests.providers.test_goal_gap_answer import request as gap_request

    request = gap_request().model_copy(update={"max_input_characters": 100_000})
    wire = metadata()
    wire["conditions"][0].pop("interventions")
    wire["supporting_inquiries"][0].pop("reviewed_investigation_ids")
    evidence = {"e1": request.context.visible_evidence[0].handle}
    objects = {"object-1": request.context.resolved_objects[0].handle}
    result, rejection = goal_gap_wire.parse(
        request,
        wire,
        evidence=evidence,
        objects=objects,
        strict=True,
    )
    assert rejection is None and result.supporting_inquiries[0].reviewed_investigation_ids == ()
    wire["supporting_inquiries"][0]["reviewed_investigation_ids"] = []
    with pytest.raises(ValueError, match="host_owned"):
        goal_gap_wire.parse(request, wire, evidence=evidence, objects=objects, strict=True)


@pytest.mark.parametrize("protocol", ["capability-calls-v38", "capability-calls-v56"])
@pytest.mark.parametrize("projected", [False, True])
def test_current_goal_instructions_and_schema_use_the_same_support_fields(protocol, projected):
    from fyralis.providers import goal_next_wire
    from tests.providers.test_goal_next_answer import request as next_request

    request = next_request().model_copy(
        update={
            "max_input_characters": 100_000,
            "protocol_version": protocol,
        }
    )
    if projected:
        request = request.model_copy(
            update={"instructions": "Host structured Goal grounding: v1.\n" + request.instructions}
        )
    text = goal_next_wire.guidance(request)
    assert "state_support" in text and "basis" in text
    assert "citation_handle" not in text
    assert "state_entry_version_ids" not in text
    assert "capability_entry_version_id" not in text
    assert "grants no execution authority" in text
    schema = goal_next_wire.schema(request, ["e1"], ["object-1"])
    action = schema["properties"]["recommendation"]["anyOf"][1]["properties"]
    assert "state_support" in action
    assert "state_entry_version_ids" not in action
