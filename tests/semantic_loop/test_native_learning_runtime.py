from unittest.mock import patch

import pytest

from fyralis.semantic_loop import learning_compat
from fyralis.semantic_loop.errors import SemanticJournalError, SemanticRunConflict
from fyralis.semantic_loop.learning import LearningRunIndeterminate
from tests.goals.test_unified_goal_reasoning import postgres_database_url as postgres_database_url
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


class NativeModel(ScientificModel):
    def __init__(self, *, stop=None, narrow_seed=False, **kwargs):
        super().__init__(**kwargs)
        self.stop = stop
        self.narrow_seed = narrow_seed
        self.conversations = 0
        self.search_packets = []

    def discover_learning(self, request):
        result = super().discover_learning(request)
        if self.narrow_seed:
            return result.model_copy(
                update={
                    "seeds": tuple(
                        seed.model_copy(
                            update={"source_entry_version_ids": seed.source_entry_version_ids[:1]}
                        )
                        for seed in result.seeds
                    )
                }
            )
        return result

    def test_learning_hypothesis_with_tools(
        self, request, search, submit, current, *, reject_result=None
    ):
        assert not request.capability_review_required  # This path has no capability tools.
        self.conversations += 1
        if self.search_first:
            questions = ("Which releases had assigned rollback ownership?",)
            self.search_packets.append(search(questions))
            self.search_packets.append(search(questions))
            assert self.search_packets[0] == self.search_packets[1]
        if self.stop == "before_submit":
            raise RuntimeError("interrupted before submission")
        output = super().test_learning_hypothesis(current())
        receipt = submit(output)
        if self.stop == "after_submit":
            raise RuntimeError("interrupted after submission")
        assert submit(output) == receipt
        return output


@pytest.fixture
def native_runtime(connection_factory, instant, evidence_ledger, object_registry, tenant):
    def build(*, connected=True, **kwargs):
        model = NativeModel(
            contextualize_non_support=True, neutralize_first_non_support=True, **kwargs
        )
        loop, frontier, request = _runtime(
            connection_factory,
            instant,
            evidence_ledger,
            object_registry,
            tenant,
            model,
            fallback_owner=True,
            connected=connected,
        )
        seeds = learning_compat.run_frontier_once(loop, frontier)
        request = request.model_copy(update={"seed_id": seeds.seed_ids[0]})
        return loop, request, model

    return build


def test_native_search_publication_and_call_free_replay(native_runtime):
    loop, request, model = native_runtime(search_first=True, write=True)
    with patch.object(loop, "search_question", wraps=loop.search_question) as search:
        outcome = learning_compat.run_next_seed_with_tools(loop, request)
        assert search.call_count == 1
    assert outcome.disposition == "learned_belief"
    assert outcome.provider_calls == 1 and outcome.search_count == 1
    with patch.object(loop, "prepare_question", side_effect=AssertionError("no reload")):
        replay = learning_compat.run_next_seed_with_tools(loop, request)
    assert replay.replayed and replay.state_write == outcome.state_write
    assert model.conversations == 1


@pytest.mark.parametrize("boundary", ["before_write", "after_write"])
def test_native_acknowledged_output_recovers_without_model_or_search(
    native_runtime,
    connection_factory,
    tenant,
    boundary,
):
    loop, request, model = native_runtime(search_first=True, write=True)
    apply = loop._state_writer.apply

    def interrupted(transition):
        if boundary == "after_write":
            apply(transition)
        raise RuntimeError("publication interrupted")

    with (
        patch.object(loop._state_writer, "apply", side_effect=interrupted),
        pytest.raises(RuntimeError, match="publication interrupted"),
    ):
        learning_compat.run_next_seed_with_tools(loop, request)
    with pytest.raises(SemanticRunConflict, match="Resume this native"):
        learning_compat.run_next_seed(loop, request)
    with (
        patch.object(
            loop, "prepare_question", side_effect=AssertionError("must use frozen context")
        ),
        patch.object(loop, "search_question", side_effect=AssertionError("must not rerank")),
    ):
        recovered = learning_compat.run_next_seed_with_tools(loop, request)
    assert recovered.disposition == "learned_belief"
    assert recovered.provider_calls == 1 and recovered.search_count == 1
    assert model.conversations == 1
    with connection_factory() as connection:
        count = connection.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions "
            "WHERE tenant_id=%s AND formation_mode='synthesized'",
            (str(tenant),),
        ).fetchone()
        calls = connection.execute(
            "SELECT semantic_calls,search_count FROM semantic_runs.runs "
            "WHERE tenant_id=%s AND semantic_run_id=%s",
            (str(tenant), request.seed_id),
        ).fetchone()
    assert count == (1,)
    assert calls == (1, 1)


def test_native_unacknowledged_interruption_never_relaunches(native_runtime):
    loop, request, model = native_runtime(search_first=True, stop="before_submit")
    with pytest.raises(RuntimeError, match="before submission"):
        learning_compat.run_next_seed_with_tools(loop, request)
    with pytest.raises(LearningRunIndeterminate, match="no acknowledged submission"):
        learning_compat.run_next_seed_with_tools(loop, request)
    assert model.conversations == 1


