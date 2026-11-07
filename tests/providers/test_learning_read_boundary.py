from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop.scientific_learning import LearningHistoryReadReceipt
from tests.support.semantic_loop_learning_maintenance_review import fixture
from tests.support.semantic_loop_native_learning_effect import native_effect


def test_native_prompt_separates_complete_records_from_history_selection():
    from unittest.mock import Mock

    from tests.providers.test_learning_selection_preparation import _drive

    def inspect_prompt(prompt):
        assert "Delivered observations are complete records." in prompt
        assert "Citing a complete observation does not select its owner's entire history." in prompt
        assert "Omitted read_coverage keeps selected scopes exhaustive" in prompt
        assert "mode:'bounded',limits:[...]" in prompt
        assert "never infer absence, persistence or exhaustive coverage" in prompt
        assert "host also requires a complete selected history for cited" not in prompt

    _drive(lambda _: None, Mock(), Mock(), inspect_prompt=inspect_prompt)


def test_index_only_observation_requests_full_material_without_spending_repair():
    request, output = fixture()
    delivered = set()
    accepted = []

    def submit(value):
        accepted.append(value)
        return {"status": "accepted"}

    provider = CodexCliProvider(CodexCliConfig())
    _learning_controls = provider._learning_question_tools(
        request, lambda _: {}, submit, lambda: request, read_entry_version_ids=delivered
    )
    send = _learning_controls.submit
    result = _learning_controls.accepted
    envelope = {
        "result": output.model_dump(
            mode="json",
            exclude={
                "grounding_trajectory_ids",
                "falsification_trajectory_ids",
                "counterexample_trajectory_ids",
            },
        )
    }
    for _ in range(4):
        needs = send(envelope)
        assert needs["status"] == "needs_material"
        assert needs["entry_version_ids"] == ["observed-v2"]
        assert not accepted
    delivered.add("observed-v2")
    assert send(envelope)["status"] == "accepted"
    assert result() == output and len(accepted) == 1


def test_already_delivered_frontier_answer_needs_no_duplicate_read():
    request, output = fixture()
    provider = CodexCliProvider(CodexCliConfig())
    _learning_controls = provider._learning_question_tools(
        request,
        lambda _: {},
        lambda _: {"status": "accepted"},
        lambda: request,
        read_entry_version_ids={"observed-v2"},
    )
    send = _learning_controls.submit
    assert (
        send(
            {
                "result": output.model_dump(
                    mode="json",
                    exclude={
                        "grounding_trajectory_ids",
                        "falsification_trajectory_ids",
                        "counterexample_trajectory_ids",
                    },
                )
            }
        )["status"]
        == "accepted"
    )


def test_trusted_novelty_preflight_allows_continuation_without_acknowledgement():
    request, output = fixture()
    receipts = iter([{"status": "needs_inquiry_review"}, {"status": "accepted"}])
    provider = CodexCliProvider(CodexCliConfig())
    _learning_controls = provider._learning_question_tools(
        request, lambda _: {}, lambda _: next(receipts), lambda: request
    )
    send = _learning_controls.submit
    accepted = _learning_controls.accepted
    envelope = {
        "result": output.model_dump(
            mode="json",
            exclude={
                "grounding_trajectory_ids",
                "falsification_trajectory_ids",
                "counterexample_trajectory_ids",
            },
        )
    }
    assert send(envelope)["status"] == "needs_inquiry_review"
    assert accepted() is None
    assert send(envelope)["status"] == "accepted"


def test_incomplete_selected_history_returns_cursor_without_spending_repair():
    request, output = fixture()
    current = request.model_copy(
        update={
            "complete_reads_enabled": True,
            "trajectories": tuple(
                history.model_copy(update={"context_truncated": True})
                for history in request.trajectories
            ),
            "history_read_receipts": (
                LearningHistoryReadReceipt(
                    object_id=request.trajectories[0].entries[0].object_id,
                    after_sequence=0,
                    next_after_sequence=6,
                    entry_version_ids=("observed-v2",),
                ),
            ),
        }
    )
    accepted = []

    def submit(value):
        accepted.append(value)
        return {"status": "accepted"}

    provider = CodexCliProvider(CodexCliConfig())
    _learning_controls = provider._learning_question_tools(
        current,
        lambda _: {},
        submit,
        lambda: current,
        read_entry_version_ids={"observed-v2"},
    )
    send = _learning_controls.submit
    result = _learning_controls.accepted
    envelope = {
        "result": output.model_dump(
            mode="json",
            exclude={
                "grounding_trajectory_ids",
                "falsification_trajectory_ids",
                "counterexample_trajectory_ids",
            },
        )
    }
    for _ in range(4):
        needs = send(envelope)
        assert needs["status"] == "needs_material"
        assert needs["code"] == "context_reads_incomplete"
        assert needs["pending_reads"][0]["after_sequence"] == 6
        assert not accepted
    current = request
    assert send(envelope)["status"] == "accepted"
    assert result() == output and len(accepted) == 1


