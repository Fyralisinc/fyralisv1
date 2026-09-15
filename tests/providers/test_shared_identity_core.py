import asyncio
import json
import subprocess
from pathlib import Path

import httpx2
import jsonschema
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.providers import CodexCliConfig, CodexCliProtocolError, CodexCliProvider
from fyralis.semantic_loop import OBJECT_STATE_MEANING_GUIDANCE
from tests.providers.shared_identity_fixture import SharedFixture


def proposal(f):
    return {
        "proposals": [
            {
                "mention": {"text": "Project Lantern", "quote": f.context.trigger.text},
                "action": "create",
                "targets": [],
                "local_id": "N1",
                "name": "Project Lantern",
                "kind": "project",
                "support": [],
                "reason": "Explicit maintained recovery-engine project",
                "author_fallback": False,
            }
        ]
    }


def final(owner="h_created_1"):
    return {
        "response": {
            "kind": "finalize",
            "objects": [
                {
                    "object": owner,
                    "beliefs": [
                        {
                            "belief": None,
                            "decision": "current",
                            "stable_question": "What is the checkpoint milestone?",
                            "current_answer": (
                                "Project Lantern's cancellation-safe checkpoint "
                                "milestone is August 7."
                            ),
                            "inherit_prior_support": False,
                            "admission_path": "direct_durable",
                            "consequence": "Defines the project's delivery milestone.",
                            "basis_evidence_handles": ["h_trigger"],
                        }
                    ],
                    "remove": [],
                }
            ],
            "open_investigations": [],
            "investigation_decisions": [],
            "investigation_assessment": {
                "disposition": "none",
                "reason": "The project and milestone are explicit.",
                "covered_investigation": None,
            },
            "no_change_evidence_handles": [],
        }
    }


@pytest.mark.parametrize("fabricate", [False, True])
@pytest.mark.parametrize("lookup_enabled", [False, True])
def test_new_identity_in_same_session_and_final_reference_membership(fabricate, lookup_enabled):
    f = SharedFixture()

    def runner(command, prompt, workspace, timeout, environment):
        assert prompt.count(OBJECT_STATE_MEANING_GUIDANCE) == 1
        assert "apply_identity_decisions" in prompt
        assert "PARTIAL AMBIGUITY" in prompt
        assert "OBJECT ELIGIBILITY BEFORE CREATION" in prompt
        prefix = "mcp_servers.fyralis_search.url="
        url = json.loads(next(c[len(prefix) :] for c in command if c.startswith(prefix)))

        async def invoke():
            async with (
                httpx2.AsyncClient(
                    headers={"Authorization": f"Bearer {next(iter(environment.values()))}"}
                ) as client,
                streamable_http_client(url, http_client=client) as streams,
                ClientSession(*streams) as session,
            ):
                await session.initialize()
                listed = await session.list_tools()
                expected = {
                    "search_memory",
                    "apply_identity_decisions",
                    "stage_state_changes",
                    "amend_state_changes",
                }
                if lookup_enabled:
                    expected.add("lookup_objects")
                assert {t.name for t in listed.tools} == expected
                if lookup_enabled:
                    found = await session.call_tool("lookup_objects", {"names": ["Lantern"]})
                    assert found.structured_content["status"] == "checked"
                    bad_lookup = await session.call_tool(
                        "lookup_objects", {"names": ["Lantern"], "tenant": "another"}
                    )
                    assert bad_lookup.is_error
                bad = await session.call_tool(
                    "apply_identity_decisions", {"decisions": proposal(f), "tenant": "other"}
                )
                assert bad.is_error
                assert f.identity_calls == 0
                result = await session.call_tool(
                    "apply_identity_decisions", {"decisions": proposal(f)}
                )
                assert not result.is_error, result
                assert result.structured_content["status"] == "accepted", result
                row = result.structured_content["context_delta"]["objects"]["upsert"][0]
                assert row["object"] == "h_created_1"
                assert row["current_beliefs"] == []
                assert "beliefs" not in row
                again = await session.call_tool(
                    "apply_identity_decisions", {"decisions": proposal(f)}
                )
                assert again.structured_content["status"] == "accepted"
                assert again.structured_content["context_delta"] == {}
                assert "reconciliation_context" not in result.structured_content

        asyncio.run(invoke())
        response = final("h_fabricated" if fabricate else "h_created_1")
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        response = {"result": response}
        jsonschema.validate(response, schema)
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(response))
        return subprocess.CompletedProcess(command, 0, "", "")

    def lookup(names):
        assert names == ("Lantern",)
        return {"status": "checked", "new_candidates": []}

    kwargs = {"lookup_identity": lookup} if lookup_enabled else {}
    p = CodexCliProvider(CodexCliConfig(), tool_runner=runner)
    if fabricate:
        with pytest.raises(CodexCliProtocolError):
            p.reconcile_with_identity(
                f.turn, f.context, f.search, f.apply, lambda: f.turn, **kwargs
            )
    else:
        output = p.reconcile_with_identity(
            f.turn, f.context, f.search, f.apply, lambda: f.turn, **kwargs
        )
        result = f.compile(output)
        assert result.calls[0].add[0].statement.endswith("August 7.")
    assert len(f.turn.object_state_target_handles) == 1


