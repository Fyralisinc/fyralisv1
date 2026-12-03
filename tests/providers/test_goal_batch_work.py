"""One native view per uninterrupted batch, with fresh per-original authority."""

import asyncio
from contextlib import closing
from unittest.mock import Mock, patch

from fyralis.app.goal_reasoning import GoalReasoningSession, goal_update_steps
from fyralis.foundation import RunId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.semantic_loop import InvestigationOpenEffect, normalize_investigation_question
from tests.goals.test_goal_next_maintenance import maintained as maintained
from tests.providers.test_goal_source_batches import (
    native,
    sdk_for,
    without_continuation,
)
from tests.providers.test_goal_source_prerequisites import _case
from tests.providers.test_native_goal_hardening import VisibleView
from tests.retrieval.conftest import bind_objects, commit_evidence
from tests.support.goal_context_pages import collect_context
from tests.support.semantic_loop_object_states import _start_run


def test_sdk_batch_prepares_one_view_and_retains_exact_singular_pages_and_permissions():
    turn, _ = _case(long_source=True)
    singular, one = native(turn)
    batched, many = native(turn)
    fresh = Mock(wraps=batched.turn.current_turn)
    batched.turn.current_turn = fresh

    async def actor():
        with (
            CodexSearchMcpServer(None, goal_reasoning_tools=one) as first,
            CodexSearchMcpServer(None, goal_reasoning_tools=many) as second,
        ):
            async with sdk_for(first) as a, sdk_for(second) as b:
                initial = (await b.call_tool("read_goal_reasoning", {})).structured_content
                await a.call_tool("read_goal_reasoning", {})
                handles = [row["handle"] for row in initial["original_sources"]]
                assert len(handles) == 4
                expected = [
                    (
                        await a.call_tool(
                            "read_goal_source",
                            {
                                "source": handle,
                            },
                        )
                    ).structured_content
                    for handle in handles
                ]
                fresh.reset_mock()
                result = (
                    await b.call_tool(
                        "read_goal_sources",
                        {
                            "sources": handles,
                        },
                    )
                ).structured_content
                assert fresh.call_count == 1
                assert [without_continuation(page) for page in result["sources"]] == [
                    without_continuation(page) for page in expected
                ]
                assert batched.authorized == singular.authorized == handles
                page = next(row for row in result["sources"] if row["continuation"] is not None)
                tail = (
                    await b.call_tool(
                        "read_goal_source",
                        {
                            "source": page["handle"],
                            "continuation": page["continuation"],
                        },
                    )
                ).structured_content
                original = next(
                    row
                    for row in turn.context.visible_evidence
                    if row.handle.token == page["handle"]
                )
                assert page["content"] + tail["content"] == original.content
                assert tail["complete"] and fresh.call_count == 2

    asyncio.run(actor())


def test_batch_source_permissions_remain_fresh_then_restore_and_publish():
    turn, output = _case()
    session, tools = native(turn)
    fresh = Mock(wraps=session.turn.current_turn)
    session.turn.current_turn = fresh
    authorize = session.authorize_original
    attempts = []

    def check(item):
        attempts.append(item.handle.token)
        result = authorize(item)
        if item.handle.token == "e_condition":
            session.revoked.add("e1")
        return result

    session.authorize_original = check

    async def actor():
        with CodexSearchMcpServer(None, goal_reasoning_tools=tools) as server:
            async with sdk_for(server) as sdk:
                await sdk.call_tool("read_goal_reasoning", {})
                fresh.reset_mock()
                selected = ["e_condition", "e1", "e_optional", "e_human"]
                result = (
                    await sdk.call_tool(
                        "read_goal_sources",
                        {
                            "sources": selected,
                        },
                    )
                ).structured_content
                assert fresh.call_count == 1 and attempts == selected
                denied = result["sources"][1]
                assert denied["status"] == "rejected" and "content" not in denied
                assert not denied.get("complete")
                session.revoked.clear()
                session.authorize_original = authorize
                corrected = (
                    await sdk.call_tool(
                        "read_goal_sources",
                        {
                            "sources": ["e1"],
                        },
                    )
                ).structured_content
                assert fresh.call_count == 2 and corrected["sources"][0]["complete"]
                completed = (
                    await sdk.call_tool(
                        "submit_goal_reasoning",
                        {
                            "result": output,
                        },
                    )
                ).structured_content
                assert completed == {"status": "completed"}
                assert session.completed and len(session.accepted) == 1

    asyncio.run(actor())


