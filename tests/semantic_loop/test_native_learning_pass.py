from unittest.mock import patch

import pytest

from fyralis.semantic_loop import learning_compat
from fyralis.semantic_loop.errors import SemanticRunConflict
from fyralis.semantic_loop.learning import LearningRunIndeterminate
from tests.goals.test_unified_goal_reasoning import postgres_database_url as postgres_database_url
from tests.support.learning_authored_replay import current_authored_arguments
from tests.support.semantic_loop_native_learning_effect import native_effect
from tests.support.semantic_loop_native_learning_pass import PassModel
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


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


@pytest.mark.parametrize("stop", [None, "tail", "ack_tail"])
def test_empty_pass_and_accepted_tail_failure(pass_runtime, stop):
    loop, frontier, request, model = pass_runtime(stop=stop, empty=True)
    if stop == "tail":
        with pytest.raises(RuntimeError, match="lost provider tail"):
            loop.run_pass_with_tools(frontier, request)
        # Completed native work is durable, but it does not erase a genuine
        # execution error. Replay reads that result without another provider.
        with patch.object(model, "run_learning_pass_with_tools", None):
            result = loop.run_pass_with_tools(frontier, request)
    else:
        result = loop.run_pass_with_tools(frontier, request)
    assert not result.outcomes and model.sessions == 1
    with patch.object(model, "run_learning_pass_with_tools", None):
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
        learning_compat.run_frontier_once(loop, frontier)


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

    with (
        patch.object(loop, "_acknowledge_batched_hypothesis_outputs", side_effect=lost_ack),
        pytest.raises(RuntimeError, match="lost second acknowledgement"),
    ):
        loop.run_pass_with_tools(frontier, request)
    with patch.object(model, "run_learning_pass_with_tools", None):
        result = loop.run_pass_with_tools(frontier, request)
    assert len(result.outcomes) == 2
    assert model.sessions == 1
    assert loop.run_pass_with_tools(frontier, request).replayed


