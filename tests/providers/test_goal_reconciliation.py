"""Goal sibling admission must preserve independent State and frozen native review."""

import copy
import json

import jsonschema
import pytest

from fyralis.foundation import HandleKind, RunHandle
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_cli import (
    _belief_reconciliation_output_schema,
    _parse_belief_reconciliation_response,
)
from fyralis.providers.identity_batch import joint_identity_schema
from fyralis.providers.identity_wire import ReconciliationDelta
from fyralis.providers.state_review_session import StateReviewSession
from fyralis.semantic_loop import question_review
from fyralis.semantic_loop.belief_reconciliation import compile_reconciliation
from fyralis.semantic_loop.goals import GoalContext, GoalHandle, GoalUpdateCall
from fyralis.semantic_loop.types import SemanticToolName
from tests.support.providers_belief_reconciliation import ALICE, ATLAS, EVIDENCE, _request


def request(*, existing=False):
    base = _request()
    return base.model_copy(
        update={
            "allowed_tools": (*base.allowed_tools, SemanticToolName.UPDATE_GOAL),
            "goal_catalog_complete": True,
            "goals": (
                GoalContext(
                    handle=GoalHandle(token="goal-existing"),
                    owner=ALICE,
                    desired_state="Launch Atlas by September 30.",
                    grounded_objects=(ATLAS,),
                    basis_evidence=(EVIDENCE,),
                    version=1,
                ),
            )
            if existing
            else (),
        }
    )


def update():
    return {
        "operation": "add",
        "goal": None,
        "owner": ALICE.token,
        "desired_state": "Launch Atlas by September 30.",
        "standing": "declared",
        "grounded_objects": [ATLAS.token],
        "basis_evidence": [EVIDENCE.token],
        "inherit_prior_support": False,
        "close_reason": None,
        "reason": "Alice explicitly declares this pursuit.",
    }


def envelope(*, goal=None, state=False):
    return {
        "response": {
            "kind": "finalize",
            "objects": [
                {
                    "object": ATLAS.token,
                    "beliefs": [
                        {
                            "belief": "belief-1",
                            "decision": "current",
                            "stable_question": None,
                            "current_answer": "Atlas is blocked.",
                            "inherit_prior_support": False,
                            "admission_path": "existing_consequence",
                            "consequence": "Launch readiness.",
                            "basis_evidence_handles": [EVIDENCE.token],
                        }
                    ],
                    "remove": [],
                }
            ]
            if state
            else [],
            "open_investigations": [],
            "investigation_decisions": [],
            "goal_assessments": [
                {
                    "evidence": EVIDENCE.token,
                    "disposition": "none" if goal == [] else "update",
                    "existing_goal": None,
                    "reason": "Alice is pursuing the source-supported Atlas launch outcome."
                    if goal != []
                    else "The source describes completed routine work, not a continuing pursuit.",
                }
            ],
            "goal_updates": [update()] if goal is None else goal,
            "no_change_evidence_handles": [],
        }
    }


def parsed(req, payload):
    return _parse_belief_reconciliation_response(req, json.dumps(payload).encode())


def test_direct_goal_update_needs_no_per_source_assessment():
    req = request()
    payload = envelope()
    payload["response"].pop("goal_assessments")
    payload["response"].pop("no_change_evidence_handles")
    payload["identity_batch"] = None
    schema = question_review.direct_schema(
        joint_identity_schema(_belief_reconciliation_output_schema(req)), req
    )
    jsonschema.validate(payload, schema)
    result = compile_reconciliation(req, parsed(req, {"response": payload["response"]}))
    assert result.goal_rejection is None
    assert any(call.tool == "update_goal" for call in result.calls)


def test_goal_compiler_accepts_issued_search_basis_without_trigger():
    req = request()
    search = RunHandle(kind=HandleKind.EVIDENCE, token="h_search")
    req = req.model_copy(
        update={
            "evidence": (
                *req.evidence,
                req.evidence[0].model_copy(update={"handle": search}),
            )
        }
    )
    payload = envelope()
    payload["response"].pop("goal_assessments")
    payload["response"]["goal_updates"][0]["basis_evidence"] = [search.token]
    result = compile_reconciliation(req, parsed(req, payload))
    assert result.goal_rejection is None
    goal = next(call for call in result.calls if isinstance(call, GoalUpdateCall))
    assert goal.basis_evidence == (search,)


