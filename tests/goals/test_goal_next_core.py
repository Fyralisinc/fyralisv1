"""Real Gap/QA/Search/release integration without operational Next persistence."""

from datetime import UTC, datetime

import pytest

from fyralis.answering import PostgresGoalGapStore, QuestionNotAnswered
from fyralis.answering.goal_next_types import (
    GoalNextDenied,
    GoalNextNotReady,
    GoalNextResolveRequest,
)
from fyralis.app import compose_runtime
from fyralis.app.goal_gaps import GoalGapService
from fyralis.app.goal_next import GoalNextService
from fyralis.foundation import FrozenClock, HandleKind, RunHandle
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    GoalGapAnswerDetails,
    GoalGapBrief,
    GoalGapInquiryProposal,
    GoalNextAnswer,
    GoalNextQuestion,
    SearchCall,
    SemanticTurnResponse,
)
from fyralis_evaluation.goals.gap_cases import CASES, gap_config, seed_gap_case
from tests.retrieval.conftest import principal


class NextCoreModel:
    def __init__(self):
        self.requests = []
        self.uncited_basis = False
        self.unissued_basis = False
        self.recommendation = None

    def deliberate(self, request):
        self.requests.append(request)
        if not request.search_results:
            return SemanticTurnResponse(
                calls=(SearchCall(questions=("Atlas certificate readiness?",)),)
            )
        source = next(
            e
            for context in (*(r.results for r in request.search_results), request.context)
            for e in context.visible_evidence
            if CASES[0].marker in e.content
        )
        proposal = None
        if request.goal_next_context is not None:
            proposal = GoalNextAnswer(
                status="ready",
                recommendation=GoalNextQuestion(
                    purpose="factual",
                    question="When will the certificate be issued?",
                    rationale="Issuance determines the next launch commitment.",
                    materiality="Certificate absence blocks launch.",
                    resolution_need="Issuer confirmation.",
                    focus_objects=(request.object_local_states[0].object_handle,),
                    basis_evidence=(
                        RunHandle(kind=HandleKind.EVIDENCE, token="unissued-next-basis")
                        if self.unissued_basis
                        else next(
                            handle
                            for handle in request.model_evidence_handles
                            if handle != source.handle
                        )
                        if self.uncited_basis
                        else source.handle,
                    ),
                    novelty_reason="No equivalent inquiry was supplied.",
                ),
            )
        gap_details = GoalGapAnswerDetails() if request.allow_goal_gap else None
        if request.allow_goal_gap and request.question_uncertainties:
            inquiry = request.question_uncertainties[0]
            gap_details = GoalGapAnswerDetails(
                supporting_inquiries=(
                    GoalGapInquiryProposal(
                        question=inquiry.question,
                        materiality=inquiry.materiality,
                        resolution_need=inquiry.resolution_need,
                        focus_objects=(request.object_local_states[0].object_handle,),
                        basis_evidence=(source.handle,),
                        reviewed_investigation_ids=(inquiry.investigation_id,),
                        reuse_investigation_id=inquiry.investigation_id,
                    ),
                )
            )
        if proposal is not None and self.recommendation is not None:
            proposal = self.recommendation(request, source, proposal)
        if gap_details is not None:
            gap_details = gap_details.model_copy(
                update={
                    "brief": GoalGapBrief(
                        title="Launch Atlas",
                        position="The certificate is unissued; timing remains unknown.",
                        basis_evidence=(source.handle,),
                    )
                }
            )
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(
                        AnswerSegment(
                            text="The certificate remains unissued; its delivery date is unknown.",
                            factual=True,
                            citation_handles=(source.handle,),
                        ),
                    ),
                    coverage_statement="Visible records.",
                    goal_next=proposal,
                    goal_gap=gap_details,
                ),
            )
        )


@pytest.fixture
def next_core(connection_factory):
    model = NextCoreModel()
    app = compose_runtime(connection_factory, model, assimilation_batch_size=20)
    goal, _, _ = seed_gap_case(app, CASES[0])
    reader = principal(goal.tenant_id)
    store = PostgresGoalGapStore(connection_factory)
    gap = GoalGapService(
        connection_factory,
        answering=app.answering,
        retrieval=app.retrieval,
        goals=app.goals,
        store=store,
        config=gap_config(),
        authorizer=lambda p, g: True,
    )
    service = GoalNextService(
        connection_factory,
        answering=app.answering,
        retrieval=app.retrieval,
        goals=app.goals,
        gaps=gap,
        gap_store=store,
        config=gap_config(),
        authorizer=lambda p, g: True,
    )
    return app, model, reader, gap.get(reader, goal.goal_id).goal, gap, service


def test_read_only_next_after_gap_uses_search_and_replays(
    next_core, connection_factory, monkeypatch
):
    _app, model, reader, goal, gap, service = next_core
    assessed = gap.refresh(reader, goal.goal_id, "initial-gap")
    command = GoalNextResolveRequest(
        command_id="first-next",
        expected_goal_version_id=goal.version_id,
        expected_gap_assessment_id=assessed.assessment_id,
    )
    service._clock = FrozenClock(datetime(2026, 7, 16, 12, tzinfo=UTC))
    frozen = service.prepare(reader, goal.goal_id, command)
    assert frozen.question.question.startswith("As of 2026-07-16T12:00:00+00:00,")
    service._clock._instant = datetime(2026, 7, 17, 12, tzinfo=UTC)
    state_searches = []
    original_search = _app.object_states.search
    original_search_many = _app.object_states.search_many

    def record_state_search(*args, **kwargs):
        state_searches.append(("orientation", kwargs))
        return original_search(*args, **kwargs)

    def record_state_search_many(*args, **kwargs):
        state_searches.append(("native_search", kwargs))
        return original_search_many(*args, **kwargs)

    monkeypatch.setattr(_app.object_states, "search", record_state_search)
    monkeypatch.setattr(_app.object_states, "search_many", record_state_search_many)
    before = len(model.requests)
    result = service.compute(reader, frozen)
    assert result.released.answer.goal_next.recommendation.type == "question"
    assert result.released.answer.searches == 1
    assert len(model.requests) == before + 2
    # Bounded orientation and explicit native Search both consult canonical State.
    assert len(state_searches) == 2
    assert [kind for kind, _ in state_searches] == ["orientation", "native_search"]
    assert state_searches[0][1]["max_objects"] == 12
    assert state_searches[0][1]["max_entries"] == 32
    assert state_searches[0][1]["max_characters"] == 16_000
    assert state_searches[1][1]["max_objects"] == 128
    assert state_searches[1][1]["max_entries"] == 256
    assert state_searches[1][1]["max_characters"] == 100_000
    assert service.compute(reader, frozen).released.answer.replayed
    assert len(model.requests) == before + 2
    with connection_factory() as conn:
        assert conn.execute("SELECT count(*) FROM semantic_runs.investigations").fetchone() == (0,)
        assert conn.execute("SELECT count(*) FROM semantic_runs.goal_entries").fetchone() == (1,)
    gap.request_refresh(reader, goal.goal_id, "new-gap")
    with pytest.raises(ValueError):
        service.compute(reader, frozen)
    assert len(model.requests) == before + 2


