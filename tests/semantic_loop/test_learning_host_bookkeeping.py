"""Delivery bookkeeping crosses canonical admission without taking semantic decisions."""

import asyncio
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import httpx2
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.foundation import RunId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.learning_handles import LearningHandles
from fyralis.semantic_loop import PostgresRunJournal
from fyralis.semantic_loop.errors import SemanticRunConflict
from fyralis.semantic_loop.investigations import normalize_investigation_question
from fyralis.semantic_loop.scientific_learning import LearningBudgetPaused
from tests.semantic_loop.test_learning_inquiry_review import ReviewModel
from tests.support.learning_authored_replay import current_authored_arguments
from tests.support.semantic_loop_learning_reference_repair import restart
from tests.support.semantic_loop_native_learning_effect import native_effect
from tests.support.semantic_loop_object_states import _start_run
from tests.support.semantic_loop_scientific_learning import _runtime


def add_candidates(loop, request, first, output):
    effect = loop._new_inquiry_effect(request, first.current(), output)
    _start_run(
        loop._retrieval,
        PostgresRunJournal(loop._connect),
        request.tenant_id,
        request.principal,
        SimpleNamespace(evidence_id=effect.seed_evidence_ids[0]),
        "fixture-inquiry-delivery",
    )
    openings = []
    for ordinal, question, resolution in (
        (2, "What are orbital telescope costs?", "Get an orbital telescope invoice."),
        (3, "Do deployment logs explain readiness ownership waits?", effect.resolution_need),
    ):
        openings.append(
            effect.model_copy(
                update={
                    "effect_ordinal": ordinal,
                    "question": question,
                    "normalized_question": normalize_investigation_question(question),
                    "resolution_need": resolution,
                    "reviewed_investigation_ids": first.outcome().investigation_ids,
                    "novelty_reason": "These require different recorded measurements.",
                }
            )
        )
    # The unrelated fixture must not claim IDs outside its own lookup.
    openings[0] = openings[0].model_copy(update={"reviewed_investigation_ids": ()})
    receipt = loop._investigations.apply_effects(
        request.tenant_id,
        RunId("fixture-inquiry-delivery"),
        tuple(openings),
        (),
        principal=request.principal,
        max_open=100,
        inactivity_window=128,
        snapshot=request.snapshot,
    )
    return receipt.opened_investigation_ids[0]


