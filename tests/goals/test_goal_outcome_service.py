import pytest

from fyralis.answering import GoalNextAcceptRequest, GoalNextResolveRequest
from fyralis.answering.goal_outcome_types import GoalOutcomeConflict, GoalOutcomeEvaluateRequest
from fyralis.app import compose_runtime
from fyralis.semantic_loop import (
    INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
    INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
)
from fyralis_evaluation.goals.gap_cases import gap_config, seed_gap_case
from fyralis_evaluation.goals.outcome_cases import BASELINE, OUTCOMES, source
from tests.goals.test_goal_outcome_core import OutcomeModel
from tests.retrieval.conftest import principal


@pytest.fixture
def outcomes(connection_factory, request):
    model = OutcomeModel()
    config = gap_config()
    if getattr(request, "param", False):
        config = config.model_copy(
            update={
                "prompt_version": INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
                "protocol_version": INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
            }
        )
    app = compose_runtime(
        connection_factory,
        model,
        semantic_config=config,
        assimilation_batch_size=20,
        goal_gap_authorizer=lambda p, g: True,
        goal_next_authorizer=lambda p, g: True,
        goal_outcome_authorizer=lambda p, g: True,
    )
    goal, _, _ = seed_gap_case(app, BASELINE)
    reader = principal(goal.tenant_id)
    gap = app.goal_gaps.refresh(reader, goal.goal_id, "baseline")
    request = GoalNextResolveRequest(
        command_id="draft",
        expected_goal_version_id=gap.goal_version_id,
        expected_gap_assessment_id=gap.assessment_id,
    )
    proposal = app.goal_next.resolve(reader, goal.goal_id, request)
    accept = GoalNextAcceptRequest(
        command_id="accept",
        expected_goal_version_id=gap.goal_version_id,
        expected_gap_assessment_id=gap.assessment_id,
        proposal_digest=proposal.proposal_digest,
    )
    return app, model, reader, goal, proposal, accept


def test_atomic_expectation_assessment_feedback_and_replay(outcomes, connection_factory):
    app, model, reader, goal, proposal, accept = outcomes
    before = len(model.requests)
    accepted = app.goal_next.accept(reader, goal.goal_id, proposal.run_id, accept)
    eid = accepted.acceptance.expectation_id
    assert eid and accepted.acceptance.status == "recommendation_only"
    assert len(model.requests) == before
    assert (
        app.goal_next.accept(
            reader, goal.goal_id, proposal.run_id, accept
        ).acceptance.expectation_id
        == eid
    )
    assert app.goal_outcomes.read(reader, goal.goal_id, eid).status == "open"
    source(app, reader, OUTCOMES["main"], "main")
    command = GoalOutcomeEvaluateRequest(command_id="evaluate", expected_assessment_id=None)
    from fyralis.app.goal_gap_http import GoalGapHttpApp
    from tests.app.test_goal_gap_http import invoke

    api = GoalGapHttpApp(app.goal_gaps, authenticate=lambda _: reader, outcomes=app.goal_outcomes)
    status, _, payload = invoke(
        api,
        path=f"/goals/{goal.goal_id}/expectations/{eid}/evaluate",
        method="POST",
        payload=command.model_dump(mode="json"),
    )
    assert status == 200, payload
    run = app.goal_outcomes.read_evaluation(reader, goal.goal_id, eid, payload["assessment_id"])
    assert (
        invoke(
            api, path=f"/goals/{goal.goal_id}/expectations/{eid}/evaluations/{run.assessment_id}"
        )[0]
        == 200
    )
    assert run.status == "completed", run
    assert run.answer.goal_outcome.parent_effect.status == "not_supported"
    assert app.goal_outcomes.read(reader, goal.goal_id, eid).status == "settled"
    before = len(model.requests)
    assert app.goal_outcomes.evaluate(reader, goal.goal_id, eid, command).replayed
    assert len(model.requests) == before
    with pytest.raises(GoalOutcomeConflict):
        app.goal_outcomes.evaluate(
            reader,
            goal.goal_id,
            eid,
            command.model_copy(update={"expected_assessment_id": "different"}),
        )
    gap = app.goal_gaps.refresh(reader, goal.goal_id, "after-outcome")
    assert gap.status == "completed"
    next_run = app.goal_next.resolve(
        reader,
        goal.goal_id,
        GoalNextResolveRequest(
            command_id="next-after",
            expected_goal_version_id=gap.goal_version_id,
            expected_gap_assessment_id=gap.assessment_id,
        ),
    )
    assert next_run.status == "completed"
    assert next_run.answer.goal_next.recommendation.type == "question"
    assert any(r.goal_feedback_context and r.goal_feedback_context.episodes for r in model.requests)
    assert len(app.goal_outcomes.history(reader, goal.goal_id, eid)["items"]) == 1
    assert len(app.goal_outcomes.list(reader, goal.goal_id)["items"]) == 1
    with connection_factory() as conn:
        assert conn.execute("SELECT count(*) FROM semantic_runs.goal_expectations").fetchone() == (
            1,
        )