def test_unassessed_and_unpermitted_next_do_not_call_model(next_core):
    _app, model, reader, goal, _gap, service = next_core
    command = GoalNextResolveRequest(
        command_id="first-next",
        expected_goal_version_id=goal.version_id,
        expected_gap_assessment_id="unassessed",
    )
    with pytest.raises(GoalNextNotReady, match="needs_gap_refresh"):
        service.prepare(reader, goal.goal_id, command)
    service._authorizer = None
    with pytest.raises(GoalNextDenied):
        service.prepare(reader, goal.goal_id, command)
    assert not model.requests


def test_structured_next_grounding_is_projected_without_repeating_model_citations(next_core):
    _app, model, reader, goal, gap, service = next_core
    assessed = gap.refresh(reader, goal.goal_id, "projection-gap")
    model.uncited_basis = True
    result = service.resolve(
        reader,
        goal.goal_id,
        GoalNextResolveRequest(
            command_id="host-projects-structured-basis",
            expected_goal_version_id=goal.version_id,
            expected_gap_assessment_id=assessed.assessment_id,
        ),
    )
    assert result.status == "completed" and result.answer is not None
    basis = set(result.answer.goal_next.recommendation.basis_evidence)
    cited = {c.handle for segment in result.answer.segments for c in segment.citations}
    assert basis <= cited
    assert all(request.phase != "semantic_repair" for request in model.requests)
    count = len(model.requests)
    assert service.read(reader, goal.goal_id, result.run_id).answer == result.answer
    assert len(model.requests) == count


def test_structured_next_releases_with_selected_state_and_its_original(next_core):
    from fyralis.semantic_loop.goal_next import GoalNextAction

    _app, model, reader, goal, gap, service = next_core
    assessed = gap.refresh(reader, goal.goal_id, "state-backed-next-gap")
    selected = []

    def select_state(turn, source, _proposal):
        entry = next(
            entry
            for state in turn.object_local_states
            for entry in state.entries
            if entry.entry_version_id and entry.supporting_evidence_handles
        )
        direct = next(
            handle
            for handle in turn.model_evidence_handles
            if handle not in entry.supporting_evidence_handles
        )
        selected.append((direct, entry.supporting_evidence_handles))
        return GoalNextAnswer(
            status="ready",
            recommendation=GoalNextAction(
                statement="Submit the Atlas export certificate application.",
                intended_effect="Move the application into issuance review.",
                rationale="The issued State and original readiness record support submission.",
                constraints="Use the existing approved application route.",
                subject_handles=(),
                state_entry_version_ids=(entry.entry_version_id,),
                capability_entry_version_ids=(),
                basis_evidence=(direct,),
                no_expectation_reason="Issuance depends on the authority's separate decision.",
            ),
        )

    model.recommendation = select_state
    result = service.resolve(
        reader,
        goal.goal_id,
        GoalNextResolveRequest(
            command_id="state-backed-next-action",
            expected_goal_version_id=goal.version_id,
            expected_gap_assessment_id=assessed.assessment_id,
        ),
    )
    assert result.status == "completed" and result.answer is not None, result.failure_code
    action = result.answer.goal_next.recommendation
    (rationale,) = [
        segment for segment in result.answer.segments if segment.text == action.rationale
    ]
    ((direct, support),) = selected
    assert set(citation.handle for citation in rationale.citations) == {direct, *support}
    assert all(request.phase != "semantic_repair" for request in model.requests)
    assert service.read(reader, goal.goal_id, result.run_id).answer == result.answer


def test_next_cannot_release_unissued_recommendation_basis(next_core):
    _app, model, reader, goal, gap, service = next_core
    assessed = gap.refresh(reader, goal.goal_id, "initial-gap")
    frozen = service.prepare(
        reader,
        goal.goal_id,
        GoalNextResolveRequest(
            command_id="uncited-next",
            expected_goal_version_id=goal.version_id,
            expected_gap_assessment_id=assessed.assessment_id,
        ),
    )
    model.unissued_basis = True
    with pytest.raises(QuestionNotAnswered):
        service.compute(reader, frozen)


def test_unissued_next_basis_receives_feedback_corrects_and_publishes(next_core):
    _app, model, reader, goal, gap, service = next_core
    # This evaluation fixture disables repair; grant exactly one injected correction locally.
    service._config = service._config.model_copy(update={"max_semantic_repairs": 1})
    assessed = gap.refresh(reader, goal.goal_id, "correction-gap")
    command = GoalNextResolveRequest(
        command_id="explicit-basis-correction",
        expected_goal_version_id=goal.version_id,
        expected_gap_assessment_id=assessed.assessment_id,
    )
    original = model.deliberate
    corrected = []
    model.unissued_basis = True

    def correct_after_native_feedback(request):
        if request.phase == "semantic_repair":
            assert request.repair_scope is not None
            assert any(
                issue.code == "goal_next_evidence_not_issued"
                for issue in request.repair_scope.issues
            )
            model.unissued_basis = False
            corrected.append(True)
        return original(request)

    model.deliberate = correct_after_native_feedback
    result = service.resolve(reader, goal.goal_id, command)
    assert result.status == "completed" and result.answer is not None and corrected == [True]
    assert service.read(reader, goal.goal_id, result.run_id).answer == result.answer
    used = len(model.requests)
    replay = service.resolve(reader, goal.goal_id, command)
    assert replay.run_id == result.run_id and replay.answer == result.answer
    assert len(model.requests) == used
    assert gap.get(reader, goal.goal_id).goal == goal