@pytest.mark.parametrize(
    "case",
    [
        "wrong_reuse",
        "wrong_question",
        "missing_page",
        "meaning",
        "reuse",
        "pause",
        "changed_candidates",
        "refined_wording",
        "reuse_refined_wording",
    ],
)
def test_delivery_coverage_correction_and_durable_resume(
    connection_factory, instant, evidence_ledger, object_registry, tenant, case
):
    class Model(ReviewModel):
        def __init__(self):
            super().__init__()
            self.sessions = 0
            self.paused = False
            self.completed_callbacks = 0

        def run_learning_pass_with_tools(self, discovery, select, prepare, *, resume_seed_ids=None):
            self.sessions += 1
            ids = resume_seed_ids or select(self.discover_learning(discovery))
            for index, seed_id in enumerate(ids):
                q = prepare(seed_id)
                output = self.test_learning_hypothesis(q.current())
                if not resume_seed_ids and index == 0:
                    q.explain(output.reason)
                    assert q.submit(output)["status"] == "accepted"
                    with connection_factory() as conn:
                        assert conn.execute(
                            "SELECT count(*) FROM semantic_runs.investigations"
                        ).fetchone() == (1,)
                    self.unrelated = add_candidates(loop, request, q, output)
                    with connection_factory() as conn:
                        assert conn.execute(
                            "SELECT count(*) FROM semantic_runs.investigations"
                        ).fetchone() == (3,)
                    continue
                query = {
                    "question": q.current().hypothesis,
                    "resolution_need": output.proposal.resolution_test,
                    "limit": 1,
                }
                if not resume_seed_ids:
                    page = q.lookup_investigations(
                        {
                            **query,
                            "limit": 50
                            if case
                            in {
                                "meaning",
                                "changed_candidates",
                                "refined_wording",
                                "reuse_refined_wording",
                            }
                            else 1,
                            "question": "Orbital telescope costs?"
                            if case == "wrong_question"
                            else query["question"],
                        }
                    )
                    if case == "wrong_reuse":
                        output = output.model_copy(
                            update={
                                "proposal": output.proposal.model_copy(
                                    update={"reuse_investigation_id": self.unrelated}
                                )
                            }
                        )
                    if case == "meaning":
                        output = output.model_copy(
                            update={
                                "proposal": output.proposal.model_copy(
                                    update={"novelty_reason": None}
                                )
                            }
                        )
                    if case == "changed_candidates":
                        with connection_factory() as conn:
                            conn.execute(
                                "UPDATE semantic_runs.investigations SET status='expired', "
                                "closed_by_run='fixture-inquiry-delivery',closed_at=%s, "
                                "close_reason='inactivity' "
                                "WHERE investigation_id=%s",
                                (instant, page["items"][0]["investigation_id"]),
                            )
                    if case in {"refined_wording", "reuse_refined_wording"}:
                        output = output.model_copy(
                            update={
                                "proposal": output.proposal.model_copy(
                                    update={
                                        "resolution_test": "Refined next observations: "
                                        + output.proposal.resolution_test,
                                        "reuse_investigation_id": page["items"][0][
                                            "investigation_id"
                                        ]
                                        if case == "reuse_refined_wording"
                                        else None,
                                        # Old wire fields cannot manufacture delivery authority.
                                        "reviewed_investigation_ids": (self.unrelated,),
                                    }
                                )
                            }
                        )
                        q.explain(output.reason)
                        assert q.submit(output)["status"] == "accepted"
                        continue
                    if case == "pause":
                        q.explain("Candidate meaning remains to be examined.")
                        q.checkpoint_budget({"tool": "lookup_investigations", "arguments": query})
                        raise LearningBudgetPaused("fixture resource checkpoint")
                    q.explain(output.reason)
                    # Partial or earlier different lookup is not inherently invalid.
                    # Finish the intended review/reuse before requesting its effect.
                    if case in {"wrong_reuse", "meaning"}:
                        feedback = q.submit(output)
                        assert feedback["status"] == "needs_inquiry_review"
                        if case == "wrong_reuse":
                            assert "same access scope" in feedback["reason"]
                        if case == "meaning":
                            assert "explaining the distinct resolution need" in feedback["reason"]
                        assert q.outcome() is None
                else:
                    assert q.current().inquiry_lookup_deliveries
                    _, saved = loop._load_learning_conversation(request, seed_id)
                    assert saved.inquiry_lookup_deliveries == q.current().inquiry_lookup_deliveries
                pages = (
                    [
                        {"investigation_id": identifier}
                        for receipt in q.current().inquiry_lookup_deliveries
                        for identifier in receipt.investigation_ids
                    ]
                    if resume_seed_ids
                    else []
                )
                offset = len(pages)
                while True:
                    page = q.lookup_investigations({**query, "offset": offset})
                    pages.extend(page["items"])
                    if page["next_offset"] is None:
                        break
                    offset = page["next_offset"]
                assert len(pages) == (1 if case == "changed_candidates" else 2)
                # Only semantic repair/reuse is model-authored; it never copies delivery IDs.
                output = output.model_copy(
                    update={
                        "proposal": output.proposal.model_copy(
                            update={
                                "reviewed_investigation_ids": (),
                                "novelty_reason": "Logs and ownership need different measurements.",
                                "reuse_investigation_id": pages[0]["investigation_id"]
                                if case == "reuse"
                                else None,
                            }
                        )
                    }
                )
                q.explain(output.reason)
                receipt = q.submit(output)
                assert receipt["status"] == "accepted"
                if case == "reuse":
                    assert receipt["outcome"]["investigation_ids"] == [pages[0]["investigation_id"]]
                with pytest.raises(SemanticRunConflict, match="closed after submission"):
                    q.lookup_investigations(query)
            self.completed_callbacks += 1

    model = Model()
    loop, frontier, request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    original_driver = model.run_learning_pass_with_tools
    driver_errors = []

    def observe_driver(*args, **kwargs):
        try:
            return original_driver(*args, **kwargs)
        except LearningBudgetPaused:
            raise
        except Exception as error:
            driver_errors.append(str(error))
            raise

    model.run_learning_pass_with_tools = observe_driver
    result = loop.run_pass_with_tools(frontier, request)
    if case == "pause":
        assert result.status == "budget_paused"
        loop = restart(loop)
        result = loop.run_pass_with_tools(frontier, request, resume_budget_paused=True)
    assert result.status == "completed"
    assert not driver_errors, driver_errors
    assert model.completed_callbacks == 1
    calls = model.sessions
    with connection_factory() as conn:
        before_replay = conn.execute(
            "SELECT count(*) FROM semantic_runs.investigations"
        ).fetchone()[0]
    assert before_replay == (3 if case in {"reuse", "reuse_refined_wording"} else 4)
    assert restart(loop).run_pass_with_tools(frontier, request).replayed
    assert model.sessions == calls
    with connection_factory() as conn:
        assert conn.execute("SELECT count(*) FROM semantic_runs.investigations").fetchone() == (
            3 if case in {"reuse", "reuse_refined_wording"} else 4,
        )


