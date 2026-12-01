import pytest

from fyralis.answering import QuestionAnsweringService, QuestionNotAnswered, QuestionRequest
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, RunId
from fyralis.objects import ObjectRegistry
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    RunCapability,
    RunMode,
    SemanticRunRequest,
)
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateFormationContext,
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
)
from tests.answering.test_question_service import StaticCoverage
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object


@pytest.mark.parametrize("citation_label", ["", "Citations: "])
def test_stored_answer_native_release_selection_ambiguity_scope_and_original(
    connection_factory, instant, tenant, monkeypatch, citation_label
):
    viewer = principal(tenant, "staff")
    clock = FrozenClock(instant)
    evidence = EvidenceLedger(connection_factory, clock=clock)
    support = commit_evidence(
        evidence,
        tenant,
        source="ask-source",
        item="budget",
        content="Quasar draft proposes a budget of 42 million, pending approval.",
        compartments=frozenset({"staff"}),
    )
    objects = ObjectRegistry(connection_factory, evidence, clock=clock)
    owner = register_object(objects, tenant, "Quasar", "ask-owner")
    bind_objects(objects, support, (owner,), viewer)
    retrieval = PostgresRetrieval(connection_factory, clock=clock)
    states = PostgresObjectLocalStateStore(connection_factory, clock=clock)
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("seed-stored-answer"),
            trigger_evidence_id=support.evidence_id,
        ),
    )
    journal = PostgresRunJournal(connection_factory, clock=clock)
    journal.begin_or_load(
        SemanticRunRequest(
            tenant_id=tenant,
            semantic_run_id=context.snapshot.scope_id,
            principal=viewer,
            mode=RunMode.ASSIMILATE,
            capabilities=frozenset({RunCapability.OBJECT_STATE}),
            context=context,
        )
    )
    question = "What budget did Quasar propose?"
    statement = "The draft proposes 42 million; approval is not established."
    mutation = make_object_local_state_entry_mutation(
        operation_ordinal=1,
        operation="add",
        dimension=question,
        entry_id="quasar-budget",
        entry_version=1,
        entry_version_id="quasar-budget-v1",
        statement=statement,
        basis_evidence_ids=(support.evidence_id,),
        grounded_object_ids=(owner.object_id,),
        predecessor_version_id=None,
        close_disposition=None,
        close_reason=None,
    )
    effect = make_object_local_state_entry_effect(
        effect_ordinal=1,
        object_id=owner.object_id,
        expected_object_version=owner.object_version,
        expected_state_version=0,
        expected_prior_effect_digest=None,
        supporting_evidence_ids=(support.evidence_id,),
        grounded_object_ids=(owner.object_id,),
        entry_mutations=(mutation,),
        active_entry_version_ids=(mutation.entry_version_id,),
        access_scope_digest=context.snapshot.access_scope_digest,
        formation_context=ObjectLocalStateFormationContext(
            turn_request_digest="1" * 64,
            model_evidence_ids=(support.evidence_id,),
            trigger_evidence_ids=(support.evidence_id,),
        ),
    )
    states.apply_effects(tenant, context.snapshot.scope_id, viewer, (effect,))

    class NoModel:
        def run(self, request):
            raise AssertionError("Stored answer must not call the semantic runner")

    service = QuestionAnsweringService(
        retrieval, NoModel(), StaticCoverage(), evidence, object_reader=objects, state_reader=states
    )

    def request(text=question, who=viewer, run="stored-1"):
        return QuestionRequest(
            tenant_id=tenant, principal=who, question_run_id=RunId(run), question=text
        )

    answer = service.ask_product(request())
    assert answer.semantic_calls == 0 and answer.searches == 0
    assert answer.answer_origin == "stored_state"
    assert answer.matched_question == question
    assert answer.segments[0].text == statement
    assert {c.evidence_id for c in answer.segments[0].citations} == {support.evidence_id}
    assert (
        evidence.get(tenant, answer.segments[0].citations[0].evidence_id, viewer).candidate.content
        == support.candidate.content
    )
    selected = service.ask_product(
        request("Read the selected answer", run="stored-selected"),
        state_entry_version_id=mutation.entry_version_id,
    )
    assert selected.segments == answer.segments or selected.segments[0].text == statement
    normalized = service.ask_product(
        request("WHAT BUDGET DID QUASAR PROPOSE!", run="stored-normalized")
    )
    assert normalized.segments[0].text == statement
    snapshot = retrieval.freeze_snapshot(tenant, viewer, RunId("lookup"))
    assert states.lookup_answers(tenant, viewer, snapshot, "What budget did Quasar approve?") == ()
    assert (
        states.lookup_answers(tenant, viewer, snapshot, "What budget did Quasar propose in 2027?")
        == ()
    )
    with pytest.raises(QuestionNotAnswered, match="no longer current or accessible"):
        service.ask_product(
            request(who=principal(tenant), run="stored-denied"),
            state_entry_version_id=mutation.entry_version_id,
        )
    with pytest.raises(QuestionNotAnswered, match="no longer current or accessible"):
        service.ask_product(request(run="stored-invented"), state_entry_version_id="invented")

    semantic_candidates = states.search(
        tenant,
        viewer,
        snapshot,
        "a paraphrase with unrelated vocabulary",
        candidate_entry_version_ids=(mutation.entry_version_id,),
    )
    assert semantic_candidates.targets[0].current.active_entries[0].statement == statement
    assert not states.search(
        tenant,
        principal(tenant),
        retrieval.freeze_snapshot(tenant, principal(tenant), RunId("private-candidate")),
        "unrelated vocabulary",
        candidate_entry_version_ids=(mutation.entry_version_id,),
    ).targets
    from fyralis.answering.product_requests import PostgresProductRequests, ProductRequestConflict

    store = PostgresProductRequests(connection_factory)
    frozen = request(run="durable-stored")
    frozen = frozen.model_copy(update={"snapshot": service.freeze_product_request(frozen)})
    row = store.submit(frozen, "1" * 64, None)
    assert row["status"] == "pending"
    store.run(service, viewer, str(frozen.question_run_id))
    row = store.read(viewer, str(frozen.question_run_id))
    assert row["status"] == "completed" and row["release_receipt"] is None
    restored = PostgresProductRequests(connection_factory)
    assert restored.answer(service, viewer, row).segments[0].text == statement
    restored.run(service, viewer, str(frozen.question_run_id))
    assert restored.read(viewer, str(frozen.question_run_id))["answer"] == row["answer"]
    with pytest.raises(ProductRequestConflict):
        restored.submit(frozen, "2" * 64, None)
    with pytest.raises(PermissionError):
        restored.read(principal(tenant), str(frozen.question_run_id))
    cancelled = request(run="cancelled-stored")
    restored.submit(cancelled, "3" * 64, None)
    assert restored.cancel(viewer, str(cancelled.question_run_id))["status"] == "cancelled"
    restored.run(service, viewer, str(cancelled.question_run_id))
    assert restored.read(viewer, str(cancelled.question_run_id))["answer"] is None
    deadline = request(run="expired-product-question")
    restored.submit(deadline, "5" * 64, None)
    assert not restored.cancelled(viewer, str(deadline.question_run_id))
    with connection_factory() as connection:
        connection.execute(
            "UPDATE semantic_runs.product_ask_requests "
            "SET created_at=clock_timestamp()-interval '21 minutes' WHERE request_id=%s",
            (str(deadline.question_run_id),),
        )
    assert restored.cancelled(viewer, str(deadline.question_run_id))

    from fyralis.answering.question_index import QuestionIndex, compatible_question

    class Embeddings:
        dimensions = 512
        model_digest = "ask-native-fixture"

        def __init__(self):
            self.calls = []

        def embed(self, texts):
            self.calls.append(texts)
            return tuple((1.0,) * 512 for _ in texts)

    embeddings = Embeddings()
    index = QuestionIndex(connection_factory, embeddings)
    assert index.nominate(tenant, "unprepared query") == ()
    assert embeddings.calls == []
    preparation = index.prepare(tenant, viewer, snapshot, states)
    assert preparation["authorized_questions"] == 1
    assert index.equivalent(tenant, "Which budget did Quasar propose?") is not None
    spent = len(embeddings.calls)
    assert index.equivalent(tenant, "Which budget did Quasar propose?") is not None
    assert len(embeddings.calls) == spent
    assert not compatible_question("What budget did Quasar approve?", question)
    assert not compatible_question("What budget did Quasar propose in 2027?", question)
    assert (
        index.equivalent(tenant, "What budget did Quasar propose, and what was its cost?") is None
    )
    assert index.equivalent(tenant, "What verified budget did Quasar propose?") is None
    assert not compatible_question(
        "What did Bob request from Alice?", "What did Alice request from Bob?"
    )

    import json
    import subprocess

    from fyralis.providers.codex_cli import CodexCliConfig, CodexCliProvider
    from fyralis.semantic_loop import (
        AnswerCall,
        AnswerSegment,
        SearchCall,
        SemanticExecutionConfig,
        SemanticLoop,
        SemanticTurnResponse,
        TrustedAdmission,
    )
    from tests.support.providers_codex_cli import _output_path

    def search_wire(command, prompt, workspace, timeout):
        payload = json.JSONDecoder().raw_decode(
            prompt.split("SEMANTIC_TURN_REQUEST_JSON_BEGIN\n", 1)[1]
        )[0]
        assert payload["search_limits"] == {"max_results": 12, "max_characters": 20_000}
        _output_path(command).write_text(
            json.dumps({"calls": [{"tool": "search_memory", "questions": ["Quasar draft budget"]}]})
        )
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    search_transport = CodexCliProvider(CodexCliConfig(), runner=search_wire)

    class QuotationProvider:
        def __init__(self):
            self.calls = 0
            self.turns = []

        def deliberate(self, turn):
            self.calls += 1
            self.turns.append(turn)
            if self.calls == 1:
                decoded = search_transport.deliberate(turn)
                return decoded
            raw = next(
                e
                for context in (turn.context, *(r.results for r in turn.search_results))
                for e in context.visible_evidence
            )
            quote = "Quasar approved 42 million." if self.calls == 2 else support.candidate.content
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text='Draft proposal: "'
                                + quote
                                + '" ['
                                + citation_label
                                + raw.handle.token
                                + "]",
                                factual=True,
                                citation_handles=(raw.handle,),
                            ),
                        ),
                        coverage_statement="ignored",
                    ),
                )
            )

    provider = QuotationProvider()
    native = SemanticLoop(
        provider,
        retrieval,
        retrieval,
        TrustedAdmission(evidence, objects),
        None,
        journal,
        object_state_store=states,
        question_cancelled=store.cancelled,
    )
    native_service = QuestionAnsweringService(
        retrieval,
        native,
        StaticCoverage(),
        evidence,
        object_reader=objects,
        state_reader=states,
        product_requests=store,
    )
    quote_request = request(
        "Quote the original Quasar draft budget.", run="recoverable-quote"
    ).model_copy(
        update={
            "config": SemanticExecutionConfig(
                product_question=True,
                max_search_rounds=2,
                search_max_results=12,
                search_max_characters=20_000,
            ),
            "state_candidate_version_ids": (mutation.entry_version_id,),
        }
    )
    quote_request = quote_request.model_copy(
        update={"snapshot": native_service.freeze_product_request(quote_request)}
    )
    store.submit(quote_request, "4" * 64, None)
    # Reproduce a signed answer from the earlier publisher, which preserved this
    # model annotation. Current readers must format it without rewriting the receipt.
    import fyralis.answering.service as release_module

    original_strip = release_module.strip_citations
    with monkeypatch.context() as historical:
        historical.setattr(
            release_module, "strip_citations", lambda value, **_: original_strip(value)
        )
        store.run(native_service, viewer, str(quote_request.question_run_id))
    quote_row = store.read(viewer, str(quote_request.question_run_id))
    assert quote_row["status"] == "completed", quote_row["error_code"]
    assert provider.calls == 3
    recovered = PostgresProductRequests(connection_factory).answer(
        native_service, viewer, quote_row
    )
    assert support.candidate.content in recovered.segments[0].text
    assert recovered.semantic_calls == 3
    PostgresProductRequests(connection_factory).run(
        native_service, viewer, str(quote_request.question_run_id)
    )
    assert provider.calls == 3

    import asyncio

    from fyralis.product import ProductAskHttpApp

    http_app = ProductAskHttpApp(native_service, authenticate=lambda _: viewer)
    retained = store.read(viewer, str(quote_request.question_run_id))
    token = retained["answer"]["segments"][0]["citations"][0]["handle"]["token"]
    assert token in retained["answer"]["segments"][0]["text"]

    async def read_saved():
        sent = []

        async def send(message):
            sent.append(message)

        await http_app(
            {
                "type": "http",
                "method": "GET",
                "headers": [],
                "path": "/ask/" + str(quote_request.question_run_id),
            },
            None,
            send,
        )
        assert sent[0]["status"] == 200
        return json.loads(sent[-1]["body"])

    displayed = asyncio.run(read_saved())
    assert token not in displayed["segments"][0]["text"]
    assert token not in displayed["answer"]
    assert displayed["segments"][0]["citations"][0]["handle"]["token"] == token
    assert store.read(viewer, str(quote_request.question_run_id)) == retained
    assert provider.calls == 3  # Reading never regenerates or re-signs the old answer.

    from fyralis.providers.codex_cli import CodexCliConfig, CodexCliProvider
    from fyralis.semantic_loop import SemanticModelPreflightError

    transport = CodexCliProvider(CodexCliConfig())
    prompt = transport.render_prompt(provider.turns[-1])
    assert "Memory mutation is forbidden" in prompt
    assert "mutable_proposition_handles` for replace" not in prompt
    transport.preflight(provider.turns[-1])
    comparison_turn = provider.turns[-1].model_copy(
        update={
            "context": provider.turns[-1].context.model_copy(
                update={
                    "trigger": provider.turns[-1].context.trigger.model_copy(
                        update={"question": "Compare the original sources for the Quasar proposal."}
                    )
                }
            )
        }
    )
    comparison_payload = transport.render_payload(comparison_turn)
    leads = [
        entry for state in comparison_payload["object_local_states"] for entry in state["entries"]
    ]
    assert leads and all("statement" not in entry for entry in leads)
    assert comparison_payload["state_leads_compacted"]
    assert all(
        set(entry) == {"dimension", "statement_excerpt", "supporting_evidence_handles"}
        for entry in leads
    )
    assert all(entry["supporting_evidence_handles"] for entry in leads)
    assert provider.turns[-1].object_local_states[0].entries[0].statement
    final_comparison = transport.render_payload(
        comparison_turn.model_copy(update={"remaining_search_rounds": 0})
    )
    assert "object_local_states" not in final_comparison
    assert final_comparison["record_catalog"] == comparison_payload["record_catalog"]
    assert final_comparison["search_results"] == comparison_payload["search_results"]
    state_comparison = comparison_turn.model_copy(
        update={
            "context": comparison_turn.context.model_copy(
                update={
                    "trigger": comparison_turn.context.trigger.model_copy(
                        update={"question": "Compare sources for the Quasar proposal."}
                    )
                }
            ),
            "remaining_search_rounds": 0,
        }
    )
    state_payload = transport.render_payload(state_comparison)
    delivered = state_payload["object_local_states"][0]["entries"][0]
    issued = state_comparison.object_local_states[0].entries[0]
    assert delivered["statement"] == issued.statement
    assert delivered["entry_version_id"] == issued.entry_version_id
    assert "state_leads_omitted" not in state_payload
    with pytest.raises(SemanticModelPreflightError, match="question_input_budget_exceeded"):
        transport.preflight(
            provider.turns[-1].model_copy(update={"max_input_characters": len(prompt) - 1})
        )

    class LegacyEmbeddingTrap:
        model_digest = "legacy-discovery-must-not-run"
        dimensions = 512
        calls = 0

        def embed(self, texts):
            self.calls += 1
            raise AssertionError(
                "Product questions must never populate the legacy discovery corpus"
            )

    legacy_embedding = LegacyEmbeddingTrap()
    isolated_states = PostgresObjectLocalStateStore(
        connection_factory, clock=clock, embedding_transport=legacy_embedding
    )

    class CancellingProvider:
        calls = 0

        def deliberate(self, turn):
            self.calls += 1
            store.cancel(viewer, "cancel-after-first")
            return SemanticTurnResponse(calls=(SearchCall(questions=("Quasar draft budget",)),))

    cancelling = CancellingProvider()
    cancelled_native = SemanticLoop(
        cancelling,
        retrieval,
        retrieval,
        TrustedAdmission(evidence, objects),
        None,
        journal,
        object_state_store=isolated_states,
        question_cancelled=store.cancelled,
    )
    cancelled_service = QuestionAnsweringService(
        retrieval,
        cancelled_native,
        StaticCoverage(),
        evidence,
        object_reader=objects,
        state_reader=states,
    )
    cancelled_request = request(
        "Investigate Quasar draft budget", run="cancel-after-first"
    ).model_copy(
        update={"config": SemanticExecutionConfig(product_question=True, max_search_rounds=2)}
    )
    cancelled_request = cancelled_request.model_copy(
        update={"snapshot": cancelled_service.freeze_product_request(cancelled_request)}
    )
    store.submit(cancelled_request, "5" * 64, None)
    store.run(cancelled_service, viewer, str(cancelled_request.question_run_id))
    assert legacy_embedding.calls == 0
    assert cancelling.calls == 1
    assert store.read(viewer, "cancel-after-first")["status"] == "cancelled"

    # A saved response must not turn an old State version into a second truth store.
    revised_context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("revise-stored-answer"),
            trigger_evidence_id=support.evidence_id,
        ),
    )
    journal.begin_or_load(
        SemanticRunRequest(
            tenant_id=tenant,
            semantic_run_id=revised_context.snapshot.scope_id,
            principal=viewer,
            mode=RunMode.ASSIMILATE,
            capabilities=frozenset({RunCapability.OBJECT_STATE}),
            context=revised_context,
        )
    )
    revision = make_object_local_state_entry_mutation(
        operation_ordinal=1,
        operation="revise",
        dimension=question,
        entry_id=mutation.entry_id,
        entry_version=2,
        entry_version_id="quasar-budget-v2",
        statement="Quasar's draft budget is 42 million, pending approval.",
        basis_evidence_ids=(support.evidence_id,),
        grounded_object_ids=(owner.object_id,),
        predecessor_version_id=mutation.entry_version_id,
        close_disposition=None,
        close_reason=None,
    )
    revision_effect = make_object_local_state_entry_effect(
        effect_ordinal=1,
        object_id=owner.object_id,
        expected_object_version=owner.object_version,
        expected_state_version=1,
        expected_prior_effect_digest=effect.effect_digest,
        supporting_evidence_ids=(support.evidence_id,),
        grounded_object_ids=(owner.object_id,),
        entry_mutations=(revision,),
        active_entry_version_ids=(revision.entry_version_id,),
        access_scope_digest=context.snapshot.access_scope_digest,
        formation_context=effect.formation_context,
    )
    states.apply_effects(tenant, revised_context.snapshot.scope_id, viewer, (revision_effect,))
    fresh = service.ask_product(request(run="read-revised-stored-answer"))
    assert fresh.state_entry_version_id == revision.entry_version_id
    assert fresh.segments[0].text == revision.statement and fresh.semantic_calls == 0
    with pytest.raises(QuestionNotAnswered, match="no longer current or accessible"):
        restored.answer(service, viewer, row)


def test_original_intent_is_shared_and_keeps_business_audit_in_state():
    from fyralis.semantic_loop.question_intent import (
        comparison_question,
        first_person_question,
        quotation_requested,
        requires_originals,
    )

    assert requires_originals("Compare the originals for September 10 and 17")
    assert requires_originals("Quote the original passage")
    assert requires_originals("Audit the sources for this claim")
    assert not requires_originals("What is the human audit status?")
    assert not requires_originals("What did the Further Testing Plan propose?")
    goal_orientation = (
        "\nSelected pursuit (orientation, not independent Evidence):\n"
        "Obtain a quote; compare the original sources and clarify my authority."
    )
    # Every intent consumer classifies the user's question, not attached Goal text.
    ordinary = "Has the proposed policy been issued?" + goal_orientation
    assert not quotation_requested(ordinary)
    assert not comparison_question(ordinary)
    assert not first_person_question(ordinary)
    assert not requires_originals(ordinary)
    assert quotation_requested("Quote the original passage." + goal_orientation)
    assert comparison_question("Compare the original sources." + goal_orientation)
    assert first_person_question("What am I being asked?" + goal_orientation)
