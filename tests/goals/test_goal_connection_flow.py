"""Original Evidence and canonical State publication through review, Gap and correction."""

import pytest

from fyralis.answering import PostgresGoalGapStore
from fyralis.answering.service import QuestionCoverageChanged
from fyralis.app import compose_runtime
from fyralis.app.goal_gap_worker import GoalGapChangeRouter
from fyralis.foundation import RunId
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    GoalGapAnswerDetails,
    GoalGapBrief,
    GoalGapCondition,
    ObjectLocalStateFormationContext,
    SearchCall,
    SemanticTurnResponse,
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
)
from fyralis_evaluation.goals.gap_cases import gap_config
from tests.goals.test_goal_gap_worker import drain
from tests.goals.test_goal_store import scenario as scenario
from tests.retrieval.conftest import bind_objects, commit_evidence, register_object
from tests.support.semantic_loop_object_states import _start_run


class Provider:
    def __init__(self):
        self.reviews = 0
        self.questions = []

    def review_goals(self, session):
        self.reviews += 1
        goal = session.packet()["goals"][0]["handle"]
        packet = session.search_context(goal, "Zircon")
        obj = next(o for o in packet["objects"] if o["name"] == "Zircon")
        state = next(s for s in packet["state_entries"] if s["object"] == obj["handle"])
        candidates = [s for s in packet["sources"] if s["handle"] in state["sources"]]
        source = next((s for s in candidates if "revoked" in s["text"]), candidates[0])
        result = session.submit(
            {
                "pairs": [],
                "connections": [
                    {
                        "goal": goal,
                        "objects": [obj["handle"]],
                        "state_entries": [state["handle"]],
                        "relation": "contradicts" if "revoked" in source["text"] else "supports",
                        "reason": (
                            "Zircon certificate affects the Atlas export-readiness condition, "
                            "not full launch achievement."
                        ),
                        "support": [{"source": source["handle"], "quote": source["text"]}],
                    }
                ],
            }
        )
        assert result["acknowledged"], result
        return session.completed_result()

    def deliberate(self, request):
        self.questions.append(request)
        if not request.search_results:
            assert "Zircon" in request.model_dump_json()
            return SemanticTurnResponse(
                calls=(
                    SearchCall(
                        questions=(
                            "What is the current Zircon certificate status and any correction?",
                        )
                    ),
                )
            )
        sources = [
            e
            for context in (*(r.results for r in request.search_results), request.context)
            for e in context.visible_evidence
            if "Zircon" in e.content
        ]
        source = next((e for e in sources if "revoked" in e.content), sources[0])
        revoked = "revoked" in source.content
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(
                        AnswerSegment(
                            text=source.content, factual=True, citation_handles=(source.handle,)
                        ),
                    ),
                    coverage_statement="Certificate condition only; launch remains unestablished.",
                    goal_gap=GoalGapAnswerDetails(
                        brief=GoalGapBrief(
                            title="Launch Atlas",
                            position=source.content,
                            basis_evidence=(source.handle,),
                        ),
                        conditions=(
                            GoalGapCondition(
                                label="Export certificate valid",
                                summary=source.content,
                                status="unsatisfied" if revoked else "satisfied",
                                basis_evidence=(source.handle,),
                            ),
                        ),
                    ),
                ),
            )
        )


def publish_state(app, viewer, obj, content, version):
    source = commit_evidence(
        app.evidence, viewer.tenant_id, source="certificate", item=str(version), content=content
    )
    bind_objects(app.objects, source, (obj,), viewer)
    run = RunId("certificate-state-" + str(version))
    context = _start_run(app.retrieval, app.journal, viewer.tenant_id, viewer, source, str(run))
    target = app.object_states.load(
        viewer.tenant_id, viewer, context.snapshot, (obj.object_id,)
    ).targets[0]
    entry = make_object_local_state_entry_mutation(
        operation_ordinal=1,
        operation="add" if version == 1 else "revise",
        entry_id="certificate-state",
        entry_version=version,
        entry_version_id="certificate-v" + str(version),
        dimension="Export certificate validity",
        statement=content,
        basis_evidence_ids=(source.evidence_id,),
        grounded_object_ids=(obj.object_id,),
        predecessor_version_id=None if version == 1 else "certificate-v" + str(version - 1),
        close_disposition=None,
        close_reason=None,
    )
    effect = make_object_local_state_entry_effect(
        effect_ordinal=1,
        object_id=obj.object_id,
        expected_object_version=target.object_version,
        expected_state_version=0 if target.current is None else target.current.state_version,
        expected_prior_effect_digest=None
        if target.current is None
        else target.current.effect_digest,
        supporting_evidence_ids=(source.evidence_id,),
        grounded_object_ids=(obj.object_id,),
        entry_mutations=(entry,),
        active_entry_version_ids=(entry.entry_version_id,),
        access_scope_digest=context.snapshot.access_scope_digest,
        formation_context=ObjectLocalStateFormationContext(
            turn_request_digest=str(version) * 64,
            model_evidence_ids=(source.evidence_id,),
            trigger_evidence_ids=(source.evidence_id,),
        ),
    )
    app.object_states.apply_effects(viewer.tenant_id, run, viewer, (effect,))
    return source