@pytest.mark.parametrize("standing", ("declared", "inferred"))
def test_goal_only_compiles_without_no_change_and_accounts_trigger(standing):
    req = request()
    payload = envelope()
    payload["response"]["goal_updates"][0]["standing"] = standing
    jsonschema.validate(payload, _belief_reconciliation_output_schema(req))
    response = compile_reconciliation(req, parsed(req, payload))
    assert len(response.calls) == 1
    assert isinstance(response.calls[0], GoalUpdateCall)
    assert response.calls[0].standing == standing
    assert response.goal_rejection is None


@pytest.mark.parametrize("bad", ["not-an-array", [None], [{"operation": "invent"}]])
@pytest.mark.parametrize("state", [False, True])
def test_malformed_goal_is_scoped_rejection_and_preserves_state(bad, state):
    req = request()
    response = compile_reconciliation(req, parsed(req, envelope(goal=bad, state=state)))
    assert response.goal_rejection.error_code == "goal_proposal_invalid"
    assert len(response.calls) == int(state)
    if state:
        assert response.calls[0].tool == "update_object_state"
    else:
        assert response.calls == ()  # Rejected interpretation is never successful no-change.


@pytest.mark.parametrize("field", ["owner", "basis_evidence", "grounded_objects", "goal"])
def test_unissued_goal_references_reject_whole_goal_group(field):
    req = request()
    item = update()
    item[field] = "unissued" if field in {"owner", "goal"} else ["unissued"]
    response = compile_reconciliation(req, parsed(req, envelope(goal=[update(), item], state=True)))
    assert response.goal_rejection is not None
    assert [call.tool for call in response.calls] == ["update_object_state"]


def test_missing_enabled_goal_branch_is_rejection_but_legacy_stays_unchanged():
    payload = envelope(state=True)
    del payload["response"]["goal_updates"]
    assert parsed(request(), payload).goal_rejection is not None
    old = _request()
    payload["response"].pop("goal_assessments")
    assert parsed(old, payload).goal_rejection is None
    final = _belief_reconciliation_output_schema(old)["properties"]["response"]["anyOf"][-1]
    assert "goal_updates" not in final["properties"]


def test_goal_context_rendering_hides_versions_and_preserves_read_meaning():
    req = request(existing=True)
    provider = CodexCliProvider(CodexCliConfig())
    payload = provider.render_belief_reconciliation_payload(req)
    assert payload["goal_contract_version"] == "goal-v2"
    assert payload["goals"][0]["handle"] == "goal-existing"
    assert "version" not in payload["goals"][0]
    assert "customer commitment" in provider.render_belief_reconciliation_prompt(req)


def test_consolidated_goal_orientation_issues_the_surviving_handle():
    req = request(existing=True)
    survivor = req.goals[0]
    old = survivor.model_copy(
        update={
            "handle": GoalHandle(token="old-goal"),
            "status": "closed",
            "close_reason": "superseded",
            "superseded_by": survivor.handle,
        }
    )
    payload = CodexCliProvider(CodexCliConfig()).render_belief_reconciliation_payload(
        req.model_copy(update={"goals": (old, survivor)})
    )
    assert payload["goals"][0]["superseded_by"] == payload["goals"][1]["handle"]
    assert "superseded_by" not in payload["goals"][1]


def test_native_dynamic_goal_schema_requires_final_issued_membership():
    req = request(existing=True)
    dynamic_evidence = RunHandle(kind=HandleKind.EVIDENCE, token="h_e2")
    req = req.model_copy(
        update={
            "evidence": (req.evidence[0].model_copy(update={"handle": dynamic_evidence}),),
            "trigger_evidence_handles": (dynamic_evidence,),
        }
    )
    item = update()
    item.update(
        operation="revise",
        owner=None,
        goal="newly-issued-goal",
        grounded_objects=[],
        basis_evidence=[dynamic_evidence.token],
    )
    payload = envelope(goal=[item])
    payload["response"]["goal_assessments"][0]["evidence"] = dynamic_evidence.token
    jsonschema.validate(payload, _belief_reconciliation_output_schema(req, dynamic_identity=True))
    assert parsed(req, payload).goal_rejection is not None
    expanded = req.model_copy(
        update={
            "goals": (
                req.goals[0].model_copy(update={"handle": GoalHandle(token="newly-issued-goal")}),
            )
        }
    )
    assert parsed(expanded, payload).goal_rejection is None


