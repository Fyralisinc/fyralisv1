"""Native navigation survives working-view eviction without granting proof authority."""

import asyncio
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from fyralis.foundation import EvidenceId, HandleKind, RunHandle
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.semantic_loop import (
    ObjectLocalStateContext,
    ObjectLocalStateEntryContext,
    ObjectLocalStateEntryHandle,
)
from tests.providers.test_goal_context_pagination import connection
from tests.providers.test_goal_source_prerequisites import NativeSession, _case
from tests.providers.test_learning_selection_preparation import _drive, _question
from tests.providers.test_native_goal_hardening import maintained as maintained
from tests.providers.test_native_goal_hardening import (
    postgres_database_url as postgres_database_url,
)
from tests.providers.test_native_goal_hardening import saved_next
from tests.support.native_mcp import client


@pytest.mark.parametrize("revoked", [False, True])
@pytest.mark.parametrize("reranked", [False, True])
def test_native_unloaded_pointer_survives_reranking_at_zero_search(revoked, reranked):
    _, initial, _ = saved_next()
    original = initial.context.visible_evidence[0].model_copy(
        update={
            "handle": RunHandle(kind=HandleKind.EVIDENCE, token="h_known_unloaded"),
            "content": "Reported alert tests passed; incident coverage remains unknown.",
            "references": (),
        }
    )
    entry = ObjectLocalStateEntryContext(
        entry=ObjectLocalStateEntryHandle(token="known-test-entry"),
        entry_version_id="known-test-state",
        dimension="Alert test progress",
        statement=original.content,
        supporting_evidence_handles=(original.handle,),
    )
    initial = initial.model_copy(
        update={
            "object_local_states": (
                ObjectLocalStateContext(
                    object_handle=initial.context.resolved_objects[0].handle,
                    entries=(entry,),
                ),
            ),
            "question_state_entry_version_ids": (entry.entry_version_id,),
        }
    )

    class Port:
        def __init__(self):
            self.value = initial
            self.completed = self.dispatched = False
            self.acquisitions = []
            self.turn = SimpleNamespace(
                current_turn=lambda: self.value, execute_search=self.acquire
            )

        def start(self):
            pass

        def authorize_original(self, item):
            if revoked and item.handle == original.handle:
                raise ValueError("Original is no longer authorized")
            return EvidenceId("canonical:" + item.handle.token)

        def acquire(self, request):
            assert self.value.remaining_search_rounds == 0
            self.acquisitions.append(request.questions)
            self.value = self.value.model_copy(
                update={
                    "context": self.value.context.model_copy(
                        update={
                            "visible_evidence": (*self.value.context.visible_evidence, original),
                        }
                    ),
                    "model_evidence_handles": (*self.value.model_evidence_handles, original.handle),
                }
            )

    port = Port()
    provider = CodexCliProvider(CodexCliConfig(executable="/providers-disabled/codex"))

    async def actor(command, environment):
        async with client(command, environment) as sdk:
            first = (await sdk.call_tool("read_goal_reasoning", {})).structured_content
            lead = first["context_delta"]["source_leads"]["replace"][0]
            source = lead["original_references"][0]
            # Observer changes selection, not source permission or snapshot.
            port.value = port.value.model_copy(
                update={
                    "object_local_states": () if reranked else port.value.object_local_states,
                    "question_state_entry_version_ids": ()
                    if reranked
                    else port.value.question_state_entry_version_ids,
                    "remaining_search_rounds": 0,
                    "allowed_tools": tuple(
                        t for t in port.value.allowed_tools if t.value != "search_memory"
                    ),
                }
            )
            await sdk.call_tool("read_goal_reasoning", {})
            bad = await sdk.call_tool("read_goal_source", {"source": "h_not_issued"})
            assert bad.is_error or bad.structured_content.get("status") == "rejected"
            assert port.acquisitions == []
            reply = await sdk.call_tool("read_goal_source", {"source": source})
            if revoked:
                assert reply.is_error or reply.structured_content.get("status") == "rejected"
                return
            assert not reply.is_error, reply
            assert reply.structured_content["content"] == original.content
            assert reply.structured_content["complete"]
            assert port.value.remaining_search_rounds == 0
            # Already acquired text is reused; no additional acquisition.
            again = await sdk.call_tool("read_goal_source", {"source": source})
            assert not again.is_error, again

    with CodexSearchMcpServer(None, goal_reasoning_tools=provider._goal_reasoning_tools(port)) as s:
        asyncio.run(actor(*connection(s)))
    assert port.acquisitions == [("evidence:h_known_unloaded",)]