def test_durable_resolve_and_inquiry_acceptance_replay(next_core, connection_factory):
    from fyralis.answering import GoalNextAcceptRequest

    _app, model, reader, goal, gap, service = next_core
    service._inquiry_authorizer = lambda p, g: True
    assessed = gap.refresh(reader, goal.goal_id, "initial-gap")
    command = GoalNextResolveRequest(
        command_id="durable-next",
        expected_goal_version_id=goal.version_id,
        expected_gap_assessment_id=assessed.assessment_id,
    )
    first = service.resolve(reader, goal.goal_id, command)
    assert first.status == "completed" and first.freshness == "current"
    calls = len(model.requests)
    replay = service.resolve(reader, goal.goal_id, command)
    assert replay.replayed and replay.proposal_digest == first.proposal_digest
    accept = GoalNextAcceptRequest(
        command_id="accept-next",
        proposal_digest=first.proposal_digest,
        expected_goal_version_id=goal.version_id,
        expected_gap_assessment_id=assessed.assessment_id,
    )
    result = service.accept(reader, goal.goal_id, first.run_id, accept)
    assert result.acceptance.status == "inquiry", result
    assert not result.followup_pending
    again = service.accept(reader, goal.goal_id, first.run_id, accept)
    assert again.acceptance == result.acceptance and again.replayed
    assert len(model.requests) == calls
    with connection_factory() as conn:
        assert conn.execute("SELECT count(*) FROM semantic_runs.investigations").fetchone() == (1,)
        assert conn.execute("SELECT count(*) FROM semantic_runs.goal_entries").fetchone() == (1,)
        from fyralis.app.goal_next_acceptance import next_inputs

        saved = service._store.get(reader, run_id=first.run_id)
        evidence, objects = next_inputs(service._store.released(saved))
        row = conn.execute(
            "SELECT input_evidence_ids,input_object_ids,focus_object_ids "
            "FROM semantic_runs.investigations"
        ).fetchone()
        assert set(row[0]) == set(evidence)
        assert set(row[1]) == set(objects)
        assert len(row[2]) == 1


def resolve_next(next_core, command_id="saved-next"):
    _app, _model, reader, goal, gap, service = next_core
    assessed = gap.refresh(reader, goal.goal_id, "initial-gap")
    command = GoalNextResolveRequest(
        command_id=command_id,
        expected_goal_version_id=goal.version_id,
        expected_gap_assessment_id=assessed.assessment_id,
    )
    return service.resolve(reader, goal.goal_id, command), command


def accept_request(run, command):
    from fyralis.answering import GoalNextAcceptRequest

    return GoalNextAcceptRequest(**command.model_dump(), proposal_digest=run.proposal_digest)


def test_saved_next_authorizes_current_once_and_falls_back_for_history(next_core, monkeypatch):
    _app, model, reader, goal, gap, service = next_core
    first, _command = resolve_next(next_core)
    original = service.reauthorize
    modes = []

    def record_authorization(*args, current):
        modes.append(current)
        return original(*args, current=current)

    monkeypatch.setattr(service, "reauthorize", record_authorization)
    calls = len(model.requests)

    def unwanted_connections(*args, **kwargs):
        raise AssertionError("Saved Next authorization must not expand the company graph")

    with monkeypatch.context() as scoped:
        scoped.setattr(gap, "_connection_reader", unwanted_connections)
        current = service.read(reader, goal.goal_id, first.run_id)
    assert current.freshness == "current" and current.answer == first.answer
    assert modes == [True]
    assert len(model.requests) == calls

    modes.clear()
    recovered, _ = resolve_next(next_core)
    assert recovered.answer == first.answer and modes == [True]
    assert len(model.requests) == calls

    gap.refresh(reader, goal.goal_id, "new-assessment-for-saved-read")
    modes.clear()
    calls = len(model.requests)
    historical = service.read(reader, goal.goal_id, first.run_id)
    assert historical.freshness == "historical" and historical.answer == first.answer
    assert modes == [True, False]
    assert len(model.requests) == calls