@pytest.mark.parametrize("standing", ("declared", "inferred"))
def test_frozen_state_draft_preserves_goal_and_rejects_terminal_regeneration(standing):
    req = request()
    payload = envelope(state=True)
    payload["response"]["goal_updates"][0]["standing"] = standing
    session = StateReviewSession(lambda: req, ordinary=True)
    packet = session.stage(payload)
    if not packet["settled"]:
        packet = session.amend(
            {
                "digest": packet["draft_digest"],
            }
        )
    terminal = session.finalize({"result": {"reviewed_draft": packet["draft_digest"]}})
    assert terminal["response"]["goal_updates"] == payload["response"]["goal_updates"]
    assert terminal["response"]["goal_assessments"] == payload["response"]["goal_assessments"]
    altered = copy.deepcopy(payload)
    altered["response"]["goal_updates"][0]["desired_state"] = "Different pursuit."
    with pytest.raises(ValueError, match="draft already exists"):
        session.finalize({"result": altered})


def test_goal_delta_is_keyed_and_does_not_repeat_unchanged_catalog():
    delivery = ReconciliationDelta({"goals": [{"handle": "g1", "desired_state": "Original"}]})
    assert delivery.update({"goals": [{"handle": "g1", "desired_state": "Revised"}]}) == {
        "goals": {"remove": [], "upsert": [{"handle": "g1", "desired_state": "Revised"}]},
    }


def test_executable_goal_wins_redundant_no_change_accounting():
    req = request()
    payload = envelope()
    payload["response"]["no_change_evidence_handles"] = [EVIDENCE.token]
    response = compile_reconciliation(req, parsed(req, payload))
    assert [call.tool for call in response.calls] == ["update_goal"]


def test_flat_transport_preserves_valid_state_when_goal_shape_is_invalid():
    from fyralis.providers.codex_cli import _parse_transport_response, _strict_output_schema
    from fyralis.semantic_loop.types import RunCapability
    from tests.support.providers_native_belief_search import native_turn

    turn = native_turn()
    turn = turn.model_copy(
        update={
            "capabilities": turn.capabilities | {RunCapability.GOAL},
            "allowed_tools": (*turn.allowed_tools, SemanticToolName.UPDATE_GOAL),
        }
    )
    good = update()
    good.update(
        tool="update_goal",
        owner="h_object_1",
        grounded_objects=["h_object_1"],
        basis_evidence=["h_trigger"],
    )
    jsonschema.validate({"calls": [good]}, _strict_output_schema(turn))
    assert _parse_transport_response(turn, json.dumps({"calls": [good]}).encode()).calls
    bad = dict(good, basis_evidence=["unissued"])
    response = _parse_transport_response(turn, json.dumps({"calls": [bad]}).encode())
    assert response.calls == ()
    assert response.goal_rejection is not None


def test_joint_schema_permits_only_local_object_references_before_canonical_binding(monkeypatch):
    from types import SimpleNamespace as NS

    import fyralis.retrieval
    import fyralis.semantic_loop.belief_reconciliation as reconciliation
    from fyralis.providers.identity_batch import joint_identity_schema

    req = request()
    item = update()
    item.update(owner="S1/N1", grounded_objects=["S1/N1"], basis_evidence=["h_e2"])
    payload = envelope(goal=[item])
    payload["identity_batch"] = None
    payload["response"]["goal_assessments"][0]["evidence"] = "h_e2"
    schema = joint_identity_schema(_belief_reconciliation_output_schema(req, dynamic_identity=True))
    jsonschema.validate(payload, schema)
    monkeypatch.setattr(reconciliation, "reconciliation_request", lambda turn: NS(objects=[]))
    monkeypatch.setattr(fyralis.retrieval, "make_run_handle", lambda *args: NS(token="h_new"))
    result = json.loads(
        reconciliation.resolve_initial_state(
            payload,
            {"local_to_object_ids": {"S1": {"N1": "id"}}},
            NS(context=NS(tenant_id="t", snapshot="s")),
        )
    )
    mapped = result["response"]["goal_updates"][0]
    assert mapped["owner"] == "h_new"
    assert mapped["grounded_objects"] == ["h_new"]
    assert mapped["basis_evidence"] == ["h_e2"]
    assert mapped["goal"] is None


