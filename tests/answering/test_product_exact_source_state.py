"""Exact source identity bounds ordinary ticket State synthesis and raw fallback."""

import pytest

from fyralis.answering import QuestionCoverageChanged, QuestionNotAnswered, QuestionRequest
from fyralis.app import compose_runtime
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import RunId
from fyralis.objects import ObjectRegistry
from fyralis.retrieval import PostgresRetrieval, RetrievalHandleError
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    ObjectLocalStateFormationContext,
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    SemanticExecutionConfig,
    SemanticTurnResponse,
)
from fyralis.semantic_loop.object_states import (
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
)
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object
from tests.support.semantic_loop_object_states import _start_run


@pytest.mark.parametrize("wrong_family", [False, True])
def test_explicit_ticket_qualified_state_or_exact_family_fallback_replays_and_reauthorizes(
    connection_factory,
    tenant,
    monkeypatch,
    wrong_family,
):
    viewer = principal(tenant)
    ledger = EvidenceLedger(connection_factory)
    objects = ObjectRegistry(connection_factory, ledger)
    owner = register_object(objects, tenant, "Vega", "ticket-state-owner")
    root = "jira://offline/DEMO-112"
    originals = tuple(
        commit_evidence(
            ledger,
            tenant,
            source="issues",
            item=item,
            locator=locator,
            content=content,
        )
        for item, locator, content in (
            (
                "root",
                root,
                "Vega proposed the DEMO-112 change; measured savings remain unverified.",
            ),
            ("comment", root + "/comment/one", "Vega requires the DEMO-112 prerequisite first."),
        )
    )
    other = commit_evidence(
        ledger,
        tenant,
        source="issues",
        item="other",
        locator="jira://offline/DEMO-113",
        content="Vega reported a different DEMO-113 change as complete.",
    )
    for evidence in (*originals, other):
        bind_objects(objects, evidence, (owner,), viewer)
    basis = (other,) if wrong_family else originals
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory)
    context = _start_run(retrieval, journal, tenant, viewer, basis[0], "ticket-state-seed")
    store = PostgresObjectLocalStateStore(connection_factory)
    target = store.load(tenant, viewer, context.snapshot, (owner.object_id,)).targets[0]
    statement = "DEMO-112 remains proposed with an unmet prerequisite; savings are not verified."
    mutation = make_object_local_state_entry_mutation(
        operation_ordinal=1,
        operation="add",
        dimension="What is DEMO-112's change status?",
        entry_id="ticket-status",
        entry_version=1,
        entry_version_id="ticket-status-v1",
        statement=statement,
        basis_evidence_ids=tuple(e.evidence_id for e in basis),
        grounded_object_ids=(owner.object_id,),
        predecessor_version_id=None,
        close_disposition=None,
        close_reason=None,
    )
    store.apply_effects(
        tenant,
        context.snapshot.scope_id,
        viewer,
        (
            make_object_local_state_entry_effect(
                effect_ordinal=1,
                object_id=owner.object_id,
                expected_object_version=target.object_version,
                expected_state_version=0,
                expected_prior_effect_digest=None,
                supporting_evidence_ids=tuple(e.evidence_id for e in basis),
                grounded_object_ids=(owner.object_id,),
                entry_mutations=(mutation,),
                active_entry_version_ids=(mutation.entry_version_id,),
                access_scope_digest=context.snapshot.access_scope_digest,
                formation_context=ObjectLocalStateFormationContext(
                    turn_request_digest="a" * 64,
                    model_evidence_ids=tuple(e.evidence_id for e in basis),
                    trigger_evidence_ids=(basis[0].evidence_id,),
                    search_evidence_ids=tuple(e.evidence_id for e in basis[1:]),
                ),
            ),
        ),
    )

    class Provider:
        calls = 0
        failure = None

        def deliberate(self, turn):
            try:
                return self.respond(turn)
            except Exception as error:
                self.failure = error
                raise

        def respond(self, turn):
            self.calls += 1
            if wrong_family:
                assert turn.question_state_entry_version_ids == ()
                assert {e.content for e in turn.context.visible_evidence} == {
                    e.candidate.content for e in originals
                }
                original = next(
                    e for e in turn.context.visible_evidence if e.source_locator == root
                )
                segment = AnswerSegment(
                    text=original.content,
                    factual=True,
                    citation_handles=(original.handle,),
                )
            else:
                assert turn.question_state_entry_version_ids == (mutation.entry_version_id,)
                assert {e.content for e in turn.context.visible_evidence} == {
                    e.candidate.content for e in originals
                }
                assert set(turn.model_evidence_handles) == {
                    e.handle for e in turn.context.visible_evidence
                }
                entry = next(e for s in turn.object_local_states for e in s.entries)
                assert entry.statement == statement and len(entry.supporting_evidence_handles) == 2
                segment = AnswerSegment(
                    text=entry.statement,
                    factual=True,
                    state_entry_version_ids=(entry.entry_version_id,),
                    citation_handles=entry.supporting_evidence_handles,
                )
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(segment,),
                        coverage_statement="The exact requested ticket family only.",
                    ),
                )
            )

    provider = Provider()
    app = compose_runtime(connection_factory, provider)

    def no_broad_recall(*args, **kwargs):
        raise AssertionError(
            "The exact reference establishes identity before optional broad recall"
        )

    monkeypatch.setattr(app.retrieval, "bootstrap", no_broad_recall)
    monkeypatch.setattr(app.retrieval, "_backend_candidates", no_broad_recall)
    request = QuestionRequest(
        tenant_id=tenant,
        principal=viewer,
        question_run_id=RunId("ordinary-ticket-state"),
        question="For DEMO-112, what changed and are the savings verified?",
        config=SemanticExecutionConfig(
            product_question=True,
            max_search_rounds=0,
            bootstrap_max_characters=8000,
        ),
    )
    try:
        released = app.answering.ask_with_receipt(request)
    except QuestionNotAnswered:
        if provider.failure is not None:
            raise provider.failure from None
        raise
    assert provider.calls == 1 and released.answer.searches == 0
    assert set(released.receipt.evidence_ids) >= {e.evidence_id for e in originals}
    for citation in released.answer.segments[0].citations:
        assert ledger.get(tenant, citation.evidence_id, viewer) is not None
    app.answering.reauthorize(viewer, released)
    replay = compose_runtime(connection_factory, provider).answering.ask_with_receipt(
        request.model_copy(update={"snapshot": released.answer.snapshot})
    )
    assert replay.answer.replayed and replay.answer.segments == released.answer.segments
    assert provider.calls == 1
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['private'] WHERE evidence_id=%s",
            (str(originals[1].evidence_id),),
        )
    with pytest.raises((QuestionCoverageChanged, QuestionNotAnswered, RetrievalHandleError)):
        app.answering.reauthorize(viewer, released)
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] WHERE evidence_id=%s",
            (str(originals[1].evidence_id),),
        )
    compose_runtime(connection_factory, provider).answering.reauthorize(viewer, released)
    assert provider.calls == 1