def test_goal_acceptance_is_atomic_and_owner_authorized(next_core, connection_factory, monkeypatch):
    from fyralis.app.goal_declarations import (
        GoalDeclarationDenied,
        GoalDeclarationGrant,
        GoalDeclarationService,
    )
    from fyralis.objects import ObjectKind
    from fyralis.semantic_loop import GoalExpectationDraft, GoalNextGoal
    from tests.retrieval.conftest import register_object

    app, model, reader, goal, _gap, service = next_core
    actor = register_object(
        app.objects, reader.tenant_id, "Mara", "next-actor", kind=ObjectKind.PERSON
    )
    model.recommendation = lambda request, source, proposal: GoalNextAnswer(
        status="ready",
        recommendation=GoalNextGoal(
            expectation=GoalExpectationDraft(
                parent_effect="Reliable certificate delivery supports the parent launch.",
                observation_basis="Compare certificate availability and launch readiness.",
            ),
            desired_state="Establish reliable certificate delivery.",
            rationale="The prerequisite needs independently tracked ownership.",
            owner_handle=next(
                o.handle
                for context in (request.context, *(r.results for r in request.search_results))
                for o in context.resolved_objects
                if o.canonical_name == "Rook"
            ),
            basis_evidence=(source.handle,),
        ),
    )
    service._declarations = GoalDeclarationService(connection_factory)
    first, command = resolve_next(next_core)
    calls = len(model.requests)
    acceptance = accept_request(first, command)
    with pytest.raises(GoalDeclarationDenied):
        service.accept(reader, goal.goal_id, first.run_id, acceptance)
    service._declarations = GoalDeclarationService(
        connection_factory,
        authorizer=lambda p, owner: GoalDeclarationGrant(actor_object_id=actor.object_id),
    )
    create = service._declarations.create_in_transaction

    def interrupt(*args):
        create(*args)
        raise RuntimeError("after child creation")

    monkeypatch.setattr(service._declarations, "create_in_transaction", interrupt)
    with pytest.raises(RuntimeError, match="after child creation"):
        service.accept(reader, goal.goal_id, first.run_id, acceptance)
    with connection_factory() as conn:
        assert conn.execute("SELECT count(*) FROM semantic_runs.goal_entries").fetchone() == (1,)
        assert conn.execute("SELECT count(*) FROM semantic_runs.goal_child_origins").fetchone() == (
            0,
        )
    monkeypatch.setattr(service._declarations, "create_in_transaction", create)
    refresh = service._gaps.request_refresh
    monkeypatch.setattr(
        service._gaps,
        "request_refresh",
        lambda *a: (_ for _ in ()).throw(RuntimeError("refresh unavailable")),
    )
    result = service.accept(reader, goal.goal_id, first.run_id, acceptance)
    assert result.acceptance.expectation_id
    assert result.acceptance.status == "goal", result
    assert result.followup_pending
    monkeypatch.setattr(service._gaps, "request_refresh", refresh)
    replay = service.accept(reader, goal.goal_id, first.run_id, acceptance)
    assert replay.replayed and replay.acceptance == result.acceptance
    assert not replay.followup_pending
    child = service._gaps.get(reader, result.acceptance.destination_id).goal
    assert child.status == "active" and child.standing == "declared"
    original = app.evidence.get(reader.tenant_id, child.supporting_evidence_ids[0], reader)
    assert original.candidate.content.startswith("Establish reliable certificate delivery.")
    with connection_factory() as conn:
        assert conn.execute("SELECT count(*) FROM semantic_runs.goal_entries").fetchone() == (2,)
        assert conn.execute(
            "SELECT parent_goal_id,child_goal_id,next_run_id FROM semantic_runs.goal_child_origins"
        ).fetchone() == (goal.goal_id, child.goal_id, first.run_id)
    assert len(model.requests) == calls


@pytest.mark.parametrize("kind", ["action", "owner_choice", "no_next", "insufficient_context"])
def test_nonexecuting_outputs_do_not_create_destinations(next_core, connection_factory, kind):
    from fyralis.answering import GoalNextConflict
    from fyralis.semantic_loop import GoalNextAction

    _app, model, reader, goal, _gap, service = next_core

    def recommend(request, source, proposal):
        if kind in {"no_next", "insufficient_context"}:
            return GoalNextAnswer(status=kind)
        if kind == "owner_choice":
            return proposal.model_copy(
                update={
                    "recommendation": proposal.recommendation.model_copy(
                        update={"purpose": "owner_choice"}
                    )
                }
            )
        return GoalNextAnswer(
            status="ready",
            recommendation=GoalNextAction(
                no_expectation_reason="This fixture isolates recommendation acceptance mechanics.",
                statement="Submit the completed application.",
                intended_effect="Obtain certificate.",
                rationale="The prepared route is available.",
                constraints="Recommendation only.",
                subject_handles=(),
                state_entry_version_ids=(),
                capability_entry_version_ids=(),
                basis_evidence=(source.handle,),
            ),
        )

    model.recommendation = recommend
    first, command = resolve_next(next_core)
    if kind in {"no_next", "insufficient_context"}:
        with pytest.raises(GoalNextConflict, match="no proposal"):
            service.accept(reader, goal.goal_id, first.run_id, accept_request(first, command))
    else:
        result = service.accept(reader, goal.goal_id, first.run_id, accept_request(first, command))
        assert result.acceptance.status == (
            "owner_choice" if kind == "owner_choice" else "recommendation_only"
        )
    with connection_factory() as conn:
        assert conn.execute("SELECT count(*) FROM semantic_runs.investigations").fetchone() == (0,)
        assert conn.execute("SELECT count(*) FROM semantic_runs.goal_entries").fetchone() == (1,)


@pytest.mark.parametrize("legacy_frozen", [False, True])
def test_completed_semantic_run_recovers_after_app_release_interruption(
    next_core,
    monkeypatch,
    connection_factory,
    legacy_frozen,
):
    from psycopg.types.json import Jsonb

    _app, model, reader, goal, _gap, service = next_core
    finish = service._store.finish
    monkeypatch.setattr(
        service._store, "finish", lambda *args: (_ for _ in ()).throw(RuntimeError("crash"))
    )
    with pytest.raises(RuntimeError, match="crash"):
        resolve_next(next_core)
    calls = len(model.requests)
    if legacy_frozen:
        with connection_factory() as conn:
            (run_id,) = conn.execute(
                "SELECT run_id FROM semantic_runs.goal_next_runs WHERE tenant_id=%s",
                (str(reader.tenant_id),),
            ).fetchone()
        row = service._store.get(reader, run_id=run_id)
        frozen = service._store.frozen(row)
        with connection_factory() as conn:
            conn.execute(
                "UPDATE semantic_runs.goal_next_runs SET frozen=%s WHERE tenant_id=%s AND run_id=%s",
                (Jsonb(frozen.model_dump(mode="json")), str(reader.tenant_id), run_id),
            )
    monkeypatch.setattr(service._store, "finish", finish)
    recovered, _ = resolve_next(next_core)
    assert recovered.status == "completed" and recovered.replayed
    assert len(model.requests) == calls
    assert (
        service.read(reader, goal.goal_id, recovered.run_id).proposal_digest
        == recovered.proposal_digest
    )


