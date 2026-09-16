from unittest.mock import patch

import pytest

from fyralis.semantic_loop.errors import SemanticRunConflict
from fyralis.semantic_loop.learning import LearningRunIndeterminate
from tests.semantic_loop.test_scientific_learning import ScientificModel, _runtime


class PassModel(ScientificModel):
    def __init__(self, *, stop=None, empty=False):
        super().__init__(contextualize_non_support=True, neutralize_first_non_support=True)
        self.seed_count = 2
        self.sessions = 0
        self.stop = stop
        self.empty = empty
        self.prepared = []

    def run_learning_pass_with_tools(self, request, select, prepare):
        from fyralis.semantic_loop.scientific_learning import LearningDiscoveryOutput

        self.sessions += 1
        output = LearningDiscoveryOutput() if self.empty else self.discover_learning(request)
        ids = select(output)
        for index, seed_id in enumerate(ids):
            question = prepare(seed_id)
            self.prepared.append(question)
            if index == 1 and self.stop == "before_second":
                raise RuntimeError("interrupted second question")
            self.write = index == 0
            question.submit(self.test_learning_hypothesis(question.current()))
        if self.stop == "tail":
            raise RuntimeError("lost provider tail")


@pytest.fixture
def pass_runtime(connection_factory, instant, evidence_ledger, object_registry, tenant):
    def build(**kwargs):
        model = PassModel(**kwargs)
        loop, frontier, request = _runtime(
            connection_factory,
            instant,
            evidence_ledger,
            object_registry,
            tenant,
            model,
            fallback_owner=True,
        )
        return loop, frontier, request, model

    return build


def test_whole_pass_discovers_prepares_and_publishes_in_one_session(
    pass_runtime, connection_factory
):
    loop, frontier, request, model = pass_runtime()
    result = loop.run_pass_with_tools(frontier, request)
    assert result.provider_sessions == model.sessions == 1
    assert all(item.provider_calls == 0 for item in result.outcomes)
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT sum(semantic_calls) FROM semantic_runs.runs WHERE mode='learning'"
        ).fetchone() == (0,)
    assert [item.disposition for item in result.outcomes] == ["learned_belief", "no_candidate"]
    assert model.prepared[1].initial.active_synthesized_entries
    with patch.object(model, "run_learning_pass_with_tools", None):
        replay = loop.run_pass_with_tools(frontier, request)
    assert replay.replayed and len(replay.outcomes) == 2


@pytest.mark.parametrize("stop", [None, "tail"])
def test_empty_pass_and_accepted_tail_failure(pass_runtime, stop):
    loop, frontier, request, model = pass_runtime(stop=stop, empty=True)
    result = loop.run_pass_with_tools(frontier, request)
    assert not result.outcomes and model.sessions == 1
    assert loop.run_pass_with_tools(frontier, request).replayed


def test_partial_pass_preserves_sibling_and_does_not_relaunch(pass_runtime):
    loop, frontier, request, model = pass_runtime(stop="before_second")
    with pytest.raises(RuntimeError, match="second question"):
        loop.run_pass_with_tools(frontier, request)
    with pytest.raises(LearningRunIndeterminate, match="pending questions"):
        loop.run_pass_with_tools(frontier, request)
    assert model.sessions == 1
    assert model.prepared[0].outcome().disposition == "learned_belief"
    with pytest.raises(SemanticRunConflict, match="native frontier"):
        loop.run_frontier_once(frontier)


def test_pass_recovers_acknowledged_second_question(pass_runtime):
    loop, frontier, request, model = pass_runtime()
    acknowledge = loop._acknowledge_batched_hypothesis_outputs
    calls = 0

    def lost_ack(*args, **kwargs):
        nonlocal calls
        calls += 1
        acknowledge(*args, **kwargs)
        if calls == 2:
            raise RuntimeError("lost second acknowledgement")

    with patch.object(loop, "_acknowledge_batched_hypothesis_outputs", side_effect=lost_ack):
        result = loop.run_pass_with_tools(frontier, request)
    assert len(result.outcomes) == 2
    assert model.sessions == 1
    assert loop.run_pass_with_tools(frontier, request).replayed


