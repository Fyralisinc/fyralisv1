"""Saved judgments remain explicit derived inputs, with their complete native custody."""

import json

import pytest

from fyralis.answering import QuestionNotAnswered, QuestionRequest
from fyralis.app import GoalGapDenied
from fyralis.foundation import PrincipalId, RunId
from fyralis.product.goals import ProductGoalService
from fyralis.providers.codex_cli import _strict_output_schema
from fyralis.providers.codex_transport import CodexCliConfig
from fyralis.providers.product_ask_cli import ProductAskCliProvider
from fyralis.retrieval import RetrievalError
from fyralis.semantic_loop import (
    ObjectLocalStateContext,
    ObjectLocalStateEntryContext,
    ObjectLocalStateEntryHandle,
    SavedGoalContext,
    SavedGoalRecord,
    SemanticExecutionConfig,
)
from tests.goals.test_goal_next_maintenance import maintained as maintained
from tests.providers.test_product_ask_cli import turn


def saved_context(goal_id="goal:research", goal_version_id="goalv:research:1"):
    return SavedGoalContext(
        goal_id=goal_id,
        goal_version_id=goal_version_id,
        records=(
            SavedGoalRecord(
                kind="assessment",
                record_id="gap:research:1",
                freshness="current",
                text="Whether the August note replaces the July preprint remains unknown.",
            ),
        ),
        not_supplied=("next",),
    )


def product_request(reader, goal, run_id):
    return QuestionRequest(
        tenant_id=reader.tenant_id,
        principal=reader,
        question_run_id=RunId(run_id),
        question="Using the saved assessment and its originals, what is still unknown?",
        user_message="Using the saved assessment and its originals, what is still unknown?",
        goal_id=goal.goal_id,
        config=SemanticExecutionConfig(
            product_question=True,
            prompt_version="product-ask-v35-qualified-findings",
        ),
    )


def product_goals(runtime):
    return ProductGoalService(
        connect=runtime.connect,
        retrieval=runtime.retrieval,
        goals=runtime.goals,
        gaps=runtime.goal_gaps,
        goal_next=runtime.goal_next,
        graph=runtime.goal_graphs,
        object_states=runtime.object_states,
        authorizer=lambda p, g: True,
    )


def test_absent_saved_context_retains_frozen_question_and_turn_json():
    request = turn()
    assert "goal_saved_context" not in request.model_dump(mode="json")
    assert "goal_saved_context" not in request.model_dump_json()
    context = saved_context()
    with pytest.raises(ValueError, match="unique"):
        SavedGoalContext(
            goal_id=context.goal_id,
            goal_version_id=context.goal_version_id,
            records=(*context.records, *context.records),
            not_supplied=("next",),
        )


def test_irreducible_saved_context_stops_before_cli_contact():
    from fyralis.semantic_loop import SemanticModelPreflightError

    context = saved_context()
    record = context.records[0].model_copy(update={"text": "A dated qualification. " * 6000})
    context = SavedGoalContext.model_validate_json(
        context.model_copy(update={"records": (record,)}).model_dump_json()
    )
    calls = []
    provider = ProductAskCliProvider(CodexCliConfig(), runner=lambda *a: calls.append(a))
    with pytest.raises(SemanticModelPreflightError, match="question_input_budget_exceeded"):
        provider.preflight(turn().model_copy(update={"goal_saved_context": context}))
    assert calls == []