def test_next_writes_compact_inputs_and_reopens_legacy_release(
    next_core,
    connection_factory,
    record_testsuite_property,
):
    from psycopg.types.json import Jsonb

    from fyralis.answering import PostgresGoalNextStore

    _app, model, reader, goal, _gap, service = next_core
    visible, command = resolve_next(next_core)
    calls = len(model.requests)
    store = PostgresGoalNextStore(connection_factory)
    row = store.get(reader, run_id=visible.run_id)
    assert "gap" not in row["frozen"]
    assert "frozen" not in row["released"]
    full = store.released(row)
    packet = store.original_packet(reader, run_id=visible.run_id)
    assert packet[:2] == (goal.goal_id, goal.version_id) and packet[2]
    key = (str(reader.tenant_id), visible.run_id)
    size_sql = (
        "SELECT pg_column_size(frozen)+pg_column_size(released) "
        "FROM semantic_runs.goal_next_runs WHERE tenant_id=%s AND run_id=%s"
    )
    with connection_factory() as conn:
        (compact_bytes,) = conn.execute(size_sql, key).fetchone()
        conn.execute(
            "UPDATE semantic_runs.goal_next_runs SET frozen=%s,released=%s "
            "WHERE tenant_id=%s AND run_id=%s",
            (Jsonb(full.frozen.model_dump(mode="json")), Jsonb(full.model_dump(mode="json")), *key),
        )
        (legacy_bytes,) = conn.execute(size_sql, key).fetchone()
    record_testsuite_property("goal_next_compact_bytes", compact_bytes)
    record_testsuite_property("goal_next_legacy_bytes", legacy_bytes)
    record_testsuite_property("goal_next_original_count", len(packet[2]))
    assert compact_bytes < legacy_bytes
    assert store.released(store.get(reader, run_id=visible.run_id)) == full
    assert store.original_packet(reader, run_id=visible.run_id) == packet
    replay = service.resolve(reader, goal.goal_id, command)
    assert replay.replayed and replay.answer == visible.answer
    assert replay.proposal_digest == visible.proposal_digest
    assert len(model.requests) == calls


def test_stale_gap_and_cross_principal_cannot_accept_or_recompute(next_core):
    from fyralis.answering import GoalNextConflict

    _app, model, reader, goal, gap, service = next_core
    first, command = resolve_next(next_core)
    calls = len(model.requests)
    other = reader.model_copy(update={"principal_id": "other-reader"})
    with pytest.raises(GoalNextDenied):
        service.read(other, goal.goal_id, first.run_id)
    gap.request_refresh(reader, goal.goal_id, "changed-gap")
    historical = service.resolve(reader, goal.goal_id, command)
    assert historical.freshness == "historical" and historical.replayed
    with pytest.raises(GoalNextConflict, match="historical"):
        service.accept(reader, goal.goal_id, first.run_id, accept_request(first, command))
    with pytest.raises(GoalNextConflict):
        service.resolve(
            reader, goal.goal_id, command.model_copy(update={"expected_gap_assessment_id": "other"})
        )
    assert len(model.requests) == calls


def test_http_resolve_inspect_accept_and_authentication(next_core):
    from fyralis.app.goal_gap_http import GoalGapHttpApp
    from tests.app.test_goal_gap_http import invoke

    _app, model, reader, goal, gap, service = next_core
    service._inquiry_authorizer = lambda p, g: True
    assessed = gap.refresh(reader, goal.goal_id, "initial-gap")
    payload = {
        "command_id": "http-next",
        "expected_goal_version_id": goal.version_id,
        "expected_gap_assessment_id": assessed.assessment_id,
    }
    app = GoalGapHttpApp(gap, authenticate=lambda headers: reader, next_service=service)
    base = f"/goals/{goal.goal_id}/next"
    status, _, first = invoke(app, path=base + "/resolve", method="POST", payload=payload)
    assert status == 200, first
    calls = len(model.requests)
    path = base + "/runs/" + first["run_id"]
    assert invoke(app, path=path)[2]["proposal_digest"] == first["proposal_digest"]
    assert invoke(app, path=base + "/resolve", method="GET")[0] == 405
    assert (
        invoke(
            app, path=base + "/resolve", method="POST", payload={**payload, "principal": "forged"}
        )[0]
        == 400
    )
    unauthenticated = GoalGapHttpApp(gap, authenticate=lambda headers: None, next_service=service)
    assert invoke(unauthenticated, path=path)[0] == 401
    status, _, accepted = invoke(
        app,
        path=path + "/accept",
        method="POST",
        payload={
            **payload,
            "command_id": "http-accept",
            "proposal_digest": first["proposal_digest"],
        },
    )
    assert status == 200 and accepted["acceptance"]["status"] == "inquiry", accepted
    assert len(model.requests) == calls


