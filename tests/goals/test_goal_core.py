"""Provider-free mechanics only; canned responses do not establish live semantic quality."""

import pytest
from pydantic import ValidationError

from fyralis.answering import QuestionRequest
from fyralis.app import compose_runtime
from fyralis.foundation import EvidenceId, RunId, TenantId
from fyralis.semantic_loop import AnswerCall, AnswerSegment, SearchCall, SemanticTurnResponse
from fyralis_evaluation.goals.cases import CASES, QUESTION, seed_case
from fyralis_evaluation.goals.core import DeclaredGoal, GoalQuestionCore
from tests.retrieval.conftest import principal


class SearchThenReportSources:
    def __init__(self):
        self.requests = []

    def deliberate(self, request):
        self.requests.append(request)
        if not request.search_results:
            return SemanticTurnResponse(
                calls=(
                    SearchCall(
                        questions=(
                            "What Atlas declarations, forecasts, commitments, "
                            "readiness or measurements exist?",
                        )
                    ),
                )
            )
        sources = {
            item.handle: item
            for item in (
                *request.context.visible_evidence,
                *(
                    item
                    for result in request.search_results
                    for item in result.results.visible_evidence
                ),
            )
        }
        assert request.search_results[0].result_count > 0
        assert sources, "Search must execute against actual PostgreSQL Evidence"
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=tuple(
                        AnswerSegment(
                            text=item.content,
                            factual=True,
                            citation_handles=(item.handle,),
                        )
                        for item in sources.values()
                    ),
                    coverage_statement="ignored",
                ),
            )
        )


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.name)
def test_goal_uses_real_search_state_and_trusted_citation_release(connection_factory, case):
    provider = SearchThenReportSources()
    app = compose_runtime(connection_factory, provider)
    tenant = TenantId("g0-test")
    goal = seed_case(app, case, tenant)
    core = GoalQuestionCore(app.answering, app.evidence, app.objects)
    answer = core.ask(
        goal,
        QuestionRequest(
            tenant_id=tenant,
            principal=principal(tenant),
            question_run_id=RunId("g0-answer"),
            question=QUESTION,
            config=app.config,
        ),
    )
    assert answer.searches == 1
    assert answer.semantic_calls == 2
    assert provider.requests[0].object_local_states
    assert "Selected declared pursuit" in provider.requests[0].context.trigger.question
    assert all(segment.citations for segment in answer.segments)
    assert {citation.evidence_id for segment in answer.segments for citation in segment.citations}
    replay = core.ask(
        goal,
        QuestionRequest(
            tenant_id=tenant,
            principal=principal(tenant),
            question_run_id=RunId("g0-answer"),
            question=QUESTION,
            config=app.config,
            snapshot=answer.snapshot,
        ),
    )
    assert replay.replayed
    assert len(provider.requests) == 2


def test_goal_missing_support_fails_before_provider(connection_factory):
    provider = SearchThenReportSources()
    app = compose_runtime(connection_factory, provider)
    tenant = TenantId("g0-access")
    goal = seed_case(app, CASES[0], tenant).model_copy(
        update={
            "supporting_evidence_ids": (EvidenceId("absent"),),
        }
    )
    with pytest.raises(ValueError, match="inaccessible"):
        GoalQuestionCore(app.answering, app.evidence, app.objects).ask(
            goal,
            QuestionRequest(
                tenant_id=tenant,
                principal=principal(tenant),
                question_run_id=RunId("g0-hidden"),
                question=QUESTION,
            ),
        )
    assert not provider.requests


def test_goal_rejects_inferred_standing_and_duplicate_support():
    fields = dict(
        goal_id="g",
        tenant_id="t",
        owner_object_id="o",
        desired_state="Ship Atlas",
        grounded_object_ids=("o",),
        supporting_evidence_ids=("e",),
    )
    with pytest.raises(ValidationError):
        DeclaredGoal(**fields, standing="inferred")
    with pytest.raises(ValidationError):
        DeclaredGoal(**(fields | {"supporting_evidence_ids": ("e", "e")}))


