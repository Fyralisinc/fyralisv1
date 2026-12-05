"""Native Goal assessment -> Next from one external conversation, without provider launches."""

import json
import os
import time
import uuid
from contextlib import closing

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import make_conninfo

from fyralis.app.goal_reasoning import GoalReasoningSession, goal_update_steps
from scripts.migrate import apply_migrations
from tests.goals.test_goal_next_maintenance import maintained as maintained
from tests.support.answer_basis import authored_answer


@pytest.fixture
def postgres_database_url(tmp_path):
    name = "fyralis_test_" + uuid.uuid4().hex[:12]
    admin_dsn = os.environ.get("FYRALIS_TEST_ADMIN_DSN", "postgresql:///postgres")
    with psycopg.connect(admin_dsn, autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        oid = connection.execute(
            "SELECT oid FROM pg_database WHERE datname=%s", (name,)
        ).fetchone()[0]
    from pathlib import Path

    receipt = (
        Path(os.environ.get("FYRALIS_TEST_RECEIPTS", str(tmp_path))) / "test-owned-databases.jsonl"
    )
    with receipt.open("a") as stream:
        stream.write(
            json.dumps(
                {
                    "database": name,
                    "oid": oid,
                    "source": None,
                    "purpose": "empty native unification fixture",
                }
            )
            + "\n"
        )
    dsn = make_conninfo(admin_dsn, dbname=name)
    try:
        with psycopg.connect(dsn) as connection:
            apply_migrations(connection)
        yield dsn
    finally:
        with psycopg.connect(admin_dsn, autocommit=True) as connection:
            assert connection.execute(
                "SELECT oid FROM pg_database WHERE datname=%s", (name,)
            ).fetchone() == (oid,)
            for _ in range(40):
                clients = connection.execute(
                    "SELECT pid FROM pg_stat_activity WHERE datid=%s", (oid,)
                ).fetchall()
                if not clients:
                    break
                time.sleep(0.05)
            assert not clients, (name, oid, clients)
            connection.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))
            assert (
                connection.execute(
                    "SELECT oid FROM pg_database WHERE datname=%s", (name,)
                ).fetchone()
                is None
            )


def test_external_gap_next_and_replay_use_native_publication_without_launching_provider(maintained):
    app, model, reader, goal = maintained
    request = app.goal_gaps.request_refresh(reader, goal.goal_id, "unified-native-core")

    def program():
        return goal_update_steps(app.goal_gaps, app.goal_next, reader, (request.refresh_id,))

    sessions = 0
    with closing(GoalReasoningSession(app.answering, app.semantic_loop, program())) as session:
        sessions += 1
        kinds = []
        while session.turn is not None:
            turn = session.turn.request
            kinds.append("next" if turn.goal_next_context is not None else "gap")
            # Simulate responses from the already-open Learning conversation. Calling deliberate
            # here is the fixture's controlled answer function, not a provider/transport launch.
            session.accept(model.deliberate(turn))
        assert session.completed
        assert session.result[0]["gap"]["status"] == "completed"
        assert session.result[0]["next"]["status"] == "completed"
        assert kinds == ["gap", "gap", "next", "next"]
    assert sessions == 1
    before = len(model.requests)
    with closing(GoalReasoningSession(app.answering, app.semantic_loop, program())) as replay:
        assert replay.completed and replay.turn is None
    assert len(model.requests) == before
    with app.connect() as connection:
        assert connection.execute("SELECT count(*) FROM semantic_runs.goal_entries").fetchone() == (
            1,
        )
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.goal_next_runs WHERE status='completed'"
        ).fetchone() == (1,)
    assert app.goal_gaps.get(reader, goal.goal_id).goal == goal
    from fyralis.answering import PostgresGoalGapStore

    store = PostgresGoalGapStore(app.connect)
    prior = store.history(reader, goal.goal_id, limit=1).assessments[0]
    expected_sources = {
        c.evidence_id for segment in prior.released.answer.segments for c in segment.citations
    }
    followup = app.goal_gaps.request_refresh(reader, goal.goal_id, "unified-retained-originals")
    with closing(
        GoalReasoningSession(
            app.answering,
            app.semantic_loop,
            goal_update_steps(app.goal_gaps, app.goal_next, reader, (followup.refresh_id,)),
        )
    ) as renewed:
        frozen = store.get_refresh(reader, followup.refresh_id).frozen_request
        assert expected_sources <= set(frozen.question_request.context_evidence_ids)
        current, original = frozen.question_request.config, app.goal_gaps._config
        assert current.bootstrap_max_characters >= original.bootstrap_max_characters
        assert (
            current.bootstrap_max_characters
            + current.max_search_rounds * current.search_max_characters
            <= original.bootstrap_max_characters
            + min(original.max_search_rounds, 2) * original.search_max_characters
        )
        while renewed.turn is not None:
            renewed.accept(model.deliberate(renewed.turn.current_turn()))
        assert renewed.completed


