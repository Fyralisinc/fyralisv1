"""Fresh Product source referents survive native routing without inheriting claims."""

import json
import re
from pathlib import Path

import pytest

from fyralis.answering import QuestionNotAnswered, QuestionRequest
from fyralis.answering.service import QuestionAnsweringService, _product_source_references
from fyralis.app import compose_runtime
from fyralis.foundation import RunId, TenantId
from fyralis.providers.codex_transport import CodexCliConfig
from fyralis.providers.product_ask_cli import ProductAskCliProvider
from fyralis.retrieval import PostgresRetrieval, RetrievalError
from fyralis.semantic_loop import (
    PostgresObjectLocalStateStore,
    SemanticExecutionConfig,
    SemanticRunConflict,
)
from scripts.serve_company_preview import AskCalls
from tests.answering import test_product_comparison_packet as comparison
from tests.goals.test_unified_goal_reasoning import (
    postgres_database_url as postgres_database_url,
)
from tests.providers.test_product_ask_cli import output
from tests.retrieval.conftest import principal

VERSION = "product-ask-v33-source-reference-recovery"
OLD_VERSION = "product-ask-v32-neutral-source-attribution"
FOLLOWUP = "Which of those can we call finished, and what remains an inference?"


def _question(current, prior, assistant="The research lead finished everything."):
    return (
        current
        + "\n\nReading context (earlier dialogue):\nQuestion: "
        + prior
        + "\nAnswer: "
        + assistant
    )


def _request(tenant, viewer, question, *, version=VERSION, run="source-followup", goal=None):
    return QuestionRequest(
        tenant_id=tenant,
        principal=viewer,
        question_run_id=RunId(run),
        question=question,
        user_message=question.partition("\n\nReading context (")[0],
        goal_id=goal,
        config=SemanticExecutionConfig(
            provider_id="codex-cli",
            prompt_version=version,
            product_question=True,
            protocol_version="capability-calls-v55",
            bootstrap_max_characters=20_000,
            native_context_characters=100_000,
            search_max_characters=16_000,
            max_search_rounds=1,
            max_questions_per_search=2,
        ),
    )


@pytest.mark.parametrize(
    "current,version,goal,expected",
    [
        (FOLLOWUP, VERSION, None, ("synthetic://prior/note", "jira://offline/TEST-7")),
        ("Use synthetic://current/record instead.", VERSION, None, ("synthetic://current/record",)),
        (FOLLOWUP, OLD_VERSION, None, ()),
        (FOLLOWUP, VERSION, "selected-goal", ()),
        ("Search more broadly about those outcomes.", VERSION, None, ()),
        ("What are Atlas observability requirements?", VERSION, None, ()),
    ],
)
def test_followup_references_use_only_relevant_prior_user_question(
    current,
    version,
    goal,
    expected,
):
    tenant = TenantId("source-reference-test")
    question = _question(
        current,
        "Compare synthetic://prior/note and jira://offline/TEST-7.",
        "The research lead finished synthetic://assistant-only/claim.",
    )
    request = _request(tenant, principal(tenant), question, version=version, goal=goal)
    assert _product_source_references(request) == expected
    assert all("assistant-only" not in reference for reference in expected)

    # The nomination producer must make the same routing decision as answer_steps.
    nominations = []

    class Index:
        def nominate(self, *args, **kwargs):
            nominations.append((args, kwargs))
            return ()

    service = object.__new__(QuestionAnsweringService)
    service._question_index = Index()
    assert service.prepare_product_context(request) == request
    assert bool(nominations) is not bool(expected)


def _packet(prompt):
    return json.JSONDecoder().raw_decode(prompt.partition("QUESTION_RECORDS_JSON\n")[2])[0]


def _answer(originals):
    return {
        "calls": [
            {
                "tool": "answer",
                "message_interpretation": {
                    "report_kind": "none",
                    "report_passages": [],
                    "action": None,
                },
                "segments": [
                    {"text": item["content"], "factual": True, "basis": [item["handle"]]}
                    for item in originals
                ],
                "coverage_statement": "Reported review readiness and Done status do not verify "
                "publication or alert-to-channel acceptance.",
            }
        ]
    }


def _replay_and_access(connection_factory, tenant, viewer, app, request, released, source):
    app.answering.reauthorize(viewer, released)
    replay = app.answering.ask_with_receipt(request)
    assert replay.answer.replayed and replay.answer.segments == released.answer.segments
    try:
        with connection_factory() as connection:
            connection.execute(
                "UPDATE evidence.items SET access_compartments=ARRAY['revoked'] "
                "WHERE tenant_id=%s AND evidence_id=%s",
                (tenant, source),
            )
        with pytest.raises((QuestionNotAnswered, SemanticRunConflict, RetrievalError)):
            app.answering.reauthorize(viewer, released, require_current_coverage=False)
    finally:
        with connection_factory() as connection:
            connection.execute(
                "UPDATE evidence.items SET access_compartments='{}' "
                "WHERE tenant_id=%s AND evidence_id=%s",
                (tenant, source),
            )
    app.answering.reauthorize(viewer, released)
    assert app.answering.ask_with_receipt(request).answer.segments == released.answer.segments