@pytest.mark.parametrize("outcomes", [True], indirect=True)
def test_goal_question_workflows_use_question_profile_under_inline_assimilation_host(
    outcomes, connection_factory
):
    app, model, *_ = outcomes
    assert app.config.protocol_version == INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION
    test_atomic_expectation_assessment_feedback_and_replay(outcomes, connection_factory)
    assert all(
        r.protocol_version != INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION for r in model.requests
    )


def test_expectation_failure_rolls_back_acceptance(outcomes, connection_factory, monkeypatch):
    from fyralis.answering.goal_outcome_store import PostgresGoalOutcomeStore

    app, _model, reader, goal, proposal, accept = outcomes

    def fail(*a):
        raise RuntimeError("injected expectation failure")

    monkeypatch.setattr(PostgresGoalOutcomeStore, "create", fail)
    with pytest.raises(RuntimeError, match="injected"):
        app.goal_next.accept(reader, goal.goal_id, proposal.run_id, accept)
    assert app.goal_next.read(reader, goal.goal_id, proposal.run_id).acceptance is None
    with connection_factory() as conn:
        assert conn.execute("SELECT count(*) FROM semantic_runs.goal_expectations").fetchone() == (
            0,
        )


@pytest.mark.parametrize("legacy", [False, True])
def test_external_observation_correction_and_authorization(
    outcomes, connection_factory, monkeypatch, legacy
):
    from fyralis.answering.goal_outcome_types import (
        GoalOutcomeDenied,
        GoalOutcomeObservationRequest,
    )
    from fyralis.app.goal_declarations import GoalDeclarationGrant
    from fyralis.app.goal_gap_http import GoalGapHttpApp
    from fyralis.objects import ObjectKind
    from tests.app.test_goal_gap_http import invoke
    from tests.retrieval.conftest import register_object

    app, model, reader, goal, proposal, accept = outcomes
    accepted = app.goal_next.accept(reader, goal.goal_id, proposal.run_id, accept)
    eid = accepted.acceptance.expectation_id
    actor = register_object(
        app.objects, goal.tenant_id, "Mara", "outcome-author", kind=ObjectKind.PERSON
    )
    command = GoalOutcomeObservationRequest(
        command_id="report",
        expected_assessment_id=None,
        text="The rollout completed. The review recorded 18 conversions out of 100 opportunities.",
    )
    with pytest.raises(GoalOutcomeDenied):
        app.goal_outcomes.observe(reader, goal.goal_id, eid, command)
    app.goal_outcomes._observation_authorizer = lambda p, o: GoalDeclarationGrant(
        actor_object_id=actor.object_id
    )
    from datetime import UTC, datetime, timedelta

    from fyralis.foundation import FrozenClock

    clock = FrozenClock(datetime(2026, 9, 17, 12, tzinfo=UTC))
    app.goal_outcomes._clock = clock
    api = GoalGapHttpApp(app.goal_gaps, authenticate=lambda _: reader, outcomes=app.goal_outcomes)
    path = f"/goals/{goal.goal_id}/expectations/{eid}"
    before = len(model.requests)
    from fyralis.app import human_goal_evidence

    candidate_type = human_goal_evidence.EvidenceCandidate
    with monkeypatch.context() as patch:
        if legacy:
            patch.setattr(
                human_goal_evidence,
                "EvidenceCandidate",
                lambda **kwargs: candidate_type(**{**kwargs, "source_created_at": None}),
            )
        status, _, report = invoke(
            api, path=path + "/observations", method="POST", payload=command.model_dump(mode="json")
        )
    assert status == 201, report
    original = app.evidence.get(reader.tenant_id, report["evidence_id"], reader)
    assert original.candidate.source_created_at == (None if legacy else clock.now())
    clock._instant += timedelta(days=1)

    status, _, replay = invoke(
        api, path=path + "/observations", method="POST", payload=command.model_dump(mode="json")
    )
    assert status == 200 and replay["evidence_id"] == report["evidence_id"] and replay["replayed"]
    assert invoke(api, path=path)[0] == 200
    assert invoke(api, path=path + "/assessments")[0] == 200
    assert invoke(api, path=f"/goals/{goal.goal_id}/expectations")[0] == 200
    assert len(model.requests) == before
    original = app.evidence.get(reader.tenant_id, report["evidence_id"], reader)
    assert original.candidate.content == command.text
    assert (
        dict(original.candidate.attributes)["native_signal_type"]
        == "human_goal_outcome.event.content"
    )
    correction = command.model_copy(
        update={
            "command_id": "correction",
            "corrects_evidence_id": report["evidence_id"],
            "text": "Correction: 19 conversions, not 18.",
        }
    )
    revised = app.goal_outcomes.observe(reader, goal.goal_id, eid, correction)
    assert revised["evidence_id"] != report["evidence_id"]
    assert app.evidence.get(reader.tenant_id, report["evidence_id"], reader) == original
    with pytest.raises(GoalOutcomeConflict):
        app.goal_outcomes.observe(
            reader, goal.goal_id, eid, command.model_copy(update={"text": "Different"})
        )
    with connection_factory() as conn:
        assert conn.execute(
            "SELECT status,identity_ready FROM evidence.route_outbox WHERE evidence_id=%s",
            (report["evidence_id"],),
        ).fetchone() == ("pending", False)
        assert conn.execute(
            "SELECT count(*) FROM semantic_runs.goal_outcome_assessments"
        ).fetchone() == (0,)
    other = reader.model_copy(update={"principal_id": "another-reader"})
    with pytest.raises(GoalOutcomeDenied):
        app.goal_outcomes.read(other, goal.goal_id, eid)