def test_acquisition_refreshes_the_shared_view_and_failure_discards_the_old_view():
    from tests.providers.test_native_goal_hardening import saved_next

    turn, _ = _case()
    _, template, _ = saved_next()
    records = {row.handle.token: row for row in turn.context.visible_evidence}
    entry = (
        template.object_local_states[0]
        .entries[0]
        .model_copy(
            update={
                "supporting_evidence_handles": tuple(row.handle for row in records.values()),
                "corroborating_evidence_handles": (),
            }
        )
    )
    state = template.object_local_states[0].model_copy(
        update={
            "object_handle": turn.context.resolved_objects[0].handle,
            "entries": (entry,),
        }
    )
    current = [
        turn.model_copy(
            update={
                "context": turn.context.model_copy(
                    update={"visible_evidence": (records["e_human"],)}
                ),
                "model_evidence_handles": (records["e_human"].handle,),
                "object_local_states": (state,),
                "question_state_entry_version_ids": (entry.entry_version_id,),
            }
        )
    ]
    session, tools = native(current[0])
    getter = Mock(side_effect=lambda: current[0])
    session.turn.current_turn = getter
    acquired = []

    def exact(query):
        source = query.questions[0].removeprefix("evidence:")
        acquired.append(source)
        prior = current[0]
        loaded = {row.handle.token for row in prior.context.visible_evidence}
        # The native acquisition may change context before its caller fails. A
        # later batch member must not continue with the pre-acquisition view.
        add = (records["e1"], records["e_optional"]) if source == "e1" else (records[source],)
        add = tuple(row for row in add if row.handle.token not in loaded)
        current[0] = prior.model_copy(
            update={
                "context": prior.context.model_copy(
                    update={
                        "visible_evidence": (*prior.context.visible_evidence, *add),
                    }
                ),
                "model_evidence_handles": (*prior.model_evidence_handles, *(r.handle for r in add)),
            }
        )
        if source == "e1":
            raise ValueError("Expected acquisition interruption after native input registration")

    session.turn.read_evidence = exact
    tools["read_goal_reasoning"]({})
    getter.reset_mock()
    result = tools["read_goal_sources"]({"sources": ["e1", "e_optional", "e_condition"]})
    assert result["sources"][0]["status"] == "rejected"
    assert [page["content"] for page in result["sources"][1:]] == [
        records["e_optional"].content,
        records["e_condition"].content,
    ]
    assert acquired == ["e1", "e_condition"]
    assert getter.call_count == 3  # Initial, failed acquisition recovery, successful acquisition.
    assert "context_update" in result