def test_actual_mcp_read_feedback_can_be_followed_after_fresh_preparation():
    import asyncio
    from unittest.mock import Mock

    import httpx2
    from mcp.client.session import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
    from fyralis.semantic_loop import NativeLearningQuestion
    from tests.providers.test_learning_selection_preparation import _drive

    request, output = fixture()
    current = request.model_copy(
        update={
            "complete_reads_enabled": True,
            "working_explanation": "Saved account awaiting complete history.",
            "explanation_search_count": 0,
            "history_read_receipts": (
                LearningHistoryReadReceipt(
                    object_id=request.trajectories[0].entries[0].object_id,
                    after_sequence=0,
                    next_after_sequence=6,
                    entry_version_ids=("observed-v2",),
                ),
            ),
            "trajectories": tuple(
                h.model_copy(update={"context_truncated": True}) for h in request.trajectories
            ),
        }
    )
    accepted = []
    read_calls = []

    def read_history(entry_version_id, after_sequence=0):
        nonlocal current
        assert entry_version_id == "observed-v2" and after_sequence == 6
        read_calls.append((entry_version_id, after_sequence))
        current = current.model_copy(
            update={
                "trajectories": request.trajectories,
                "history_read_receipts": (
                    LearningHistoryReadReceipt(
                        object_id=request.trajectories[0].entries[0].object_id,
                        after_sequence=6,
                        next_after_sequence=None,
                        entry_version_ids=(entry_version_id,),
                    ),
                ),
            }
        )
        return {
            "object_id": "company",
            "after_sequence": 6,
            "next_after_sequence": None,
            "entry_version_ids": (entry_version_id,),
        }

    def submit(value):
        accepted.append(value)
        return {"status": "accepted"}

    question = NativeLearningQuestion(
        initial=current,
        current=lambda: current,
        search=Mock(),
        submit=submit,
        reject=Mock(),
        read_history=read_history,
        trigger_entry_version_ids=(),
        outcome=lambda: None,
    )

    def invoke(tools):
        with CodexSearchMcpServer(None, learning_pass_tools=tools) as server:

            async def drive():
                async with (
                    httpx2.AsyncClient(
                        headers={"Authorization": f"Bearer {server.token}"}
                    ) as client,
                    streamable_http_client(server.url, http_client=client) as streams,
                    ClientSession(*streams) as session,
                ):
                    await session.initialize()
                    prepared = await session.call_tool(
                        "prepare_learning_question", {"seed_id": "review"}
                    )
                    context = prepared.structured_content
                    observed = next(
                        row["entry_version_id"]
                        for row in context["index"]
                        if row["kind"] == "observed"
                    )
                    material = await session.call_tool(
                        "read_learning_material",
                        {"seed_id": context["seed_id"], "entry_version_ids": [observed]},
                    )
                    assert not material.is_error, material
                    envelope = native_effect(output, current)
                    envelope["observations"][0]["entry_version_id"] = observed
                    packet = {"seed_id": context["seed_id"], "result": envelope}
                    needs = await session.call_tool("submit_learning_result", packet)
                    assert needs.structured_content["status"] == "needs_material", needs
                    cursor = needs.structured_content["pending_reads"][0]
                    page = await session.call_tool(
                        "read_learning_history",
                        {
                            "seed_id": context["seed_id"],
                            "entry_version_id": cursor["entry_version_id"],
                            "continuation": cursor["continuation"],
                        },
                    )
                    assert not page.is_error, page
                    assert page.structured_content["next_after_sequence"] is None
                    settled = await session.call_tool("submit_learning_result", packet)
                    assert settled.structured_content["status"] == "accepted"

            asyncio.run(drive())

    _drive(invoke, Mock(), lambda _: question, resume_seed_ids=("review",))
    assert read_calls == [("observed-v2", 6)]
    assert len(accepted) == 1
    compiled = accepted[0]
    assert compiled.decision == "reviewed_without_change"
    assert compiled.reason == output.reason
    assert (
        compiled.assessment.owner_object_id == request.active_synthesized_entries[0].owner_object_id
    )
    assert compiled.assessment.claim_change == "retained"
    assert compiled.assessment.cases[0].observations == output.assessment.cases[0].observations
    assert not compiled.assessment.cases[0].grounding
    assert compiled.assessment.contribution_explanation
    assert current.working_explanation == "Saved account awaiting complete history."