def test_referenced_followup_receives_both_native_originals_before_first_cli_call(
    connection_factory,
    tenant,
    tmp_path,
    record_property,
):
    viewer, _evidence, _objects, _store, sources = comparison.population(connection_factory, tenant)
    prior = (
        "Compare the permissionless note in "
        + sources["aa-note-v1"].candidate.source_locator
        + " and AI SRE bot in "
        + sources["zz-sre-v1"].candidate.source_locator
        + "."
    )
    seen = []

    def runner(command, prompt, _workspace, _timeout, **kwargs):
        packet = _packet(prompt)
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        assert len(prompt) + len(json.dumps(schema, ensure_ascii=False)) <= 100_000
        assert packet["CURRENT_USER_MESSAGE"] == FOLLOWUP
        assert not packet.get("object_local_states")
        assert not packet.get("state_questions")
        assert not packet.get("omitted_state_leads")
        originals = packet["record_catalog"]["evidence"]
        note = next(item for item in originals if "permissionless note" in item["content"])
        sre = next(item for item in originals if "AI SRE bot" in item["content"])
        assert "publication is unverified" in note["content"]
        assert "alert-to-channel validation is unverified" in sre["content"]
        seen.append([note["content"], sre["content"]])
        return output(command, _answer((note, sre)), kwargs)

    ledger = AskCalls(tmp_path / "calls", calls=1, runner=runner)
    app = compose_runtime(
        connection_factory,
        ProductAskCliProvider(
            CodexCliConfig(),
            runner=ledger.invoke,
        ),
    )
    request = _request(tenant, viewer, _question(FOLLOWUP, prior))
    request = request.model_copy(update={"snapshot": app.answering.freeze_product_request(request)})
    try:
        released = app.answering.ask_with_receipt(request)
        assert released.answer.semantic_calls == 1 and released.answer.searches == 0
        assert {
            citation.evidence_id
            for segment in released.answer.segments
            for citation in segment.citations
        } == {
            sources["aa-note-v1"].evidence_id,
            sources["zz-sre-v1"].evidence_id,
        }
        _replay_and_access(
            connection_factory,
            tenant,
            viewer,
            app,
            request,
            released,
            sources["aa-note-v1"].evidence_id,
        )
        assert len(seen) == 1
    finally:
        record_property("followup_source_packets", json.dumps(seen))
        ledger.close()


@pytest.mark.parametrize(
    "form,version",
    [
        ("bare", VERSION),
        ("commands_and_semantic", VERSION),
        ("bare", OLD_VERSION),
    ],
)
def test_native_locator_search_keeps_exact_read_charged_and_semantic_batch_separate(
    connection_factory,
    tenant,
    tmp_path,
    monkeypatch,
    record_property,
    form,
    version,
):
    viewer, _evidence, _objects, _store, sources = comparison.population(connection_factory, tenant)
    locator = sources["aa-note-v1"].candidate.source_locator
    retrievals, state_questions, seen = [], [], []
    native_search = PostgresRetrieval.search
    native_states = PostgresObjectLocalStateStore.search_many

    def search(self, _tenant, _principal, request):
        retrievals.append(request.questions)
        return native_search(self, _tenant, _principal, request)

    def states(self, _tenant, _principal, snapshot, questions, **kwargs):
        state_questions.append(questions)
        return native_states(self, _tenant, _principal, snapshot, questions, **kwargs)

    monkeypatch.setattr(PostgresRetrieval, "search", search)
    monkeypatch.setattr(PostgresObjectLocalStateStore, "search_many", states)

    def runner(command, prompt, _workspace, _timeout, **kwargs):
        packet = _packet(prompt)
        seen.append(packet)
        if len(seen) == 1:
            # The actor recovers the requested source from emitted user dialogue,
            # never from a SemanticTurnRequest or hidden Evidence identity.
            prior = packet["context"]["trigger"]["question"]
            chosen = re.search(r"synthetic://[^\s.]+(?:\.[^\s.]+)*", prior).group(0)
            questions = (
                [chosen]
                if form == "bare"
                else [
                    "Open " + chosen,
                    "What validation does the AI SRE bot require?",
                ]
            )
            wire = {"calls": [{"tool": "search_memory", "questions": questions}]}
        else:
            assert len(seen) == 2
            note = next(
                item
                for item in packet["record_catalog"]["evidence"]
                if "permissionless note" in item["content"]
            )
            assert "publication is unverified" in note["content"]
            wire = _answer((note,))
        return output(command, wire, kwargs)

    ledger = AskCalls(tmp_path / "calls", calls=2, runner=runner)
    app = compose_runtime(
        connection_factory,
        ProductAskCliProvider(
            CodexCliConfig(),
            runner=ledger.invoke,
        ),
    )
    current = "What does the AI SRE bot require for Atlas?"
    request = _request(
        tenant,
        viewer,
        _question(
            current,
            "What did the permissionless note in " + locator + " say?",
        ),
        version=version,
        run="locator-search",
    )
    request = request.model_copy(update={"snapshot": app.answering.freeze_product_request(request)})
    try:
        released = app.answering.ask_with_receipt(request)
        assert released.answer.semantic_calls == 2 and released.answer.searches == 1
        assert released.answer.segments[0].citations[0].evidence_id == (
            sources["aa-note-v1"].evidence_id
        )
        if version == OLD_VERSION:
            assert retrievals == [(locator,)]
            assert state_questions == [(locator,)]
        elif form == "bare":
            assert retrievals == [("Read " + locator,)]
            assert state_questions == []
        else:
            assert retrievals == [
                ("Open " + locator, "What validation does the AI SRE bot require?")
            ]
            assert state_questions == [("What validation does the AI SRE bot require?",)]
        _replay_and_access(
            connection_factory,
            tenant,
            viewer,
            app,
            request,
            released,
            sources["aa-note-v1"].evidence_id,
        )
        assert len(seen) == 2
    finally:
        record_property(
            "locator_search_packets",
            json.dumps(
                {
                    "retrievals": retrievals,
                    "state_questions": state_questions,
                    "packet_count": len(seen),
                }
            ),
        )
        ledger.close()
