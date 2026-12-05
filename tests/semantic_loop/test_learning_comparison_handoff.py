"""Publish established comparison and unresolved explanation from one Learning question."""

import asyncio
from unittest.mock import patch

import pytest
from jsonschema import Draft202012Validator

from fyralis.app import compose_runtime
from fyralis.product import ProductAskHttpApp
from fyralis.providers.learning_wire import decode_learning_effect, learning_effect_schema
from tests.product.test_unified_ask import ask
from tests.product.test_unified_ask import request as ask_http
from tests.semantic_loop.test_learning_publication_pending import full_pool, restart
from tests.support.semantic_loop_native_learning_effect import native_effect
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


@pytest.mark.parametrize("capacity_wait", [False, True])
def test_supported_comparison_and_open_question_are_saved_and_replayed_together(
    connection_factory, instant, evidence_ledger, object_registry, tenant, capacity_wait
):
    next_needed = "Observe comparable releases with and without assigned rollback ownership."

    class Author(ScientificModel):
        def run_learning_pass_with_tools(self, discovery, select, prepare, **options):
            question = prepare(select(self.discover_learning(discovery))[0])
            supported = self.test_learning_hypothesis(question.current())
            question.explain(supported.reason)
            payload = native_effect(supported, question.current())
            payload["next_needed"] = next_needed
            Draft202012Validator(learning_effect_schema(context=question.current())).validate(
                payload
            )
            output, issues = decode_learning_effect({"result": payload}, question.current())
            assert output is not None, issues
            receipt = question.submit(output)
            assert receipt["status"] == ("publication_pending" if capacity_wait else "accepted"), (
                receipt
            )

    model = Author(write=True, contextualize_non_support=True, neutralize_first_non_support=True)
    loop, frontier, req = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        model,
        fallback_owner=True,
    )
    if capacity_wait:
        loop._config = loop._config.model_copy(update={"max_open_investigations_per_tenant": 1})
        free_slot = full_pool(
            loop,
            req,
            object_registry,
            evidence_ledger,
            connection_factory,
            count=1,
        )
    first = loop.run_pass_with_tools(frontier, req)
    [outcome] = first.outcomes
    assert outcome.state_write is not None
    [update] = outcome.state_write.object_state_receipt.updates
    with connection_factory() as db:
        [saved] = db.execute(
            "SELECT entry_version_id,statement,basis_evidence_ids,object_id "
            "FROM semantic_runs.object_local_state_entry_versions "
            "WHERE tenant_id=%s AND formation_mode='synthesized'",
            (str(tenant),),
        ).fetchall()
    assert saved[3] == update.object_id and len(saved[2]) >= 2

    class NoRegeneration:
        def deliberate(self, _):
            raise AssertionError("A selected saved finding must open without new inference")

    runtime = compose_runtime(connection_factory, NoRegeneration())
    app = ProductAskHttpApp(runtime.answering, authenticate=lambda _: req.principal)

    async def open_saved_comparison():
        result = await ask(
            app,
            [],
            {
                "request_id": "comparison-handoff",
                "question": "Open the saved comparison of rollback ownership.",
                "state_entry_version_id": saved[0],
            },
        )
        assert result["answer_origin"] == "stored_state"
        [segment] = result["segments"]
        assert segment["text"] == saved[1]
        assert {citation["evidence_id"] for citation in segment["citations"]} == set(saved[2])
        status, opened = await ask_http(app, [], "/ask/" + result["conversation_id"])
        assert status == 200 and opened["segments"] == result["segments"]

    asyncio.run(open_saved_comparison())

    fresh = restart(loop, model)
    if capacity_wait:
        assert outcome.disposition == "publication_pending"
        [pending] = fresh._pending_question_records(req.principal, req.learning_scope)
        pending_question, pending_context = pending
        assert pending_question.question == pending_context.hypothesis
        assert pending_question.resolution_need == next_needed
        free_slot()

    with patch.object(model, "run_learning_pass_with_tools", side_effect=AssertionError("model")):
        recovered = fresh.run_pass_with_tools(frontier, req)
        assert recovered.replayed
        replay = fresh.run_pass_with_tools(frontier, req)
        assert replay.replayed and replay.outcomes == recovered.outcomes
    [settled] = recovered.outcomes
    assert settled.disposition == "learned_belief"
    [inquiry] = settled.investigation_ids
    with connection_factory() as db:
        assert db.execute(
            "SELECT status,resolution_need FROM semantic_runs.investigations "
            "WHERE investigation_id=%s",
            (inquiry,),
        ).fetchone() == ("open", next_needed)
        assert db.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions "
            "WHERE tenant_id=%s AND formation_mode='synthesized'",
            (str(tenant),),
        ).fetchone() == (1,)
