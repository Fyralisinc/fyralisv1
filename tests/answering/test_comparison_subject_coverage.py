"""A crowded named subject cannot hide the other requested original."""

import pytest

from fyralis.answering import QuestionRequest
from fyralis.app import compose_runtime
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, RunId
from fyralis.objects import ObjectRegistry
from fyralis.retrieval import PostgresRetrieval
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
from tests.support.semantic_loop_state_discovery import answer_snapshot


def test_original_comparison_and_followup_deliver_both_subjects_and_recover_access(
    connection_factory,
    instant,
    tenant,
    monkeypatch,
):
    viewer = principal(tenant)
    evidence_ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    object_registry = ObjectRegistry(
        connection_factory,
        evidence_ledger,
        clock=FrozenClock(instant),
    )
    store = PostgresObjectLocalStateStore(connection_factory)
    rows = []
    for name, dimension, text in (
        ("Atlas", "What Atlas status was reported?", "Atlas status reported as planned. " * 40),
        (
            "Bridge",
            "What does the permissionless-challenging note propose?",
            "Permissionless note is ready for review; publication is unverified.",
        ),
        (
            "Ticket",
            "What does the AI SRE bot require for Atlas?",
            "AI SRE bot is reported Done; alert-to-Slack validation is unverified.",
        ),
    ):
        owner = register_object(object_registry, tenant, name, name.lower())
        raw = commit_evidence(
            evidence_ledger,
            tenant,
            source=name,
            item="1",
            content=name + ": " + text,
        )
        bind_objects(object_registry, raw, (owner,), viewer)
        run = RunId("seed-" + name)
        context = _start_run(
            PostgresRetrieval(connection_factory),
            PostgresRunJournal(connection_factory),
            tenant,
            viewer,
            raw,
            str(run),
        )
        target = store.load(tenant, viewer, context.snapshot, (owner.object_id,)).targets[0]
        mutation = make_object_local_state_entry_mutation(
            operation_ordinal=1,
            operation="add",
            dimension=dimension,
            entry_id=name,
            entry_version=1,
            entry_version_id=name + "-v1",
            statement=text,
            basis_evidence_ids=(raw.evidence_id,),
            grounded_object_ids=(owner.object_id,),
            predecessor_version_id=None,
            close_disposition=None,
            close_reason=None,
        )
        store.apply_effects(
            tenant,
            run,
            viewer,
            (
                make_object_local_state_entry_effect(
                    effect_ordinal=1,
                    object_id=owner.object_id,
                    expected_object_version=target.object_version,
                    expected_state_version=0,
                    expected_prior_effect_digest=None,
                    supporting_evidence_ids=(raw.evidence_id,),
                    grounded_object_ids=(owner.object_id,),
                    entry_mutations=(mutation,),
                    active_entry_version_ids=(mutation.entry_version_id,),
                    access_scope_digest=context.snapshot.access_scope_digest,
                    formation_context=ObjectLocalStateFormationContext(
                        turn_request_digest="9" * 64,
                        model_evidence_ids=(raw.evidence_id,),
                        trigger_evidence_ids=(raw.evidence_id,),
                    ),
                ),
            ),
        )
        rows.append((owner, raw))
    question = (
        "Compare original sources for the permissionless-challenging note and AI SRE bot for Atlas."
    )
    snapshot = answer_snapshot(connection_factory, tenant, viewer, question)
    expected = {rows[1][0].object_id, rows[2][0].object_id}
    found = store.search(tenant, viewer, snapshot, question, max_entries=2)
    assert {t.object_id for t in found.targets} == expected
    batched, prepared = store._prepare_lexical_search_many(
        tenant,
        viewer,
        snapshot,
        (question,),
        max_entries=2,
    )
    reused, _ = store._prepare_lexical_search_many(
        tenant,
        viewer,
        snapshot,
        (question,),
        max_entries=2,
        previous=prepared,
    )
    assert batched == reused == (found,)

    class Author:
        calls = 0

        def deliberate(self, turn):
            self.calls += 1
            originals = [e for e in turn.context.visible_evidence if "unverified" in e.content]
            assert len(originals) == 2
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=tuple(
                            AnswerSegment(
                                text=e.content, factual=True, citation_handles=(e.handle,)
                            )
                            for e in originals
                        ),
                        coverage_statement=(
                            "Reported readiness and Done are not independent verification."
                        ),
                    ),
                )
            )

    author = Author()
    app = compose_runtime(connection_factory, author)
    search = app.object_states.search

    def bounded(*args, **kwargs):
        return search(*args, **{**kwargs, "max_entries": 2})

    monkeypatch.setattr(app.object_states, "search", bounded)
    request = QuestionRequest(
        tenant_id=tenant,
        principal=viewer,
        question_run_id=RunId("comparison"),
        question=question,
        config=SemanticExecutionConfig(product_question=True),
    )
    request = request.model_copy(update={"snapshot": app.answering.freeze_product_request(request)})
    released = app.answering.ask_with_receipt(request)
    assert {c.evidence_id for s in released.answer.segments for c in s.citations} == {
        rows[1][1].evidence_id,
        rows[2][1].evidence_id,
    }
    assert app.answering.ask_with_receipt(request).answer.replayed and author.calls == 1
    support = rows[1][1].evidence_id
    try:
        with connection_factory() as c:
            c.execute(
                "UPDATE evidence.items SET access_compartments=ARRAY['revoked'] "
                "WHERE tenant_id=%s AND evidence_id=%s",
                (str(tenant), str(support)),
            )
        denied = store.search(tenant, viewer, snapshot, question, max_entries=2)
        assert not any(t.object_id == rows[1][0].object_id for t in denied.targets)
        with pytest.raises(
            Exception, match=r"inaccessible|visible|authorized|unresolvable|coverage"
        ):
            app.answering.reauthorize(viewer, released)
    finally:
        with connection_factory() as c:
            c.execute(
                "UPDATE evidence.items SET access_compartments='{}' "
                "WHERE tenant_id=%s AND evidence_id=%s",
                (str(tenant), str(support)),
            )
    assert store.search(tenant, viewer, snapshot, question, max_entries=2) == found
    app.answering.reauthorize(viewer, released)
    followup = request.model_copy(
        update={
            "question_run_id": RunId("comparison-followup"),
            "snapshot": None,
            "question": (
                "From those original records, which is finished?\n\n"
                "Reading context (earlier dialogue):\nQuestion: "
                + question
                + "\nAnswer: Unrelated project is approved."
            ),
        }
    )
    monkeypatch.setattr(
        app.retrieval,
        "bootstrap",
        lambda *a, **kw: pytest.fail("Source follow-up must start from its user subjects"),
    )
    answer = app.answering.ask_with_receipt(followup)
    assert len(answer.answer.segments) == 2 and author.calls == 2