@pytest.mark.parametrize(
    "correct_native_mistake",
    [
        False,
        True,
        "gap_reference",
        "next_basis",
        "citation_reference",
        "reworded_reference",
    ],
)
def test_same_provider_session_exposes_native_goal_tools_and_publishes_both(
    maintained,
    correct_native_mistake,
    monkeypatch,
):
    import asyncio
    import json
    import subprocess
    from pathlib import Path

    import httpx2
    from mcp.client.session import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    from fyralis.providers import CodexCliConfig, CodexCliProvider
    from fyralis.providers.wire_references import IssuedReferenceError

    if correct_native_mistake == "reworded_reference":
        monkeypatch.setattr(
            IssuedReferenceError, "__str__", lambda self: "Please revise this input."
        )

    app, model, reader, goal = maintained
    queued = app.goal_gaps.request_refresh(reader, goal.goal_id, "native-mcp")
    native = GoalReasoningSession(
        app.answering,
        app.semantic_loop,
        goal_update_steps(
            app.goal_gaps,
            app.goal_next,
            reader,
            (queued.refresh_id,),
        ),
    )
    calls = 0
    receipts = []

    def wire(value):
        if isinstance(value, dict):
            if set(value) == {"kind", "token"}:
                return value["token"]
            return {key: wire(item) for key, item in value.items()}
        if isinstance(value, list):
            return [wire(item) for item in value]
        return value

    def runner(command, prompt, workspace, timeout, environment, abort=None):
        nonlocal calls
        calls += 1
        assert 0 < timeout <= 2 * CodexCliConfig().timeout_seconds
        prefix = "mcp_servers.fyralis_search.url="
        url = json.loads(next(c[len(prefix) :] for c in command if c.startswith(prefix)))
        for name in (
            "read_goal_reasoning",
            "read_goal_source",
            "search_goal_reasoning",
            "submit_goal_reasoning",
        ):
            assert f"mcp_servers.fyralis_search.tools.{name}.output_token_limit=65536" in command

        async def invoke():
            async with (
                httpx2.AsyncClient(
                    headers={"Authorization": "Bearer " + next(iter(environment.values()))}
                ) as client,
                streamable_http_client(url, http_client=client) as streams,
                ClientSession(*streams) as session,
            ):
                await session.initialize()
                listed = (await session.list_tools()).tools
                submit_tool = next(tool for tool in listed if tool.name == "submit_goal_reasoning")
                assert "result" in submit_tool.input_schema["properties"]
                names = {tool.name for tool in listed}
                assert {"read_goal_reasoning", "submit_goal_reasoning"} <= names
                first = await session.call_tool("read_goal_reasoning", {})
                assert first.structured_content["status"] == "pending"
                active_schema = first.structured_content["response_schema"]
                variants = active_schema["properties"]["calls"]["items"]
                segment = next(
                    row["properties"]["segments"]["items"]["properties"]
                    for row in variants.get("anyOf", [variants])
                    if row["properties"]["tool"].get("const") == "answer"
                )
                citation_field = "basis" if "basis" in segment else "citation_handles"
                assert segment["factual"]["type"] == "boolean"
                assert segment[citation_field]["items"]["type"] == "string"

                async def submit_answer(value):
                    return await session.call_tool(
                        "submit_goal_reasoning",
                        {"result": authored_answer(value, active_schema)},
                    )

                repeated = await session.call_tool("read_goal_reasoning", {})
                assert repeated.structured_content["context_delta"] == {}
                assert repeated.structured_content["record_catalog_delta"] == {}
                restored = await session.call_tool("read_goal_reasoning", {"view": "restore"})
                assert (
                    restored.structured_content["context_delta"]
                    == first.structured_content["context_delta"]
                )
                assert (
                    restored.structured_content["record_catalog_delta"]
                    == first.structured_content["record_catalog_delta"]
                )
                assert "full current snapshot" in restored.structured_content["instruction"]
                assert "response_schema" in restored.structured_content
                assert "guidance" in restored.structured_content
                if correct_native_mistake:
                    bad = await session.call_tool(
                        "submit_goal_reasoning", {"result": {"calls": []}}
                    )
                    assert bad.structured_content["status"] == "rejected"
                    assert "response_schema" in bad.structured_content
                malformed = await session.call_tool(
                    "search_goal_reasoning", {"questions": ["evidence:h_not_a_query"]}
                )
                assert malformed.structured_content["status"] == "rejected"
                assert "issued Evidence handle" in malformed.structured_content["reason"]
                malformed_call = await session.call_tool(
                    "submit_goal_reasoning",
                    {
                        "result": {
                            "calls": [
                                {"tool": "search_memory", "questions": ["evidence:h_not_a_query"]}
                            ]
                        }
                    },
                )
                assert malformed_call.structured_content["status"] == "rejected"
                assert "issued Evidence handle" in malformed_call.structured_content["reason"]
                mistaken = False
                exact_read_verified = False
                unread_checked = False
                revoked_checked = False
                next_snapshot_checked = False
                while native.turn is not None:
                    if (
                        native.turn.current_turn().goal_next_context is not None
                        and not next_snapshot_checked
                    ):
                        restored = await session.call_tool(
                            "read_goal_reasoning", {"view": "restore"}
                        )
                        again = await session.call_tool("read_goal_reasoning", {"view": "restore"})
                        active_schema = restored.structured_content["response_schema"]
                        context = restored.structured_content["context_delta"]
                        assert context["goal_next_context"]["replace"]["gap_assessment_id"] == (
                            native.turn.current_turn().goal_next_context.gap_assessment_id
                        )
                        assert again.structured_content["context_delta"] == context
                        assert again.structured_content["response_schema"]
                        next_snapshot_checked = True
                    model.uncited_basis = (
                        correct_native_mistake
                        and not mistaken
                        and native.turn.current_turn().goal_next_context is not None
                    )
                    response = model.deliberate(native.turn.current_turn())
                    mistaken = mistaken or model.uncited_basis
                    if response.calls[0].tool == "search_memory":
                        questions = list(response.calls[0].questions)
                        exact = next(iter(native.turn.current_turn().model_evidence_handles), None)
                        if exact is not None:
                            questions.insert(0, str(exact))
                        if native.turn.current_turn().max_questions_per_search == 4:
                            questions.extend(
                                f"Additional original finding detail {i}"
                                for i in range(4 - len(questions))
                            )
                        result = await session.call_tool(
                            "submit_goal_reasoning"
                            if correct_native_mistake
                            else "search_goal_reasoning",
                            {
                                "result": {
                                    "calls": [{"tool": "search_memory", "questions": questions}]
                                }
                            }
                            if correct_native_mistake
                            else {"questions": questions},
                        )
                        assert not result.is_error, result
                        assert result.structured_content["status"] == "pending"
                        if not native.turn.current_turn().remaining_search_rounds:
                            supplied = result.structured_content[
                                "initial_originals_to_check_before_answer"
                            ]
                            assert {item["handle"] for item in supplied} == {
                                item.handle.token
                                for item in native.turn.current_turn().context.visible_evidence
                            }
                            assert all(item["characters"] for item in supplied)
                            assert [item["characters"] for item in supplied] == sorted(
                                item["characters"] for item in supplied
                            )
                        if exact is not None:
                            assert any(
                                item.handle == exact
                                for context in (
                                    native.turn.current_turn().context,
                                    *(s.results for s in native.turn.current_turn().search_results),
                                )
                                for item in context.visible_evidence
                            )
                            found = native.turn.current_turn().search_results[-1]
                            assert found.request.questions[0] == str(exact)
                            assert exact in found.information_needs[0].relevant_handles
                            exact_read_verified = True
                        # A stale model request must receive actionable feedback without
                        # terminating the native question or spending another Search round.
                        from fyralis.semantic_loop import SemanticToolName

                        while (
                            SemanticToolName.SEARCH_MEMORY
                            in native.turn.current_turn().allowed_tools
                        ):
                            extra = await session.call_tool(
                                "search_goal_reasoning",
                                {"questions": list(response.calls[0].questions)},
                            )
                            assert not extra.is_error, extra
                        before = native.turn.current_turn()
                        rejected = await session.call_tool(
                            "search_goal_reasoning", {"questions": ["One more original"]}
                        )
                        assert rejected.structured_content["status"] == "rejected"
                        assert "already delivered" in rejected.structured_content["reason"]
                        assert native.turn.current_turn() == before
                        continue
                    output = wire(response.model_dump(mode="json"))
                    output = {
                        "calls": [
                            {k: v for k, v in call.items() if v is not None}
                            for call in output["calls"]
                        ]
                    }
                    # The domain model omits empty optional arrays in saved JSON;
                    # the registered native tool requires this explicit wire field.
                    for call in output["calls"]:
                        for segment in call.get("segments", ()):
                            segment.setdefault("state_entry_version_ids", [])
                    gap = output["calls"][0].get("goal_gap")
                    if gap is not None and not gap["conditions"]:
                        segment = output["calls"][0]["segments"][0]
                        gap["conditions"] = [
                            {
                                "label": "Certificate issuance",
                                "summary": segment["text"],
                                "status": "unknown",
                                "basis_evidence": segment["citation_handles"],
                                "interventions": [],
                            }
                        ]
                    if not unread_checked:
                        before = native.turn.current_turn()
                        rejected = await submit_answer(output)
                        assert rejected.structured_content["status"] == "rejected"
                        assert "read_goal_source" in rejected.structured_content["reason"]
                        assert native.turn.current_turn() == before
                        unread_checked = True
                    turn = native.turn.current_turn()
                    sources = {
                        item.handle: item
                        for context in (turn.context, *(s.results for s in turn.search_results))
                        for item in context.visible_evidence
                    }
                    for item in sources.values():
                        if not revoked_checked and item in turn.context.visible_evidence:
                            exposed = app.retrieval.expose(reader.tenant_id, reader, turn.context)
                            eid = next(
                                e.evidence_id for e in exposed.evidence if e.handle == item.handle
                            )
                            with app.connect() as connection:
                                connection.execute(
                                    "UPDATE evidence.items SET access_compartments=ARRAY['hidden'] "
                                    "WHERE evidence_id=%s",
                                    (str(eid),),
                                )
                            try:
                                denied = await session.call_tool(
                                    "read_goal_source", {"source": item.handle.token}
                                )
                                assert denied.structured_content["status"] == "rejected"
                            finally:
                                with app.connect() as connection:
                                    connection.execute(
                                        "UPDATE evidence.items "
                                        "SET access_compartments=ARRAY[]::text[] "
                                        "WHERE evidence_id=%s",
                                        (str(eid),),
                                    )
                            revoked_checked = True
                        continuation = None
                        text = ""
                        while True:
                            page = await session.call_tool(
                                "read_goal_source",
                                {
                                    "source": item.handle.token,
                                    "continuation": continuation,
                                },
                            )
                            assert not page.is_error, page
                            body = page.structured_content
                            assert body.get("status") != "rejected", body
                            assert len(body["content"]) <= 4000
                            text += body["content"]
                            continuation = body["continuation"]
                            if continuation is None:
                                break
                        assert text == item.content
                    if native.turn.current_turn().context.source_context and correct_native_mistake:
                        import copy

                        source = native.turn.current_turn().context.source_context[0].handle.token
                        mistaken_output = copy.deepcopy(output)
                        if mistaken_output["calls"][0].get("segments"):
                            gap = mistaken_output["calls"][0].get("goal_gap")
                            if gap is not None:
                                if correct_native_mistake in {
                                    "gap_reference",
                                    "reworded_reference",
                                }:
                                    gap["conditions"][0]["basis_evidence"] = ["h_653666f5c5c?"]
                                elif correct_native_mistake == "citation_reference":
                                    mistaken_output["calls"][0]["segments"][0][
                                        "citation_handles"
                                    ] = [source]
                                else:
                                    gap["next_review_reason"] = gap.pop("review_reason")
                                    if gap["conditions"]:
                                        gap["conditions"][0]["status"] = "in_progress"
                            else:
                                mistaken_output["calls"][0]["goal_next"]["recommendation"][
                                    "basis_evidence"
                                    if correct_native_mistake == "next_basis"
                                    else "focus_objects"
                                ] = [source]
                            before = native.turn.current_turn()
                            rejected = await submit_answer(mistaken_output)
                            assert rejected.structured_content["status"] == "rejected"
                            if gap is not None and correct_native_mistake in {
                                "gap_reference",
                                "reworded_reference",
                                "citation_reference",
                            }:
                                reason = rejected.structured_content["reason"]
                                issue = rejected.structured_content["reference_issue"]
                                assert issue["kind"] == "Evidence"
                                assert issue["field"] == (
                                    "segments." + citation_field
                                    if correct_native_mistake == "citation_reference"
                                    else "goal_gap.conditions[0].basis_evidence"
                                )
                                assert "current named references" in reason
                                for reference in output["calls"][0]["goal_gap"]["conditions"][0][
                                    "basis_evidence"
                                ]:
                                    assert reference in reason
                                assert "source_created_at" in reason
                                if correct_native_mistake == "citation_reference":
                                    assert "identify origins, not Evidence" in reason
                            elif gap is not None:
                                assert "review_reason" in rejected.structured_content["reason"]
                                assert "reference_issue" not in rejected.structured_content
                            else:
                                issue = rejected.structured_content["reference_issue"]
                                field = (
                                    "basis_evidence"
                                    if correct_native_mistake == "next_basis"
                                    else "focus_objects"
                                )
                                assert issue["field"] == "goal_next.recommendation." + field
                                assert issue["kind"] == (
                                    "Evidence" if field == "basis_evidence" else "Object"
                                )
                                eligible = {row["handle"] for row in issue["eligible_references"]}
                                assert source not in eligible
                                if field == "basis_evidence":
                                    assert eligible == {
                                        h.token for h in before.model_evidence_handles
                                    }
                                assert (
                                    "current named references"
                                    in rejected.structured_content["reason"]
                                )
                                expected_name = (
                                    "source_created_at"
                                    if field == "basis_evidence"
                                    else "canonical_name"
                                )
                                assert expected_name in rejected.structured_content["reason"]
                                assert (
                                    output["calls"][0]["goal_next"]["recommendation"][field][0]
                                    in rejected.structured_content["reason"]
                                )
                            assert native.turn.current_turn() == before
                    if not correct_native_mistake and native.turn.current_turn().allow_goal_gap:
                        import copy

                        mistaken_output = copy.deepcopy(output)
                        gap = mistaken_output["calls"][0].get("goal_gap")
                        if gap and gap["conditions"]:
                            missing = copy.deepcopy(output)
                            missing["calls"][0]["goal_gap"] = None
                            before = native.turn.current_turn()
                            rejected = await submit_answer(missing)
                            assert rejected.structured_content["status"] == "rejected"
                            assert "brief" in rejected.structured_content["reason"]
                            assert native.turn.current_turn() == before
                            wrong = (
                                native.turn.current_turn().context.resolved_objects[0].handle.token
                            )
                            gap["conditions"][0]["interventions"] = [
                                {
                                    "person": wrong,
                                    "kind": "confirm",
                                    "reason": "Test reference",
                                    "action": "Confirm the original finding",
                                    "intended_effect": "Resolve uncertainty",
                                    "priority": "uncertain",
                                    "priority_reason": "No urgency established",
                                    "basis_evidence": gap["conditions"][0]["basis_evidence"],
                                }
                            ]
                            rejected = await submit_answer(mistaken_output)
                            assert rejected.structured_content["status"] == "rejected"
                            assert (
                                "goal_gap_interventions_host_owned_without_people"
                                in rejected.structured_content["reason"]
                            )
                    result = await submit_answer(output)
                    assert not result.is_error, (
                        result,
                        [
                            r.get("result", {}).get("reason")
                            for r in receipts
                            if r.get("result", {}).get("status") == "rejected"
                        ],
                    )
                    assert result.structured_content["status"] != "rejected", (
                        result.structured_content.get("reason", result)
                    )
                assert result.structured_content["status"] == "completed"
                assert exact_read_verified
                assert unread_checked and revoked_checked

        asyncio.run(invoke())
        Path(command[command.index("--output-last-message") + 1]).write_text(
            '{"status":"completed"}'
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    try:
        CodexCliProvider(
            CodexCliConfig(), tool_runner=runner, mcp_tool_result_sink=receipts.append
        ).run_goal_reasoning_with_tools(native)
        assert calls == 1 and native.completed
        assert native.result[0]["gap"]["status"] == "completed"
        assert native.result[0]["next"]["status"] == "completed"
    finally:
        native.close()


@pytest.mark.parametrize("research_due", [False, True])
@pytest.mark.parametrize("goal_limit", [0, 1])
def test_unified_cycle_keeps_goal_updates_when_research_not_due_and_shares_due_pass(
    maintained,
    instant,
    research_due,
    goal_limit,
):
    from fyralis.app.goal_reasoning import GoalReasoningCoordinator
    from fyralis.app.learning_worker import BackgroundLearningWorker
    from tests.support.app_background_learning import _batches
    from tests.support.semantic_loop_native_learning_pass import PassModel
    from tests.support.semantic_loop_scientific_learning import _runtime

    app, answer_model, reader, goal = maintained

    class UnifiedModel(PassModel):
        def __init__(self):
            super().__init__()
            self.goal_sessions = 0

        def run_goal_reasoning_with_tools(self, session):
            self.goal_sessions += 1
            session.start()
            session.dispatched = True
            while session.turn is not None:
                session.accept(answer_model.deliberate(session.turn.current_turn()))

        def run_learning_pass_with_tools(
            self,
            request,
            select,
            prepare,
            *,
            resume_seed_ids=None,
            goal_reasoning=None,
        ):
            assert (goal_reasoning is not None) == bool(goal_limit)
            # Same provider conversation: publish Learning, seal its input, then assess Goals.
            result = super().run_learning_pass_with_tools(
                request,
                select,
                prepare,
                resume_seed_ids=resume_seed_ids,
            )
            if goal_reasoning is not None:
                goal_reasoning.start()
                goal_reasoning.dispatched = True
                while goal_reasoning.turn is not None:
                    goal_reasoning.accept(
                        answer_model.deliberate(goal_reasoning.turn.current_turn())
                    )
            return result

    model = UnifiedModel()
    loop, _, request = _runtime(
        app.connect,
        instant,
        app.evidence,
        app.objects,
        reader.tenant_id,
        model,
        fallback_owner=True,
    )
    worker = BackgroundLearningWorker(app.connect, loop, app.retrieval)
    queued = app.goal_gaps.request_refresh(reader, goal.goal_id, "unified-worker")
    original_answer_calls = len(answer_model.requests)
    coordinator = GoalReasoningCoordinator(
        model,
        app.answering,
        app.semantic_loop,
        app.goal_gaps,
        app.goal_next,
    )
    if research_due:
        _batches(app.connect, reader, 1, 5)
    result = coordinator.run_cycle(
        worker,
        reader,
        fallback_owner_object_id=request.fallback_owner_object_id,
        max_passes=1,
        limit=goal_limit,
        goal_ids=(goal.goal_id,),
    )
    assert result["goal_reasoning"]["completed"]
    if goal_limit == 0:
        assert result["goal_reasoning"]["results"] == []
        assert model.goal_sessions == 0 and len(answer_model.requests) == original_answer_calls
        assert app.goal_gaps.pending_refresh_ids(reader, goal_ids=(goal.goal_id,)) == (
            queued.refresh_id,
        )
        assert model.sessions == int(research_due)
        if research_due:
            assert result["seed_outcomes"][0]["disposition"] == "learned_belief"
        else:
            assert result["status"] == "not_due"
        return
    assert result["goal_reasoning"]["results"][0]["next"]["status"] == "completed"
    if research_due:
        assert model.sessions == 1 and model.goal_sessions == 0
        assert result["seed_outcomes"][0]["disposition"] == "learned_belief"
        gap = app.goal_gaps.get(reader, goal.goal_id)
        from fyralis.answering import PostgresGoalGapStore

        saved = PostgresGoalGapStore(app.connect).get_assessment(
            reader, gap.current_gap.assessment_id
        )
        references = saved.released.receipt.request.learning_run_inputs
        assert len(references) == 1
        app.answering.reauthorize(reader, saved.released)
        # Learning-only context is a full input even when it is not cited by the Goal.
        from unittest.mock import patch

        from fyralis.answering import QuestionNotAnswered

        with (
            patch(
                "fyralis.semantic_loop.scientific_learning._current_evidence_visible",
                return_value=False,
            ),
            pytest.raises(QuestionNotAnswered, match="no longer authorized"),
        ):
            app.answering.reauthorize(reader, saved.released)
        app.answering.reauthorize(reader, saved.released)
        forged = references[0].model_copy(update={"context_digest": "0" * 64})
        with pytest.raises(PermissionError, match="receipt changed"):
            loop.authorize_completed_input(reader, forged)
    else:
        assert result["status"] == "not_due"
        assert model.sessions == 0 and model.goal_sessions == 1


def test_failed_goal_session_does_not_reoffer_a_dead_native_turn(maintained):
    app, _, reader, goal = maintained
    queued = app.goal_gaps.request_refresh(reader, goal.goal_id, "unified-failed-turn")
    session = GoalReasoningSession(
        app.answering,
        app.semantic_loop,
        goal_update_steps(app.goal_gaps, app.goal_next, reader, (queued.refresh_id,)),
    )
    assert session.turn is not None
    session.fail(RuntimeError("Controlled terminated-provider failure"))
    assert session.turn is None and not session.completed


def test_reassessment_skips_unauthorized_prior_receipts_and_still_completes(maintained):
    from unittest.mock import patch

    from fyralis.answering import PostgresGoalGapStore

    app, model, reader, goal = maintained

    def program(refresh):
        return goal_update_steps(app.goal_gaps, app.goal_next, reader, (refresh.refresh_id,))

    first = app.goal_gaps.request_refresh(reader, goal.goal_id, "prior-source-first")
    with closing(GoalReasoningSession(app.answering, app.semantic_loop, program(first))) as session:
        while session.turn is not None:
            session.accept(model.deliberate(session.turn.current_turn()))
        assert session.completed
    second = app.goal_gaps.request_refresh(reader, goal.goal_id, "prior-source-denied")
    with patch.object(app.answering, "reauthorize", side_effect=PermissionError("revoked prior")):
        session = GoalReasoningSession(app.answering, app.semantic_loop, program(second))
    with closing(session):
        frozen = (
            PostgresGoalGapStore(app.connect).get_refresh(reader, second.refresh_id).frozen_request
        )
        assert not frozen.question_request.context_evidence_ids
        while session.turn is not None:
            session.accept(model.deliberate(session.turn.current_turn()))
        assert session.completed


@pytest.mark.parametrize("new_policy", [False, True])
def test_goal_source_budget_preserves_newer_original_before_older_intent_support(
    maintained, new_policy
):
    from datetime import UTC, datetime
    from types import SimpleNamespace

    from fyralis.answering import QuestionRequest
    from fyralis.foundation import RunId
    from fyralis.retrieval import BootstrapMode, BootstrapRequest, RetrievalBudget
    from fyralis.semantic_loop import SemanticExecutionConfig
    from tests.retrieval.conftest import commit_evidence

    app, _, reader, _ = maintained
    old = commit_evidence(
        app.evidence,
        reader.tenant_id,
        source="goal-budget",
        item="old",
        content="Old preliminary proposal.",
        source_created_at=datetime(2026, 6, 1, tzinfo=UTC),
    )
    new = commit_evidence(
        app.evidence,
        reader.tenant_id,
        source="goal-budget",
        item="new",
        content="Later material progress and changed economics.",
        source_created_at=datetime(2026, 7, 1, tzinfo=UTC),
    )
    run = RunId("source-budget-order")
    snapshot = app.retrieval.freeze_snapshot(reader.tenant_id, reader, run)
    context = app.retrieval.bootstrap(
        reader.tenant_id,
        reader,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=run,
            snapshot=snapshot,
            question="source budget",
            budget=RetrievalBudget(max_results=1, max_characters=20000),
        ),
    )
    context = context.model_copy(
        update={
            "visible_evidence": (),
            "resolved_objects": (),
            "source_context": (),
            "budget_report": context.budget_report.model_copy(
                update={
                    "consumed_results": 0,
                    "consumed_characters": 0,
                    "max_results": 1,
                    "max_characters": 20000,
                }
            ),
        }
    )
    request = QuestionRequest(
        tenant_id=reader.tenant_id,
        principal=reader,
        question_run_id=run,
        question="Reassess material updates",
        context_evidence_ids=(old.evidence_id, new.evidence_id),
        config=SemanticExecutionConfig(
            goal_gap=True,
            prompt_version="source-policy:goal-gap-v" + ("13" if new_policy else "12"),
        ),
    )
    selected = app.answering._selected_originals(
        request,
        context,
        SimpleNamespace(
            operation_evidence_ids=(),
            supporting_evidence_ids=(),
        ),
    )
    assert [item.content for item in selected.visible_evidence] == [
        (new if new_policy else old).candidate.content
    ]
    assert selected.budget_report.consumed_results == 1
    assert selected.budget_report.consumed_characters <= 20000