def test_assessment_recovery_revision_and_feedback_only_invalidation(outcomes, monkeypatch):
    from fyralis.answering import GoalNextConflict
    from fyralis.semantic_loop import AnswerCall
    from fyralis.semantic_loop.goal_outcomes import GoalOutcomeLayer

    app, model, reader, goal, proposal, accept = outcomes
    accepted = app.goal_next.accept(reader, goal.goal_id, proposal.run_id, accept)
    eid = accepted.acceptance.expectation_id
    source(app, reader, OUTCOMES["main"], "main")
    service = app.goal_outcomes
    finish = service._finish

    def crash(*args):
        raise RuntimeError("injected post-semantic crash")

    monkeypatch.setattr(service, "_finish", crash)
    command = GoalOutcomeEvaluateRequest(command_id="recover", expected_assessment_id=None)
    with pytest.raises(RuntimeError, match="post-semantic"):
        service.evaluate(reader, goal.goal_id, eid, command)
    before = len(model.requests)
    monkeypatch.setattr(service, "_finish", finish)
    first = service.evaluate(reader, goal.goal_id, eid, command)
    assert first.status == "completed" and len(model.requests) == before
    gap = app.goal_gaps.refresh(reader, goal.goal_id, "post-assessment")
    pending = app.goal_next.resolve(
        reader,
        goal.goal_id,
        GoalNextResolveRequest(
            command_id="before-revision",
            expected_goal_version_id=gap.goal_version_id,
            expected_gap_assessment_id=gap.assessment_id,
        ),
    )
    deliberate = model.deliberate

    def reconsider(request):
        response = deliberate(request)
        if request.goal_outcome_context and isinstance(response.calls[0], AnswerCall):
            call = response.calls[0]
            updated = call.goal_outcome.model_copy(
                update={
                    "parent_effect": GoalOutcomeLayer(
                        status="inconclusive", summary="The comparison needs additional follow-up."
                    ),
                    "disposition": "continue_observing",
                }
            )
            response = response.model_copy(
                update={"calls": (call.model_copy(update={"goal_outcome": updated}),)}
            )
        return response

    monkeypatch.setattr(model, "deliberate", reconsider)
    refresh = app.goal_gaps.request_refresh

    def unavailable(*args):
        raise ValueError("injected unavailable follow-up")

    monkeypatch.setattr(app.goal_gaps, "request_refresh", unavailable)
    revision = GoalOutcomeEvaluateRequest(
        command_id="revision", expected_assessment_id=first.assessment_id
    )
    second = service.evaluate(reader, goal.goal_id, eid, revision)
    assert second.followup == "pending"
    assert service.read(reader, goal.goal_id, eid).status == "open"
    assert (
        service.read_evaluation(reader, goal.goal_id, eid, first.assessment_id).freshness
        == "historical"
    )
    assert (
        service.read_evaluation(reader, goal.goal_id, eid, first.assessment_id).answer
        == first.answer
    )
    with pytest.raises(GoalNextConflict):
        app.goal_next.accept(
            reader,
            goal.goal_id,
            pending.run_id,
            GoalNextAcceptRequest(
                command_id="stale",
                expected_goal_version_id=gap.goal_version_id,
                expected_gap_assessment_id=gap.assessment_id,
                proposal_digest=pending.proposal_digest,
            ),
        )
    monkeypatch.setattr(app.goal_gaps, "request_refresh", refresh)
    before = len(model.requests)
    assert service.evaluate(reader, goal.goal_id, eid, revision).followup == "completed"
    assert len(model.requests) == before
    assert len(service.history(reader, goal.goal_id, eid)["items"]) == 2