def test_canonical_staging_schema_requires_identity_to_be_applied_first():
    from fyralis.providers.identity_batch import joint_identity_schema

    schema = joint_identity_schema(
        _belief_reconciliation_output_schema(request(), dynamic_identity=True),
        allow_terminal_identity=False,
    )

    assert schema["properties"]["identity_batch"] == {"type": "null"}
    assert not {
        "IdentityMention",
        "IdentityModelOutput",
        "IdentityModelProposal",
        "IdentitySourceDecisions",
        "IdentitySupport",
        "ObjectKind",
    } & set(schema.get("$defs", {}))

    payload = envelope()
    payload["identity_batch"] = None
    payload["response"]["goal_assessments"][0]["evidence"] = "h_e2"
    payload["response"]["goal_updates"][0].update(
        owner="h_alice",
        grounded_objects=["h_atlas"],
        basis_evidence=["h_e2"],
    )
    jsonschema.validate(payload, schema)
    payload["identity_batch"] = {"sources": [], "finish": True}
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(payload, schema)


def test_bare_native_body_gets_actionable_envelope_error_without_alias():
    session = StateReviewSession(lambda: request(), ordinary=True)
    with pytest.raises(ValueError, match=r"requires.*response.*submission"):
        session.stage(envelope()["response"])


def test_shared_goal_review_stages_after_identity_exposes_existing_goal(monkeypatch):
    import subprocess
    from pathlib import Path

    from fyralis.semantic_loop.types import RunCapability
    from tests.support.providers_native_belief_search import native_turn

    turn = native_turn()
    turn = turn.model_copy(
        update={
            "capabilities": turn.capabilities | {RunCapability.GOAL},
            "allowed_tools": (*turn.allowed_tools, SemanticToolName.UPDATE_GOAL),
        }
    )
    current = [turn]
    prompts = []
    terminal = {
        "identity_batch": None,
        "response": {
            "kind": "finalize",
            "objects": [],
            "open_investigations": [],
            "investigation_decisions": [],
            "goal_updates": [],
        },
    }

    from contextlib import contextmanager

    callbacks = {}

    @contextmanager
    def search_runner(*args, **kwargs):
        callbacks.update(kwargs)
        yield runner

    def runner(command, prompt, workspace, timeout, environment=None, abort=None):
        prompts.append(prompt)
        assert "STAGING SUBMISSION SCHEMA" in prompt
        staged_schema = prompt.rsplit("\nSTAGING SUBMISSION SCHEMA\n", 1)[1]
        assert staged_schema == json.dumps(json.loads(staged_schema), separators=(",", ":"))
        assert "source_reviews" not in json.loads(staged_schema)["properties"]
        jsonschema.validate(terminal, json.loads(staged_schema))
        callbacks["identity_batch_tools"]["apply"](None)
        packet = callbacks["state_review_tools"]["stage"](terminal)
        assert packet["settled"]
        value = {"result": {"done": True}}
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        jsonschema.validate(value, schema)
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(value))
        return subprocess.CompletedProcess(command, 0, "", "")

    def apply(_):
        current[0] = turn.model_copy(
            update={
                "goals": (
                    GoalContext(
                        handle=GoalHandle(token="newly-exposed-goal"),
                        owner=turn.object_state_target_handles[0],
                        desired_state="Launch Atlas.",
                        grounded_objects=turn.object_state_target_handles,
                        basis_evidence=turn.model_evidence_handles,
                        version=1,
                    ),
                )
            }
        )
        return {"state_ready": True}

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=runner)
    monkeypatch.setattr(provider, "_search_runner", search_runner)
    output = provider.reconcile_identity_batch(
        turn, [], lambda _: None, apply, lambda _: {}, lambda: current[0]
    )
    assert len(prompts) == 1
    assert current[0].goals[0].handle.token == "newly-exposed-goal"
    assert output.goal_rejection is None