def test_native_batch_prepares_actual_inherited_inquiry_guard_once(maintained):
    app, model, reader, goal = maintained
    owner = app.objects.get(reader.tenant_id, goal.owner_object_id, reader)
    originals = []
    for index in range(4):
        item = commit_evidence(
            app.evidence,
            reader.tenant_id,
            source="native-batch-work",
            item=str(index),
            content=f"Rook Atlas batch authority witness {index}: issuance remains unknown.",
        )
        bind_objects(app.objects, item, (owner,), reader)
        originals.append(item)
    run = RunId("native-batch-work-inquiry")
    context = _start_run(
        app.retrieval, app.semantic_loop._journal, reader.tenant_id, reader, originals[0], str(run)
    )
    question = "When will Atlas receive its cobalt export certificate?"
    receipt = app.semantic_loop._investigation_store.apply_effects(
        reader.tenant_id,
        run,
        (
            InvestigationOpenEffect(
                effect_ordinal=1,
                question=question,
                normalized_question=normalize_investigation_question(question),
                materiality="The certificate changes launch readiness.",
                resolution_need="Dated issuer confirmation.",
                focus_object_ids=(owner.object_id,),
                seed_evidence_ids=(originals[0].evidence_id,),
                input_evidence_ids=tuple(sorted({row.evidence_id for row in originals})),
                input_object_ids=tuple(sorted({owner.object_id})),
                novelty_reason="No issuer inquiry is present.",
            ),
        ),
        (),
        max_open=1000,
        inactivity_window=5000,
        principal=reader,
        snapshot=context.snapshot,
    )
    queued = app.goal_gaps.request_refresh(reader, goal.goal_id, "native-batch-work")
    provider = CodexCliProvider(CodexCliConfig(executable="/providers-disabled/codex"))
    with closing(
        GoalReasoningSession(
            app.answering,
            app.semantic_loop,
            goal_update_steps(app.goal_gaps, app.goal_next, reader, (queued.refresh_id,)),
        )
    ) as session:
        tools = provider._goal_reasoning_tools(session)

        async def actor():
            with CodexSearchMcpServer(None, goal_reasoning_tools=tools) as server:
                async with sdk_for(server) as sdk:
                    view = VisibleView()
                    await collect_context(
                        sdk,
                        (await sdk.call_tool("read_goal_reasoning", {})).structured_content,
                        view,
                    )
                    await collect_context(
                        sdk,
                        (
                            await sdk.call_tool(
                                "search_goal_reasoning",
                                {
                                    "questions": ["Rook Atlas batch authority witness"],
                                },
                            )
                        ).structured_content,
                        view,
                    )
                    selected = [
                        row["handle"]
                        for row in view.catalog["evidence"].values()
                        if "batch authority witness" in row.get("preview", "")
                    ]
                    assert len(selected) == 4
                    guard = app.semantic_loop._reauthorize_investigation_context
                    with patch.object(
                        app.semantic_loop, "_reauthorize_investigation_context", wraps=guard
                    ) as checked:
                        pages = (
                            await sdk.call_tool(
                                "read_goal_sources",
                                {
                                    "sources": selected,
                                },
                            )
                        ).structured_content
                        assert checked.call_count == 1
                        activation = checked.call_args.args[1]
                        assert set(receipt.opened_investigation_ids) <= {
                            row.investigation_id for row in activation.question_read_receipts
                        }
                        assert set(receipt.opened_investigation_ids) <= {
                            row.investigation_id for row in activation.question_uncertainties
                        }
                        assert {row.evidence_id for row in originals} <= {
                            evidence_id
                            for read in activation.question_read_receipts
                            for evidence_id in read.evidence_ids
                        }
                    assert all(page["complete"] for page in pages["sources"])
                    with app.connect() as connection:
                        old_access = connection.execute(
                            "SELECT access_compartments FROM evidence.items "
                            "WHERE tenant_id=%s AND evidence_id=%s",
                            (reader.tenant_id, originals[0].evidence_id),
                        ).fetchone()[0]
                        connection.execute(
                            "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] "
                            "WHERE tenant_id=%s AND evidence_id=%s",
                            (reader.tenant_id, originals[0].evidence_id),
                        )
                    try:
                        denied = (
                            await sdk.call_tool(
                                "read_goal_sources",
                                {
                                    "sources": selected,
                                },
                            )
                        ).structured_content
                        assert denied["status"] == "rejected" and "sources" not in denied
                    finally:
                        with app.connect() as connection:
                            connection.execute(
                                "UPDATE evidence.items SET access_compartments=%s "
                                "WHERE tenant_id=%s AND evidence_id=%s",
                                (old_access, reader.tenant_id, originals[0].evidence_id),
                            )
                    with patch.object(
                        app.semantic_loop, "_reauthorize_investigation_context", wraps=guard
                    ) as restored_guard:
                        restored = (
                            await sdk.call_tool(
                                "read_goal_sources",
                                {
                                    "sources": selected,
                                },
                            )
                        ).structured_content
                        assert restored_guard.call_count == 1
                        assert all(page["complete"] for page in restored["sources"])
                    assert not model.requests

        asyncio.run(actor())