@pytest.mark.parametrize("reject_second", [False, "reference", "format"])
def test_actual_mcp_whole_pass_uses_one_session(pass_runtime, connection_factory, reject_second):
    import asyncio
    import json
    import subprocess
    from pathlib import Path

    import httpx2
    from mcp.client.session import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    from fyralis.providers import CodexCliConfig, CodexCliProvider

    loop, frontier, request, model = pass_runtime()
    sessions = 0
    discovery = None
    tool_results = []

    def runner(command, prompt, workspace, timeout, environment):
        nonlocal sessions
        sessions += 1
        assert "CONTINUOUS LEARNING PASS" in prompt
        from fyralis.providers.learning_handles import LearningHandles

        handles = LearningHandles()
        handles.issue(discovery.model_dump(mode="json"))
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
                assert {tool.name for tool in (await session.list_tools()).tools} == {
                    "lookup_investigations",
                    "select_learning_questions",
                    "prepare_learning_question",
                    "read_learning_material",
                    "search_state_history",
                    "submit_learning_result",
                }
                schemas = {
                    tool.name: tool.output_schema for tool in (await session.list_tools()).tools
                }
                for name in ("prepare_learning_question", "search_state_history"):
                    assert "index" in schemas[name]["properties"]
                    assert "result" not in schemas[name]["properties"]
                assert "entries" in schemas["read_learning_material"]["properties"]
                selected = await session.call_tool(
                    "select_learning_questions",
                    {
                        "result": handles.issue(
                            model.discover_learning(discovery).model_dump(mode="json")
                        ),
                    },
                )
                assert not selected.is_error, selected
                assert selected.content[0].text == "Learning result is in structuredContent."
                seed_ids = selected.structured_content["seed_ids"]
                initial_material = selected.structured_content["prepared_question"]
                inquiry_lookup = await session.call_tool(
                    "lookup_investigations",
                    {
                        "query": {
                            "seed_id": seed_ids[0],
                            "question": "What controls approval?",
                            "resolution_need": "A recorded approval decision.",
                            "focus_objects": [initial_material["owners"][0]["object_id"]],
                        }
                    },
                )
                assert not inquiry_lookup.is_error, inquiry_lookup
                assert inquiry_lookup.structured_content["reference_authority"] == "reuse_only"

                catalog = {}

                def verify_delivery(delivered, expected_context):
                    from fyralis.providers.learning_material import material_context

                    expected = handles.issue(
                        material_context(expected_context).model_dump(mode="json")
                    )
                    expected_index = {e["entry_version_id"]: e for e in expected.pop("index")}
                    expected.pop("index_update")
                    expected.pop("eligible_entry_version_ids")
                    assert delivered["index_update"] == "merge"
                    assert delivered["eligible_entry_version_ids"] == list(expected_index)
                    assert delivered["index"] == [
                        e for key, e in expected_index.items() if catalog.get(key) != e
                    ]
                    catalog.update((e["entry_version_id"], e) for e in delivered["index"])
                    assert {
                        key: catalog[key] for key in delivered["eligible_entry_version_ids"]
                    } == expected_index
                    assert {key: delivered[key] for key in expected} == expected

                assert len(seed_ids) == 2
                for index, seed_id in enumerate(seed_ids):
                    if index == 0:
                        prepared_context = selected.structured_content["prepared_question"]
                        assert prepared_context["seed_id"] == seed_id
                    else:
                        prepared = await session.call_tool(
                            "prepare_learning_question", {"seed_id": seed_id}
                        )
                        assert not prepared.is_error, prepared
                        assert prepared.content[0].text == (
                            "Learning result is in structuredContent."
                        )
                        prepared_context = prepared.structured_content
                    _, initial_context = loop._load_learning_conversation(request, seed_id)
                    verify_delivery(prepared_context, initial_context)
                    if reject_second is False:
                        entry = initial_context.trajectories[0].entries[0]
                        exact = await session.call_tool(
                            "read_learning_material",
                            {
                                "seed_id": seed_id,
                                "entry_version_ids": handles.issue(
                                    {"entry_version_ids": [entry.entry_version_id]}
                                )["entry_version_ids"],
                            },
                        )
                        assert (
                            exact.structured_content["entries"][0]["statement"] == entry.statement
                        )
                        assert exact.structured_content["entries"][0]["kind"] == "observed"
                        foreign = await session.call_tool(
                            "read_learning_material",
                            {"seed_id": seed_id, "entry_version_ids": ["not-issued"]},
                        )
                        assert foreign.is_error
                        old_contract = await session.call_tool(
                            "read_learning_material", {"seed_id": seed_id, "offset": 0}
                        )
                        assert old_contract.is_error
                        if index == 0:
                            unprepared = await session.call_tool(
                                "read_learning_material",
                                {
                                    "seed_id": seed_ids[1],
                                    "entry_version_ids": handles.issue(
                                        {"entry_version_ids": [entry.entry_version_id]}
                                    )["entry_version_ids"],
                                },
                            )
                            assert unprepared.is_error
                        elif initial_context.active_synthesized_entries:
                            target = initial_context.active_synthesized_entries[0]
                            read = await session.call_tool(
                                "read_learning_material",
                                {
                                    "seed_id": seed_id,
                                    "entry_version_ids": handles.issue(
                                        {"entry_version_ids": [target.entry_version_id]}
                                    )["entry_version_ids"],
                                },
                            )
                            assert read.structured_content["entries"][0]["kind"] == "synthesized"
                            assert (
                                read.structured_content["entries"][0]["statement"]
                                == target.statement
                            )
                    found = await session.call_tool(
                        "search_state_history",
                        {"seed_id": seed_id, "questions": ["rollback ownership readiness"]},
                    )
                    assert not found.is_error, found
                    _, context = loop._load_learning_conversation(request, seed_id)
                    verify_delivery(found.structured_content, context)
                    if index:
                        assert context.active_synthesized_entries
                    model.write = index == 0
                    output = model.test_learning_hypothesis(context)
                    wire = output.model_dump(
                        mode="json", include={"decision", "reason", "proposal", "assessment"}
                    )
                    wire = handles.issue(wire)
                    if index == 1 and reject_second == "reference":
                        wire["assessment"]["cases"][0]["observations"][0]["quote"] = (
                            "Invented fact."
                        )
                    if index == 0:
                        wrong_root = await session.call_tool(
                            "submit_learning_result", {"seed_id": seed_id, "text": "placeholder"}
                        )
                        assert wrong_root.structured_content["status"] == "rejected"
                        assert wrong_root.structured_content["remaining_corrections"] == 2
                        malformed = await session.call_tool(
                            "submit_learning_result", {"seed_id": seed_id, "result": {}}
                        )
                        assert malformed.structured_content["status"] == "rejected"
                    if index == 1 and reject_second == "format":
                        wire = {}
                        for _ in range(2):
                            bad = await session.call_tool(
                                "submit_learning_result", {"seed_id": seed_id, "result": wire}
                            )
                            assert bad.structured_content["remaining_corrections"] > 0
                    if index == 0:
                        observation = wire["assessment"]["cases"][0]["observations"][0]
                        original_quote = observation["quote"]
                        observation["quote"] = "Unsupported shortened quotation."
                        correction = await session.call_tool(
                            "submit_learning_result", {"seed_id": seed_id, "result": wire}
                        )
                        assert correction.structured_content["code"] == (
                            "learning_quote_reassessment_required"
                        )
                        assert correction.structured_content["remaining_repairs"] == 1
                        observation["quote"] = original_quote
                        wire["proposal"]["text"] += " This is a bounded comparison."
                    result = await session.call_tool(
                        "submit_learning_result", {"seed_id": seed_id, "result": wire}
                    )
                    if index == 1 and reject_second == "reference":
                        assert result.structured_content["remaining_repairs"] == 1
                        # A second invalid quote settles rejection rather than reopening repair.
                        result = await session.call_tool(
                            "submit_learning_result", {"seed_id": seed_id, "result": wire}
                        )
                    if index == 1 and reject_second:
                        assert result.structured_content["status"] == "rejected", result
                        assert (
                            result.structured_content["outcome"]["disposition"]
                            == "admission_rejected"
                        )
                        again = await session.call_tool(
                            "submit_learning_result", {"seed_id": seed_id, "result": wire}
                        )
                        assert again.structured_content["code"] == "submission_terminated"
                    else:
                        assert result.structured_content["status"] == "accepted", result
                        assert "outcome" not in result.structured_content
                        assert result.structured_content["seed_id"] == seed_id
                        assert result.content[0].text == "Learning result is in structuredContent."
                        duplicate = await session.call_tool(
                            "submit_learning_result", {"seed_id": seed_id, "result": wire}
                        )
                        assert duplicate.structured_content == result.structured_content

        asyncio.run(invoke())
        Path(command[command.index("--output-last-message") + 1]).write_text(
            '{"status":"completed"}'
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(
        CodexCliConfig(), tool_runner=runner, mcp_tool_result_sink=tool_results.append
    )

    def drive(req, select, prepare):
        nonlocal discovery
        discovery = req
        return provider.run_learning_pass_with_tools(req, select, prepare)

    with patch.object(model, "run_learning_pass_with_tools", side_effect=drive):
        result = loop.run_pass_with_tools(frontier, request)
        assert result.provider_sessions == sessions == 1
        assert len(result.outcomes) == 2
        assert result.outcomes[1].disposition == (
            "admission_rejected" if reject_second else "no_candidate"
        )
        assert loop.run_pass_with_tools(frontier, request).replayed
    if reject_second:
        with connection_factory() as connection:
            row = connection.execute(
                "SELECT status, error_code, response_json IS NOT NULL FROM semantic_runs.attempts "
                "WHERE semantic_run_id=%s",
                (result.outcomes[1].seed_id,),
            ).fetchone()
        assert row == ("completed", "learning_submission_rejected", True)
    assert sessions == 1
    assert sum(item.get("tool") == "prepare_learning_question" for item in tool_results) == 1


def test_pass_replay_rejects_changed_context(pass_runtime):
    loop, frontier, request, model = pass_runtime(empty=True)
    loop.run_pass_with_tools(frontier, request)
    with pytest.raises(SemanticRunConflict, match="frozen context"):
        loop.run_pass_with_tools(
            frontier, request.model_copy(update={"fallback_owner_object_id": None})
        )
    assert model.sessions == 1


def test_explicit_rejection_cannot_settle_required_belief_maintenance(
    pass_runtime, connection_factory
):
    from fyralis.semantic_loop.scientific_learning import LearningHypothesisOutput

    loop, frontier, request, model = pass_runtime(stop="before_second")
    with pytest.raises(RuntimeError, match="second question"):
        loop.run_pass_with_tools(frontier, request)
    question = model.prepared[1]
    with connection_factory() as connection:
        target = connection.execute(
            "SELECT entry_version_id FROM semantic_runs.object_local_state_entry_versions "
            "WHERE formation_mode='synthesized'"
        ).fetchone()[0]
        # Exercise the terminal gate with an actual existing belief to maintain.
        connection.execute(
            "UPDATE semantic_runs.learning_seeds SET seed_json=jsonb_set("
            "seed_json, '{target_entry_version_id}', to_jsonb(%s::text)) WHERE seed_id=%s",
            (target, question.initial.seed_id),
        )
    with pytest.raises(SemanticRunConflict, match="targeted_learning_admission_unresolved"):
        question.reject(
            LearningHypothesisOutput(decision="no_candidate", reason="Rejected."),
            "Invalid observation",
        )
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT status, terminal_outcome FROM semantic_runs.learning_seeds WHERE seed_id=%s",
            (question.initial.seed_id,),
        ).fetchone() == ("testing", None)
        assert connection.execute(
            "SELECT status FROM semantic_runs.attempts WHERE semantic_run_id=%s",
            (question.initial.seed_id,),
        ).fetchone() == ("inflight",)
    assert question.outcome() is None