def test_goal_rejects_cross_tenant_before_provider(connection_factory):
    provider = SearchThenReportSources()
    app = compose_runtime(connection_factory, provider)
    goal = seed_case(app, CASES[0], TenantId("g0-owner"))
    outsider = TenantId("g0-outsider")
    with pytest.raises(ValueError, match="tenants must match"):
        GoalQuestionCore(app.answering, app.evidence, app.objects).ask(
            goal,
            QuestionRequest(
                tenant_id=outsider,
                principal=principal(outsider),
                question_run_id=RunId("wrong-tenant"),
                question=QUESTION,
            ),
        )
    assert not provider.requests


def test_goal_future_support_rejected_before_provider(connection_factory):
    from fyralis.retrieval import BootstrapMode, BootstrapRequest
    from tests.retrieval.conftest import commit_evidence

    provider = SearchThenReportSources()
    app = compose_runtime(connection_factory, provider)
    tenant = TenantId("g0-snapshot")
    goal = seed_case(app, CASES[0], tenant)
    viewer = principal(tenant)
    snapshot = app.retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("g0-old-snapshot"),
            question=QUESTION,
        ),
    ).snapshot
    later = commit_evidence(
        app.evidence,
        tenant,
        source="future-goal",
        item="later-declaration",
        content="Rook now abandons Atlas launch and pursues an Atlas sale.",
    )
    future_goal = goal.model_copy(
        update={
            "desired_state": "Sell Atlas instead of launching it.",
            "supporting_evidence_ids": (*goal.supporting_evidence_ids, later.evidence_id),
        }
    )
    with pytest.raises(ValueError, match="exceeds the question snapshot"):
        GoalQuestionCore(app.answering, app.evidence, app.objects).ask(
            future_goal,
            QuestionRequest(
                tenant_id=tenant,
                principal=viewer,
                question_run_id=snapshot.scope_id,
                question=QUESTION,
                snapshot=snapshot,
            ),
        )
    assert not provider.requests


@pytest.mark.parametrize("revoke_after_answer", (False, True), ids=("replay", "final-release"))
def test_goal_support_revocation_guards_release_and_replay(connection_factory, revoke_after_answer):
    from datetime import UTC, datetime

    from fyralis.connectors import normalize_document
    from fyralis.evidence import DocumentBlock, DocumentBlockKind
    from fyralis.foundation import SourceInstanceId
    from tests.support.retrieval_document_retrieval import (
        _entitlement,
        _ledger,
        _occurrence,
    )

    provider = SearchThenReportSources()
    app = compose_runtime(connection_factory, provider)
    tenant = TenantId("g0-revoke")
    goal = seed_case(app, CASES[0], tenant)
    viewer = principal(tenant)
    documents = _ledger(connection_factory, tenant)
    support = documents.append_document_revision(
        normalize_document(
            _occurrence(
                tenant,
                _entitlement(str(viewer.principal_id)),
                blocks=(
                    DocumentBlock(
                        kind=DocumentBlockKind.PARAGRAPH,
                        text="Rook declares an Atlas launch pursuit for October 15, 2026.",
                        native_block_id="goal-declaration",
                    ),
                ),
            )
        ),
        "g0-support-document",
    ).inserted_evidence[0]
    goal = goal.model_copy(
        update={
            "supporting_evidence_ids": (*goal.supporting_evidence_ids, support.evidence_id),
        }
    )

    def revoke():
        documents.append_document_entitlement(
            tenant,
            SourceInstanceId("knowledge-docs"),
            "annual-plan",
            _entitlement("different-reader", observed_at=datetime(2026, 9, 17, tzinfo=UTC)),
            "g0-revoke-support",
        )

    request = QuestionRequest(
        tenant_id=tenant,
        principal=viewer,
        question_run_id=RunId("g0-revocation"),
        question=QUESTION,
        config=app.config,
    )
    if revoke_after_answer:

        class RevokeAfterAnswer:
            def ask(self, question):
                answer = app.answering.ask(question)
                revoke()
                return answer

        core = GoalQuestionCore(RevokeAfterAnswer(), app.evidence, app.objects)
        with pytest.raises(ValueError, match="inaccessible"):
            core.ask(goal, request)
        assert len(provider.requests) == 2
    else:
        core = GoalQuestionCore(app.answering, app.evidence, app.objects)
        answer = core.ask(goal, request)
        revoke()
        with pytest.raises(ValueError, match="inaccessible"):
            core.ask(goal, request.model_copy(update={"snapshot": answer.snapshot}))
        assert len(provider.requests) == 2
