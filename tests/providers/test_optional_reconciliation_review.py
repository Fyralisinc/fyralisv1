"""Exercise actual provider delivery/parsing with State discovered later in a session."""

import asyncio
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import httpx2
import jsonschema
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.providers import CodexCliConfig, CodexCliProtocolError
from fyralis.providers.codex_cli import _parse_belief_reconciliation_response
from fyralis.semantic_loop.belief_reconciliation import (
    BeliefReconciliationOutput,
    BeliefReconciliationRequest,
    ReconciledObject,
    compile_reconciliation,
    reconciliation_request,
)
from fyralis.semantic_loop.object_states import ObjectLocalStateEntryHandle
from fyralis.semantic_loop.types import ObjectLocalStateContext, ObjectLocalStateEntryContext
from tests.providers.state_review_fixture import ScriptedReviewProvider, reviewed_terminal
from tests.support.providers_belief_reconciliation import (
    BELIEF,
    EVIDENCE,
    _request,
    _unaffected_object,
)
from tests.support.providers_native_belief_search import native_turn


def final(objects, evidence):
    return {
        "response": {
            "kind": "finalize",
            "objects": objects,
            "open_investigations": [],
            "investigation_decisions": [],
            "no_change_evidence_handles": [evidence],
        }
    }


@pytest.mark.parametrize("required,decide", [(False, False), (True, False), (True, True)])
def test_five_initial_plus_58_later_entries_use_one_format_and_scoped_review(required, decide):
    turn = native_turn()
    owner = turn.object_state_target_handles[0]
    entries = tuple(
        ObjectLocalStateEntryContext(
            entry=ObjectLocalStateEntryHandle(token=f"belief-{i}"),
            dimension=f"What is project obligation {i}?",
            statement=f"Atlas retains obligation {i}.",
        )
        for i in range(63)
    )
    initial = turn.model_copy(
        update={
            "object_local_states": (
                ObjectLocalStateContext(object_handle=owner, entries=entries[:5]),
            )
        }
    )
    latest = initial
    provider = None

    def execute(questions):
        nonlocal latest
        latest = initial.model_copy(
            update={
                "object_local_states": (
                    ObjectLocalStateContext(object_handle=owner, entries=entries),
                ),
                "required_state_review_entry_handles": (entries[-1].entry,) if required else (),
            }
        )
        return SimpleNamespace(model_dump=lambda **_: {"coverage": "Additional State found."})

    def runner(command, prompt, workspace, timeout, environment, abort=None):
        assert "Atlas retains obligation 4." in prompt
        assert "Atlas retains obligation 62." not in prompt
        prefix = "mcp_servers.fyralis_search.url="
        url = json.loads(next(v[len(prefix) :] for v in command if v.startswith(prefix)))

        async def invoke():
            async with (
                httpx2.AsyncClient(
                    headers={"Authorization": f"Bearer {next(iter(environment.values()))}"}
                ) as client,
                streamable_http_client(url, http_client=client) as streams,
                ClientSession(*streams) as session,
            ):
                await session.initialize()
                result = await session.call_tool(
                    "search_memory", {"questions": ["Find obligations"]}
                )
                assert not result.is_error, result
                delta = result.structured_content["context_delta"]
                row = delta["objects"]["upsert"][0]
                assert row["object"] == owner.token
                assert "beliefs" not in row
                expected = provider.render_belief_reconciliation_payload(
                    reconciliation_request(latest)
                )["objects"][0]["current_beliefs"]
                previous = provider.render_belief_reconciliation_payload(
                    reconciliation_request(initial)
                )["objects"][0]["current_beliefs"]
                belief_delta = row["current_beliefs"]
                assert belief_delta["remove"] == []
                assert len(belief_delta["upsert"]) == 58
                assert belief_delta["upsert"] == expected[5:]
                recovered = {belief["belief"]: belief for belief in previous}
                for belief in belief_delta["upsert"]:
                    recovered.setdefault(belief["belief"], {}).update(belief)
                reconstructed = [recovered[key] for key in belief_delta["order"]]
                assert len(reconstructed) == 63
                assert reconstructed == expected
                assert all(entry["current_answer"] not in json.dumps(delta) for entry in previous)
                assert expected[-1]["stable_question"] == entries[-1].dimension
                assert expected[-1]["current_answer"] == entries[-1].statement
                if required:
                    assert delta["required_state_review_entry_handles"] == {
                        "replace": ["belief-62"]
                    }
                again = await session.call_tool(
                    "search_memory", {"questions": ["Find obligations"]}
                )
                assert again.structured_content["context_delta"] == {}

        asyncio.run(invoke())
        objects = []
        if decide:
            row = _unaffected_object()
            belief = row["beliefs"][0]
            belief["inherit_prior_support"] = belief.pop("retains_existing_meaning")
            row["object"] = owner.token
            row["beliefs"][0]["belief"] = "belief-62"
            objects.append(row)
        submission = final(objects, "h_trigger")
        submission["response"].pop("no_change_evidence_handles")
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        response = reviewed_terminal(provider, submission, schema)
        jsonschema.validate(response, schema)
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(response))
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = ScriptedReviewProvider(CodexCliConfig(), tool_runner=runner)
    if required and not decide:
        with pytest.raises(CodexCliProtocolError) as caught:
            provider.reconcile_beliefs_with_search(initial, execute, lambda: latest)
        assert "required State review decision is missing" in str(caught.value.__cause__)
    else:
        output = provider.reconcile_beliefs_with_search(initial, execute, lambda: latest)
        compiled = compile_reconciliation(reconciliation_request(latest), output)
        keeps = [k.entry for call in compiled.calls for k in getattr(call, "keep", ())]
        assert keeps == ([entries[-1].entry] if required else [])
        assert not any(getattr(call, "revise", ()) for call in compiled.calls)