@pytest.mark.parametrize("operation", ["close", "reopen"])
def test_lifecycle_preserves_grounding_by_omission_and_rejects_redeclaration(operation):
    req = request(existing=True)
    item = update()
    item.update(
        operation=operation,
        goal=req.goals[0].handle.token,
        owner=None,
        desired_state=None,
        grounded_objects=[],
        inherit_prior_support=True,
        close_reason="achieved" if operation == "close" else None,
    )
    valid = parsed(req, envelope(goal=[item]))
    assert valid.goal_rejection is None
    assert compile_reconciliation(req, valid).calls[0].operation == operation
    item["grounded_objects"] = [ATLAS.token]
    rejected = compile_reconciliation(req, parsed(req, envelope(goal=[item], state=True)))
    assert rejected.goal_rejection is not None
    assert [call.tool for call in rejected.calls] == ["update_object_state"]


@pytest.mark.parametrize("shared", [False, True])
@pytest.mark.parametrize("maximum", [0, 1])
def test_staging_rejects_excess_investigations_without_freezing_state(shared, maximum):
    req = request()
    req = req.model_copy(
        update={
            "allowed_tools": (*req.allowed_tools, SemanticToolName.OPEN_INVESTIGATION)
            if maximum
            else req.allowed_tools,
            "max_new_investigations_per_run": maximum,
        }
    )
    session = StateReviewSession(lambda: req, ordinary=not shared)
    payload = envelope()
    if maximum:
        payload["response"]["investigation_assessment"] = {
            "disposition": "open",
            "reason": "The fixture proposes a new inquiry.",
            "covered_investigation": None,
        }
    payload["response"]["open_investigations"] = [{}] * (maximum + 1)
    rejected = session.stage(payload)
    assert not rejected["settled"]
    assert f"at most {maximum} items" in str(rejected["admission_errors"])
    assert "repair_digest" in rejected
    assert not session._core.has_draft


def test_ordinary_goal_lookup_is_read_only_issued_and_exclusive():
    from fyralis.semantic_loop import GoalLookupCall, SemanticTurnResponse

    req = request(existing=True)
    req = req.model_copy(
        update={"allowed_tools": (*req.allowed_tools, SemanticToolName.LOOKUP_GOALS)}
    )
    query = {"owner": ALICE.token, "objects": [], "goal": None, "cursor": None, "limit": 16}
    payload = {"response": {"kind": "lookup_goals", "query": query}}
    jsonschema.validate(payload, _belief_reconciliation_output_schema(req))
    result = compile_reconciliation(req, parsed(req, payload))
    assert result.calls == (GoalLookupCall(owner=ALICE),)
    assert not result.goal_rejection
    query.update(owner=None, goal="goal-existing")
    assert compile_reconciliation(req, parsed(req, payload)).calls[0].goal == req.goals[0].handle
    query["goal"] = "unissued-goal-id"
    with pytest.raises(ValueError, match="use a currently issued Goal handle"):
        parsed(req, payload)
    with pytest.raises(ValueError, match="only call"):
        SemanticTurnResponse(calls=(GoalLookupCall(owner=ALICE), GoalLookupCall(owner=ALICE)))
    with pytest.raises(ValueError, match="cannot mix"):
        GoalLookupCall(owner=ALICE, goal=req.goals[0].handle)


def test_native_goal_lookup_never_becomes_terminal_submission():
    from fyralis.semantic_loop import INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION

    req = request().model_copy(
        update={"protocol_version": INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION}
    )
    with pytest.raises(ValueError, match="cannot be a terminal"):
        parsed(req, {"response": {"kind": "lookup_goals", "query": {}}})