@pytest.mark.parametrize(
    "reject_second", [False, "reference", "reference_corrected", "format", "capacity", "deadline"]
)
def test_actual_mcp_question_contacts_preserve_whole_pass(
    pass_runtime, connection_factory, reject_second, object_registry, evidence_ledger
):
    import asyncio
    import json
    import subprocess
    from pathlib import Path

    import httpx2
    from mcp.client.session import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    from fyralis.providers import CodexCliConfig, CodexCliProvider

    loop, frontier, request, model = pass_runtime()
    if reject_second == "capacity":
        from tests.semantic_loop.test_learning_publication_pending import full_pool

        free_slot = full_pool(loop, request, object_registry, evidence_ledger, connection_factory)
    sessions = 0
    completed_native_drivers = []
    discovery = None
    tool_results = []
    prepared_questions = {}

    def runner(command, prompt, workspace, timeout, environment, abort=None):
        nonlocal sessions
        sessions += 1
        from fyralis.providers.learning_wire import learning_effect_instructions
        from fyralis.semantic_loop.prompts import INQUIRY_SELECTION_GUIDANCE

        full_policy = learning_effect_instructions()
        if sessions == 1:
            assert INQUIRY_SELECTION_GUIDANCE in prompt
        assert "CONTINUOUS LEARNING PASS" in prompt
        assert "INVESTIGATION FIRST" in prompt
        assert prompt.count(full_policy) == 1
        assert prompt.count("A new empirical claim needs at least two") == 1
        assert "SUBMISSION SCHEMA" not in prompt
        assert "Publication assessment follows after material\ninspection or Search" in prompt
        assert "compare materially different mechanisms" in prompt
        assert "strongest unexamined alternative" in prompt
        assert "Test the original strongest competing explanation" in prompt
        assert "source_reads" in prompt
        assert "initial question is a starting point" in prompt
        assert "relevant comments or later updates" in prompt
        assert "qualifications outside selected quotes" in prompt
        assert "working explanation, uncertain link" in prompt
        enabled_prefix = "mcp_servers.fyralis_search.enabled_tools="
        enabled_tools = json.loads(
            next(c[len(enabled_prefix) :] for c in command if c.startswith(enabled_prefix))
        )
        assert "finish_learning_explanation" in enabled_tools
        assert (
            'mcp_servers.fyralis_search.tools.finish_learning_explanation.approval_mode="approve"'
            in command
        )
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
                    "read_learning_capabilities",
                    "publish_learning_capabilities",
                    "prepare_learning_question",
                    "read_learning_material",
                    "read_learning_evidence",
                    "read_learning_history",
                    "read_learning_source",
                    "finish_learning_explanation",
                    "search_state_history",
                    "submit_learning_result",
                }
                schemas = {
                    tool.name: tool.output_schema for tool in (await session.list_tools()).tools
                }

                def schema_branches(schema, root):
                    if "$ref" in schema:
                        assert schema["$ref"].startswith("#/$defs/")
                        schema = root["$defs"][schema["$ref"].rsplit("/", 1)[-1]]
                    yield schema
                    for branch in schema.get("anyOf", []):
                        yield from schema_branches(branch, root)

                for name, field in (
                    ("prepare_learning_question", "index"),
                    ("search_state_history", "index"),
                    ("read_learning_material", "entries"),
                ):
                    variants = list(schema_branches(schemas[name], schemas[name]))
                    assert any(
                        branch.get("properties", {}).get("status", {}).get("const")
                        == "material_page"
                        for branch in variants
                    )
                    schemas[name] = next(
                        branch for branch in variants if field in branch.get("properties", {})
                    )
                for name in ("prepare_learning_question", "search_state_history"):
                    assert "index" in schemas[name]["properties"]
                    assert "result" not in schemas[name]["properties"]
                assert "entries" in schemas["read_learning_material"]["properties"]
                if sessions == 1:
                    selected = await session.call_tool(
                        "select_learning_questions",
                        current_authored_arguments(
                            "select_learning_questions",
                            {
                                "result": handles.issue(
                                    model.discover_learning(discovery).model_dump(mode="json")
                                ),
                            },
                        ),
                    )
                    assert not selected.is_error, selected
                    assert selected.content[0].text == "Learning result is in structuredContent."
                    seed_ids = selected.structured_content["seed_ids"]
                    assert len(seed_ids) == 2
                else:
                    from types import SimpleNamespace

                    seed_ids = json.JSONDecoder().raw_decode(
                        prompt.split("Prepare and continue only these unfinished seed IDs: ", 1)[1]
                    )[0]
                    prepared = await session.call_tool(
                        "prepare_learning_question", {"seed_id": seed_ids[0], "view": "restore"}
                    )
                    assert not prepared.is_error, prepared
                    assert prepared.content[0].text == "Learning result is in structuredContent."
                    selected = SimpleNamespace(
                        structured_content={
                            "prepared_question": prepared.structured_content,
                        }
                    )
                initial_material = selected.structured_content["prepared_question"]
                mistaken_lookup = await session.call_tool(
                    "lookup_investigations",
                    {
                        "query": {
                            "seed_id": seed_ids[0],
                            "question": "What controls approval?",
                            "resolution_need": "A recorded approval decision.",
                            "focus_objects": ["O999999"],
                        }
                    },
                )
                assert mistaken_lookup.structured_content["status"] == "rejected"
                assert set(mistaken_lookup.structured_content["example_focus_object_ids"]) == {
                    o["object_id"] for o in initial_material["owners"]
                }
                inquiry_lookup = await session.call_tool(
                    "lookup_investigations",
                    {
                        "query": {
                            "seed_id": seed_ids[0],
                            "question": "What controls approval?",
                            "resolution_need": "A recorded approval decision.",
                        }
                    },
                )
                assert not inquiry_lookup.is_error, inquiry_lookup
                assert inquiry_lookup.structured_content["reference_authority"] == "reuse_only"

                catalog = {}
                source_catalog = {}
                goal_orientation = handles.issue(discovery.model_dump(mode="json")).get(
                    "goal_context"
                )

                def verify_delivery(delivered, expected_context):
                    nonlocal goal_orientation
                    from fyralis.providers.learning_material import material_context

                    expected = handles.issue(
                        material_context(expected_context).model_dump(mode="json")
                    )
                    expected_index = {e["entry_version_id"]: e for e in expected.pop("index")}
                    expected.pop("index_update")
                    expected["source_searches_update"] = (
                        "replace" if delivered["index_update"] == "replace" else "append"
                    )
                    sources = source_catalog.setdefault(delivered["seed_id"], [])
                    sources.extend(delivered["source_searches"])
                    assert sources == expected.pop("source_searches")
                    expected.pop("eligible_entry_version_ids")
                    expected.pop("goal_context_update")
                    if delivered["goal_context_update"] == "replace":
                        goal_orientation = delivered.get("goal_context")
                    else:
                        assert "goal_context" not in delivered
                    assert goal_orientation == expected.pop("goal_context", None)
                    assert delivered["index_update"] in {"merge", "replace"}
                    if delivered["index_update"] == "replace":
                        catalog.clear()
                    else:
                        assert delivered["index_update"] == "merge"
                    # Resumed questions can include complete selected records inline;
                    # their index metadata is deliberately not resent in the delta.
                    for entry in delivered.get("selected_entries", []):
                        identifier = entry["entry_version_id"]
                        catalog[identifier] = expected_index[identifier]
                    assert delivered["eligible_entry_version_ids"] == list(expected_index)
                    assert delivered["index"] == [
                        e for key, e in expected_index.items() if catalog.get(key) != e
                    ]
                    catalog.update((e["entry_version_id"], e) for e in delivered["index"])
                    assert {
                        key: catalog[key] for key in delivered["eligible_entry_version_ids"]
                    } == expected_index
                    assert {key: delivered[key] for key in expected} == expected

                assert len(seed_ids) == (2 if sessions == 1 else 1)
                for index, seed_id in enumerate(seed_ids[:1], start=sessions - 1):
                    prepared_context = selected.structured_content["prepared_question"]
                    assert prepared_context["seed_id"] == seed_id
                    assert "submission_schema" in prepared_context
                    assert full_policy not in prepared_context["publication_instructions"]
                    assert (
                        "A new empirical claim needs at least two"
                        not in prepared_context["publication_instructions"]
                    )
                    if index == 1 and reject_second == "deadline":
                        return "deadline"
                    canonical_seed_id = tuple(prepared_questions)[index]
                    _, initial_context = loop._load_learning_conversation(
                        request, canonical_seed_id
                    )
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
                        {
                            "seed_id": seed_id,
                            "questions": ["rollback ownership readiness"],
                            "rationale": "Ownership may differ from checksum readiness.",
                        },
                    )
                    assert not found.is_error, found
                    _, context = loop._load_learning_conversation(request, canonical_seed_id)
                    assert context.search_rounds[-1].rationale == (
                        "Ownership may differ from checksum readiness."
                    )
                    verify_delivery(found.structured_content, context)
                    assert context.search_rounds[-1].breadth is None
                    if index and reject_second != "capacity":
                        assert context.active_synthesized_entries
                    early = await session.call_tool(
                        "submit_learning_result", {"seed_id": seed_id, "result": {}}
                    )
                    assert "finish_learning_explanation" in str(early)
                    checkpoint = await session.call_tool(
                        "finish_learning_explanation",
                        {
                            "seed_id": seed_id,
                            "explanation": (
                                "Full provisional explanation with source qualifications."
                            ),
                        },
                    )
                    assert not checkpoint.is_error
                    assert "explanation" not in checkpoint.structured_content
                    assert "publication_instructions" not in checkpoint.structured_content
                    assert "submission_schema" not in checkpoint.structured_content
                    _, checkpoint_context = loop._load_learning_conversation(
                        request, canonical_seed_id
                    )
                    assert checkpoint_context.working_explanation == (
                        "Full provisional explanation with source qualifications."
                    )
                    model.write = index == 0
                    model.investigate = (reject_second == "capacity" and index == 0) or (
                        reject_second in {"reference", "reference_corrected"} and index == 1
                    )
                    output = model.test_learning_hypothesis(context)
                    wire = native_effect(output, context)
                    wire = handles.issue(wire)
                    if index == 1 and reject_second == "reference":
                        wire["observations"][0]["quote"] = "Invented fact."
                    corrected_reference = None
                    if index == 1 and reject_second == "reference_corrected":
                        corrected_reference = wire["observations"][0]["entry_version_id"]
                        # An issued learned target cannot become observed case support.
                        wire["observations"][0]["entry_version_id"] = handles.issue(
                            {
                                "entry_version_id": (
                                    context.active_synthesized_entries[0].entry_version_id
                                )
                            }
                        )["entry_version_id"]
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
                        observation = (
                            wire["observations"][0]
                            if wire["decision"] == "investigation"
                            else wire["assessment"]["cases"][0]["observations"][0]
                        )
                        original_quote = observation["quote"]
                        observation["quote"] = "Unsupported shortened quotation."
                        submission = {"seed_id": seed_id, "result": wire}
                        if reject_second == "capacity":
                            submission["explanation"] = (
                                "The selected ownership observations warrant a qualified inquiry; "
                                "the remaining comparison must wait for relevant releases."
                            )
                        correction = await session.call_tool("submit_learning_result", submission)
                        assert correction.structured_content["code"] == (
                            "learning_quote_reassessment_required"
                        )
                        assert correction.structured_content["remaining_repairs"] == 1
                        observation["quote"] = original_quote
                        if wire["decision"] == "investigation":
                            wire["reason"] += " This is a bounded comparison."
                        else:
                            wire["proposal"]["text"] += " This is a bounded comparison."
                    else:
                        submission = {"seed_id": seed_id, "result": wire}
                    result = await session.call_tool("submit_learning_result", submission)
                    if corrected_reference is not None:
                        feedback = result.structured_content
                        assert feedback["status"] == "rejected", {
                            key: feedback.get(key)
                            for key in ("status", "code", "pending_reads", "instruction")
                        }
                        assert feedback["remaining_repairs"] == 1
                        assert "rejected_effect" not in feedback["repair"]
                        assert "rejected_response_json" not in feedback["repair"]
                        assert (
                            feedback["submission_schema"]["title"] == "learning-reference-patch-v1"
                        )
                        issue = feedback["repair"]["issues"][0]
                        assert (
                            issue["path"] == "/assessment/cases/0/observations/0/entry_version_id"
                        )
                        assert corrected_reference in issue["issued_references"]
                        submission = {
                            "seed_id": seed_id,
                            "result": {
                                "replacements": [
                                    {"path": issue["path"], "replacement": corrected_reference}
                                ],
                            },
                        }
                        result = await session.call_tool("submit_learning_result", submission)
                    if index == 1 and reject_second == "reference":
                        assert result.structured_content["remaining_repairs"] == 1
                        # A second invalid quote settles rejection rather than reopening repair.
                        result = await session.call_tool(
                            "submit_learning_result", {"seed_id": seed_id, "result": wire}
                        )
                    if index == 1 and reject_second in {"reference", "format"}:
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
                        expected_status = (
                            "publication_pending"
                            if reject_second == "capacity" and index == 0
                            else "accepted"
                        )
                        assert result.structured_content["status"] == expected_status, result
                        if expected_status == "publication_pending":
                            assert result.structured_content["code"] == "inquiry_capacity_pending"
                            _, combined = loop._load_learning_conversation(
                                request, canonical_seed_id
                            )
                            assert combined.working_explanation == submission["explanation"]
                        assert "outcome" not in result.structured_content
                        assert result.structured_content["seed_id"] == seed_id
                        assert result.content[0].text == "Learning result is in structuredContent."
                        duplicate = await session.call_tool("submit_learning_result", submission)
                        # Canonical acknowledgments replay exactly; clocks are fresh per call.
                        before = result.structured_content["session_time_budget"]
                        after = duplicate.structured_content["session_time_budget"]
                        assert after["limit_seconds"] == before["limit_seconds"]
                        assert after["elapsed_seconds"] >= before["elapsed_seconds"]
                        assert after["remaining_seconds"] <= before["remaining_seconds"]
                        duplicate = duplicate.model_copy(
                            update={
                                "structured_content": {
                                    **duplicate.structured_content,
                                    "session_time_budget": before,
                                }
                            }
                        )
                        assert duplicate.structured_content == result.structured_content

        if asyncio.run(invoke()) == "deadline":
            from fyralis.providers.codex_transport import CodexCliTimeout

            raise CodexCliTimeout("controlled terminated-provider deadline")
        completed_native_drivers.append(True)
        Path(command[command.index("--output-last-message") + 1]).write_text(
            '{"status":"completed"}'
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(
        CodexCliConfig(), tool_runner=runner, mcp_tool_result_sink=tool_results.append
    )

    def drive(req, select, prepare, *, resume_seed_ids=None):
        nonlocal discovery
        discovery = req

        def prepare_selected(canonical_seed_id):
            question = prepare(canonical_seed_id)
            prepared_questions[canonical_seed_id] = question
            return question

        return provider.run_learning_pass_with_tools(
            req, select, prepare_selected, resume_seed_ids=resume_seed_ids
        )

    with patch.object(model, "run_learning_pass_with_tools", side_effect=drive):
        result = loop.run_pass_with_tools(frontier, request)
        assert result.provider_sessions == sessions == 1
        assert result.status == "budget_paused" and len(result.outcomes) == 1
        first_outcome = result.outcomes[0]
        result = loop.run_pass_with_tools(frontier, request, resume_budget_paused=True)
        assert result.provider_sessions == sessions == 2
        assert result.outcomes[0].model_dump(exclude={"replayed"}) == first_outcome.model_dump(
            exclude={"replayed"}
        )
        if reject_second != "capacity":
            assert result.outcomes[0].replayed
        if reject_second == "deadline":
            assert result.status == "budget_paused" and len(result.outcomes) == 1
            accepted = result.outcomes[0]
            with connection_factory() as connection:
                checkpoint = connection.execute(
                    "SELECT budget_checkpoint FROM semantic_runs.learning_passes "
                    "WHERE learning_run_id=%s",
                    (str(frontier.learning_run_id),),
                ).fetchone()[0]
            assert checkpoint["reason"] == "time_budget"
            assert checkpoint["pending_tool"]["tool"] == "provider_deadline"
            assert not loop.recovery_blockers(
                request.principal, request.learning_scope, (frontier.learning_run_id,)
            )
            assert loop.run_pass_with_tools(frontier, request).status == "budget_paused"
            assert sessions == 2

            def resume(req, select, prepare, *, resume_seed_ids):
                assert resume_seed_ids == result.paused_seed_ids
                assert len(resume_seed_ids) == 1 and accepted.seed_id not in resume_seed_ids
                question = prepare(resume_seed_ids[0])
                model.write = False
                output = model.test_learning_hypothesis(question.current())
                question.explain(output.reason)
                question.submit(output)

            with patch.object(model, "run_learning_pass_with_tools", side_effect=resume):
                completed = loop.run_pass_with_tools(frontier, request, resume_budget_paused=True)
            assert completed.status == "completed"
            assert completed.outcomes[0] == accepted.model_copy(update={"replayed": True})
            assert len(completed.outcomes) == 2 and completed.provider_sessions == 3
            return
        assert len(result.outcomes) == 2
        assert result.outcomes[1].disposition == (
            "admission_rejected"
            if reject_second in {"reference", "format"}
            else "investigation"
            if reject_second == "reference_corrected"
            else "no_candidate"
        )
        assert loop.run_pass_with_tools(frontier, request).replayed
    if reject_second == "capacity":
        assert result.status == "publication_pending"
        free_slot()
        result = loop.run_pass_with_tools(frontier, request)
        assert result.status == "completed" and result.outcomes[0].disposition == "investigation"
    if reject_second in {"reference", "format"}:
        with connection_factory() as connection:
            row = connection.execute(
                "SELECT status, error_code, response_json IS NOT NULL FROM semantic_runs.attempts "
                "WHERE semantic_run_id=%s",
                (result.outcomes[1].seed_id,),
            ).fetchone()
        assert row == ("completed", "learning_submission_rejected", True)
    assert sessions == 2
    assert completed_native_drivers == [True, True]
    results = [item for item in tool_results if item.get("event") == "learning_tool_result"]
    assert sum(item.get("tool") == "prepare_learning_question" for item in results) == 1
    checkpoints = [
        item
        for item in tool_results
        if item.get("event") == "learning_tool_arguments"
        and item.get("tool") == "finish_learning_explanation"
    ]
    assert checkpoints
    assert all(item["arguments"]["explanation"] for item in checkpoints)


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
            assert question.explain is not None
            question.explain("The full provisional account.")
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


def test_native_search_persists_working_explanation(pass_runtime):
    loop, frontier, request, model = pass_runtime()
    original = model.run_learning_pass_with_tools

    def run(discovery, select, prepare):
        def prepare_with_search(seed_id):
            question = prepare(seed_id)
            question.search(
                ("rollback ownership",), rationale="Compare ownership with checksum failure."
            )
            assert (
                question.current().search_rounds[0].rationale
                == "Compare ownership with checksum failure."
            )
            _, saved = loop._load_learning_conversation(request, seed_id)
            assert saved.search_rounds[0].rationale == question.current().search_rounds[0].rationale
            return question

        original(discovery, select, prepare_with_search)

    model.run_learning_pass_with_tools = run
    assert len(loop.run_pass_with_tools(frontier, request).outcomes) == 2


def test_empty_frontier_uses_no_provider_session(pass_runtime):
    from fyralis.foundation import RunId

    loop, frontier, request, model = pass_runtime()
    loop.run_pass_with_tools(frontier, request)
    empty = frontier.model_copy(update={"learning_run_id": RunId("empty-native-frontier")})
    outcome = loop.run_pass_with_tools(empty, request)
    assert outcome.provider_sessions == 0
    assert not outcome.outcomes
    assert loop.run_pass_with_tools(empty, request).replayed
    assert model.sessions == 1


def test_scripted_provider_supports_default_native_pass(pass_runtime):
    from fyralis.providers import ScriptedProvider
    from fyralis.semantic_loop import LearningDiscoveryOutput

    loop, frontier, request, _ = pass_runtime()
    scripted = ScriptedProvider((), learning_discovery_responses=(LearningDiscoveryOutput(),))
    loop._model = scripted
    result = loop.run_pass_with_tools(frontier, request)
    assert not result.outcomes
    assert len(scripted.learning_discovery_requests) == 1
    assert loop.run_pass_with_tools(frontier, request).replayed
    assert len(scripted.learning_discovery_requests) == 1


def test_native_publication_preserves_long_working_explanation(pass_runtime):
    loop, frontier, request, model = pass_runtime()
    original = model.test_learning_hypothesis
    reason = "Ownership qualifies readiness without establishing sufficiency or causality. " * 30

    def explain(context):
        return original(context).model_copy(update={"reason": reason})

    model.test_learning_hypothesis = explain
    result = loop.run_pass_with_tools(frontier, request)
    assert result.outcomes[0].disposition == "learned_belief"
    assert reason in result.outcomes[0].reason
    assert (
        loop.run_pass_with_tools(frontier, request).outcomes[0].reason == result.outcomes[0].reason
    )
    assert model.sessions == 1


def test_explanation_checkpoint_survives_search_and_publication(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    explanation = "A complete source-grounded account with unresolved conditions. " * 40

    class CheckpointModel(ScientificModel):
        def run_learning_pass_with_tools(self, discovery, select, prepare):
            seed_id = select(self.discover_learning(discovery))[0]
            question = prepare(seed_id)
            output = self.test_learning_hypothesis(question.current())
            with pytest.raises(ValueError, match="explanation"):
                question.submit(output)
            assert question.explain is not None
            question.explain(explanation)
            question.search(("rollback ownership",))
            assert question.current().working_explanation == explanation
            current = question.current()
            # A Search is not a semantic verdict. Retain the draft, then judge
            # the final result against all material currently prepared.
            assert current.explanation_search_count is None
            question.submit(self.test_learning_hypothesis(current))
            with pytest.raises(SemanticRunConflict, match="acknowledged"):
                question.explain("Changed after acceptance")

    model = CheckpointModel(investigate=True)
    loop, frontier, request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    result = loop.run_pass_with_tools(frontier, request)
    assert result.outcomes[0].disposition == "investigation"
    assert explanation in result.outcomes[0].reason
    with connection_factory() as c:
        rows = c.execute("SELECT materiality FROM semantic_runs.investigations").fetchall()
        assert any(explanation in row[0] for row in rows)
    assert loop.run_pass_with_tools(frontier, request).replayed


def test_deadline_before_acknowledged_research_remains_indeterminate(pass_runtime):
    from fyralis.providers import CodexCliConfig, CodexCliProvider
    from fyralis.providers.codex_transport import CodexCliTimeout

    loop, frontier, request, _ = pass_runtime()
    calls = []

    def timeout(*args):
        calls.append(True)
        raise CodexCliTimeout("before acknowledged research")

    loop._model = CodexCliProvider(CodexCliConfig(), tool_runner=timeout)
    with pytest.raises(CodexCliTimeout):
        loop.run_pass_with_tools(frontier, request)
    assert calls == [True]
    assert loop.recovery_blockers(
        request.principal, request.learning_scope, (frontier.learning_run_id,)
    )


@pytest.mark.parametrize("targeted", [False, True])
@pytest.mark.parametrize("rated", [False, True])
def test_native_effect_fixture_preserves_optional_rating_through_mcp(targeted, rated):
    """The fixture producer must obey the actual tool contract before domain admission."""
    import asyncio

    import httpx2
    from jsonschema import Draft202012Validator
    from mcp.client.session import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
    from fyralis.providers.learning_wire import decode_learning_effect, learning_effect_schema
    from fyralis.semantic_loop import CapabilityAssessment
    from fyralis.semantic_loop.scientific_learning import validate_learning_assessment_references
    from tests.providers.test_learning_effect_wire import _admit, _context, _learned_effect

    context = _context(target=targeted)
    authored, issues = decode_learning_effect(
        {"result": _learned_effect(change="retained" if targeted else "new")}, context
    )
    assert authored is not None and not issues and authored.proposal is not None
    rating = CapabilityAssessment(strength="moderate", confidence="low") if rated else None
    authored = authored.model_copy(
        update={"proposal": authored.proposal.model_copy(update={"capability": rating})}
    )
    effect = native_effect(authored, context)
    assert effect["proposal"].get("capability") == (
        rating.model_dump(mode="json") if rating is not None else None
    )
    calls = []

    def submit(payload):
        decoded, errors = decode_learning_effect({"result": payload["result"]}, context)
        assert decoded is not None and not errors
        validate_learning_assessment_references(context, decoded)
        assert not _admit(decoded, context).rejection_reasons
        assert decoded.proposal.capability == rating
        assert decoded.proposal.target_entry_version_id == ("learned" if targeted else None)
        calls.append(decoded)
        return {"status": "accepted"}

    with CodexSearchMcpServer(
        None,
        learning_pass_tools={
            "submit_learning_result": submit,
            "learning_submission_schema": lambda _: learning_effect_schema(context=context),
        },
    ) as server:

        async def drive():
            async with (
                httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as client,
                streamable_http_client(server.url, http_client=client) as streams,
                ClientSession(*streams) as session,
            ):
                await session.initialize()
                malformed = {**effect, "proposal": dict(effect["proposal"])}
                malformed["proposal"]["capability"] = {
                    "strength": "invented-rating",
                    "confidence": "low",
                }
                schema = next(
                    tool.input_schema
                    for tool in (await session.list_tools()).tools
                    if tool.name == "submit_learning_result"
                )
                # list_tools is the transport shell. The prepared question owns
                # the inner contract also used by actual call-time validation.
                schema["properties"]["result"] = learning_effect_schema(context=context)
                # The current contract permits no rating. An explicit rating still
                # must be valid; canonical decoding preserves either exact meaning.
                assert list(
                    Draft202012Validator(schema).iter_errors(
                        {"seed_id": "seed", "result": malformed}
                    )
                )
                assert not calls
                accepted = await session.call_tool(
                    "submit_learning_result", {"seed_id": "seed", "result": effect}
                )
                assert not accepted.is_error
                assert accepted.structured_content == {"status": "accepted"}

        asyncio.run(drive())
    assert len(calls) == 1
