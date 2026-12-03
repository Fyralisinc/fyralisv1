"""Saved Next maps expected inquiry-access loss without concealing host defects."""

import pytest

from fyralis.answering import GoalNextDenied, QuestionNotAnswered
from fyralis.app.goal_gap_http import GoalGapHttpApp
from fyralis.foundation import RunId
from fyralis.product.goals import ProductGoalService
from fyralis.semantic_loop import SemanticInputDenied, SemanticRunConflict
from tests.app.test_goal_gap_http import invoke
from tests.goals.test_goal_next_core import next_core as next_core
from tests.goals.test_goal_next_core import resolve_next
from tests.retrieval.conftest import commit_evidence
from tests.semantic_loop.test_investigations import _open_effect, _run


def test_saved_next_uncited_inquiry_withdrawal_maps_denial_and_restores_exact_answer(
    next_core,
    connection_factory,
    monkeypatch,
):
    app, model, reader, goal, gaps, service = next_core
    uncited = commit_evidence(
        app.evidence,
        reader.tenant_id,
        source="saved-inquiry-input",
        item="uncited",
        content="An auxiliary control signal remains under review.",
    )
    seed = app.evidence.get(reader.tenant_id, goal.supporting_evidence_ids[0], reader)
    assert seed is not None
    context = _run(app.retrieval, app.journal, reader.tenant_id, reader, seed, "saved-next-inquiry")
    opening = _open_effect(
        question="When will Atlas certificate issuance be confirmed?",
        resolution_need="A dated issuer confirmation.",
        seed_evidence_ids=(seed.evidence_id,),
        focus_object_ids=goal.grounded_object_ids,
    ).model_copy(
        update={
            "input_evidence_ids": tuple(sorted((seed.evidence_id, uncited.evidence_id))),
            "input_object_ids": goal.grounded_object_ids,
        }
    )
    admission = app.investigations.apply_effects(
        reader.tenant_id,
        RunId("saved-next-inquiry"),
        (opening,),
        (),
        max_open=20,
        inactivity_window=200,
        principal=reader,
        snapshot=context.snapshot,
    )
    inquiry = admission.opened_investigation_ids[0]

    def reuse(request, source, proposal):
        assert inquiry in {item.investigation_id for item in request.question_uncertainties}
        return proposal.model_copy(
            update={
                "recommendation": proposal.recommendation.model_copy(
                    update={
                        "reviewed_investigation_ids": (inquiry,),
                        "reuse_investigation_id": inquiry,
                        "novelty_reason": None,
                    },
                )
            }
        )

    model.recommendation = reuse
    first, _command = resolve_next(next_core)
    stored = service._store.released(service._store.get(reader, run_id=first.run_id))
    assert uncited.evidence_id in {
        evidence
        for item in stored.released.receipt.inputs.inquiries
        for evidence in item.evidence_ids
    }
    assert uncited.evidence_id not in {
        item.evidence_id for item in stored.released.receipt.inputs.exposure.evidence
    }
    assert uncited.evidence_id not in {
        citation.evidence_id for segment in first.answer.segments for citation in segment.citations
    }
    assert service.read(reader, goal.goal_id, first.run_id).answer == first.answer
    calls = len(model.requests)
    product = ProductGoalService(
        connect=connection_factory,
        retrieval=app.retrieval,
        goals=app.goals,
        gaps=gaps,
        goal_next=service,
        graph=app.goal_graphs,
        object_states=app.object_states,
        authorizer=lambda p, g: True,
    )
    http = GoalGapHttpApp(gaps, authenticate=lambda headers: reader, next_service=service)
    path = f"/goals/{goal.goal_id}/next/runs/{first.run_id}"
    assert invoke(http, path=path)[0] == 200

    def rights(compartments):
        with connection_factory() as connection:
            connection.execute(
                "UPDATE evidence.items SET access_compartments=%s WHERE tenant_id=%s "
                "AND evidence_id=%s",
                (compartments, str(reader.tenant_id), str(uncited.evidence_id)),
            )

    original_gap_read = gaps.get

    def read_then_withdraw(*args, **kwargs):
        authorized = original_gap_read(*args, **kwargs)
        rights(["withdrawn"])
        return authorized

    # A real authorized Gap read can precede withdrawal in the same Product request.
    # Its fresh saved Next read must deny, allowing Product's existing unavailable path.
    with monkeypatch.context() as scoped:
        scoped.setattr(gaps, "get", read_then_withdraw)
        unavailable = product.ask_saved(reader, goal.goal_id, "next")
    assert unavailable["freshness"] == "unavailable"
    assert first.answer.rendered_text not in unavailable["answer"]
    with pytest.raises(GoalNextDenied) as denied:
        service.read(reader, goal.goal_id, first.run_id)
    assert isinstance(denied.value.__cause__, QuestionNotAnswered)
    assert isinstance(denied.value.__cause__.__cause__, SemanticInputDenied)
    assert str(denied.value.__cause__) == "historical inquiry input is inaccessible"
    assert invoke(http, path=path)[::2] == (403, {"error": "goal_gap_denied"})
    rights([])
    restored = service.read(reader, goal.goal_id, first.run_id)
    assert restored.answer == first.answer and restored.freshness == "current"
    assert product.ask_saved(reader, goal.goal_id, "next")["freshness"] == "current"
    assert len(model.requests) == calls

    # Expected current inquiry progress permits the established historical fallback.
    # Unknown integrity/configuration conflicts retain their original exception identity.
    original_authorize = app.answering.reauthorize
    next_id = stored.released.answer.question_run_id

    def current_progress(principal, released, *, require_current_coverage=True, **kwargs):
        if released.answer.question_run_id == next_id and require_current_coverage:
            raise SemanticRunConflict("question inquiry input changed or became inaccessible")
        return original_authorize(
            principal, released, require_current_coverage=require_current_coverage, **kwargs
        )

    with monkeypatch.context() as scoped:
        scoped.setattr(app.answering, "reauthorize", current_progress)
        historical = service.read(reader, goal.goal_id, first.run_id)
    assert historical.freshness == "historical" and historical.answer == first.answer
    for historical_branch in (False, True):
        defect = SemanticRunConflict("question input receipt snapshot mismatch")

        def broken(
            principal,
            released,
            *,
            require_current_coverage=True,
            branch=historical_branch,
            error=defect,
            **kwargs,
        ):
            if released.answer.question_run_id == next_id:
                if branch and require_current_coverage:
                    raise SemanticRunConflict(
                        "question inquiry input changed or became inaccessible"
                    )
                raise error
            return original_authorize(
                principal, released, require_current_coverage=require_current_coverage, **kwargs
            )

        with monkeypatch.context() as scoped:
            scoped.setattr(app.answering, "reauthorize", broken)
            with pytest.raises(SemanticRunConflict) as propagated:
                service.read(reader, goal.goal_id, first.run_id)
            assert propagated.value is defect
    assert len(model.requests) == calls

    # A superseding assessment makes this saved Next historical without changing its
    # original input custody; withdrawal/restore still acts on that exact saved answer.
    gaps.refresh(reader, goal.goal_id, "saved-next-new-assessment")
    calls = len(model.requests)
    historical = service.read(reader, goal.goal_id, first.run_id)
    assert historical.freshness == "historical" and historical.answer == first.answer
    rights(["withdrawn"])
    with pytest.raises(GoalNextDenied):
        service.read(reader, goal.goal_id, first.run_id)
    assert invoke(http, path=path)[::2] == (403, {"error": "goal_gap_denied"})
    rights([])
    restored_history = service.read(reader, goal.goal_id, first.run_id)
    assert restored_history.answer == first.answer and restored_history.freshness == "historical"
    assert len(model.requests) == calls