def test_private_uncited_input_blocks_declassification_and_revoked_replay(
    next_core, connection_factory
):
    from datetime import UTC, datetime

    from fyralis.answering import QuestionAnsweringError
    from fyralis.connectors import normalize_document
    from fyralis.evidence import DocumentBlock, DocumentBlockKind
    from fyralis.foundation import SourceInstanceId
    from tests.retrieval.conftest import bind_objects
    from tests.support.retrieval_document_retrieval import _entitlement, _ledger, _occurrence

    app, model, reader, goal, _gap, service = next_core
    documents = _ledger(connection_factory, reader.tenant_id)
    private = documents.append_document_revision(
        normalize_document(
            _occurrence(
                reader.tenant_id,
                _entitlement(str(reader.principal_id)),
                blocks=(
                    DocumentBlock(
                        kind=DocumentBlockKind.PARAGRAPH,
                        native_block_id="certificate-notes",
                        text=(
                            "Atlas certificate internal review: "
                            "no additional confirmed delivery date."
                        ),
                    ),
                ),
            )
        ),
        "private-next-input",
    ).inserted_evidence[0]
    project = app.objects.get(reader.tenant_id, goal.grounded_object_ids[-1], reader)
    bind_objects(app.objects, private, (project,), reader)
    first, command = resolve_next(next_core)
    row = service._store.get(reader, run_id=first.run_id)
    frozen = service._store.released(row)
    from fyralis.app.goal_next_acceptance import next_inputs

    assert private.evidence_id in next_inputs(frozen)[0]
    assert all(
        c.evidence_id != private.evidence_id
        for segment in first.answer.segments
        for c in segment.citations
    )
    service._inquiry_authorizer = lambda p, g: True
    with pytest.raises(GoalNextDenied, match="named-document"):
        service.accept(reader, goal.goal_id, first.run_id, accept_request(first, command))
    calls = len(model.requests)
    documents.append_document_entitlement(
        reader.tenant_id,
        SourceInstanceId("knowledge-docs"),
        "annual-plan",
        _entitlement("another-reader", observed_at=datetime(2026, 9, 16, tzinfo=UTC)),
        "revoke-next-input",
    )
    with pytest.raises((QuestionAnsweringError, PermissionError, ValueError)):
        service.read(reader, goal.goal_id, first.run_id)
    assert len(model.requests) == calls
    documents.append_document_entitlement(
        reader.tenant_id,
        SourceInstanceId("knowledge-docs"),
        "annual-plan",
        _entitlement(str(reader.principal_id), observed_at=datetime(2026, 9, 17, tzinfo=UTC)),
        "restore-next-input",
    )
    # Restoring access does not restore the old frozen entitlement version. Keep
    # that receipt denied; explicit reassessment produces a readable new receipt.
    with pytest.raises(GoalNextDenied):
        service.read(reader, goal.goal_id, first.run_id)
    assert len(model.requests) == calls
    refreshed = _gap.refresh(reader, goal.goal_id, "after-entitlement-restored")
    recovered = service.resolve(
        reader,
        goal.goal_id,
        GoalNextResolveRequest(
            command_id="next-after-entitlement-restored",
            expected_goal_version_id=goal.version_id,
            expected_gap_assessment_id=refreshed.assessment_id,
        ),
    )
    assert recovered.status == "completed" and recovered.freshness == "current"
    calls = len(model.requests)
    assert service.read(reader, goal.goal_id, recovered.run_id).answer == recovered.answer
    assert len(model.requests) == calls
    with connection_factory() as conn:
        assert conn.execute("SELECT count(*) FROM semantic_runs.investigations").fetchone() == (0,)


def test_same_gap_text_new_assessment_is_stale(next_core):
    from fyralis.answering import GoalNextConflict

    _app, model, reader, goal, gap, service = next_core
    first, command = resolve_next(next_core)
    previous = gap.get(reader, goal.goal_id).current_gap
    gap.refresh(reader, goal.goal_id, "reassessment")
    current = gap.get(reader, goal.goal_id).current_gap
    assert current.assessment_id != previous.assessment_id
    assert current.text_revision_id == previous.text_revision_id
    calls = len(model.requests)
    with pytest.raises(GoalNextConflict, match="historical"):
        service.accept(reader, goal.goal_id, first.run_id, accept_request(first, command))
    assert len(model.requests) == calls


def test_concurrent_inquiry_acceptance_does_not_duplicate(next_core, connection_factory):
    from concurrent.futures import ThreadPoolExecutor

    from fyralis.answering import GoalNextConflict

    _app, _model, reader, goal, _gap, service = next_core
    service._inquiry_authorizer = lambda p, g: True
    first, command = resolve_next(next_core)
    request = accept_request(first, command)

    def accept():
        try:
            return service.accept(reader, goal.goal_id, first.run_id, request)
        except GoalNextConflict:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: accept(), range(2)))
    assert any(result is not None for result in results)
    replay = service.accept(reader, goal.goal_id, first.run_id, request)
    assert replay.acceptance.status == "inquiry"
    with connection_factory() as conn:
        assert conn.execute("SELECT count(*) FROM semantic_runs.investigations").fetchone() == (1,)


def test_existing_inquiry_is_discovered_and_reused(next_core, connection_factory):
    _app, model, reader, goal, gap, service = next_core
    from types import SimpleNamespace

    from tests.support.goal_work_loop import seed_published_inquiry

    seed_id = seed_published_inquiry(SimpleNamespace(goal_gaps=gap), reader, goal, model)
    service._inquiry_authorizer = lambda p, g: True
    first, command = resolve_next(next_core)
    accepted = service.accept(reader, goal.goal_id, first.run_id, accept_request(first, command))
    inquiry = accepted.acceptance.destination_id
    refreshed = gap.refresh(reader, goal.goal_id, "after-inquiry")
    linked = gap.get(reader, goal.goal_id).current_gap.supporting_questions
    assert linked[0].investigation_id == inquiry

    def reuse(request, source, proposal):
        assert inquiry in {q.investigation_id for q in request.question_uncertainties}
        return proposal.model_copy(
            update={
                "recommendation": proposal.recommendation.model_copy(
                    update={
                        "reviewed_investigation_ids": (inquiry,),
                        "reuse_investigation_id": inquiry,
                        "novelty_reason": None,
                    }
                )
            }
        )

    model.recommendation = reuse
    second_command = command.model_copy(
        update={
            "command_id": "reuse-inquiry",
            "expected_gap_assessment_id": refreshed.assessment_id,
        }
    )
    second = service.resolve(reader, goal.goal_id, second_command)
    result = service.accept(
        reader, goal.goal_id, second.run_id, accept_request(second, second_command)
    )
    assert result.acceptance.destination_id == inquiry
    assert result.acceptance.status == "inquiry"
    with connection_factory() as conn:
        assert conn.execute(
            "SELECT count(*) FROM semantic_runs.investigations WHERE status='open'"
        ).fetchone() == (1,)
        assert conn.execute(
            "SELECT status FROM semantic_runs.investigations WHERE investigation_id=%s", (seed_id,)
        ).fetchone() == ("resolved",)

    from fyralis.app.goal_clarifications import (
        GoalClarificationService,
        HumanGoalClarificationRequest,
    )
    from fyralis.app.goal_declarations import GoalDeclarationGrant
    from fyralis.objects import ObjectKind
    from tests.retrieval.conftest import register_object

    actor = register_object(
        _app.objects, reader.tenant_id, "Mara", "reply-actor", kind=ObjectKind.PERSON
    )
    clarifications = GoalClarificationService(
        connection_factory,
        answering=_app.answering,
        store=PostgresGoalGapStore(connection_factory),
        gaps=gap,
        authorizer=lambda p, owner: GoalDeclarationGrant(actor_object_id=actor.object_id),
    )
    calls = len(model.requests)
    reply = HumanGoalClarificationRequest(
        command_id="reply-next-inquiry",
        assessment_id=refreshed.assessment_id,
        goal_version_id=goal.version_id,
        question_id=inquiry,
        response_text="The issuer confirmed delivery on September 25.",
    )
    receipt = clarifications.submit(reader, reply, expected_goal_id=goal.goal_id)
    assert receipt.question_id == inquiry
    assert clarifications.submit(reader, reply, expected_goal_id=goal.goal_id).replayed
    assert _app.evidence.get(reader.tenant_id, receipt.evidence_id, reader) is not None
    assert len(model.requests) == calls


