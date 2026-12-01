"""No seeded bindings: automatic identity plus gap Search over a pending original source."""

from fyralis.app import compose_runtime
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    GoalGapAnswerDetails,
    GoalGapBrief,
    GoalGapCondition,
    GoalGapInquiryProposal,
    SearchCall,
    SemanticTurnResponse,
)
from fyralis_evaluation.goals.gap_cases import gap_config
from fyralis_evaluation.goals.gap_story import PROCUREMENT, stage_update
from scripts.qualify_goal_source_pilot import (
    PILOT_CAPABILITIES,
    pilot_config,
    run_source,
    stage_source,
)
from tests.goals.test_goal_source_pilot import SourceIdentityGoalModel
from tests.support.app_identity_ingestion import NoModel


class IntegratedProvider(SourceIdentityGoalModel):
    def __init__(self):
        super().__init__()
        self.question_turns = []

    def deliberate(self, request):
        self.question_turns.append(request)
        if not request.search_results:
            assert "cobalt export certificate" not in request.model_dump_json()
            return SemanticTurnResponse(
                calls=(
                    SearchCall(
                        questions=(
                            "What are the current Project Atlas launch readiness "
                            "conditions and obstacles?",
                        )
                    ),
                )
            )
        found = next(
            item
            for search in request.search_results
            for item in search.results.visible_evidence
            if "cobalt export certificate" in item.content
        )
        focus = request.object_local_states[0].object_handle
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(
                        AnswerSegment(
                            text="The newly required cobalt export certificate is not "
                            "issued; delivery timing is unknown.",
                            factual=True,
                            citation_handles=(found.handle,),
                        ),
                    ),
                    coverage_statement="Visible originals only.",
                    goal_gap=GoalGapAnswerDetails(
                        brief=GoalGapBrief(
                            title="Launch Atlas",
                            position="The export certificate is unissued; timing is unknown.",
                            basis_evidence=(found.handle,),
                        ),
                        conditions=(
                            GoalGapCondition(
                                label="Cobalt export certificate issued",
                                summary="The newly required certificate is not issued.",
                                status="blocked",
                                basis_evidence=(found.handle,),
                            ),
                        ),
                        supporting_inquiries=(
                            GoalGapInquiryProposal(
                                question="When will the cobalt export certificate be issued?",
                                materiality="This prerequisite prevents launch while unissued.",
                                resolution_need="Procurement confirms certificate issuance "
                                "and validity for the intended customers.",
                                focus_objects=(focus,),
                                basis_evidence=(found.handle,),
                                novelty_reason="No equivalent existing inquiry was issued.",
                            ),
                        ),
                    ),
                ),
            )
        )


def test_pending_original_discovery_and_typed_inquiry_with_automatic_identity(
    connection_factory, monkeypatch
):
    provider = IntegratedProvider()
    app = compose_runtime(
        connection_factory,
        provider,
        identity_model=NoModel(),
        belief_reconciliation_model=provider,
        semantic_config=pilot_config(),
        normal_write_capabilities=PILOT_CAPABILITIES,
        goal_gap_config=gap_config(),
        goal_gap_authorizer=lambda p, g: True,
        goal_gap_worker_authorizer=lambda p: True,
    )
    viewer, initial_ids, _, _ = stage_source(app)
    source = run_source(app, connection_factory, provider, viewer, initial_ids)
    goal = source.batch.terminal_outcome.goal_receipt.versions[0]
    omitted, _, _ = stage_update(app, viewer, content=PROCUREMENT, item="procurement")
    state_searches = []
    original_search = app.object_states.search
    original_search_many = app.object_states.search_many

    def record_state_search(*args, **kwargs):
        state_searches.append(("orientation", kwargs))
        return original_search(*args, **kwargs)

    def record_state_search_many(*args, **kwargs):
        state_searches.append(("native_search", kwargs))
        return original_search_many(*args, **kwargs)

    monkeypatch.setattr(app.object_states, "search", record_state_search)
    monkeypatch.setattr(app.object_states, "search_many", record_state_search_many)
    worker = app.goal_gap_worker.run_once(viewer, max_refreshes=1)
    assert worker.processed == 1
    view = app.goal_gaps.get(viewer, goal.goal_id)
    assert view.current_gap.freshness == "current"
    assert view.current_gap.brief.title == "Launch Atlas"
    assert view.current_gap.brief.evidence_ids == (str(omitted),)
    assert view.current_gap.answer.searches == 1
    assert view.current_gap.answer.segments[0].citations[0].evidence_id == omitted
    assert view.current_gap.conditions[0].condition_id.endswith(":condition:1")
    assert view.current_gap.conditions[0].status == "blocked"
    assert view.current_gap.conditions[0].evidence_ids == (str(omitted),)
    assert len(view.current_gap.supporting_questions) == 1
    assert len(provider.question_turns) == 2
    assert provider.shared_calls == 1
    # The bounded bootstrap and the model's explicit Search both consult canonical State.
    assert len(state_searches) == 2
    assert [kind for kind, _ in state_searches] == ["orientation", "native_search"]
    assert "seed_object_ids" in state_searches[0][1]
    assert state_searches[0][1]["max_objects"] == 12
    assert state_searches[0][1]["max_entries"] == 32
    assert state_searches[0][1]["max_characters"] == 16_000
    assert state_searches[1][1]["max_objects"] == 128
    assert state_searches[1][1]["max_entries"] == 256
    assert state_searches[1][1]["max_characters"] == 100_000
    # A read and exact completed refresh replay consume no further model call.
    with connection_factory() as connection:
        refresh_id = connection.execute(
            "SELECT refresh_id FROM semantic_runs.goal_gap_refreshes WHERE status='completed'"
        ).fetchone()[0]
    app.goal_gaps.run_refresh(viewer, refresh_id)
    assert len(provider.question_turns) == 2