@pytest.mark.parametrize("stop", ["before_goal", "gap", "next", "completed"])
def test_completed_research_preserves_goal_failure_then_explicit_reassessment_completes(
    maintained,
    instant,
    stop,
):
    from fyralis.app.goal_reasoning import GoalReasoningCoordinator
    from fyralis.providers.codex_transport import CodexCliTimeout
    from tests.support.semantic_loop_native_learning_pass import PassModel
    from tests.support.semantic_loop_scientific_learning import _runtime

    app, answer_model, reader, goal = maintained
    original_error = CodexCliTimeout("Shared conversation ended after accepted research")

    class Interrupted(PassModel):
        goal_sessions = 0

        def run_learning_pass_with_tools(
            self, request, select, prepare, *, resume_seed_ids=None, goal_reasoning=None
        ):
            super().run_learning_pass_with_tools(
                request,
                select,
                prepare,
                resume_seed_ids=resume_seed_ids,
            )
            if stop != "before_goal":
                goal_reasoning.start()
                goal_reasoning.dispatched = True
                while goal_reasoning.turn is not None:
                    turn = goal_reasoning.turn.current_turn()
                    if stop == "gap" or (stop == "next" and turn.goal_next_context is not None):
                        raise original_error
                    goal_reasoning.accept(answer_model.deliberate(turn))
            raise original_error

        def run_goal_reasoning_with_tools(self, session):
            self.goal_sessions += 1
            session.start()
            session.dispatched = True
            while session.turn is not None:
                session.accept(answer_model.deliberate(session.turn.current_turn()))

    model = Interrupted()
    loop, frontier, seed = _runtime(
        app.connect,
        instant,
        app.evidence,
        app.objects,
        reader.tenant_id,
        model,
        fallback_owner=True,
    )
    # Preserve the two-question failure/recovery portfolio already claimed under
    # the older admission limit. A new shared pass is separately tested at one.
    loop._claim_frontier(frontier, snapshot=seed.snapshot)
    coordinator = GoalReasoningCoordinator(
        model,
        app.answering,
        app.semantic_loop,
        app.goal_gaps,
        app.goal_next,
    )
    queued = app.goal_gaps.request_refresh(reader, goal.goal_id, "interrupted-shared-goal")
    session = coordinator.pending(reader, limit=1, goal_ids=(goal.goal_id,))
    if stop in {"before_goal", "gap", "next"}:
        try:
            with pytest.raises(CodexCliTimeout) as failure:
                loop.run_pass_with_tools(frontier, seed, goal_reasoning=session)
            assert failure.value is original_error
            assert session.turn is None and not session.completed
        finally:
            session.close()
        if stop == "before_goal":
            # A dispatched combined conversation cannot silently become a second
            # Goal-only call just because it failed before its first Goal read.
            prior = app.goal_gaps.inspect_refresh(reader, goal.goal_id, queued.refresh_id)
            assert prior.status == "pending"
        elif stop == "gap":
            failed = app.goal_gaps.inspect_refresh(reader, goal.goal_id, queued.refresh_id)
            assert failed.status == "failed" and failed.failure_code == "CodexCliTimeout"
        else:
            prior = app.goal_gaps.inspect_refresh(reader, goal.goal_id, queued.refresh_id)
            assert prior.status == "completed"
            with app.connect() as connection:
                assert connection.execute(
                    "SELECT status,failure_code FROM semantic_runs.goal_next_runs"
                ).fetchone() == ("failed", "CodexCliTimeout")
    else:
        # A real transport failure remains a failed physical contact, even when
        # native effects completed. Recover those effects without another dispatch.
        with pytest.raises(CodexCliTimeout) as failure:
            loop.run_pass_with_tools(frontier, seed, goal_reasoning=session)
        assert failure.value is original_error
        result = loop.run_pass_with_tools(frontier, seed)
        assert result.status == "completed"
        assert result.replayed
        assert session.completed
        session.close()

    # Durable research is reused, including its original full input authority; no new
    # Learning provider session is allowed by a Goal failure or explicit reassessment.
    replay = loop.run_pass_with_tools(frontier, seed)
    assert replay.replayed and replay.status == "completed" and model.sessions == 1
    assert [o.disposition for o in replay.outcomes] == ["learned_belief", "no_candidate"]
    if stop in {"before_goal", "gap", "next"}:
        app.goal_gaps.request_refresh(reader, goal.goal_id, "explicit-goal-reassessment")
        recovered = coordinator.pending(reader, limit=1, goal_ids=(goal.goal_id,))
        recovered.before_start = lambda: loop.completed_input(frontier, seed)
        results = coordinator.run_session(recovered)
        assert recovered.completed and results[0]["gap"]["status"] == "completed"
        assert results[0]["next"]["status"] == "completed"
        assert model.goal_sessions == 1 and model.sessions == 1
        current = app.goal_gaps.get(reader, goal.goal_id)
        from fyralis.answering import PostgresGoalGapStore

        saved = PostgresGoalGapStore(app.connect).get_assessment(
            reader,
            current.current_gap.assessment_id,
        )
        assert len(saved.released.receipt.request.learning_run_inputs) == 1
        app.answering.reauthorize(reader, saved.released)


