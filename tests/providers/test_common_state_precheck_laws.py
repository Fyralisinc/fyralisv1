"""Common staging cannot acknowledge State rejected by its final parser/compiler."""

import copy
import json

import pytest

from fyralis.providers.codex_cli import (
    _belief_reconciliation_output_schema,
    _belief_reconciliation_payload,
    _parse_belief_reconciliation_response,
)
from fyralis.providers.evidence_navigation import EvidenceNavigation
from fyralis.providers.goal_participation_review import validate_proposal_sources
from fyralis.providers.identity_batch import joint_identity_schema
from fyralis.providers.state_review_session import StateReviewSession, compatible_submission_schema
from fyralis.semantic_loop import (
    RunCapability,
    SemanticToolName,
    question_review,
    reconciliation_request,
)
from fyralis.semantic_loop.belief_reconciliation import compile_reconciliation
from tests.providers.test_native_state_precheck_laws import law_case, validated_turn
from tests.support.draft_edit_choices import assess_fixture_support


def common_case(shared, provenance, fault):
    turn, payload, _, _, entry = law_case(
        scope="referenced_close_only" if fault == "write_scope" else "direct",
    )
    if provenance:
        turn = turn.model_copy(
            update={
                "capabilities": turn.capabilities | {RunCapability.GOAL},
                "allowed_tools": (*turn.allowed_tools, SemanticToolName.UPDATE_GOAL),
            }
        )
        turn = validated_turn(turn)
        payload["response"]["goal_updates"] = []
    row = payload["response"]["objects"][0]["beliefs"][0]
    if fault == "duplicate":
        payload["response"]["objects"][0]["beliefs"].append(copy.deepcopy(row))
    elif fault == "question":
        row["stable_question"] = "A different question?"
    for belief in payload["response"]["objects"][0]["beliefs"]:
        belief.pop("contextual_objects", None)
    request = reconciliation_request(turn, identity_pending=shared)
    historical = _belief_reconciliation_output_schema(request, dynamic_identity=shared)
    if shared:
        historical = joint_identity_schema(historical, selector_mode=True)
    schema = compatible_submission_schema(
        question_review.direct_schema(historical, request), historical
    )
    navigation = EvidenceNavigation(
        _belief_reconciliation_payload(request), lambda: _belief_reconciliation_payload(request)
    )

    def source_check(proposal, context):
        return navigation.validate(proposal) + validate_proposal_sources(
            context,
            proposal,
            navigation.delivered_originals,
        )

    session = StateReviewSession(
        lambda: request,
        ordinary=not shared,
        validator=source_check if provenance else None,
        schema=schema,
    )
    if not shared:
        payload.pop("identity_batch")
    return turn, request, session, payload, entry


@pytest.mark.parametrize("shared", [False, True], ids=["ordinary", "shared"])
@pytest.mark.parametrize("provenance", [False, True], ids=["validator-none", "provenance-only"])
@pytest.mark.parametrize("fault", ["duplicate", "question", "write_scope"])
def test_common_native_stage_rejects_final_state_fault_and_completes_explicit_correction(
    shared,
    provenance,
    fault,
):
    _, request, session, payload, entry = common_case(shared, provenance, fault)
    rejected = session.stage_issued(payload)
    assert not rejected["settled"], rejected
    targets = [
        row
        for row in rejected["edit_targets"]
        if row["kind"] == "fields" and row.get("belief") == entry.entry.token
    ]
    assert targets
    if fault == "duplicate":
        correction = {"removals": [targets[0]["target"]]}
    elif fault == "question":
        correction = {
            "updates": [{"target": targets[0]["target"], "fields": {"stable_question": None}}]
        }
    else:
        correction = {
            "updates": [
                {
                    "target": targets[0]["target"],
                    "fields": {
                        "decision": "unaffected",
                        "current_answer": None,
                        "inherit_prior_support": False,
                        "admission_path": None,
                        "consequence": None,
                        "basis_evidence_handles": [],
                    },
                }
            ]
        }
    accepted = session.amend_issued(correction)
    assert accepted["settled"], accepted
    final = session.finalize({"result": {"done": True}})
    parsed = _parse_belief_reconciliation_response(
        request,
        json.dumps({"response": final["response"]}).encode(),
    )
    compiled = compile_reconciliation(
        request.model_copy(update={"identity_pending": False}), parsed
    )
    call = compiled.calls[0]
    assert (call.keep if fault == "write_scope" else call.revise)[0].entry == entry.entry