def test_post_replay_reads_frozen_request_before_new_goal_enrichment():
    import asyncio
    import hashlib
    from types import SimpleNamespace

    from fyralis.product.ask import ProductAskHttpApp, ProductAskRequest
    from tests.product.test_unified_ask import request as http_request
    from tests.retrieval.conftest import principal

    base = turn()
    reader = principal(base.context.tenant_id)
    body = {
        "request_id": "provider-test",
        "question": "Explain this saved assessment.",
        "goal_id": "goal:research",
        "goal_version_id": "goalv:old",
    }
    ask = ProductAskRequest.model_validate(body).resolved()
    frozen = QuestionRequest(
        tenant_id=reader.tenant_id,
        principal=reader,
        question_run_id=RunId("product-ask:provider-test"),
        question=ask.question,
        goal_id=ask.goal_id,
        message_goal_version_id="goalv:old",
        snapshot=base.context.snapshot.model_copy(update={"scope_id": "product-ask:provider-test"}),
        config=SemanticExecutionConfig(product_question=True),
    )
    digest = hashlib.sha256(
        ask.model_copy(update={"request_id": None}).model_dump_json().encode()
    ).hexdigest()
    row = {
        "status": "completed",
        "request_id": "product-ask:provider-test",
        "body_digest": digest,
        "question_request": frozen.model_dump(mode="json"),
    }

    class Store:
        def read(self, who, request_id):
            assert who == reader and request_id == "product-ask:provider-test"
            return row

        def submit(self, request, body_digest, selected):
            pytest.fail("Replay must not refreeze or submit the original request")

    answering = SimpleNamespace(
        product_requests=Store(),
        product_config=SemanticExecutionConfig(),
        freeze_product_request=lambda request: pytest.fail("Replay must not refreeze context"),
    )
    app = ProductAskHttpApp(
        answering,
        authenticate=lambda headers: reader,
        question_context_reader=lambda request: pytest.fail("New Goal version must not be read"),
    )

    async def saved(send, who, saved_row, **kwargs):
        assert who == reader and saved_row is row
        await app._send(send, 200, {"frozen": True})

    app._request_response = saved
    status, result = asyncio.run(http_request(app, (), "/ask", "POST", body))
    assert status == 200 and result == {"frozen": True}
    status, _ = asyncio.run(
        http_request(
            app,
            (),
            "/ask",
            "POST",
            {
                **body,
                "question": "A different question.",
            },
        )
    )
    assert status == 422


def test_saved_context_survives_actual_complete_cli_overflow_with_original_support(tmp_path):
    base = turn()
    support = base.context.visible_evidence[0].handle
    entries = tuple(
        ObjectLocalStateEntryContext(
            entry=ObjectLocalStateEntryHandle(token=f"entry-{index}"),
            entry_version_id=f"version-{index}",
            dimension=f"What happened in review {index}?",
            statement=("A review was reported; publication remains unverified. " * 45),
            supporting_evidence_handles=(support,),
            support_evidence_count=1,
        )
        for index in range(80)
    )
    request = base.model_copy(
        update={
            "goal_saved_context": saved_context().model_copy(
                update={
                    "records": (
                        saved_context()
                        .records[0]
                        .model_copy(
                            update={
                                "text": saved_context().records[0].text
                                + (" Dated qualification remains. " * 900),
                            }
                        ),
                    )
                }
            ),
            "object_local_states": (
                ObjectLocalStateContext(
                    object_handle=base.context.resolved_objects[0].handle,
                    entries=entries,
                ),
            ),
        }
    )
    provider = ProductAskCliProvider(CodexCliConfig(), runner=lambda *a: pytest.fail("No call"))
    raw, raw_request = provider._prepare_question(
        request.model_copy(update={"max_input_characters": 1_000_000})
    )
    raw_size = len(raw) + len(json.dumps(_strict_output_schema(raw_request), ensure_ascii=False))
    assert raw_size > 100_000
    prompt, prepared = provider._prepare_question(request)
    total = len(prompt) + len(json.dumps(_strict_output_schema(prepared), ensure_ascii=False))
    packet = json.JSONDecoder().raw_decode(prompt.partition("QUESTION_RECORDS_JSON\n")[2])[0]
    assert total <= 100_000
    assert len(request.goal_saved_context.records[0].text) > 20_000
    assert packet["goal_saved_context"] == request.goal_saved_context.model_dump(mode="json")
    assert "derived" in packet["goal_saved_context_policy"]
    assert packet["record_catalog"]["evidence"][0]["handle"] == support.token
    assert packet["state_coverage"]["omitted_entry_count"] > 0


