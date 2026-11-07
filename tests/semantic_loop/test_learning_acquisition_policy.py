"""Query ordinal cannot choose acquisition breadth; explicit expansion remains effective."""

import asyncio
from datetime import timedelta
from unittest.mock import Mock, patch

import httpx2
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.providers.learning_handles import LearningHandles
from fyralis.semantic_loop import learning_compat
from fyralis.semantic_loop.scientific_learning import LearningHypothesisOutput
from tests.providers.test_learning_selection_preparation import _drive
from tests.retrieval.conftest import commit_evidence
from tests.support.semantic_loop_learning_reference_repair import restart
from tests.support.semantic_loop_native_learning_effect import native_effect
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


def test_identical_query_scope_has_identical_envelope_and_records_at_ordinals_one_and_three(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    loop, frontier, request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, ScientificModel()
    )
    seed_id = learning_compat.run_frontier_once(loop, frontier).seed_ids[0]
    learning_compat.run_next_seed(loop, request.model_copy(update={"seed_id": seed_id}))
    with patch.object(
        loop._object_states, "search_many", wraps=loop._object_states.search_many
    ) as search:
        first = loop._execute_search(request, seed_id, 1, 1, ("rollback ownership",), ())
        third = loop._execute_search(request, seed_id, 1, 3, ("rollback ownership",), ())
    assert first.trajectories == third.trajectories
    assert first.result_digest == third.result_digest
    assert search.call_args_list[0].kwargs == search.call_args_list[1].kwargs
    assert search.call_args_list[0].kwargs["max_objects"] == 8
    assert search.call_args_list[0].kwargs["max_entries"] == 16


def test_native_expansion_recovers_held_out_contrary_source_then_settles_and_replays(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    for index in range(23):
        commit_evidence(
            evidence_ledger,
            tenant,
            source="staging",
            item=str(index),
            content="Staging deployment readiness: "
            "staging deployment readiness tests passed locally.",
            source_created_at=instant,
        )
    contrary = commit_evidence(
        evidence_ledger,
        tenant,
        source="staging",
        item="contrary",
        content="Staging deployment readiness was not established; "
        "local success did not reach staging.",
        source_created_at=instant - timedelta(days=200),
    )
    completed_native_drivers = []

    class Model(ScientificModel):
        def run_learning_pass_with_tools(self, discovery, select, prepare, *, resume_seed_ids=None):
            seed_ids = resume_seed_ids or select(self.discover_learning(discovery))
            seed_id = seed_ids[0]
            question = prepare(seed_id)
            catalog = LearningHandles()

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
                            assert not (
                                await session.call_tool(
                                    "prepare_learning_question", {"seed_id": seed_id}
                                )
                            ).is_error
                            args = {
                                "seed_id": seed_id,
                                "questions": ["staging deployment readiness"],
                            }
                            assert not (
                                await session.call_tool("search_state_history", args)
                            ).is_error
                            base = question.current().search_rounds[-1].source_search
                            assert base.request.budget.max_results == 8
                            assert contrary.candidate.content not in {
                                item.content for item in base.results.visible_evidence
                            }
                            assert not (
                                await session.call_tool(
                                    "search_state_history", {**args, "expand": True}
                                )
                            ).is_error
                            expanded = question.current().search_rounds[-1].source_search
                            assert expanded.request.budget.max_results == 32
                            assert contrary.candidate.content in {
                                item.content for item in expanded.results.visible_evidence
                            }
                            assert len(question.current().search_rounds) == 2
                            account = (
                                "Local readiness reports do not establish "
                                "deployed staging readiness; "
                                "the contrary source requires retaining that distinction."
                            )
                            assert not (
                                await session.call_tool(
                                    "finish_learning_explanation",
                                    {"seed_id": seed_id, "explanation": account},
                                )
                            ).is_error
                            output = LearningHypothesisOutput(
                                decision="no_candidate", reason=account
                            )
                            receipt = await session.call_tool(
                                "submit_learning_result",
                                {
                                    "seed_id": seed_id,
                                    "result": catalog.issue(
                                        native_effect(output, question.current())
                                    ),
                                },
                            )
                            assert (
                                not receipt.is_error
                                and receipt.structured_content["status"] == "accepted"
                            ), receipt.structured_content

                    asyncio.run(drive())
                    completed_native_drivers.append(True)

            with patch("fyralis.providers.codex_cli.LearningHandles", return_value=catalog):
                _drive(
                    invoke,
                    Mock(return_value=seed_ids),
                    Mock(return_value=question),
                    resume_seed_ids=seed_ids,
                )

    loop, frontier, request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, Model()
    )
    result = loop.run_pass_with_tools(frontier, request)
    assert result.status == "completed" and result.outcomes[0].disposition == "no_candidate"
    assert completed_native_drivers == [True]
    assert restart(loop).run_pass_with_tools(frontier, request).replayed