def test_existing_goal_reuse_has_no_new_origin_or_declaration(next_core, connection_factory):
    from fyralis.app.goal_declarations import (
        CreateGoalRequest,
        GoalDeclarationGrant,
        GoalDeclarationService,
    )
    from fyralis.objects import ObjectKind
    from fyralis.semantic_loop import GoalExpectationDraft, GoalNextGoal
    from tests.goals.test_goal_active_contexts import add_closed_prefix
    from tests.retrieval.conftest import register_object

    app, model, reader, goal, _gap, service = next_core
    actor = register_object(
        app.objects, reader.tenant_id, "Mara", "reuse-actor", kind=ObjectKind.PERSON
    )
    declarations = GoalDeclarationService(
        connection_factory,
        authorizer=lambda p, owner: GoalDeclarationGrant(actor_object_id=actor.object_id),
    )
    existing = declarations.create(
        reader,
        CreateGoalRequest(
            command_id="existing-capacity",
            owner_object_id=goal.owner_object_id,
            desired_state="Establish reliable certificate delivery.",
        ),
    )
    add_closed_prefix(app, reader, existing.goal)

    def reuse(request, source, proposal):
        assert existing.goal.goal_id in {g.goal_id for g in request.goal_next_context.related_goals}
        assert all(g.status == "active" for g in request.goal_next_context.related_goals)
        return GoalNextAnswer(
            status="ready",
            recommendation=GoalNextGoal(
                expectation=GoalExpectationDraft(
                    parent_effect="Reliable certificate delivery supports the parent launch.",
                    observation_basis="Compare certificate availability and launch readiness.",
                ),
                desired_state=existing.goal.desired_state,
                rationale="An existing pursuit addresses the prerequisite.",
                owner_handle=next(
                    o.handle
                    for context in (request.context, *(r.results for r in request.search_results))
                    for o in context.resolved_objects
                    if o.canonical_name == "Rook"
                ),
                existing_goal_id=existing.goal.goal_id,
                basis_evidence=(source.handle,),
            ),
        )

    model.recommendation = reuse
    first, command = resolve_next(next_core)
    result = service.accept(reader, goal.goal_id, first.run_id, accept_request(first, command))
    assert result.acceptance.expectation_id
    assert result.acceptance.status == "reused_goal"
    assert result.acceptance.destination_id == existing.goal.goal_id
    with connection_factory() as conn:
        assert conn.execute("SELECT count(*) FROM semantic_runs.goal_entries").fetchone() == (35,)
        assert conn.execute(
            "SELECT count(*) FROM semantic_runs.goal_versions v "
            "JOIN semantic_runs.goal_entries e ON e.tenant_id=v.tenant_id "
            "AND e.goal_id=v.goal_id AND e.current_version=v.version "
            "WHERE v.record->>'status'='active'"
        ).fetchone() == (2,)
        assert conn.execute("SELECT count(*) FROM semantic_runs.goal_child_origins").fetchone() == (
            0,
        )


@pytest.mark.parametrize("private", [False, True])
def test_new_availability_affects_only_authorized_reader(next_core, private):
    from fyralis.answering import GoalNextConflict
    from tests.retrieval.conftest import bind_objects, commit_evidence

    app, model, reader, goal, _gap, service = next_core
    first, command = resolve_next(next_core)
    calls = len(model.requests)
    compartments = frozenset({"private"}) if private else frozenset()
    writer = reader.model_copy(update={"compartments": compartments})
    update = commit_evidence(
        app.evidence,
        reader.tenant_id,
        source="availability-change",
        item="current-availability",
        content="Atlas certificate operator is now unavailable for the release window.",
        compartments=compartments,
    )
    project = app.objects.get(reader.tenant_id, goal.grounded_object_ids[-1], writer)
    bind_objects(app.objects, update, (project,), writer)
    result = service.read(reader, goal.goal_id, first.run_id)
    assert result.freshness == ("current" if private else "historical")
    if not private:
        with pytest.raises(GoalNextConflict):
            service.accept(reader, goal.goal_id, first.run_id, accept_request(first, command))
    assert len(model.requests) == calls


def test_indeterminate_provider_result_is_exposed_without_retry(next_core, monkeypatch):
    _app, _model, reader, goal, gap, service = next_core
    assessed = gap.refresh(reader, goal.goal_id, "initial-gap")
    attempts = []

    def uncertain(request):
        attempts.append(request.question_run_id)
        raise QuestionNotAnswered(
            "Unknown provider result", error_code="provider_call_indeterminate"
        )

    monkeypatch.setattr(service._answering, "ask_with_receipt", uncertain)
    command = GoalNextResolveRequest(
        command_id="indeterminate-next",
        expected_goal_version_id=goal.version_id,
        expected_gap_assessment_id=assessed.assessment_id,
    )
    first = service.resolve(reader, goal.goal_id, command)
    assert first.status == "indeterminate" and first.answer is None
    replay = service.resolve(reader, goal.goal_id, command)
    assert replay.status == "indeterminate" and replay.replayed
    assert len(attempts) == 1