@pytest.mark.parametrize("verification", ["qualified", "support_review", "audit"])
def test_qualified_state_submission_does_not_require_ritual_original_read(verification):
    turn, output = _case()
    original = turn.context.visible_evidence[0]
    entry = ObjectLocalStateEntryContext(
        entry=ObjectLocalStateEntryHandle(token="qualified-entry"),
        entry_version_id="qualified-v1",
        basis_quality_flags=("learning_support_review_pending",)
        if verification == "support_review"
        else (),
        dimension="Allocation",
        statement=output["calls"][0]["segments"][0]["text"],
        supporting_evidence_handles=(original.handle,),
    )
    turn = turn.model_copy(
        update={
            "object_local_states": (
                ObjectLocalStateContext(
                    object_handle=turn.context.resolved_objects[0].handle,
                    entries=(entry,),
                ),
            ),
            "question_state_entry_version_ids": (entry.entry_version_id,),
            "question_user_message": None,
        }
    )
    if verification == "audit":
        turn = turn.model_copy(
            update={
                "allow_goal_gap": False,
                "context": turn.context.model_copy(
                    update={
                        "trigger": turn.context.trigger.model_copy(
                            update={
                                "question": "Audit the original source records",
                            }
                        ),
                    }
                ),
            }
        )
        output["calls"][0].pop("goal_gap")
    output["calls"][0]["segments"][0]["state_entry_version_ids"] = [entry.entry_version_id]
    port = NativeSession(turn)
    tools = CodexCliProvider(
        CodexCliConfig(executable="/providers-disabled/codex")
    )._goal_reasoning_tools(port)
    tools["read_goal_reasoning"]({})
    rejected = tools["submit_goal_reasoning"]({"result": output})
    pending = {row["handle"] for row in rejected["original_sources"]}
    assert pending == (
        {"e_condition", "e_human"}
        if verification == "qualified"
        else {"e1", "e_condition", "e_human"}
    )
    for source in sorted(pending):
        tools["read_goal_source"]({"source": source})
    assert tools["submit_goal_reasoning"]({"result": output}) == {"status": "completed"}
    assert port.accepted


def test_learning_known_material_read_preserves_question_eligibility_and_checks_authority():
    first = _question()
    history = first.initial.trajectories[0]
    current = first.initial.model_copy(
        update={
            "seed_id": "later",
            "trajectories": (history.model_copy(update={"entries": history.entries[:1]}),),
            "active_synthesized_entries": (),
            "target_entry_version_id": None,
        }
    )
    authorized = Mock()
    later = replace(first, initial=current, current=lambda: current, authorize_material=authorized)

    def actor(tools):
        full = tools["select_learning_questions"]({"result": {"seeds": []}})["prepared_question"]
        narrow = tools["prepare_learning_question"]({"seed_id": "later"})
        outside = next(
            row["entry_version_id"]
            for row in full["index"]
            if row["kind"] == "observed"
            and row["entry_version_id"] not in narrow["eligible_entry_version_ids"]
        )
        inside = narrow["eligible_entry_version_ids"][0]
        read = tools["read_learning_material"](
            {"seed_id": "later", "entry_version_ids": [outside, inside]}
        )
        assert len(read["entries"]) == 2
        assert read["support_eligible_entry_version_ids"] == [inside]
        assert "does not attach" in read["instruction"]
        authorized.assert_called_once()
        assert later.current() is current  # Exploration does not silently widen admission.
        authorized.side_effect = ValueError("Support permission withdrawn")
        with pytest.raises(ValueError, match="withdrawn"):
            tools["read_learning_material"]({"seed_id": "later", "entry_version_ids": [outside]})

    _drive(
        actor, Mock(return_value=("seed", "later")), lambda seed: first if seed == "seed" else later
    )


def test_learning_discovery_body_can_reopen_without_search_or_support_expansion():
    first = _question()
    context = first.initial.model_copy(
        update={
            "trajectories": tuple(
                h.model_copy(update={"entries": h.entries[1:]}) for h in first.initial.trajectories
            ),
        }
    )
    question = replace(first, initial=context, current=lambda: context, authorize_material=Mock())

    def inspect(prompt):
        import re

        nonlocal frontier
        frontier = re.search(r'"entry_version_id":\s*"(S\d+)"', prompt).group(1)

    frontier = None

    def actor(tools):
        async def read(command, environment):
            async with client(command, environment) as sdk:
                selected = await sdk.call_tool(
                    "select_learning_questions", {"result": {"seeds": []}}
                )
                assert not selected.is_error, selected
                response = await sdk.call_tool(
                    "read_learning_material",
                    {
                        "seed_id": "seed",
                        "entry_version_ids": [frontier],
                    },
                )
                assert not response.is_error, response
                result = response.structured_content
                assert (
                    result["entries"][0]["statement"]
                    == "Ownership remains temporary through August 7."
                )
                assert result["support_eligible_entry_version_ids"] == []
                question.authorize_material.assert_called_once_with(("entry-0",))

        with CodexSearchMcpServer(None, learning_pass_tools=tools) as server:
            asyncio.run(read(*connection(server)))

    _drive(actor, Mock(return_value=("seed",)), Mock(return_value=question), inspect_prompt=inspect)


def test_native_known_reads_correction_publication_and_fresh_process_replay(
    maintained,
    tmp_path,
    record_property,
):
    from tests.providers.test_native_goal_hardening import (
        test_blackbox_goal_correction_publishes_gap_next_and_cold_replays as flow,
    )

    result = flow(maintained, tmp_path, record_property, False, known_reference_reads=True)
    assert result["cold"]["passed"] and result["cold"]["providers"] == 0
