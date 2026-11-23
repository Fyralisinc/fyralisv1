"""Native receipt → uncited identity original → withdrawn/restored review, no merge/provider."""

from dataclasses import dataclass

import pytest

from fyralis.answering import QuestionNotAnswered, QuestionRequest
from fyralis.app import compose_runtime
from fyralis.foundation import PrincipalId, RunId, TenantId
from fyralis.objects import ObjectKind
from fyralis.semantic_loop import AnswerCall, AnswerSegment, SearchCall, SemanticTurnResponse
from scripts.inspect_question_identity_support import inspect_support
from tests.goals.test_unified_goal_reasoning import (
    postgres_database_url as postgres_database_url,
)
from tests.retrieval.conftest import commit_evidence, principal, register_object


@dataclass
class Author:
    calls: int = 0
    feedback: object = None

    def deliberate(self, request):
        self.calls += 1
        self.feedback = request.repair_scope
        if not request.search_results:
            return SemanticTurnResponse(calls=(SearchCall(questions=("Please share the report",)),))
        self.feedback = {
            "repair": request.repair_scope,
            "visible": [str(h) for h in request.model_evidence_handles],
        }
        source = next(
            e
            for e in (
                *request.context.visible_evidence,
                *(e for result in request.search_results for e in result.results.visible_evidence),
            )
            if "Please share" in e.content
        )
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(
                        AnswerSegment(
                            text="Casey requested the report.",
                            factual=True,
                            citation_handles=(source.handle,),
                        ),
                    ),
                    coverage_statement="The visible report and independent directory.",
                ),
            )
        )


@pytest.fixture
def published(connection_factory):
    model = Author()
    app = compose_runtime(connection_factory, model)
    reader = principal(TenantId("pilot-identity-inspection"))
    with app.database_scope.publication():
        raw = register_object(
            app.objects,
            reader.tenant_id,
            "slack:user:U17",
            "account",
            kind=ObjectKind.PERSON,
        )
        named = register_object(
            app.objects,
            reader.tenant_id,
            "Casey",
            "name",
            kind=ObjectKind.PERSON,
        )
        directory = commit_evidence(
            app.evidence,
            reader.tenant_id,
            source="people",
            item="directory",
            content="Company directory\nCasey | U17",
        )
        message = commit_evidence(
            app.evidence,
            reader.tenant_id,
            source="messages",
            item="request",
            content="Slack actor: slack:user:U17\nPlease share the report.",
        )
    request = QuestionRequest(
        tenant_id=reader.tenant_id,
        principal=reader,
        question_run_id=RunId("identity-review"),
        question="What did the original report request?",
        context_evidence_ids=(message.evidence_id, directory.evidence_id),
    )
    try:
        released = app.answering.ask_with_receipt(request)
    except QuestionNotAnswered as error:
        with app.connect() as c:
            outcome = c.execute("SELECT terminal_outcome FROM semantic_runs.runs").fetchall()
        raise AssertionError((outcome, model.feedback)) from error
    assert model.calls == 2
    assert directory.evidence_id not in {
        c.evidence_id for s in released.answer.segments for c in s.citations
    }
    assert directory.evidence_id in released.receipt.evidence_ids
    return app, model, reader, released.receipt, directory, raw, named


def test_uncited_original_resolves_review_without_consolidating_people(published):
    app, model, reader, receipt, directory, raw, named = published
    result = inspect_support(app.connect, receipt, reader, ("Casey", "U17"))
    assert result["status"] == "originals_available_for_review"
    assert result["current_input_coverage_complete"] and result["review_required"]
    assert result["identity_mutation"] is False
    assert [s["evidence_id"] for s in result["sources"]] == [directory.evidence_id]
    assert result["sources"][0]["content"] == "Company directory\nCasey | U17"
    with app.connect() as c:
        assert c.execute("SELECT count(*) FROM objects.object_merges").fetchone() == (0,)
        assert c.execute("SELECT count(*) FROM objects.object_aliases").fetchone() == (0,)
    assert raw.object_id != named.object_id and model.calls == 2


def test_withdrawal_is_unresolved_then_restoration_recovers_exact_original(published):
    app, model, reader, receipt, directory, _, _ = published
    first = inspect_support(app.connect, receipt, reader, ("Casey", "U17"))
    with app.connect() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['hidden'] WHERE evidence_id=%s",
            (directory.evidence_id,),
        )
    hidden = inspect_support(app.connect, receipt, reader, ("Casey", "U17"))
    assert hidden["status"] == "unresolved" and hidden["sources"] == []
    assert hidden["current_input_coverage_complete"] is False
    with app.connect() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments='{}' WHERE evidence_id=%s",
            (directory.evidence_id,),
        )
    restored = inspect_support(app.connect, receipt, reader, ("Casey", "U17"))
    assert restored == first and model.calls == 2


def test_wrong_principal_cannot_borrow_a_receipt_and_missing_support_is_not_a_false_claim(
    published,
):
    app, model, reader, receipt, _, _, _ = published
    with pytest.raises(PermissionError, match="Principal"):
        inspect_support(
            app.connect,
            receipt,
            reader.model_copy(
                update={
                    "principal_id": PrincipalId("other"),
                }
            ),
            ("Casey", "U17"),
        )
    result = inspect_support(app.connect, receipt, reader, ("Nobody", "U17"))
    assert result["status"] == "unresolved" and result["sources"] == []
    assert result["review_required"] and model.calls == 2


def test_future_original_in_supplied_metadata_cannot_cross_the_frozen_cutoff(published):
    app, model, reader, receipt, _, _, _ = published
    with app.database_scope.publication():
        future = commit_evidence(
            app.evidence,
            reader.tenant_id,
            source="people",
            item="future",
            content="Future person | U99",
        )
    # An inspector consumes trusted custody, but never treats supplied IDs as permission
    # to read an original that did not exist at the frozen Question snapshot.
    supplied = receipt.model_copy(
        update={
            "inputs": receipt.inputs.model_copy(
                update={
                    "evidence_ids": (*receipt.inputs.evidence_ids, future.evidence_id),
                }
            )
        }
    )
    result = inspect_support(app.connect, supplied, reader, ("Future person", "U99"))
    assert result["status"] == "unresolved" and result["sources"] == [] and model.calls == 2