def test_inquiry_novelty_preflight_does_not_acknowledge_rejected_submission(
    connection_factory, instant, evidence_ledger, object_registry, tenant, monkeypatch
):
    class InquiryModel(ScientificModel):
        def run_learning_pass_with_tools(self, discovery, select, prepare):
            seed_id = select(self.discover_learning(discovery))[0]
            question = prepare(seed_id)
            output = self.test_learning_hypothesis(question.current())
            first = question.submit(output)
            assert first["status"] == "needs_inquiry_review"
            assert question.outcome() is None
            with connection_factory() as connection:
                assert connection.execute(
                    "SELECT status,response_json FROM semantic_runs.attempts "
                    "WHERE semantic_run_id=%s",
                    (seed_id,),
                ).fetchone() == ("inflight", None)
            assert question.submit(output)["status"] == "accepted"

    model = InquiryModel(investigate=True)
    loop, frontier, request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    original = loop._investigations.validate_opening
    calls = []

    def require_lookup(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            raise ValueError("Equivalent inquiry must be reviewed; use lookup_investigations")
        original(*args, **kwargs)

    monkeypatch.setattr(loop._investigations, "validate_opening", require_lookup)
    result = loop.run_pass_with_tools(frontier, request)
    assert result.outcomes[0].disposition == "investigation"
    assert len(calls) == 2