def test_proposed_goal_cannot_start_next_execution(next_core, monkeypatch):
    _app, model, reader, goal, gap, service = next_core
    view = gap.get(reader, goal.goal_id)
    proposed = view.model_copy(
        update={"goal": view.goal.model_copy(update={"standing": "inferred"})}
    )
    monkeypatch.setattr(gap, "get", lambda *_args, **_kwargs: proposed)
    command = GoalNextResolveRequest(
        command_id="proposed-next",
        expected_goal_version_id=goal.version_id,
        expected_gap_assessment_id="unassessed",
    )
    with pytest.raises(GoalNextDenied, match="explicit adoption"):
        service.prepare(reader, goal.goal_id, command)
    assert not model.requests


@pytest.mark.parametrize("seed_mode", ["producer", "explicit", "legacy"])
def test_next_reissues_assessed_originals_when_keyword_bootstrap_misses(
    next_core, monkeypatch, seed_mode
):
    """Known originals need fresh Next handles, not another lucky lexical hit."""
    from fyralis.answering import GoalNextAcceptRequest, GoalNextDenied
    from fyralis.semantic_loop import GoalNextAction
    from fyralis.semantic_loop.goal_outcomes import GoalExpectationDraft

    app, model, reader, goal, gaps, service = next_core
    # The discovery fixture uses a 256-character bootstrap; this test exercises
    # the current production source-first allowance, without increasing it at runtime.
    if seed_mode != "legacy":
        service._config = service._config.model_copy(update={"bootstrap_max_characters": 100_000})
    gap = gaps.refresh(reader, goal.goal_id, "handoff-gap")
    assessment = PostgresGoalGapStore(app.connect).get_assessment(reader, gap.assessment_id)
    originals = tuple(
        dict.fromkeys(
            citation.evidence_id
            for segment in assessment.released.answer.segments
            for citation in segment.citations
        )
    )
    prior_handles = {
        citation.handle
        for segment in assessment.released.answer.segments
        for citation in segment.citations
    }
    prepare = service.prepare

    def prepared(*args, **kwargs):
        frozen = prepare(*args, **kwargs)
        if seed_mode != "producer":
            frozen = frozen.model_copy(
                update={
                    "question": frozen.question.model_copy(
                        update={
                            "context_evidence_ids": originals if seed_mode == "explicit" else ()
                        }
                    )
                }
            )
        if seed_mode != "legacy":
            assert set(originals) <= set(frozen.question.context_evidence_ids)
        return frozen

    monkeypatch.setattr(service, "prepare", prepared)
    bootstrap = app.retrieval.bootstrap

    def no_keyword_originals(*args, **kwargs):
        context = bootstrap(*args, **kwargs)
        if str(context.snapshot.scope_id).startswith("goal-next:"):
            context = context.model_copy(
                update={
                    "visible_evidence": (),
                    "source_context": (),
                    "resolved_objects": (),
                    "current_propositions": (),
                    "historical_predecessors": (),
                    "directly_affected_propositions": (),
                    "counterevidence_candidates": (),
                    "why_retrieved": (),
                    "retrieval_coverage": context.retrieval_coverage.model_copy(
                        update={"searched_sources": ()}
                    ),
                    "budget_report": context.budget_report.model_copy(
                        update={
                            "consumed_results": 0,
                            "consumed_characters": 0,
                        }
                    ),
                }
            )
        return context

    monkeypatch.setattr(app.retrieval, "bootstrap", no_keyword_originals)
    deliberate = model.deliberate

    def source_backed_action(turn):
        if turn.goal_next_context is None or seed_mode == "legacy":
            return deliberate(turn)
        assert not turn.search_results
        source = next(
            item for item in turn.context.visible_evidence if CASES[0].marker in item.content
        )
        assert source.handle not in prior_handles
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(
                        AnswerSegment(
                            text=source.content,
                            factual=True,
                            citation_handles=(source.handle,),
                        ),
                    ),
                    coverage_statement="Original supplied from the assessed Goal, without keyword recall.",
                    goal_next=GoalNextAnswer(
                        status="ready",
                        recommendation=GoalNextAction(
                            statement="Record the agreed certificate follow-up for Atlas.",
                            intended_effect="Create the outstanding internal follow-up record.",
                            rationale="The supplied original grounds the pending certificate work.",
                            constraints="Recommendation only; execution remains separate.",
                            subject_handles=(),
                            state_entry_version_ids=(),
                            capability_entry_version_ids=(),
                            basis_evidence=(source.handle,),
                            target_condition_ids=tuple(
                                c.condition_id for c in turn.goal_next_context.gap_conditions
                            ),
                            expectation=GoalExpectationDraft(
                                parent_effect="A recorded follow-up makes the remaining certificate work reviewable.",
                                observation_basis="The dated follow-up record and its stated limits.",
                                evaluation_horizon=None,
                            ),
                        ),
                    ),
                ),
            )
        )

    monkeypatch.setattr(model, "deliberate", source_backed_action)
    command = GoalNextResolveRequest(
        command_id="handoff-" + seed_mode,
        expected_goal_version_id=goal.version_id,
        expected_gap_assessment_id=gap.assessment_id,
    )
    result = service.resolve(reader, goal.goal_id, command)
    assert result.status == "completed", result
    if seed_mode == "legacy":
        assert result.answer.searches == 1
        return
    assert result.answer.searches == 0
    assert result.answer.goal_next.recommendation.type == "action"
    accepted = service.accept(
        reader,
        goal.goal_id,
        result.run_id,
        GoalNextAcceptRequest(
            **(command.model_dump() | {"command_id": "accept-handoff-" + seed_mode}),
            proposal_digest=result.proposal_digest,
        ),
    )
    assert accepted.acceptance.expectation_id
    before = len(model.requests)
    assert service.resolve(reader, goal.goal_id, command).proposal_digest == result.proposal_digest
    assert len(model.requests) == before
    read = app.evidence.visible_ids
    with monkeypatch.context() as denied:
        denied.setattr(
            app.evidence,
            "visible_ids",
            lambda tenant, ids, principal: read(tenant, ids, principal) - originals,
        )
        with pytest.raises(GoalNextDenied):
            service.read(reader, goal.goal_id, result.run_id)
    assert (
        service.read(reader, goal.goal_id, result.run_id).proposal_digest == result.proposal_digest
    )