@pytest.mark.parametrize("originals", [False, True])
def test_saved_assessment_is_labeled_derived_in_cli_and_inherited_api(originals):
    import httpx2

    from fyralis.providers.ask_responses import AskResponsesProvider

    message = (
        "Use original sources to explain the saved assessment."
        if originals
        else ("Explain the saved assessment.")
    )
    base = turn(message)
    request = base.model_copy(
        update={
            "goal_saved_context": saved_context(),
            "context": base.context.model_copy(
                update={
                    "trigger": base.context.trigger.model_copy(
                        update={"question": message},
                    )
                }
            ),
        }
    )
    providers = [
        ProductAskCliProvider(CodexCliConfig(), runner=lambda *a: pytest.fail("No call")),
        AskResponsesProvider(
            CodexCliConfig(),
            invoke=lambda *a: pytest.fail("No call"),
            client=httpx2.Client(
                transport=httpx2.MockTransport(lambda _: pytest.fail("No API call"))
            ),
        ),
    ]
    try:
        for provider in providers:
            prompt = provider.render_prompt(request)
            packet = json.JSONDecoder().raw_decode(prompt.partition("QUESTION_RECORDS_JSON\n")[2])[
                0
            ]
            assert packet["goal_saved_context"]["records"][0]["record_id"] == "gap:research:1"
            assert "derived" in packet["goal_saved_context_policy"]
            assert "original Evidence" in packet["goal_saved_context_policy"]
            assert "Whether the August note replaces the July preprint remains unknown." in prompt
            assert request.goal_saved_context == saved_context()
    finally:
        providers[-1].close()


def test_native_enrichment_preserves_uncited_closure_withdrawal_and_principal_scope(maintained):
    runtime, model, reader, goal = maintained
    runtime.goal_gap_worker.run_once(reader)
    calls = len(model.requests)
    service = product_goals(runtime)
    request = product_request(reader, goal, "saved-judgment-ask")
    enriched = service.enrich_question(request)
    records = {record.kind: record for record in enriched.goal_saved_context.records}
    assert set(records) == {"assessment", "next"}
    assert all(record.freshness == "current" for record in records.values())
    assert "unknown" in records["assessment"].text
    assert "certificate" in records["next"].text
    gap = runtime.goal_gaps.get(reader, goal.goal_id).current_gap
    nxt = service._latest_next(reader, goal.goal_id, gap)
    assert gap.answer.goal_gap.model_dump_json() in records["assessment"].text
    assert nxt.answer.goal_next.model_dump_json() in records["next"].text
    saved_next = service.ask_saved(reader, goal.goal_id, "next")
    assert nxt.answer.goal_next.recommendation.question in saved_next["answer"]
    assert saved_next["summary_segment"]["factual"] is False
    assert enriched.goal_saved_context.goal_version_id == goal.version_id
    assert enriched.goal_feedback_inputs and enriched.context_evidence_ids
    assert len(model.requests) == calls
    assert service.enrich_question(enriched) == enriched  # Frozen, no latest-record substitution.
    runtime.answering.reauthorize_feedback(enriched)
    from fyralis.answering.stored_answers import stored_answer

    assert stored_answer(runtime.answering, enriched, state_entry_version_id=None) is None
    dependencies = {e for item in enriched.goal_feedback_inputs for e in item.evidence_ids}
    uncited = dependencies - set(enriched.context_evidence_ids)
    assert uncited, "Fixture must distinguish full custody from cited support."
    goal_inputs = uncited & set(goal.supporting_evidence_ids)
    assert goal_inputs, "This fixture's uncited input also establishes Goal visibility."
    withdrawn = sorted(goal_inputs)[0]
    with runtime.connect() as conn:
        old = conn.execute(
            "SELECT access_compartments FROM evidence.items WHERE tenant_id=%s AND evidence_id=%s",
            (reader.tenant_id, withdrawn),
        ).fetchone()[0]
        conn.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn-saved-input']::text[] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (reader.tenant_id, withdrawn),
        )
    try:
        with pytest.raises((QuestionNotAnswered, RetrievalError)):
            runtime.answering.reauthorize_feedback(enriched)
        # This uncited dependency establishes the Goal itself. Its native reader
        # must deny the Goal, rather than return even an empty authorized view.
        with pytest.raises(GoalGapDenied, match="absent or inaccessible"):
            service.enrich_question(product_request(reader, goal, "withdrawn-saved-ask"))
    finally:
        with runtime.connect() as conn:
            conn.execute(
                "UPDATE evidence.items SET access_compartments=%s WHERE tenant_id=%s "
                "AND evidence_id=%s",
                (old, reader.tenant_id, withdrawn),
            )
    runtime.answering.reauthorize_feedback(enriched)
    assert service.enrich_question(enriched) == enriched
    other = reader.model_copy(update={"principal_id": PrincipalId("other-saved-reader")})
    foreign = service.enrich_question(product_request(other, goal, "other-saved-ask"))
    assert not foreign.goal_saved_context.records
    assert len(model.requests) == calls
    with pytest.raises(ValueError, match="selected Goal"):
        QuestionRequest.model_validate_json(
            enriched.model_copy(
                update={
                    "goal_id": "a-different-goal",
                }
            ).model_dump_json()
        )


