from datetime import UTC, datetime

import pytest

from fyralis.answering import QuestionNotAnswered
from fyralis.app import compose_runtime
from fyralis.app.goal_review import GoalReviewService
from fyralis.connectors import normalize_document
from fyralis.evidence import DocumentBlock, DocumentBlockKind
from fyralis.foundation import PrincipalId, RunId, SourceInstanceId
from fyralis_evaluation.goals.gap_cases import gap_config
from tests.goals.test_goal_connection_flow import Provider, publish_state
from tests.goals.test_goal_review_service import ReviewModel, seed_pair
from tests.goals.test_goal_store import scenario as scenario
from tests.retrieval.conftest import register_object
from tests.support.retrieval_document_retrieval import _entitlement, _ledger, _occurrence


def private_source(connection_factory, tenant, viewer):
    ledger = _ledger(connection_factory, tenant)
    document = ledger.append_document_revision(
        normalize_document(
            _occurrence(
                tenant,
                _entitlement(str(viewer.principal_id)),
                blocks=(
                    DocumentBlock(
                        kind=DocumentBlockKind.PARAGRAPH,
                        native_block_id="review-input",
                        text="Private cobalt export budget is unresolved.",
                    ),
                ),
            )
        ),
        "review-document",
    ).inserted_evidence[0]
    return ledger, document


def revoke(ledger, tenant):
    ledger.append_document_entitlement(
        tenant,
        SourceInstanceId("knowledge-docs"),
        "annual-plan",
        _entitlement("another-reader", observed_at=datetime(2026, 10, 13, tzinfo=UTC)),
        "review-document-revoked",
    )


def test_failed_review_diagnostics_reauthorize_private_input_and_restore_without_provider(
    scenario, connection_factory
):
    seed_pair(scenario)
    tenant, viewer, *_ = scenario
    ledger, _ = private_source(connection_factory, tenant, viewer)

    class Failing:
        calls = 0

        def review_goals(self, session):
            self.calls += 1
            assert any(
                "cobalt" in s["text"] for s in session.search_context("G1", "cobalt")["sources"]
            )
            raise ValueError("Injected failure after private acquisition")

    model = Failing()
    service = GoalReviewService(connection_factory, model=model, authorizer=lambda p, g: True)
    with pytest.raises(ValueError, match="private acquisition"):
        service.review(viewer, "failed-private-input")
    held = service.run_once(viewer)
    assert held["diagnostics"]["delivered_sources"]
    revoke(ledger, tenant)
    with pytest.raises(PermissionError, match="Evidence access"):
        service.run_once(viewer)
    ledger.append_document_entitlement(
        tenant,
        SourceInstanceId("knowledge-docs"),
        "annual-plan",
        _entitlement(str(viewer.principal_id), observed_at=datetime(2026, 10, 14, tzinfo=UTC)),
        "failed-review-restored",
    )
    assert service.run_once(viewer) == held
    assert model.calls == 1  # Permission restoration never resumes the held model work.


def test_uncited_original_input_revocation_hides_connections_and_prevents_merge(
    scenario, connection_factory
):
    first, _ = seed_pair(scenario)
    tenant, viewer, *_ = scenario
    ledger, document = private_source(connection_factory, tenant, viewer)

    class Model(ReviewModel):
        def review_goals(self, session):
            searched = session.search_context("G1", "cobalt")
            assert any("cobalt" in s["text"] for s in searched["sources"])
            return super().review_goals(session)

    service = GoalReviewService(
        connection_factory,
        model=Model(),
        authorizer=lambda p, g: True,
        consolidation_authorizer=lambda p, g: True,
    )
    review = service.review(viewer, "private-input")
    connection = service.connections(viewer, first.goal_id)[0]
    assert str(document.evidence_id) in connection["input_evidence_ids"]
    assert str(document.evidence_id) not in connection["evidence_ids"]
    other = viewer.model_copy(update={"principal_id": PrincipalId("another-scope")})
    assert service.connections(other, first.goal_id) == ()
    revoke(ledger, tenant)
    assert service.connections(viewer, first.goal_id) == ()
    with pytest.raises(PermissionError, match="Evidence access"):
        service.review(viewer, "private-input")
    with pytest.raises(PermissionError, match="Evidence access"):
        service.consolidate(viewer, review["review_id"], "P1", first.goal_id)
    # A new review excludes the revoked input and can complete without weakening access checks.
    clean = GoalReviewService(connection_factory, model=ReviewModel(), authorizer=lambda p, g: True)
    assert clean.review(viewer, "after-revocation")["status"] == "completed"
    assert clean.connections(viewer, first.goal_id)


def test_uncited_review_input_is_retained_in_assessment_authority(scenario, connection_factory):
    tenant, viewer, _, _, store, _, op, *_ = scenario
    goal = store.apply(
        tenant, RunId("first"), viewer, (op(),), expected_publication_sequence=0
    ).versions[0]
    ledger, document = private_source(connection_factory, tenant, viewer)

    class Model(Provider):
        def review_goals(self, session):
            session.search_context("G1", "cobalt")
            return super().review_goals(session)

    model = Model()
    app = compose_runtime(
        connection_factory,
        model,
        goal_review_model=model,
        goal_review_authorizer=lambda p, g: True,
        goal_gap_authorizer=lambda p, g: True,
        goal_gap_worker_authorizer=lambda p: True,
        goal_gap_config=gap_config(),
    )
    component = register_object(app.objects, tenant, "Zircon", "zircon")
    publish_state(app, viewer, component, "Zircon export certificate is issued and valid.", 1)
    result = app.goal_gap_worker.run_once(viewer, max_refreshes=1)
    assert result.failed == 0 and result.processed == 1
    current = app.goal_gaps.get(viewer, goal.goal_id)
    assessment = app.goal_gaps._store.get_assessment(viewer, current.current_gap.assessment_id)
    request = assessment.released.receipt.request
    assert document.evidence_id in request.context_evidence_ids
    assert str(document.evidence_id) not in current.connections[0]["evidence_ids"]
    revoke(ledger, tenant)
    with pytest.raises(QuestionNotAnswered, match="connection input Evidence"):
        app.goal_gaps._answering.reauthorize_feedback(request)
    hidden = app.goal_gaps.get(viewer, goal.goal_id)
    assert hidden.current_gap.freshness == "unavailable" and not hidden.connections