def test_concurrent_completion_preserves_newer_head(outcomes, monkeypatch):
    app, model, reader, goal, proposal, accept = outcomes
    eid = app.goal_next.accept(
        reader, goal.goal_id, proposal.run_id, accept
    ).acceptance.expectation_id
    source(app, reader, OUTCOMES["main"], "main")
    original = model.deliberate
    newer = []

    def complete_other_first(request):
        if request.goal_outcome_context and not newer:
            newer.append(None)
            newer[0] = app.goal_outcomes.evaluate(
                reader,
                goal.goal_id,
                eid,
                GoalOutcomeEvaluateRequest(command_id="newer", expected_assessment_id=None),
            )
        return original(request)

    monkeypatch.setattr(model, "deliberate", complete_other_first)
    older = app.goal_outcomes.evaluate(
        reader,
        goal.goal_id,
        eid,
        GoalOutcomeEvaluateRequest(command_id="older", expected_assessment_id=None),
    )
    assert older.status == "completed" and older.freshness == "historical"
    assert (
        app.goal_outcomes.read(reader, goal.goal_id, eid).latest_assessment_id
        == newer[0].assessment_id
    )
    assert len(app.goal_outcomes.history(reader, goal.goal_id, eid)["items"]) == 2


def test_revoked_uncited_input_hides_assessment_and_derived_feedback(outcomes, connection_factory):
    from datetime import UTC, datetime

    from fyralis.answering import GoalOutcomeDenied
    from fyralis.app.goal_feedback import load_feedback
    from fyralis.connectors import normalize_document
    from fyralis.evidence import DocumentBlock, DocumentBlockKind
    from fyralis.foundation import SourceInstanceId
    from tests.retrieval.conftest import bind_objects
    from tests.support.retrieval_document_retrieval import _entitlement, _ledger, _occurrence

    app, model, reader, goal, proposal, accept = outcomes
    eid = app.goal_next.accept(
        reader, goal.goal_id, proposal.run_id, accept
    ).acceptance.expectation_id
    source(app, reader, OUTCOMES["main"], "main")
    documents = _ledger(connection_factory, reader.tenant_id)
    private = documents.append_document_revision(
        normalize_document(
            _occurrence(
                reader.tenant_id,
                _entitlement(str(reader.principal_id)),
                blocks=(
                    DocumentBlock(
                        kind=DocumentBlockKind.PARAGRAPH,
                        native_block_id="private-outcome",
                        text="Atlas enterprise outcome internal comparison notes.",
                    ),
                ),
            )
        ),
        "private-outcome",
    ).inserted_evidence[0]
    project = app.objects.get(reader.tenant_id, goal.grounded_object_ids[-1], reader)
    bind_objects(app.objects, private, (project,), reader)
    run = app.goal_outcomes.evaluate(
        reader,
        goal.goal_id,
        eid,
        GoalOutcomeEvaluateRequest(command_id="private", expected_assessment_id=None),
    )
    assert run.status == "completed"
    assert all(
        c.evidence_id != private.evidence_id for s in run.answer.segments for c in s.citations
    )
    context, dependencies = load_feedback(connection_factory, app.answering, reader, goal.goal_id)
    assert context.episodes and any(private.evidence_id in d.evidence_ids for d in dependencies)
    calls = len(model.requests)
    documents.append_document_entitlement(
        reader.tenant_id,
        SourceInstanceId("knowledge-docs"),
        "annual-plan",
        _entitlement("another-reader", observed_at=datetime(2026, 9, 16, tzinfo=UTC)),
        "revoke-outcome",
    )
    with pytest.raises(GoalOutcomeDenied):
        app.goal_outcomes.read_evaluation(reader, goal.goal_id, eid, run.assessment_id)
    assert app.goal_outcomes.list(reader, goal.goal_id)["items"] == []
    assert load_feedback(connection_factory, app.answering, reader, goal.goal_id)[0].episodes == ()
    assert len(model.requests) == calls


def test_indeterminate_assessment_does_not_repeat_provider(outcomes, monkeypatch):
    from fyralis.answering import QuestionNotAnswered

    app, _model, reader, goal, proposal, accept = outcomes
    eid = app.goal_next.accept(
        reader, goal.goal_id, proposal.run_id, accept
    ).acceptance.expectation_id
    attempts = []

    def uncertain(request):
        attempts.append(request.question_run_id)
        raise QuestionNotAnswered(
            "Unknown provider result", error_code="provider_call_indeterminate"
        )

    monkeypatch.setattr(app.answering, "ask_with_receipt", uncertain)
    command = GoalOutcomeEvaluateRequest(command_id="uncertain", expected_assessment_id=None)
    first = app.goal_outcomes.evaluate(reader, goal.goal_id, eid, command)
    replay = app.goal_outcomes.evaluate(reader, goal.goal_id, eid, command)
    assert first.status == replay.status == "indeterminate"
    assert replay.replayed and len(attempts) == 1
