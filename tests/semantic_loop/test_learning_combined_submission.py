"""The native combined operation preserves save/ack/apply and crash boundaries."""

import asyncio
import json
import subprocess
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

import httpx2
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.learning_handles import LearningHandles
from fyralis.semantic_loop.learning import LearningRunIndeterminate
from tests.semantic_loop.test_learning_publication_pending import restart
from tests.support.learning_authored_replay import current_authored_arguments
from tests.support.semantic_loop_native_learning_effect import native_effect
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


@pytest.mark.parametrize(
    "boundary", ["first_account", "invalid_effect", "before_ack", "after_ack", "after_write"]
)
def test_native_combined_account_effect_crash_equivalence(
    connection_factory, instant, evidence_ledger, object_registry, tenant, boundary
):
    model = ScientificModel(
        write=True, contextualize_non_support=True, neutralize_first_non_support=True
    )
    loop, frontier, request = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        model,
        fallback_owner=True,
    )
    handles = LearningHandles()
    selected_question = None
    discovery = None
    sessions = 0
    receipts = []
    receipt_budgets = []

    def canonical_receipt(response):
        payload = dict(response.structured_content)
        receipt_budgets.append(payload.pop("session_time_budget"))
        return payload

    account = "The saved account preserves its full reasoning and qualification. " * 100

    def runner(command, prompt, workspace, timeout, environment, abort=None):
        nonlocal sessions
        sessions += 1
        assert "prefer submit_learning_result" in prompt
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
                tools = {tool.name: tool for tool in (await session.list_tools()).tools}
                schema = tools["submit_learning_result"].input_schema
                assert "explanation" in schema["properties"]
                assert "explanation" not in schema["required"]
                selected = await session.call_tool(
                    "select_learning_questions",
                    current_authored_arguments(
                        "select_learning_questions",
                        {
                            "result": handles.issue(
                                model.discover_learning(discovery).model_dump(mode="json")
                            )
                        },
                    ),
                )
                assert not selected.is_error, selected
                seed_id = selected.structured_content["seed_ids"][0]
                contract = selected.structured_content["prepared_question"]
                assert contract["publication_instructions"]
                assert contract["submission_schema"]["anyOf"]
                assert selected_question is not None
                output = model.test_learning_hypothesis(selected_question.current())
                effect = handles.issue(native_effect(output, selected_question.current()))
                if boundary != "first_account":
                    checkpoint = await session.call_tool(
                        "finish_learning_explanation",
                        {"seed_id": seed_id, "explanation": "Initial research account."},
                    )
                    assert checkpoint.structured_content["status"] == "explanation_saved"
                if boundary == "invalid_effect":
                    invalid = await session.call_tool(
                        "submit_learning_result",
                        {
                            "seed_id": seed_id,
                            "explanation": account,
                            "result": {"decision": "unknown", "reason": "Invalid effect."},
                        },
                    )
                    assert invalid.structured_content["code"] == "submission_format_invalid"
                    assert selected_question.current().working_explanation == account
                    with connection_factory() as connection:
                        assert connection.execute(
                            "SELECT count(*) FROM semantic_runs.attempts WHERE status='completed'"
                        ).fetchone() == (0,)
                        assert connection.execute(
                            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions "
                            "WHERE formation_mode='synthesized'"
                        ).fetchone() == (0,)
                result = await session.call_tool(
                    "submit_learning_result",
                    {"seed_id": seed_id, "explanation": account, "result": effect},
                )
                if boundary == "first_account":
                    assert result.structured_content["status"] == "accepted", {
                        key: result.structured_content.get(key)
                        for key in ("status", "code", "error", "issues", "reason")
                    }
                    assert selected_question.current().working_explanation == account
                if boundary in {"before_ack", "after_ack", "after_write"}:
                    receipts.append({"stage": "fault", "is_error": result.is_error})
                    return
                receipts.append({"stage": "submit", "result": canonical_receipt(result)})
                repeated = await session.call_tool(
                    "submit_learning_result",
                    {"seed_id": seed_id, "explanation": account, "result": effect},
                )
                receipts.append({"stage": "repeat", "result": canonical_receipt(repeated)})

        asyncio.run(invoke())
        if abort is not None:
            abort()
        Path(command[command.index("--output-last-message") + 1]).write_text(
            '{"status":"completed"}'
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=runner)

    def drive(discovery_request, select, prepare, *, resume_seed_ids=None):
        nonlocal discovery
        discovery = discovery_request

        def capture(seed_id):
            nonlocal selected_question
            selected_question = prepare(seed_id)
            return selected_question

        return provider.run_learning_pass_with_tools(discovery_request, select, capture)

    with ExitStack() as stack:
        stack.enter_context(
            patch("fyralis.providers.codex_cli.LearningHandles", return_value=handles)
        )
        stack.enter_context(patch.object(model, "run_learning_pass_with_tools", side_effect=drive))
        if boundary in {"before_ack", "after_ack"}:
            acknowledge = loop._acknowledge_batched_hypothesis_outputs
            calls = 0

            def interrupted_ack(*args, **kwargs):
                nonlocal calls
                calls += 1
                if boundary == "after_ack" or calls > 1:
                    acknowledge(*args, **kwargs)
                if calls == 1:
                    raise RuntimeError("combined acknowledgement interrupted")

            stack.enter_context(
                patch.object(
                    loop, "_acknowledge_batched_hypothesis_outputs", side_effect=interrupted_ack
                )
            )
        if boundary == "after_write":
            apply = loop._state_writer.apply
            calls = 0

            def interrupted_write(transition):
                nonlocal calls
                calls += 1
                result = apply(transition)
                if calls == 1:
                    raise RuntimeError("combined publication acknowledgement lost")
                return result

            stack.enter_context(
                patch.object(loop._state_writer, "apply", side_effect=interrupted_write)
            )
        if boundary == "before_ack":
            with pytest.raises(RuntimeError, match="unacknowledged questions"):
                loop.run_pass_with_tools(frontier, request)
        else:
            result = loop.run_pass_with_tools(frontier, request)
            assert result.status == "completed"
            assert result.outcomes[0].disposition == "learned_belief"

    fresh_model = ScientificModel()
    fresh = restart(loop, fresh_model)
    if boundary == "before_ack":
        with pytest.raises(LearningRunIndeterminate, match="pending questions"):
            fresh.run_pass_with_tools(frontier, request)
    else:
        replay = fresh.run_pass_with_tools(frontier, request)
        assert replay.replayed and replay.outcomes == result.outcomes
    assert sessions == 1
    # A completed durable tail can reconcile the adapter's final in-memory ACK mismatch.
    # Genuine provider/transport/accounting failures still raise. Assert SDK proof
    # observations outside that reconciliation so a missed step cannot falsely pass.
    if boundary in {"before_ack", "after_ack", "after_write"}:
        assert receipts == [{"stage": "fault", "is_error": True}]
    else:
        assert [item["stage"] for item in receipts] == ["submit", "repeat"]
        assert receipts[0]["result"]["status"] == "accepted"
        assert receipts[1]["result"] == receipts[0]["result"]
        assert len(receipt_budgets) == 2
        assert receipt_budgets[1]["limit_seconds"] == receipt_budgets[0]["limit_seconds"]
        assert receipt_budgets[1]["elapsed_seconds"] >= receipt_budgets[0]["elapsed_seconds"]
        assert receipt_budgets[1]["remaining_seconds"] <= receipt_budgets[0]["remaining_seconds"]
    assert not fresh_model.discovery_requests and not fresh_model.hypothesis_requests
    with connection_factory() as connection:
        context = connection.execute(
            "SELECT issued_context FROM semantic_runs.learning_conversations"
        ).fetchone()[0]
        assert context["working_explanation"] == account
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions "
            "WHERE formation_mode='synthesized'"
        ).fetchone() == ((0,) if boundary == "before_ack" else (1,))
