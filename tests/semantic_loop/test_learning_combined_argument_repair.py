"""Malformed native arguments retain the account and permit explicit effect correction."""

import asyncio
import json
import subprocess
from pathlib import Path
from unittest.mock import patch

import httpx2
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.learning_handles import LearningHandles
from fyralis.semantic_loop import LearningHypothesisOutput
from tests.semantic_loop.test_learning_publication_pending import restart
from tests.support.learning_authored_replay import current_authored_arguments
from tests.support.providers_learning_material import request_with_entries
from tests.support.semantic_loop_native_learning_effect import native_effect
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


@pytest.mark.parametrize(
    "rules_delivered,mistake", [(False, "arguments"), (True, "arguments"), (True, "one_case")]
)
def test_native_mistake_saves_account_then_corrects_effect_and_replays(
    connection_factory, instant, evidence_ledger, object_registry, tenant, rules_delivered, mistake
):
    model = ScientificModel(
        write=mistake == "one_case",
        contextualize_non_support=True,
        neutralize_first_non_support=True,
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
    account = "The full qualified account survives the argument mistake. " * 100
    discovery = None
    question = None
    observations = []
    publication_contracts = []
    sessions = 0
    handles = LearningHandles()

    def runner(command, prompt, workspace, timeout, environment, abort=None):
        nonlocal sessions
        sessions += 1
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
                publication_contracts.append(selected.structured_content["prepared_question"])
                assert question is not None
                if rules_delivered:
                    saved = await session.call_tool(
                        "finish_learning_explanation",
                        {"seed_id": seed_id, "explanation": "Earlier research account."},
                    )
                    assert saved.structured_content["status"] == "explanation_saved"
                effect = handles.issue(
                    native_effect(
                        LearningHypothesisOutput(
                            decision="no_candidate",
                            reason="Retain the account without a generalized learned claim.",
                        ),
                        question.current(),
                    )
                )
                malformed = {
                    "seed_id": seed_id,
                    "explanation": account,
                    "result": effect,
                    "extra": "This field is not in the native tool contract.",
                }
                if mistake == "one_case":
                    positive = handles.issue(
                        native_effect(
                            model.test_learning_hypothesis(question.current()), question.current()
                        )
                    )
                    assert len(positive["assessment"]["cases"]) >= 2
                    positive["assessment"]["cases"] = positive["assessment"]["cases"][:1]
                    positive["assessment"]["cases"][0]["falsification_test"] = True
                    malformed = {"seed_id": seed_id, "explanation": account, "result": positive}
                first = await session.call_tool("submit_learning_result", malformed)
                observations.append(
                    {
                        "stage": "first",
                        "reply": first.structured_content,
                        "account": question.current().working_explanation,
                    }
                )
                refused = first
                with connection_factory() as connection:
                    completed = connection.execute(
                        "SELECT count(*) FROM semantic_runs.attempts WHERE status='completed'"
                    ).fetchone()[0]
                    synthesized = connection.execute(
                        "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions "
                        "WHERE formation_mode='synthesized'"
                    ).fetchone()[0]
                observations.append(
                    {
                        "stage": "refused",
                        "reply": refused.structured_content,
                        "account": question.current().working_explanation,
                        "completed_attempts": completed,
                        "synthesized_entries": synthesized,
                    }
                )
                corrected = await session.call_tool(
                    "submit_learning_result", {"seed_id": seed_id, "result": effect}
                )
                observations.append({"stage": "corrected", "reply": corrected.structured_content})

        asyncio.run(invoke())
        observations.append({"stage": "driver_completed"})
        Path(command[command.index("--output-last-message") + 1]).write_text(
            '{"status":"completed"}'
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=runner)

    def drive(discovery_request, select, prepare, *, resume_seed_ids=None):
        nonlocal discovery
        discovery = discovery_request

        def capture(seed_id):
            nonlocal question
            question = prepare(seed_id)
            return question

        return provider.run_learning_pass_with_tools(discovery_request, select, capture)

    with (
        patch.object(model, "run_learning_pass_with_tools", side_effect=drive),
        patch("fyralis.providers.codex_cli.LearningHandles", return_value=handles),
    ):
        result = loop.run_pass_with_tools(frontier, request)
    # These observations must be checked outside acknowledged-tail recovery.
    assert [item["stage"] for item in observations] == [
        "first",
        "refused",
        "corrected",
        "driver_completed",
    ]
    first, refused, corrected = observations[:3]
    assert publication_contracts[0]["publication_instructions"]
    assert publication_contracts[0]["submission_schema"]["anyOf"]
    assert first["account"] == refused["account"] == account
    if not rules_delivered:
        assert first["reply"]["status"] == "rejected"
    assert refused["reply"]["status"] == "rejected"
    if mistake == "arguments":
        assert refused["reply"]["code"] == "submission_format_invalid"
        assert refused["reply"]["issues"] == [{"path": "/extra", "code": "extra_forbidden"}]
        assert set(refused["reply"]["input_schema"]["required"]) == {"seed_id", "result"}
        assert "explanation" in refused["reply"]["input_schema"]["properties"]
    else:
        assert refused["reply"]["code"] == "submission_format_invalid"
        assert refused["reply"]["remaining_corrections"] == 2
        assert "insufficient_assessed_grounding_cases" in str(refused["reply"]["issues"])
    assert refused["reply"]["remaining_corrections"] > 0
    assert refused["reply"]["issues"]
    assert refused["reply"]["instruction"]
    assert refused["completed_attempts"] == 0
    assert refused["synthesized_entries"] == 0
    assert corrected["reply"]["status"] == "accepted"
    assert result.status == "completed" and result.outcomes[0].disposition == "no_candidate"
    fresh_model = ScientificModel()
    replay = restart(loop, fresh_model).run_pass_with_tools(frontier, request)
    assert replay.replayed and replay.outcomes == result.outcomes
    assert sessions == 1
    assert not fresh_model.discovery_requests and not fresh_model.hypothesis_requests
    with connection_factory() as connection:
        context = connection.execute(
            "SELECT issued_context FROM semantic_runs.learning_conversations"
        ).fetchone()[0]
    assert context["working_explanation"] == account


def test_standalone_native_submission_still_rejects_account_argument():
    request = request_with_entries().model_copy(
        update={
            "seed_id": "standalone",
            "target_entry_version_id": None,
            "active_synthesized_entries": (),
        }
    )
    submissions = []
    observations = []

    def runner(command, prompt, workspace, timeout, environment, abort=None):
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
                schema = next(
                    t.input_schema
                    for t in (await session.list_tools()).tools
                    if t.name == "submit_learning_result"
                )
                observations.append({"schema": schema})
                effect = {
                    "decision": "no_candidate",
                    "reason": "No supported new conclusion.",
                    "assessment": None,
                    "proposal": None,
                    "search_questions": [],
                }
                refused = await session.call_tool(
                    "submit_learning_result",
                    {"result": effect, "explanation": "Unaccepted account."},
                )
                observations.append({"refused": refused.structured_content})
                assert not submissions
                corrected = await session.call_tool("submit_learning_result", {"result": effect})
                observations.append({"corrected": corrected.structured_content})

        asyncio.run(invoke())
        Path(command[command.index("--output-last-message") + 1]).write_text(
            '{"status":"completed"}'
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    def submit(output):
        submissions.append(output)
        return {"status": "accepted"}

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=runner)
    output = provider.test_learning_hypothesis_with_tools(
        request, lambda _: pytest.fail("Search should not be needed"), submit, lambda: request
    )
    assert "explanation" not in observations[0]["schema"]["properties"]
    assert observations[1]["refused"]["code"] == "submission_format_invalid"
    assert observations[2]["corrected"]["status"] == "accepted"
    assert output.decision == "no_candidate" and submissions == [output]
    assert request.working_explanation is None