def test_noop_identity_cannot_authorize_an_invented_final_object():
    f = SharedFixture()

    def runner(command, prompt, workspace, timeout, environment):
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(final()))
        return subprocess.CompletedProcess(command, 0, "", "")

    with pytest.raises(CodexCliProtocolError, match="issued-reference validation"):
        CodexCliProvider(CodexCliConfig(), tool_runner=runner).reconcile_with_identity(
            f.turn, f.context, f.search, f.apply, lambda: f.turn
        )


def test_source_found_by_search_can_establish_existing_identity():
    from fyralis.objects import IdentityModelOutput, IdentityValidationError
    from fyralis.semantic_loop import InlineSearchQuestions

    f = SharedFixture("match")
    proposed = proposal(f)
    decision = proposed["proposals"][0]
    decision.update(
        mention={"text": "Lantern", "quote": f.context.trigger.text},
        action="match",
        targets=["C1"],
        local_id=None,
        name=None,
        kind=None,
        support=[{"evidence_id": "S2", "quote": "Lantern is the recovery-engine project LAN."}],
    )
    output = IdentityModelOutput.model_validate_json(json.dumps(proposed))
    with pytest.raises(IdentityValidationError):
        f.apply(output)
    assert f.accepted is None
    f.search(InlineSearchQuestions(questions=("Which project does Lantern refer to?",)))
    result = f.apply(output)
    assert result["local_to_object_handles"] == {"C1": "h_lantern"}
    assert f.turn.object_state_target_handles[0].token == "h_lantern"
    assert f.anchored.proposals[0].support[-1].evidence_id == "S2"


def test_uncertainty_retains_company_owner_without_company_identity_binding():
    from fyralis.objects import IdentityModelOutput

    f = SharedFixture("uncertain")
    value = proposal(f)
    value["proposals"][0].update(
        mention={"text": "recovery work", "quote": f.context.trigger.text},
        action="unresolved",
        targets=[],
        local_id=None,
        name=None,
        kind=None,
    )
    result = f.apply(IdentityModelOutput.model_validate_json(json.dumps(value)))
    assert result["status"] == "accepted"
    assert f.turn.company_state_fallback_handle.token == "h_company"
    assert f.turn.context.visible_evidence[0].bound_object_handles == ()


def test_pending_identity_context_is_not_final_state_authority():
    from fyralis.semantic_loop.belief_reconciliation import (
        BeliefReconciliationOutput,
        compile_reconciliation,
        reconciliation_request,
    )

    f = SharedFixture()
    with pytest.raises(ValueError, match="accepted Object targets"):
        reconciliation_request(f.turn)
    request = reconciliation_request(f.turn, identity_pending=True)
    with pytest.raises(ValueError, match="cannot finalize State"):
        compile_reconciliation(
            request,
            BeliefReconciliationOutput(
                no_change_evidence_handles=f.turn.model_evidence_handles,
            ),
        )


@pytest.mark.parametrize("forged", [False, True])
def test_state_entry_discovered_after_identity_keeps_its_real_handle_format(forged):
    from fyralis.objects import IdentityModelOutput
    from fyralis.providers.codex_cli import (
        _belief_reconciliation_output_schema,
        _parse_belief_reconciliation_response,
    )
    from fyralis.semantic_loop import (
        ObjectLocalStateContext,
        ObjectLocalStateEntryContext,
        ObjectLocalStateEntryHandle,
    )
    from fyralis.semantic_loop.belief_reconciliation import reconciliation_request

    f = SharedFixture()
    before = reconciliation_request(f.turn, identity_pending=True)
    f.apply(IdentityModelOutput.model_validate_json(json.dumps(proposal(f))))
    existing = ObjectLocalStateEntryHandle(token="olste_existing_milestone")
    f.turn = f.turn.model_copy(
        update={
            "object_local_states": (
                ObjectLocalStateContext(
                    object_handle=f.turn.object_state_target_handles[0],
                    entries=(
                        ObjectLocalStateEntryContext(
                            entry=existing,
                            dimension="What is the checkpoint milestone?",
                            statement="The checkpoint milestone was August 1.",
                        ),
                    ),
                ),
            )
        }
    )
    value = final()
    value["response"]["objects"][0]["beliefs"][0]["stable_question"] = None
    value["response"]["objects"][0]["beliefs"][0]["belief"] = (
        "olste_unissued" if forged else existing.token
    )
    jsonschema.validate(value, _belief_reconciliation_output_schema(before, dynamic_identity=True))
    if forged:
        with pytest.raises(ValueError, match="unissued"):
            _parse_belief_reconciliation_response(
                reconciliation_request(f.turn), json.dumps(value).encode()
            )
    else:
        parsed = _parse_belief_reconciliation_response(
            reconciliation_request(f.turn), json.dumps(value).encode()
        )
        assert f.compile(parsed).calls[0].revise[0].entry == existing