def test_native_saved_context_freezes_freshness_and_old_requests_do_not_enrich(maintained):
    runtime, model, reader, goal = maintained
    runtime.goal_gap_worker.run_once(reader)
    service = product_goals(runtime)
    before = service.enrich_question(product_request(reader, goal, "before-dirty"))
    pending = product_request(reader, goal, "before-replacement")
    pending = pending.model_copy(
        update={
            "snapshot": runtime.answering.freeze_product_request(pending),
        }
    )
    pending = service.select_question_goal(pending)
    assert pending.goal_saved_selection is not None and pending.goal_saved_context is None
    selected_ids = {record.record_id for record in before.goal_saved_context.records}
    assert selected_ids == {
        pending.goal_saved_selection.assessment_id,
        pending.goal_saved_selection.next_run_id,
    }
    runtime.goal_gaps.request_refresh(reader, goal.goal_id, "later-request-not-run")
    after = service.enrich_question(product_request(reader, goal, "after-dirty"))
    assert before.goal_saved_context.records[0].freshness == "current"
    assert after.goal_saved_context.records[0].freshness == "stale"
    assert (
        before.goal_saved_context.records[0].record_id
        == after.goal_saved_context.records[0].record_id
    )
    assert service.enrich_question(before) == before
    refresh = runtime.goal_gap_worker.run_once(reader)
    assert refresh.processed == 1 and refresh.failed == 0
    current = runtime.goal_gaps.read_saved_answer(reader, goal.goal_id).current_gap
    assert current.assessment_id and current.assessment_id not in selected_ids
    resumed = service.enrich_question(pending)
    assert resumed.goal_saved_selection is None
    assert {record.record_id for record in resumed.goal_saved_context.records} == selected_ids
    assert resumed.goal_saved_context.records[0].freshness == "stale"
    legacy = product_request(reader, goal, "frozen-old").model_copy(
        update={
            "config": SemanticExecutionConfig(
                product_question=True,
                prompt_version="product-ask-v33-source-reference-recovery",
            ),
        }
    )
    calls = len(model.requests)
    assert service.enrich_question(legacy) == legacy
    assert "goal_saved_context" not in legacy.model_dump(mode="json")
    assert len(model.requests) == calls


def test_goal_ask_context_does_not_build_assessment_display(maintained, monkeypatch):
    runtime, model, reader, goal = maintained
    runtime.goal_gap_worker.run_once(reader)
    calls = len(model.requests)
    service = product_goals(runtime)
    request = product_request(reader, goal, "saved-judgment-ask-no-display")

    def no_display_projection(*args, **kwargs):
        pytest.fail("Ask context must not assemble the Goal assessment display")

    monkeypatch.setattr(runtime.goal_gaps, "_assessment_read", no_display_projection)
    enriched = service.enrich_question(request)
    records = {record.kind: record for record in enriched.goal_saved_context.records}
    assert set(records) == {"assessment", "next"}
    assert all(record.freshness == "current" for record in records.values())
    assert enriched.goal_feedback_inputs and enriched.context_evidence_ids
    assert len(model.requests) == calls