def test_unlinked_state_reaches_goal_and_later_correction_refreshes_status(
    scenario, connection_factory
):
    tenant, viewer, _, _, goals, _, op, *_ = scenario
    goal = goals.apply(
        tenant, RunId("first"), viewer, (op(),), expected_publication_sequence=0
    ).versions[0]
    provider = Provider()
    app = compose_runtime(
        connection_factory,
        provider,
        goal_review_model=provider,
        goal_review_authorizer=lambda p, g: True,
        goal_gap_authorizer=lambda p, g: True,
        goal_gap_worker_authorizer=lambda p: True,
        goal_gap_config=gap_config(),
    )
    component = register_object(app.objects, tenant, "Zircon", "zircon")
    first = publish_state(
        app, viewer, component, "Zircon export certificate for Atlas launch is issued and valid.", 1
    )
    store = PostgresGoalGapStore(connection_factory)
    view = store.ensure_view(viewer, goal)
    with connection_factory() as c:
        assert not c.execute(
            "SELECT 1 FROM semantic_runs.goal_gap_watches WHERE view_id=%s AND key=%s",
            (view.view_id, str(component.object_id)),
        ).fetchone()
    result = app.goal_gap_worker.run_once(viewer, max_refreshes=1)
    assert result.failed == 0 and result.processed == 1 and provider.reviews == 1
    current = app.goal_gaps.get(viewer, goal.goal_id)
    assert current.current_gap.freshness == "current"
    assert current.current_gap.conditions[0].status == "satisfied"
    assert current.current_gap.brief.position == first.candidate.content
    assert current.connections[0]["state_entry_version_ids"] == ["certificate-v1"]
    assert current.goal.version_id == goal.version_id and current.goal.status == "active"
    assert str(first.evidence_id) in current.current_gap.conditions[0].evidence_ids
    correction = publish_state(
        app,
        viewer,
        component,
        "Correction: Zircon export certificate is revoked; prior issued report was mistaken.",
        2,
    )
    router = GoalGapChangeRouter(connection_factory)
    drain(router, viewer)
    # Coverage changed with the new source; the old assessment must not remain current.
    old = store.get_assessment(viewer, current.current_gap.assessment_id)
    with pytest.raises(QuestionCoverageChanged):
        app.goal_gaps._answering.reauthorize(viewer, old.released)
    historical = app.goal_gaps.get(viewer, goal.goal_id).current_gap
    assert historical.freshness == "stale"
    assert historical.assessment_id == current.current_gap.assessment_id
    assert historical.brief == current.current_gap.brief
    assert historical.conditions == current.current_gap.conditions
    second = app.goal_gap_worker.run_once(viewer, max_refreshes=1)
    assert second.failed == 0 and second.processed == 1 and provider.reviews == 2
    latest = app.goal_gaps.get(viewer, goal.goal_id)
    assert latest.current_gap.freshness == "current"
    assert latest.current_gap.conditions[0].status == "unsatisfied"
    assert latest.current_gap.brief.position == correction.candidate.content
    assert latest.current_gap.brief.evidence_ids == (str(correction.evidence_id),)
    assert str(correction.evidence_id) in latest.current_gap.conditions[0].evidence_ids
    assert latest.current_gap.assessment_id != current.current_gap.assessment_id
    assert latest.goal.version_id == goal.version_id
    calls = len(provider.questions)
    with connection_factory() as c:
        refresh = c.execute(
            "SELECT refresh_id FROM semantic_runs.goal_gap_refreshes WHERE assessment_id=%s",
            (latest.current_gap.assessment_id,),
        ).fetchone()[0]
    app.goal_gaps.run_refresh(viewer, refresh)
    assert len(provider.questions) == calls