@pytest.mark.parametrize("shared", [False, True])
def test_native_lookup_binds_token_arguments_before_host_callback(monkeypatch, shared):
    from contextlib import contextmanager

    from fyralis.semantic_loop import GoalLookupCall, reconciliation_request
    from tests.support.providers_native_belief_search import native_turn

    turn = native_turn()
    issued = reconciliation_request(turn).object_catalog[0].object
    provider = CodexCliProvider(CodexCliConfig())
    received = []

    def host(payload):
        received.append(GoalLookupCall.model_validate_json(json.dumps(payload)))
        return {"complete": True}

    @contextmanager
    def runner(*args, **kwargs):
        callback = kwargs["lookup_goals"]
        assert callback(
            {"owner": issued.token, "objects": [], "goal": None, "cursor": None, "limit": 16}
        ) == {"complete": True}
        # The live native client naturally omits null and default lookup fields.
        assert callback({"owner": issued.token, "limit": 32}) == {"complete": True}
        with pytest.raises(ValueError, match="use a currently issued Object handle"):
            callback(
                {"owner": "unissued", "objects": [], "goal": None, "cursor": None, "limit": 16}
            )
        with pytest.raises(ValueError, match="unknown fields"):
            callback({"owner": issued.token, "tenant": "other"})
        raise RuntimeError("stop after binding")
        yield  # pragma: no cover

    monkeypatch.setattr(provider, "_search_runner", runner)
    with pytest.raises(RuntimeError, match="stop after binding"):
        if shared:
            provider.reconcile_identity_batch(
                turn,
                [],
                lambda _: None,
                lambda _: {},
                lambda _: {},
                lambda: turn,
                lookup_goals=host,
            )
        else:
            provider.reconcile_beliefs_with_search(
                turn, lambda _: None, lambda: turn, lookup_goals=host
            )
    assert received == [GoalLookupCall(owner=issued), GoalLookupCall(owner=issued, limit=32)]


@pytest.mark.parametrize(
    "review",
    [
        None,
        [],
        [
            {
                "evidence": "unissued",
                "disposition": "none",
                "existing_goal": None,
                "reason": "No pursuit",
            }
        ],
    ],
)
@pytest.mark.parametrize("state", [False, True])
def test_missing_or_incomplete_pursuit_review_preserves_state_with_scoped_rejection(review, state):
    req = request()
    payload = envelope(goal=[], state=state)
    if review is None:
        del payload["response"]["goal_assessments"]
        if not state:
            payload["response"]["no_change_evidence_handles"] = [EVIDENCE.token]
    else:
        payload["response"]["goal_assessments"] = review
    result = compile_reconciliation(req, parsed(req, payload))
    if review is None:
        assert result.goal_rejection is None
    else:
        assert result.goal_rejection.error_code == "goal_assessment_invalid"
    assert [call.tool for call in result.calls] == (
        ["update_object_state"] if state else ["no_change"] if review is None else []
    )


def test_pursuit_assessment_distinguishes_existing_goal_from_unchanged_state():
    req = request(existing=True)
    payload = envelope(goal=[])
    row = payload["response"]["goal_assessments"][0]
    row.update(
        disposition="covered",
        existing_goal="goal-existing",
        reason="Issued Goal already represents Alice's launch pursuit.",
    )
    assert parsed(req, payload).goal_rejection is None
    row["existing_goal"] = "belief-1"
    assert parsed(req, payload).goal_rejection.error_code == "goal_assessment_invalid"
    row.update(
        disposition="none", existing_goal=None, reason="This source reports only a completed task."
    )
    assert parsed(req, payload).goal_rejection is None


@pytest.mark.parametrize("disposition", ["none", "covered"])
def test_assessment_cannot_hide_a_goal_update_or_claim_missing_one(disposition):
    req = request(existing=True)
    payload = envelope()
    row = payload["response"]["goal_assessments"][0]
    row.update(
        disposition=disposition, existing_goal="goal-existing" if disposition == "covered" else None
    )
    assert parsed(req, payload).goal_rejection.error_code == "goal_assessment_invalid"
    payload = envelope(goal=[])
    payload["response"]["goal_assessments"][0]["disposition"] = "update"
    assert parsed(req, payload).goal_rejection.error_code == "goal_assessment_invalid"


def test_schema_requires_review_even_for_empty_goal_group():
    req = request()
    payload = envelope(goal=[])
    schema = _belief_reconciliation_output_schema(req)
    jsonschema.validate(payload, schema)
    del payload["response"]["goal_assessments"]
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(payload, schema)