@pytest.mark.parametrize("stop", ["gap", "next"])
def test_worker_keeps_completed_research_and_reports_shared_goal_failure(
    maintained,
    instant,
    stop,
):
    from fyralis.app.goal_reasoning import GoalReasoningCoordinator
    from fyralis.app.learning_worker import BackgroundLearningWorker
    from fyralis.providers.codex_transport import CodexCliTimeout
    from tests.support.app_background_learning import _batches
    from tests.support.semantic_loop_native_learning_pass import PassModel
    from tests.support.semantic_loop_scientific_learning import _runtime

    app, answer_model, reader, goal = maintained

    class Interrupted(PassModel):
        goal_sessions = 0

        def run_learning_pass_with_tools(
            self, request, select, prepare, *, resume_seed_ids=None, goal_reasoning=None
        ):
            super().run_learning_pass_with_tools(
                request,
                select,
                prepare,
                resume_seed_ids=resume_seed_ids,
            )
            goal_reasoning.start()
            goal_reasoning.dispatched = True
            while goal_reasoning.turn is not None:
                turn = goal_reasoning.turn.current_turn()
                if stop == "gap" or (stop == "next" and turn.goal_next_context is not None):
                    raise CodexCliTimeout("Shared worker conversation expired in Goal reasoning")
                goal_reasoning.accept(answer_model.deliberate(turn))

        def run_goal_reasoning_with_tools(self, session):
            self.goal_sessions += 1
            raise AssertionError("A dispatched failed Goal cannot silently launch another session")

    model = Interrupted()
    loop, _, seed = _runtime(
        app.connect,
        instant,
        app.evidence,
        app.objects,
        reader.tenant_id,
        model,
        fallback_owner=True,
    )
    worker = BackgroundLearningWorker(app.connect, loop, app.retrieval)
    coordinator = GoalReasoningCoordinator(
        model,
        app.answering,
        app.semantic_loop,
        app.goal_gaps,
        app.goal_next,
    )
    app.goal_gaps.request_refresh(reader, goal.goal_id, "worker-shared-failure")
    _batches(app.connect, reader, 1, 5)
    result = coordinator.run_cycle(
        worker,
        reader,
        fallback_owner_object_id=seed.fallback_owner_object_id,
        max_passes=1,
        limit=1,
        goal_ids=(goal.goal_id,),
    )
    assert result["status"] == "needs_attention"
    assert result["error_type"] == "CodexCliTimeout"
    assert result["seed_outcomes"][0]["disposition"] == "learned_belief"
    assert not result["goal_reasoning"]["completed"]
    assert model.sessions == 1 and model.goal_sessions == 0
    with app.connect() as connection:
        assert connection.execute(
            "SELECT status FROM semantic_runs.learning_passes"
        ).fetchone() == ("completed",)
        assert connection.execute(
            "SELECT result->>'error_type' FROM semantic_runs.background_learning_jobs"
        ).fetchone() == ("CodexCliTimeout",)