def test_required_review_is_enforced_by_compiler_even_for_typed_models():
    request = _request().model_copy(update={"required_state_review_entry_handles": (BELIEF,)})
    with pytest.raises(ValueError, match="required State review"):
        compile_reconciliation(
            request,
            BeliefReconciliationOutput(
                no_change_evidence_handles=(EVIDENCE,),
            ),
        )
    output = _parse_belief_reconciliation_response(
        request,
        json.dumps(final([_unaffected_object()], EVIDENCE.token)).encode(),
    )
    calls = compile_reconciliation(request, output).calls
    assert calls[0].keep[0].entry == BELIEF


@pytest.mark.parametrize(
    "handles",
    [
        (BELIEF, BELIEF),
        (ObjectLocalStateEntryHandle(token="unissued"),),
    ],
)
def test_required_reviews_must_be_unique_and_issued(handles):
    data = _request().model_dump(mode="python")
    data["required_state_review_entry_handles"] = handles
    with pytest.raises(ValueError, match="unique issued beliefs"):
        BeliefReconciliationRequest.model_validate(data)


def test_explicit_keep_cannot_move_to_another_owner():
    request = _request()
    owner = request.objects[0]
    other = owner.model_copy(update={"object": request.object_catalog[1].object, "beliefs": ()})
    request = request.model_copy(update={"objects": (owner, other)})
    with pytest.raises(ValueError, match="foreign belief"):
        compile_reconciliation(
            request,
            BeliefReconciliationOutput(
                objects=(ReconciledObject(object=other.object, keep=(BELIEF,)),),
                no_change_evidence_handles=(EVIDENCE,),
            ),
        )


def test_required_current_answer_with_existing_basis_compiles_review_without_fake_support():
    request = _request().model_copy(update={"required_state_review_entry_handles": (BELIEF,)})
    row = _unaffected_object()
    row["beliefs"][0].update(
        {
            "decision": "current",
            "current_answer": None,
            "admission_path": "direct_durable",
            "consequence": "Status remains current.",
            "basis_evidence_handles": [EVIDENCE.token],
        }
    )
    output = _parse_belief_reconciliation_response(
        request,
        json.dumps(final([row], EVIDENCE.token)).encode(),
    )
    calls = compile_reconciliation(request, output).calls
    assert calls[0].keep[0].entry == BELIEF
    assert calls[0].support == ()
    assert calls[0].revise == ()