def test_actual_mcp_wrong_reuse_is_corrected_without_manual_coverage_copying(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    model = ReviewModel()
    loop, frontier, request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    discovery = None
    sessions = 0
    completed_native_drivers = []
    prepared_questions = {}

    def runner(command, prompt, workspace, timeout, environment, abort=None):
        nonlocal sessions
        sessions += 1
        assert "host records delivered candidate IDs" in prompt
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
                ids = selected.structured_content["seed_ids"]
                unrelated = ""
                for index, seed_id in enumerate(ids):
                    if index:
                        await session.call_tool("prepare_learning_question", {"seed_id": seed_id})
                    canonical_seed_id = tuple(prepared_questions)[index]
                    _, context = loop._load_learning_conversation(request, canonical_seed_id)
                    output = model.test_learning_hypothesis(context)
                    await session.call_tool(
                        "finish_learning_explanation",
                        {
                            "seed_id": seed_id,
                            "explanation": output.reason,
                        },
                    )
                    wire = handles.issue(native_effect(output, context))
                    if index:
                        wire.pop("novelty_reason", None)
                        wire["reuse_investigation_id"] = unrelated
                    result = await session.call_tool(
                        "submit_learning_result", {"seed_id": seed_id, "result": wire}
                    )
                    if index:
                        assert result.structured_content["status"] == "needs_inquiry_review"
                        with connection_factory() as conn:
                            assert conn.execute(
                                "SELECT response_json FROM semantic_runs.attempts "
                                "WHERE semantic_run_id=%s",
                                (canonical_seed_id,),
                            ).fetchone() == (None,)
                        lookup = await session.call_tool(
                            "lookup_investigations",
                            {
                                "query": {
                                    "seed_id": seed_id,
                                    "question": context.hypothesis,
                                    "resolution_need": output.proposal.resolution_test,
                                }
                            },
                        )
                        assert len(lookup.structured_content["items"]) == 2
                        assert unrelated not in {
                            i["investigation_id"] for i in lookup.structured_content["items"]
                        }
                        await session.call_tool(
                            "finish_learning_explanation",
                            {"seed_id": seed_id, "explanation": output.reason},
                        )
                        wire.pop("reuse_investigation_id")
                        wire["novelty_reason"] = output.proposal.novelty_reason
                        result = await session.call_tool(
                            "submit_learning_result", {"seed_id": seed_id, "result": wire}
                        )
                    assert result.structured_content["status"] == "accepted", result
                    if not index:
                        saved_outcome = loop._prepare_native_question(
                            request.model_copy(update={"seed_id": canonical_seed_id})
                        )
                        # Use the saved original context for additional canonical fixture entries.
                        first = SimpleNamespace(
                            current=lambda context=context: context,
                            outcome=lambda saved_outcome=saved_outcome: saved_outcome,
                        )
                        unrelated = add_candidates(loop, request, first, output)

        asyncio.run(invoke())
        completed_native_drivers.append(True)
        Path(command[command.index("--output-last-message") + 1]).write_text(
            '{"status":"completed"}'
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=runner)

    def drive(req, select, prepare):
        nonlocal discovery
        discovery = req

        def prepare_selected(canonical_seed_id):
            question = prepare(canonical_seed_id)
            prepared_questions[canonical_seed_id] = question
            return question

        return provider.run_learning_pass_with_tools(req, select, prepare_selected)

    model.run_learning_pass_with_tools = drive
    result = loop.run_pass_with_tools(frontier, request)
    assert len(result.outcomes) == 2 and sessions == 1
    assert completed_native_drivers == [True]
    assert restart(loop).run_pass_with_tools(frontier, request).replayed
    assert sessions == 1