@pytest.mark.parametrize("write", [False, True])
def test_native_completion_survives_lost_provider_tail(native_runtime, write):
    loop, request, model = native_runtime(stop="after_submit", write=write)
    with pytest.raises(RuntimeError, match="interrupted after submission"):
        learning_compat.run_next_seed_with_tools(loop, request)
    outcome = learning_compat.run_next_seed_with_tools(loop, request)
    assert outcome.disposition == ("learned_belief" if write else "no_candidate")
    assert outcome.replayed
    assert learning_compat.run_next_seed_with_tools(loop, request).replayed
    assert model.conversations == 1


def test_native_corrupt_context_blocks_recovery(native_runtime, connection_factory, tenant):
    loop, request, model = native_runtime(stop="before_submit")
    with pytest.raises(RuntimeError):
        learning_compat.run_next_seed_with_tools(loop, request)
    with connection_factory() as connection:
        connection.execute(
            "UPDATE semantic_runs.learning_conversations SET issued_digest=%s "
            "WHERE tenant_id=%s AND seed_id=%s",
            ("0" * 64, str(tenant), request.seed_id),
        )
    with pytest.raises(SemanticJournalError, match="context receipt changed"):
        learning_compat.run_next_seed_with_tools(loop, request)
    assert model.conversations == 1


@pytest.mark.parametrize("repair_reference", [False, True])
def test_real_mcp_tools_publish_through_native_runtime(native_runtime, repair_reference):
    import asyncio
    import json
    import subprocess
    from pathlib import Path

    import httpx2
    from mcp.client.session import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    from fyralis.providers import CodexCliConfig, CodexCliProvider
    from fyralis.semantic_loop import LearningHypothesisRequest

    loop, request, model = native_runtime(
        search_first=True, write=True, narrow_seed=True, connected=False
    )
    conversations = 0

    def runner(command, prompt, workspace, timeout, environment, abort=None):
        nonlocal conversations
        conversations += 1
        assert "UNIFIED LEARNING CONVERSATION" in prompt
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
                found = await session.call_tool(
                    "search_state_history", {"questions": ["rollback release readiness"]}
                )
                assert not found.is_error, found
                context = LearningHypothesisRequest.model_validate_json(
                    json.dumps(found.structured_content)
                )
                saved_initial, saved_issued = loop._load_learning_conversation(
                    request, request.seed_id
                )
                initial_ids = {
                    e.entry_version_id for h in saved_initial.trajectories for e in h.entries
                }
                issued_ids = {e.entry_version_id for h in context.trajectories for e in h.entries}
                assert issued_ids - initial_ids, "Search must discover new material"
                assert context == saved_issued
                output = ScientificModel.test_learning_hypothesis(model, context)
                wire = output.model_dump(
                    mode="json",
                    include={"decision", "reason", "assessment", "proposal", "search_questions"},
                )
                # Match the advertised standalone wire, retaining actual non-null values.
                for field in ("capability", "novelty_reason", "reuse_investigation_id"):
                    wire["proposal"].setdefault(field, None)
                if repair_reference:
                    invalid = json.loads(json.dumps(wire))
                    invalid["assessment"]["cases"][0]["observations"][0]["entry_version_id"] = (
                        "missing"
                    )
                    rejected = await session.call_tool(
                        "submit_learning_result", {"result": invalid}
                    )
                    assert rejected.structured_content["status"] == "rejected"
                    assert rejected.structured_content["remaining_repairs"] == 1
                result = await session.call_tool("submit_learning_result", {"result": wire})
                assert result.structured_content["status"] == "accepted", result
                assert result.structured_content["outcome"]["disposition"] == "learned_belief"
                basis = result.structured_content["outcome"]["admission_receipt"][
                    "basis_entry_version_ids"
                ]
                assert set(basis) - initial_ids, "Discovered support must affect publication"
                duplicate = await session.call_tool("submit_learning_result", {"result": wire})
                assert duplicate.structured_content == result.structured_content

        asyncio.run(invoke())
        Path(command[command.index("--output-last-message") + 1]).write_text(
            '{"status":"completed"}'
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=runner)
    with patch.object(
        model, "test_learning_hypothesis_with_tools", provider.test_learning_hypothesis_with_tools
    ):
        outcome = learning_compat.run_next_seed_with_tools(loop, request)
        assert outcome.disposition == "learned_belief"
        assert learning_compat.run_next_seed_with_tools(loop, request).replayed
    assert conversations == 1


@pytest.mark.parametrize(
    "investigate,disposition", [(False, "no_candidate"), (True, "investigation")]
)
def test_native_recovers_after_ack_before_any_publication(native_runtime, investigate, disposition):
    loop, request, model = native_runtime(investigate=investigate)
    acknowledge = loop._acknowledge_batched_hypothesis_outputs

    def lose_ack(*args, **kwargs):
        acknowledge(*args, **kwargs)
        raise RuntimeError("acknowledgement response lost")

    with (
        patch.object(loop, "_acknowledge_batched_hypothesis_outputs", side_effect=lose_ack),
        pytest.raises(RuntimeError, match="acknowledgement response lost"),
    ):
        learning_compat.run_next_seed_with_tools(loop, request)
    # Recovery uses receipts even if the provider is no longer configured.
    with patch.object(model, "test_learning_hypothesis_with_tools", None):
        outcome = learning_compat.run_next_seed_with_tools(loop, request)
        assert outcome.disposition == disposition
        assert learning_compat.run_next_seed_with_tools(loop, request).replayed
    assert model.conversations == 1