@pytest.mark.parametrize(
    "shared,provenance,fault",
    [
        (False, False, "duplicate"),
        (False, True, "question"),
        (True, False, "write_scope"),
        (True, True, "duplicate"),
    ],
    ids=["ordinary-none", "ordinary-provenance", "shared-none", "shared-provenance"],
)
def test_actual_native_common_root_corrects_rejected_state_and_returns_canonical_output(
    shared,
    provenance,
    fault,
):
    import asyncio
    import subprocess
    from pathlib import Path

    from fyralis.providers import CodexCliConfig, CodexCliProvider
    from tests.support.native_mcp import client

    turn, request, _, payload, entry = common_case(shared, provenance, fault)
    calls = []

    def runner(command, prompt, workspace, timeout, environment, abort=None):
        async def interact():
            async with client(command, environment) as sdk:
                from jsonschema import validate

                tool = next(
                    t for t in (await sdk.list_tools()).tools if t.name == "stage_state_changes"
                )
                validate({"submission": payload}, tool.input_schema)
                rejected = (
                    await assess_fixture_support(
                        sdk,
                        await sdk.call_tool(
                            "stage_state_changes",
                            {
                                "submission": payload,
                            },
                        ),
                    )
                ).structured_content
                calls.append(copy.deepcopy(rejected))
                assert not rejected["settled"], rejected
                target = next(
                    row["target"]
                    for row in rejected["edit_targets"]
                    if row["kind"] == "fields" and row.get("belief") == entry.entry.token
                )
                if fault == "duplicate":
                    correction = {"removals": [target]}
                elif fault == "question":
                    correction = {
                        "updates": [{"target": target, "fields": {"stable_question": None}}]
                    }
                else:
                    correction = {
                        "updates": [
                            {
                                "target": target,
                                "fields": {
                                    "decision": "unaffected",
                                    "current_answer": None,
                                    "inherit_prior_support": False,
                                    "admission_path": None,
                                    "consequence": None,
                                    "basis_evidence_handles": [],
                                },
                            }
                        ]
                    }
                accepted = (
                    await assess_fixture_support(
                        sdk,
                        await sdk.call_tool(
                            "amend_state_changes",
                            {
                                "amendment": correction,
                            },
                        ),
                    )
                ).structured_content
                assert accepted["settled"], accepted
                return {"result": {"done": True}}

        Path(command[command.index("--output-last-message") + 1]).write_text(
            json.dumps(asyncio.run(interact())),
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=runner)
    if shared:
        output = provider.reconcile_identity_batch(
            turn,
            [],
            lambda _: None,
            lambda _: {"state_ready": True, "local_to_object_ids": {}},
            lambda _: {},
            lambda: turn,
        )
    else:
        output = provider.reconcile_beliefs_with_search(turn, lambda _: None, lambda: turn)
    assert len(calls) == 1
    if fault == "write_scope":
        assert output.objects[0].keep == (entry.entry,)
    else:
        assert output.objects[0].beliefs[0].belief == entry.entry
        assert output.objects[0].beliefs[0].statement == "New required answer."
    compiled = compile_reconciliation(
        request.model_copy(update={"identity_pending": False}), output
    )
    assert compiled.calls[0].tool == SemanticToolName.UPDATE_OBJECT_STATE
