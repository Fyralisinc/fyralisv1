"""An explicit user source must survive nomination, native release and saved replay."""

import pytest

from fyralis.answering import QuestionCoverageChanged, QuestionNotAnswered, QuestionRequest
from fyralis.app import compose_runtime
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import RunId
from fyralis.retrieval import RetrievalHandleError
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    SemanticExecutionConfig,
    SemanticTurnResponse,
)
from tests.retrieval.conftest import commit_evidence, principal


@pytest.mark.parametrize(
    "case", ["ordinary", "missing", "ambiguous", "bounded", "invalid_reference"]
)
def test_explicit_product_source_corrects_reads_releases_replays_and_reauthorizes(
    connection_factory,
    tenant,
    monkeypatch,
    case,
):
    ledger = EvidenceLedger(connection_factory)
    root = "jira://offline/DEMO-112"
    originals = [
        commit_evidence(
            ledger,
            tenant,
            source="issues",
            item="root",
            locator=root,
            content="The change was proposed; measured savings remain unverified.",
        ),
        commit_evidence(
            ledger,
            tenant,
            source="issues",
            item="comment",
            locator=root + "/comment/one",
            content="Apply the prerequisite first.",
        ),
    ]
    commit_evidence(
        ledger,
        tenant,
        source="issues",
        item="noise",
        locator="jira://offline/DEMO-113",
        content="Done; staging cost savings cost reduction." * 50,
    )
    if case == "ambiguous":
        commit_evidence(
            ledger,
            tenant,
            source="other-instance",
            item="root",
            locator="jira://other/DEMO-112",
            content="Another instance's issue.",
        )
    if case == "bounded":
        for i in range(12):
            commit_evidence(
                ledger,
                tenant,
                source="issues",
                item=f"comment-{i}",
                locator=root + f"/comment/{i}",
                content="Later report " * 40,
            )

    class Provider:
        calls = 0

        def deliberate(self, turn):
            self.calls += 1
            assert turn.context.trigger.question == question
            sources = turn.context.visible_evidence
            assert sources and all(e.source_locator.startswith(root) for e in sources)
            assert originals[0].candidate.content in {e.content for e in sources}
            if case == "bounded":
                assert len(sources) <= 10
                assert turn.context.retrieval_coverage.truncated
            else:
                assert {e.content for e in sources} == {e.candidate.content for e in originals}
            original = next(e for e in sources if e.source_locator == root)
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text=original.content,
                                factual=True,
                                citation_handles=(original.handle,),
                            ),
                        ),
                        coverage_statement="The explicitly requested authorized source only.",
                    ),
                )
            )

    provider = Provider()
    app = compose_runtime(connection_factory, provider)
    viewer = principal(tenant)
    question = "For DEMO-112, are the proposed changes and measured savings verified?"
    request = QuestionRequest(
        tenant_id=tenant,
        principal=viewer,
        question_run_id=RunId("explicit-user-source"),
        question=question,
        config=SemanticExecutionConfig(
            product_question=True, max_search_rounds=0, bootstrap_max_characters=8_000
        ),
    )
    if case in {"missing", "ambiguous", "invalid_reference"}:
        mistaken = request.model_copy(
            update={
                "question_run_id": RunId("mistaken-user-source"),
                "question": (
                    "For DEMO-999, what was verified?"
                    if case == "missing"
                    else "For JIRA://offline/DEMO-112, what was verified?"
                    if case == "invalid_reference"
                    else question
                ),
            }
        )
        with pytest.raises(QuestionNotAnswered, match=r"available|ambiguous|exact locator"):
            app.answering.ask_with_receipt(mistaken)
        assert provider.calls == 0
        # An explicit corrected key/locator completes; a rejection alone is insufficient.
        if case == "ambiguous":
            question = f"For {root}, are changes and measured savings verified?"
            request = request.model_copy(update={"question": question})

    def no_topical_discovery(*args, **kwargs):
        raise AssertionError("An explicit user source must precede optional topical discovery")

    monkeypatch.setattr(app.retrieval, "bootstrap", no_topical_discovery)
    monkeypatch.setattr(app.retrieval, "_backend_candidates", no_topical_discovery)
    released = app.answering.ask_with_receipt(request)
    assert provider.calls == 1 and released.answer.searches == 0
    assert released.answer.segments[0].citations[0].evidence_id == originals[0].evidence_id
    app.answering.reauthorize(viewer, released)
    pinned = request.model_copy(update={"snapshot": released.answer.snapshot})
    replay = compose_runtime(connection_factory, provider).answering.ask_with_receipt(pinned)
    assert replay.answer.replayed and provider.calls == 1
    assert replay.answer.segments == released.answer.segments
    if case != "bounded":
        assert {e.evidence_id for e in originals} <= set(released.receipt.evidence_ids)
        with connection_factory() as connection:
            connection.execute(
                "UPDATE evidence.items SET access_compartments=ARRAY['private'] "
                "WHERE evidence_id=%s",
                (str(originals[1].evidence_id),),
            )
        with pytest.raises((QuestionCoverageChanged, QuestionNotAnswered, RetrievalHandleError)):
            app.answering.reauthorize(viewer, released)
        with connection_factory() as connection:
            connection.execute(
                "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] "
                "WHERE evidence_id=%s",
                (str(originals[1].evidence_id),),
            )
        compose_runtime(connection_factory, provider).answering.reauthorize(viewer, released)
        assert provider.calls == 1