def test_assessment_accepts_refreshed_handles_but_parser_requires_current_membership():
    req = request()
    fresh = RunHandle(kind=HandleKind.EVIDENCE, token="h_fresh")
    payload = envelope()
    payload["response"]["goal_updates"][0]["basis_evidence"] = [fresh.token]
    payload["response"]["goal_assessments"][0]["evidence"] = fresh.token
    from fyralis.providers.goal_wire import assessment_schema

    jsonschema.validate(
        payload["response"]["goal_assessments"], assessment_schema(req, dynamic=True)
    )
    assert parsed(req, payload).goal_rejection is not None
    expanded = req.model_copy(
        update={
            "evidence": (req.evidence[0].model_copy(update={"handle": fresh}),),
            "trigger_evidence_handles": (fresh,),
        }
    )
    assert parsed(expanded, payload).goal_rejection is None


def test_stage_does_not_duplicate_goal_grounding_policy():
    req = request().model_copy(
        update={
            "evidence": (
                request().evidence[0].model_copy(update={"bound_object_handles": (ALICE,)}),
            )
        }
    )
    session = StateReviewSession(lambda: req, ordinary=True)
    payload = envelope(state=True)
    packet = session.stage(payload)
    assert packet["settled"]
    final = session.finalize({"result": {"reviewed_draft": packet["draft_digest"]}})
    assert final["response"]["goal_updates"] == payload["response"]["goal_updates"]


def test_goal_and_investigation_rejections_share_one_local_amendment():
    req = request().model_copy(
        update={
            "allowed_tools": (*request().allowed_tools, SemanticToolName.OPEN_INVESTIGATION),
            "evidence": (
                request().evidence[0].model_copy(update={"bound_object_handles": (ALICE,)}),
            ),
        }
    )
    payload = envelope(state=True)
    payload["response"]["investigation_assessment"] = {
        "disposition": "covered_existing",
        "reason": "An inquiry may cover this.",
        "covered_investigation": "not_issued",
    }
    session = StateReviewSession(lambda: req, ordinary=True)
    original_state = copy.deepcopy(payload["response"]["objects"])

    rejected = session.stage(payload)
    assert not rejected["settled"]
    assert rejected["investigation_errors"][0]["unissued_activated_handle"] == "not_issued"
    assert ["response", "investigation_assessment"] in rejected["repair_paths"]
    settled = session.amend(
        {
            "repair_digest": rejected["repair_digest"],
            "replacements": [
                {
                    "path": ["response", "investigation_assessment"],
                    "value": {
                        "disposition": "none",
                        "reason": "No new inquiry is supported.",
                        "covered_investigation": None,
                    },
                },
            ],
        }
    )
    assert settled["settled"]
    final = session.finalize({"result": {"reviewed_draft": settled["draft_digest"]}})
    assert final["response"]["objects"] == original_state
    assert final["response"]["goal_updates"] == payload["response"]["goal_updates"]


def test_direct_state_belief_repair_changes_only_its_answer():
    req = request()
    payload = envelope(state=True)
    original_goal = copy.deepcopy(payload["response"]["goal_updates"])
    session = StateReviewSession(
        lambda: req,
        ordinary=True,
        validator=lambda p, _: (
            ("ambiguous_object[Atlas]",)
            if p["response"]["objects"][0]["beliefs"][0]["current_answer"] == "Atlas is blocked."
            else ()
        ),
    )
    rejected = session.stage(payload)
    assert not rejected["settled"]
    assert rejected["repair_paths"] == []
    settled = session.amend(
        {
            "repair_digest": rejected["repair_digest"],
            "replacements": [
                {
                    "path": ["response", "objects", 0, "beliefs", 0, "current_answer"],
                    "value": "Atlas is delayed.",
                }
            ],
        }
    )
    assert settled["settled"]
    final = session.finalize({"result": {"reviewed_draft": settled["draft_digest"]}})
    assert final["response"]["goal_updates"] == original_goal
    assert final["response"]["objects"][0]["beliefs"][0]["current_answer"] == "Atlas is delayed."


def test_goal_enabled_native_review_cannot_bypass_staging_even_without_updates():
    from fyralis.providers.state_review_session import terminal_schema

    req = request()
    payload = {"result": envelope(goal=[])}
    schema = terminal_schema(_belief_reconciliation_output_schema(req), require_review=True)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(payload, schema)
    jsonschema.validate({"result": {"done": True}}, schema)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({"result": {"reviewed_draft": "issued-digest"}}, schema)
    session = StateReviewSession(lambda: req, ordinary=True)
    with pytest.raises(ValueError, match="requires staging"):
        session.finalize(payload)
