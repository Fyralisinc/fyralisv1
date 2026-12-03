"""Prove ambiguity correction through durable Ask and the existing original reader."""

import pytest

from fyralis.answering import QuestionCoverageChanged, QuestionNotAnswered, QuestionRequest
from fyralis.answering.product_requests import PostgresProductRequests
from fyralis.app import compose_runtime
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, RunId
from fyralis.objects import ObjectRegistry
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    SemanticExecutionConfig,
    SemanticTurnResponse,
)
from tests.answering.test_staged_answer_recovery import HostLost, interrupt_after_staging
from tests.retrieval.conftest import commit_evidence, principal, register_object
from tests.support.semantic_loop_state_discovery import seed


def test_ambiguous_ticket_clarifies_corrects_releases_original_and_recovers(
    connection_factory,
    tenant,
    instant,
):
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    viewer = principal(tenant)
    ids = []
    for number in (112, 113, 999):
        owner = register_object(registry, tenant, f"Work {number}", f"work-{number}")
        seed(
            connection_factory,
            ledger,
            registry,
            tenant,
            owner,
            f"DEMO-{number} is Done; measured savings are unverified.",
            viewer=principal(tenant, "private") if number == 999 else viewer,
        )
        ids.append(f"{owner.object_id}-role-v1")
    original = commit_evidence(
        ledger,
        tenant,
        source="jira",
        item="112",
        locator="jira://offline/DEMO-112",
        content="DEMO-112 is Done after configuration review; spending reduction was not measured.",
    )

    class Provider:
        calls = 0

        def deliberate(self, turn):
            self.calls += 1
            assert turn.max_input_characters == 200_000
            assert turn.object_local_states == ()
            assert turn.question_state_entry_version_ids == ()
            assert "DEMO-112" in turn.context.trigger.question
            evidence = next(
                e
                for e in turn.context.visible_evidence
                if e.source_locator == original.candidate.source_locator
            )
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text=evidence.content,
                                factual=True,
                                citation_handles=(evidence.handle,),
                            ),
                        ),
                        coverage_statement="Chosen ticket only; measured savings remain unknown.",
                    ),
                )
            )

    provider = Provider()
    app = compose_runtime(connection_factory, provider)
    service = app.answering
    request = QuestionRequest(
        tenant_id=tenant,
        principal=viewer,
        question_run_id=RunId("ambiguous-ticket"),
        question="Does the completed cost-reduction ticket prove measured savings?",
        state_candidate_version_ids=tuple(ids),
        config=SemanticExecutionConfig(product_question=True, bootstrap_max_characters=36_000),
    )
    store = service.product_requests
    assert store is not None
    store.submit(request, "a" * 64, None)
    # Lookup-only misses do not dispatch a model or lose durable cancellation/recovery.
    assert store.run(service, viewer, str(request.question_run_id), lookup_only=True) is None
    assert provider.calls == 0
    interrupted = PostgresProductRequests(interrupt_after_staging(connection_factory))
    with pytest.raises(HostLost):
        interrupted.run(service, viewer, str(request.question_run_id))
    staged = store.read(viewer, str(request.question_run_id))
    assert staged["status"] == "running" and staged["release_receipt"] is None
    recovered = compose_runtime(connection_factory, provider).answering
    answer = recovered.product_requests.run(recovered, viewer, str(request.question_run_id))
    assert answer is not None and answer.answer_origin == "clarification"
    assert "DEMO-112" in answer.rendered_text and "DEMO-113" in answer.rendered_text
    assert "DEMO-999" not in answer.rendered_text and provider.calls == 0
    recovered = compose_runtime(connection_factory, provider).answering
    repeated = recovered.product_requests.answer(
        recovered,
        viewer,
        recovered.product_requests.read(viewer, str(request.question_run_id)),
    )
    assert repeated.rendered_text == answer.rendered_text and provider.calls == 0

    corrected = request.model_copy(
        update={
            "question_run_id": RunId("chosen-ticket"),
            "question": "Does DEMO-112 prove measured spending reduction?",
        }
    )
    store.submit(corrected, "b" * 64, None)
    interrupted = PostgresProductRequests(interrupt_after_staging(connection_factory))
    with pytest.raises(HostLost):
        interrupted.run(service, viewer, str(corrected.question_run_id))
    staged = store.read(viewer, str(corrected.question_run_id))
    assert staged["status"] == "running" and staged["release_receipt"] is not None
    assert provider.calls == 1
    recovered = compose_runtime(connection_factory, provider).answering
    released = recovered.product_requests.run(recovered, viewer, str(corrected.question_run_id))
    assert released is not None and provider.calls == 1
    citation = released.segments[0].citations[0]
    assert citation.evidence_id == original.evidence_id
    assert (
        ledger.get(tenant, citation.evidence_id, viewer).candidate.content in released.rendered_text
    )
    replay = store.answer(service, viewer, store.read(viewer, str(corrected.question_run_id)))
    assert replay.segments == released.segments and provider.calls == 1
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['private'] WHERE evidence_id=%s",
            (str(original.evidence_id),),
        )
    with pytest.raises((QuestionNotAnswered, QuestionCoverageChanged)):
        store.answer(service, viewer, store.read(viewer, str(corrected.question_run_id)))
